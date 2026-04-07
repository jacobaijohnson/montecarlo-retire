# Quick Test Reference Guide

This guide shows where to find tests for specific scenarios mentioned in the requirements.

## Tax Engine Tests

### Federal Bracket Calculations
**File**: `test_tax_engine.py`
**Tests**:
- `test_simple_bracket_single()` - Tests first bracket calculation
- `test_multiple_brackets_mfj()` - Tests spanning multiple brackets
- `test_high_income_single()` - Tests high-income scenarios
- `test_inflation_adjustment()` - Tests bracket inflation adjustments

**Example Test**: Line 44-64 in test_tax_engine.py
```python
def test_simple_bracket_single(self, tax_engine_single):
    # $50,000 income
    # Standard deduction: $14,600
    # Taxable: $35,400
    # Tax: First $11,600 @ 10% = $1,160
    #      Remaining $23,800 @ 12% = $2,856
    # Total: $4,016
```

### Capital Gains Tax with Bracket Stacking
**File**: `test_tax_engine.py`
**Class**: `TestCapitalGainsTax`
**Tests**:
- `test_capital_gains_zero_bracket_single()` - Tests 0% bracket
- `test_capital_gains_15_percent_bracket_single()` - Tests 15% bracket
- `test_capital_gains_stacking_mfj()` - Tests proper stacking on ordinary income
- `test_capital_gains_20_percent_bracket_mfj()` - Tests 20% bracket
- `test_vectorized_capital_gains_stacking()` - Tests vectorized stacking

**Example Test**: Line 145-174 in test_tax_engine.py

### Social Security Taxation Thresholds
**File**: `test_tax_engine.py`
**Class**: `TestSocialSecurityTaxation`
**Tests**:
- `test_ss_not_taxable_below_threshold_single()` - 0% taxable
- `test_ss_50_percent_taxable_single()` - Up to 50% taxable
- `test_ss_85_percent_taxable_single()` - Up to 85% taxable
- `test_ss_taxation_mfj_thresholds()` - MFJ thresholds ($32k, $44k)

**Example Test**: Line 284-299 in test_tax_engine.py

### State Tax Calculations
**File**: `test_tax_engine.py`
**Class**: `TestStateTax`
**Tests**:
- `test_california_state_tax()` - CA 9.3% rate
- `test_florida_no_state_tax()` - FL 0% rate
- `test_state_tax_vectorized()` - Vectorized calculations

### NIIT Calculations
**File**: `test_tax_engine.py`
**Class**: `TestNIIT`
**Tests**:
- `test_niit_not_applicable_below_threshold_single()` - Below $200k threshold
- `test_niit_applied_above_threshold_single()` - Above $200k threshold
- `test_niit_mfj_threshold()` - MFJ $250k threshold

**Example Test**: Line 239-262 in test_tax_engine.py

### Inflation Adjustments
**File**: `test_tax_engine.py`
**Tests**:
- `test_inflation_adjustment()` - Federal bracket inflation
- `test_ss_inflation_adjustment()` - SS threshold inflation

## Simulator Tests

### Accumulation Phase
**File**: `test_simulator.py`
**Class**: `TestAccumulationPhase`
**Tests**:
- `test_contribution_and_growth()` - Contributions + growth
- `test_employer_match_contribution()` - Employer match
- `test_multiple_account_types_accumulation()` - Multiple accounts

**Example Test**: Line 35-51 in test_simulator.py

### Distribution Phase
**File**: `test_simulator.py`
**Class**: `TestDistributionPhase`
**Tests**:
- `test_basic_withdrawals()` - Basic withdrawal mechanics
- `test_withdrawal_with_social_security()` - SS integration
- `test_rmd_enforced()` - RMD enforcement
- `test_withdrawal_order_taxable_first()` - Tax-efficient ordering

**Example Test**: Line 118-152 in test_simulator.py

### RMD Calculations
**File**: `test_simulator.py` and `test_rmd.py`
**Tests**:
- `test_rmd_enforced()` in test_simulator.py - Integration test
- `test_rmd_at_start_age()` in test_rmd.py - Unit test
- `test_rmd_increases_with_age()` in test_rmd.py - Age progression

**Example RMD Test**: Line 155-179 in test_simulator.py

### Different Withdrawal Strategies
**File**: `test_simulator.py`
**Class**: `TestWithdrawalStrategies`
**Tests**:
- `test_fixed_percentage_strategy()` - 4% rule
- `test_fixed_dollar_strategy()` - Fixed dollar
- `test_variable_percentage_strategy()` - VPW

### Progress Callback Invocation
**File**: `test_simulator.py`
**Class**: `TestProgressCallback`
**Test**: `test_progress_callback_invoked()`

**Example**: Line 298-319 in test_simulator.py

### Edge Cases
**File**: `test_simulator.py`
**Class**: `TestEdgeCases`
**Tests**:
- `test_zero_balance_scenario()` - Zero starting balance
- `test_very_high_returns()` - 20% returns
- `test_very_low_returns()` - Negative returns
- `test_immediate_retirement()` - Already retired

## Withdrawal Strategy Tests

### FixedPercentageStrategy (4% Rule)
**File**: `test_withdrawal_strategies.py`
**Class**: `TestFixedPercentageStrategy`
**Tests**:
- `test_initial_withdrawal()` - First year 4% withdrawal
- `test_inflation_adjusted_withdrawal()` - Inflation adjustment
- `test_withdrawal_capped_at_balance()` - Balance cap
- `test_different_withdrawal_rates()` - Various rates (3%, 4%, 5%, 6%)

**Example**: Line 18-47 in test_withdrawal_strategies.py

### FixedDollarStrategy
**File**: `test_withdrawal_strategies.py`
**Class**: `TestFixedDollarStrategy`
**Tests**:
- `test_fixed_dollar_withdrawal()` - Fixed dollar amount
- `test_fixed_dollar_inflation_adjusted()` - Inflation adjustment
- `test_fixed_dollar_capped_at_balance()` - Balance cap

### DynamicPercentageStrategy (Guyton-Klinger)
**File**: `test_withdrawal_strategies.py`
**Class**: `TestDynamicPercentageStrategy`
**Tests**:
- `test_initial_withdrawal()` - Initial rate
- `test_prosperity_rule_increase()` - Increase when portfolio grows
- `test_capital_preservation_decrease()` - Decrease when portfolio declines
- `test_inflation_adjustment_within_guardrails()` - Inflation within bounds

**Example**: Line 89-124 in test_withdrawal_strategies.py

### GuardrailsStrategy
**File**: `test_withdrawal_strategies.py`
**Class**: `TestGuardrailsStrategy`
**Tests**:
- `test_initial_withdrawal()` - Initial withdrawal
- `test_upper_guardrail_increase_spending()` - Increase at upper guardrail
- `test_lower_guardrail_decrease_spending()` - Decrease at lower guardrail
- `test_within_guardrails_inflation_adjustment()` - Inflation within range

### VariablePercentageStrategy (VPW with Age)
**File**: `test_withdrawal_strategies.py`
**Class**: `TestVariablePercentageStrategy`
**Tests**:
- `test_withdrawal_based_on_remaining_years()` - Age-based calculation
- `test_withdrawal_rate_capped_at_ten_percent()` - 10% cap
- `test_minimum_one_year_remaining()` - Minimum 1 year
- `test_vpw_early_retirement()` - Long time horizon (45 years)

**Example**: Line 199-245 in test_withdrawal_strategies.py

## Social Security Tests

### AIME Calculation
**File**: `test_social_security.py`
**Class**: `TestAIMECalculation`
**Tests**:
- `test_aime_with_35_years()` - Full 35 years
- `test_aime_with_less_than_35_years()` - Fewer years (zeros padded)
- `test_aime_with_high_earner()` - Wage cap
- `test_aime_uses_highest_35_years()` - Top 35 selection

**Example**: Line 43-58 in test_social_security.py

### PIA with Bend Points
**File**: `test_social_security.py`
**Class**: `TestPIACalculation`
**Tests**:
- `test_pia_below_first_bend_point()` - 90% replacement
- `test_pia_between_bend_points()` - 90% + 32%
- `test_pia_above_second_bend_point()` - 90% + 32% + 15%

**Example**: Line 99-115 in test_social_security.py

### Claiming Age Adjustments (62-70)
**File**: `test_social_security.py`
**Class**: `TestBenefitAtAge`
**Tests**:
- `test_benefit_at_fra()` - FRA = PIA
- `test_early_claiming_age_62()` - Maximum reduction (30%)
- `test_early_claiming_age_64()` - 3 years early (20%)
- `test_delayed_claiming_age_70()` - Maximum credits (24%)
- `test_delayed_claiming_age_68()` - 1 year late (8%)

**Example**: Line 163-182 in test_social_security.py

### Spousal Benefits
**File**: `test_social_security.py`
**Class**: `TestSpousalBenefit`
**Tests**:
- `test_spousal_benefit_higher_than_own()` - 50% of spouse PIA
- `test_spousal_benefit_own_is_higher()` - Use own benefit
- `test_spousal_benefit_early_claiming_reduction()` - Reduced for early claim

**Example**: Line 316-334 in test_social_security.py

## Model Validation Tests

### Valid Scenario Creation
**File**: `test_models.py`
**Class**: `TestScenarioModel`
**Tests**:
- `test_valid_scenario_creation()` - Valid scenario
- `test_scenario_with_spouse()` - Married scenario
- `test_scenario_without_spouse()` - Single scenario

### Invalid Field Rejection
**File**: `test_models.py`
**Tests**:
- `test_retirement_age_validation_too_young()` - Age < 50 rejected
- `test_retirement_age_validation_too_old()` - Age > 80 rejected
- `test_life_expectancy_validation_too_low()` - < 70 rejected
- `test_ss_claiming_age_validation_too_early()` - < 62 rejected
- `test_expected_return_validation_too_high()` - > 50% rejected

**Example**: Line 257-264 in test_models.py

### Computed Properties
**File**: `test_models.py`
**Tests**:
- `test_current_age_computed_property()` - Age from birth date
- `test_years_to_retirement_computed()` - Years until retirement
- `test_full_retirement_age_1960()` - FRA = 67
- `test_total_balance_computed()` - Sum of all accounts
- `test_pretax_balance_computed()` - Sum of pre-tax accounts

**Example**: Line 21-29 in test_models.py

## Running Specific Tests

### Run all tax engine tests:
```bash
pytest tests/test_tax_engine.py
```

### Run specific test class:
```bash
pytest tests/test_tax_engine.py::TestCapitalGainsTax
```

### Run specific test:
```bash
pytest tests/test_tax_engine.py::TestCapitalGainsTax::test_capital_gains_stacking_mfj
```

### Run tests matching pattern:
```bash
pytest tests/ -k "rmd"  # All RMD tests
pytest tests/ -k "social_security"  # All SS tests
pytest tests/ -k "inflation"  # All inflation tests
```

## Test Coverage by Feature

| Feature | Test File | Test Count | Coverage |
|---------|-----------|------------|----------|
| Tax Engine | test_tax_engine.py | 70 | ✅ Complete |
| Simulator | test_simulator.py | 40 | ✅ Complete |
| Withdrawals | test_withdrawal_strategies.py | 45 | ✅ Complete |
| Social Security | test_social_security.py | 45 | ✅ Complete |
| RMD | test_rmd.py | 40 | ✅ Complete |
| Models | test_models.py | 50 | ✅ Complete |

Total: 243 tests covering all major features with both happy path and edge cases.
