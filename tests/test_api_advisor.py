"""Integration tests for AI Advisor API endpoints.

Tests the /api/advisor endpoints including model listing,
status checking, and capability filtering.
"""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from retire.main import app

client = TestClient(app)


# Test Data

MOCK_INSTALLED_MODELS = [
    "llama3.2:latest",
    "llama3.2-vision:11b",
    "mistral:7b-instruct",
]

MOCK_NO_VISION_MODELS = [
    "llama3.2:latest",
    "mistral:7b",
]


# Fixtures


@pytest.fixture
def mock_ollama_available():
    """Mock Ollama as available with models installed."""
    with patch("retire.adapters.inbound.http.advisor.OllamaAdvisor") as MockAdvisor:
        instance = MockAdvisor.return_value
        instance.is_available = AsyncMock(return_value=True)
        instance.list_models = AsyncMock(return_value=MOCK_INSTALLED_MODELS)
        yield instance


@pytest.fixture
def mock_ollama_unavailable():
    """Mock Ollama as unavailable."""
    with patch("retire.adapters.inbound.http.advisor.OllamaAdvisor") as MockAdvisor:
        instance = MockAdvisor.return_value
        instance.is_available = AsyncMock(return_value=False)
        instance.list_models = AsyncMock(return_value=[])
        yield instance


@pytest.fixture
def mock_ollama_no_vision():
    """Mock Ollama with only text models installed."""
    with patch("retire.adapters.inbound.http.advisor.OllamaAdvisor") as MockAdvisor:
        instance = MockAdvisor.return_value
        instance.is_available = AsyncMock(return_value=True)
        instance.list_models = AsyncMock(return_value=MOCK_NO_VISION_MODELS)
        yield instance


# Tests: GET /api/advisor/models


class TestModelsEndpoint:
    """Tests for the /api/advisor/models endpoint."""

    def test_models_endpoint_returns_200(self, mock_ollama_available):
        """Should return 200 OK."""
        response = client.get("/api/v1/advisor/models")
        assert response.status_code == 200

    def test_models_response_structure(self, mock_ollama_available):
        """Response should have correct structure."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        assert "models" in data
        assert isinstance(data["models"], list)
        assert len(data["models"]) > 0

    def test_model_info_fields(self, mock_ollama_available):
        """Each model should have required fields."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        required_fields = [
            "name",
            "description",
            "size",
            "capabilities",
            "recommended_for",
            "installed",
        ]

        for model in data["models"]:
            for field in required_fields:
                assert field in model, f"Model missing field: {field}"

    def test_installed_models_marked_correctly(self, mock_ollama_available):
        """Installed models should be marked as installed=True."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        # Find llama3.2 which should be installed (mock returns llama3.2:latest)
        llama = next((m for m in data["models"] if m["name"] == "llama3.2"), None)
        assert llama is not None
        assert llama["installed"] is True

        # Find llama3.2-vision which should also be installed
        vision = next((m for m in data["models"] if m["name"] == "llama3.2-vision"), None)
        assert vision is not None
        assert vision["installed"] is True

    def test_uninstalled_models_marked_correctly(self, mock_ollama_available):
        """Uninstalled models should be marked as installed=False."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        # phi3 is not in our mock installed list
        phi3 = next((m for m in data["models"] if m["name"] == "phi3"), None)
        assert phi3 is not None
        assert phi3["installed"] is False

    def test_capabilities_present(self, mock_ollama_available):
        """Models should have capabilities list."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        for model in data["models"]:
            assert isinstance(model["capabilities"], list)
            assert len(model["capabilities"]) > 0

    def test_vision_model_has_vision_capability(self, mock_ollama_available):
        """Vision model should have 'vision' in capabilities."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        vision_model = next(
            (m for m in data["models"] if m["name"] == "llama3.2-vision"),
            None,
        )
        assert vision_model is not None
        assert "vision" in vision_model["capabilities"]
        assert "text" in vision_model["capabilities"]

    def test_text_models_have_text_capability(self, mock_ollama_available):
        """Text-only models should have 'text' capability only."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        llama = next((m for m in data["models"] if m["name"] == "llama3.2"), None)
        assert llama is not None
        assert "text" in llama["capabilities"]
        assert "vision" not in llama["capabilities"]

    def test_recommended_for_present(self, mock_ollama_available):
        """Models should have recommended_for list."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        for model in data["models"]:
            assert isinstance(model["recommended_for"], list)

    def test_all_registered_models_returned(self, mock_ollama_available):
        """Should return all models from registry."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        expected_models = [
            "llama3.2",
            "llama3.2-vision",
            "llama3.1",
            "mistral",
            "phi3",
            "qwen2.5",
        ]

        returned_names = [m["name"] for m in data["models"]]
        for expected in expected_models:
            assert expected in returned_names, f"Missing model: {expected}"


class TestModelsEndpointNoVision:
    """Tests for /api/advisor/models when no vision model installed."""

    def test_no_vision_models_installed(self, mock_ollama_no_vision):
        """Should correctly mark vision model as not installed."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        vision_model = next(
            (m for m in data["models"] if m["name"] == "llama3.2-vision"),
            None,
        )
        assert vision_model is not None
        assert vision_model["installed"] is False

    def test_text_models_still_installed(self, mock_ollama_no_vision):
        """Text models should still be marked as installed."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        llama = next((m for m in data["models"] if m["name"] == "llama3.2"), None)
        assert llama is not None
        assert llama["installed"] is True


# Tests: GET /api/advisor/status


class TestStatusEndpoint:
    """Tests for the /api/advisor/status endpoint."""

    def test_status_endpoint_returns_200(self, mock_ollama_available):
        """Should return 200 OK."""
        response = client.get("/api/v1/advisor/status")
        assert response.status_code == 200

    def test_status_response_structure(self, mock_ollama_available):
        """Response should have correct structure."""
        response = client.get("/api/v1/advisor/status")
        data = response.json()

        assert "available" in data
        assert "ollama_running" in data
        assert "available_models" in data
        assert "config" in data

    def test_status_when_ollama_available(self, mock_ollama_available):
        """Status should show Ollama running when available."""
        response = client.get("/api/v1/advisor/status")
        data = response.json()

        assert data["ollama_running"] is True
        assert data["available"] is True
        assert len(data["available_models"]) > 0

    def test_status_when_ollama_unavailable(self, mock_ollama_unavailable):
        """Status should show Ollama not running when unavailable."""
        response = client.get("/api/v1/advisor/status")
        data = response.json()

        assert data["ollama_running"] is False
        assert data["available"] is False

    def test_status_includes_config(self, mock_ollama_available):
        """Status should include configuration details."""
        response = client.get("/api/v1/advisor/status")
        data = response.json()

        assert "config" in data
        config = data["config"]

        # Check expected config fields
        assert "ollama_base_url" in config
        assert "default_model" in config
        assert "vision_model" in config


# Tests: Model Version Tag Matching


class TestModelVersionMatching:
    """Tests for model version tag matching logic."""

    def test_matches_model_with_latest_tag(self, mock_ollama_available):
        """Should match 'llama3.2:latest' to 'llama3.2'."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        llama = next((m for m in data["models"] if m["name"] == "llama3.2"), None)
        assert llama is not None
        assert llama["installed"] is True

    def test_matches_model_with_version_tag(self, mock_ollama_available):
        """Should match 'mistral:7b-instruct' to 'mistral'."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        mistral = next((m for m in data["models"] if m["name"] == "mistral"), None)
        assert mistral is not None
        assert mistral["installed"] is True

    def test_matches_vision_model_with_size_tag(self, mock_ollama_available):
        """Should match 'llama3.2-vision:11b' to 'llama3.2-vision'."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        vision = next((m for m in data["models"] if m["name"] == "llama3.2-vision"), None)
        assert vision is not None
        assert vision["installed"] is True


# Tests: Model Capabilities for Task Filtering


class TestModelCapabilities:
    """Tests verifying model capabilities are correct for task filtering."""

    def test_all_models_have_text_capability(self, mock_ollama_available):
        """All models should support text tasks."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        for model in data["models"]:
            assert "text" in model["capabilities"], f"{model['name']} missing text capability"

    def test_only_vision_model_has_vision_capability(self, mock_ollama_available):
        """Only llama3.2-vision should have vision capability."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        vision_capable = [m for m in data["models"] if "vision" in m["capabilities"]]
        assert len(vision_capable) == 1
        assert vision_capable[0]["name"] == "llama3.2-vision"

    def test_capabilities_enable_task_filtering(self, mock_ollama_available):
        """Capabilities should enable proper task filtering."""
        response = client.get("/api/v1/advisor/models")
        data = response.json()

        # All models should work for text tasks (analyze, question, explain)
        text_capable = [m for m in data["models"] if "text" in m["capabilities"]]
        assert len(text_capable) == len(data["models"])

        # Only vision model should work for vision tasks (upload, extract)
        vision_capable = [m for m in data["models"] if "vision" in m["capabilities"]]
        assert len(vision_capable) == 1


# Tests: Response Content Types


class TestResponseTypes:
    """Tests for response content types and formats."""

    def test_models_returns_json(self, mock_ollama_available):
        """Models endpoint should return JSON."""
        response = client.get("/api/v1/advisor/models")
        assert response.headers["content-type"] == "application/json"

    def test_status_returns_json(self, mock_ollama_available):
        """Status endpoint should return JSON."""
        response = client.get("/api/v1/advisor/status")
        assert response.headers["content-type"] == "application/json"

    def test_models_json_is_valid(self, mock_ollama_available):
        """Models response should be valid JSON."""
        response = client.get("/api/v1/advisor/models")
        # This will raise if JSON is invalid
        data = response.json()
        assert data is not None

    def test_status_json_is_valid(self, mock_ollama_available):
        """Status response should be valid JSON."""
        response = client.get("/api/v1/advisor/status")
        # This will raise if JSON is invalid
        data = response.json()
        assert data is not None
