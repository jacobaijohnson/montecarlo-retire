# Test Suite Index

Complete index of all test files and documentation for the retirement planning application test suite.

## Quick Links

- [README.md](README.md) - Main test suite documentation
- [QUICK_REFERENCE.md](QUICK_REFERENCE.md) - Quick reference for finding specific tests
- [TEST_SUITE_SUMMARY.md](TEST_SUITE_SUMMARY.md) - Executive summary of the test suite
- [run_examples.sh](run_examples.sh) - Example pytest commands

## Test Files

### Core Test Files (in recommended execution order)

| File | Tests | Lines | Description |
|------|-------|-------|-------------|
| [test_models.py](test_models.py) | 50 | 643 | Pydantic model validation and computed properties |
| [test_tax_engine.py](test_tax_engine.py) | 70 | 619 | Tax calculations (federal, state, CG, NIIT, SS) |
| [test_rmd.py](test_rmd.py) | 40 | 536 | Required Minimum Distribution calculations |
| [test_social_security.py](test_social_security.py) | 45 | 607 | Social Security benefit calculations |
| [test_withdrawal_strategies.py](test_withdrawal_strategies.py) | 45 | 730 | All withdrawal strategy implementations |
| [test_simulator.py](test_simulator.py) | 40 | 692 | Main simulation engine (accumulation + distribution) |

**Total: 243 tests, 4,039 lines of code**

### Supporting Files

| File | Size | Description |
|------|------|-------------|
| [conftest.py](conftest.py) | 208 lines | Shared pytest fixtures for all tests |
| [__init__.py](__init__.py) | 4 lines | Package initialization |

## Documentation Files

| File | Size | Description |
|------|------|-------------|
| [README.md](README.md) | 8.6K | Comprehensive test suite documentation |
| [QUICK_REFERENCE.md](QUICK_REFERENCE.md) | 9.8K | Quick reference guide for specific scenarios |
| [TEST_SUITE_SUMMARY.md](TEST_SUITE_SUMMARY.md) | 7.3K | Executive summary and validation report |
| [INDEX.md](INDEX.md) | This file | Complete index of all files |

## Helper Scripts

| File | Description |
|------|-------------|
| [run_examples.sh](run_examples.sh) | Example pytest commands and usage patterns |

## Coverage by Component

### 1. Tax Engine (test_tax_engine.py)
- ✅ Federal income tax brackets (10%, 12%, 22%, 24%, 32%, 35%, 37%)
- ✅ Capital gains tax (0%, 15%, 20%) with proper stacking
- ✅ Social Security taxation (0%, 50%, 85% thresholds)
- ✅ State income tax (all 50 states + DC)
- ✅ Net Investment Income Tax (3.8%)
- ✅ Standard deduction
- ✅ Inflation adjustments
- ✅ Vectorized calculations for Monte Carlo
- ✅ Filing statuses (Single, MFJ)

### 2. Simulator (test_simulator.py)
- ✅ Accumulation phase (contributions + growth)
- ✅ Distribution phase (withdrawals + taxes)
- ✅ RMD enforcement
- ✅ Social Security integration
- ✅ Multiple account types (401k, IRA, Roth, taxable, HSA)
- ✅ Employer matching
- ✅ Tax-efficient withdrawal ordering
- ✅ All withdrawal strategies
- ✅ Progress callbacks
- ✅ Result percentiles and statistics

### 3. Withdrawal Strategies (test_withdrawal_strategies.py)
- ✅ Fixed Percentage (4% rule)
- ✅ Fixed Dollar (inflation-adjusted)
- ✅ Dynamic Percentage (Guyton-Klinger)
- ✅ Guardrails Strategy
- ✅ Variable Percentage (VPW with age)
- ✅ Withdrawal Optimizer (tax-efficient ordering)
- ✅ Strategy factory pattern

### 4. Social Security (test_social_security.py)
- ✅ AIME calculation (top 35 years)
- ✅ PIA calculation with bend points (90%, 32%, 15%)
- ✅ FRA determination by birth year
- ✅ Early claiming adjustments (62-FRA)
- ✅ Delayed claiming credits (FRA-70)
- ✅ Spousal benefits (50% of spouse's PIA)
- ✅ Survivor benefits (up to 100%)
- ✅ Lifetime NPV calculations
- ✅ Optimal claiming age determination

### 5. RMD Calculations (test_rmd.py)
- ✅ SECURE 2.0 Act start ages (72, 73, 75)
- ✅ Uniform Lifetime Table
- ✅ Distribution period lookups
- ✅ RMD calculations
- ✅ Vectorized operations
- ✅ Lifetime projections
- ✅ Years to RMD
- ✅ RMD as percentage

### 6. Models (test_models.py)
- ✅ Person model validation
- ✅ Account model validation
- ✅ Scenario model validation
- ✅ Computed properties (current_age, balances, etc.)
- ✅ Field constraints and validation
- ✅ Enums (ReturnModel, WithdrawalStrategy, AccountType)
- ✅ Serialization/deserialization

## Quick Start

### Install Dependencies
```bash
pip install pytest pytest-cov pytest-xdist
```

### Run All Tests
```bash
cd /Users/jacobj/retire
pytest tests/
```

### Run with Coverage
```bash
pytest tests/ --cov=retire --cov-report=html
open htmlcov/index.html
```

### Run Specific Tests

**By file:**
```bash
pytest tests/test_tax_engine.py
```

**By class:**
```bash
pytest tests/test_tax_engine.py::TestFederalTaxCalculation
```

**By test name:**
```bash
pytest tests/test_tax_engine.py::TestFederalTaxCalculation::test_simple_bracket_single
```

**By pattern:**
```bash
pytest tests/ -k "rmd"           # All RMD tests
pytest tests/ -k "inflation"     # All inflation tests
pytest tests/ -k "vectorized"    # All vectorized tests
```

## Test Organization

### Naming Convention
- **Test files**: `test_<component>.py`
- **Test classes**: `Test<Feature>`
- **Test functions**: `test_<scenario>_<expected_behavior>`

### Example Structure
```
TestFederalTaxCalculation (class)
├── test_below_standard_deduction_single()
├── test_simple_bracket_single()
├── test_multiple_brackets_mfj()
└── test_high_income_single()
```

## Fixtures Available (conftest.py)

### Person Fixtures
- `sample_person()` - Single person
- `sample_spouse()` - Spouse
- `create_person_with_age(age)` - Helper function

### Account Fixtures
- `sample_accounts()` - List of common accounts

### Scenario Fixtures
- `sample_scenario()` - Single person scenario
- `married_scenario()` - Married couple scenario

### Calculator Fixtures
- `tax_engine_single()` - Single filer tax engine
- `tax_engine_mfj()` - Married filing jointly tax engine
- `rmd_calculator()` - RMD calculator
- `ss_calculator()` - Social Security calculator

### Test Data Fixtures
- `sample_earnings_history()` - 35 years of earnings
- `simulator_config()` - Basic simulation config
- `fixed_returns()` - Deterministic returns array

## Test Statistics

| Metric | Value |
|--------|-------|
| Total Test Files | 7 |
| Total Test Functions | 243 |
| Total Lines of Code | 4,039 |
| Test Classes | ~35 |
| Fixtures | 15 |
| Coverage Target | >90% |
| Estimated Run Time | 10-30 seconds |

## Finding Specific Tests

### Need to test federal tax brackets?
→ See `test_tax_engine.py::TestFederalTaxCalculation`

### Need to test capital gains stacking?
→ See `test_tax_engine.py::TestCapitalGainsTax::test_capital_gains_stacking_mfj`

### Need to test Social Security taxation?
→ See `test_tax_engine.py::TestSocialSecurityTaxation`

### Need to test RMD enforcement?
→ See `test_simulator.py::TestDistributionPhase::test_rmd_enforced`

### Need to test withdrawal strategies?
→ See `test_withdrawal_strategies.py` (all strategy classes)

### Need to test Social Security benefits?
→ See `test_social_security.py::TestBenefitAtAge`

### Need to test model validation?
→ See `test_models.py` (all validation tests)

For detailed mapping, see [QUICK_REFERENCE.md](QUICK_REFERENCE.md)

## CI/CD Integration

### GitHub Actions Example
```yaml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - uses: actions/setup-python@v2
      - run: pip install -r requirements.txt
      - run: pytest tests/ --cov=retire --junit-xml=report.xml
```

### Recommended CI Command
```bash
pytest tests/ -v --cov=retire --cov-report=html --cov-report=term --junit-xml=report.xml
```

## Troubleshooting

### Tests not found?
Ensure you're in the project root:
```bash
cd /Users/jacobj/retire
pytest tests/
```

### Import errors?
Install the package in development mode:
```bash
pip install -e .
```

### Slow tests?
Run in parallel:
```bash
pytest tests/ -n auto
```

### Need more detail?
Use verbose flags:
```bash
pytest tests/ -vv -s
```

## Contributing Tests

When adding new tests:
1. Follow the naming convention
2. Add docstrings explaining the test
3. Use fixtures from conftest.py
4. Test both happy path and edge cases
5. Update documentation if needed
6. Run all tests before committing

## License

Same as parent project.

## Support

For issues or questions about tests:
- Check README.md for general information
- Check QUICK_REFERENCE.md for specific scenarios
- Review existing tests for patterns
- Ensure pytest and dependencies are installed

---

**Last Updated**: December 2024  
**Test Suite Version**: 1.0  
**Python Version**: 3.10+  
**Pytest Version**: 7.0+
