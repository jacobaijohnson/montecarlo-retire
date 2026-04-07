# Retirement Planning Test Suite

Comprehensive test suite for the retirement planning application covering all major components.

## Test Files

### 1. `conftest.py`
Shared pytest fixtures and utilities used across all tests:
- Sample person, spouse, and account fixtures
- Tax engine fixtures (single and married filing jointly)
- RMD and Social Security calculator fixtures
- Scenario fixtures (single and married)
- Helper functions for creating test data

### 2. `test_tax_engine.py`
Tests for the tax calculation engine:
- **Federal Tax Calculations**: Tests for various income levels across all tax brackets
- **Capital Gains Tax**: Proper bracket stacking, 0%, 15%, and 20% brackets
- **Social Security Taxation**: 0%, 50%, and 85% taxable thresholds for single and MFJ
- **State Tax**: Calculations for various states including zero-tax states
- **NIIT**: Net Investment Income Tax (3.8%) calculations above thresholds
- **Inflation Adjustments**: Bracket and threshold adjustments over time
- **Vectorized Operations**: Tests for Monte Carlo simulation performance
- **Edge Cases**: Zero income, negative income, very high income scenarios

### 3. `test_simulator.py`
Tests for the main simulation engine:
- **Initialization**: Simulator setup with various scenarios
- **Accumulation Phase**: Contributions, employer match, growth calculations
- **Distribution Phase**: Withdrawals, taxes, Social Security integration
- **RMD Enforcement**: Required minimum distributions are properly enforced
- **Withdrawal Order**: Tax-efficient withdrawal sequencing (taxable, pre-tax, Roth)
- **Withdrawal Strategies**: Fixed percentage, fixed dollar, variable percentage
- **Progress Callbacks**: Callback invocation during simulations
- **Edge Cases**: Zero balance, very high/low returns, immediate retirement
- **Results Structure**: Percentiles, sample runs, balance trajectories

### 4. `test_withdrawal_strategies.py`
Tests for each withdrawal strategy implementation:
- **FixedPercentageStrategy**: Classic 4% rule with inflation adjustment
- **FixedDollarStrategy**: Fixed dollar amount with inflation
- **DynamicPercentageStrategy**: Guyton-Klinger with prosperity and capital preservation rules
- **GuardrailsStrategy**: Spending adjustments based on portfolio performance
- **VariablePercentageStrategy**: VPW based on age and remaining life expectancy
- **WithdrawalOptimizer**: Tax-efficient withdrawal ordering across account types
- **Strategy Factory**: Factory function for creating strategies
- **Strategy Comparison**: Comparing different strategies under same conditions

### 5. `test_social_security.py`
Tests for Social Security benefit calculations:
- **Calculator Initialization**: FRA determination based on birth year
- **AIME Calculation**: Average Indexed Monthly Earnings with top 35 years
- **PIA Calculation**: Primary Insurance Amount with bend points (90%, 32%, 15%)
- **Claiming Age Adjustments**:
  - Early claiming (62-FRA): 5/9% per month reduction
  - Delayed claiming (FRA-70): 2/3% per month increase
- **Full Benefit Analysis**: Optimal claiming age based on lifetime NPV
- **Spousal Benefits**: 50% of higher earner's PIA
- **Survivor Benefits**: Up to 100% of deceased's benefit
- **Benefit Estimation**: Quick estimation from current income
- **Edge Cases**: Zero earnings, very high/low earners, different life expectancies

### 6. `test_models.py`
Tests for Pydantic model validation and computed properties:
- **Person Model**:
  - Valid creation and field validation
  - Computed properties: current_age, years_to_retirement, full_retirement_age
  - Validation: retirement age (50-80), life expectancy (70-120), SS claiming age (62-70)
  - State code validation
- **Account Model**:
  - Account type enumeration
  - is_pretax and is_roth properties
  - Employer match calculation
  - Cost basis for taxable accounts
  - Balance and contribution validation
- **Scenario Model**:
  - Single and married scenarios
  - Computed properties: total_balance, pretax_balance, roth_balance, taxable_balance, hsa_balance
  - Account filtering by owner
  - Return model and withdrawal strategy enums
  - Field validation: returns, inflation, withdrawal rate
- **Serialization**: JSON serialization and deserialization

### 7. `test_rmd.py`
Tests for Required Minimum Distribution calculations:
- **SECURE 2.0 Act**: RMD start ages (72, 73, 75) based on birth year
- **Distribution Period**: Uniform Lifetime Table lookups
- **RMD Calculations**: Basic RMD = balance / distribution period
- **Percentage Calculations**: RMD as percentage increases with age
- **Vectorized Operations**: Array-based calculations for simulations
- **Lifetime Projections**: Multi-year RMD projections with returns
- **Years Until RMD**: Countdown to RMD start age
- **Edge Cases**: Zero balance, exactly at boundary, very old age

## Running Tests

### Run All Tests
```bash
pytest tests/
```

### Run Specific Test File
```bash
pytest tests/test_tax_engine.py
```

### Run Specific Test Class
```bash
pytest tests/test_tax_engine.py::TestFederalTaxCalculation
```

### Run Specific Test
```bash
pytest tests/test_tax_engine.py::TestFederalTaxCalculation::test_simple_bracket_single
```

### Run with Verbose Output
```bash
pytest tests/ -v
```

### Run with Coverage Report
```bash
pytest tests/ --cov=retire --cov-report=html
```

### Run in Parallel (faster)
```bash
pytest tests/ -n auto
```

## Test Coverage

The test suite covers:
- ✅ Tax calculations (federal, state, capital gains, NIIT, SS taxation)
- ✅ Simulation engine (accumulation and distribution phases)
- ✅ All withdrawal strategies
- ✅ Social Security calculations (AIME, PIA, claiming age adjustments)
- ✅ RMD calculations with SECURE 2.0 rules
- ✅ Model validation and computed properties
- ✅ Edge cases and boundary conditions
- ✅ Vectorized operations for performance

## Test Statistics

- **Total Test Files**: 7
- **Approximate Test Count**: 200+
- **Lines of Test Code**: ~5,500
- **Coverage Target**: >90%

## Key Testing Patterns

### 1. Fixtures for Common Scenarios
Use fixtures from `conftest.py` for consistent test data:
```python
def test_something(sample_scenario, tax_engine_single):
    # Use pre-configured fixtures
    result = tax_engine_single.calculate_federal_tax(50000, 0, 0)
    assert result > 0
```

### 2. Parameterized Tests
Test multiple scenarios efficiently:
```python
@pytest.mark.parametrize("income,expected", [
    (50000, 4016),
    (100000, 15000),
    (200000, 40000),
])
def test_tax_calculation(income, expected):
    # Test each scenario
    pass
```

### 3. Edge Case Testing
Always test boundary conditions:
```python
def test_zero_balance():
    # Test with zero
    pass

def test_very_large_value():
    # Test with extreme values
    pass

def test_negative_value():
    # Test invalid inputs
    pass
```

### 4. Vectorized Operation Tests
Ensure vectorized calculations match scalar:
```python
def test_vectorized_matches_scalar():
    scalar_result = calc.calculate(value)
    vector_result = calc.calculate_vectorized(np.array([value]))[0]
    assert abs(scalar_result - vector_result) < 0.01
```

## Adding New Tests

When adding new tests:
1. Follow the existing naming convention: `test_<feature>_<scenario>.py`
2. Organize tests into classes by functionality
3. Use descriptive test names that explain what is being tested
4. Add docstrings explaining the test purpose
5. Use fixtures from `conftest.py` when possible
6. Test both happy path and edge cases
7. Include validation tests for new models

## Continuous Integration

These tests are designed to run in CI/CD pipelines:
- Fast execution (use `num_simulations=100` in tests vs 1000+ in production)
- Deterministic results (use `random_seed=42` for reproducibility)
- No external dependencies (all test data is generated)
- Clear assertion messages for debugging failures

## Debugging Failed Tests

When a test fails:
1. Read the assertion message carefully
2. Check the test's docstring for context
3. Use `-v` flag for more verbose output
4. Use `--pdb` to drop into debugger on failure
5. Check if test assumptions match current implementation
6. Verify that test data is still valid

## Performance Considerations

Tests are optimized for speed:
- Small simulation counts (100 vs 1000+)
- Short time horizons (5-10 years vs 30+)
- Fixed random seeds for reproducibility
- Minimal I/O operations
- Parallel execution support

## Future Test Additions

Areas for potential expansion:
- [ ] Integration tests for full end-to-end scenarios
- [ ] Performance benchmarks
- [ ] Property-based testing with Hypothesis
- [ ] Tests for API endpoints (when implemented)
- [ ] Tests for database operations
- [ ] Tests for comparison features
- [ ] Roth conversion strategy tests
- [ ] Historical return sequence tests
