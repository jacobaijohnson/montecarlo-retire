"""Simulation engine package.

Includes institutional-grade modeling frameworks:
- Vanguard-style: Utility optimization, VCMM-inspired simulation
- BlackRock-style: Human capital, consumption smoothing, Aladdin-inspired risk
- Fidelity-style: Historical simulation, salary multipliers, readiness scoring
"""

from retire.engine.simulator import Simulator, SimulationConfig
from retire.engine.returns.lognormal import MonteCarloEngine
from retire.engine.historical import HistoricalEngine
# P4.2d injectable components
from retire.engine.income_streams import IncomeStreamCalculator, StandardIncomeStreamCalculator
from retire.engine.rebalancing import Rebalancer, TargetWeightRebalancer, GlidePathRebalancer

# Advanced Monte Carlo with multiple sampling methods
from retire.engine.advanced_monte_carlo import (
    AdvancedMonteCarloEngine,
    DistributionType,
    SamplingMethod,
    SensitivityAnalyzer,
)

# Annuity Integration (BlackRock LifePath Paycheck)
from retire.engine.annuity_integration import (
    LifetimeIncomeCalculator,
    analyze_income_floor,
    analyze_lifepath_paycheck_impact,
    should_consider_annuity,
)

# Asset Allocation with regime-switching correlations
from retire.engine.asset_allocation import (
    ASSET_CLASS_PARAMS,
    AssetAllocation,
    CorrelatedReturnGenerator,
    MarketRegime,
    detect_regime,
    get_correlation_matrix,
)

# Benchmarks and Progress Tracking
from retire.engine.benchmarks import (
    FIDELITY_SALARY_MULTIPLIERS,
    analyze_replacement_ratio,
    calculate_readiness_score,
    calculate_salary_multiplier,
    get_benchmark_comparison,
    get_recommended_savings_rate,
    get_target_multiplier,
)

# Glide Path Strategies
from retire.engine.glide_paths import (
    BLACKROCK_TO_PARAMS,
    FIDELITY_EXTENDED_THROUGH_PARAMS,
    RISING_EQUITY_PARAMS,
    VANGUARD_THROUGH_PARAMS,
    GlidePathCalculator,
    GlidePathParams,
    GlidePathPhilosophy,
    select_glide_path,
)
from retire.engine.historical import HistoricalEngine

# Institutional Models (Vanguard/BlackRock/Fidelity frameworks)
from retire.engine.institutional_models import (
    ConsumptionSmoothingModel,
    ConsumptionSmoothingParams,
    FactorModel,
    HumanCapitalModel,
    HumanCapitalParams,
    InstitutionalModel,
    TaxAlphaTracker,
    UtilityOptimizer,
    UtilityParams,
)
from retire.engine.monte_carlo import MonteCarloEngine

# Advanced Risk Metrics
from retire.engine.risk_metrics import (
    CAPE_HISTORICAL_DATA,
    STRESS_SCENARIOS,
    assess_portfolio_risk,
    calculate_cape_adjusted_withdrawal_rate,
    calculate_downside_metrics,
    calculate_multi_var,
    calculate_var,
    run_all_stress_tests,
)
from retire.engine.simulator import SimulationConfig, Simulator

__all__ = [
    # Core
    "Simulator",
    "SimulationConfig",
    "MonteCarloEngine",
    "HistoricalEngine",
    # Advanced Monte Carlo
    "AdvancedMonteCarloEngine",
    "SamplingMethod",
    "DistributionType",
    "SensitivityAnalyzer",
    # Institutional Models
    "HumanCapitalModel",
    "HumanCapitalParams",
    "UtilityOptimizer",
    "UtilityParams",
    "ConsumptionSmoothingModel",
    "ConsumptionSmoothingParams",
    "FactorModel",
    "TaxAlphaTracker",
    "InstitutionalModel",
    # Glide Paths
    "GlidePathPhilosophy",
    "GlidePathParams",
    "GlidePathCalculator",
    "select_glide_path",
    "BLACKROCK_TO_PARAMS",
    "VANGUARD_THROUGH_PARAMS",
    "FIDELITY_EXTENDED_THROUGH_PARAMS",
    "RISING_EQUITY_PARAMS",
    # Risk Metrics
    "calculate_var",
    "calculate_multi_var",
    "calculate_cape_adjusted_withdrawal_rate",
    "calculate_downside_metrics",
    "assess_portfolio_risk",
    "run_all_stress_tests",
    "STRESS_SCENARIOS",
    "CAPE_HISTORICAL_DATA",
    # Benchmarks
    "calculate_salary_multiplier",
    "get_target_multiplier",
    "calculate_readiness_score",
    "analyze_replacement_ratio",
    "get_recommended_savings_rate",
    "get_benchmark_comparison",
    "FIDELITY_SALARY_MULTIPLIERS",
    # Annuity Integration
    "LifetimeIncomeCalculator",
    "analyze_income_floor",
    "analyze_lifepath_paycheck_impact",
    "should_consider_annuity",
    # Asset Allocation
    "MarketRegime",
    "get_correlation_matrix",
    "detect_regime",
    "ASSET_CLASS_PARAMS",
    "AssetAllocation",
    "CorrelatedReturnGenerator",
]
