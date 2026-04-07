# Form Validation Module - Usage Guide

## Overview

The `validation.js` module provides comprehensive client-side form validation for the retirement planning app, with real-time feedback, debouncing, accessibility features, and seamless Alpine.js integration.

## Quick Start

### 1. Include the Script

Add to your template's `<head>` section (in `base.html`):

```html
<!-- Form Validation -->
<script src="{{ url_for('static', filename='js/validation.js') }}"></script>
```

Or if using CDN/module approach:
```html
<script src="/static/js/validation.js"></script>
```

### 2. Basic Usage with Alpine.js

```html
<div x-data="retirementForm()">
    <form @submit.prevent="handleSubmit">
        <div>
            <label for="name">Name</label>
            <input
                type="text"
                id="name"
                x-model="form.name"
                @blur="validate('name', form.name)"
                :class="inputClass('name', 'w-full border rounded px-3 py-2')"
            />
            <p x-show="showError('name')"
               x-text="errors('name')[0]"
               class="text-red-600 text-sm mt-1"
               role="alert">
            </p>
        </div>

        <button type="submit">Submit</button>
    </form>
</div>

<script>
function retirementForm() {
    const alpineData = createAlpineValidator({
        name: [
            { rule: 'required' },
            { rule: 'minLength', params: [2] }
        ],
        birth_date: [
            { rule: 'required' },
            { rule: 'date' },
            { rule: 'pastDate' }
        ],
        retirement_age: [
            { rule: 'required' },
            { rule: 'integer' },
            { rule: 'range', params: [50, 85] }
        ]
        // ... more fields
    });

    return {
        ...alpineData,
        form: {
            name: '',
            birth_date: '',
            retirement_age: 65
        },

        init() {
            this.initValidation();
        },

        handleSubmit() {
            if (this.validateForm(this.form)) {
                // Form is valid, submit data
                this.submitForm();
            } else {
                // Show validation errors
                console.log('Form has errors');
            }
        },

        async submitForm() {
            // Your submission logic
        }
    };
}
</script>
```

## Available Validation Rules

### Basic Rules

- **required**: Field must have a value
- **minLength(min)**: String must be at least `min` characters
- **maxLength(max)**: String must be at most `max` characters
- **email**: Must be valid email format

### Numeric Rules

- **range(min, max)**: Number must be between min and max
- **min(min)**: Number must be at least min
- **max(max)**: Number must be at most max
- **integer**: Must be a whole number
- **positive**: Must be greater than 0
- **nonNegative**: Must be 0 or greater
- **percentage**: Must be between 0 and 100
- **decimalPercentage(min, max)**: Decimal between min and max (e.g., 0-1)

### Date Rules

- **date**: Must be a valid date
- **pastDate**: Date must be in the past
- **futureDate**: Date must be in the future

## Pre-configured Field Validators

The module includes pre-configured validators for common retirement planning fields:

```javascript
// These are already defined and ready to use
FieldValidators = {
    name: [{ rule: 'required' }, { rule: 'minLength', params: [2] }],
    birth_date: [{ rule: 'required' }, { rule: 'date' }, { rule: 'pastDate' }],
    retirement_age: [{ rule: 'required' }, { rule: 'integer' }, { rule: 'range', params: [50, 85] }],
    life_expectancy: [{ rule: 'required' }, { rule: 'integer' }, { rule: 'range', params: [60, 120] }],
    ss_claiming_age: [{ rule: 'integer' }, { rule: 'range', params: [62, 70] }],
    withdrawal_rate: [{ rule: 'required' }, { rule: 'decimalPercentage', params: [0.01, 0.15] }],
    expected_return: [{ rule: 'required' }, { rule: 'decimalPercentage', params: [-0.1, 0.3] }],
    inflation_rate: [{ rule: 'required' }, { rule: 'decimalPercentage', params: [0, 0.1] }],
    balance: [{ rule: 'nonNegative' }],
    annual_contribution: [{ rule: 'nonNegative' }]
    // ... and more
}
```

## Custom Validators

Use custom validators for complex validation logic:

```javascript
// Built-in custom validators
CustomValidators = {
    retirementAgeGreaterThanCurrent(retirementAge, birthDate),
    lifeExpectancyGreaterThanRetirement(lifeExpectancy, retirementAge),
    ssClaimingAgeInRange(ssClaimingAge, retirementAge, lifeExpectancy),
    ageInRange(birthDate, minAge, maxAge)
}

// Usage in Alpine.js
const result = this.customValidate(
    'retirementAgeGreaterThanCurrent',
    this.form.retirement_age,
    this.form.birth_date
);

if (!result.valid) {
    alert(result.message);
}
```

## Advanced Usage

### Standalone FormValidator Class

For non-Alpine.js usage:

```javascript
const validator = new FormValidator({
    debounceDelay: 300,
    validateOnBlur: true,
    validateOnInput: true
});

// Register fields
validator.registerField('name', [
    { rule: 'required' },
    { rule: 'minLength', params: [2] }
]);

// Validate
const result = validator.validateField('name', 'John');
console.log(result.valid); // true
console.log(result.errors); // []

// Attach to DOM element for automatic validation
const nameInput = document.getElementById('name');
validator.attachToElement('name', nameInput);
```

### Preventing Form Submission

```javascript
const form = document.getElementById('myForm');
const validator = new FormValidator();

// Register fields
validator.registerField('name', FieldValidators.name);
validator.registerField('age', FieldValidators.retirement_age);

// Prevent submission if invalid
preventInvalidSubmit(form, validator, () => ({
    name: form.elements.name.value,
    age: form.elements.age.value
}));
```

### Custom Validators

Add your own validation rules:

```javascript
const validator = new FormValidator({
    customValidators: {
        divisibleBy(value, divisor) {
            const num = parseFloat(value);
            if (isNaN(num)) {
                return { valid: false, message: 'Must be a number' };
            }
            return {
                valid: num % divisor === 0,
                message: `Must be divisible by ${divisor}`
            };
        }
    }
});

// Use it
const result = validator.runCustomValidator('divisibleBy', 10, 5);
```

## Complete Example: Scenario Edit Form

```html
<div x-data="scenarioFormWithValidation()" class="max-w-4xl mx-auto">
    <form @submit.prevent="saveScenario">
        <!-- Basic Info -->
        <div>
            <label for="scenario-name">Scenario Name</label>
            <input
                type="text"
                id="scenario-name"
                x-model="form.name"
                @blur="touch('name'); validate('name', form.name)"
                @input="validate('name', form.name)"
                :class="inputClass('name', 'w-full border rounded-lg px-3 py-2')"
                :aria-invalid="hasError('name')"
                :aria-describedby="hasError('name') ? 'name-error' : null"
            />
            <p x-show="showError('name')"
               id="name-error"
               x-text="errors('name')[0]"
               class="text-red-600 text-sm mt-1"
               role="alert">
            </p>
        </div>

        <!-- Birth Date -->
        <div>
            <label for="birth-date">Birth Date</label>
            <input
                type="date"
                id="birth-date"
                x-model="form.primary.birth_date"
                @blur="touch('birth_date'); validate('birth_date', form.primary.birth_date)"
                :class="inputClass('birth_date', 'w-full border rounded-lg px-3 py-2')"
            />
            <p x-show="showError('birth_date')"
               x-text="errors('birth_date')[0]"
               class="text-red-600 text-sm mt-1"
               role="alert">
            </p>
        </div>

        <!-- Retirement Age with Custom Validation -->
        <div>
            <label for="retirement-age">Retirement Age</label>
            <input
                type="number"
                id="retirement-age"
                x-model.number="form.primary.retirement_age"
                @blur="touch('retirement_age'); validateRetirementAge()"
                :class="inputClass('retirement_age', 'w-full border rounded-lg px-3 py-2')"
            />
            <p x-show="showError('retirement_age')"
               x-text="errors('retirement_age')[0]"
               class="text-red-600 text-sm mt-1"
               role="alert">
            </p>
        </div>

        <button type="submit" class="bg-blue-600 text-white px-6 py-2 rounded-lg">
            Save Scenario
        </button>
    </form>
</div>

<script>
function scenarioFormWithValidation() {
    const alpineData = createAlpineValidator({
        name: FieldValidators.name,
        birth_date: FieldValidators.birth_date,
        retirement_age: FieldValidators.retirement_age,
        life_expectancy: FieldValidators.life_expectancy,
        withdrawal_rate: FieldValidators.withdrawal_rate,
        expected_return: FieldValidators.expected_return,
        inflation_rate: FieldValidators.inflation_rate
    });

    return {
        ...alpineData,
        form: {
            name: '',
            primary: {
                birth_date: '',
                retirement_age: 65,
                life_expectancy: 95
            },
            expected_return: 0.07,
            inflation_rate: 0.03,
            withdrawal_rate: 0.04
        },
        saving: false,

        init() {
            this.initValidation();
        },

        validateRetirementAge() {
            // Standard validation
            this.validate('retirement_age', this.form.primary.retirement_age);

            // Custom validation
            const result = this.customValidate(
                'retirementAgeGreaterThanCurrent',
                this.form.primary.retirement_age,
                this.form.primary.birth_date
            );

            if (!result.valid) {
                this.validationErrors.retirement_age = [result.message];
            }
        },

        async saveScenario() {
            // Validate entire form
            if (!this.validateForm(this.form)) {
                alert('Please fix validation errors');
                return;
            }

            this.saving = true;

            try {
                const response = await fetch('/api/scenarios/', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(this.form)
                });

                if (response.ok) {
                    const result = await response.json();
                    window.location.href = '/scenarios/' + result.id;
                } else {
                    alert('Error saving scenario');
                }
            } catch (error) {
                alert('Error: ' + error.message);
            } finally {
                this.saving = false;
            }
        }
    };
}
</script>
```

## Accessibility Features

The validator automatically:

- Sets `aria-invalid` attribute based on validation state
- Creates error messages with `role="alert"` for screen readers
- Links error messages to inputs via `aria-describedby`
- Provides keyboard navigation support
- Focuses first invalid field on form submission

## Utility Functions

```javascript
// Calculate age from birth date
const age = calculateAge('1980-01-01'); // Returns current age

// Format percentage for display
const formatted = formatPercentage(0.04, 2); // Returns "4.00%"

// Format currency for display
const money = formatCurrency(1000000); // Returns "$1,000,000"
```

## Styling States

The validator adds CSS classes for visual feedback:

- **Valid & Touched**: `border-green-500 focus:ring-green-500`
- **Invalid & Touched**: `border-red-500 focus:ring-red-500`
- **Untouched**: Uses default classes

Make sure your CSS includes these Tailwind classes or define custom styles for these states.

## Tips

1. **Mark fields as touched on blur** to show validation errors only after user interaction
2. **Use debouncing** for real-time validation to avoid excessive validation calls
3. **Validate entire form on submit** to ensure all fields are checked
4. **Show first error only** to keep UI clean (default behavior)
5. **Combine built-in and custom validators** for complex business logic

## Browser Support

- Modern browsers (Chrome, Firefox, Safari, Edge)
- Requires ES6+ support
- Works with Alpine.js 3.x
- No external dependencies besides Alpine.js

## Performance

- Debounced validation (default 300ms) prevents excessive validation
- Lazy validation (only validates touched fields during typing)
- Minimal DOM manipulation
- Efficient error tracking with Maps and Sets
