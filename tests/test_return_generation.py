"""Tests for ReturnGenerator protocol, concrete generators, and registry.

P4.2a: extracted from Simulator god class.
"""
from __future__ import annotations

import numpy as np
import pytest
from datetime import date

from retire.domain.return_generation import (
    ReturnGenerator,
    CorrelatedPortfolioReturnGenerator,
    EnhancedDynamicsReturnGenerator,
    get_return_generator,
    _RETURN_GENERATORS,
)
from retire.models.scenario import Scenario, ReturnModel, WithdrawalStrategy
from retire.models.person import Person
from retire.models.account import Account, AccountType
from retire.domain.simulator import Simulator, SimulationConfig


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

def _make_scenario() -> Scenario:
    person = Person(
        name="Test Person",
        birth_date=date(1970, 1, 1),
        retirement_age=65,
        life_expectancy=85,
        ss_claiming_age=67,
        estimated_ss_benefit=2000,
        state_of_residence="CA",
    )
    account = Account(
        name="IRA",
        account_type=AccountType.TRADITIONAL_IRA,
        owner="primary",
        balance=500_000,
    )
    return Scenario(
        name="Test",
        primary=person,
        accounts=[account],
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=60_000,
        filing_status="single",
    )


def _fast_config(**kwargs) -> SimulationConfig:
    defaults = dict(num_simulations=50, random_seed=42)
    defaults.update(kwargs)
    return SimulationConfig(**defaults)


# ---------------------------------------------------------------------------
# Protocol satisfaction
# ---------------------------------------------------------------------------

class TestReturnGeneratorProtocol:
    def test_protocol_runtime_check_correlated(self) -> None:
        """CorrelatedPortfolioReturnGenerator satisfies isinstance(x, ReturnGenerator)."""
        gen = CorrelatedPortfolioReturnGenerator(seed=0)
        assert isinstance(gen, ReturnGenerator)

    def test_protocol_runtime_check_enhanced(self) -> None:
        """EnhancedDynamicsReturnGenerator satisfies isinstance(x, ReturnGenerator)."""
        gen = EnhancedDynamicsReturnGenerator(dynamics_key="mixture", seed=0)
        assert isinstance(gen, ReturnGenerator)

    def test_protocol_runtime_check_custom(self) -> None:
        """An ad-hoc class with the right signature satisfies the Protocol."""

        class FakeGenerator:
            def generate(self, n_sims, n_years, scenario, rng):
                return np.ones((n_sims, n_years), dtype=np.float64) * 0.07

        assert isinstance(FakeGenerator(), ReturnGenerator)

    def test_protocol_rejects_missing_method(self) -> None:
        """An object without .generate() does NOT satisfy the Protocol."""

        class NotAGenerator:
            pass

        assert not isinstance(NotAGenerator(), ReturnGenerator)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

class TestGetReturnGeneratorRegistry:
    def test_none_returns_correlated_portfolio_generator(self) -> None:
        gen = get_return_generator("none")
        assert isinstance(gen, CorrelatedPortfolioReturnGenerator)
        assert isinstance(gen, ReturnGenerator)

    def test_mixture_returns_enhanced_generator(self) -> None:
        gen = get_return_generator("mixture", seed=1)
        assert isinstance(gen, EnhancedDynamicsReturnGenerator)
        assert isinstance(gen, ReturnGenerator)

    def test_jump_diffusion_returns_enhanced_generator(self) -> None:
        gen = get_return_generator("jump_diffusion")
        assert isinstance(gen, EnhancedDynamicsReturnGenerator)

    def test_stochastic_vol_returns_enhanced_generator(self) -> None:
        gen = get_return_generator("stochastic_vol")
        assert isinstance(gen, EnhancedDynamicsReturnGenerator)

    def test_regime_switching_returns_enhanced_generator(self) -> None:
        gen = get_return_generator("regime_switching")
        assert isinstance(gen, EnhancedDynamicsReturnGenerator)

    def test_filtered_historical_returns_enhanced_generator(self) -> None:
        gen = get_return_generator("filtered_historical")
        assert isinstance(gen, EnhancedDynamicsReturnGenerator)

    def test_registry_unknown_raises(self) -> None:
        """get_return_generator with unknown id raises ValueError."""
        with pytest.raises(ValueError, match="Unknown return model"):
            get_return_generator("bogus")

    def test_registry_unknown_includes_model_id_in_message(self) -> None:
        with pytest.raises(ValueError, match="bogus_model"):
            get_return_generator("bogus_model")

    def test_each_registered_key_produces_valid_generator(self) -> None:
        """Every key in _RETURN_GENERATORS produces a ReturnGenerator."""
        for key in _RETURN_GENERATORS:
            gen = get_return_generator(key)
            assert isinstance(gen, ReturnGenerator), f"Failed for key={key!r}"


# ---------------------------------------------------------------------------
# Generator output shape / behaviour
# ---------------------------------------------------------------------------

class TestGeneratorOutputShape:
    def test_correlated_generator_output_shape(self) -> None:
        gen = CorrelatedPortfolioReturnGenerator(seed=42)
        scenario = _make_scenario()
        rng = np.random.default_rng(0)
        result = gen.generate(20, 10, scenario, rng)
        assert result.shape == (20, 10)
        assert result.dtype == np.float64 or np.issubdtype(result.dtype, np.floating)

    def test_enhanced_generator_output_shape(self) -> None:
        gen = EnhancedDynamicsReturnGenerator(dynamics_key="mixture", seed=99)
        scenario = _make_scenario()
        rng = np.random.default_rng(0)
        # EnhancedMonteCarloEngine's Sobol sampler requires n_sims to be a power of 2
        result = gen.generate(16, 8, scenario, rng)
        assert result.shape == (16, 8)


# ---------------------------------------------------------------------------
# Simulator integration
# ---------------------------------------------------------------------------

class TestSimulatorReturnGeneratorInjection:
    def test_simulator_accepts_injected_generator(self) -> None:
        """Pass a fake generator; verify Simulator uses its exact values."""

        class SentinelGenerator:
            called = False

            def generate(self, n_sims, n_years, scenario, rng):
                SentinelGenerator.called = True
                return np.full((n_sims, n_years), 0.07, dtype=np.float64)

        fake_gen = SentinelGenerator()
        scenario = _make_scenario()
        config = _fast_config()
        sim = Simulator(scenario, config, return_generator=fake_gen)

        # Trigger return generation
        n_years = sim._calculate_simulation_years()
        returns = sim._generate_returns(config.num_simulations, n_years)

        assert SentinelGenerator.called, "Injected generator was not called"
        assert returns.shape == (config.num_simulations, n_years)
        # All returns should be 0.07 (our sentinel value)
        np.testing.assert_allclose(returns, 0.07)

    def test_simulator_accepts_injected_generator_full_run(self) -> None:
        """Injected generator does not break Simulator.run()."""

        class ConstantGenerator:
            def generate(self, n_sims, n_years, scenario, rng):
                return np.full((n_sims, n_years), 0.07, dtype=np.float64)

        scenario = _make_scenario()
        config = _fast_config()
        sim = Simulator(scenario, config, return_generator=ConstantGenerator())
        result = sim.run()
        assert result is not None
        assert 0.0 <= result.success_rate <= 1.0

    def test_simulator_default_uses_registry_none(self) -> None:
        """No injected generator → Simulator builds CorrelatedPortfolioReturnGenerator."""
        scenario = _make_scenario()
        config = _fast_config()  # dynamics_model defaults to "none"
        sim = Simulator(scenario, config)
        assert isinstance(sim._active_return_generator, CorrelatedPortfolioReturnGenerator)

    def test_simulator_default_uses_enhanced_for_dynamics_model(self) -> None:
        """dynamics_model='mixture' → Simulator builds EnhancedDynamicsReturnGenerator."""
        scenario = _make_scenario()
        config = _fast_config(dynamics_model="mixture")
        sim = Simulator(scenario, config)
        assert isinstance(sim._active_return_generator, EnhancedDynamicsReturnGenerator)

    def test_injected_generator_takes_precedence_over_config(self) -> None:
        """Injected generator overrides dynamics_model setting in config."""

        class CustomGen:
            def generate(self, n_sims, n_years, scenario, rng):
                return np.zeros((n_sims, n_years), dtype=np.float64)

        scenario = _make_scenario()
        config = _fast_config(dynamics_model="mixture")
        custom = CustomGen()
        sim = Simulator(scenario, config, return_generator=custom)
        assert sim._active_return_generator is custom
