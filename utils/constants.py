"""
Constants for the Monte Carlo Retire application.

Centralizes all magic numbers and configuration values.
"""

# Default Account Allocations (when creating new scenarios)

DEFAULT_401K_ALLOCATION = 0.60      # 60% to 401(k)
DEFAULT_ROTH_ALLOCATION = 0.25      # 25% to Roth IRA
DEFAULT_TAXABLE_ALLOCATION = 0.15  # 15% to Taxable Brokerage

# Contribution splits
DEFAULT_401K_CONTRIB_RATIO = 0.70   # 70% of contributions to 401(k)
DEFAULT_ROTH_CONTRIB_RATIO = 0.20   # 20% to Roth
DEFAULT_TAXABLE_CONTRIB_RATIO = 0.10  # 10% to Taxable

# Simulation Defaults

DEFAULT_NUM_SIMULATIONS = 1_000_000
DEFAULT_RANDOM_SEED = 42
MIN_SIMULATIONS = 50_000
MIN_SIMULATIONS_FOR_PARALLEL = 50_000
MAX_SIMULATIONS = 10_000_000

# Simulation options for slider
SIMULATION_OPTIONS = [
    50_000, 100_000, 250_000, 500_000,
    1_000_000, 2_500_000, 5_000_000, 10_000_000
]

# Financial Defaults

DEFAULT_EXPECTED_RETURN = 0.07      # 7% nominal return
DEFAULT_RETURN_STD_DEV = 0.15       # 15% volatility
DEFAULT_INFLATION_RATE = 0.03       # 3% inflation
DEFAULT_WITHDRAWAL_RATE = 0.04      # 4% withdrawal rate
DEFAULT_COLA_RATE = 0.02            # 2% COLA for Social Security
DEFAULT_WAGE_GROWTH_RATE = 0.035    # 3.5% historical wage growth
DEFAULT_BEND_POINT_COLA = 0.025     # 2.5% for SS bend point adjustments

# Return ranges for sliders
MIN_EXPECTED_RETURN = -0.50         # -50%
MAX_EXPECTED_RETURN = 0.50          # 50%
MIN_WITHDRAWAL_RATE = 0.01          # 1%
MAX_WITHDRAWAL_RATE = 0.15          # 15%
MIN_INFLATION_RATE = 0.01
MAX_INFLATION_RATE = 0.06
MAX_EXPENSE_RATIO = 0.05            # 5%

# Age Defaults

DEFAULT_RETIREMENT_AGE = 65
DEFAULT_LIFE_EXPECTANCY = 95
DEFAULT_SS_CLAIMING_AGE = 67

MIN_CURRENT_AGE = 18
MAX_CURRENT_AGE = 90
MIN_RETIREMENT_AGE = 50
MAX_RETIREMENT_AGE = 90
MIN_LIFE_EXPECTANCY = 70
MAX_LIFE_EXPECTANCY = 120
MIN_SS_CLAIMING_AGE = 62
MAX_SS_CLAIMING_AGE = 70

# Social Security

DEFAULT_SS_BENEFIT = 2500  # Monthly benefit estimate
MAX_SS_BENEFIT = 15000     # Maximum monthly for UI

# Tax-related constants
SS_MAX_TAXABLE_PERCENT = 0.85  # Maximum 85% of SS is taxable
SS_TAXATION_THRESHOLD_SINGLE = 25000
SS_TAXATION_THRESHOLD_MARRIED = 32000

# Guardrails Strategy

GUARDRAILS_FLOOR_PERCENT = 0.80     # 80% minimum spending
GUARDRAILS_CEILING_PERCENT = 1.20   # 120% maximum spending

# Decline triggers
MILD_DECLINE_THRESHOLD = -0.10      # -10%
MODERATE_DECLINE_THRESHOLD = -0.20  # -20%
SEVERE_DECLINE_THRESHOLD = -0.30    # -30%

# UI Constants

SLIDER_STEP_PERCENT = 0.25  # 0.25% increments for percentage sliders

# Chart colors (Tailwind-inspired)
COLOR_PRIMARY = "rgb(59, 130, 246)"    # Blue
COLOR_SUCCESS = "rgb(34, 197, 94)"     # Green
COLOR_WARNING = "rgb(234, 179, 8)"     # Yellow
COLOR_DANGER = "rgb(239, 68, 68)"      # Red
COLOR_PURPLE = "rgb(139, 92, 246)"     # Purple
COLOR_ORANGE = "rgb(245, 158, 11)"     # Orange

# Success rate thresholds
SUCCESS_RATE_EXCELLENT = 0.90  # 90%+ is green
SUCCESS_RATE_GOOD = 0.75       # 75-90% is yellow

# File Paths (relative to project root)

DATA_DIR = "data"
SCENARIOS_FILENAME = "scenarios.json"
LAST_SCENARIO_FILENAME = "last_scenario.txt"
BACKUP_SUFFIX = ".bak"

# Threading

MAX_WORKERS = 4  # For ThreadPoolExecutor
OLLAMA_TIMEOUT = 60  # Seconds

# Social Security Constants

# Full Retirement Age milestones
FRA_BASE_AGE = 65  # For birth year <= 1937
FRA_TRANSITIONAL_START = 1938  # Years 1938-1942 transition to 66
FRA_MID_AGE = 66  # For birth years 1943-1954
FRA_TRANSITIONAL_END = 1959  # Years 1955-1959 transition to 67
FRA_FULL_AGE = 67  # For birth year >= 1960

# Early/late claiming adjustments (per month)
SS_EARLY_REDUCTION_FIRST_36 = 5 / 9 / 100  # First 36 months before FRA
SS_EARLY_REDUCTION_BEYOND_36 = 5 / 12 / 100  # Additional months beyond 36
SS_DELAYED_CREDIT_PER_MONTH = 2 / 3 / 100  # Per month after FRA (born 1943+)

# Claiming age limits
SS_MIN_CLAIMING_AGE = 62
SS_MAX_CLAIMING_AGE = 70

# Tax Constants

NIIT_RATE = 0.038  # Net Investment Income Tax rate (3.8%)
