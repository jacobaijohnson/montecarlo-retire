"""Tests for withdrawal strategy financial correctness.

Covers:
- VPW scalar / vectorized parity
- RMD cohort-aware start age (SECURE 2.0)
- Per-lot cost-basis FIFO realized gains
- Missed-RMD 25 % excise tax
"""

from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from retire.engine.rmd import get_rmd_start_age
from retire.engine.withdrawal import (
    VariablePercentageStrategy,
    WithdrawalOptimizer,
    _vpw_annuity_rate,
    missed_rmd_excise,
)
from retire.models.account import Account, AccountType, CostBasisLot


# ---------------------------------------------------------------------------
# VPW: scalar == vectorized
# ---------------------------------------------------------------------------


class TestVPWUnification:
    def test_vpw_helper_returns_annuity_rate(self):
        """_vpw_annuity_rate(n, r) == 1 / ((1-(1+r)^-n)/r)."""
        r, n = 0.03, 20
        expected = 1.0 / ((1 - (1 + r) ** (-n)) / r)
        assert abs(_vpw_annuity_rate(n, r) - expected) < 1e-10

    def test_vpw_scalar_matches_vectorized(self):
        """Scalar and vectorized VPW must return the same rate for years=20."""
        life_expectancy = 95
        current_age = 75  # → years_remaining = 95 - 75 - 0 = 20
        strategy = VariablePercentageStrategy(life_expectancy=life_expectancy)

        balance_scalar = 500_000.0
        withdrawal_scalar = strategy.calculate_withdrawal(
            portfolio_balance=balance_scalar,
            initial_balance=balance_scalar,
            year=0,
            inflation_cumulative=1.0,
            prior_withdrawal=0.0,
            current_age=current_age,
        )

        balance_vec = np.array([balance_scalar], dtype=float)
        withdrawal_vec = strategy.calculate_withdrawal_vectorized(
            portfolio_balance=balance_vec,
            initial_balance=balance_vec,
            year=0,
            current_age=current_age,
        )

        rate_scalar = withdrawal_scalar / balance_scalar
        rate_vec = float(withdrawal_vec[0]) / balance_scalar

        assert abs(rate_scalar - rate_vec) < 1e-9, (
            f"Scalar rate={rate_scalar:.6f} != vectorized rate={rate_vec:.6f}"
        )

    def test_vpw_rate_increases_as_years_decrease(self):
        """Withdrawal rate must increase as fewer years remain."""
        r1 = _vpw_annuity_rate(30, 0.03)
        r2 = _vpw_annuity_rate(20, 0.03)
        r3 = _vpw_annuity_rate(10, 0.03)
        assert r1 < r2 < r3


# ---------------------------------------------------------------------------
# RMD cohort-aware start age (SECURE 2.0)
# ---------------------------------------------------------------------------


class TestRMDStartAge:
    def test_rmd_start_age_for_1960_cohort(self):
        """Born 1960 or later → RMD starts at 75 (SECURE 2.0 second phase)."""
        assert get_rmd_start_age(1960) == 75
        assert get_rmd_start_age(1975) == 75
        assert get_rmd_start_age(1980) == 75

    def test_rmd_start_age_for_1951_1959_cohort(self):
        """Born 1951–1959 → RMD starts at 73."""
        assert get_rmd_start_age(1951) == 73
        assert get_rmd_start_age(1955) == 73
        assert get_rmd_start_age(1959) == 73

    def test_rmd_start_age_for_pre_1951_cohort(self):
        """Born before 1951 → RMD starts at 72 (original SECURE Act)."""
        assert get_rmd_start_age(1950) == 72
        assert get_rmd_start_age(1940) == 72


# ---------------------------------------------------------------------------
# Per-lot FIFO cost basis
# ---------------------------------------------------------------------------


class TestPerLotBasisFIFO:
    """Sell 10 of 30 total shares acquired across 3 lots; verify FIFO realized gain."""

    @pytest.fixture()
    def account_with_lots(self) -> Account:
        """Account: 30 shares in 3 lots of 10 each."""
        today = date.today()
        lots = [
            CostBasisLot(
                acquired_date=date(2018, 1, 1),
                quantity=Decimal("10"),
                cost_per_share=Decimal("50"),   # lot 1: cost $500
            ),
            CostBasisLot(
                acquired_date=date(2020, 6, 1),
                quantity=Decimal("10"),
                cost_per_share=Decimal("80"),   # lot 2: cost $800
            ),
            CostBasisLot(
                acquired_date=date(2023, 3, 1),
                quantity=Decimal("10"),
                cost_per_share=Decimal("100"),  # lot 3: cost $1 000
            ),
        ]
        # Current price: $120/share → balance = 30 * 120 = $3 600
        return Account(
            name="Taxable Brokerage",
            account_type=AccountType.TAXABLE_BROKERAGE,
            balance=3600.0,
            cost_basis=2300.0,  # 500 + 800 + 1000 = 2300 (for legacy code path)
            lots=lots,
            cost_basis_method="FIFO",
        )

    def test_per_lot_basis_fifo(self, account_with_lots):
        """Selling 10 shares FIFO uses lot 1 (cost $50/share, price $120/share → gain $700)."""
        acct = account_with_lots
        gain = acct.realized_gains_for_sale(Decimal("10"))
        # Expected: 10 * (120 - 50) = 700
        assert gain == Decimal("700"), f"Expected FIFO gain of 700, got {gain}"

    def test_per_lot_basis_lifo(self, account_with_lots):
        """Selling 10 shares LIFO uses lot 3 (cost $100/share, price $120/share → gain $200)."""
        acct = account_with_lots.model_copy(update={"cost_basis_method": "LIFO"})
        gain = acct.realized_gains_for_sale(Decimal("10"))
        # Expected: 10 * (120 - 100) = 200
        assert gain == Decimal("200"), f"Expected LIFO gain of 200, got {gain}"

    def test_per_lot_basis_average(self, account_with_lots):
        """Selling 10 shares AVERAGE uses avg cost $76.67/share → gain ~$433.33."""
        acct = account_with_lots.model_copy(update={"cost_basis_method": "AVERAGE"})
        gain = acct.realized_gains_for_sale(Decimal("10"))
        # avg cost = (500 + 800 + 1000) / 30 = 76.666...
        # gain = 10 * (120 - 76.666...) = 433.333...
        assert abs(float(gain) - 433.333) < 1.0, f"Unexpected AVERAGE gain: {gain}"


# ---------------------------------------------------------------------------
# Missed-RMD excise tax
# ---------------------------------------------------------------------------


class TestMissedRMDExcise:
    def test_missed_rmd_excise_25pct(self):
        """Zero withdrawal vs $10 000 RMD → $2 500 (25%) penalty."""
        penalty = missed_rmd_excise(actual_withdrawal=0.0, required=10_000.0)
        assert penalty == 2_500.0

    def test_no_excise_when_rmd_satisfied(self):
        """Full RMD satisfied → zero excise tax."""
        penalty = missed_rmd_excise(actual_withdrawal=10_000.0, required=10_000.0)
        assert penalty == 0.0

    def test_partial_shortfall_excise(self):
        """$6 000 withdrawn vs $10 000 RMD → $1 000 (25% of $4 000 shortfall)."""
        penalty = missed_rmd_excise(actual_withdrawal=6_000.0, required=10_000.0)
        assert penalty == 1_000.0

    def test_excise_in_withdrawal_optimizer_result(self):
        """WithdrawalOptimizer should surface rmd_excise_tax in result dict."""
        from unittest.mock import MagicMock
        tax_engine = MagicMock()
        tax_engine.get_bracket_space.return_value = 0.0

        optimizer = WithdrawalOptimizer(
            pretax_balance=5_000.0,   # can only pay $5 000 of a $10 000 RMD
            roth_balance=0.0,
            taxable_balance=0.0,
            taxable_cost_basis=0.0,
        )
        result = optimizer.calculate_optimal_withdrawal(
            target_amount=5_000.0,
            rmd_amount=10_000.0,
            tax_engine=tax_engine,
        )
        # Shortfall = 10 000 - 5 000 = 5 000 → excise = 1 250
        assert result["rmd_excise_tax"] == 1_250.0
