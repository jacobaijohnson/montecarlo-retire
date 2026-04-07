/**
 * Test Suite for Form Validation Module
 *
 * Run this file in a browser console or test runner to verify
 * all validation rules are working correctly.
 */

// Test Runner
class ValidationTestRunner {
    constructor() {
        this.tests = [];
        this.passed = 0;
        this.failed = 0;
    }

    test(name, fn) {
        this.tests.push({ name, fn });
    }

    run() {
        console.log('🧪 Running Validation Tests...\n');

        this.tests.forEach(({ name, fn }) => {
            try {
                fn();
                this.passed++;
                console.log(`✅ ${name}`);
            } catch (error) {
                this.failed++;
                console.error(`❌ ${name}`);
                console.error(`   ${error.message}`);
            }
        });

        console.log(`\n📊 Results: ${this.passed} passed, ${this.failed} failed`);
        return this.failed === 0;
    }
}

// Assertion helper
function assert(condition, message) {
    if (!condition) {
        throw new Error(message || 'Assertion failed');
    }
}

function assertEquals(actual, expected, message) {
    if (actual !== expected) {
        throw new Error(message || `Expected ${expected} but got ${actual}`);
    }
}

// Create test runner
const runner = new ValidationTestRunner();

// ============================================================================
// Validation Rules Tests
// ============================================================================

runner.test('required - empty string fails', () => {
    const result = ValidationRules.required('');
    assert(!result.valid, 'Empty string should fail');
    assert(result.message.length > 0, 'Should have error message');
});

runner.test('required - null fails', () => {
    const result = ValidationRules.required(null);
    assert(!result.valid, 'Null should fail');
});

runner.test('required - valid value passes', () => {
    const result = ValidationRules.required('test');
    assert(result.valid, 'Non-empty string should pass');
});

runner.test('minLength - passes when >= min', () => {
    const result = ValidationRules.minLength('test', 2);
    assert(result.valid, 'String with 4 chars should pass min 2');
});

runner.test('minLength - fails when < min', () => {
    const result = ValidationRules.minLength('a', 2);
    assert(!result.valid, 'String with 1 char should fail min 2');
});

runner.test('maxLength - passes when <= max', () => {
    const result = ValidationRules.maxLength('test', 10);
    assert(result.valid, 'String with 4 chars should pass max 10');
});

runner.test('maxLength - fails when > max', () => {
    const result = ValidationRules.maxLength('testing123', 5);
    assert(!result.valid, 'String with 10 chars should fail max 5');
});

runner.test('range - passes when in range', () => {
    const result = ValidationRules.range(50, 0, 100);
    assert(result.valid, '50 should be in range 0-100');
});

runner.test('range - fails when below range', () => {
    const result = ValidationRules.range(-5, 0, 100);
    assert(!result.valid, '-5 should fail range 0-100');
});

runner.test('range - fails when above range', () => {
    const result = ValidationRules.range(150, 0, 100);
    assert(!result.valid, '150 should fail range 0-100');
});

runner.test('range - handles string numbers', () => {
    const result = ValidationRules.range('75', 0, 100);
    assert(result.valid, '"75" should be converted and pass');
});

runner.test('min - passes when >= min', () => {
    const result = ValidationRules.min(10, 5);
    assert(result.valid, '10 should pass min 5');
});

runner.test('min - fails when < min', () => {
    const result = ValidationRules.min(3, 5);
    assert(!result.valid, '3 should fail min 5');
});

runner.test('max - passes when <= max', () => {
    const result = ValidationRules.max(5, 10);
    assert(result.valid, '5 should pass max 10');
});

runner.test('max - fails when > max', () => {
    const result = ValidationRules.max(15, 10);
    assert(!result.valid, '15 should fail max 10');
});

runner.test('email - valid email passes', () => {
    const result = ValidationRules.email('test@example.com');
    assert(result.valid, 'Valid email should pass');
});

runner.test('email - invalid email fails', () => {
    const result = ValidationRules.email('not-an-email');
    assert(!result.valid, 'Invalid email should fail');
});

runner.test('email - empty is valid (optional)', () => {
    const result = ValidationRules.email('');
    assert(result.valid, 'Empty email should pass (optional)');
});

runner.test('date - valid date passes', () => {
    const result = ValidationRules.date('2020-01-01');
    assert(result.valid, 'Valid date should pass');
});

runner.test('date - invalid date fails', () => {
    const result = ValidationRules.date('not-a-date');
    assert(!result.valid, 'Invalid date should fail');
});

runner.test('pastDate - past date passes', () => {
    const result = ValidationRules.pastDate('2020-01-01');
    assert(result.valid, 'Past date should pass');
});

runner.test('pastDate - future date fails', () => {
    const result = ValidationRules.pastDate('2099-01-01');
    assert(!result.valid, 'Future date should fail');
});

runner.test('futureDate - future date passes', () => {
    const result = ValidationRules.futureDate('2099-01-01');
    assert(result.valid, 'Future date should pass');
});

runner.test('futureDate - past date fails', () => {
    const result = ValidationRules.futureDate('2020-01-01');
    assert(!result.valid, 'Past date should fail');
});

runner.test('percentage - 0-100 passes', () => {
    const result1 = ValidationRules.percentage(0);
    const result2 = ValidationRules.percentage(50);
    const result3 = ValidationRules.percentage(100);
    assert(result1.valid && result2.valid && result3.valid, '0, 50, 100 should pass');
});

runner.test('percentage - outside 0-100 fails', () => {
    const result1 = ValidationRules.percentage(-1);
    const result2 = ValidationRules.percentage(101);
    assert(!result1.valid && !result2.valid, '-1 and 101 should fail');
});

runner.test('decimalPercentage - 0-1 passes', () => {
    const result1 = ValidationRules.decimalPercentage(0);
    const result2 = ValidationRules.decimalPercentage(0.5);
    const result3 = ValidationRules.decimalPercentage(1);
    assert(result1.valid && result2.valid && result3.valid, '0, 0.5, 1 should pass');
});

runner.test('decimalPercentage - outside 0-1 fails', () => {
    const result1 = ValidationRules.decimalPercentage(-0.1);
    const result2 = ValidationRules.decimalPercentage(1.1);
    assert(!result1.valid && !result2.valid, '-0.1 and 1.1 should fail');
});

runner.test('decimalPercentage - custom range', () => {
    const result = ValidationRules.decimalPercentage(0.05, 0.01, 0.15);
    assert(result.valid, '0.05 should pass range 0.01-0.15');
});

runner.test('integer - whole number passes', () => {
    const result = ValidationRules.integer(42);
    assert(result.valid, 'Whole number should pass');
});

runner.test('integer - decimal fails', () => {
    const result = ValidationRules.integer(42.5);
    assert(!result.valid, 'Decimal should fail');
});

runner.test('positive - positive number passes', () => {
    const result = ValidationRules.positive(1);
    assert(result.valid, 'Positive number should pass');
});

runner.test('positive - zero fails', () => {
    const result = ValidationRules.positive(0);
    assert(!result.valid, 'Zero should fail');
});

runner.test('positive - negative fails', () => {
    const result = ValidationRules.positive(-1);
    assert(!result.valid, 'Negative should fail');
});

runner.test('nonNegative - zero passes', () => {
    const result = ValidationRules.nonNegative(0);
    assert(result.valid, 'Zero should pass');
});

runner.test('nonNegative - positive passes', () => {
    const result = ValidationRules.nonNegative(10);
    assert(result.valid, 'Positive should pass');
});

runner.test('nonNegative - negative fails', () => {
    const result = ValidationRules.nonNegative(-1);
    assert(!result.valid, 'Negative should fail');
});

// ============================================================================
// Custom Validators Tests
// ============================================================================

runner.test('retirementAgeGreaterThanCurrent - valid', () => {
    const result = CustomValidators.retirementAgeGreaterThanCurrent(70, '1980-01-01');
    assert(result.valid, 'Retirement age 70 should be > current age');
});

runner.test('retirementAgeGreaterThanCurrent - invalid', () => {
    const result = CustomValidators.retirementAgeGreaterThanCurrent(30, '1980-01-01');
    assert(!result.valid, 'Retirement age 30 should be < current age');
});

runner.test('lifeExpectancyGreaterThanRetirement - valid', () => {
    const result = CustomValidators.lifeExpectancyGreaterThanRetirement(95, 65);
    assert(result.valid, 'Life expectancy 95 should be > retirement age 65');
});

runner.test('lifeExpectancyGreaterThanRetirement - invalid', () => {
    const result = CustomValidators.lifeExpectancyGreaterThanRetirement(60, 65);
    assert(!result.valid, 'Life expectancy 60 should be < retirement age 65');
});

runner.test('ssClaimingAgeInRange - valid', () => {
    const result = CustomValidators.ssClaimingAgeInRange(67, 65, 95);
    assert(result.valid, 'SS claiming age 67 should be in range 65-95');
});

runner.test('ssClaimingAgeInRange - before retirement fails', () => {
    const result = CustomValidators.ssClaimingAgeInRange(60, 65, 95);
    assert(!result.valid, 'SS claiming age 60 should be < retirement age 65');
});

runner.test('ssClaimingAgeInRange - after life expectancy fails', () => {
    const result = CustomValidators.ssClaimingAgeInRange(100, 65, 95);
    assert(!result.valid, 'SS claiming age 100 should be > life expectancy 95');
});

runner.test('ageInRange - valid age', () => {
    const result = CustomValidators.ageInRange('1980-01-01', 18, 100);
    assert(result.valid, 'Current age should be in range 18-100');
});

runner.test('ageInRange - too young', () => {
    const result = CustomValidators.ageInRange('2020-01-01', 18, 100);
    assert(!result.valid, 'Age should be < 18');
});

// ============================================================================
// FormValidator Class Tests
// ============================================================================

runner.test('FormValidator - register field', () => {
    const validator = new FormValidator();
    validator.registerField('test', [{ rule: 'required' }]);
    assert(validator.fields.has('test'), 'Field should be registered');
});

runner.test('FormValidator - validate field', () => {
    const validator = new FormValidator();
    validator.registerField('test', [{ rule: 'required' }]);
    const result = validator.validateField('test', 'value');
    assert(result.valid, 'Non-empty value should pass required');
});

runner.test('FormValidator - validate field fails', () => {
    const validator = new FormValidator();
    validator.registerField('test', [{ rule: 'required' }]);
    const result = validator.validateField('test', '');
    assert(!result.valid, 'Empty value should fail required');
    assert(result.errors.length > 0, 'Should have errors');
});

runner.test('FormValidator - validate multiple fields', () => {
    const validator = new FormValidator();
    validator.registerField('name', [{ rule: 'required' }]);
    validator.registerField('age', [{ rule: 'min', params: [18] }]);

    const result = validator.validateFields({
        name: 'John',
        age: 25
    });

    assert(result.valid, 'Both fields should pass');
});

runner.test('FormValidator - mark touched', () => {
    const validator = new FormValidator();
    validator.registerField('test', []);
    validator.markTouched('test');
    assert(validator.isTouched('test'), 'Field should be marked as touched');
});

runner.test('FormValidator - get errors', () => {
    const validator = new FormValidator();
    validator.registerField('test', [{ rule: 'required' }]);
    validator.validateField('test', '');
    const errors = validator.getErrors('test');
    assert(errors.length > 0, 'Should have errors');
});

runner.test('FormValidator - has errors', () => {
    const validator = new FormValidator();
    validator.registerField('test', [{ rule: 'required' }]);
    validator.validateField('test', '');
    assert(validator.hasErrors('test'), 'Should have errors');
});

runner.test('FormValidator - clear errors', () => {
    const validator = new FormValidator();
    validator.registerField('test', [{ rule: 'required' }]);
    validator.validateField('test', '');
    validator.clearErrors('test');
    assert(!validator.hasErrors('test'), 'Errors should be cleared');
});

runner.test('FormValidator - custom validator', () => {
    const validator = new FormValidator({
        customValidators: {
            divisibleBy(value, divisor) {
                const num = parseFloat(value);
                return {
                    valid: num % divisor === 0,
                    message: `Must be divisible by ${divisor}`
                };
            }
        }
    });

    const result = validator.runCustomValidator('divisibleBy', 10, 5);
    assert(result.valid, '10 should be divisible by 5');
});

// ============================================================================
// Field Validators Tests
// ============================================================================

runner.test('FieldValidators - name configured correctly', () => {
    assert(FieldValidators.name !== undefined, 'Name validator should exist');
    assert(FieldValidators.name.length > 0, 'Name should have validators');
});

runner.test('FieldValidators - birth_date configured correctly', () => {
    assert(FieldValidators.birth_date !== undefined, 'Birth date validator should exist');
    const rules = FieldValidators.birth_date.map(v => v.rule);
    assert(rules.includes('required'), 'Should include required');
    assert(rules.includes('date'), 'Should include date');
    assert(rules.includes('pastDate'), 'Should include pastDate');
});

runner.test('FieldValidators - retirement_age configured correctly', () => {
    const validators = FieldValidators.retirement_age;
    const rangeValidator = validators.find(v => v.rule === 'range');
    assert(rangeValidator !== undefined, 'Should have range validator');
    assert(rangeValidator.params[0] === 50, 'Min should be 50');
    assert(rangeValidator.params[1] === 85, 'Max should be 85');
});

runner.test('FieldValidators - withdrawal_rate configured correctly', () => {
    const validators = FieldValidators.withdrawal_rate;
    const percentValidator = validators.find(v => v.rule === 'decimalPercentage');
    assert(percentValidator !== undefined, 'Should have decimalPercentage validator');
    assert(percentValidator.params[0] === 0.01, 'Min should be 0.01');
    assert(percentValidator.params[1] === 0.15, 'Max should be 0.15');
});

// ============================================================================
// Utility Functions Tests
// ============================================================================

runner.test('calculateAge - returns correct age', () => {
    const age = calculateAge('2000-01-01');
    const expectedAge = new Date().getFullYear() - 2000;
    assert(age >= expectedAge - 1 && age <= expectedAge, 'Age should be approximately correct');
});

runner.test('formatPercentage - formats correctly', () => {
    const formatted = formatPercentage(0.04, 2);
    assertEquals(formatted, '4.00%', 'Should format as 4.00%');
});

runner.test('formatPercentage - handles zero', () => {
    const formatted = formatPercentage(0, 0);
    assertEquals(formatted, '0%', 'Should format as 0%');
});

runner.test('formatCurrency - formats correctly', () => {
    const formatted = formatCurrency(1000000);
    assert(formatted.includes('1,000,000'), 'Should include formatted number');
    assert(formatted.includes('$'), 'Should include dollar sign');
});

// ============================================================================
// Alpine.js Integration Tests
// ============================================================================

runner.test('createAlpineValidator - creates validator', () => {
    const alpineData = createAlpineValidator({
        test: [{ rule: 'required' }]
    });

    assert(alpineData.validator !== undefined, 'Should have validator');
    assert(typeof alpineData.initValidation === 'function', 'Should have initValidation');
    assert(typeof alpineData.validate === 'function', 'Should have validate');
});

runner.test('createAlpineValidator - initValidation registers fields', () => {
    const alpineData = createAlpineValidator({
        test: [{ rule: 'required' }]
    });

    alpineData.initValidation();
    assert(alpineData.validator.fields.has('test'), 'Field should be registered');
});

runner.test('createAlpineValidator - validate works', () => {
    const alpineData = createAlpineValidator({
        test: [{ rule: 'required' }]
    });

    alpineData.initValidation();
    const result = alpineData.validate('test', 'value');
    assert(result === true, 'Should return true for valid value');
});

runner.test('createAlpineValidator - touch marks field', () => {
    const alpineData = createAlpineValidator({
        test: [{ rule: 'required' }]
    });

    alpineData.initValidation();
    alpineData.touch('test');
    assert(alpineData.validationTouched.test === true, 'Field should be touched');
});

runner.test('createAlpineValidator - errors returns array', () => {
    const alpineData = createAlpineValidator({
        test: [{ rule: 'required' }]
    });

    alpineData.initValidation();
    alpineData.validate('test', '');
    const errors = alpineData.errors('test');
    assert(Array.isArray(errors), 'Should return array');
    assert(errors.length > 0, 'Should have errors');
});

runner.test('createAlpineValidator - showError requires touch', () => {
    const alpineData = createAlpineValidator({
        test: [{ rule: 'required' }]
    });

    alpineData.initValidation();
    alpineData.validate('test', '');
    assert(!alpineData.showError('test'), 'Should not show error when not touched');

    alpineData.touch('test');
    assert(alpineData.showError('test'), 'Should show error when touched');
});

// ============================================================================
// Run All Tests
// ============================================================================

console.log('='.repeat(60));
console.log('FORM VALIDATION MODULE - TEST SUITE');
console.log('='.repeat(60));

const allPassed = runner.run();

console.log('='.repeat(60));

if (allPassed) {
    console.log('✨ All tests passed! Validation module is working correctly.');
} else {
    console.error('⚠️  Some tests failed. Please review the errors above.');
}

// Export for use in other test runners
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { runner, allPassed };
}
