"""
Institutional Financial Models

Implements sophisticated modeling frameworks inspired by:
- Vanguard: Utility-based optimization, VCMM, VLCM
- BlackRock: Human Capital Theory, Consumption Smoothing, Aladdin risk
- Fidelity: Active research integration, historical simulation

References:
- Vanguard Capital Markets Model (VCMM) methodology paper
- BlackRock LifePath documentation
- Fidelity Retirement Analysis framework
- Kitces/Pfau academic research on sequence risk
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np
from numpy.typing import NDArray

# HUMAN CAPITAL THEORY (BlackRock)


@dataclass
class HumanCapitalParams:
    """Parameters for human capital calculation.

    Human capital represents the present value of future earnings,
    treated as a bond-like asset on the personal balance sheet.
    """

    current_age: int
    retirement_age: int
    annual_income: float
    income_growth_rate: float = 0.02  # Real income growth
    discount_rate: float = 0.03  # Risk-adjusted discount rate
    income_volatility: float = 0.10  # Uncertainty in future earnings
    # Probability of continued employment (job loss risk)
    employment_probability: float = 0.97


class HumanCapitalModel:
    """Model future earnings as a depletable bond-like asset.

    BlackRock's framework treats total wealth as:
        Total Wealth = Financial Capital + Human Capital

    Young investors have high human capital (many earning years ahead),
    justifying high equity allocation in financial capital.
    As human capital depletes, financial capital must become more conservative.
    """

    def __init__(self, params: HumanCapitalParams):
        self.params = params

    def calculate_human_capital(self, age: int | None = None) -> float:
        """Calculate present value of future earnings.

        Uses the formula:
            HC = Σ (Income_t * Survival_t * Employment_t) / (1 + r)^t

        Args:
            age: Age to calculate for (defaults to current_age)

        Returns:
            Present value of future earnings
        """
        if age is None:
            age = self.params.current_age

        years_remaining = max(0, self.params.retirement_age - age)
        if years_remaining == 0:
            return 0.0

        pv = 0.0
        income = self.params.annual_income

        for t in range(1, years_remaining + 1):
            # Income grows with real wage growth
            future_income = income * (1 + self.params.income_growth_rate) ** t

            # Discount for employment probability (compounding)
            employment_factor = self.params.employment_probability**t

            # Present value
            discount_factor = (1 + self.params.discount_rate) ** t
            pv += future_income * employment_factor / discount_factor

        return pv

    def calculate_human_capital_volatility(self, age: int | None = None) -> float:
        """Estimate the volatility of human capital.

        Human capital has bond-like characteristics but with uncertainty
        from job loss, disability, and wage variability.
        """
        if age is None:
            age = self.params.current_age

        years_remaining = max(0, self.params.retirement_age - age)

        # Volatility decreases as retirement approaches (less uncertainty)
        # because fewer years of earnings are at risk
        base_volatility = self.params.income_volatility
        duration_factor = years_remaining / max(self.params.retirement_age - 25, 1)

        return base_volatility * duration_factor

    def optimal_equity_allocation(
        self,
        financial_capital: float,
        target_total_risk: float = 0.12,
        human_capital_beta: float = 0.15,  # HC correlation to equities
    ) -> float:
        """Calculate optimal equity allocation using human capital framework.

        The key insight: if human capital is bond-like, financial capital
        can afford more equity exposure early in life.

        Args:
            financial_capital: Current savings/investments
            target_total_risk: Desired total wealth volatility
            human_capital_beta: Human capital's correlation to equities

        Returns:
            Optimal equity allocation for financial capital (0-1)
        """
        hc = self.calculate_human_capital()
        total_wealth = financial_capital + hc

        if total_wealth <= 0:
            return 0.5  # Default moderate allocation

        hc_weight = hc / total_wealth
        fc_weight = financial_capital / total_wealth

        # Human capital acts like a bond allocation
        # Effective bond allocation = HC weight * (1 - beta) + explicit bonds
        implied_bond_from_hc = hc_weight * (1 - human_capital_beta)

        # To maintain target risk, equity in financial capital compensates
        # Higher HC → can afford higher equity in FC
        equity_allocation = min(
            0.95,
            max(
                0.20, (target_total_risk - implied_bond_from_hc * 0.05) / (fc_weight * 0.16 + 0.01)
            ),
        )

        return equity_allocation

    def get_wealth_decomposition(self, financial_capital: float) -> dict:
        """Return full wealth decomposition for analysis."""
        hc = self.calculate_human_capital()
        total = financial_capital + hc

        return {
            "human_capital": hc,
            "financial_capital": financial_capital,
            "total_wealth": total,
            "hc_percentage": hc / total * 100 if total > 0 else 0,
            "fc_percentage": financial_capital / total * 100 if total > 0 else 0,
            "hc_volatility": self.calculate_human_capital_volatility(),
            "years_to_retirement": max(0, self.params.retirement_age - self.params.current_age),
        }


# UTILITY-BASED OPTIMIZATION (Vanguard VLCM)


@dataclass
class UtilityParams:
    """Parameters for utility-based optimization.

    Based on behavioral finance research:
    - Kahneman & Tversky (1979): Loss aversion ~2.25
    - Benartzi & Thaler (1995): Myopic loss aversion
    """

    risk_aversion: float = 3.0  # CRRA coefficient (1-10 typical)
    loss_aversion: float = 2.25  # Losses hurt 2.25x more than gains please
    income_shortfall_aversion: float = 2.5  # Aversion to not meeting spending needs
    bequest_motive: float = 0.0  # Weight on leaving inheritance (0-1)
    # Reference point for gains/losses (e.g., target spending)
    reference_spending: float = 50000


class UtilityOptimizer:
    """Vanguard-style utility-based optimization.

    Instead of maximizing wealth or success rate, this framework
    maximizes expected utility, accounting for:
    1. Diminishing marginal utility of wealth (CRRA)
    2. Loss aversion (losses hurt more than equivalent gains)
    3. Income shortfall aversion (missing spending needs is painful)
    """

    def __init__(self, params: UtilityParams):
        self.params = params

    def crra_utility(self, consumption: float) -> float:
        """Constant Relative Risk Aversion utility function.

        U(c) = c^(1-γ) / (1-γ)  for γ ≠ 1
        U(c) = ln(c)            for γ = 1

        Higher γ = more risk averse
        """
        if consumption <= 0:
            return -1e10  # Large negative utility for zero consumption

        gamma = self.params.risk_aversion
        if abs(gamma - 1.0) < 0.01:
            return np.log(consumption)
        return (consumption ** (1 - gamma)) / (1 - gamma)

    def prospect_theory_utility(self, outcome: float, reference: float) -> float:
        """Kahneman-Tversky prospect theory utility.

        Accounts for loss aversion: losses weighted more heavily.
        """
        gain_loss = outcome - reference

        if gain_loss >= 0:
            # Gains: diminishing sensitivity
            return gain_loss**0.88
        else:
            # Losses: loss aversion multiplier
            return -self.params.loss_aversion * ((-gain_loss) ** 0.88)

    def calculate_spending_utility(
        self,
        actual_spending: float,
        target_spending: float,
    ) -> float:
        """Calculate utility of a spending outcome.

        Combines CRRA utility with shortfall aversion.
        """
        # Base utility from consumption
        base_utility = self.crra_utility(actual_spending)

        # Shortfall penalty
        if actual_spending < target_spending:
            shortfall = target_spending - actual_spending
            shortfall_penalty = (
                self.params.income_shortfall_aversion * (shortfall / target_spending) ** 2
            )
            base_utility -= shortfall_penalty

        return base_utility

    def calculate_expected_utility(
        self,
        spending_outcomes: NDArray,
        target_spending: float,
        survival_probabilities: NDArray | None = None,
    ) -> float:
        """Calculate expected utility across simulation outcomes.

        Args:
            spending_outcomes: Array of spending amounts from simulations
            target_spending: Target spending level
            survival_probabilities: Optional mortality weighting

        Returns:
            Expected utility value
        """
        utilities = np.array(
            [self.calculate_spending_utility(s, target_spending) for s in spending_outcomes]
        )

        if survival_probabilities is not None:
            # Mortality-weighted expected utility
            return np.sum(utilities * survival_probabilities) / np.sum(survival_probabilities)

        return np.mean(utilities)

    def certainty_equivalent(
        self,
        spending_outcomes: NDArray,
        target_spending: float,
    ) -> float:
        """Calculate certainty equivalent spending.

        The guaranteed spending level that provides the same utility
        as the uncertain distribution of outcomes.

        This is the "Certainty Fee Equivalent" concept from Vanguard.
        """
        expected_utility = self.calculate_expected_utility(spending_outcomes, target_spending)

        # Invert CRRA utility to find certainty equivalent
        gamma = self.params.risk_aversion
        if abs(gamma - 1.0) < 0.01:
            return np.exp(expected_utility)

        # U = c^(1-γ)/(1-γ) → c = (U * (1-γ))^(1/(1-γ))
        if expected_utility * (1 - gamma) > 0:
            return (expected_utility * (1 - gamma)) ** (1 / (1 - gamma))
        return 0.0

    def certainty_fee_equivalent_bps(
        self,
        spending_outcomes: NDArray,
        target_spending: float,
    ) -> float:
        """Calculate certainty fee equivalent in basis points.

        How much would the investor pay (in annual fee terms) to
        eliminate uncertainty and receive the certainty equivalent?
        """
        ce = self.certainty_equivalent(spending_outcomes, target_spending)
        mean_spending = np.mean(spending_outcomes)

        if mean_spending <= 0:
            return 0.0

        # Express as annual fee equivalent
        # (Mean - CE) / Mean * 10000 = basis points
        return (mean_spending - ce) / mean_spending * 10000

    def optimal_allocation_for_utility(
        self,
        expected_returns: list[float],
        volatilities: list[float],
        correlations: NDArray,
        n_assets: int = 2,
        n_portfolios: int = 100,
    ) -> tuple[NDArray, float]:
        """Find allocation that maximizes expected utility.

        Unlike mean-variance optimization which finds the efficient frontier,
        this directly maximizes utility accounting for loss aversion.

        Returns:
            Tuple of (optimal_weights, expected_utility)
        """
        best_utility = -np.inf
        best_weights = np.ones(n_assets) / n_assets

        # Grid search over allocations (for 2-asset case)
        for equity_weight in np.linspace(0.1, 0.9, n_portfolios):
            weights = np.array([equity_weight, 1 - equity_weight])

            # Portfolio expected return and volatility
            port_return = np.dot(weights, expected_returns)

            # Simulate outcomes
            n_sims = 1000
            outcomes = np.random.normal(
                self.params.reference_spending * (1 + port_return),
                self.params.reference_spending * volatilities[0] * equity_weight,
                n_sims,
            )

            utility = self.calculate_expected_utility(outcomes, self.params.reference_spending)

            if utility > best_utility:
                best_utility = utility
                best_weights = weights

        return best_weights, best_utility


# CONSUMPTION SMOOTHING (BlackRock)


@dataclass
class ConsumptionSmoothingParams:
    """Parameters for consumption smoothing optimization."""

    target_annual_spending: float
    inflation_rate: float = 0.03
    time_horizon: int = 30
    spending_flexibility: float = 0.20  # How much spending can vary (±20%)
    essential_spending_floor: float = 0.70  # 70% of target is essential


class ConsumptionSmoothingModel:
    """BlackRock-style consumption smoothing framework.

    The goal is not to maximize wealth but to maximize the smoothness
    of consumption over the retirement horizon while ensuring
    essential needs are always met.

    Key insight: Retirees prefer stable, predictable income over
    higher but volatile income.
    """

    def __init__(self, params: ConsumptionSmoothingParams):
        self.params = params

    def calculate_consumption_volatility(
        self,
        spending_path: NDArray,
    ) -> float:
        """Measure the volatility of consumption over time.

        Lower is better for consumption smoothing objectives.
        """
        if len(spending_path) < 2:
            return 0.0

        # Real spending changes year-over-year
        real_spending = spending_path / np.cumprod(
            np.ones(len(spending_path)) * (1 + self.params.inflation_rate)
        )

        changes = np.diff(real_spending) / real_spending[:-1]
        return float(np.std(changes))

    def calculate_consumption_score(
        self,
        spending_paths: NDArray,
    ) -> dict:
        """Calculate comprehensive consumption quality metrics.

        Args:
            spending_paths: (n_simulations, n_years) array of spending

        Returns:
            Dict with consumption quality metrics
        """
        n_sims, n_years = spending_paths.shape

        # 1. Average spending volatility
        volatilities = [
            self.calculate_consumption_volatility(spending_paths[i]) for i in range(n_sims)
        ]
        avg_volatility = np.mean(volatilities)

        # 2. Spending floor violations
        floor = self.params.target_annual_spending * self.params.essential_spending_floor
        floor_violations = np.sum(spending_paths < floor) / spending_paths.size

        # 3. Spending ceiling (overspending early can hurt later)
        ceiling = self.params.target_annual_spending * (1 + self.params.spending_flexibility)
        ceiling_violations = np.sum(spending_paths > ceiling) / spending_paths.size

        # 4. Spending trend (declining real spending is undesirable)
        avg_path = np.mean(spending_paths, axis=0)
        real_path = avg_path / np.cumprod(np.ones(n_years) * (1 + self.params.inflation_rate))
        spending_trend = (real_path[-1] - real_path[0]) / real_path[0] if real_path[0] > 0 else 0

        # 5. Composite consumption smoothing score (0-100)
        score = 100
        score -= avg_volatility * 200  # Penalize volatility
        score -= floor_violations * 100  # Heavy penalty for floor violations
        score -= ceiling_violations * 20  # Light penalty for ceiling violations
        score -= max(0, -spending_trend) * 50  # Penalize declining spending

        return {
            "smoothing_score": max(0, min(100, score)),
            "spending_volatility": avg_volatility,
            "floor_violation_rate": floor_violations,
            "ceiling_violation_rate": ceiling_violations,
            "real_spending_trend": spending_trend,
            "essential_floor": floor,
            "discretionary_ceiling": ceiling,
        }

    def optimal_withdrawal_for_smoothing(
        self,
        portfolio_balance: float,
        years_remaining: int,
        recent_spending: float,
    ) -> float:
        """Calculate withdrawal that optimizes for consumption smoothing.

        Uses a modified constant-proportion approach with guardrails
        to ensure smooth spending while adapting to portfolio changes.
        """
        # Base withdrawal: annuitized over remaining horizon
        real_return = 0.03  # Conservative real return assumption
        if years_remaining > 0 and real_return > 0:
            annuity_factor = (1 - (1 + real_return) ** (-years_remaining)) / real_return
            base_withdrawal = portfolio_balance / annuity_factor
        else:
            base_withdrawal = portfolio_balance / max(years_remaining, 1)

        # Apply smoothing: limit changes from recent spending
        max_increase = recent_spending * (1 + self.params.spending_flexibility * 0.25)
        max_decrease = recent_spending * (1 - self.params.spending_flexibility * 0.1)

        smoothed = np.clip(base_withdrawal, max_decrease, max_increase)

        # Ensure floor is met
        floor = self.params.target_annual_spending * self.params.essential_spending_floor
        smoothed = max(smoothed, min(floor, portfolio_balance))

        return min(smoothed, portfolio_balance)


# FACTOR-BASED DECOMPOSITION (BlackRock Aladdin-inspired)


class RiskFactor(Enum):
    """Risk factors for decomposition."""

    # Macro factors
    ECONOMIC_GROWTH = "economic_growth"
    REAL_RATES = "real_rates"
    INFLATION = "inflation"
    CREDIT = "credit"

    # Style factors
    VALUE = "value"
    MOMENTUM = "momentum"
    QUALITY = "quality"
    SIZE = "size"
    LOW_VOLATILITY = "low_volatility"

    # Liquidity
    LIQUIDITY = "liquidity"


@dataclass
class FactorExposure:
    """Exposure of a portfolio to risk factors."""

    factor: RiskFactor
    beta: float  # Sensitivity to factor
    contribution: float  # Contribution to portfolio variance


class FactorModel:
    """Factor-based risk decomposition inspired by BlackRock Aladdin.

    Instead of thinking in terms of asset classes, this decomposes
    risk into fundamental drivers. A portfolio of stocks, high-yield
    bonds, and private equity might all be driven by the same
    "economic growth" factor, providing less diversification than
    the asset class labels suggest.
    """

    # Factor parameters (stylized for retirement portfolios)
    FACTOR_PARAMS = {
        RiskFactor.ECONOMIC_GROWTH: {"mean": 0.02, "std": 0.15},
        RiskFactor.REAL_RATES: {"mean": 0.01, "std": 0.08},
        RiskFactor.INFLATION: {"mean": 0.025, "std": 0.03},
        RiskFactor.CREDIT: {"mean": 0.015, "std": 0.10},
        RiskFactor.VALUE: {"mean": 0.02, "std": 0.12},
        RiskFactor.MOMENTUM: {"mean": 0.03, "std": 0.15},
        RiskFactor.QUALITY: {"mean": 0.015, "std": 0.08},
        RiskFactor.SIZE: {"mean": 0.02, "std": 0.14},
        RiskFactor.LOW_VOLATILITY: {"mean": 0.01, "std": 0.06},
        RiskFactor.LIQUIDITY: {"mean": 0.01, "std": 0.20},
    }

    # Asset class factor loadings (betas)
    ASSET_FACTOR_LOADINGS = {
        "us_equity": {
            RiskFactor.ECONOMIC_GROWTH: 1.0,
            RiskFactor.REAL_RATES: -0.2,
            RiskFactor.INFLATION: -0.1,
            RiskFactor.LIQUIDITY: 0.3,
        },
        "intl_equity": {
            RiskFactor.ECONOMIC_GROWTH: 0.9,
            RiskFactor.REAL_RATES: -0.15,
            RiskFactor.INFLATION: -0.05,
            RiskFactor.LIQUIDITY: 0.4,
        },
        "us_bond": {
            RiskFactor.ECONOMIC_GROWTH: 0.0,
            RiskFactor.REAL_RATES: 0.8,
            RiskFactor.INFLATION: -0.5,
            RiskFactor.CREDIT: 0.2,
        },
        "tips": {
            RiskFactor.REAL_RATES: 0.7,
            RiskFactor.INFLATION: 0.8,
        },
        "high_yield": {
            RiskFactor.ECONOMIC_GROWTH: 0.5,
            RiskFactor.CREDIT: 0.8,
            RiskFactor.LIQUIDITY: 0.5,
        },
        "reit": {
            RiskFactor.ECONOMIC_GROWTH: 0.6,
            RiskFactor.REAL_RATES: -0.3,
            RiskFactor.INFLATION: 0.2,
        },
        "commodities": {
            RiskFactor.ECONOMIC_GROWTH: 0.3,
            RiskFactor.INFLATION: 0.7,
            RiskFactor.LIQUIDITY: 0.4,
        },
    }

    def decompose_portfolio(
        self,
        allocation: dict[str, float],
    ) -> list[FactorExposure]:
        """Decompose a portfolio into factor exposures.

        Args:
            allocation: Dict mapping asset class to weight

        Returns:
            List of FactorExposure objects sorted by contribution
        """
        # Aggregate factor betas
        factor_betas: dict[RiskFactor, float] = {}

        for asset, weight in allocation.items():
            if asset in self.ASSET_FACTOR_LOADINGS:
                for factor, beta in self.ASSET_FACTOR_LOADINGS[asset].items():
                    factor_betas[factor] = factor_betas.get(factor, 0) + weight * beta

        # Calculate variance contribution
        total_variance = 0
        contributions = {}

        for factor, beta in factor_betas.items():
            factor_var = self.FACTOR_PARAMS[factor]["std"] ** 2
            contribution = beta**2 * factor_var
            contributions[factor] = contribution
            total_variance += contribution

        # Build results
        exposures = []
        for factor, beta in factor_betas.items():
            pct_contribution = contributions[factor] / total_variance if total_variance > 0 else 0
            exposures.append(
                FactorExposure(
                    factor=factor,
                    beta=beta,
                    contribution=pct_contribution,
                )
            )

        # Sort by contribution
        exposures.sort(key=lambda x: x.contribution, reverse=True)
        return exposures

    def calculate_factor_concentration(
        self,
        exposures: list[FactorExposure],
    ) -> float:
        """Calculate concentration in top factors (Herfindahl-like).

        Higher concentration = less diversified (more factor risk).
        Returns a score from 0 (perfect diversification) to 1 (single factor).
        """
        contributions = [e.contribution for e in exposures]
        return sum(c**2 for c in contributions)

    def suggest_diversification(
        self,
        exposures: list[FactorExposure],
    ) -> list[str]:
        """Suggest ways to improve factor diversification."""
        suggestions = []

        # Check for concentration
        if exposures and exposures[0].contribution > 0.5:
            top_factor = exposures[0].factor
            suggestions.append(
                f"Portfolio is {exposures[0].contribution:.0%} concentrated in "
                f"{top_factor.value}. Consider adding assets with low/negative "
                f"exposure to this factor."
            )

        # Check for missing factors
        covered_factors = {e.factor for e in exposures if e.contribution > 0.05}
        missing = [
            f for f in [RiskFactor.INFLATION, RiskFactor.REAL_RATES] if f not in covered_factors
        ]
        if missing:
            suggestions.append(
                f"Consider adding exposure to: {', '.join(f.value for f in missing)}"
            )

        return suggestions


# TAX ALPHA TRACKING (Vanguard Advisor's Alpha)


@dataclass
class TaxAlphaResult:
    """Results from tax-efficient strategies."""

    strategy: str
    estimated_annual_value_bps: float  # Basis points
    cumulative_value: float  # Dollar value to date
    description: str


class TaxAlphaTracker:
    """Track the value-add from tax-efficient decisions.

    Vanguard estimates ~75bps annually from:
    - Asset location (right assets in right accounts)
    - Tax-loss harvesting
    - Roth conversion optimization
    - Withdrawal sequencing
    """

    def __init__(self):
        self.history: list[TaxAlphaResult] = []

    def record_asset_location_value(
        self,
        taxable_value: float,
        tax_rate: float,
        inefficient_yield: float = 0.02,
    ) -> TaxAlphaResult:
        """Calculate value from proper asset location.

        Placing tax-inefficient assets (bonds, REITs) in tax-advantaged
        accounts saves taxes on the inefficient yield.
        """
        annual_savings = taxable_value * inefficient_yield * tax_rate
        bps = annual_savings / taxable_value * 10000 if taxable_value > 0 else 0

        result = TaxAlphaResult(
            strategy="Asset Location",
            estimated_annual_value_bps=bps,
            cumulative_value=annual_savings,
            description=f"Saved ${annual_savings:,.0f} by placing bonds in tax-advantaged accounts",
        )
        self.history.append(result)
        return result

    def record_tax_loss_harvest(
        self,
        losses_harvested: float,
        tax_rate: float,
    ) -> TaxAlphaResult:
        """Record tax-loss harvesting value."""
        tax_savings = losses_harvested * tax_rate

        result = TaxAlphaResult(
            strategy="Tax-Loss Harvesting",
            estimated_annual_value_bps=0,  # One-time benefit
            cumulative_value=tax_savings,
            description=f"Harvested ${losses_harvested:,.0f} losses, saving ${tax_savings:,.0f}",
        )
        self.history.append(result)
        return result

    def record_roth_conversion_value(
        self,
        converted_amount: float,
        current_rate: float,
        future_rate: float,
        years_to_withdrawal: int,
    ) -> TaxAlphaResult:
        """Calculate value from Roth conversion when rates are favorable."""
        # Value = future tax savings - current tax cost
        growth_factor = 1.07**years_to_withdrawal  # Assume 7% growth
        future_value = converted_amount * growth_factor

        current_tax = converted_amount * current_rate
        avoided_future_tax = future_value * future_rate
        net_value = avoided_future_tax - current_tax

        result = TaxAlphaResult(
            strategy="Roth Conversion",
            estimated_annual_value_bps=0,
            cumulative_value=net_value,
            description=f"Converted ${converted_amount:,.0f} at {current_rate:.1%}, "
            f"avoiding {future_rate:.1%} on ${future_value:,.0f}",
        )
        self.history.append(result)
        return result

    def record_withdrawal_sequencing(
        self,
        tax_saved: float,
    ) -> TaxAlphaResult:
        """Record savings from optimal withdrawal order."""
        result = TaxAlphaResult(
            strategy="Withdrawal Sequencing",
            estimated_annual_value_bps=0,
            cumulative_value=tax_saved,
            description=f"Saved ${tax_saved:,.0f} via optimal account sequencing",
        )
        self.history.append(result)
        return result

    def get_total_tax_alpha(self) -> dict:
        """Summarize all tax alpha contributions."""
        by_strategy = {}
        for result in self.history:
            if result.strategy not in by_strategy:
                by_strategy[result.strategy] = 0
            by_strategy[result.strategy] += result.cumulative_value

        total = sum(by_strategy.values())

        return {
            "total_value": total,
            "by_strategy": by_strategy,
            "history": self.history,
        }


# INTEGRATED INSTITUTIONAL MODEL


class InstitutionalModel:
    """Unified interface to all institutional modeling frameworks.

    Combines:
    - Vanguard: Utility optimization, tax alpha
    - BlackRock: Human capital, consumption smoothing, factor decomposition
    - Fidelity: Salary multipliers, readiness scoring
    """

    def __init__(
        self,
        current_age: int,
        retirement_age: int,
        annual_income: float,
        target_spending: float,
        risk_aversion: float = 3.0,
    ):
        self.human_capital = HumanCapitalModel(
            HumanCapitalParams(
                current_age=current_age,
                retirement_age=retirement_age,
                annual_income=annual_income,
            )
        )

        self.utility_optimizer = UtilityOptimizer(
            UtilityParams(
                risk_aversion=risk_aversion,
                reference_spending=target_spending,
            )
        )

        self.consumption_smoother = ConsumptionSmoothingModel(
            ConsumptionSmoothingParams(
                target_annual_spending=target_spending,
            )
        )

        self.factor_model = FactorModel()
        self.tax_tracker = TaxAlphaTracker()

        self.current_age = current_age
        self.retirement_age = retirement_age
        self.annual_income = annual_income
        self.target_spending = target_spending

    def get_comprehensive_analysis(
        self,
        financial_capital: float,
        allocation: dict[str, float],
        spending_outcomes: NDArray | None = None,
    ) -> dict:
        """Run all institutional analyses and return comprehensive results."""

        # Human Capital Analysis (BlackRock)
        hc_analysis = self.human_capital.get_wealth_decomposition(financial_capital)
        optimal_equity = self.human_capital.optimal_equity_allocation(financial_capital)

        # Factor Decomposition (BlackRock Aladdin)
        factor_exposures = self.factor_model.decompose_portfolio(allocation)
        factor_concentration = self.factor_model.calculate_factor_concentration(factor_exposures)
        diversification_suggestions = self.factor_model.suggest_diversification(factor_exposures)

        # Utility Analysis (Vanguard)
        utility_analysis = {}
        if spending_outcomes is not None:
            ce = self.utility_optimizer.certainty_equivalent(
                spending_outcomes, self.target_spending
            )
            cfe_bps = self.utility_optimizer.certainty_fee_equivalent_bps(
                spending_outcomes, self.target_spending
            )
            utility_analysis = {
                "certainty_equivalent": ce,
                "certainty_fee_bps": cfe_bps,
                "mean_spending": float(np.mean(spending_outcomes)),
                "utility_cost_of_uncertainty": float(np.mean(spending_outcomes)) - ce,
            }

        # Consumption Smoothing (BlackRock)
        smoothing_analysis = {}
        if spending_outcomes is not None and spending_outcomes.ndim == 2:
            smoothing_analysis = self.consumption_smoother.calculate_consumption_score(
                spending_outcomes
            )

        # Tax Alpha (Vanguard)
        tax_alpha = self.tax_tracker.get_total_tax_alpha()

        # Fidelity-style salary multiplier check
        years_to_retirement = max(0, self.retirement_age - self.current_age)
        target_multiplier = self._get_salary_multiplier_target(self.current_age)
        actual_multiplier = financial_capital / self.annual_income if self.annual_income > 0 else 0

        return {
            "human_capital": hc_analysis,
            "recommended_equity_allocation": optimal_equity,
            "factor_analysis": {
                "exposures": [(e.factor.value, e.beta, e.contribution) for e in factor_exposures],
                "concentration_score": factor_concentration,
                "suggestions": diversification_suggestions,
            },
            "utility_analysis": utility_analysis,
            "consumption_smoothing": smoothing_analysis,
            "tax_alpha": tax_alpha,
            "salary_multiplier": {
                "target": target_multiplier,
                "actual": actual_multiplier,
                "on_track": actual_multiplier >= target_multiplier * 0.9,
            },
        }

    def _get_salary_multiplier_target(self, age: int) -> float:
        """Fidelity salary multiplier targets by age."""
        targets = {
            30: 1.0,
            35: 2.0,
            40: 3.0,
            45: 4.0,
            50: 6.0,
            55: 7.0,
            60: 8.0,
            67: 10.0,
        }

        # Interpolate
        ages = sorted(targets.keys())
        if age <= ages[0]:
            return targets[ages[0]]
        if age >= ages[-1]:
            return targets[ages[-1]]

        for i in range(len(ages) - 1):
            if ages[i] <= age < ages[i + 1]:
                t = (age - ages[i]) / (ages[i + 1] - ages[i])
                return targets[ages[i]] + t * (targets[ages[i + 1]] - targets[ages[i]])

        return targets[67]
