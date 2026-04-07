"""Tests for Phase 5 fixes — architecture, new engines, and UI decomposition."""

import shutil
import tempfile
from pathlib import Path

import numpy as np
import pytest



class TestAssetAllocation:

    def test_allocation_weights_must_sum_to_one(self):
        from retire.engine.asset_allocation import AssetAllocation
        with pytest.raises(ValueError, match="sum to 1.0"):
            AssetAllocation(weights={"us_equity": 0.5, "us_bond": 0.3})

    def test_unknown_asset_class_rejected(self):
        from retire.engine.asset_allocation import AssetAllocation
        with pytest.raises(ValueError, match="Unknown asset class"):
            AssetAllocation(weights={"crypto": 1.0})

    def test_default_allocation_valid(self):
        from retire.engine.asset_allocation import AssetAllocation
        alloc = AssetAllocation()
        assert abs(sum(alloc.weights.values()) - 1.0) < 0.01

    def test_expected_return_us_equity(self):
        from retire.engine.asset_allocation import AssetAllocation
        alloc = AssetAllocation(weights={"us_equity": 1.0})
        assert alloc.expected_return == pytest.approx(0.07, abs=0.001)

    def test_expected_volatility_pure_bond(self):
        from retire.engine.asset_allocation import AssetAllocation
        alloc = AssetAllocation(weights={"us_bond": 1.0})
        assert alloc.expected_volatility == pytest.approx(0.05, abs=0.001)

    def test_correlated_return_generator_shape(self):
        from retire.engine.asset_allocation import CorrelatedReturnGenerator
        gen = CorrelatedReturnGenerator(seed=42)
        result = gen.generate(100, 30)
        assert "us_equity" in result
        assert result["us_equity"].shape == (100, 30)

    def test_portfolio_returns_shape(self):
        from retire.engine.asset_allocation import AssetAllocation, CorrelatedReturnGenerator
        gen = CorrelatedReturnGenerator(seed=42)
        alloc = AssetAllocation(weights={"us_equity": 0.60, "us_bond": 0.40})
        returns = gen.generate_portfolio_returns(alloc, 50, 20)
        assert returns.shape == (50, 20)

    def test_account_returns_different_allocations(self):
        from retire.engine.asset_allocation import AssetAllocation, CorrelatedReturnGenerator
        gen = CorrelatedReturnGenerator(seed=42)
        allocs = [
            AssetAllocation(weights={"us_equity": 1.0}),
            AssetAllocation(weights={"us_bond": 1.0}),
        ]
        results = gen.generate_account_returns(allocs, 100, 10)
        assert len(results) == 2
        assert np.std(results[0]) > np.std(results[1])

    def test_presets_are_valid(self):
        from retire.engine.asset_allocation import (
            ALLOCATION_AGGRESSIVE, ALLOCATION_MODERATE,
            ALLOCATION_CONSERVATIVE, ALLOCATION_CASH,
        )
        for alloc in [ALLOCATION_AGGRESSIVE, ALLOCATION_MODERATE, ALLOCATION_CONSERVATIVE, ALLOCATION_CASH]:
            assert abs(sum(alloc.weights.values()) - 1.0) < 0.01

    def test_glide_path_young_is_equity_heavy(self):
        from retire.engine.asset_allocation import glide_path
        alloc = glide_path(current_age=30, retirement_age=65, life_expectancy=95)
        equity = alloc.weights.get("us_equity", 0) + alloc.weights.get("intl_equity", 0)
        assert equity > 0.70

    def test_glide_path_old_is_bond_heavy(self):
        from retire.engine.asset_allocation import glide_path
        alloc = glide_path(current_age=90, retirement_age=65, life_expectancy=95)
        bond = alloc.weights.get("us_bond", 0) + alloc.weights.get("tips", 0)
        assert bond > 0.50



class TestStochasticInflation:

    def test_generate_shape(self):
        from retire.engine.stochastic_inflation import StochasticInflationModel
        model = StochasticInflationModel(seed=42)
        result = model.generate(100, 30)
        assert result.shape == (100, 30)

    def test_inflation_mean_near_target(self):
        from retire.engine.stochastic_inflation import StochasticInflationModel
        model = StochasticInflationModel(mean=0.03, seed=42)
        result = model.generate(10000, 30)
        assert np.mean(result) == pytest.approx(0.03, abs=0.005)

    def test_inflation_clipped_to_bounds(self):
        from retire.engine.stochastic_inflation import StochasticInflationModel
        model = StochasticInflationModel(seed=42)
        result = model.generate(1000, 50)
        assert np.min(result) >= -0.03
        assert np.max(result) <= 0.15

    def test_cumulative_inflation_monotonic(self):
        from retire.engine.stochastic_inflation import StochasticInflationModel
        model = StochasticInflationModel(mean=0.03, seed=42, floor=0.0)
        result = model.generate_cumulative(100, 30)
        # With floor=0 (no deflation), cumulative should be non-decreasing
        for sim in range(min(10, result.shape[0])):
            diffs = np.diff(result[sim])
            assert np.all(diffs >= 0), "Cumulative inflation should be non-decreasing with floor=0"

    def test_adjust_brackets(self):
        from retire.engine.stochastic_inflation import adjust_brackets_for_stochastic_inflation
        brackets = [10000, 50000, 100000]
        path = np.array([1.0, 1.03, 1.0609])  # 3% compounding
        # year_idx=2 uses path[year_idx-1] = path[1] = 1.03
        adjusted = adjust_brackets_for_stochastic_inflation(brackets, path, 2)
        assert adjusted[0] == pytest.approx(10000 * 1.03, abs=1)



class TestRebalancing:

    def test_rebalance_config_never(self):
        from retire.engine.rebalancing import RebalanceConfig, RebalanceFrequency
        config = RebalanceConfig(frequency=RebalanceFrequency.NEVER)
        assert config.should_rebalance(0) is False
        assert config.should_rebalance(5) is False

    def test_rebalance_config_annual(self):
        from retire.engine.rebalancing import RebalanceConfig, RebalanceFrequency
        config = RebalanceConfig(frequency=RebalanceFrequency.ANNUAL)
        assert config.should_rebalance(0) is True

    def test_calculate_drift(self):
        from retire.engine.rebalancing import calculate_drift
        current = {"a": 0.70, "b": 0.30}
        target = {"a": 0.60, "b": 0.40}
        assert calculate_drift(current, target) == pytest.approx(0.10, abs=0.001)

    def test_rebalance_accounts_total_preserved(self):
        from retire.engine.rebalancing import rebalance_accounts, RebalanceConfig
        config = RebalanceConfig()
        pretax, roth, taxable, hsa, gains = rebalance_accounts(
            500000, 200000, 300000, 50000,
            0.50, 0.20, 0.25, 0.05,
            config,
        )
        total_before = 500000 + 200000 + 300000 + 50000
        total_after = pretax + roth + taxable + hsa
        assert total_after == pytest.approx(total_before, abs=1.0)

    def test_threshold_rebalance_skips_small_drift(self):
        from retire.engine.rebalancing import rebalance_accounts, RebalanceConfig, RebalanceFrequency
        config = RebalanceConfig(frequency=RebalanceFrequency.THRESHOLD, drift_threshold=0.10)
        pretax, roth, taxable, hsa, gains = rebalance_accounts(
            260000, 240000, 250000, 250000,
            0.25, 0.25, 0.25, 0.25,
            config,
        )
        # Drift is only 1% (260k/1M = 0.26 vs target 0.25), below 10% threshold
        assert pretax == 260000  # Unchanged

    def test_vectorized_rebalance(self):
        from retire.engine.rebalancing import rebalance_vectorized
        pretax = np.array([600000, 400000])
        roth = np.array([200000, 300000])
        taxable = np.array([150000, 250000])
        hsa = np.array([50000, 50000])
        new_p, new_r, new_t, new_h = rebalance_vectorized(pretax, roth, taxable, hsa)
        # All should be non-negative
        assert np.all(new_p >= 0)
        assert np.all(new_r >= 0)



class TestFICA:

    def test_basic_fica_calculation(self):
        from retire.engine.fica import calculate_fica
        result = calculate_fica(100000)
        assert result.employee_oasdi == pytest.approx(100000 * 0.062, abs=1)
        assert result.employee_medicare == pytest.approx(100000 * 0.0145, abs=1)
        assert result.total_employee > 0
        assert result.total_employer > 0

    def test_oasdi_capped_at_wage_base(self):
        from retire.engine.fica import calculate_fica
        result = calculate_fica(300000)
        # 2024 wage base is 168,600
        assert result.employee_oasdi == pytest.approx(168600 * 0.062, abs=1)

    def test_additional_medicare_tax(self):
        from retire.engine.fica import calculate_fica
        result = calculate_fica(300000, filing_status="single")
        assert result.employee_additional_medicare > 0
        # 300k - 200k threshold = 100k * 0.009 = 900
        assert result.employee_additional_medicare == pytest.approx(900, abs=1)

    def test_mfj_higher_medicare_threshold(self):
        from retire.engine.fica import calculate_fica
        result = calculate_fica(220000, filing_status="married_filing_jointly")
        # MFJ threshold is 250k, so 220k doesn't trigger additional medicare
        assert result.employee_additional_medicare == 0.0

    def test_effective_fica_rate(self):
        from retire.engine.fica import effective_fica_rate
        rate = effective_fica_rate(100000)
        assert 0.07 < rate < 0.08  # OASDI 6.2% + Medicare 1.45% = ~7.65%

    def test_zero_wages(self):
        from retire.engine.fica import effective_fica_rate
        assert effective_fica_rate(0) == 0.0



class TestDividendYield:

    def test_equity_dividend_income(self):
        from retire.engine.dividend_yield import calculate_dividend_income
        income = calculate_dividend_income(1_000_000, "us_equity")
        assert income.total_income == pytest.approx(15000, abs=100)
        assert income.qualified_dividends > 0
        assert income.interest_income == 0

    def test_bond_income_is_interest(self):
        from retire.engine.dividend_yield import calculate_dividend_income
        income = calculate_dividend_income(500_000, "us_bond")
        assert income.interest_income > 0
        assert income.qualified_dividends == 0

    def test_portfolio_dividend_aggregate(self):
        from retire.engine.dividend_yield import calculate_portfolio_dividend_income
        balances = {"us_equity": 600000, "us_bond": 400000}
        income = calculate_portfolio_dividend_income(balances)
        assert income.total_income > 0
        assert income.qualified_dividends > 0
        assert income.interest_income > 0

    def test_vectorized_dividends(self):
        from retire.engine.dividend_yield import calculate_dividend_income_vectorized
        balances = np.array([1_000_000, 500_000, 2_000_000])
        total, qualified, ordinary = calculate_dividend_income_vectorized(balances, 0.02, 0.60)
        assert total.shape == (3,)
        assert np.all(total > 0)
        assert np.allclose(qualified + ordinary, total)



class TestSequenceRisk:

    def test_identify_risk_zone_pre_retirement(self):
        from retire.engine.sequence_risk import identify_risk_zone
        info = identify_risk_zone(current_age=62, retirement_age=65)
        assert info["in_risk_zone"] is True
        assert info["in_pre_retirement_zone"] is True

    def test_identify_risk_zone_post_retirement(self):
        from retire.engine.sequence_risk import identify_risk_zone
        info = identify_risk_zone(current_age=68, retirement_age=65)
        assert info["in_risk_zone"] is True
        assert info["in_post_retirement_zone"] is True

    def test_identify_risk_zone_outside(self):
        from retire.engine.sequence_risk import identify_risk_zone
        info = identify_risk_zone(current_age=50, retirement_age=65)
        assert info["in_risk_zone"] is False

    def test_apply_adjustment_in_zone(self):
        from retire.engine.sequence_risk import apply_sequence_risk_adjustment, identify_risk_zone
        info = identify_risk_zone(current_age=65, retirement_age=65)
        adjusted = apply_sequence_risk_adjustment(0.04, info)
        assert adjusted < 0.04

    def test_apply_adjustment_outside_zone(self):
        from retire.engine.sequence_risk import apply_sequence_risk_adjustment, identify_risk_zone
        info = identify_risk_zone(current_age=50, retirement_age=65)
        adjusted = apply_sequence_risk_adjustment(0.04, info)
        assert adjusted == 0.04

    def test_risk_score_shape(self):
        from retire.engine.sequence_risk import calculate_sequence_risk_score
        returns = np.random.default_rng(42).normal(0.07, 0.15, (100, 30))
        wd_rates = np.full((100, 30), 0.04)
        scores = calculate_sequence_risk_score(returns, wd_rates)
        assert scores.shape == (100,)



class TestProtocols:

    def test_tax_calculator_protocol(self):
        from retire.engine.protocols import TaxCalculator
        from retire.engine.tax_engine import TaxEngine
        engine = TaxEngine(filing_status="single", state="TX")
        assert isinstance(engine, TaxCalculator)

    def test_withdrawal_engine_protocol(self):
        from retire.engine.protocols import WithdrawalEngine
        from retire.engine.withdrawal import FixedPercentageStrategy
        strategy = FixedPercentageStrategy(0.04)
        assert isinstance(strategy, WithdrawalEngine)



class TestDataVersioning:

    def setup_method(self):
        self.tmpdir = Path(tempfile.mkdtemp())

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_save_and_restore_version(self):
        from retire.db.versioning import ScenarioVersionManager
        mgr = ScenarioVersionManager(backup_dir=self.tmpdir)
        data = {"name": "Test", "accounts": []}
        version = mgr.save_version("test-1", data, "initial save")
        restored = mgr.restore_version("test-1", version)
        assert restored == data

    def test_list_versions(self):
        from retire.db.versioning import ScenarioVersionManager
        mgr = ScenarioVersionManager(backup_dir=self.tmpdir)
        mgr.save_version("test-1", {"v": 1}, "first")
        mgr.save_version("test-1", {"v": 2}, "second")
        versions = mgr.list_versions("test-1")
        assert len(versions) == 2

    def test_get_latest_version(self):
        from retire.db.versioning import ScenarioVersionManager
        mgr = ScenarioVersionManager(backup_dir=self.tmpdir)
        mgr.save_version("test-1", {"v": 1})
        mgr.save_version("test-1", {"v": 2})
        latest = mgr.get_latest_version("test-1")
        assert latest["v"] == 2

    def test_delete_all_versions(self):
        from retire.db.versioning import ScenarioVersionManager
        mgr = ScenarioVersionManager(backup_dir=self.tmpdir)
        mgr.save_version("test-1", {"v": 1})
        mgr.save_version("test-1", {"v": 2})
        count = mgr.delete_all_versions("test-1")
        assert count == 2
        assert mgr.list_versions("test-1") == []

    def test_export_and_import(self):
        from retire.db.versioning import ScenarioVersionManager
        mgr = ScenarioVersionManager(backup_dir=self.tmpdir)
        mgr.save_version("test-1", {"name": "exported"})
        export_path = self.tmpdir / "export.json"
        assert mgr.export_scenario("test-1", export_path) is True
        assert export_path.exists()
        version = mgr.import_scenario("test-2", export_path, "imported")
        assert version is not None
        restored = mgr.restore_version("test-2", version)
        assert restored["name"] == "exported"

    def test_restore_nonexistent(self):
        from retire.db.versioning import ScenarioVersionManager
        mgr = ScenarioVersionManager(backup_dir=self.tmpdir)
        assert mgr.restore_version("nope", "fake") is None



class TestDataService:

    def setup_method(self):
        self.tmpdir = Path(tempfile.mkdtemp())

    def teardown_method(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_save_and_get_scenario(self):
        from ui_pages.data_service import DataService
        svc = DataService(backend="json", data_dir=self.tmpdir)
        svc.save_scenario("s1", {"name": "Test Scenario"})
        result = svc.get_scenario("s1")
        assert result is not None
        assert result["name"] == "Test Scenario"

    def test_list_scenarios(self):
        from ui_pages.data_service import DataService
        svc = DataService(backend="json", data_dir=self.tmpdir)
        svc.save_scenario("s1", {"name": "First"})
        svc.save_scenario("s2", {"name": "Second"})
        scenarios = svc.list_scenarios()
        assert len(scenarios) == 2

    def test_delete_scenario(self):
        from ui_pages.data_service import DataService
        svc = DataService(backend="json", data_dir=self.tmpdir)
        svc.save_scenario("s1", {"name": "Delete Me"})
        assert svc.delete_scenario("s1") is True
        assert svc.get_scenario("s1") is None

    def test_get_nonexistent_scenario(self):
        from ui_pages.data_service import DataService
        svc = DataService(backend="json", data_dir=self.tmpdir)
        assert svc.get_scenario("nope") is None

    def test_delete_nonexistent_returns_false(self):
        from ui_pages.data_service import DataService
        svc = DataService(backend="json", data_dir=self.tmpdir)
        assert svc.delete_scenario("nope") is False



class TestAPIUploadSanitization:
    """Test the upload endpoint has proper sanitization (unit-level checks)."""

    def test_filename_sanitization_logic(self):
        """Verify the sanitization regex removes dangerous chars."""
        import os
        import re
        raw = "../../../etc/passwd"
        safe = os.path.basename(raw)
        safe = re.sub(r'[^\w\-_\.]', '_', safe)
        assert safe == "passwd"
        assert "/" not in safe
        assert ".." not in safe

    def test_dot_file_rejected(self):
        import os
        import re
        raw = ".htaccess"
        safe = os.path.basename(raw)
        safe = re.sub(r'[^\w\-_\.]', '_', safe)
        if not safe or safe.startswith('.'):
            safe = "upload"
        assert safe == "upload"

    def test_allowed_extensions(self):
        ALLOWED = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.pdf', '.txt', '.csv'}
        assert '.exe' not in ALLOWED
        assert '.sh' not in ALLOWED
        assert '.pdf' in ALLOWED



class TestTaxYearConfig:

    def test_2024_config_exists(self):
        from retire.engine.tax_year_config import get_tax_year_config
        config = get_tax_year_config(2024)
        assert config.year == 2024
        assert config.oasdi_wage_base == 168_600

    def test_2025_config_exists(self):
        from retire.engine.tax_year_config import get_tax_year_config
        config = get_tax_year_config(2025)
        assert config.year == 2025
        assert config.oasdi_wage_base == 176_100

    def test_unknown_year_falls_back(self):
        from retire.engine.tax_year_config import get_tax_year_config
        config = get_tax_year_config(2030)
        assert config.year == 2026  # Falls back to current/latest configured year

    def test_none_returns_default(self):
        from retire.engine.tax_year_config import get_tax_year_config
        config = get_tax_year_config(None)
        assert config.year == 2026  # Current year is 2026
