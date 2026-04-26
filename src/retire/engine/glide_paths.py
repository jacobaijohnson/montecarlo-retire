"""
Institutional Glide Path Strategies

Implements three distinct glide path philosophies from major asset managers:

1. BlackRock "To" Path: Conservative approach that reaches minimum equity
   AT the target retirement date and stays static. Based on Human Capital Theory.

2. Vanguard "Through" Path: Moderate approach that continues de-risking
   7 years THROUGH retirement. Based on Utility Maximization.

3. Fidelity "Extended Through" Path: Aggressive approach that continues
   de-risking 10-19 years post-retirement. Based on Longevity Risk defense.

References:
- BlackRock LifePath Index methodology (2024)
- Vanguard Target Retirement Fund prospectus (2024)
- Fidelity Freedom Funds methodology update (October 2025)
- Pfau, Wade D. "Lifecycle Investing" research series
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np


class GlidePathPhilosophy(Enum):
    """The three major glide path philosophies."""

    # BlackRock: Reaches landing point AT retirement
    TO = "to"

    # Vanguard: Continues 7 years past retirement
    THROUGH = "through"

    # Fidelity: Continues 10-19 years past retirement
    EXTENDED_THROUGH = "extended_through"

    # Rising equity in retirement (Kitces/Pfau research)
    RISING_EQUITY = "rising_equity"

    # Custom: User-defined parameters
    CUSTOM = "custom"


class GlidePathShape(Enum):
    """Shape of the de-risking curve."""

    LINEAR = "linear"  # Constant rate of change
    CONVEX = "convex"  # Faster de-risking early (aggressive early)
    CONCAVE = "concave"  # Faster de-risking late (aggressive late)
    STEP = "step"  # Discrete steps at milestone ages


@dataclass
class GlidePathParams:
    """Parameters defining a glide path."""

    # Core parameters
    philosophy: GlidePathPhilosophy = GlidePathPhilosophy.THROUGH

    # Age milestones
    accumulation_start_age: int = 25  # When accumulation begins
    retirement_age: int = 65  # Target retirement date
    landing_age: int = 72  # When glide path reaches final allocation
    life_expectancy: int = 95  # Planning horizon

    # Equity allocations (as decimals)
    max_equity: float = 0.90  # Equity at start of career
    equity_at_retirement: float = 0.50  # Equity at retirement date
    min_equity: float = 0.30  # Final equity allocation

    # Shape of the glide path
    shape: GlidePathShape = GlidePathShape.LINEAR

    # Rising equity parameters (for RISING_EQUITY philosophy)
    equity_floor_at_retirement: float = 0.30  # Starting point for rise
    rising_equity_target: float = 0.50  # Peak equity in later retirement
    rising_start_years_post_retirement: int = 10  # When to start rising

    # Commodities allocation (Fidelity 2025 update)
    include_commodities: bool = False
    commodities_max_allocation: float = 0.05  # 5% max

    # TIPS allocation for inflation protection
    tips_max_allocation: float = 0.15


@dataclass
class GlidePathAllocation:
    """Asset allocation at a specific point on the glide path."""

    age: int
    year_offset: int

    # Equity
    us_equity: float
    intl_equity: float
    total_equity: float

    # Fixed income
    us_bond: float
    tips: float
    total_fixed_income: float

    # Alternatives
    commodities: float = 0.0
    reit: float = 0.0
    cash: float = 0.0

    # Metadata
    phase: str = ""  # "accumulation", "transition", "decumulation", "late_retirement"
    years_to_retirement: int = 0
    years_since_retirement: int = 0


# PRESET GLIDE PATH CONFIGURATIONS

# BlackRock LifePath Index (2024)
BLACKROCK_TO_PARAMS = GlidePathParams(
    philosophy=GlidePathPhilosophy.TO,
    accumulation_start_age=25,
    retirement_age=65,
    landing_age=65,  # Lands AT retirement
    life_expectancy=95,
    max_equity=0.99,  # Near 100% at start
    equity_at_retirement=0.40,  # Conservative landing
    min_equity=0.40,  # Static after landing
    shape=GlidePathShape.CONVEX,  # Faster de-risking early
    include_commodities=False,
    tips_max_allocation=0.10,
)

# Vanguard Target Retirement (2024)
VANGUARD_THROUGH_PARAMS = GlidePathParams(
    philosophy=GlidePathPhilosophy.THROUGH,
    accumulation_start_age=25,
    retirement_age=65,
    landing_age=72,  # Lands 7 years after retirement
    life_expectancy=95,
    max_equity=0.90,
    equity_at_retirement=0.50,
    min_equity=0.30,  # 30/70 final allocation
    shape=GlidePathShape.LINEAR,
    include_commodities=False,
    tips_max_allocation=0.20,  # More TIPS for inflation protection
)

# Vanguard Target Retirement Income and Growth Trust (2024)
# For investors who want more growth potential in retirement
VANGUARD_GROWTH_PARAMS = GlidePathParams(
    philosophy=GlidePathPhilosophy.THROUGH,
    accumulation_start_age=25,
    retirement_age=65,
    landing_age=72,
    life_expectancy=95,
    max_equity=0.90,
    equity_at_retirement=0.60,
    min_equity=0.50,  # 50/50 final allocation (more aggressive)
    shape=GlidePathShape.LINEAR,
    include_commodities=False,
    tips_max_allocation=0.15,
)

# Fidelity Freedom Funds (October 2025 Update)
FIDELITY_EXTENDED_THROUGH_PARAMS = GlidePathParams(
    philosophy=GlidePathPhilosophy.EXTENDED_THROUGH,
    accumulation_start_age=25,
    retirement_age=65,
    landing_age=80,  # Lands 15 years after retirement
    life_expectancy=95,
    max_equity=0.92,  # Increased per 2025 update
    equity_at_retirement=0.52,  # Higher than peers per 2025 update
    min_equity=0.24,  # Lower final allocation
    shape=GlidePathShape.LINEAR,
    include_commodities=True,  # Added in 2025 update
    commodities_max_allocation=0.05,
    tips_max_allocation=0.18,
)

# Rising Equity Glide Path (Kitces/Pfau Research)
# Controversial but research-supported for sequence risk mitigation
RISING_EQUITY_PARAMS = GlidePathParams(
    philosophy=GlidePathPhilosophy.RISING_EQUITY,
    accumulation_start_age=25,
    retirement_age=65,
    landing_age=65,  # Hits floor at retirement
    life_expectancy=95,
    max_equity=0.90,
    equity_at_retirement=0.30,  # Low equity at retirement (the "floor")
    min_equity=0.30,  # This is the floor
    equity_floor_at_retirement=0.30,
    rising_equity_target=0.60,  # Rises back to 60% by age 80
    rising_start_years_post_retirement=0,  # Start rising immediately
    shape=GlidePathShape.CONCAVE,  # Aggressive de-risking late
    include_commodities=False,
    tips_max_allocation=0.25,
)


# GLIDE PATH CALCULATOR


class GlidePathCalculator:
    """Calculate asset allocations along a glide path.

    Supports multiple institutional philosophies and shapes.
    """

    def __init__(self, params: GlidePathParams):
        self.params = params

    def get_allocation(
        self,
        current_age: int,
        year_offset: int = 0,
    ) -> GlidePathAllocation:
        """Get the asset allocation for a specific age.

        Args:
            current_age: The person's current age
            year_offset: Years into the future (for projections)

        Returns:
            GlidePathAllocation with full asset breakdown
        """
        age = current_age + year_offset

        # Determine phase
        years_to_retirement = self.params.retirement_age - age
        years_since_retirement = -years_to_retirement

        if age < self.params.retirement_age:
            phase = "accumulation"
        elif age < self.params.landing_age:
            phase = "transition"
        elif age < self.params.life_expectancy - 10:
            phase = "decumulation"
        else:
            phase = "late_retirement"

        # Calculate total equity allocation
        total_equity = self._calculate_equity(age)

        # Apply rising equity if applicable
        if (
            self.params.philosophy == GlidePathPhilosophy.RISING_EQUITY
            and years_since_retirement >= self.params.rising_start_years_post_retirement
        ):
            total_equity = self._apply_rising_equity(age, years_since_retirement)

        # Split equity between US and international (75/25 default)
        us_equity = total_equity * 0.75
        intl_equity = total_equity * 0.25

        # Calculate fixed income
        total_fixed_income = 1.0 - total_equity

        # Allocate commodities if enabled (from fixed income bucket)
        commodities = 0.0
        if self.params.include_commodities:
            # Commodities allocation peaks mid-career, tapers in retirement
            if age < self.params.retirement_age:
                commodities = self.params.commodities_max_allocation
            else:
                # Taper down in retirement
                retirement_progress = min(1.0, years_since_retirement / 15)
                commodities = self.params.commodities_max_allocation * (
                    1 - retirement_progress * 0.5
                )

        # TIPS allocation increases with age
        tips_ratio = self._calculate_tips_ratio(age)
        tips = total_fixed_income * tips_ratio

        # Remaining fixed income goes to nominal bonds
        us_bond = total_fixed_income - tips - commodities
        us_bond = max(0, us_bond)

        return GlidePathAllocation(
            age=age,
            year_offset=year_offset,
            us_equity=round(us_equity, 4),
            intl_equity=round(intl_equity, 4),
            total_equity=round(total_equity, 4),
            us_bond=round(us_bond, 4),
            tips=round(tips, 4),
            total_fixed_income=round(total_fixed_income, 4),
            commodities=round(commodities, 4),
            phase=phase,
            years_to_retirement=max(0, years_to_retirement),
            years_since_retirement=max(0, years_since_retirement),
        )

    def _calculate_equity(self, age: int) -> float:
        """Calculate equity allocation based on age and glide path shape."""

        # Before accumulation starts
        if age < self.params.accumulation_start_age:
            return self.params.max_equity

        # After landing point (for "To" paths, this is at retirement)
        if age >= self.params.landing_age:
            return self.params.min_equity

        # Two-phase calculation: accumulation to retirement, retirement to landing
        if age <= self.params.retirement_age:
            # Accumulation phase
            total_years = self.params.retirement_age - self.params.accumulation_start_age
            years_elapsed = age - self.params.accumulation_start_age

            if total_years <= 0:
                return self.params.equity_at_retirement

            progress = years_elapsed / total_years
            start_equity = self.params.max_equity
            end_equity = self.params.equity_at_retirement

        else:
            # Post-retirement phase (only for "Through" paths)
            total_years = self.params.landing_age - self.params.retirement_age
            years_elapsed = age - self.params.retirement_age

            if total_years <= 0:
                return self.params.min_equity

            progress = years_elapsed / total_years
            start_equity = self.params.equity_at_retirement
            end_equity = self.params.min_equity

        # Apply shape transformation
        progress = self._apply_shape(progress)

        # Linear interpolation with shaped progress
        return start_equity + progress * (end_equity - start_equity)

    def _apply_shape(self, progress: float) -> float:
        """Apply the glide path shape to the progress ratio."""

        if self.params.shape == GlidePathShape.LINEAR:
            return progress

        elif self.params.shape == GlidePathShape.CONVEX:
            # Faster de-risking early (square root)
            return np.sqrt(progress)

        elif self.params.shape == GlidePathShape.CONCAVE:
            # Faster de-risking late (squared)
            return progress**2

        elif self.params.shape == GlidePathShape.STEP:
            # Step function at 10-year intervals
            steps = [0.25, 0.50, 0.75, 1.0]
            for step in steps:
                if progress < step:
                    return step - 0.25
            return 1.0

        return progress

    def _apply_rising_equity(
        self,
        age: int,
        years_since_retirement: int,
    ) -> float:
        """Apply rising equity glide path for later retirement.

        Research (Kitces/Pfau 2014) shows that increasing equity allocation
        AFTER the early retirement period can improve outcomes by:
        1. Maintaining purchasing power against inflation
        2. Providing recovery potential after early-retirement drawdowns
        """
        years_of_rise = age - (
            self.params.retirement_age + self.params.rising_start_years_post_retirement
        )
        rise_duration = 15  # Years over which equity rises

        if years_of_rise <= 0:
            return self.params.equity_floor_at_retirement

        if years_of_rise >= rise_duration:
            return self.params.rising_equity_target

        # Linear rise from floor to target
        progress = years_of_rise / rise_duration
        return self.params.equity_floor_at_retirement + progress * (
            self.params.rising_equity_target - self.params.equity_floor_at_retirement
        )

    def _calculate_tips_ratio(self, age: int) -> float:
        """Calculate TIPS ratio within fixed income.

        TIPS allocation increases with age to hedge inflation risk
        during the years when it matters most (decumulation).
        """
        # TIPS ratio increases from 20% at start to max_allocation at landing
        min_tips_ratio = 0.20
        max_tips_ratio = self.params.tips_max_allocation / 0.70  # Relative to FI

        if age <= self.params.accumulation_start_age:
            return min_tips_ratio

        if age >= self.params.landing_age:
            return max_tips_ratio

        progress = (age - self.params.accumulation_start_age) / (
            self.params.landing_age - self.params.accumulation_start_age
        )

        return min_tips_ratio + progress * (max_tips_ratio - min_tips_ratio)

    def get_glide_path_trajectory(
        self,
        start_age: int = 25,
        end_age: int = 95,
    ) -> list[GlidePathAllocation]:
        """Generate the complete glide path trajectory.

        Useful for visualization and analysis.
        """
        return [self.get_allocation(start_age, year) for year in range(end_age - start_age + 1)]

    def compare_philosophies(
        self,
        start_age: int = 25,
        end_age: int = 95,
    ) -> dict[str, list[float]]:
        """Compare equity allocations across all philosophies.

        Returns dict mapping philosophy name to list of equity allocations.
        """
        philosophies = {
            "BlackRock To": BLACKROCK_TO_PARAMS,
            "Vanguard Through": VANGUARD_THROUGH_PARAMS,
            "Vanguard Growth": VANGUARD_GROWTH_PARAMS,
            "Fidelity Extended": FIDELITY_EXTENDED_THROUGH_PARAMS,
            "Rising Equity": RISING_EQUITY_PARAMS,
        }

        results = {}
        for name, params in philosophies.items():
            calc = GlidePathCalculator(params)
            trajectory = calc.get_glide_path_trajectory(start_age, end_age)
            results[name] = [a.total_equity for a in trajectory]

        return results


# GLIDE PATH SELECTION HELPER


def select_glide_path(
    investor_profile: str = "moderate",
    retirement_age: int = 65,
    custom_params: GlidePathParams | None = None,
) -> GlidePathCalculator:
    """Factory function to select appropriate glide path.

    Args:
        investor_profile: One of "conservative", "moderate", "aggressive", "custom"
        retirement_age: Target retirement age
        custom_params: Custom parameters if profile is "custom"

    Returns:
        Configured GlidePathCalculator
    """
    if investor_profile == "custom" and custom_params:
        return GlidePathCalculator(custom_params)

    # Map profiles to institutional philosophies
    profile_map = {
        "conservative": BLACKROCK_TO_PARAMS,  # Most conservative landing
        "moderate": VANGUARD_THROUGH_PARAMS,  # Balanced approach
        "aggressive": FIDELITY_EXTENDED_THROUGH_PARAMS,  # Highest equity in retirement
        "growth": VANGUARD_GROWTH_PARAMS,  # 50/50 final allocation
        "rising_equity": RISING_EQUITY_PARAMS,  # Research-based rising equity
    }

    params = profile_map.get(investor_profile, VANGUARD_THROUGH_PARAMS)

    # Adjust retirement age if different from default
    if retirement_age != 65:
        from dataclasses import replace

        offset = retirement_age - 65
        params = replace(
            params,
            retirement_age=retirement_age,
            landing_age=params.landing_age + offset,
        )

    return GlidePathCalculator(params)


def get_philosophy_description(philosophy: GlidePathPhilosophy) -> dict:
    """Get human-readable description of a glide path philosophy."""

    descriptions = {
        GlidePathPhilosophy.TO: {
            "name": "BlackRock 'To' Retirement",
            "summary": "Conservative approach reaching minimum equity AT retirement",
            "philosophy": "Human Capital Theory / Consumption Smoothing",
            "key_insight": (
                "Your human capital (future earnings) is a bond-like asset. "
                "As it depletes toward retirement, your portfolio must replace "
                "that stability by becoming more conservative."
            ),
            "equity_at_retirement": "~40%",
            "best_for": [
                "Risk-averse investors",
                "Those with no pension",
                "Those worried about sequence risk",
            ],
            "trade_offs": [
                "May underperform in long retirements",
                "Less inflation protection",
                "Lower legacy potential",
            ],
        },
        GlidePathPhilosophy.THROUGH: {
            "name": "Vanguard 'Through' Retirement",
            "summary": "Balanced approach continuing 7 years past retirement",
            "philosophy": "Utility Maximization / Behavioral Finance",
            "key_insight": (
                "Optimizes for satisfaction (utility), not just wealth. "
                "Accounts for loss aversion and the reality that retirees "
                "need some growth potential for 25+ year retirements."
            ),
            "equity_at_retirement": "~50%",
            "best_for": [
                "Most investors (default recommendation)",
                "Those seeking balance of growth and stability",
                "30-year retirement horizons",
            ],
            "trade_offs": [
                "More volatile than 'To' path",
                "Requires discipline during downturns",
            ],
        },
        GlidePathPhilosophy.EXTENDED_THROUGH: {
            "name": "Fidelity 'Extended Through' Retirement",
            "summary": "Aggressive approach continuing 10-19 years past retirement",
            "philosophy": "Longevity Risk Defense / Opportunity Capture",
            "key_insight": (
                "Modern retirement is 30+ years. The greatest risk isn't "
                "volatility—it's running out of money due to inflation. "
                "Higher equity + commodities fights this silent killer."
            ),
            "equity_at_retirement": "~52%",
            "best_for": [
                "Long-lived families",
                "Those with substantial savings",
                "Inflation-concerned investors",
            ],
            "trade_offs": [
                "More volatile portfolio",
                "Requires higher risk tolerance",
                "Worse in severe, prolonged bear markets",
            ],
        },
        GlidePathPhilosophy.RISING_EQUITY: {
            "name": "Rising Equity Glide Path",
            "summary": "Controversial research-backed approach: equity rises in retirement",
            "philosophy": "Sequence Risk Mitigation / Recovery Potential",
            "key_insight": (
                "After surviving the 'danger zone' (first 10 years of retirement), "
                "increasing equity helps recover from any early losses and "
                "maintains purchasing power for late retirement."
            ),
            "equity_at_retirement": "~30% (floor), rising to ~60%",
            "best_for": [
                "Those who understand the research",
                "Flexible spenders",
                "Very long retirement horizons",
            ],
            "trade_offs": [
                "Counterintuitive (feels wrong)",
                "Requires strong behavioral discipline",
                "Not widely adopted by institutions",
            ],
        },
    }

    return descriptions.get(philosophy, {"name": "Custom", "summary": "User-defined glide path"})
