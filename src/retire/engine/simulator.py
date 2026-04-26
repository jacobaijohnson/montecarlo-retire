"""Main simulation engine orchestrator."""

import logging
import threading
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
import hashlib
import multiprocessing
from typing import Optional, Callable

import numpy as np
from numpy.typing import NDArray

from retire.exceptions import AgeValidationError

logger = logging.getLogger(__name__)


def _hash_scenario(scenario) -> str:
    """Create hash of scenario for caching."""
    account_details = tuple(
        (
            a.account_type.value
            if hasattr(a.account_type, "value")
            else str(a.account_type),
            a.balance,
            getattr(a, "expense_ratio", 0.0),
        )
        for a in scenario.accounts
    )
    # Income streams hash
    income_hash = (
        tuple(
            (s.name, s.annual_amount, s.start_age, s.end_age)
            for s in scenario.income_streams
        )
        if scenario.income_streams
        else ()
    )

    # Debts hash
    debt_hash = (
        tuple(
            (str(d.name), float(d.current_balance), float(d.interest_rate))
            for d in scenario.debts
        )
        if scenario.debts
        else ()
    )

    key_values = (
        scenario.total_balance,
        scenario.expected_return,
        scenario.return_std_dev,
        scenario.withdrawal_rate,
        scenario.primary.current_age,
        scenario.primary.retirement_age,
        scenario.primary.life_expectancy,
        scenario.inflation_rate,
        scenario.primary.ss_claiming_age,
        scenario.filing_status.value
        if hasattr(scenario.filing_status, "value")
        else str(scenario.filing_status),
        account_details,
        income_hash,
        debt_hash,
    )
    return hashlib.sha256(str(key_values).encode()).hexdigest()


_simulation_cache: dict[str, "SimulationResult"] = {}
_CACHE_MAX_SIZE = 10
_cache_lock = threading.Lock()  # Thread-safe cache access


def _get_cache_key(scenario, config: "SimulationConfig") -> str:
    """Generate cache key from scenario and config."""
    scenario_hash = _hash_scenario(scenario)
    config_hash = hashlib.sha256(
        f"{config.num_simulations}:{config.random_seed}:{config.use_antithetic_variates}".encode()
    ).hexdigest()
    return f"{scenario_hash}:{config_hash}"


def cache_simulation_result(func):
    """Decorator to cache simulation results."""

    def wrapper(self, *args, **kwargs):
        # Only cache if random seed is set (deterministic)
        if self.config.random_seed is None:
            return func(self, *args, **kwargs)

        # Bypass cache when progress_callback is set (caller expects callbacks)
        if self.config.progress_callback is not None:
            return func(self, *args, **kwargs)

        cache_key = _get_cache_key(self.scenario, self.config)

        # NOTE: Cache read is not locked (benign race — stale read just causes re-computation).
        # For stricter thread safety, wrap reads with _cache_lock.
        if cache_key in _simulation_cache:
            return _simulation_cache[cache_key]

        result = func(self, *args, **kwargs)

        with _cache_lock:
            # FIFO eviction: remove oldest inserted entry when cache is full.
            # (Uses dict insertion order, available in Python 3.7+)
            if len(_simulation_cache) >= _CACHE_MAX_SIZE:
                oldest_key = next(iter(_simulation_cache))
                del _simulation_cache[oldest_key]

            _simulation_cache[cache_key] = result
        return result

    return wrapper


from retire.models.scenario import Scenario, ReturnModel, WithdrawalStrategy
from retire.models.simulation import SimulationResult, SimulationRun, YearlySnapshot
from retire.models.account import AccountType
from retire.engine.monte_carlo import MonteCarloEngine
from retire.engine.historical import HistoricalEngine
from retire.engine.return_generation import (
    ReturnGenerator,
    CorrelatedPortfolioReturnGenerator,
    EnhancedDynamicsReturnGenerator,
)
from retire.engine.tax_application import TaxApplier, StandardTaxApplier
from retire.engine.withdrawal_routing import WithdrawalRouter, StandardWithdrawalRouter
from retire.engine.income_streams import (
    IncomeStreamCalculator,
    StandardIncomeStreamCalculator,
)
from retire.engine.tax_engine import TaxEngine
from retire.engine.rmd import RMDCalculator
from retire.engine.social_security import SocialSecurityCalculator
from retire.engine.asset_allocation import (
    CorrelatedReturnGenerator,
)
from retire.engine.stochastic_inflation import StochasticInflationModel
from retire.engine.rebalancing import (
    RebalanceConfig,
    RebalanceFrequency,
    Rebalancer,
    TargetWeightRebalancer,
)
from retire.engine.dividend_yield import calculate_dividend_income_vectorized
from retire.engine.sequence_risk import (
    identify_risk_zone,
    sequence_risk_adjusted_returns,
)
from retire.engine.fica import calculate_fica


# CACHED SUB-ENGINE FACTORIES
# These functions cache sub-engine instances to avoid recreation on every
# simulation run. Provides significant performance improvement for Monte Carlo
# simulations that run thousands of iterations with identical parameters.


@lru_cache(maxsize=32)
def _get_cached_tax_engine(
    filing_status: str,
    state: str,
    inflation_rate: float,
) -> TaxEngine:
    """Get or create cached TaxEngine instance."""
    return TaxEngine(
        filing_status=filing_status,
        state=state,
        inflation_rate=inflation_rate,
    )


@lru_cache(maxsize=64)
def _get_cached_rmd_calculator(
    birth_year: int,
    beneficiary_is_spouse: bool = False,
    spouse_birth_year: int | None = None,
) -> RMDCalculator:
    """Get or create cached RMDCalculator instance."""
    return RMDCalculator(
        birth_year,
        beneficiary_is_spouse=beneficiary_is_spouse,
        spouse_birth_year=spouse_birth_year,
    )


@lru_cache(maxsize=64)
def _get_cached_ss_calculator(
    birth_year: int,
    life_expectancy: int,
) -> SocialSecurityCalculator:
    """Get or create cached SocialSecurityCalculator instance."""
    return SocialSecurityCalculator(
        birth_year=birth_year,
        life_expectancy=life_expectancy,
    )


def clear_engine_caches() -> None:
    """Clear all cached sub-engine instances.

    Call this periodically to prevent memory accumulation from lru_cache.
    Useful in long-running processes (FastAPI).
    """
    _get_cached_tax_engine.cache_clear()
    _get_cached_rmd_calculator.cache_clear()
    _get_cached_ss_calculator.cache_clear()
    with _cache_lock:
        _simulation_cache.clear()


from retire.engine.withdrawal import (
    get_withdrawal_strategy,
    WithdrawalStrategyType,
    FixedPercentageStrategy,
    VariablePercentageStrategy,
)
from retire.engine.modern_techniques import (
    calculate_mwps,
    calculate_expected_shortfall,
    calculate_sequence_risk_score,
    calculate_spending_flexibility_score,
)


# Type alias for progress callback: (phase, current, total, percent_complete, **kwargs)
# phase can be: "initializing", "simulating", "aggregating", "complete"
# kwargs can include: chunk_current, chunk_total for chunked simulations
ProgressCallback = Callable[..., None]

# Determine optimal number of workers for CPU-bound tasks
NUM_WORKERS = min(multiprocessing.cpu_count(), 8)


def _parallel_worker(
    scenario_dict: dict,
    config_dict: dict,
    chunk_size: int,
    worker_seed: int | None,
    n_years: int,
) -> dict:
    """Worker function for multiprocessing. Runs independently in a separate process.

    This function is defined at module level so it can be pickled and sent to
    worker processes. The Simulator instance cannot be pickled directly because
    it holds lru_cache references, so we reconstruct it in each worker.

    Args:
        scenario_dict: Serialized scenario as dict (from model_dump)
        config_dict: Serialized config fields as dict
        chunk_size: Number of simulations for this worker
        worker_seed: Random seed for this worker (ensures reproducibility)
        n_years: Number of years to simulate

    Returns:
        Dict containing simulation result arrays for aggregation
    """
    from retire.models.scenario import Scenario

    # Reconstruct scenario and config in the worker process
    scenario = Scenario(**scenario_dict)
    config = SimulationConfig(**config_dict)
    config.random_seed = worker_seed
    config.progress_callback = None  # No callbacks in worker processes

    # Create simulator and run chunk
    sim = Simulator(scenario, config)
    returns = sim._generate_returns(chunk_size, n_years)
    return sim._run_chunk_simulation(returns, n_years)


@dataclass
class SimulationConfig:
    """Configuration for simulation runs."""

    num_simulations: int = 10_000
    random_seed: Optional[int] = None
    progress_callback: Optional[ProgressCallback] = None
    use_antithetic_variates: bool = False  # Variance reduction
    calculate_modern_metrics: bool = True  # MWPS, flexibility score, etc.
    use_parallel: bool = True  # Enable parallel processing for large simulations
    chunk_size: int = 100_000  # Size of chunks for parallel processing
    # Gen3 Monte Carlo techniques
    dynamics_model: str = "none"  # "none", "mixture", "jump_diffusion", "stochastic_vol", "regime_switching", "filtered_historical"
    use_evt: bool = False  # Extreme Value Theory tail modeling
    use_historical: bool = (
        False  # Use historical bootstrap returns instead of Monte Carlo
    )
    cache_max_size: int = 10  # Max cached simulation results


class Simulator:
    """
    Main simulation orchestrator.

    Runs Monte Carlo or deterministic simulations of retirement scenarios,
    modeling accumulation and distribution phases with full tax treatment.
    """

    def __init__(
        self,
        scenario: Scenario,
        config: SimulationConfig,
        return_generator: ReturnGenerator | None = None,
        tax_applier: TaxApplier | None = None,
        withdrawal_router: WithdrawalRouter | None = None,
        income_calculator: IncomeStreamCalculator | None = None,
        rebalancer: Rebalancer | None = None,
    ):
        """
        Initialize simulator.

            Args:
            scenario: The retirement scenario to simulate
            config: Simulation configuration
            return_generator: Injectable ReturnGenerator. If None (default), one is
                constructed automatically from config.dynamics_model (preserves
                existing behavior). Pass a custom generator to override for testing
                or extension.
            tax_applier: Injectable TaxApplier. If None (default), a
                StandardTaxApplier wrapping the cached TaxEngine is used
                (preserves existing behavior). Pass a custom applier for
                testing or to override tax computation.
            withdrawal_router: Injectable WithdrawalRouter. If None (default),
                a StandardWithdrawalRouter is used (replicates the ordering
                previously inline in _simulate_distribution_year). Pass a
                custom router for testing or alternative sourcing strategies.
            income_calculator: Injectable IncomeStreamCalculator. If None
                (default), a StandardIncomeStreamCalculator is used (replicates
                the SS/pension/real-estate logic previously inline in
                _run_sequential). Pass a custom calculator for testing.
            rebalancer: Injectable Rebalancer. If None (default), a
                TargetWeightRebalancer is used (replicates the rebalance_vectorized
                call previously inline in _simulate_distribution_year). Pass a
                custom rebalancer for alternative allocation strategies.

        Raises:
            AgeValidationError: If retirement_age <= current_age or life_expectancy <= retirement_age
        """
        current_age = scenario.primary.current_age
        retirement_age = scenario.primary.retirement_age
        life_expectancy = scenario.primary.life_expectancy

        if life_expectancy <= current_age:
            raise AgeValidationError(
                f"Life expectancy ({life_expectancy}) must be greater than "
                f"current age ({current_age})."
            )

        self.scenario = scenario
        self.config = config

        # Apply configurable cache size
        global _CACHE_MAX_SIZE
        _CACHE_MAX_SIZE = config.cache_max_size

        # Initialize sub-engines using cached factories
        # These are reused across simulations with identical parameters
        filing_status_str = (
            scenario.filing_status.value
            if hasattr(scenario.filing_status, "value")
            else str(scenario.filing_status)
        )
        self.tax_engine = _get_cached_tax_engine(
            filing_status=filing_status_str,
            state=scenario.primary.state_of_residence,
            inflation_rate=scenario.inflation_rate,
        )

        self.rmd_calc_primary = _get_cached_rmd_calculator(
            scenario.primary.birth_date.year,
            beneficiary_is_spouse=scenario.spouse is not None,
            spouse_birth_year=scenario.spouse.birth_date.year
            if scenario.spouse
            else None,
        )
        if scenario.spouse:
            self.rmd_calc_spouse = _get_cached_rmd_calculator(
                scenario.spouse.birth_date.year,
                beneficiary_is_spouse=True,
                spouse_birth_year=scenario.primary.birth_date.year,
            )
            # Track spouse's proportional share of pre-tax accounts
            spouse_pretax = sum(
                a.balance
                for a in scenario.accounts
                if a.is_pretax and a.owner == "spouse"
            )
            total_pretax = scenario.pretax_balance
            self._spouse_pretax_ratio = (
                spouse_pretax / total_pretax if total_pretax > 0 else 0.0
            )
        else:
            self.rmd_calc_spouse = None
            self._spouse_pretax_ratio = 0.0

        self.ss_calc_primary = _get_cached_ss_calculator(
            birth_year=scenario.primary.birth_date.year,
            life_expectancy=scenario.primary.life_expectancy,
        )
        if scenario.spouse:
            self.ss_calc_spouse = _get_cached_ss_calculator(
                birth_year=scenario.spouse.birth_date.year,
                life_expectancy=scenario.spouse.life_expectancy,
            )
        else:
            self.ss_calc_spouse = None

        # Initialize return engine
        if scenario.return_model == ReturnModel.MONTE_CARLO:
            self.return_engine = MonteCarloEngine(
                mean=scenario.expected_return,
                std_dev=scenario.return_std_dev,
                seed=config.random_seed,
            )
        else:
            self.return_engine = HistoricalEngine(
                use_provided_data=(
                    scenario.return_model == ReturnModel.PROVIDED_PROJECTIONS
                )
            )

        # Withdrawal strategy
        strategy_map = {
            WithdrawalStrategy.FIXED_PERCENTAGE: WithdrawalStrategyType.FIXED_PERCENTAGE,
            WithdrawalStrategy.FIXED_DOLLAR: WithdrawalStrategyType.FIXED_DOLLAR,
            WithdrawalStrategy.DYNAMIC_PERCENTAGE: WithdrawalStrategyType.DYNAMIC_PERCENTAGE,
            WithdrawalStrategy.GUARDRAILS: WithdrawalStrategyType.GUARDRAILS,
            WithdrawalStrategy.VARIABLE_PERCENTAGE: WithdrawalStrategyType.VARIABLE_PERCENTAGE,
        }
        strategy_type = strategy_map.get(
            scenario.withdrawal_strategy, WithdrawalStrategyType.FIXED_PERCENTAGE
        )

        if strategy_type == WithdrawalStrategyType.FIXED_PERCENTAGE:
            self.withdrawal_strategy = FixedPercentageStrategy(
                withdrawal_rate=scenario.withdrawal_rate
            )
        elif strategy_type == WithdrawalStrategyType.FIXED_DOLLAR:
            self.withdrawal_strategy = get_withdrawal_strategy(
                strategy_type,
                annual_amount=scenario.annual_expenses,
            )
        elif strategy_type == WithdrawalStrategyType.VARIABLE_PERCENTAGE:
            self.withdrawal_strategy = VariablePercentageStrategy(
                life_expectancy=scenario.primary.life_expectancy
            )
        else:
            self.withdrawal_strategy = get_withdrawal_strategy(strategy_type)

        # Roth conversion settings (applies to all strategies)
        self.roth_conversion_enabled = getattr(
            scenario, "roth_conversion_strategy", False
        )
        self.roth_conversion_limit = getattr(scenario, "roth_conversion_limit", 50000)
        self.roth_conversion_start_age = getattr(
            scenario, "roth_conversion_start_age", None
        )
        self.roth_conversion_end_age = getattr(
            scenario, "roth_conversion_end_age", None
        )

        # Pre-calculate inflation array once (used across all simulation methods)
        # This avoids recalculating the same cumulative inflation for every chunk
        self._n_years = self._calculate_simulation_years()
        self._inflation_cumulative = np.cumprod(
            np.concatenate(
                [[1], np.full(self._n_years - 1, 1 + scenario.inflation_rate)]
            )
        )

        # Pre-compute risk zone lookup (invariant across simulations)
        self._in_risk_zone = [
            identify_risk_zone(current_age + y, retirement_age)["in_risk_zone"]
            for y in range(self._n_years)
        ]

        # Pre-compute initial allocation proportions for rebalancing
        init_total = sum(a.balance for a in scenario.accounts)
        if init_total > 0:
            self._init_pretax_pct = (
                sum(
                    a.balance
                    for a in scenario.accounts
                    if a.account_type.value in ("traditional_401k", "traditional_ira")
                )
                / init_total
            )
            self._init_roth_pct = (
                sum(
                    a.balance
                    for a in scenario.accounts
                    if a.account_type.value in ("roth_ira", "roth_401k")
                )
                / init_total
            )
            self._init_taxable_pct = (
                sum(
                    a.balance
                    for a in scenario.accounts
                    if a.account_type.value == "taxable_brokerage"
                )
                / init_total
            )
            self._init_hsa_pct = (
                sum(
                    a.balance
                    for a in scenario.accounts
                    if a.account_type.value == "hsa"
                )
                / init_total
            )
        else:
            self._init_pretax_pct = self._init_roth_pct = self._init_taxable_pct = (
                self._init_hsa_pct
            ) = 0.25

        # Cache account-type groupings for expense ratio calculation
        self._pretax_accounts = [
            a
            for a in scenario.accounts
            if a.account_type
            in (AccountType.TRADITIONAL_401K, AccountType.TRADITIONAL_IRA)
        ]
        self._roth_accounts = [
            a
            for a in scenario.accounts
            if a.account_type in (AccountType.ROTH_401K, AccountType.ROTH_IRA)
        ]
        self._taxable_accounts = [
            a
            for a in scenario.accounts
            if a.account_type == AccountType.TAXABLE_BROKERAGE
        ]
        self._hsa_accounts = [
            a for a in scenario.accounts if a.account_type == AccountType.HSA
        ]

        # Correlated multi-asset return generator (Cholesky decomposition)
        self._return_generator = CorrelatedReturnGenerator(seed=config.random_seed)

        # Stochastic inflation model (AR(1) process)
        self._inflation_model = StochasticInflationModel(
            mean=scenario.inflation_rate,
            seed=(config.random_seed + 1) if config.random_seed is not None else None,
        )

        # Annual rebalancing toward initial account-type allocation
        self._rebalance_config = RebalanceConfig(
            frequency=RebalanceFrequency.ANNUAL,
            drift_threshold=getattr(scenario, "rebalance_drift_threshold", 0.05),
            tax_aware=True,
        )

        # Glide path calculator (if enabled)
        self._glide_path_calculator = None
        if getattr(scenario, "use_institutional_glide_path", False):
            from retire.engine.glide_paths import (
                select_glide_path,
            )
            from retire.models.scenario import (
                GlidePathPhilosophy as ScenarioGlidePathPhilosophy,
            )

            # Map scenario philosophy to glide path params
            philosophy = getattr(
                scenario, "glide_path_philosophy", ScenarioGlidePathPhilosophy.THROUGH
            )
            risk_tolerance = getattr(scenario, "risk_tolerance", "moderate")

            # Map philosophy enum to investor profile
            profile_map = {
                ScenarioGlidePathPhilosophy.TO: "conservative",
                ScenarioGlidePathPhilosophy.THROUGH: "moderate",
                ScenarioGlidePathPhilosophy.EXTENDED_THROUGH: "aggressive",
                ScenarioGlidePathPhilosophy.RISING_EQUITY: "rising_equity",
                ScenarioGlidePathPhilosophy.STATIC: "moderate",
            }
            investor_profile = profile_map.get(philosophy, str(risk_tolerance).lower())

            self._glide_path_calculator = select_glide_path(
                investor_profile=investor_profile,
                retirement_age=scenario.primary.retirement_age,
            )

        # CAPE-adjusted withdrawal rate
        self._cape_adjusted_rate = None
        if getattr(scenario, "use_cape_adjustment", False):
            current_cape = getattr(scenario, "current_cape_ratio", None)
            if current_cape is not None:
                from retire.engine.risk_metrics import (
                    calculate_cape_adjusted_withdrawal_rate,
                )

                cape_result = calculate_cape_adjusted_withdrawal_rate(
                    base_rate=scenario.withdrawal_rate,
                    current_cape=current_cape,
                )
                self._cape_adjusted_rate = cape_result.adjusted_withdrawal_rate

        # Risk metrics configuration
        self._calculate_risk_metrics = getattr(scenario, "calculate_risk_metrics", True)
        self._run_stress_tests = getattr(scenario, "run_stress_tests", False)

        # Annuity strategy configuration
        self._annuity_strategy = getattr(scenario, "annuity_strategy", None)
        self._essential_expenses_ratio = getattr(
            scenario, "essential_expenses_ratio", 0.60
        )
        self._target_floor_coverage = getattr(scenario, "target_floor_coverage", 0.30)

        # Pre-calculate annuity income if using income floor strategy
        self._annuity_income = 0.0
        if self._annuity_strategy is not None:
            from retire.models.scenario import AnnuityStrategy

            if (
                self._annuity_strategy == AnnuityStrategy.INCOME_FLOOR
                or self._annuity_strategy == AnnuityStrategy.LIFEPATH_PAYCHECK
            ):
                try:
                    from retire.engine.annuity_integration import (
                        LifetimeIncomeCalculator,
                    )

                    calc = LifetimeIncomeCalculator()

                    # Calculate target income based on strategy
                    annual_spending = scenario.annual_expenses
                    if self._annuity_strategy == AnnuityStrategy.INCOME_FLOOR:
                        # Cover essential expenses
                        target_income = annual_spending * self._essential_expenses_ratio
                    else:  # LIFEPATH_PAYCHECK
                        # Cover target floor percentage
                        target_income = annual_spending * self._target_floor_coverage

                    # Get payout rate at retirement age
                    payout_rate = calc.calculate_payout_rate(
                        start_age=scenario.primary.retirement_age,
                        gender="male",  # Could be made configurable
                        inflation_adjusted=False,
                    )

                    # Calculate required premium and set annuity income
                    # Only set annuity income if portfolio can afford it
                    premium_needed = target_income / payout_rate
                    if premium_needed <= scenario.total_balance * 0.30:
                        # Can afford to annuitize up to 30% of portfolio
                        self._annuity_income = target_income
                        logger.info(
                            "Annuity income floor: $%.0f/year (%.0f%% of spending)",
                            self._annuity_income,
                            self._annuity_income / annual_spending * 100,
                        )
                except Exception as e:
                    logger.warning("Failed to calculate annuity income: %s", e)
                    self._annuity_income = 0.0

        # Dividend yield parameters (blended portfolio yield)
        self._dividend_yield = getattr(scenario, "dividend_yield", 0.02)
        self._qualified_dividend_pct = getattr(scenario, "qualified_dividend_pct", 0.60)

        # Filing status string for FICA
        self._filing_status_str = (
            scenario.filing_status.value
            if hasattr(scenario.filing_status, "value")
            else str(scenario.filing_status)
        )

        # P4.2a: Injected ReturnGenerator (dependency injection).
        # If the caller supplied one, use it directly; otherwise build the default
        # based on config.dynamics_model (preserves all existing dispatch logic).
        if return_generator is not None:
            self._active_return_generator: ReturnGenerator = return_generator
        else:
            dynamics = config.dynamics_model
            if dynamics and dynamics != "none":
                self._active_return_generator = EnhancedDynamicsReturnGenerator(
                    dynamics_key=dynamics,
                    use_evt=config.use_evt,
                    seed=config.random_seed,
                )
            else:
                self._active_return_generator = CorrelatedPortfolioReturnGenerator(
                    seed=config.random_seed,
                    glide_path_calculator=self._glide_path_calculator,
                    use_antithetic=config.use_antithetic_variates,
                )

        # P4.2b: Injected TaxApplier (dependency injection).
        # If the caller supplied one, use it directly; otherwise build the default
        # StandardTaxApplier wrapping the already-cached TaxEngine instance.
        if tax_applier is not None:
            self._tax_applier: TaxApplier = tax_applier
        else:
            self._tax_applier = StandardTaxApplier(self.tax_engine)

        # P4.2c: Injected WithdrawalRouter (dependency injection).
        # If the caller supplied one, use it directly; otherwise use the default
        # StandardWithdrawalRouter which replicates the ordering previously inline
        # in _simulate_distribution_year (preserves existing behaviour).
        if withdrawal_router is not None:
            self._withdrawal_router: WithdrawalRouter = withdrawal_router
        else:
            self._withdrawal_router = StandardWithdrawalRouter()

        # P4.2d: Injected IncomeStreamCalculator (dependency injection).
        # If the caller supplied one, use it directly; otherwise build the default
        # StandardIncomeStreamCalculator using the already-cached SS calculators
        # (preserves existing behaviour of the inline SS/pension/RE code).
        if income_calculator is not None:
            self._income_calculator: IncomeStreamCalculator = income_calculator
        else:
            self._income_calculator = StandardIncomeStreamCalculator(
                ss_calc_primary=self.ss_calc_primary,
                ss_calc_spouse=self.ss_calc_spouse,
            )

        # P4.2d: Injected Rebalancer (dependency injection).
        # If the caller supplied one, use it directly; otherwise build the default
        # TargetWeightRebalancer which replicates the rebalance_vectorized call
        # previously inline in _simulate_distribution_year (preserves behaviour).
        if rebalancer is not None:
            self._rebalancer: Rebalancer = rebalancer
        else:
            self._rebalancer = TargetWeightRebalancer(
                initial_pretax_pct=self._init_pretax_pct,
                initial_roth_pct=self._init_roth_pct,
                initial_taxable_pct=self._init_taxable_pct,
                initial_hsa_pct=self._init_hsa_pct,
                config=self._rebalance_config,
            )

    @cache_simulation_result
    def run(self) -> SimulationResult:
        """
        Run all simulations and aggregate results.

        Results are cached when random_seed is set for deterministic runs.

        Returns:
            SimulationResult with success rates and percentile data
        """
        n_sims = self.config.num_simulations
        n_years = self._calculate_simulation_years()

        # Pre-flight memory check
        from retire.engine.memory_guardrails import check_memory_budget

        n_workers = NUM_WORKERS if self.config.use_parallel and n_sims >= 50000 else 1
        ok, message, max_safe = check_memory_budget(n_sims, n_years, n_workers)
        if not ok:
            logger.warning(f"Memory check: {message}")
            if max_safe < n_sims:
                logger.warning(
                    f"Auto-reducing simulations from {n_sims:,} to {max_safe:,}"
                )
                n_sims = max_safe
                self.config.num_simulations = n_sims

        # Report initialization progress
        if self.config.progress_callback:
            self.config.progress_callback("initializing", 0, n_sims, 0)

        # Use chunked processing for very large simulations (> 1M) to manage memory
        if n_sims > 1_000_000:
            return self._run_chunked(n_sims, n_years)

        # Use parallel processing for medium-large simulations
        if self.config.use_parallel and n_sims >= 50000:
            return self._run_parallel(n_sims, n_years)

        return self._run_sequential(n_sims, n_years)

    def _run_chunked(self, n_sims: int, n_years: int) -> SimulationResult:
        """Run very large simulations in memory-efficient chunks.

        For simulations > 1M, we process in chunks to avoid memory issues.
        Pre-allocates full arrays and copies each chunk directly into them,
        eliminating the 2× memory peak that np.vstack would cause.

        IMPORTANT: Each chunk generates DISTINCT random returns because:
        1. The MonteCarloEngine's RNG state advances with each call
        2. We generate fresh random numbers for each chunk
        3. No random values are reused between chunks
        """
        import gc

        chunk_size = 500_000
        num_chunks = (n_sims + chunk_size - 1) // chunk_size

        # Pre-allocate full arrays — no vstack needed
        pretax = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        roth = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        taxable = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        hsa = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        withdrawals = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        taxes = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        federal_taxes = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        state_taxes = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        ss_income = np.zeros((n_sims, n_years), dtype=np.float32, order="F")

        processed = 0

        for chunk_idx in range(num_chunks):
            actual_size = min(chunk_size, n_sims - processed)

            chunk_returns = self._generate_returns(actual_size, n_years)

            chunk_result = self._run_chunk_simulation_with_progress(
                chunk_returns,
                n_years,
                chunk_idx,
                num_chunks,
                processed,
                n_sims,
            )

            # Copy directly into pre-allocated arrays (no vstack)
            end = processed + actual_size
            pretax[processed:end] = chunk_result["pretax"]
            roth[processed:end] = chunk_result["roth"]
            taxable[processed:end] = chunk_result["taxable"]
            hsa[processed:end] = chunk_result["hsa"]
            withdrawals[processed:end] = chunk_result["withdrawals"]
            taxes[processed:end] = chunk_result["taxes"]
            federal_taxes[processed:end] = chunk_result["federal_taxes"]
            state_taxes[processed:end] = chunk_result["state_taxes"]
            ss_income[processed:end] = chunk_result["ss_income"]

            # Free chunk memory immediately
            del chunk_result, chunk_returns
            gc.collect()

            processed += actual_size

        # Report aggregation phase
        if self.config.progress_callback:
            self.config.progress_callback("aggregating", n_sims, n_sims, 85)

        total_balances = pretax + roth + taxable + hsa

        return self._build_result(
            total_balances=total_balances,
            pretax=pretax,
            roth=roth,
            taxable=taxable,
            hsa=hsa,
            withdrawals=withdrawals,
            taxes=taxes,
            federal_taxes=federal_taxes,
            state_taxes=state_taxes,
            ss_income=ss_income,
            n_years=n_years,
        )

    def _simulate_year(
        self,
        year_idx: int,
        returns: NDArray,
        current_age: int,
        pretax: NDArray,
        roth: NDArray,
        taxable: NDArray,
        hsa: NDArray,
        withdrawals: NDArray,
        taxes: NDArray,
        federal_taxes: NDArray,
        state_taxes: NDArray,
        ss_income: NDArray,
        cost_basis: NDArray,
        inflation_cumulative: NDArray,
        retirement_start_balance: Optional[NDArray],
        prior_withdrawal: NDArray,
        extra_withdrawal_adjustment: float = 0.0,
        extra_ss_addition: float = 0.0,
    ) -> tuple[NDArray, Optional[NDArray]]:
        """Simulate a single year of accumulation or distribution.

        Core year-step logic shared by all simulation entry-points.  Updates the
        balance / withdrawal / tax arrays **in-place** for ``year_idx`` and
        returns ``(cost_basis, retirement_start_balance)`` so the caller can
        feed them back into the next iteration.

        Args:
            extra_withdrawal_adjustment: Added to withdrawal target before
                gross-up (e.g. healthcare + debt - real-estate income).  Only
                used by ``_run_sequential``.
            extra_ss_addition: Added to both the SS figure and to
                ``ss_income`` (e.g. income-stream totals).  Only used by
                ``_run_sequential``.
        """
        age = current_age + year_idx
        is_retired = age >= self.scenario.primary.retirement_age
        is_receiving_ss = age >= self.scenario.primary.ss_claiming_age

        # Sequence-of-returns risk: adjust returns during the
        # critical 10-year post-retirement window
        if is_retired:
            if self._in_risk_zone[year_idx]:
                retirement_year_local = year_idx - (
                    self.scenario.primary.retirement_age - current_age
                )
                returns[:, year_idx] = sequence_risk_adjusted_returns(
                    returns[:, year_idx],
                    years_since_retirement=max(0, retirement_year_local),
                    decay_constant=getattr(
                        self.scenario, "sequence_risk_decay_constant", 7.0
                    ),
                )

        year_return = returns[:, year_idx]

        prev_pretax = pretax[:, year_idx - 1]
        prev_roth = roth[:, year_idx - 1]
        prev_taxable = taxable[:, year_idx - 1]
        prev_hsa = hsa[:, year_idx - 1]
        prev_total = prev_pretax + prev_roth + prev_taxable + prev_hsa

        if is_retired and retirement_start_balance is None:
            retirement_start_balance = prev_total.copy()

        if not is_retired:
            # ACCUMULATION PHASE
            new_pretax, new_roth, new_taxable, new_hsa, new_cost_basis = (
                self._simulate_accumulation_year(
                    prev_pretax,
                    prev_roth,
                    prev_taxable,
                    prev_hsa,
                    cost_basis,
                    year_return,
                    age,
                )
            )
            withdrawals[:, year_idx] = 0
            taxes[:, year_idx] = 0
        else:
            # DISTRIBUTION PHASE
            ss = self._calculate_ss_benefit(age) if is_receiving_ss else 0
            ss_income[:, year_idx] = ss

            if extra_ss_addition:
                ss_income[:, year_idx] += extra_ss_addition
                ss += extra_ss_addition

            # RMD (primary + spousal) — skip for ages below 73 (SECURE 2.0)
            if age >= 73:
                rmd = self.rmd_calc_primary.calculate_vectorized(
                    age, prev_pretax * (1 - self._spouse_pretax_ratio)
                )
                if self.rmd_calc_spouse is not None and self.scenario.spouse:
                    spouse_age = age + (
                        self.scenario.spouse.birth_date.year
                        - self.scenario.primary.birth_date.year
                    )
                    if spouse_age >= 73:
                        spouse_rmd = self.rmd_calc_spouse.calculate_vectorized(
                            spouse_age, prev_pretax * self._spouse_pretax_ratio
                        )
                        rmd = rmd + spouse_rmd
            else:
                rmd = np.zeros_like(prev_pretax)

            retirement_year = year_idx - (
                self.scenario.primary.retirement_age - current_age
            )

            # Withdrawal target calculation (strategy-specific)
            if isinstance(self.withdrawal_strategy, VariablePercentageStrategy):
                target_array = self.withdrawal_strategy.calculate_withdrawal_vectorized(
                    portfolio_balance=prev_total,
                    initial_balance=(
                        retirement_start_balance
                        if retirement_start_balance is not None
                        else prev_total
                    ),
                    year=retirement_year,
                    current_age=age,
                )
            elif isinstance(self.withdrawal_strategy, FixedPercentageStrategy):
                initial_balance_array = (
                    retirement_start_balance
                    if retirement_start_balance is not None
                    else prev_total
                )
                base_withdrawal = (
                    initial_balance_array * self.withdrawal_strategy.withdrawal_rate
                )
                target_array = (
                    base_withdrawal
                    * inflation_cumulative[year_idx]
                    / inflation_cumulative[
                        max(0, self.scenario.primary.retirement_age - current_age)
                    ]
                )
                target_array = np.minimum(target_array, prev_total)
            else:
                target_array = self.withdrawal_strategy.calculate_withdrawal_vectorized(
                    portfolio_balance=prev_total,
                    initial_balance=(
                        retirement_start_balance
                        if retirement_start_balance is not None
                        else prev_total
                    ),
                    year=retirement_year,
                    prior_withdrawal=prior_withdrawal,
                )

            # Apply extra withdrawal adjustment (debt, healthcare, real estate)
            if extra_withdrawal_adjustment:
                target_array = target_array + extra_withdrawal_adjustment

            # Gross up withdrawals to cover taxes
            estimated_tax_rate = self._estimate_effective_tax_rate(target_array, ss)
            gross_up_factor = np.minimum(1 / (1 - estimated_tax_rate), 1.5)
            grossed_up_target = target_array * gross_up_factor

            # Subtract guaranteed income from target withdrawal:
            # - Social Security (ss)
            # - Annuity income floor (if configured)
            guaranteed_income = ss
            if self._annuity_income > 0:
                # Add annuity income to guaranteed income
                # This reduces how much we need to withdraw from portfolio
                guaranteed_income = guaranteed_income + self._annuity_income

            target_array = np.maximum(grossed_up_target - guaranteed_income, rmd)

            (
                new_pretax,
                new_roth,
                new_taxable,
                new_hsa,
                new_cost_basis,
                withdrawn,
                federal_tax,
                state_tax,
            ) = self._simulate_distribution_year(
                prev_pretax,
                prev_roth,
                prev_taxable,
                prev_hsa,
                cost_basis,
                target_array,
                rmd,
                ss,
                year_return,
                year_idx,
            )

            withdrawals[:, year_idx] = withdrawn
            taxes[:, year_idx] = federal_tax + state_tax
            federal_taxes[:, year_idx] = federal_tax
            state_taxes[:, year_idx] = state_tax
            prior_withdrawal[:] = withdrawn

        pretax[:, year_idx] = new_pretax
        roth[:, year_idx] = new_roth
        taxable[:, year_idx] = new_taxable
        hsa[:, year_idx] = new_hsa

        return new_cost_basis, retirement_start_balance

    def _run_chunk_simulation_with_progress(
        self,
        returns: NDArray,
        n_years: int,
        chunk_idx: int,
        num_chunks: int,
        processed_sims: int,
        total_sims: int,
    ) -> dict:
        """Run simulation for a chunk with year-by-year progress updates.

        This version reports progress during the year loop for better UI feedback.
        """
        n_chunk = returns.shape[0]
        current_year = date.today().year
        progress_callback = self.config.progress_callback

        # Initialize balance arrays
        pretax = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        roth = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        taxable = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        hsa = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")

        # Set initial balances
        pretax[:, 0] = self.scenario.pretax_balance
        roth[:, 0] = self.scenario.roth_balance
        taxable[:, 0] = self.scenario.taxable_balance
        hsa[:, 0] = self.scenario.hsa_balance

        # Cost basis tracking
        cost_basis = np.full(n_chunk, self._initial_cost_basis(), dtype=np.float32)

        # Track withdrawals and taxes
        withdrawals = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        taxes = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        federal_taxes = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        state_taxes = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        ss_income = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")

        # Use pre-calculated inflation array
        inflation_cumulative = self._inflation_cumulative

        retirement_start_balance = None
        prior_withdrawal = np.zeros(n_chunk, dtype=np.float32)
        current_age = self.scenario.primary.current_age

        for year_idx in range(1, n_years):
            # Report year-by-year progress within chunk
            if progress_callback is not None:
                chunk_base_percent = (chunk_idx / num_chunks) * 80
                year_percent_in_chunk = (year_idx / n_years) * (80 / num_chunks)
                total_percent = chunk_base_percent + year_percent_in_chunk
                progress_callback("simulating", year_idx, n_years, total_percent)

            cost_basis, retirement_start_balance = self._simulate_year(
                year_idx=year_idx,
                returns=returns,
                current_age=current_age,
                pretax=pretax,
                roth=roth,
                taxable=taxable,
                hsa=hsa,
                withdrawals=withdrawals,
                taxes=taxes,
                federal_taxes=federal_taxes,
                state_taxes=state_taxes,
                ss_income=ss_income,
                cost_basis=cost_basis,
                inflation_cumulative=inflation_cumulative,
                retirement_start_balance=retirement_start_balance,
                prior_withdrawal=prior_withdrawal,
            )

        return {
            "pretax": pretax,
            "roth": roth,
            "taxable": taxable,
            "hsa": hsa,
            "withdrawals": withdrawals,
            "taxes": taxes,
            "federal_taxes": federal_taxes,
            "state_taxes": state_taxes,
            "ss_income": ss_income,
            "total_balances": pretax + roth + taxable + hsa,
        }

    def _run_parallel(self, n_sims: int, n_years: int) -> SimulationResult:
        """Run simulations using multiprocessing for parallel execution.

        Splits the simulation work across multiple CPU cores using
        ProcessPoolExecutor. Each worker process gets a distinct random seed
        derived from the base seed for reproducibility.

        NumPy releases the GIL during computation, so multiprocessing provides
        near-linear speedup for large simulation counts.

        Args:
            n_sims: Total number of simulations to run
            n_years: Number of years per simulation

        Returns:
            Aggregated SimulationResult from all workers
        """
        from concurrent.futures import ProcessPoolExecutor

        # Scale workers based on simulation count (don't spawn 8 workers for 50k sims)
        num_workers = min(NUM_WORKERS, max(1, n_sims // 10_000))
        chunk_size = n_sims // num_workers
        remainder = n_sims % num_workers

        # Serialize scenario and config for worker processes
        scenario_dict = self.scenario.model_dump(mode="json")
        config_dict = {
            "num_simulations": chunk_size,  # Will be overridden per-worker
            "random_seed": self.config.random_seed,
            "use_antithetic_variates": self.config.use_antithetic_variates,
            "calculate_modern_metrics": False,  # Workers don't need this
            "use_parallel": False,  # Workers run sequentially
            "chunk_size": self.config.chunk_size,
            "dynamics_model": self.config.dynamics_model,
            "use_evt": self.config.use_evt,
            "use_historical": self.config.use_historical,
            "cache_max_size": 1,  # Minimal cache in workers
        }

        futures = []
        with ProcessPoolExecutor(max_workers=num_workers) as executor:
            for i in range(num_workers):
                # Distribute remainder across first few workers
                size = chunk_size + (1 if i < remainder else 0)
                # Each worker gets a unique seed derived from base seed
                worker_seed = (
                    self.config.random_seed + i + 1
                    if self.config.random_seed is not None
                    else None
                )
                futures.append(
                    executor.submit(
                        _parallel_worker,
                        scenario_dict,
                        config_dict,
                        size,
                        worker_seed,
                        n_years,
                    )
                )

        # Collect results from all workers
        results_list = [f.result() for f in futures]

        # Aggregate chunk results into final result
        return self._aggregate_chunk_results(results_list, n_years)

    def _run_chunk_simulation(
        self,
        returns: NDArray,
        n_years: int,
    ) -> dict:
        """Run simulation for a chunk of simulations.

        This is designed to be called in parallel.
        Returns a dict containing all arrays needed for result aggregation.
        """
        n_chunk = returns.shape[0]
        current_year = date.today().year

        # Initialize balance arrays
        pretax = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        roth = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        taxable = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        hsa = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")

        # Set initial balances
        pretax[:, 0] = self.scenario.pretax_balance
        roth[:, 0] = self.scenario.roth_balance
        taxable[:, 0] = self.scenario.taxable_balance
        hsa[:, 0] = self.scenario.hsa_balance

        # Cost basis tracking
        cost_basis = np.full(n_chunk, self._initial_cost_basis(), dtype=np.float32)

        # Track withdrawals and taxes
        withdrawals = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        taxes = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        federal_taxes = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        state_taxes = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")
        ss_income = np.zeros((n_chunk, n_years), dtype=np.float32, order="F")

        # Use pre-calculated inflation array
        inflation_cumulative = self._inflation_cumulative

        retirement_start_balance = None
        prior_withdrawal = np.zeros(n_chunk, dtype=np.float32)
        current_age = self.scenario.primary.current_age

        for year_idx in range(1, n_years):
            cost_basis, retirement_start_balance = self._simulate_year(
                year_idx=year_idx,
                returns=returns,
                current_age=current_age,
                pretax=pretax,
                roth=roth,
                taxable=taxable,
                hsa=hsa,
                withdrawals=withdrawals,
                taxes=taxes,
                federal_taxes=federal_taxes,
                state_taxes=state_taxes,
                ss_income=ss_income,
                cost_basis=cost_basis,
                inflation_cumulative=inflation_cumulative,
                retirement_start_balance=retirement_start_balance,
                prior_withdrawal=prior_withdrawal,
            )

        return {
            "pretax": pretax,
            "roth": roth,
            "taxable": taxable,
            "hsa": hsa,
            "withdrawals": withdrawals,
            "taxes": taxes,
            "federal_taxes": federal_taxes,
            "state_taxes": state_taxes,
            "ss_income": ss_income,
        }

    def _aggregate_chunk_results(
        self,
        results_list: list[dict],
        n_years: int,
    ) -> SimulationResult:
        """Aggregate results from parallel chunk simulations."""
        # Concatenate all arrays from chunks
        pretax = np.vstack([r["pretax"] for r in results_list])
        roth = np.vstack([r["roth"] for r in results_list])
        taxable = np.vstack([r["taxable"] for r in results_list])
        hsa = np.vstack([r["hsa"] for r in results_list])
        withdrawals = np.vstack([r["withdrawals"] for r in results_list])
        taxes = np.vstack([r["taxes"] for r in results_list])
        federal_taxes = np.vstack([r["federal_taxes"] for r in results_list])
        state_taxes = np.vstack([r["state_taxes"] for r in results_list])
        ss_income = np.vstack([r["ss_income"] for r in results_list])

        # Free chunk list now that arrays are aggregated
        del results_list

        total_balances = pretax + roth + taxable + hsa

        return self._build_result(
            total_balances=total_balances,
            pretax=pretax,
            roth=roth,
            taxable=taxable,
            hsa=hsa,
            withdrawals=withdrawals,
            taxes=taxes,
            federal_taxes=federal_taxes,
            state_taxes=state_taxes,
            ss_income=ss_income,
            n_years=n_years,
        )

    def _run_sequential(self, n_sims: int, n_years: int) -> SimulationResult:
        """Run simulations sequentially (current implementation)."""
        current_year = date.today().year

        # Initialize balance arrays (n_simulations x n_years)
        pretax = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        roth = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        taxable = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        hsa = np.zeros((n_sims, n_years), dtype=np.float32, order="F")

        # Set initial balances
        pretax[:, 0] = self.scenario.pretax_balance
        roth[:, 0] = self.scenario.roth_balance
        taxable[:, 0] = self.scenario.taxable_balance
        hsa[:, 0] = self.scenario.hsa_balance

        # Cost basis tracking for taxable accounts
        cost_basis = np.full(n_sims, self._initial_cost_basis(), dtype=np.float32)

        # Track withdrawals and taxes
        withdrawals = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        taxes = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        federal_taxes = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        state_taxes = np.zeros((n_sims, n_years), dtype=np.float32, order="F")
        ss_income = np.zeros((n_sims, n_years), dtype=np.float32, order="F")

        # Generate returns for all simulations
        returns = self._generate_returns(n_sims, n_years)

        # Generate stochastic inflation paths (per-simulation, AR(1) process)
        stochastic_inflation_rates = self._inflation_model.generate(
            n_simulations=n_sims,
            n_years=n_years,
            initial_inflation=self.scenario.inflation_rate,
        )
        # Use mean across simulations for deterministic-API compatibility
        # (the _simulate_year methods use inflation_cumulative as a 1-D array)
        mean_inflation = np.mean(stochastic_inflation_rates, axis=0)
        inflation_cumulative = np.cumprod(1 + mean_inflation)
        inflation_cumulative = np.concatenate([[1.0], inflation_cumulative[:-1]])

        # FICA tracking during accumulation
        fica_total_by_year = np.zeros(n_years)

        # Track the portfolio balance at retirement start
        # This is per-simulation since each sim has different growth
        retirement_start_balance = None  # Will be set when retirement begins

        # Prior withdrawal for dynamic strategies
        prior_withdrawal = np.zeros(n_sims, dtype=np.float32)

        # Year-by-year simulation
        current_age = self.scenario.primary.current_age
        progress_callback = self.config.progress_callback

        for year_idx in range(1, n_years):
            if progress_callback is not None:
                percent_complete = (year_idx / n_years) * 80
                progress_callback("simulating", year_idx, n_years, percent_complete)

            age = current_age + year_idx
            is_retired = age >= self.scenario.primary.retirement_age

            # FICA payroll-tax deduction during accumulation
            if not is_retired:
                total_contrib = sum(
                    a.annual_contribution
                    for a in self.scenario.accounts
                    if a.owner == "primary"
                )
                if total_contrib > 0:
                    fica_result = calculate_fica(
                        gross_wages=total_contrib
                        * 3,  # Approximate gross from contributions
                        filing_status=self._filing_status_str,
                        year_offset=year_idx,
                        inflation_rate=self.scenario.inflation_rate,
                    )
                    fica_total_by_year[year_idx] = fica_result.total_employee

            extra_withdrawal_adjustment = 0.0
            extra_ss_addition = 0.0
            sale_proceeds_credit = 0.0

            if is_retired:
                # P4.2d: Delegate income computation to injected IncomeStreamCalculator.
                # Previously inline loops (income_streams, real_estate annual_cash_flow)
                # are now encapsulated in StandardIncomeStreamCalculator.
                cumulative_inf = float(inflation_cumulative[year_idx]) - 1.0
                _income = self._income_calculator.compute_year_income(
                    age, self.scenario, cumulative_inf
                )
                ordinary_stream_income = _income["ordinary"]
                cap_gains_stream_income = _income["capital_gains"]
                tax_free_stream_income = _income["tax_free"]

                total_stream_income = (
                    ordinary_stream_income
                    + cap_gains_stream_income
                    + tax_free_stream_income
                )
                extra_ss_addition = total_stream_income

                real_estate_net = _income["real_estate"]
                # TODO(P4.2e): sale proceeds mutate taxable[:, year_idx] and
                # require cross-year array state; extracting them into the
                # IncomeStreamCalculator is deferred to the next phase.
                for prop in self.scenario.real_estate:
                    planned_sale_age = getattr(prop, "planned_sale_age", None)
                    if planned_sale_age is not None and age == planned_sale_age:
                        sale_proceeds_credit = getattr(prop, "net_sale_proceeds", 0.0)
                        real_estate_net -= getattr(prop, "annual_cash_flow", 0.0)

                annual_debt_payments = 0.0
                for debt in self.scenario.debts:
                    payoff_date = getattr(debt, "payoff_date", None)
                    sim_date = date(date.today().year + year_idx, 1, 1)
                    if payoff_date and sim_date > payoff_date:
                        continue
                    monthly = float(getattr(debt, "total_monthly_payment", 0))
                    annual_debt_payments += monthly * 12

                annual_healthcare = 0.0
                if self.scenario.healthcare_config is not None:
                    try:
                        from retire.models.healthcare import HealthcareCostEngine

                        hc_engine = HealthcareCostEngine(
                            self.scenario.healthcare_config
                        )
                        base_ss = _income["social_security"]
                        estimated_magi = base_ss + total_stream_income
                        estimated_magi += float(
                            np.median(withdrawals[:, max(0, year_idx - 1)])
                        )
                        estimated_magi += real_estate_net + total_stream_income
                        hc_result = hc_engine.calculate_annual_cost(
                            age=age,
                            magi=estimated_magi,
                        )
                        annual_healthcare = hc_result.get("total", 0.0)
                    except Exception as e:
                        logger.warning(
                            "Healthcare cost calculation failed for age %d: %s", age, e
                        )

                additional_expenses = annual_debt_payments + annual_healthcare
                income_offset = real_estate_net
                extra_withdrawal_adjustment = additional_expenses - income_offset

            cost_basis, retirement_start_balance = self._simulate_year(
                year_idx=year_idx,
                returns=returns,
                current_age=current_age,
                pretax=pretax,
                roth=roth,
                taxable=taxable,
                hsa=hsa,
                withdrawals=withdrawals,
                taxes=taxes,
                federal_taxes=federal_taxes,
                state_taxes=state_taxes,
                ss_income=ss_income,
                cost_basis=cost_basis,
                inflation_cumulative=inflation_cumulative,
                retirement_start_balance=retirement_start_balance,
                prior_withdrawal=prior_withdrawal,
                extra_withdrawal_adjustment=extra_withdrawal_adjustment,
                extra_ss_addition=extra_ss_addition,
            )

            if sale_proceeds_credit:
                taxable[:, year_idx] += sale_proceeds_credit

        # Calculate results
        total_balances = pretax + roth + taxable + hsa
        return self._build_result(
            total_balances=total_balances,
            pretax=pretax,
            roth=roth,
            taxable=taxable,
            hsa=hsa,
            withdrawals=withdrawals,
            taxes=taxes,
            federal_taxes=federal_taxes,
            state_taxes=state_taxes,
            ss_income=ss_income,
            n_years=n_years,
        )

    def _calculate_simulation_years(self) -> int:
        """Calculate number of years to simulate."""
        current_age = self.scenario.primary.current_age
        end_age = self.scenario.primary.life_expectancy
        return end_age - current_age + 1

    def _initial_cost_basis(self) -> float:
        """Get initial cost basis for taxable accounts."""
        for account in self.scenario.accounts:
            if account.account_type == AccountType.TAXABLE_BROKERAGE:
                return account.cost_basis
        return 0

    def _calculate_weighted_expense_ratio(
        self,
        pretax_balance: float = 0.0,
        roth_balance: float = 0.0,
        taxable_balance: float = 0.0,
        hsa_balance: float = 0.0,
    ) -> float:
        """Calculate portfolio-weighted average expense ratio.

        If current balances are provided (all non-zero), uses those to weight
        the expense ratios by current allocation. Otherwise falls back to
        initial scenario balances.

        Args:
            pretax_balance: Current pre-tax account balance
            roth_balance: Current Roth account balance
            taxable_balance: Current taxable account balance
            hsa_balance: Current HSA balance

        Returns:
            The weighted average expense ratio based on account balances.
            Returns 0.0 if total balance is zero or no expense ratios are set.
        """
        # Use current balances if provided, otherwise use initial
        current_total = pretax_balance + roth_balance + taxable_balance + hsa_balance
        use_current = current_total > 0

        if use_current:
            # Map current balances to account types for weighting
            total_balance = current_total
            weighted_sum = 0.0

            for account in self.scenario.accounts:
                expense_ratio = getattr(account, "expense_ratio", 0.0)
                if expense_ratio <= 0:
                    continue

                # Use current balance proportion for this account type
                if account.account_type in (
                    AccountType.TRADITIONAL_401K,
                    AccountType.TRADITIONAL_IRA,
                ):
                    # Pre-tax accounts share their proportion
                    weight = pretax_balance / total_balance if total_balance > 0 else 0
                elif account.account_type in (
                    AccountType.ROTH_401K,
                    AccountType.ROTH_IRA,
                ):
                    weight = roth_balance / total_balance if total_balance > 0 else 0
                elif account.account_type == AccountType.TAXABLE_BROKERAGE:
                    weight = taxable_balance / total_balance if total_balance > 0 else 0
                elif account.account_type == AccountType.HSA:
                    weight = hsa_balance / total_balance if total_balance > 0 else 0
                else:
                    weight = 0

                weighted_sum += weight * expense_ratio

            return weighted_sum
        else:
            # Fall back to initial balances
            total_balance = self.scenario.total_balance
            if total_balance <= 0:
                return 0.0

            weighted_sum = sum(
                account.balance * getattr(account, "expense_ratio", 0.0)
                for account in self.scenario.accounts
            )
            return weighted_sum / total_balance

    def _estimate_effective_tax_rate(
        self, withdrawal_amount: NDArray, ss_income: float
    ) -> NDArray:
        """Estimate effective tax rate based on income level.

        This provides an approximation for grossing up withdrawals to cover taxes.
        Uses simplified brackets based on filing status.

        Args:
            withdrawal_amount: Array of withdrawal amounts (n_sims,)
            ss_income: Social Security income (scalar, same for all sims)

        Returns:
            Array of estimated effective tax rates (n_sims,)

        TODO(P4.2b): This rough gross-up estimate is tightly coupled to the
        withdrawal-targeting logic (target_array, guaranteed_income) inside
        _simulate_year and was not routed through TaxApplier.  It uses a
        simplified income-level heuristic rather than real bracket math.
        A future pass (P4.3+) should replace this with a proper look-ahead
        calculation via TaxApplier; for now it remains inline in Simulator.
        """
        # Approximate taxable income (pre-tax withdrawals + taxable SS)
        # Assume ~50% of withdrawals come from pre-tax and ~50% of SS is taxable
        estimated_taxable_income = withdrawal_amount * 0.5 + ss_income * 0.5

        # Simplified effective tax rate based on income level and filing status
        # These are rough approximations to avoid circular dependency
        filing_status = self.scenario.filing_status

        # Use scalar thresholds based on filing status
        if filing_status.lower() == "married_filing_jointly":
            # Married filing jointly thresholds (2024 approximate)
            low_threshold = 30_000
            mid_threshold = 100_000
            high_threshold = 200_000
        else:
            # Single/other thresholds
            low_threshold = 15_000
            mid_threshold = 50_000
            high_threshold = 100_000

        # Assign effective rates based on income ranges
        # These include federal + approximate state taxes
        effective_rates = np.zeros_like(estimated_taxable_income)

        # Very low income: ~5% effective rate
        mask_low = estimated_taxable_income < low_threshold
        effective_rates[mask_low] = 0.05

        # Low-mid income: ~12% effective rate
        mask_mid_low = (estimated_taxable_income >= low_threshold) & (
            estimated_taxable_income < mid_threshold
        )
        effective_rates[mask_mid_low] = 0.12

        # Mid income: ~18% effective rate
        mask_mid = (estimated_taxable_income >= mid_threshold) & (
            estimated_taxable_income < high_threshold
        )
        effective_rates[mask_mid] = 0.18

        # High income: ~25% effective rate
        mask_high = estimated_taxable_income >= high_threshold
        effective_rates[mask_high] = 0.25

        return effective_rates

    def _generate_returns(self, n_sims: int, n_years: int) -> NDArray[np.float64]:
        """Generate return matrix for all simulations.

        Delegates to the injected ReturnGenerator (set in __init__). The generator
        encapsulates all dispatch logic (enhanced dynamics vs correlated portfolio)
        that previously lived here as an if/elif chain.

        P4.2a: full dispatch extracted to return_generation.py.
        TODO(P4.3): once engine/returns/* lands, wire CorrelatedPortfolioReturnGenerator
        to the canonical engine instead of asset_allocation.CorrelatedReturnGenerator.
        """
        rng = np.random.default_rng(self.config.random_seed)
        return self._active_return_generator.generate(
            n_sims,
            n_years,
            self.scenario,
            rng,
        )

    def _calculate_roth_conversion(
        self,
        age: int,
        pretax_balance: NDArray,
        other_income: float,
        year_idx: int,
    ) -> tuple[NDArray, NDArray]:
        """
        Calculate optimal Roth conversion amount for the year.

        Strategy: Fill up to the 12% or 22% tax bracket during the conversion window
        to reduce future RMD tax burden.

        Args:
            age: Current age
            pretax_balance: Pre-tax account balances (n_sims,)
            other_income: Other taxable income (SS, pensions, etc.)
            year_idx: Year index in simulation

        Returns:
            Tuple of (conversion_amount, tax_on_conversion) arrays

        TODO(P4.2b): Roth conversion tax uses per-simulation scalar calls to
        TaxEngine.calculate_federal_tax() (one call per sim, in a list
        comprehension).  This spans both the conversion-window bracket
        calculation and the tax-on-conversion delta.  It was not routed
        through TaxApplier because:
          1. It uses the scalar (Decimal-precision) calculate_federal_tax(),
             not the vectorized path.
          2. The conversion amount itself depends on multi-year balance state
             (rmd_start_age, pretax_balance tracking) that lives in Simulator.
        A future pass should vectorize this loop and delegate to TaxApplier.
        """
        if not self.roth_conversion_enabled:
            return np.zeros_like(pretax_balance), np.zeros_like(pretax_balance)

        # Determine conversion window boundaries
        # Start age: use configured start_age, or default to retirement age
        rmd_start_age = self.rmd_calc_primary.rmd_start_age
        retirement_age = self.scenario.primary.retirement_age

        conversion_start = self.roth_conversion_start_age
        if conversion_start is None:
            conversion_start = retirement_age

        # End age: use configured end_age, or default to RMD start age
        conversion_end = self.roth_conversion_end_age
        if conversion_end is None:
            conversion_end = rmd_start_age

        # Only convert during the conversion window
        if age < conversion_start or age >= conversion_end:
            return np.zeros_like(pretax_balance), np.zeros_like(pretax_balance)

        # Get tax bracket thresholds based on filing status
        filing_status = self.scenario.filing_status
        if filing_status.lower() == "married_filing_jointly":
            # 12% bracket ceiling for MFJ (2024)
            bracket_12_ceiling = 94300
            bracket_22_ceiling = 201050
        else:
            # 12% bracket ceiling for Single (2024)
            bracket_12_ceiling = 47150
            bracket_22_ceiling = 100525

        # Target filling the 12% bracket first, then 22% if limit allows
        # Calculate room in the 12% bracket after other income
        room_in_12 = np.maximum(0, bracket_12_ceiling - other_income)

        # User-defined conversion limit per year
        max_conversion = self.roth_conversion_limit

        # Conversion is the minimum of:
        # 1. Room in the 12% bracket
        # 2. Available pre-tax balance
        # 3. User's conversion limit
        conversion = np.minimum(room_in_12, pretax_balance)
        conversion = np.minimum(conversion, max_conversion)

        # Calculate tax on conversion using progressive bracket stacking
        # The conversion income stacks on top of other_income
        year_offset = year_idx
        tax_with_conversion = np.array(
            [
                self.tax_engine.calculate_federal_tax(
                    float(other_income + c), year_offset=year_offset
                )
                for c in conversion
            ]
        )
        tax_without_conversion = self.tax_engine.calculate_federal_tax(
            float(other_income), year_offset=year_offset
        )
        tax_on_conversion = np.maximum(0, tax_with_conversion - tax_without_conversion)

        return conversion, tax_on_conversion

    def _simulate_accumulation_year(
        self,
        prev_pretax: NDArray,
        prev_roth: NDArray,
        prev_taxable: NDArray,
        prev_hsa: NDArray,
        cost_basis: NDArray,
        year_return: NDArray,
        current_age: int,
    ) -> tuple[NDArray, NDArray, NDArray, NDArray, NDArray]:
        """Simulate one year in accumulation phase.

        Returns:
            Tuple of (new_pretax, new_roth, new_taxable, new_hsa, new_cost_basis)
        """
        # Calculate contributions
        pretax_contrib = 0
        roth_contrib = 0
        taxable_contrib = 0
        hsa_contrib = 0
        employer_match = 0

        for account in self.scenario.accounts:
            if account.owner != "primary":
                continue

            # Check if contributions should start at a specific age
            start_age = account.contribution_start_age
            if start_age is not None and current_age < start_age:
                # No contribution for this account this year - haven't started yet
                continue

            # Check if contributions should stop at a specific age
            end_age = account.contribution_end_age
            if end_age is not None and current_age >= end_age:
                # No contribution for this account this year
                continue

            contrib = account.annual_contribution
            match = account.calculate_employer_match()

            if account.account_type == AccountType.TRADITIONAL_401K:
                pretax_contrib += contrib + match
            elif account.account_type == AccountType.ROTH_401K:
                roth_contrib += contrib
                pretax_contrib += match  # Employer match goes to pre-tax
            elif account.account_type == AccountType.TRADITIONAL_IRA:
                pretax_contrib += contrib
            elif account.account_type == AccountType.ROTH_IRA:
                roth_contrib += contrib
            elif account.account_type == AccountType.TAXABLE_BROKERAGE:
                taxable_contrib += contrib
            elif account.account_type == AccountType.HSA:
                hsa_contrib += contrib

        # FICA payroll-tax deduction reduces after-tax savings capacity.
        # Contributions to tax-deferred accounts (401k, IRA) are pre-FICA,
        # but Roth and taxable come from after-FICA dollars.  We approximate
        # by reducing taxable contributions by the effective FICA rate.
        gross_income = pretax_contrib + roth_contrib + taxable_contrib
        if gross_income > 0:
            age_offset = current_age - self.scenario.primary.current_age
            fica_result = calculate_fica(
                gross_wages=gross_income,
                filing_status=self._filing_status_str,
                year_offset=max(0, age_offset),
                inflation_rate=self.scenario.inflation_rate,
            )
            fica_rate = fica_result.total_employee / gross_income
            # Only after-tax contributions bear the FICA burden
            taxable_contrib *= 1 - fica_rate
            roth_contrib *= 1 - fica_rate

        # Calculate current total balances (scalar for accumulation since all sims same)
        # During accumulation we use mean balances for expense ratio weighting
        mean_pretax = float(np.mean(prev_pretax))
        mean_roth = float(np.mean(prev_roth))
        mean_taxable = float(np.mean(prev_taxable))
        mean_hsa = float(np.mean(prev_hsa))

        # Apply contributions and growth
        new_pretax = (prev_pretax + pretax_contrib) * (1 + year_return)
        new_roth = (prev_roth + roth_contrib) * (1 + year_return)
        new_taxable = (prev_taxable + taxable_contrib) * (1 + year_return)
        new_hsa = (prev_hsa + hsa_contrib) * (1 + year_return)

        # Deduct expense ratio from balances (fees deducted from AUM, not from returns)
        # This is more accurate than subtracting from the return rate because
        # fund companies deduct fees from the NAV daily (which compounds differently)
        expense_ratio = self._calculate_weighted_expense_ratio(
            pretax_balance=mean_pretax,
            roth_balance=mean_roth,
            taxable_balance=mean_taxable,
            hsa_balance=mean_hsa,
        )
        fee_factor = 1 - expense_ratio
        new_pretax = new_pretax * fee_factor
        new_roth = new_roth * fee_factor
        new_taxable = new_taxable * fee_factor
        new_hsa = new_hsa * fee_factor

        # Update cost basis for taxable (contributions at cost)
        new_cost_basis = cost_basis + taxable_contrib

        return new_pretax, new_roth, new_taxable, new_hsa, new_cost_basis

    def _simulate_distribution_year(
        self,
        prev_pretax: NDArray,
        prev_roth: NDArray,
        prev_taxable: NDArray,
        prev_hsa: NDArray,
        cost_basis: NDArray,
        target_withdrawal: NDArray,
        rmd: NDArray,
        ss_income: float,
        year_return: NDArray,
        year_idx: int,
    ) -> tuple[NDArray, NDArray, NDArray, NDArray, NDArray, NDArray, NDArray]:
        """Simulate one year in distribution phase.

        Returns:
            Tuple of (new_pretax, new_roth, new_taxable, new_hsa, new_cost_basis,
            total_withdrawn, federal_tax, state_tax)
        """
        n_sims = len(prev_pretax)

        # P4.2c: Delegate sourcing decision to injected WithdrawalRouter.
        # The router decides which accounts to draw from in what order.
        # Balance mutation (post_* arrays) stays here; only the per-bucket
        # withdrawal amounts are computed by the router.
        routing = self._withdrawal_router.route_withdrawal(
            target_amount=target_withdrawal,
            balances_by_type={
                "pretax": prev_pretax,
                "roth": prev_roth,
                "taxable": prev_taxable,
                "hsa": prev_hsa,
                "cost_basis": cost_basis,
                "rmd": rmd,
            },
            scenario=self.scenario,
            year=year_idx,
        )
        from_pretax = routing["pretax"]
        from_roth = routing["roth"]
        from_taxable = routing["taxable"]
        from_hsa = routing["hsa"]
        cap_gains = routing["cap_gains"]

        # Calculate taxes — delegated to the injected TaxApplier (P4.2b).
        # ordinary_income = from_pretax (pre-SS); ss_income provides the raw
        # benefit so TaxApplier can compute the taxable portion internally.
        # rmd_income = from_pretax (all pre-tax withdrawals in retirement are
        # non-wage, used for the P3.3 Additional Medicare fix).
        ss_income_array = (
            np.full(n_sims, ss_income)
            if not isinstance(ss_income, np.ndarray)
            else ss_income
        )
        federal_tax, state_tax = self._tax_applier.compute_year_tax(
            year=year_idx,
            ordinary_income=from_pretax,
            capital_gains=cap_gains,
            ss_income=ss_income_array,
            rmd_income=from_pretax,
            _scenario_filing_status=self.scenario.filing_status,
            _state_of_residence=self.scenario.primary.state_of_residence,
        )

        # Calculate expense ratio using current (post-withdrawal) balances
        post_pretax = np.maximum(0, prev_pretax - from_pretax)
        post_roth = np.maximum(0, prev_roth - from_roth)
        post_taxable = np.maximum(0, prev_taxable - from_taxable)
        post_hsa = np.maximum(0, prev_hsa - from_hsa)

        # Use mean balances for expense ratio calculation
        mean_pretax = float(np.mean(post_pretax))
        mean_roth = float(np.mean(post_roth))
        mean_taxable = float(np.mean(post_taxable))
        mean_hsa = float(np.mean(post_hsa))

        # Apply withdrawals and growth
        new_pretax = post_pretax * (1 + year_return)
        new_roth = post_roth * (1 + year_return)
        new_taxable = post_taxable * (1 + year_return)
        new_hsa = post_hsa * (1 + year_return)

        # Deduct expense ratio from balances (fees deducted from AUM, not from returns)
        expense_ratio = self._calculate_weighted_expense_ratio(
            pretax_balance=mean_pretax,
            roth_balance=mean_roth,
            taxable_balance=mean_taxable,
            hsa_balance=mean_hsa,
        )
        fee_factor = 1 - expense_ratio
        new_pretax = new_pretax * fee_factor
        new_roth = new_roth * fee_factor
        new_taxable = new_taxable * fee_factor
        new_hsa = new_hsa * fee_factor

        # P4.2d: Delegate rebalancing to injected Rebalancer.
        # Previously inline rebalance_vectorized call; TargetWeightRebalancer
        # wraps the same logic and checks should_rebalance internally.
        rebal_result = self._rebalancer.rebalance(
            balances_by_type={
                "pretax": new_pretax,
                "roth": new_roth,
                "taxable": new_taxable,
                "hsa": new_hsa,
            },
            scenario=self.scenario,
            year=year_idx,
        )
        new_pretax = rebal_result["pretax"]
        new_roth = rebal_result["roth"]
        new_taxable = rebal_result["taxable"]
        new_hsa = rebal_result["hsa"]

        # Dividend yield income: add to taxable balance and incorporate
        # into the year's tax calculation (reinvested automatically)
        portfolio_balance = new_pretax + new_roth + new_taxable + new_hsa
        total_div, qualified_div, ordinary_div = calculate_dividend_income_vectorized(
            balances=portfolio_balance,
            dividend_yield=self._dividend_yield,
            qualified_pct=self._qualified_dividend_pct,
        )
        # Reinvest dividends across accounts proportionally
        safe_portfolio = np.maximum(portfolio_balance, 1e-10)
        new_pretax += total_div * (new_pretax / safe_portfolio)
        new_roth += total_div * (new_roth / safe_portfolio)
        new_taxable += total_div * (new_taxable / safe_portfolio)
        new_hsa += total_div * (new_hsa / safe_portfolio)

        # Adjust tax liability: qualified dividends taxed at capital gains
        # rates, ordinary dividends taxed as ordinary income
        # TODO(P4.2b): Dividend tax is NOT routed through TaxApplier because it
        # runs on post-balance values (after growth + reinvestment) with separate
        # income components (ordinary_div, qualified_div). Tracked for P4.2c.
        dividend_tax = self.tax_engine.calculate_federal_tax_vectorized(
            ordinary_div, qualified_div, year_idx
        )
        # Deduct dividend taxes from taxable account (where most taxable
        # dividends originate)
        new_taxable = np.maximum(0, new_taxable - dividend_tax)

        # Update cost basis (reduce proportionally)
        with np.errstate(divide="ignore", invalid="ignore"):
            basis_reduction = np.where(
                prev_taxable > 0, cost_basis * (from_taxable / prev_taxable), 0
            )
        new_cost_basis = np.maximum(0, cost_basis - basis_reduction)

        total_withdrawn = from_pretax + from_roth + from_taxable + from_hsa

        return (
            new_pretax,
            new_roth,
            new_taxable,
            new_hsa,
            new_cost_basis,
            total_withdrawn,
            federal_tax,
            state_tax,
        )

    def _calculate_ss_benefit(self, age: int) -> float:
        """Calculate Social Security benefit for the given age.

        Social Security benefits include COLA (Cost of Living Adjustments),
        which we approximate using the scenario's inflation rate.
        """
        scenario = self.scenario
        primary = scenario.primary

        # Use estimated benefit or calculate from earnings
        if primary.estimated_ss_benefit:
            pia = primary.estimated_ss_benefit
        elif primary.earnings_history:
            from retire.engine.social_security import EarningsRecord

            earnings = [
                EarningsRecord(year=e.year, earnings=e.earnings)
                for e in primary.earnings_history
            ]
            aime = self.ss_calc_primary.calculate_aime(earnings)
            pia = self.ss_calc_primary.calculate_pia(aime)
        else:
            # Default estimate based on typical benefit
            # WARNING: Using national average; actual benefit may differ significantly
            logger.warning(
                "No SS benefit estimate or earnings history provided for %s. "
                "Using default PIA of $2,500/month (national average). "
                "For accurate projections, provide estimated_ss_benefit or earnings_history.",
                primary.name,
            )
            pia = 2500  # Monthly

        # Adjust for claiming age
        monthly = self.ss_calc_primary.calculate_benefit_at_age(
            pia, primary.ss_claiming_age
        )

        # Convert to annual
        annual = monthly * 12

        # Apply COLA (Cost of Living Adjustment)
        # SS benefits increase each year with inflation
        # Calculate years since claiming started
        years_receiving_ss = age - primary.ss_claiming_age
        if years_receiving_ss > 0:
            cola_factor = (1 + scenario.inflation_rate) ** years_receiving_ss
            annual = annual * cola_factor

        # Add spouse benefit if applicable
        if scenario.spouse and age >= scenario.spouse.ss_claiming_age:
            if scenario.spouse.estimated_ss_benefit:
                spouse_pia = scenario.spouse.estimated_ss_benefit
            else:
                spouse_pia = 1500  # Default estimate

            spouse_monthly = self.ss_calc_spouse.calculate_benefit_at_age(
                spouse_pia, scenario.spouse.ss_claiming_age
            )
            spouse_annual = spouse_monthly * 12

            # Apply COLA to spouse benefit too
            spouse_years_receiving = age - scenario.spouse.ss_claiming_age
            if spouse_years_receiving > 0:
                spouse_cola_factor = (
                    1 + scenario.inflation_rate
                ) ** spouse_years_receiving
                spouse_annual = spouse_annual * spouse_cola_factor

            annual += spouse_annual

        return annual

    def _calculate_safe_withdrawal_rate_90(self, total_balances: NDArray) -> float:
        """
        Calculate the safe withdrawal rate that gives 90% success probability.

        Uses binary search across MULTIPLE percentile trajectories (5th, 10th,
        15th, 20th) rather than just the single 10th percentile. This provides
        a more robust estimate by averaging the SWR across several worst-case
        scenarios, reducing sensitivity to a single unlucky simulation.

        IMPORTANT: This calculates SWR based on the portfolio value at RETIREMENT,
        not at current age. This is the standard way SWR is calculated.

        Args:
            total_balances: Array of shape (n_simulations, n_years) with portfolio balances

        Returns:
            The withdrawal rate (as decimal, e.g., 0.035 for 3.5%) that yields 90% success
        """
        n_sims = total_balances.shape[0]
        n_years = total_balances.shape[1]

        current_age = self.scenario.primary.current_age
        retirement_age = self.scenario.primary.retirement_age
        retirement_year_idx = max(0, retirement_age - current_age)

        if retirement_year_idx < n_years:
            retirement_balance = total_balances[:, retirement_year_idx]
        else:
            retirement_balance = total_balances[:, -1]

        # DS-002: Validate retirement balance array before median/percentile calculations
        retirement_balance = self._validate_finite_array(
            retirement_balance, "retirement_balance"
        )

        median_retirement_balance = np.median(retirement_balance)
        if median_retirement_balance <= 0:
            return 0.0

        retirement_years = n_years - retirement_year_idx
        if retirement_years <= 0:
            return 0.04

        percentile_10_final = np.percentile(total_balances[:, -1], 10)
        scenario_wr = self.scenario.withdrawal_rate
        scenario_annual_withdrawal = median_retirement_balance * scenario_wr

        if percentile_10_final > 0:
            extra_per_year = percentile_10_final / retirement_years
            total_safe_withdrawal = scenario_annual_withdrawal + extra_per_year
            safe_rate = total_safe_withdrawal / median_retirement_balance
            return min(safe_rate, 0.08)
        else:
            # Multi-percentile binary search for robustness
            sorted_indices = np.argsort(total_balances[:, -1])
            percentile_indices = [5, 10, 15, 20]
            candidate_rates = []

            for pct in percentile_indices:
                idx = sorted_indices[max(0, int(n_sims * pct / 100))]
                trajectory = total_balances[idx, retirement_year_idx:]

                low_rate = 0.01
                high_rate = scenario_wr
                tolerance = 0.001

                while high_rate - low_rate > tolerance:
                    mid_rate = (low_rate + high_rate) / 2
                    rate_diff = mid_rate - scenario_wr
                    annual_adjustment = median_retirement_balance * rate_diff
                    inflation_rate = self.scenario.inflation_rate
                    cumulative_adjustment = 0.0
                    survived = True

                    for year in range(len(trajectory)):
                        yearly_adjustment = annual_adjustment * (
                            (1 + inflation_rate) ** year
                        )
                        cumulative_adjustment += yearly_adjustment
                        if trajectory[year] - cumulative_adjustment <= 0:
                            survived = False
                            break

                    if survived:
                        low_rate = mid_rate
                    else:
                        high_rate = mid_rate

                candidate_rates.append(low_rate)

            # Use the weighted average: lower percentiles (more conservative) get more weight
            weights = [0.40, 0.30, 0.20, 0.10]
            return sum(r * w for r, w in zip(candidate_rates, weights))

    @staticmethod
    def _validate_finite_array(values: NDArray, name: str) -> NDArray:
        """DS-002: Validate array contains only finite values, cleaning NaN/Inf.

        Checks for NaN and Inf values in the input array. If non-finite values
        are found, they are replaced with 0.0 and a warning is logged.

        Args:
            values: Input numpy array to validate.
            name: Descriptive name for the array (used in log messages).

        Returns:
            The cleaned array with non-finite values replaced by 0.0.

        Raises:
            ValueError: If all values in the array are non-finite.
        """
        if values.size == 0:
            return values

        finite_mask = np.isfinite(values)
        if np.all(finite_mask):
            return values

        invalid_count = int(np.sum(~finite_mask))
        total_count = values.size
        pct = invalid_count / total_count * 100

        if not np.any(finite_mask):
            raise ValueError(
                f"DS-002: All {total_count} values in '{name}' are non-finite "
                f"(NaN or Inf). Cannot proceed with risk calculations."
            )

        logger.warning(
            "DS-002: Found %d non-finite values (%.1f%%) in '%s'. "
            "Replacing with 0.0 to prevent NaN propagation.",
            invalid_count,
            pct,
            name,
        )
        cleaned = values.copy()
        cleaned[~finite_mask] = 0.0
        return cleaned

    def _validate_simulation_inputs(
        self,
        total_balances: NDArray,
        withdrawals: NDArray,
        taxes: NDArray,
        ss_income: NDArray,
    ) -> tuple[NDArray, NDArray, NDArray, NDArray]:
        """DS-002: Validate all primary simulation arrays before result assembly.

        Performs early validation of input arrays used in risk calculations,
        percentile computations, and statistical aggregations. This fail-fast
        approach catches data quality issues before they propagate through
        downstream calculations.

        Returns:
            Tuple of cleaned arrays: (total_balances, withdrawals, taxes, ss_income)
        """
        total_balances = self._validate_finite_array(total_balances, "total_balances")
        withdrawals = self._validate_finite_array(withdrawals, "withdrawals")
        taxes = self._validate_finite_array(taxes, "taxes")
        ss_income = self._validate_finite_array(ss_income, "ss_income")
        return total_balances, withdrawals, taxes, ss_income

    def _build_result(
        self,
        total_balances: NDArray,
        pretax: NDArray,
        roth: NDArray,
        taxable: NDArray,
        hsa: NDArray,
        withdrawals: NDArray,
        taxes: NDArray,
        federal_taxes: NDArray,
        state_taxes: NDArray,
        ss_income: NDArray,
        n_years: int,
    ) -> SimulationResult:
        """Build simulation result from arrays."""
        # DS-002: Validate and clean inputs early to prevent NaN propagation
        total_balances, withdrawals, taxes, ss_income = (
            self._validate_simulation_inputs(
                total_balances,
                withdrawals,
                taxes,
                ss_income,
            )
        )
        pretax = self._validate_finite_array(pretax, "pretax")
        roth = self._validate_finite_array(roth, "roth")
        taxable = self._validate_finite_array(taxable, "taxable")
        hsa = self._validate_finite_array(hsa, "hsa")
        federal_taxes = self._validate_finite_array(federal_taxes, "federal_taxes")
        state_taxes = self._validate_finite_array(state_taxes, "state_taxes")

        n_sims = total_balances.shape[0]

        # Success: money never went to zero before end
        # Check if balance stayed positive through life expectancy
        min_balances = np.min(total_balances, axis=1)
        success_mask = min_balances >= 0

        # Also check final balance is positive
        final_positive = total_balances[:, -1] > 0
        success_mask = success_mask & final_positive

        success_rate = np.mean(success_mask)

        # --- Graduated Success Metrics (Critical Fix #3) ---
        # Instead of binary pass/fail, compute continuous metrics

        # 1. Partial Success Rate: proportion of retirement years funded per sim
        # For each simulation, find the first year where balance hits zero
        # If money lasts all years → score = 1.0
        # If money runs out at year Y of N → score = Y / N
        retirement_start_idx = max(
            0, self.scenario.primary.retirement_age - self.scenario.primary.current_age
        )
        retirement_years = max(1, n_years - retirement_start_idx)

        # DS-004: Vectorized failure year detection - O(N) instead of O(N²)
        running_min_all = np.minimum.accumulate(total_balances, axis=1)
        first_failure = self._get_failure_years(running_min_all, n_years)

        # Partial success: years funded / total years (continuous 0-1)
        years_funded = np.minimum(first_failure, n_years).astype(float)
        partial_scores = years_funded / n_years
        partial_success_rate = float(np.mean(partial_scores))

        # 2. Funded Ratio per simulation
        # Funded Ratio = (total resources available) / (total spending needed)
        # Resources = final balance + cumulative withdrawals taken + cumulative SS
        # Needed = cumulative target spending over retirement
        total_withdrawn_cumulative = np.sum(withdrawals, axis=1)
        total_ss_cumulative = np.sum(ss_income, axis=1)
        total_resources = (
            total_withdrawn_cumulative
            + total_ss_cumulative
            + np.maximum(0, total_balances[:, -1])
        )

        # Total needed = sum of annual withdrawals that were *requested* (not just what was available)
        # Approximate with actual withdrawals + shortfall in failed sims
        # For successful sims, funded_ratio >= 1.0
        # For failed sims, funded_ratio < 1.0
        target_spending = np.sum(withdrawals, axis=1)  # what was actually spent
        # In failed scenarios, add the missing years' spending estimate
        failed_mask = ~success_mask
        avg_annual_withdrawal = np.where(
            years_funded > 0,
            total_withdrawn_cumulative / np.maximum(years_funded, 1),
            0,
        )
        missing_years_spending = np.where(
            failed_mask,
            avg_annual_withdrawal * (n_years - first_failure),
            0,
        )
        total_needed = target_spending + missing_years_spending
        # Safe division: avoid divide-by-zero for simulations with no spending
        safe_total_needed = np.maximum(total_needed, 1.0)
        funded_ratios = np.where(
            total_needed > 0, total_resources / safe_total_needed, 1.0
        )
        # DS-002: Guard funded_ratios against NaN from upstream division
        funded_ratios = self._validate_finite_array(funded_ratios, "funded_ratios")

        average_funded_ratio = float(np.mean(funded_ratios))
        median_funded_ratio = float(np.median(funded_ratios))
        funded_ratio_p10 = float(np.percentile(funded_ratios, 10))
        funded_ratio_p25 = float(np.percentile(funded_ratios, 25))

        # 3. Shortfall metrics for failed scenarios only
        failed_count = np.sum(failed_mask)
        if failed_count > 0:
            failed_years_short = n_years - first_failure[failed_mask]
            average_shortfall_years = float(np.mean(failed_years_short))
            conditional_shortfall_pct = float(
                np.mean(failed_years_short / retirement_years)
            )
        else:
            average_shortfall_years = 0.0
            conditional_shortfall_pct = 0.0

        # Final balance statistics
        final_balances = total_balances[:, -1]

        # Years list
        years = list(range(n_years))

        # Calculate ruin probability by year using running minimum (O(n) instead of O(n²))
        # Running minimum tracks the lowest balance seen so far in each simulation
        running_min = np.minimum.accumulate(total_balances, axis=1)
        ruin_by_year = (running_min <= 0).astype(float).mean(axis=0)
        ruin_probability_by_year = ruin_by_year.tolist()

        # Calculate safe withdrawal rate for 90% success
        safe_withdrawal_rate_90 = self._calculate_safe_withdrawal_rate_90(
            total_balances
        )

        # Calculate percentile bands efficiently using batch numpy operations
        # Pre-compute all percentiles in one pass per year (more cache efficient)
        percentiles_to_compute = [5, 10, 25, 50, 75, 90, 95]
        all_percentiles = np.percentile(total_balances, percentiles_to_compute, axis=0)

        balance_p5 = all_percentiles[0].tolist()
        balance_p10 = all_percentiles[1].tolist()
        balance_p25 = all_percentiles[2].tolist()
        balance_p50 = all_percentiles[3].tolist()
        balance_p75 = all_percentiles[4].tolist()
        balance_p90 = all_percentiles[5].tolist()
        balance_p95 = all_percentiles[6].tolist()

        # Withdrawal percentiles using batch computation
        withdrawal_percentiles = np.percentile(withdrawals, [25, 50, 75], axis=0)
        withdrawal_p25 = withdrawal_percentiles[0].tolist()
        withdrawal_p50 = withdrawal_percentiles[1].tolist()
        withdrawal_p75 = withdrawal_percentiles[2].tolist()

        # Sample runs (take 10 representative: 5th, 25th, 50th, 75th, 95th percentile x2)
        sample_runs = self._extract_sample_runs(
            total_balances,
            pretax,
            roth,
            taxable,
            hsa,
            withdrawals,
            taxes,
            federal_taxes,
            state_taxes,
            ss_income,
            n_years,
        )

        # Average metrics
        # DS-002: Guard tax rate division against NaN propagation
        avg_withdrawal = (
            float(np.mean(withdrawals[withdrawals > 0]))
            if np.any(withdrawals > 0)
            else 0
        )
        total_income = withdrawals + ss_income
        total_income_nonzero = total_income[total_income > 0]
        taxes_corresponding = taxes[total_income > 0]
        if len(total_income_nonzero) > 0:
            tax_ratios = taxes_corresponding / total_income_nonzero
            tax_ratios = self._validate_finite_array(tax_ratios, "tax_ratios")
            avg_tax_rate = float(np.mean(tax_ratios))
        else:
            avg_tax_rate = 0

        # Calculate modern metrics if enabled
        mwps = None
        expected_shortfall = None
        sequence_risk_score = None
        spending_flexibility = None

        if self.config.calculate_modern_metrics:
            try:
                # Mortality-Weighted Probability of Success
                current_age = self.scenario.primary.current_age
                mwps = calculate_mwps(
                    total_balances, current_age, self.scenario.primary.life_expectancy
                )

                # Expected Shortfall (CVaR) - average loss in worst 5% of cases
                expected_shortfall = calculate_expected_shortfall(
                    final_balances, alpha=0.05
                )

                # Sequence of returns risk score
                sequence_risk_score = calculate_sequence_risk_score(
                    total_balances, withdrawals
                )

                # Spending flexibility score
                spending_flexibility = calculate_spending_flexibility_score(
                    total_balances, withdrawals, self.scenario.annual_expenses
                )
            except Exception:
                # If modern metrics fail, continue with basic metrics
                pass

        var_95_amount = 0.0
        var_99_amount = 0.0
        cvar_95_amount = 0.0
        cvar_99_amount = 0.0
        cape_adjusted_rate = None
        cape_reason = ""
        risk_score_value = 0.0
        risk_grade_value = ""
        max_dd = 0.0
        sortino = 0.0
        downside_dev = 0.0
        glide_path_name = ""
        equity_at_retire = 0.0
        stress_results = {}

        if self._calculate_risk_metrics:
            try:
                from retire.engine.risk_metrics import (
                    calculate_var,
                    calculate_downside_metrics,
                    run_all_stress_tests,
                )

                # VaR and CVaR calculations
                initial_balance = self.scenario.total_balance
                var_95_result = calculate_var(final_balances, 0.95, initial_balance)
                var_99_result = calculate_var(final_balances, 0.99, initial_balance)

                var_95_amount = var_95_result.var_amount
                var_99_amount = var_99_result.var_amount
                cvar_95_amount = var_95_result.cvar_amount
                cvar_99_amount = var_99_result.cvar_amount

                # DS-002: Calculate year-over-year returns for downside metrics
                if n_years > 1:
                    total_by_year = total_balances.mean(axis=0)
                    total_by_year = self._validate_finite_array(
                        total_by_year, "total_by_year"
                    )
                    denominator = np.maximum(total_by_year[:-1], 1.0)
                    annual_returns = np.diff(total_by_year) / denominator
                    annual_returns = self._validate_finite_array(
                        annual_returns, "annual_returns"
                    )
                    downside_result = calculate_downside_metrics(annual_returns)
                    max_dd = downside_result.max_drawdown
                    sortino = downside_result.sortino_ratio
                    downside_dev = downside_result.downside_deviation

                # DS-002: Calculate risk score and grade with finite checks
                risk_score_value = 0.0
                # Success rate contribution (40%)
                sr_component = (1 - success_rate) * 40
                risk_score_value += sr_component if np.isfinite(sr_component) else 0.0
                # CVaR contribution (30%)
                if initial_balance > 0:
                    cvar_risk = min(
                        1.0, (initial_balance - cvar_95_amount) / initial_balance
                    )
                    cvar_component = cvar_risk * 30
                    risk_score_value += (
                        cvar_component if np.isfinite(cvar_component) else 0.0
                    )
                # Max drawdown contribution (20%)
                dd_component = (
                    min(1.0, max_dd / 0.5) * 20 if np.isfinite(max_dd) else 0.0
                )
                risk_score_value += dd_component
                # Downside deviation contribution (10%)
                dev_component = (
                    min(1.0, downside_dev / 0.15) * 10
                    if np.isfinite(downside_dev)
                    else 0.0
                )
                risk_score_value += dev_component
                risk_score_value = min(100.0, max(0.0, risk_score_value))

                # Grade
                if risk_score_value < 20:
                    risk_grade_value = "A"
                elif risk_score_value < 35:
                    risk_grade_value = "B"
                elif risk_score_value < 50:
                    risk_grade_value = "C"
                elif risk_score_value < 70:
                    risk_grade_value = "D"
                else:
                    risk_grade_value = "F"

            except Exception as e:
                logger.warning("Institutional risk metrics calculation failed: %s", e)

        # CAPE adjustment
        if self._cape_adjusted_rate is not None:
            cape_adjusted_rate = self._cape_adjusted_rate
            current_cape = getattr(self.scenario, "current_cape_ratio", None)
            if current_cape and current_cape > 25:
                cape_reason = "CAPE elevated - reduced withdrawal rate recommended"
            elif current_cape and current_cape < 15:
                cape_reason = "CAPE low - higher withdrawal rate may be sustainable"
            else:
                cape_reason = "CAPE near historical norm"

        # Glide path info
        if self._glide_path_calculator is not None:
            try:
                philosophy = getattr(self.scenario, "glide_path_philosophy", None)
                if philosophy:
                    glide_path_name = (
                        str(philosophy.value)
                        if hasattr(philosophy, "value")
                        else str(philosophy)
                    )
                allocation = self._glide_path_calculator.get_allocation(
                    self.scenario.primary.retirement_age
                )
                equity_at_retire = allocation.total_equity
            except Exception:
                pass

        # Stress tests
        if self._run_stress_tests:
            try:
                from retire.engine.risk_metrics import run_all_stress_tests

                median_balance = float(np.median(final_balances))
                # Get equity allocation
                eq_alloc = equity_at_retire if equity_at_retire > 0 else 0.5
                stress_results_raw = run_all_stress_tests(
                    portfolio_value=median_balance,
                    equity_allocation=eq_alloc,
                    withdrawal_rate=self.scenario.withdrawal_rate,
                )
                stress_results = {
                    name: result["survives"]
                    for name, result in stress_results_raw.items()
                }
            except Exception as e:
                logger.warning("Stress tests failed: %s", e)

        return SimulationResult(
            scenario_id=self.scenario.id,
            scenario_name=self.scenario.name,
            num_simulations=n_sims,
            simulation_years=n_years,
            success_rate=float(success_rate),
            median_years_lasted=float(np.median(first_failure)),
            median_final_balance=float(np.median(final_balances)),
            mean_final_balance=float(np.mean(final_balances)),
            percentile_5_balance=float(np.percentile(final_balances, 5)),
            percentile_10_balance=float(np.percentile(final_balances, 10)),
            percentile_25_balance=float(np.percentile(final_balances, 25)),
            percentile_75_balance=float(np.percentile(final_balances, 75)),
            percentile_90_balance=float(np.percentile(final_balances, 90)),
            percentile_95_balance=float(np.percentile(final_balances, 95)),
            median_legacy=float(np.median(final_balances)),
            mean_legacy=float(np.mean(final_balances)),
            years=years,
            balance_p5=balance_p5,
            balance_p10=balance_p10,
            balance_p25=balance_p25,
            balance_p50=balance_p50,
            balance_p75=balance_p75,
            balance_p90=balance_p90,
            balance_p95=balance_p95,
            withdrawal_p25=withdrawal_p25,
            withdrawal_p50=withdrawal_p50,
            withdrawal_p75=withdrawal_p75,
            sample_runs=sample_runs,
            average_withdrawal=avg_withdrawal,
            average_effective_tax_rate=avg_tax_rate,
            rmd_stress_years=[],
            ruin_probability_by_year=ruin_probability_by_year,
            safe_withdrawal_rate_90=safe_withdrawal_rate_90,
            # Modern metrics
            mortality_weighted_success_rate=mwps if mwps is not None else 0,
            expected_shortfall=expected_shortfall
            if expected_shortfall is not None
            else 0,
            sequence_risk_score=sequence_risk_score
            if sequence_risk_score is not None
            else 0,
            spending_flexibility_score=spending_flexibility
            if spending_flexibility is not None
            else 0,
            # Graduated success metrics (Critical Fix #3)
            average_funded_ratio=average_funded_ratio,
            median_funded_ratio=median_funded_ratio,
            funded_ratio_p10=funded_ratio_p10,
            funded_ratio_p25=funded_ratio_p25,
            partial_success_rate=partial_success_rate,
            average_shortfall_years=average_shortfall_years,
            conditional_shortfall_pct=conditional_shortfall_pct,
            var_95_amount=var_95_amount,
            var_99_amount=var_99_amount,
            cvar_95_amount=cvar_95_amount,
            cvar_99_amount=cvar_99_amount,
            cape_adjusted_withdrawal_rate=cape_adjusted_rate,
            cape_adjustment_reason=cape_reason,
            risk_score=risk_score_value,
            risk_grade=risk_grade_value,
            max_drawdown=max_dd,
            sortino_ratio=sortino,
            downside_deviation=downside_dev,
            glide_path_philosophy=glide_path_name,
            equity_at_retirement=equity_at_retire,
            stress_test_survival=stress_results,
        )

    def _extract_sample_runs(
        self,
        total_balances: NDArray,
        pretax: NDArray,
        roth: NDArray,
        taxable: NDArray,
        hsa: NDArray,
        withdrawals: NDArray,
        taxes: NDArray,
        federal_taxes: NDArray,
        state_taxes: NDArray,
        ss_income: NDArray,
        n_years: int,
        n_samples: int = 10,
    ) -> list[SimulationRun]:
        """Extract representative sample runs for visualization."""
        n_sims = total_balances.shape[0]
        final_balances = total_balances[:, -1]

        # Get indices at various percentiles
        percentile_indices = []
        for p in [5, 10, 25, 50, 50, 75, 90, 95]:
            target = np.percentile(final_balances, p)
            idx = np.argmin(np.abs(final_balances - target))
            if idx not in percentile_indices:
                percentile_indices.append(idx)

        # Add a few random samples (using seeded RNG for reproducibility).
        # Derive seed from config seed + n_samples so different subset sizes
        # produce different-but-reproducible sample selections (DS-003).
        remaining = n_samples - len(percentile_indices)
        if remaining > 0:
            base_seed = (
                self.config.random_seed if self.config.random_seed is not None else 0
            )
            subset_seed = hash((base_seed, n_samples)) % (2**32)
            rng = np.random.default_rng(seed=subset_seed)
            random_indices = rng.choice(
                n_sims, size=min(remaining, n_sims), replace=False
            )
            for idx in random_indices:
                if (
                    idx not in percentile_indices
                    and len(percentile_indices) < n_samples
                ):
                    percentile_indices.append(idx)

        sample_runs = []
        current_age = self.scenario.primary.current_age

        for run_id, sim_idx in enumerate(percentile_indices[:n_samples]):
            snapshots = []

            for year_idx in range(n_years):
                snapshot = YearlySnapshot(
                    year=year_idx,
                    age=current_age + year_idx,
                    pretax_balance=float(pretax[sim_idx, year_idx]),
                    roth_balance=float(roth[sim_idx, year_idx]),
                    taxable_balance=float(taxable[sim_idx, year_idx]),
                    hsa_balance=float(hsa[sim_idx, year_idx]),
                    withdrawals=float(withdrawals[sim_idx, year_idx]),
                    social_security_primary=float(ss_income[sim_idx, year_idx]),
                    federal_tax=float(federal_taxes[sim_idx, year_idx]),
                    state_tax=float(state_taxes[sim_idx, year_idx]),
                )
                snapshots.append(snapshot)

            final_balance = float(total_balances[sim_idx, -1])
            success = final_balance > 0

            run = SimulationRun(
                run_id=run_id,
                yearly_snapshots=snapshots,
                success=success,
                years_lasted=n_years
                if success
                else self._find_failure_year(total_balances[sim_idx]),
                final_balance=final_balance,
                legacy_amount=final_balance if success else 0,
            )
            sample_runs.append(run)

        return sample_runs

    @staticmethod
    def _get_failure_years(balances: np.ndarray, n_years: int) -> np.ndarray:
        """
        Find the first year where balance <= 0 for each simulation.
        DS-004: Vectorized implementation - O(N) instead of O(N²).

        Args:
            balances: Shape (n_sims, n_years) - balance or running-min matrix.
            n_years: Number of years in the simulation horizon.

        Returns:
            Array of shape (n_sims,) with the first failure year for each
            simulation, or n_years if the simulation never failed.
        """
        # Boolean mask: True where balance <= 0
        failed = balances <= 0

        # Check if any year failed for each simulation
        any_failed = failed.any(axis=1)

        # argmax on booleans returns the index of the first True.
        # If all values are False, argmax returns 0, so we must
        # distinguish "failed at year 0" from "never failed".
        first_failure = np.argmax(failed, axis=1)

        # For simulations that never failed, set to n_years
        first_failure = np.where(any_failed, first_failure, n_years)

        return first_failure

    def _find_failure_year(self, balances: NDArray) -> int:
        """Find the year when the portfolio went to zero (single simulation)."""
        result = self._get_failure_years(balances.reshape(1, -1), len(balances))
        return int(result[0])
