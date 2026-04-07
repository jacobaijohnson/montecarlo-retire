# Form Validation Quick Reference

## Installation

```html
<!-- In base.html <head> section -->
<script src="{{ url_for('static', filename='js/validation.js') }}"></script>
```

## Basic Template Pattern

```html
<div x-data="myForm()" x-init="init()">
    <form @submit.prevent="handleSubmit">
        <div>
            <label for="field">Label</label>
            <input
                type="text"
                x-model="form.field"
                @blur="touch('field'); validate('field', form.field)"
                @input="validate('field', form.field)"
                :class="inputClass('field', 'base-classes')"
            />
            <p x-show="showError('field')"
               x-text="errors('field')[0]"
               class="text-red-600 text-sm mt-1"
               role="alert">
            </p>
        </div>
        <button type="submit">Submit</button>
    </form>
</div>

<script>
function myForm() {
    const alpineData = createAlpineValidator({
        field: [{ rule: 'required' }]
    });

    return {
        ...alpineData,
        form: { field: '' },

        init() {
            this.initValidation();
        },

        handleSubmit() {
            if (this.validateForm(this.form)) {
                // Submit
            }
        }
    };
}
</script>
```

## Common Field Configurations

```javascript
// Name
name: [
    { rule: 'required' },
    { rule: 'minLength', params: [2] }
]

// Email
email: [
    { rule: 'required' },
    { rule: 'email' }
]

// Birth Date
birth_date: [
    { rule: 'required' },
    { rule: 'date' },
    { rule: 'pastDate' }
]

// Age (50-85)
retirement_age: [
    { rule: 'required' },
    { rule: 'integer' },
    { rule: 'range', params: [50, 85] }
]

// Percentage (1-15%)
withdrawal_rate: [
    { rule: 'required' },
    { rule: 'decimalPercentage', params: [0.01, 0.15] }
]

// Currency (>= 0)
balance: [
    { rule: 'nonNegative' }
]

// Required number
annual_expenses: [
    { rule: 'required' },
    { rule: 'positive' }
]
```

## All Available Rules

| Rule | Usage | Example |
|------|-------|---------|
| `required` | Field must have value | `{ rule: 'required' }` |
| `minLength` | Min string length | `{ rule: 'minLength', params: [2] }` |
| `maxLength` | Max string length | `{ rule: 'maxLength', params: [500] }` |
| `email` | Valid email format | `{ rule: 'email' }` |
| `date` | Valid date | `{ rule: 'date' }` |
| `pastDate` | Date in past | `{ rule: 'pastDate' }` |
| `futureDate` | Date in future | `{ rule: 'futureDate' }` |
| `range` | Number between min/max | `{ rule: 'range', params: [18, 100] }` |
| `min` | Minimum value | `{ rule: 'min', params: [0] }` |
| `max` | Maximum value | `{ rule: 'max', params: [100] }` |
| `integer` | Whole number | `{ rule: 'integer' }` |
| `positive` | Greater than 0 | `{ rule: 'positive' }` |
| `nonNegative` | 0 or greater | `{ rule: 'nonNegative' }` |
| `percentage` | 0-100 | `{ rule: 'percentage' }` |
| `decimalPercentage` | 0-1 (or custom) | `{ rule: 'decimalPercentage', params: [0, 1] }` |

## Custom Validators

```javascript
// Built-in custom validators
this.customValidate('retirementAgeGreaterThanCurrent', retAge, birthDate);
this.customValidate('lifeExpectancyGreaterThanRetirement', lifeExp, retAge);
this.customValidate('ssClaimingAgeInRange', ssAge, retAge, lifeExp);
this.customValidate('ageInRange', birthDate, 18, 100);

// Add your own
const alpineData = createAlpineValidator(
    { /* fields */ },
    {
        customValidators: {
            myValidator(value, param) {
                return {
                    valid: /* your logic */,
                    message: 'Error message'
                };
            }
        }
    }
);
```

## Alpine.js Helper Methods

```javascript
// In your Alpine component
this.initValidation()                    // Initialize validators
this.validate('field', value)            // Validate single field
this.validateForm(formData)              // Validate all fields
this.touch('field')                      // Mark field as touched
this.errors('field')                     // Get error array
this.hasError('field')                   // Boolean: has errors
this.showError('field')                  // Boolean: touched + has errors
this.inputClass('field', 'base-class')   // Get input CSS classes
this.customValidate('validator', args)   // Run custom validator
```

## Input Classes Pattern

```html
<!-- Base classes + dynamic validation classes -->
:class="inputClass('field', 'w-full border rounded-lg px-3 py-2 focus:ring-2')"

<!-- Results in: -->
<!-- Valid & touched: base + border-green-500 focus:ring-green-500 -->
<!-- Invalid & touched: base + border-red-500 focus:ring-red-500 -->
<!-- Untouched: just base classes -->
```

## Error Message Pattern

```html
<!-- Simple error -->
<p x-show="showError('field')"
   x-text="errors('field')[0]"
   class="text-red-600 text-sm mt-1"
   role="alert">
</p>

<!-- With x-cloak to prevent flash -->
<p x-show="showError('field')"
   x-text="errors('field')[0]"
   class="text-red-600 text-sm mt-1"
   role="alert"
   x-cloak>
</p>
```

## Form Submit Handler

```javascript
handleSubmit() {
    // Validate entire form
    if (!this.validateForm(this.form)) {
        console.log('Validation failed');
        return;
    }

    // Run custom validations
    const customResult = this.customValidate(
        'retirementAgeGreaterThanCurrent',
        this.form.retirement_age,
        this.form.birth_date
    );

    if (!customResult.valid) {
        this.validationErrors.retirement_age = [customResult.message];
        return;
    }

    // All valid - submit
    this.submitToServer();
}
```

## Real-World Example: Retirement Age

```html
<div>
    <label for="retirement_age">Retirement Age</label>
    <input
        type="number"
        id="retirement_age"
        x-model.number="form.retirement_age"
        @blur="touch('retirement_age'); validateRetirementAge()"
        @input="validateRetirementAge()"
        :class="inputClass('retirement_age', 'w-full border rounded-lg px-3 py-2')"
        min="50"
        max="85"
    />
    <p x-show="showError('retirement_age')"
       x-text="errors('retirement_age')[0]"
       class="text-red-600 text-sm mt-1"
       role="alert"
       x-cloak>
    </p>
    <p class="text-gray-500 text-xs mt-1">Must be between 50 and 85</p>
</div>

<script>
validateRetirementAge() {
    // Standard validation
    this.validate('retirement_age', this.form.retirement_age);

    // Custom: must be > current age
    if (this.form.birth_date && this.form.retirement_age) {
        const result = this.customValidate(
            'retirementAgeGreaterThanCurrent',
            this.form.retirement_age,
            this.form.birth_date
        );
        if (!result.valid) {
            this.validationErrors.retirement_age = [result.message];
        }
    }
}
</script>
```

## Utility Functions

```javascript
calculateAge('1980-01-01')           // Returns current age
formatPercentage(0.04, 2)            // Returns "4.00%"
formatCurrency(1000000)              // Returns "$1,000,000"
```

## Styling Guidelines

Ensure your Tailwind config or CSS includes:
- `border-red-500`, `focus:ring-red-500` (errors)
- `border-green-500`, `focus:ring-green-500` (valid)
- `text-red-600` (error messages)

## Best Practices

1. **Always** use `@blur="touch('field')"` to mark fields as touched
2. **Always** use `x-cloak` on error messages to prevent flash
3. **Validate on blur** for immediate feedback after user leaves field
4. **Validate on input** for real-time updates (debounced automatically)
5. **Use `:class="inputClass()"` helper** for consistent styling
6. **Run custom validators** after standard validation
7. **Focus first invalid field** on submit failure

## Accessibility Checklist

- [x] Error messages have `role="alert"`
- [x] Inputs have `:aria-invalid` based on validation state
- [x] Error messages linked via `aria-describedby` (automatic)
- [x] Required fields marked with `*` in label
- [x] Helper text for valid ranges/formats
- [x] Keyboard navigation works
- [x] Focus management on submit failure

## Troubleshooting

**Validation not working?**
- Check `init()` is called with `x-init="init()"`
- Verify `initValidation()` is called in `init()`
- Ensure field names match between validator config and form data

**Errors not showing?**
- Add `x-cloak` style to `<head>`: `[x-cloak] { display: none !important; }`
- Check `touch('field')` is called on blur
- Verify `showError('field')` is used, not just `hasError('field')`

**Custom validators not working?**
- Check validator name is registered in customValidators
- Ensure return format: `{ valid: boolean, message: string }`
- Manually update `validationErrors.field` array after custom validation
