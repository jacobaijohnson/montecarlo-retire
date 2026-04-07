"""Sequence of returns risk analysis.

Differentiates early-retirement sequence risk (where poor early returns
cause permanent portfolio damage) from mid/late-retirement periods.

Addresses the code-review finding that sequence of returns risk was not
differentiated by retirement phase.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
from numpy.typing import NDArray


# The "risk zone" — years where sequence risk has the highest impact
# Research (Kitces, Pfau) shows the 5 years before and 10 years after
# retirement are the most critical for sequence of returns risk
RISK_ZONE_PRE_RETIREMENT_YEARS = 5
RISK_ZONE_POST_RETIREMENT_YEARS = 10


def calculate_sequence_risk_score(
    returns: NDArray,
    withdrawal_rates: NDArray,
    years_in_retirement: int = 0,
    decay_constant: float = 7.0,
) -> NDArray:
    """Calculate a per-simulation sequence risk score.

    Higher scores indicate worse sequence-of-returns luck in the critical
    early retirement period.

    The score weights early returns more heavily using an exponentially
    decaying weight function:
        w(t) = exp(-t / τ)  where τ = 7 years

    Args:
        returns: (n_simulations, n_years) array of returns
        withdrawal_rates: (n_simulations, n_years) array of withdrawal rates
        years_in_retirement: Current years into retirement

    Returns:
        (n_simulations,) risk scores (higher = worse sequence).
    """
    n_sims, n_years = returns.shape
    # Sequence risk decay constant (years). Controls how quickly sequence risk
    # diminishes after retirement. Research range: 5-10 years.
    # Bengen (1994): ~5 years; Kitces (2008): ~10 years; Pfau (2015): ~7 years.

    weights = np.exp(-np.arange(n_years) / decay_constant)
    weights /= weights.sum()

    # Score = -weighted average of early returns (negative returns = high risk)
    weighted_returns = returns * weights[np.newaxis, :]
    score = -weighted_returns.sum(axis=1)

    # Amplify score during the risk zone
    if years_in_retirement <= RISK_ZONE_POST_RETIREMENT_YEARS:
        # Risk amplifier for early retirement years:
        # At year 0: amplifier = 1.5 (50% amplification)
        # At risk_zone boundary: amplifier = 1.0 (no amplification)
        # Formula: 1.0 + 0.5 * max(0, 1 - years/zone_length)
        # This captures the "sequence risk zone" concept where early losses
        # have outsized impact due to compounding on a shrinking base.
        amplifier = 1.0 + 0.5 * max(0, 1 - years_in_retirement / RISK_ZONE_POST_RETIREMENT_YEARS)
        score *= amplifier

    return score


def identify_risk_zone(
    current_age: int,
    retirement_age: int,
) -> dict[str, bool | int]:
    """Determine if the person is in the sequence-risk danger zone.

    The "risk zone" spans from 5 years before retirement to 10 years after.

    Returns:
        Dict with risk zone info.
    """
    years_to_retirement = retirement_age - current_age
    years_in_retirement = -years_to_retirement  # Negative if pre-retirement

    in_pre_zone = 0 <= years_to_retirement <= RISK_ZONE_PRE_RETIREMENT_YEARS
    in_post_zone = 0 <= years_in_retirement <= RISK_ZONE_POST_RETIREMENT_YEARS
    in_risk_zone = in_pre_zone or in_post_zone

    return {
        "in_risk_zone": in_risk_zone,
        "in_pre_retirement_zone": in_pre_zone,
        "in_post_retirement_zone": in_post_zone,
        "years_to_retirement": max(0, years_to_retirement),
        "years_in_retirement": max(0, years_in_retirement),
        "risk_zone_years_remaining": (
            RISK_ZONE_POST_RETIREMENT_YEARS - max(0, years_in_retirement)
            if in_post_zone
            else years_to_retirement + RISK_ZONE_POST_RETIREMENT_YEARS
            if in_pre_zone
            else 0
        ),
    }


def apply_sequence_risk_adjustment(
    withdrawal_rate: float,
    risk_info: dict,
    base_reduction: float = 0.005,
) -> float:
    """Suggest withdrawal rate reduction during the risk zone.

    During the critical sequence-risk window, reducing withdrawals by
    0.5% can significantly improve portfolio survival.

    Args:
        withdrawal_rate: Current planned withdrawal rate
        risk_info: Output from identify_risk_zone()
        base_reduction: Maximum rate reduction (default 0.5%)

    Returns:
        Adjusted withdrawal rate.
    """
    if not risk_info["in_risk_zone"]:
        return withdrawal_rate

    # Scale reduction: full reduction at start of zone, tapering off
    remaining = risk_info["risk_zone_years_remaining"]
    total_zone = RISK_ZONE_PRE_RETIREMENT_YEARS + RISK_ZONE_POST_RETIREMENT_YEARS
    reduction_factor = remaining / total_zone

    adjusted_rate = withdrawal_rate - base_reduction * reduction_factor
    return max(adjusted_rate, 0.02)  # Never reduce below 2%


def sequence_risk_adjusted_returns(
    returns: NDArray,
    years_since_retirement: int,
    risk_premium: float = 0.01,
    decay_constant: float = 7.0,
) -> NDArray:
    """Apply a risk premium during the sequence risk zone.

    During the risk zone, we apply a slight downward adjustment to model
    the conservative allocation shift that many advisors recommend.

    Args:
        returns: (n_simulations,) array of returns for this year
        years_since_retirement: How many years into retirement
        risk_premium: Annual risk premium to apply during zone

    Returns:
        Adjusted returns array.
    """
    if years_since_retirement < 0 or years_since_retirement > RISK_ZONE_POST_RETIREMENT_YEARS:
        return returns

    # Taper the adjustment: full at year 0, zero at end of zone
    taper = 1 - years_since_retirement / RISK_ZONE_POST_RETIREMENT_YEARS
    adjustment = risk_premium * taper

    return returns - adjustment
