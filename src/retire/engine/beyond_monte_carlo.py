"""
Beyond Monte Carlo: Guardrails Strategy and Orthogonal Array Methods

This module implements two advanced approaches to retirement planning:

1. GUARDRAILS STRATEGY (from Income Labs / "Beyond Monte Carlo" approach):
   - Dynamic spending adjustments based on portfolio performance
   - Avoids pass/fail mentality of pure probability-based planning
   - Real-time recommendations for spending adjustments

2. ORTHOGONAL ARRAYS (from Gadallah 2011):
   - Alternative to Monte Carlo using Design of Experiments (DOE)
   - Can approximate Monte Carlo results with far fewer experiments
   - Uses L9, L12, L27, L81 arrays instead of 10,000+ random samples
   - ANOVA identifies which variables matter most
"""

from dataclasses import dataclass
from enum import Enum

import numpy as np

# PART 1: GUARDRAILS WITHDRAWAL STRATEGY


class GuardrailTrigger(Enum):
    """What triggered a guardrail adjustment."""

    PORTFOLIO_DROP = "portfolio_drop"
    PORTFOLIO_SURGE = "portfolio_surge"
    MARKET_BEAR = "market_bear"
    MARKET_BULL = "market_bull"
    INFLATION_HIGH = "inflation_high"
    SPENDING_FLOOR = "spending_floor"
    SPENDING_CEILING = "spending_ceiling"
    RECOVERY = "recovery"


@dataclass
class GuardrailAction:
    """A recommended spending adjustment based on guardrails."""

    trigger: GuardrailTrigger
    current_spending: float
    recommended_spending: float
    adjustment_percent: float
    reason: str
    urgency: str  # "immediate", "consider", "optional"


@dataclass
class SpendingBand:
    """A spending band with floor, base, and ceiling."""

    floor: float  # Minimum spending (essential expenses)
    base: float  # Normal/planned spending
    ceiling: float  # Maximum spending in good times


@dataclass
class GuardrailsConfig:
    """Configuration for guardrails-based withdrawal strategy."""

    # Portfolio decline triggers (from peak)
    mild_decline_threshold: float = -0.10  # 10% decline from peak
    mild_decline_adjustment: float = -0.05  # Reduce spending 5%

    moderate_decline_threshold: float = -0.20  # 20% decline from peak
    moderate_decline_adjustment: float = -0.10  # Reduce spending 10%

    severe_decline_threshold: float = -0.30  # 30% decline from peak
    severe_decline_adjustment: float = -0.15  # Reduce spending 15%

    # Portfolio surge triggers
    mild_surge_threshold: float = 0.20  # 20% above peak
    mild_surge_adjustment: float = 0.05  # Can increase spending 5%

    strong_surge_threshold: float = 0.50  # 50% above initial
    strong_surge_cap: float = 0.10  # Cap increase at 10%

    # Spending bounds (as % of base)
    spending_floor_percent: float = 0.75  # Never go below 75% of base
    spending_ceiling_percent: float = 1.25  # Never exceed 125% of base

    # Recovery rules
    recovery_threshold: float = 0.95  # When portfolio recovers to 95% of peak
    gradual_recovery_steps: int = 3  # Increase spending gradually over N years


class GuardrailsStrategy:
    """
    Guardrails-based withdrawal strategy.

    Instead of a fixed percentage, this strategy adjusts spending based on
    portfolio performance, keeping spending within safe bounds while allowing
    flexibility for both bad and good times.

    This addresses the "Beyond Monte Carlo" criticism that pure probability-based
    planning doesn't help retirees make real-time decisions.
    """

    def __init__(
        self,
        initial_portfolio: float,
        base_spending: float,
        config: GuardrailsConfig | None = None,
    ):
        self.initial_portfolio = initial_portfolio
        self.base_spending = base_spending
        self.config = config or GuardrailsConfig()

        # Track portfolio peak
        self.peak_portfolio = initial_portfolio
        self.current_spending = base_spending

        # Spending bounds
        self.spending_floor = base_spending * self.config.spending_floor_percent
        self.spending_ceiling = base_spending * self.config.spending_ceiling_percent

        # History tracking
        self.spending_history: list[float] = [base_spending]
        self.portfolio_history: list[float] = [initial_portfolio]
        self.actions_history: list[GuardrailAction] = []

        # Recovery tracking
        self.in_recovery_mode = False
        self.recovery_year = 0

    def calculate_withdrawal(
        self,
        current_portfolio: float,
        market_return: float,
        inflation_rate: float = 0.03,
    ) -> tuple[float, GuardrailAction | None]:
        """
        Calculate recommended withdrawal with guardrails.

        Returns:
            Tuple of (recommended_withdrawal, optional_action)
        """
        # Update peak if we have a new high
        if current_portfolio > self.peak_portfolio:
            self.peak_portfolio = current_portfolio
            self.in_recovery_mode = False
            self.recovery_year = 0

        # Calculate change from peak
        change_from_peak = (current_portfolio - self.peak_portfolio) / self.peak_portfolio

        # Start with inflation-adjusted current spending
        inflation_adjusted = self.current_spending * (1 + inflation_rate)
        recommended = inflation_adjusted
        action = None

        # Check for recovery from previous decline
        if self.in_recovery_mode:
            if current_portfolio >= self.peak_portfolio * self.config.recovery_threshold:
                # Gradually restore spending
                self.recovery_year += 1
                if self.recovery_year <= self.config.gradual_recovery_steps:
                    restore_pct = self.recovery_year / self.config.gradual_recovery_steps
                    target = self.base_spending * (1 + inflation_rate)
                    recommended = (
                        self.current_spending + (target - self.current_spending) * restore_pct
                    )
                    action = GuardrailAction(
                        trigger=GuardrailTrigger.RECOVERY,
                        current_spending=self.current_spending,
                        recommended_spending=recommended,
                        adjustment_percent=((recommended / self.current_spending) - 1) * 100,
                        reason=f"Portfolio recovering - gradual spending increase (step {self.recovery_year}/{self.config.gradual_recovery_steps})",
                        urgency="optional",
                    )

        # Check decline triggers (override recovery if things get worse)
        if change_from_peak <= self.config.severe_decline_threshold:
            self.in_recovery_mode = True
            self.recovery_year = 0
            adjustment = self.config.severe_decline_adjustment
            recommended = self.current_spending * (1 + adjustment)
            action = GuardrailAction(
                trigger=GuardrailTrigger.PORTFOLIO_DROP,
                current_spending=self.current_spending,
                recommended_spending=recommended,
                adjustment_percent=adjustment * 100,
                reason=f"⚠️ Portfolio down {abs(change_from_peak) * 100:.0f}% from peak - SEVERE decline. Immediate spending reduction needed.",
                urgency="immediate",
            )
        elif change_from_peak <= self.config.moderate_decline_threshold:
            self.in_recovery_mode = True
            self.recovery_year = 0
            adjustment = self.config.moderate_decline_adjustment
            recommended = self.current_spending * (1 + adjustment)
            action = GuardrailAction(
                trigger=GuardrailTrigger.PORTFOLIO_DROP,
                current_spending=self.current_spending,
                recommended_spending=recommended,
                adjustment_percent=adjustment * 100,
                reason=f"⚠️ Portfolio down {abs(change_from_peak) * 100:.0f}% from peak - moderate decline. Consider reducing spending.",
                urgency="consider",
            )
        elif change_from_peak <= self.config.mild_decline_threshold:
            adjustment = self.config.mild_decline_adjustment
            recommended = self.current_spending * (1 + adjustment)
            action = GuardrailAction(
                trigger=GuardrailTrigger.PORTFOLIO_DROP,
                current_spending=self.current_spending,
                recommended_spending=recommended,
                adjustment_percent=adjustment * 100,
                reason=f"Portfolio down {abs(change_from_peak) * 100:.0f}% from peak - mild decline. Small adjustment optional.",
                urgency="optional",
            )
        # Check surge triggers (only if not in decline)
        elif change_from_peak >= 0 and not self.in_recovery_mode:
            portfolio_growth = (current_portfolio - self.initial_portfolio) / self.initial_portfolio
            if portfolio_growth >= self.config.strong_surge_threshold:
                adjustment = self.config.strong_surge_cap
                recommended = min(self.current_spending * (1 + adjustment), self.spending_ceiling)
                action = GuardrailAction(
                    trigger=GuardrailTrigger.PORTFOLIO_SURGE,
                    current_spending=self.current_spending,
                    recommended_spending=recommended,
                    adjustment_percent=((recommended / self.current_spending) - 1) * 100,
                    reason=f"✅ Portfolio up {portfolio_growth * 100:.0f}% from start - you can safely spend more!",
                    urgency="optional",
                )
            elif market_return >= self.config.mild_surge_threshold:
                adjustment = self.config.mild_surge_adjustment
                recommended = self.current_spending * (1 + adjustment)
                action = GuardrailAction(
                    trigger=GuardrailTrigger.PORTFOLIO_SURGE,
                    current_spending=self.current_spending,
                    recommended_spending=recommended,
                    adjustment_percent=adjustment * 100,
                    reason=f"Strong year (+{market_return * 100:.0f}%) - modest spending increase possible.",
                    urgency="optional",
                )

        # Apply floor and ceiling
        if recommended < self.spending_floor:
            action = GuardrailAction(
                trigger=GuardrailTrigger.SPENDING_FLOOR,
                current_spending=self.current_spending,
                recommended_spending=self.spending_floor,
                adjustment_percent=((self.spending_floor / self.current_spending) - 1) * 100,
                reason=f"🛑 Spending floor reached (${self.spending_floor:,.0f}/yr) - essential expenses only.",
                urgency="immediate",
            )
            recommended = self.spending_floor

        if recommended > self.spending_ceiling:
            action = GuardrailAction(
                trigger=GuardrailTrigger.SPENDING_CEILING,
                current_spending=self.current_spending,
                recommended_spending=self.spending_ceiling,
                adjustment_percent=((self.spending_ceiling / self.current_spending) - 1) * 100,
                reason=f"Spending ceiling reached (${self.spending_ceiling:,.0f}/yr) - preserving for longevity.",
                urgency="consider",
            )
            recommended = self.spending_ceiling

        # Update tracking
        self.current_spending = recommended
        self.spending_history.append(recommended)
        self.portfolio_history.append(current_portfolio)
        if action:
            self.actions_history.append(action)

        return recommended, action

    def get_current_band(self, current_portfolio: float) -> SpendingBand:
        """Get current spending band based on portfolio value."""
        # Scale bands by portfolio performance relative to initial
        ratio = current_portfolio / self.initial_portfolio
        scale = max(0.5, min(1.5, ratio))  # Bound scaling

        return SpendingBand(
            floor=self.spending_floor * scale,
            base=self.base_spending * scale,
            ceiling=self.spending_ceiling * scale,
        )

    def get_summary(self) -> dict:
        """Get summary of guardrails strategy performance."""
        if len(self.spending_history) < 2:
            return {"years": 0, "adjustments": 0}

        spending_changes = [
            abs(self.spending_history[i] - self.spending_history[i - 1])
            for i in range(1, len(self.spending_history))
        ]

        return {
            "years": len(self.spending_history) - 1,
            "total_adjustments": len(self.actions_history),
            "downward_adjustments": sum(
                1 for a in self.actions_history if a.adjustment_percent < 0
            ),
            "upward_adjustments": sum(1 for a in self.actions_history if a.adjustment_percent > 0),
            "average_spending": np.mean(self.spending_history),
            "min_spending": min(self.spending_history),
            "max_spending": max(self.spending_history),
            "spending_volatility": np.std(spending_changes) if spending_changes else 0,
            "floor_hits": sum(
                1 for a in self.actions_history if a.trigger == GuardrailTrigger.SPENDING_FLOOR
            ),
            "ceiling_hits": sum(
                1 for a in self.actions_history if a.trigger == GuardrailTrigger.SPENDING_CEILING
            ),
        }


# PART 2: ORTHOGONAL ARRAY SIMULATION (Gadallah 2011)

# NOTE: Orthogonal array implementation provides quasi-random sampling
# for more uniform coverage of the parameter space than pure random.


@dataclass
class OrthogonalArrayConfig:
    """Configuration for orthogonal array simulation."""

    array_type: str = "L27"  # L9, L12, L27, L81
    sigma_range: float = 3.0  # How many std devs to span (±3σ = 99.7%)


class OrthogonalArrayEngine:
    """
    Alternative to Monte Carlo using Orthogonal Arrays (DOE).

    Based on Gadallah (2011): "An alternative to Monte Carlo simulation method"

    Key insight: Orthogonal arrays can approximate Monte Carlo results with
    far fewer experiments (27 vs 10,000+). The first moment (mean) matches
    well; higher moments need larger arrays.

    Advantages:
    - Much faster than traditional Monte Carlo
    - Systematic coverage of the parameter space
    - ANOVA can identify which variables matter most
    - Reproducible results (no random variation)

    Limitations:
    - Higher moments (variance, skewness) may differ from true Monte Carlo
    - Larger arrays needed for better accuracy
    """

    # Pre-defined orthogonal arrays
    # L9: 9 experiments, 3 levels, up to 4 variables
    L9 = np.array(
        [
            [0, 0, 0, 0],
            [0, 1, 1, 1],
            [0, 2, 2, 2],
            [1, 0, 1, 2],
            [1, 1, 2, 0],
            [1, 2, 0, 1],
            [2, 0, 2, 1],
            [2, 1, 0, 2],
            [2, 2, 1, 0],
        ]
    )

    # L12: 12 experiments, 2 levels, up to 11 variables
    L12 = np.array(
        [
            [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1],
            [0, 0, 1, 1, 1, 0, 0, 0, 1, 1, 1],
            [0, 1, 0, 1, 1, 0, 1, 1, 0, 0, 1],
            [0, 1, 1, 0, 1, 1, 0, 1, 0, 1, 0],
            [0, 1, 1, 1, 0, 1, 1, 0, 1, 0, 0],
            [1, 0, 1, 1, 0, 0, 1, 1, 0, 1, 0],
            [1, 0, 1, 0, 1, 1, 1, 0, 0, 0, 1],
            [1, 0, 0, 1, 1, 1, 0, 1, 1, 0, 0],
            [1, 1, 1, 0, 0, 0, 0, 1, 1, 0, 1],
            [1, 1, 0, 1, 0, 1, 0, 0, 0, 1, 1],
            [1, 1, 0, 0, 1, 0, 1, 0, 1, 1, 0],
        ]
    )

    # L27: 27 experiments, 3 levels, up to 13 variables
    # (Simplified version - full array would be larger)
    L27 = None  # Will generate dynamically

    def __init__(
        self,
        variables: dict[str, tuple[float, float]],  # name -> (mean, std_dev)
        config: OrthogonalArrayConfig | None = None,
    ):
        """
        Initialize orthogonal array engine.

        Args:
            variables: Dictionary mapping variable names to (mean, std_dev) tuples
            config: Configuration for the orthogonal array
        """
        self.variables = variables
        self.config = config or OrthogonalArrayConfig()
        self.n_vars = len(variables)
        self.var_names = list(variables.keys())

        # Select appropriate array
        if self.config.array_type == "L9":
            self.array = self.L9[:, : min(4, self.n_vars)]
            self.n_levels = 3
        elif self.config.array_type == "L12":
            self.array = self.L12[:, : min(11, self.n_vars)]
            self.n_levels = 2
        else:  # L27 or larger - generate dynamically
            self.array = self._generate_array(27, 3, self.n_vars)
            self.n_levels = 3

    def _generate_array(self, n_runs: int, n_levels: int, n_vars: int) -> np.ndarray:
        """Generate an orthogonal-like array."""
        # Simple Latin square-based generation
        array = np.zeros((n_runs, n_vars), dtype=int)
        for j in range(n_vars):
            base = np.arange(n_levels)
            for i in range(n_runs):
                array[i, j] = base[(i + j) % n_levels]
        return array

    def generate_scenarios(self) -> list[dict[str, float]]:
        """
        Generate scenarios from orthogonal array.

        Converts array indices to actual variable values spanning ±σ range.
        """
        scenarios = []
        sigma_range = self.config.sigma_range

        for row in self.array:
            scenario = {}
            for j, (name, (mean, std)) in enumerate(self.variables.items()):
                if j < len(row):
                    # Convert level to actual value
                    # Level 0 = mean - sigma_range*std
                    # Level (n-1) = mean + sigma_range*std
                    level = row[j]
                    fraction = (level / (self.n_levels - 1)) * 2 - 1  # -1 to +1
                    value = mean + fraction * sigma_range * std
                    scenario[name] = value
                else:
                    scenario[name] = mean
            scenarios.append(scenario)

        return scenarios

    def run_analysis(
        self,
        function: callable,
        scenarios: list[dict[str, float]] | None = None,
    ) -> dict:
        """
        Run orthogonal array analysis.

        Args:
            function: Function that takes scenario dict and returns result
            scenarios: Pre-generated scenarios (or generate new ones)

        Returns:
            Dictionary with mean, std, ANOVA results
        """
        if scenarios is None:
            scenarios = self.generate_scenarios()

        # Run function for each scenario
        results = []
        for scenario in scenarios:
            result = function(scenario)
            results.append(result)

        results = np.array(results)

        # Calculate statistics
        mean = np.mean(results)
        std = np.std(results)

        # Simple ANOVA-style analysis
        # Calculate sum of squares for each variable
        variable_effects = {}
        total_ss = np.sum((results - mean) ** 2)

        for j, name in enumerate(self.var_names):
            if j < self.array.shape[1]:
                # Calculate effect of this variable
                level_means = []
                for level in range(self.n_levels):
                    mask = self.array[: len(results), j] == level
                    if np.any(mask):
                        level_means.append(np.mean(results[mask]))

                # Sum of squares for this variable
                if level_means:
                    overall_mean = np.mean(level_means)
                    ss = sum((lm - overall_mean) ** 2 for lm in level_means) * (
                        len(results) / self.n_levels
                    )
                    contribution = (ss / total_ss * 100) if total_ss > 0 else 0
                    variable_effects[name] = {
                        "sum_of_squares": ss,
                        "contribution_percent": contribution,
                        "level_means": level_means,
                    }

        return {
            "mean": mean,
            "std": std,
            "n_experiments": len(results),
            "variable_effects": variable_effects,
            "total_sum_of_squares": total_ss,
            "results": results.tolist(),
        }


# PART 3: WHAT-IF SCENARIO ANALYZER


@dataclass
class WhatIfScenario:
    """A pre-defined what-if scenario for stress testing."""

    name: str
    description: str
    market_returns: list[float]  # Annual returns
    inflation_rates: list[float]  # Annual inflation


@dataclass
class WhatIfResult:
    """Results from analyzing a what-if scenario."""

    scenario_name: str
    starting_portfolio: float
    ending_portfolio: float
    total_withdrawals: float
    adjustments_count: int
    years_below_floor: int
    ran_out_of_money: bool
    ran_out_year: int | None
    average_spending: float
    portfolio_trajectory: list[float]
    spending_trajectory: list[float]
    actions_taken: list[str]


class WhatIfAnalyzer:
    """
    Analyzes specific "what-if" scenarios for retirement planning.

    This addresses the limitation of pure Monte Carlo by allowing retirees
    to explore specific scenarios they're concerned about, rather than
    just seeing probability distributions.

    Key scenarios based on historical patterns:
    - 2008 Financial Crisis
    - 1970s Stagflation
    - 2000s Lost Decade
    - 1990s Bull Market
    - Japan-style Stagnation
    """

    # Pre-defined scenarios based on historical data
    PRESET_SCENARIOS = {
        "2008_crisis": WhatIfScenario(
            name="2008 Financial Crisis",
            description="Severe market crash followed by gradual recovery (based on 2008-2017)",
            market_returns=[-0.37, 0.27, 0.15, 0.02, 0.16, 0.32, 0.14, 0.01, 0.12, 0.22],
            inflation_rates=[0.038, -0.004, 0.016, 0.030, 0.021, 0.015, 0.016, 0.003, 0.021, 0.018],
        ),
        "stagflation_70s": WhatIfScenario(
            name="1970s Stagflation",
            description="High inflation combined with poor market returns",
            market_returns=[-0.14, -0.26, 0.37, 0.24, -0.07, 0.06, 0.18, 0.32, -0.05, 0.21],
            inflation_rates=[0.06, 0.11, 0.09, 0.06, 0.11, 0.13, 0.10, 0.06, 0.04, 0.04],
        ),
        "lost_decade": WhatIfScenario(
            name="Lost Decade (2000s)",
            description="Dot-com bust followed by 2008 crisis",
            market_returns=[-0.09, -0.12, -0.22, 0.28, 0.10, 0.05, 0.16, 0.05, -0.37, 0.27],
            inflation_rates=[0.034, 0.028, 0.016, 0.023, 0.027, 0.034, 0.032, 0.028, 0.038, -0.004],
        ),
        "bull_90s": WhatIfScenario(
            name="1990s Bull Market",
            description="Extended bull market with low inflation",
            market_returns=[0.31, 0.07, 0.10, 0.01, 0.37, 0.23, 0.33, 0.28, 0.21, -0.09],
            inflation_rates=[0.054, 0.042, 0.030, 0.030, 0.026, 0.028, 0.029, 0.016, 0.022, 0.034],
        ),
        "japan_stagnation": WhatIfScenario(
            name="Japan-style Stagnation",
            description="Extended period of low/negative growth",
            market_returns=[0.02, -0.05, 0.03, 0.01, -0.02, 0.04, 0.00, -0.03, 0.02, 0.01],
            inflation_rates=[0.00, -0.01, 0.01, 0.00, -0.01, 0.01, 0.00, -0.01, 0.00, 0.01],
        ),
        "high_inflation": WhatIfScenario(
            name="Sustained High Inflation",
            description="What if inflation stays elevated at 5-7% for a decade?",
            market_returns=[0.08, 0.05, 0.10, 0.03, 0.07, 0.06, 0.09, 0.04, 0.08, 0.05],
            inflation_rates=[0.07, 0.06, 0.05, 0.07, 0.06, 0.05, 0.06, 0.07, 0.05, 0.06],
        ),
        "interest_rate_spike": WhatIfScenario(
            name="Interest Rate Spike",
            description="Bond and equity losses from rapid rate increases",
            market_returns=[-0.15, -0.10, 0.05, 0.12, 0.08, 0.10, 0.07, 0.09, 0.08, 0.10],
            inflation_rates=[0.04, 0.05, 0.04, 0.03, 0.03, 0.02, 0.02, 0.02, 0.02, 0.02],
        ),
    }

    def __init__(
        self,
        initial_portfolio: float,
        base_spending: float,
        use_guardrails: bool = True,
        guardrails_config: GuardrailsConfig | None = None,
    ):
        """
        Initialize what-if analyzer.

        Args:
            initial_portfolio: Starting portfolio value
            base_spending: Annual spending amount
            use_guardrails: Whether to use guardrails strategy
            guardrails_config: Configuration for guardrails
        """
        self.initial_portfolio = initial_portfolio
        self.base_spending = base_spending
        self.use_guardrails = use_guardrails
        self.guardrails_config = guardrails_config or GuardrailsConfig()

    def run_scenario(
        self,
        scenario: WhatIfScenario,
        withdrawal_rate: float = 0.04,
    ) -> WhatIfResult:
        """
        Run a what-if scenario.

        Args:
            scenario: The scenario to analyze
            withdrawal_rate: Withdrawal rate if not using guardrails

        Returns:
            WhatIfResult with detailed outcomes
        """
        portfolio = self.initial_portfolio
        portfolio_trajectory = [portfolio]
        spending_trajectory = [self.base_spending]
        actions_taken = []
        total_withdrawals = 0
        years_below_floor = 0
        floor = self.base_spending * 0.75

        if self.use_guardrails:
            strategy = GuardrailsStrategy(
                initial_portfolio=self.initial_portfolio,
                base_spending=self.base_spending,
                config=self.guardrails_config,
            )

        ran_out = False
        ran_out_year = None

        for year, (market_return, inflation) in enumerate(
            zip(scenario.market_returns, scenario.inflation_rates)
        ):
            if portfolio <= 0:
                ran_out = True
                ran_out_year = year
                break

            # Calculate withdrawal
            if self.use_guardrails:
                withdrawal, action = strategy.calculate_withdrawal(
                    current_portfolio=portfolio,
                    market_return=market_return,
                    inflation_rate=inflation,
                )
                if action:
                    actions_taken.append(f"Year {year + 1}: {action.reason}")
            else:
                withdrawal = portfolio * withdrawal_rate
                withdrawal *= 1 + inflation  # Adjust for inflation

            # Track floor hits
            if withdrawal < floor:
                years_below_floor += 1

            # Apply withdrawal
            withdrawal = min(withdrawal, portfolio)
            portfolio -= withdrawal
            total_withdrawals += withdrawal

            # Apply market return
            portfolio *= 1 + market_return

            # Track
            portfolio_trajectory.append(max(0, portfolio))
            spending_trajectory.append(withdrawal)

        return WhatIfResult(
            scenario_name=scenario.name,
            starting_portfolio=self.initial_portfolio,
            ending_portfolio=portfolio_trajectory[-1],
            total_withdrawals=total_withdrawals,
            adjustments_count=len(actions_taken),
            years_below_floor=years_below_floor,
            ran_out_of_money=ran_out,
            ran_out_year=ran_out_year,
            average_spending=np.mean(spending_trajectory[1:])
            if len(spending_trajectory) > 1
            else 0,
            portfolio_trajectory=portfolio_trajectory,
            spending_trajectory=spending_trajectory,
            actions_taken=actions_taken,
        )

    def run_all_scenarios(self, withdrawal_rate: float = 0.04) -> dict[str, WhatIfResult]:
        """Run all preset scenarios and return results."""
        results = {}
        for name, scenario in self.PRESET_SCENARIOS.items():
            results[name] = self.run_scenario(scenario, withdrawal_rate)
        return results

    def compare_strategies(
        self,
        scenario_name: str = "2008_crisis",
    ) -> dict:
        """
        Compare guardrails vs fixed withdrawal for a scenario.

        Returns comparison of outcomes.
        """
        scenario = self.PRESET_SCENARIOS.get(scenario_name)
        if not scenario:
            raise ValueError(f"Unknown scenario: {scenario_name}")

        # Run with guardrails
        self.use_guardrails = True
        guardrails_result = self.run_scenario(scenario)

        # Run with fixed withdrawal
        self.use_guardrails = False
        fixed_result = self.run_scenario(scenario)

        return {
            "scenario": scenario_name,
            "guardrails": {
                "ending_portfolio": guardrails_result.ending_portfolio,
                "total_withdrawals": guardrails_result.total_withdrawals,
                "average_spending": guardrails_result.average_spending,
                "adjustments": guardrails_result.adjustments_count,
                "ran_out": guardrails_result.ran_out_of_money,
            },
            "fixed_withdrawal": {
                "ending_portfolio": fixed_result.ending_portfolio,
                "total_withdrawals": fixed_result.total_withdrawals,
                "average_spending": fixed_result.average_spending,
                "adjustments": 0,
                "ran_out": fixed_result.ran_out_of_money,
            },
            "difference": {
                "portfolio_preserved": guardrails_result.ending_portfolio
                - fixed_result.ending_portfolio,
                "spending_difference": guardrails_result.average_spending
                - fixed_result.average_spending,
            },
        }
