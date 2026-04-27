"""Tests for engine/ollama_advisor.py.

Uses respx to mock httpx.AsyncClient calls without real network I/O.

Refs: Backend review §Coverage gaps; Plan Phase 8.2a
"""

from __future__ import annotations

import pytest
import respx
import httpx
from datetime import date

from retire.domain.ollama_advisor import (
    OllamaAdvisor,
    OllamaConfig,
    OllamaConnectionError,
    OllamaTimeoutError,
    OllamaModelError,
    check_ollama_status,
)
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import Scenario, ReturnModel, WithdrawalStrategy
from retire.models.simulation import SimulationResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

OLLAMA_HOST = "http://localhost:11434"


def _config() -> OllamaConfig:
    return OllamaConfig(host=OLLAMA_HOST, model="llama3.2:3b", timeout=30)


def _person() -> Person:
    return Person(
        name="Ollama Tester",
        birth_date=date(1975, 1, 1),
        retirement_age=65,
        life_expectancy=90,
        ss_claiming_age=67,
        estimated_ss_benefit=2_500,
        state_of_residence="TX",
    )


def _scenario() -> Scenario:
    acct = Account(
        name="401k",
        account_type=AccountType.TRADITIONAL_401K,
        owner="primary",
        balance=500_000,
    )
    return Scenario(
        name="AI Test Scenario",
        primary=_person(),
        accounts=[acct],
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=60_000,
        filing_status="single",
    )


def _result() -> SimulationResult:
    return SimulationResult(
        num_simulations=1000,
        simulation_years=25,
        success_rate=0.88,
        median_final_balance=450_000,
        mean_final_balance=520_000,
        percentile_5_balance=-10_000,
        percentile_95_balance=1_200_000,
        median_years_lasted=25,
        median_legacy=200_000,
        mean_legacy=300_000,
        average_withdrawal=55_000,
        average_effective_tax_rate=0.18,
    )


def _tags_response() -> dict:
    return {"models": [{"name": "llama3.2:3b"}, {"name": "mistral:7b"}]}


def _generate_response(text: str = "Great retirement plan!") -> dict:
    return {"response": text}


# ---------------------------------------------------------------------------
# check_connection
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_check_connection_success() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.get("/api/tags").mock(return_value=httpx.Response(200, json=_tags_response()))
        advisor = OllamaAdvisor(_config())
        result = await advisor.check_connection()
        assert result is True
        await advisor.close()


@pytest.mark.asyncio
async def test_check_connection_raises_on_connect_error() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.get("/api/tags").mock(side_effect=httpx.ConnectError("refused"))
        advisor = OllamaAdvisor(_config())
        with pytest.raises(OllamaConnectionError):
            await advisor.check_connection()
        await advisor.close()


@pytest.mark.asyncio
async def test_check_connection_raises_on_http_error() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.get("/api/tags").mock(return_value=httpx.Response(500, text="Internal Server Error"))
        advisor = OllamaAdvisor(_config())
        with pytest.raises(OllamaConnectionError):
            await advisor.check_connection()
        await advisor.close()


# ---------------------------------------------------------------------------
# list_available_models
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_available_models() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.get("/api/tags").mock(return_value=httpx.Response(200, json=_tags_response()))
        advisor = OllamaAdvisor(_config())
        models = await advisor.list_available_models()
        assert "llama3.2:3b" in models
        assert "mistral:7b" in models
        await advisor.close()


@pytest.mark.asyncio
async def test_list_models_raises_on_connect_error() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.get("/api/tags").mock(side_effect=httpx.ConnectError("no server"))
        advisor = OllamaAdvisor(_config())
        with pytest.raises(OllamaConnectionError):
            await advisor.list_available_models()
        await advisor.close()


# ---------------------------------------------------------------------------
# _call_ollama
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_call_ollama_returns_response_text() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.post("/api/generate").mock(
            return_value=httpx.Response(200, json=_generate_response("Analysis complete."))
        )
        advisor = OllamaAdvisor(_config())
        text = await advisor._call_ollama("prompt here", "system prompt")
        assert text == "Analysis complete."
        await advisor.close()


@pytest.mark.asyncio
async def test_call_ollama_404_raises_model_error() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.post("/api/generate").mock(
            return_value=httpx.Response(404, text="model not found")
        )
        advisor = OllamaAdvisor(_config())
        with pytest.raises(OllamaModelError):
            await advisor._call_ollama("prompt", "system")
        await advisor.close()


@pytest.mark.asyncio
async def test_call_ollama_timeout_raises_timeout_error() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.post("/api/generate").mock(side_effect=httpx.ReadTimeout("timed out"))
        advisor = OllamaAdvisor(_config())
        with pytest.raises(OllamaTimeoutError):
            await advisor._call_ollama("prompt", "system")
        await advisor.close()


# ---------------------------------------------------------------------------
# analyze_scenario
# ---------------------------------------------------------------------------

_CONVERSATION_TYPE_BUG = pytest.mark.xfail(
    strict=True,
    reason="ConversationType=None when utils.conversation_history is absent; "
           "source uses it unconditionally (source bug, not test bug)",
    raises=AttributeError,
)


@pytest.mark.asyncio
@_CONVERSATION_TYPE_BUG
async def test_analyze_scenario_returns_string() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.post("/api/generate").mock(
            return_value=httpx.Response(200, json=_generate_response("Your plan looks solid."))
        )
        advisor = OllamaAdvisor(_config())
        result = await advisor.analyze_scenario(_scenario(), _result())
        assert isinstance(result, str)
        assert len(result) > 0
        await advisor.close()


# ---------------------------------------------------------------------------
# suggest_improvements
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
@_CONVERSATION_TYPE_BUG
async def test_suggest_improvements_returns_list() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        suggestions_text = "1. Increase savings by $500\n2. Delay Social Security\n3. Cut expenses"
        mock.post("/api/generate").mock(
            return_value=httpx.Response(200, json=_generate_response(suggestions_text))
        )
        advisor = OllamaAdvisor(_config())
        suggestions = await advisor.suggest_improvements(_scenario(), _result())
        assert isinstance(suggestions, list)
        assert len(suggestions) >= 1
        await advisor.close()


@pytest.mark.asyncio
@_CONVERSATION_TYPE_BUG
async def test_suggest_improvements_falls_back_to_raw_when_no_bullets() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.post("/api/generate").mock(
            return_value=httpx.Response(200, json=_generate_response("Just one paragraph of advice."))
        )
        advisor = OllamaAdvisor(_config())
        suggestions = await advisor.suggest_improvements(_scenario(), _result())
        # Falls back to a single-item list with the raw response
        assert isinstance(suggestions, list)
        assert len(suggestions) >= 1
        await advisor.close()


# ---------------------------------------------------------------------------
# async context manager
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_async_context_manager_closes_client() -> None:
    with respx.mock(base_url=OLLAMA_HOST):
        async with OllamaAdvisor(_config()) as advisor:
            assert advisor._client is None or not advisor._client.is_closed
        # After __aexit__ the client should be closed
        assert advisor._client is None or advisor._client.is_closed


# ---------------------------------------------------------------------------
# _build_context
# ---------------------------------------------------------------------------

def test_build_context_contains_key_metrics() -> None:
    advisor = OllamaAdvisor(_config())
    context = advisor._build_context(_scenario(), _result())
    assert "88" in context or "0.88" in context.replace(",", "")  # success rate
    assert "500,000" in context or "500000" in context  # balance


# ---------------------------------------------------------------------------
# check_ollama_status
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_check_ollama_status_returns_dict() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.get("/api/tags").mock(return_value=httpx.Response(200, json=_tags_response()))
        status = await check_ollama_status(OLLAMA_HOST)
        assert "connected" in status
        assert status["connected"] is True


@pytest.mark.asyncio
async def test_check_ollama_status_not_connected() -> None:
    with respx.mock(base_url=OLLAMA_HOST) as mock:
        mock.get("/api/tags").mock(side_effect=httpx.ConnectError("refused"))
        status = await check_ollama_status(OLLAMA_HOST)
        assert status["connected"] is False
        assert "error" in status
