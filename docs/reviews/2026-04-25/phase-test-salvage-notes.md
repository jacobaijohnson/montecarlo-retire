# Phase Test Salvage Notes

**Purpose**: Capture genuinely behavioral assertions from the six phase-named test files
deleted in `chore/delete-obvious-dead-code` (P1.3), so they can be redistributed into
domain-named test files during P8.

**Deleted files**:
- `tests/test_phase2_3_4_fixes.py`
- `tests/test_phase4_integration.py`
- `tests/test_phase5_fixes.py`
- `tests/test_critical_fixes.py`
- `tests/test_req_remediation.py`
- `tests/test_wiring_verification.py`

**Methodology**: Excluded source-grep tests (read file content and assert strings),
type-assertion tests (`hasattr`, `isinstance` with no semantic value), and tautologies.
Kept tests that exercise real financial calculations, call the simulator end-to-end,
or verify observable behavioral contracts.

---

## From `test_phase2_3_4_fixes.py`

### Target file: `tests/test_tax_engine.py` (or new `tests/test_filing_status.py`)
```python
class TestHeadOfHouseholdBrackets:
    """HoH filing status gets its own brackets."""

    def test_hoh_brackets_exist(self):
        from retire.engine.tax_engine import FEDERAL_BRACKETS_HOH_2024
        assert len(FEDERAL_BRACKETS_HOH_2024) == 7
        assert FEDERAL_BRACKETS_HOH_2024[0].rate == 0.10
        assert FEDERAL_BRACKETS_HOH_2024[0].max_income == 16550

    def test_hoh_cap_gains_brackets_exist(self):
        from retire.engine.tax_engine import CAPITAL_GAINS_BRACKETS_HOH_2024
        assert len(CAPITAL_GAINS_BRACKETS_HOH_2024) == 3
        assert CAPITAL_GAINS_BRACKETS_HOH_2024[0].max_income == 63000

    def test_hoh_engine_uses_hoh_brackets(self):
        from retire.engine.tax_engine import TaxEngine, FEDERAL_BRACKETS_HOH_2024, CAPITAL_GAINS_BRACKETS_HOH_2024
        engine = TaxEngine(filing_status="head_of_household", state="TX")
        assert engine.federal_brackets == FEDERAL_BRACKETS_HOH_2024
        assert engine.capital_gains_brackets == CAPITAL_GAINS_BRACKETS_HOH_2024
        assert engine.standard_deduction == 21900

    def test_hoh_tax_less_than_single_more_than_mfj(self):
        from retire.engine.tax_engine import TaxEngine
        single = TaxEngine(filing_status="single", state="TX")
        hoh = TaxEngine(filing_status="head_of_household", state="TX")
        mfj = TaxEngine(filing_status="married_filing_jointly", state="TX")
        income = 100000
        assert mfj.calculate_federal_tax(income) < hoh.calculate_federal_tax(income) < single.calculate_federal_tax(income)
```

### Target file: `tests/test_models.py`
```python
class TestPensionDetailsThreadSafety:
    """PensionDetails methods must not mutate self."""

    def test_get_single_life_benefit_no_mutation(self):
        from retire.models.income import PensionDetails, SurvivorOption
        pension = PensionDetails(years_of_service=30, final_average_salary=100000, multiplier=0.02, survivor_option=SurvivorOption.JOINT_50)
        original_option = pension.survivor_option
        pension.get_single_life_benefit()
        assert pension.survivor_option == original_option

    def test_concurrent_access_safe(self):
        import threading
        from retire.models.income import PensionDetails, SurvivorOption
        pension = PensionDetails(years_of_service=30, final_average_salary=100000, multiplier=0.02, survivor_option=SurvivorOption.JOINT_50)
        results, errors = [], []
        def call_single_life():
            try:
                results.append(pension.get_single_life_benefit())
            except Exception as e:
                errors.append(e)
        threads = [threading.Thread(target=call_single_life) for _ in range(10)]
        for t in threads: t.start()
        for t in threads: t.join()
        assert len(errors) == 0
        assert all(r == results[0] for r in results)
```

### Target file: `tests/test_social_security.py`
```python
class TestFRAByBirthYear:
    """Full Retirement Age is correct for each birth year cohort."""

    @pytest.mark.parametrize("birth_year,expected_fra,expected_fra_months", [
        (1954, 66, 66 * 12),
        (1955, 66, 66 * 12 + 2),
        (1956, 66, 66 * 12 + 4),
        (1957, 67, 66 * 12 + 6),
        (1958, 67, 66 * 12 + 8),
        (1959, 67, 66 * 12 + 10),
        (1960, 67, 67 * 12),
    ])
    def test_fra_by_birth_year(self, birth_year, expected_fra, expected_fra_months):
        from datetime import date
        from retire.models.person import Person
        p = Person(name="Test", birth_date=date(birth_year, 6, 1))
        assert p.full_retirement_age == expected_fra
        assert p.full_retirement_age_months == expected_fra_months
```

### Target file: `tests/test_withdrawal_strategies.py`
```python
class TestVPWAcademicFormula:
    """VPW uses the annuity factor formula, not a lookup table."""

    def test_vpw_uses_annuity_factor(self):
        from retire.engine.withdrawal import VariablePercentageStrategy
        strategy = VariablePercentageStrategy(life_expectancy=95)
        years_remaining = 30
        real_return = 0.03
        annuity_factor = (1 - (1 + real_return) ** (-years_remaining)) / real_return
        expected_rate = 1.0 / annuity_factor
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000, initial_balance=1000000,
            year=0, inflation_cumulative=1.0, prior_withdrawal=0, current_age=65,
        )
        actual_rate = withdrawal / 1000000
        assert abs(actual_rate - expected_rate) < 0.001

    def test_vpw_floor_at_3_percent(self):
        from retire.engine.withdrawal import VariablePercentageStrategy
        strategy = VariablePercentageStrategy(life_expectancy=120)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000, initial_balance=1000000,
            year=0, inflation_cumulative=1.0, prior_withdrawal=0, current_age=50,
        )
        assert withdrawal / 1000000 >= 0.03

    def test_vpw_ceiling_at_15_percent(self):
        from retire.engine.withdrawal import VariablePercentageStrategy
        strategy = VariablePercentageStrategy(life_expectancy=95)
        withdrawal = strategy.calculate_withdrawal(
            portfolio_balance=1000000, initial_balance=1000000,
            year=0, inflation_cumulative=1.0, prior_withdrawal=0, current_age=94,
        )
        assert withdrawal / 1000000 <= 0.15
```

### Target file: `tests/test_monte_carlo.py` (or `tests/test_simulator.py`)
```python
def test_roth_conversion_with_progressive_tax():
    """Roth conversion strategy runs end-to-end without error."""
    # Verifies progressive tax is used, not a flat 12%
    from datetime import date
    from retire.models.person import Person
    from retire.models.scenario import Scenario
    from retire.models.account import Account, AccountType
    from retire.engine.simulator import Simulator, SimulationConfig
    scenario = Scenario(
        name="Roth Test",
        primary=Person(name="Test", birth_date=date(1966,1,1), retirement_age=62, ss_claiming_age=67, estimated_ss_benefit=2500),
        expected_return=0.07, annual_expenses=60000,
        roth_conversion_strategy=True, roth_conversion_limit=50000,
    )
    scenario.accounts = [
        Account(name="401k", account_type=AccountType.TRADITIONAL_401K, balance=500000, owner="primary"),
        Account(name="Roth IRA", account_type=AccountType.ROTH_IRA, balance=100000, owner="primary"),
    ]
    result = Simulator(scenario, SimulationConfig(num_simulations=100, random_seed=42)).run()
    assert result.success_rate >= 0
```

---

## From `test_phase4_integration.py`

All tests are genuinely behavioral end-to-end integration tests. Redistribute to a new
`tests/test_integration_phase4.py` or merge into `tests/test_income_stream_integration.py`.

**Key behavioral contracts verified**:
1. Simulator completes without error when `HealthcareConfig` is present.
2. `HealthcareConfig` with high costs (premium $2000/mo) materially reduces success rate.
3. Positive rental cash flow improves or maintains success rate vs. no real estate.
4. Property sale at `planned_sale_age` credits taxable account (no crash).
5. Active mortgage ($2,200/mo) increases withdrawal needs; simulation completes.
6. Debts with `payoff_date` in the past are skipped (no phantom expenses).
7. `TAX_FREE` income stream helps at least as much as equivalent `ORDINARY` stream.
8. Mixed tax treatments (ORDINARY + CAPITAL_GAINS + TAX_FREE) run without error.
9. Combined: all four Phase 4 features together (healthcare + RE + debt + income streams).
10. Rental income offsets debt payment burden.

All test classes and their fixtures should be preserved as-is in the new domain file.

---

## From `test_phase5_fixes.py`

### Target file: `tests/test_asset_allocation.py` (new)
Full `TestAssetAllocation` class — all 10 tests are behavioral:
- Weights must sum to 1.0 (ValueError raised if not)
- Unknown asset class rejected
- Expected return for US equity ≈ 7%
- CorrelatedReturnGenerator shape (n_sims × n_years)
- Glide path: age 30 → equity > 70%; age 90 → bond > 50%

### Target file: `tests/test_stochastic_inflation.py` (or add to existing)
Full `TestStochasticInflation` class — all 4 tests behavioral:
- Shape (n_sims × n_years)
- Mean near target (within 0.005 for 10k sims)
- Clipped to bounds [-3%, 15%]
- Cumulative monotonic with floor=0

### Target file: `tests/test_rebalancing.py` (new)
Full `TestRebalancing` class — 6 tests behavioral:
- NEVER frequency → no rebalance
- Drift calculation
- Total value preserved after rebalance
- Threshold skip for < 10% drift

### Target file: `tests/test_fica.py` (or add to `test_tax_engine.py`)
Full `TestFICA` class — 6 tests behavioral with specific dollar amounts:
- OASDI wage base cap at 168,600
- Additional Medicare Tax at $300k single
- MFJ higher threshold (220k doesn't trigger)
- Effective rate ≈ 7.65%

### Target file: `tests/test_dividend_yield.py` (new)
Full `TestDividendYield` class — 4 tests behavioral.

### Target file: `tests/test_sequence_risk.py` (new)
Full `TestSequenceRisk` class — 5 tests behavioral:
- Pre-retirement zone (age 62 with retire at 65 → in_risk_zone=True)
- Post-retirement zone (age 68 → in_risk_zone=True)
- Outside zone (age 50 → in_risk_zone=False)
- Adjustment subtracts from rate in zone

### Target file: `tests/test_data_versioning.py` (new)
Full `TestDataVersioning` class — 6 tests (save/restore/list/export/import).

### Target file: `tests/test_tax_engine.py`
```python
class TestTaxYearConfig:
    def test_2024_config(self):
        from retire.engine.tax_year_config import get_tax_year_config
        config = get_tax_year_config(2024)
        assert config.year == 2024
        assert config.oasdi_wage_base == 168_600

    def test_2025_config(self):
        from retire.engine.tax_year_config import get_tax_year_config
        config = get_tax_year_config(2025)
        assert config.year == 2025
        assert config.oasdi_wage_base == 176_100

    def test_unknown_year_falls_back(self):
        from retire.engine.tax_year_config import get_tax_year_config
        config = get_tax_year_config(2030)
        assert config.year == 2026  # Latest configured year
```

---

## From `test_critical_fixes.py`

### Target file: `tests/test_money_utils.py` (new, or add to `test_models.py`)
Full `TestMoneyModule` class — all 14 tests behavioral with specific Decimal precision
contracts. Notable:
- `to_decimal(0.1)` → `Decimal("0.1")` (not `Decimal(0.1)`)
- `money_round(Decimal("100.455"))` → `Decimal("100.46")` (ROUND_HALF_UP)
- `calculate_progressive_tax(25_000, [(10_000, 0.10), (inf, 0.20)])` → `4000.00`
- `compound_growth(1_000_000, 0.07, 40)` → within $1 of `14_974_458.36`

### Target file: `tests/test_tax_engine.py`
```python
class TestTaxEngineDecimalPrecision:
    def test_federal_tax_single_100k(self):
        from retire.engine.tax_engine import TaxEngine
        te = TaxEngine(filing_status="single", state="CA")
        tax = te.calculate_federal_tax(100_000, year_offset=0)
        assert abs(tax - 13841.0) < 1.0

    def test_scalar_vs_vectorized_within_2_dollars(self):
        from retire.engine.tax_engine import TaxEngine
        import numpy as np
        te = TaxEngine(filing_status="single", state="CA")
        scalar_tax = te.calculate_federal_tax(150_000, capital_gains=20_000, year_offset=0)
        vec_tax = te.calculate_federal_tax_vectorized(np.array([150_000.0]), np.array([20_000.0]), year_offset=0)[0]
        assert abs(scalar_tax - vec_tax) < 2.0
```

### Target file: `tests/test_models.py`
```python
class TestGraduatedSuccessMetrics:
    """Simulator populates partial success rate and funded ratio metrics."""

    def test_graduated_metrics_populated(self):
        # ... (full test from test_critical_fixes.py TestGraduatedSuccessMetrics.test_simulator_produces_graduated_metrics)
        result.partial_success_rate >= result.success_rate
        result.average_funded_ratio > 0
        result.funded_ratio_p10 <= result.funded_ratio_p25
        result.funded_ratio_p25 <= result.median_funded_ratio

    def test_high_success_scenario(self):
        # 30k expenses → success_rate > 0.8, funded_ratio > 1.0, shortfall_years < 5

    def test_partial_success_populated_even_for_low_success(self):
        # 120k expenses, small portfolio → partial_success_rate > 0
```

### Target file: `tests/test_models.py`
Full `TestRetirementExtrasPackage` behavioral tests:
- `HealthcareCosts().calculate_annual_cost(70, household_size=1)` → coverage_type=="medicare", total > 0
- `BridgeIncome(40_000, 60, 65).get_income_at_age(62)` → 40_000; at 66 → 0
- `PensionIncome(3000, 65, has_cola=True).get_annual_benefit(67, years_receiving=2)` → > 3000*12
- `SpendingPhases().get_spending_multiplier(70, 65)` → ("go_go", 1.0); at 80 → ("slow_go", 0.80)
- `analyze_ss_claiming(pia=2500, current_age=60, life_expectancy=90)` → optimal_claiming_age in 62..70

---

## From `test_req_remediation.py`

This file is primarily compliance-verification tests (REQ-001 through REQ-015) that
test config validation, docker-compose contents, and integration structure. Many are
source-grep or infrastructure assertions.

### Behavioral tests worth redistributing:

**Target: `tests/test_tax_engine.py`** — IRMAA surcharge tests:
```python
def test_irmaa_tier1_surcharge_single():
    from retire.engine.withdrawal import get_irmaa_surcharge, IRMAA_THRESHOLDS_BY_YEAR
    tier1_threshold = IRMAA_THRESHOLDS_BY_YEAR[2024]["single"][0][0]
    tier1_surcharge = IRMAA_THRESHOLDS_BY_YEAR[2024]["single"][0][1]
    # MAGI just above tier 1 → triggers Tier 1 surcharge
    surcharge = get_irmaa_surcharge(tier1_threshold + 1, is_married=False, year=2024)
    assert surcharge == tier1_surcharge

def test_irmaa_no_surcharge_below_threshold():
    from retire.engine.withdrawal import get_irmaa_surcharge, IRMAA_THRESHOLDS_BY_YEAR
    threshold = IRMAA_THRESHOLDS_BY_YEAR[2024]["single"][0][0]
    surcharge = get_irmaa_surcharge(threshold - 1, is_married=False, year=2024)
    assert surcharge == 0.0
```

**Note**: Tests that imported `IRMAA_THRESHOLDS_SINGLE` should be updated to use
`IRMAA_THRESHOLDS_BY_YEAR[2024]["single"]` directly (the backward-compat alias is
deleted in this branch).

**Target: `tests/test_monte_carlo.py`** — Statistical validity:
```python
def test_success_rate_bounded_0_to_1():
    # REQ-003: success_rate must be in [0.0, 1.0]
    ...

def test_seed_produces_deterministic_results():
    # REQ-004: same seed → identical results
    ...
```

**Target: `tests/test_models.py`** — Config validation:
```python
def test_config_rejects_hardcoded_postgres_password():
    from retire.config import Settings
    with pytest.raises(ValueError, match="hardcoded credentials"):
        Settings(database_url="postgresql+asyncpg://user:retire_secure_pw@localhost/retire")

def test_production_requires_auth_secret_key():
    from retire.config import Settings
    with pytest.raises(ValueError, match="AUTH_SECRET_KEY"):
        Settings(env="production", auth_secret_key=None)
```

**Source-grep tests (skip redistribution)**:
- TestREQ013_SimulationFacade (tests that simulation_facade.py exists — file is deleted)
- TestREQ015_HealthcareIntegration (partially source-grep based)
- Tests that read docker-compose.yml, .env files, or source file contents

---

## From `test_wiring_verification.py`

All tests are genuinely behavioral — they verify that engine modules are actually
called inside the simulator year loop (not just importable). Redistribute entirely to a
new **`tests/test_simulator_wiring.py`** file.

**Key behavioral contracts**:
1. `CorrelatedReturnGenerator` is wired in: empirical mean is closer to glide-path
   expected return than to `scenario.expected_return` (0.07).
2. Different seeds → different success rates (stochastic inflation is live).
3. A 30-year-old's glide-path mean return > a 70-year-old's (different allocations).
4. Pre-tax contributions > Roth contributions after FICA deduction.
5. Simulation completes with skewed allocation (rebalancing is live).
6. Low-withdrawal scenario has higher final balance than high-withdrawal (dividends live).

All 6 test classes should be preserved essentially as-is in `tests/test_simulator_wiring.py`.

---

## Summary Table

| Source File | Target Domain File | LOC Salvaged |
|---|---|---|
| test_phase2_3_4_fixes.py | test_tax_engine.py, test_social_security.py, test_withdrawal_strategies.py, test_simulator.py | ~300 |
| test_phase4_integration.py | tests/test_integration_phase4.py (new) | ~600 |
| test_phase5_fixes.py | test_asset_allocation.py, test_tax_engine.py, test_fica.py, test_data_versioning.py | ~400 |
| test_critical_fixes.py | test_money_utils.py, test_tax_engine.py, test_models.py | ~300 |
| test_req_remediation.py | test_models.py, test_tax_engine.py (behavioral only) | ~80 |
| test_wiring_verification.py | tests/test_simulator_wiring.py (new) | ~290 |
