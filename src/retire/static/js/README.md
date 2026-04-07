# Form Validation Module

A comprehensive client-side form validation system for the retirement planning application with real-time feedback, accessibility features, and Alpine.js integration.

## Files Overview

| File | Size | Description |
|------|------|-------------|
| **validation.js** | 25 KB | Main validation module with all validation logic |
| **validation-usage.md** | 13 KB | Complete usage guide with examples |
| **validation-quick-reference.md** | 8.6 KB | Quick reference card for common patterns |
| **validation-tests.js** | 19 KB | Comprehensive test suite (90+ tests) |
| **validation-demo.html** | 19 KB | Interactive demo showing all features |

## Quick Start

### 1. Include in Your Template

Add to `base.html` (or your template's `<head>`):

```html
<script src="{{ url_for('static', filename='js/validation.js') }}"></script>
```

### 2. Basic Usage

```html
<div x-data="myForm()" x-init="init()">
    <form @submit.prevent="handleSubmit">
        <input
            x-model="form.name"
            @blur="touch('name'); validate('name', form.name)"
            :class="inputClass('name', 'w-full border rounded px-3 py-2')"
        />
        <p x-show="showError('name')" x-text="errors('name')[0]"
           class="text-red-600 text-sm" role="alert"></p>

        <button type="submit">Submit</button>
    </form>
</div>

<script>
function myForm() {
    return {
        ...createAlpineValidator({
            name: [{ rule: 'required' }, { rule: 'minLength', params: [2] }]
        }),
        form: { name: '' },

        init() {
            this.initValidation();
        },

        handleSubmit() {
            if (this.validateForm(this.form)) {
                // Submit form
            }
        }
    };
}
</script>
```

## Features

### Core Features
- **Real-time validation** with 300ms debouncing
- **Visual feedback** - green borders for valid, red for invalid
- **ARIA attributes** for screen reader accessibility
- **Form submission prevention** when validation fails
- **Alpine.js integration** for reactive state management
- **Customizable validators** for complex business logic

### Validation Rules
- **Basic**: required, minLength, maxLength, email
- **Numeric**: range, min, max, integer, positive, nonNegative
- **Percentage**: percentage (0-100), decimalPercentage (0-1)
- **Date**: date, pastDate, futureDate

### Pre-configured Field Validators

Ready-to-use validators for retirement planning fields:

```javascript
FieldValidators.name                 // Required, min 2 chars
FieldValidators.birth_date           // Required, valid date, must be past
FieldValidators.retirement_age       // Required, integer, 50-85
FieldValidators.life_expectancy      // Required, integer, 60-120
FieldValidators.ss_claiming_age      // Integer, 62-70
FieldValidators.withdrawal_rate      // Required, 0.01-0.15 (1-15%)
FieldValidators.expected_return      // Required, -0.1-0.3 (-10% to 30%)
FieldValidators.inflation_rate       // Required, 0-0.1 (0-10%)
FieldValidators.balance              // Non-negative
FieldValidators.annual_contribution  // Non-negative
```

### Custom Validators

Built-in custom validators for retirement planning:

```javascript
// Retirement age must be greater than current age
customValidate('retirementAgeGreaterThanCurrent', retAge, birthDate)

// Life expectancy must be greater than retirement age
customValidate('lifeExpectancyGreaterThanRetirement', lifeExp, retAge)

// SS claiming age must be between retirement age and life expectancy
customValidate('ssClaimingAgeInRange', ssAge, retAge, lifeExp)

// Age must be in specified range
customValidate('ageInRange', birthDate, 18, 100)
```

## Documentation

### For Developers
- **validation-usage.md** - Complete guide with detailed examples
- **validation-quick-reference.md** - Quick reference for common patterns
- **validation-tests.js** - Test suite to verify functionality

### For Testing
- **validation-demo.html** - Interactive demo page
  - Open in browser to see validation in action
  - Shows all features and validation states
  - Includes visual examples of error/success states

## Testing

### Run Tests in Browser Console

1. Open `validation-demo.html` in a browser
2. Open browser console (F12)
3. Load `validation-tests.js`:
   ```javascript
   // In console
   fetch('validation-tests.js')
       .then(r => r.text())
       .then(eval);
   ```

Expected output: `✨ All tests passed! Validation module is working correctly.`

### Test Coverage
- 90+ automated tests
- All validation rules tested
- Custom validators tested
- FormValidator class tested
- Alpine.js integration tested
- Utility functions tested

## API Reference

### Alpine.js Methods

```javascript
this.initValidation()                    // Initialize validators
this.validate('field', value)            // Validate single field
this.validateForm(formData)              // Validate all fields
this.touch('field')                      // Mark field as touched
this.errors('field')                     // Get error array
this.hasError('field')                   // Boolean: has errors
this.showError('field')                  // Boolean: touched + has errors
this.inputClass('field', 'base-class')   // Get input CSS classes
this.customValidate('validator', ...args) // Run custom validator
```

### FormValidator Class

```javascript
const validator = new FormValidator({
    debounceDelay: 300,           // Debounce delay in ms
    validateOnBlur: true,         // Validate when field loses focus
    validateOnInput: true,        // Validate as user types
    customValidators: {}          // Custom validation functions
});

validator.registerField('name', validators, element);
validator.validateField('field', value);
validator.validateFields(fieldValues);
validator.markTouched('field');
validator.getErrors('field');
validator.hasErrors('field');
validator.validateForm(formData);
```

### Utility Functions

```javascript
calculateAge('1980-01-01')           // Returns current age
formatPercentage(0.04, 2)            // Returns "4.00%"
formatCurrency(1000000)              // Returns "$1,000,000"
preventInvalidSubmit(form, validator, formDataGetter)
```

## Examples

### Simple Form

```javascript
function contactForm() {
    return {
        ...createAlpineValidator({
            name: FieldValidators.name,
            email: [{ rule: 'required' }, { rule: 'email' }]
        }),
        form: { name: '', email: '' },

        init() { this.initValidation(); },

        handleSubmit() {
            if (this.validateForm(this.form)) {
                console.log('Valid!', this.form);
            }
        }
    };
}
```

### Complex Form with Custom Validation

```javascript
function retirementForm() {
    return {
        ...createAlpineValidator({
            birth_date: FieldValidators.birth_date,
            retirement_age: FieldValidators.retirement_age,
            life_expectancy: FieldValidators.life_expectancy
        }),
        form: {
            birth_date: '',
            retirement_age: 65,
            life_expectancy: 95
        },

        init() { this.initValidation(); },

        validateRetirementAge() {
            this.validate('retirement_age', this.form.retirement_age);

            const result = this.customValidate(
                'retirementAgeGreaterThanCurrent',
                this.form.retirement_age,
                this.form.birth_date
            );

            if (!result.valid) {
                this.validationErrors.retirement_age = [result.message];
            }
        },

        handleSubmit() {
            if (!this.validateForm(this.form)) return;

            this.validateRetirementAge();
            if (this.hasError('retirement_age')) return;

            // Submit form
        }
    };
}
```

## Accessibility

The validator automatically handles:
- `aria-invalid` attribute on inputs
- `role="alert"` on error messages
- `aria-describedby` linking errors to inputs
- Keyboard navigation support
- Focus management on validation failure

## Browser Support

- Modern browsers (Chrome, Firefox, Safari, Edge)
- Requires ES6+ support
- Works with Alpine.js 3.x
- No external dependencies besides Alpine.js

## Performance

- Debounced validation (default 300ms) prevents excessive checks
- Lazy validation (only validates touched fields during typing)
- Efficient error tracking with Maps and Sets
- Minimal DOM manipulation

## Styling

The validator adds these Tailwind CSS classes:

**Valid state (touched):**
- `border-green-500`
- `focus:ring-green-500`

**Invalid state (touched):**
- `border-red-500`
- `focus:ring-red-500`

**Error messages:**
- Use `text-red-600` class
- Include `role="alert"` for accessibility

## Integration with Existing Forms

To add validation to existing forms in the retirement app:

1. **Include the script** in `base.html`
2. **Wrap form in Alpine.js component** with `x-data`
3. **Add validation directives** to inputs
4. **Add error message elements** below inputs
5. **Update submit handler** to call `validateForm()`

See `validation-usage.md` for detailed integration examples.

## Common Patterns

### Required Field
```javascript
{ rule: 'required' }
```

### Age Range
```javascript
{ rule: 'required' },
{ rule: 'integer' },
{ rule: 'range', params: [18, 100] }
```

### Percentage (1-15%)
```javascript
{ rule: 'required' },
{ rule: 'decimalPercentage', params: [0.01, 0.15] }
```

### Currency (≥ 0)
```javascript
{ rule: 'nonNegative' }
```

### Date (must be past)
```javascript
{ rule: 'required' },
{ rule: 'date' },
{ rule: 'pastDate' }
```

## Troubleshooting

**Validation not working?**
- Ensure `x-init="init()"` calls `this.initValidation()`
- Check field names match between validator config and form data
- Verify Alpine.js is loaded before validation.js

**Errors not showing?**
- Add `[x-cloak] { display: none !important; }` to CSS
- Use `showError('field')` not just `hasError('field')`
- Ensure `touch('field')` is called on blur

**Styling not working?**
- Include Tailwind CSS or define custom classes
- Use `:class="inputClass()"` helper for dynamic classes

## License

Part of the retirement planning application.

## Support

For issues or questions:
1. Check `validation-usage.md` for detailed examples
2. Review `validation-quick-reference.md` for quick answers
3. Run `validation-tests.js` to verify module is working
4. Open `validation-demo.html` to see examples in action
