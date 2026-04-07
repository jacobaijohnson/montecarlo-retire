"""Extended retirement planning models — modular package.

This package was refactored from a single 4,206-line monolith into focused
sub-modules. All public names are re-exported here so that existing imports
like ``from retire.models.retirement_extras import X`` continue to work.

Sub-modules:
    healthcare_models  — Healthcare costs, spending phases, long-term care
    income_expenses    — Expenses, bridge income, pensions
    tax_optimization   — State taxes, asset location, IRMAA withdrawal optimization
    ss_analysis        — Social Security claiming analysis
    retirement_timing  — Retirement readiness, target-based calculations
    early_retirement   — Early retirement roadmap, spouse mortality
    withdrawal_analysis — RMD, bucket strategy, SEPP/72(t)
    advanced_strategies — HSA, estate, inflation stress, catch-up, emergency, Roth ladder
"""

# Healthcare & spending
from retire.models.retirement_extras.healthcare_models import (
    HealthcareCoverageType,
    HealthcareCosts,
    SpendingPhases,
    LongTermCareCosts,
    LTCType,
)

# Income & expenses
from retire.models.retirement_extras.income_expenses import (
    ExpenseCategory,
    OneTimeExpense,
    BridgeIncome,
    PensionIncome,
    PensionType,
)

# Social Security claiming analysis
from retire.models.retirement_extras.ss_analysis import (
    SSClaimingAnalysis,
    analyze_ss_claiming,
)

# Tax optimization & state comparison
from retire.models.retirement_extras.tax_optimization import (
    StateTaxComparison,
    NO_INCOME_TAX_STATES,
    NO_SS_TAX_STATES,
    IRMAA_THRESHOLDS_SINGLE,
    IRMAA_THRESHOLDS_MFJ,
    ACA_SUBSIDY_CLIFF_SINGLE,
    ACA_SUBSIDY_CLIFF_COUPLE,
    IRMAAWithdrawalOptimization,
    analyze_asset_location,
    analyze_spouse_mortality,
    optimize_withdrawals_for_irmaa,
    analyze_tax_brackets,
)

# Retirement timing & target calculations
from retire.models.retirement_extras.retirement_timing import (
    RULE_OF_55_AGE,
    PENALTY_FREE_AGE,
    MEDICARE_AGE,
    IRMAA_LOOKBACK_YEARS,
    analyze_retirement_timing,
    calculate_target_retirement,
)

# Early retirement roadmap
from retire.models.retirement_extras.early_retirement import (
    EarlyRetirementRoadmap,
    calculate_early_retirement_roadmap,
)

# Withdrawal analysis (RMD, bucket, SEPP)
from retire.models.retirement_extras.withdrawal_analysis import (
    BucketStrategyAnalysis,
    SEPP72tAnalysis,
    analyze_rmd_projections,
    get_rmd_start_age,
    analyze_bucket_strategy,
    calculate_sepp_72t,
)

# Advanced strategies (HSA, estate, Roth ladder, catch-up, etc.)
from retire.models.retirement_extras.advanced_strategies import (
    RothConversionLadder,
    CONTRIBUTION_LIMITS_2024,
    ROTH_CONVERSION_SEASONING_YEARS,
    calculate_roth_conversion_ladder,
    analyze_hsa_optimization,
    analyze_emergency_fund,
    analyze_estate_planning,
    stress_test_inflation,
    analyze_debt_payoff,
    analyze_catch_up_contributions,
)

# Build __all__ from everything we've exported
__all__ = [n for n in sorted(set(globals().keys())) if not n.startswith("_")]
