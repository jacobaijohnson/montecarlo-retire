# Integration Guide: Adding Validation to Scenario Edit Form

This guide shows how to integrate the validation module into the existing `/Users/jacobj/retire/src/retire/web/templates/scenario/edit.html` template.

## Step 1: Update base.html

Add the validation script to the base template:

```html
<!-- In /Users/jacobj/retire/src/retire/web/templates/base.html -->
<!-- Add this line in the <head> section, after Alpine.js -->

<!-- Form Validation -->
<script src="{{ url_for('static', filename='js/validation.js') }}"></script>
```

## Step 2: Update scenario/edit.html Script

Replace the existing `scenarioForm()` function with the enhanced version:

```javascript
function scenarioForm() {
    // Create Alpine validator with all form fields
    const alpineData = createAlpineValidator({
        // Basic info
        name: FieldValidators.name,

        // Primary person
        'primary.name': FieldValidators.name,
        'primary.birth_date': FieldValidators.birth_date,
        'primary.retirement_age': FieldValidators.retirement_age,
        'primary.life_expectancy': FieldValidators.life_expectancy,
        'primary.ss_claiming_age': FieldValidators.ss_claiming_age,
        'primary.estimated_ss_benefit': FieldValidators.estimated_ss_benefit,

        // Spouse (when applicable)
        'spouse.name': FieldValidators.name,
        'spouse.birth_date': FieldValidators.birth_date,
        'spouse.retirement_age': FieldValidators.retirement_age,
        'spouse.ss_claiming_age': FieldValidators.ss_claiming_age,
        'spouse.estimated_ss_benefit': FieldValidators.estimated_ss_benefit,

        // Simulation
        expected_return: FieldValidators.expected_return,
        return_std_dev: [
            { rule: 'required' },
            { rule: 'decimalPercentage', params: [0, 0.5] }
        ],
        inflation_rate: FieldValidators.inflation_rate,
        withdrawal_rate: FieldValidators.withdrawal_rate,
        annual_expenses: FieldValidators.annual_expenses
    });

    return {
        // Spread Alpine validator methods
        ...alpineData,

        activeTab: 'primary',
        saving: false,

        form: {
            name: '{{ scenario.name if scenario else "" }}',
            description: '{{ scenario.description if scenario else "" }}',
            primary: {
                name: '{{ scenario.primary.name if scenario else "You" }}',
                birth_date: '{{ scenario.primary.birth_date.isoformat() if scenario else "1980-01-01" }}',
                retirement_age: {{ scenario.primary.retirement_age if scenario else 65 }},
                life_expectancy: {{ scenario.primary.life_expectancy if scenario else 95 }},
                ss_claiming_age: {{ scenario.primary.ss_claiming_age if scenario else 67 }},
                estimated_ss_benefit: {{ scenario.primary.estimated_ss_benefit or 2500 }},
                state_of_residence: '{{ scenario.primary.state_of_residence if scenario else "CA" }}',
            },
            hasSpouse: {{ 'true' if scenario and scenario.spouse else 'false' }},
            spouse: {
                name: '{{ scenario.spouse.name if scenario and scenario.spouse else "Spouse" }}',
                birth_date: '{{ scenario.spouse.birth_date.isoformat() if scenario and scenario.spouse else "1982-01-01" }}',
                retirement_age: {{ scenario.spouse.retirement_age if scenario and scenario.spouse else 65 }},
                life_expectancy: {{ scenario.spouse.life_expectancy if scenario and scenario.spouse else 95 }},
                ss_claiming_age: {{ scenario.spouse.ss_claiming_age if scenario and scenario.spouse else 67 }},
                estimated_ss_benefit: {{ scenario.spouse.estimated_ss_benefit if scenario and scenario.spouse else 1500 }},
                state_of_residence: '{{ scenario.spouse.state_of_residence if scenario and scenario.spouse else "CA" }}',
            },
            accounts: {{ scenario.accounts | tojson if scenario else '[]' }},
            return_model: '{{ scenario.return_model.value if scenario else "monte_carlo" }}',
            expected_return: {{ scenario.expected_return if scenario else 0.07 }},
            return_std_dev: {{ scenario.return_std_dev if scenario else 0.15 }},
            inflation_rate: {{ scenario.inflation_rate if scenario else 0.03 }},
            withdrawal_strategy: '{{ scenario.withdrawal_strategy.value if scenario else "fixed_percentage" }}',
            withdrawal_rate: {{ scenario.withdrawal_rate if scenario else 0.04 }},
            annual_expenses: {{ scenario.annual_expenses if scenario else 80000 }},
            filing_status: '{{ scenario.filing_status if scenario else "married_filing_jointly" }}',
        },

        // Initialize validation
        init() {
            this.initValidation();
        },

        // Computed properties
        get primaryAge() {
            if (!this.form.primary.birth_date) return null;
            return calculateAge(this.form.primary.birth_date);
        },

        // Validation methods
        validatePrimaryRetirementAge() {
            this.validate('primary.retirement_age', this.form.primary.retirement_age);

            if (this.form.primary.birth_date && this.form.primary.retirement_age) {
                const result = this.customValidate(
                    'retirementAgeGreaterThanCurrent',
                    this.form.primary.retirement_age,
                    this.form.primary.birth_date
                );
                if (!result.valid) {
                    this.validationErrors['primary.retirement_age'] = [result.message];
                }
            }
        },

        validatePrimaryLifeExpectancy() {
            this.validate('primary.life_expectancy', this.form.primary.life_expectancy);

            if (this.form.primary.retirement_age && this.form.primary.life_expectancy) {
                const result = this.customValidate(
                    'lifeExpectancyGreaterThanRetirement',
                    this.form.primary.life_expectancy,
                    this.form.primary.retirement_age
                );
                if (!result.valid) {
                    this.validationErrors['primary.life_expectancy'] = [result.message];
                }
            }
        },

        validatePrimarySSAge() {
            this.validate('primary.ss_claiming_age', this.form.primary.ss_claiming_age);

            if (this.form.primary.ss_claiming_age && this.form.primary.retirement_age && this.form.primary.life_expectancy) {
                const result = this.customValidate(
                    'ssClaimingAgeInRange',
                    this.form.primary.ss_claiming_age,
                    this.form.primary.retirement_age,
                    this.form.primary.life_expectancy
                );
                if (!result.valid) {
                    this.validationErrors['primary.ss_claiming_age'] = [result.message];
                }
            }
        },

        // Account management
        addAccount() {
            this.form.accounts.push({
                name: 'New Account',
                account_type: 'traditional_401k',
                owner: 'primary',
                balance: 0,
                cost_basis: 0,
                annual_contribution: 0,
                employer_match_percent: 0,
                employer_match_limit: 0,
            });
        },

        removeAccount(index) {
            this.form.accounts.splice(index, 1);
        },

        // Save scenario with validation
        async saveScenario() {
            // Mark all fields as touched
            for (const field in this.validationErrors) {
                this.validationTouched[field] = true;
            }

            // Validate basic fields
            const basicValid = this.validateForm(this.form);

            // Run custom validations
            this.validatePrimaryRetirementAge();
            this.validatePrimaryLifeExpectancy();
            this.validatePrimarySSAge();

            // Check if validation passed
            if (!basicValid || this.hasError('primary.retirement_age') ||
                this.hasError('primary.life_expectancy') ||
                this.hasError('primary.ss_claiming_age')) {

                alert('Please fix validation errors before saving');

                // Switch to first tab with errors
                if (this.hasError('name')) {
                    this.activeTab = 'primary';
                } else if (this.hasError('primary.retirement_age') ||
                          this.hasError('primary.life_expectancy')) {
                    this.activeTab = 'primary';
                } else if (this.hasError('spouse.retirement_age')) {
                    this.activeTab = 'spouse';
                } else if (this.hasError('expected_return') ||
                          this.hasError('withdrawal_rate')) {
                    this.activeTab = 'simulation';
                }

                return;
            }

            this.saving = true;

            const data = {
                name: this.form.name,
                description: this.form.description,
                primary: this.form.primary,
                spouse: this.form.hasSpouse ? this.form.spouse : null,
                accounts: this.form.accounts,
                return_model: this.form.return_model,
                expected_return: this.form.expected_return,
                return_std_dev: this.form.return_std_dev,
                inflation_rate: this.form.inflation_rate,
                withdrawal_strategy: this.form.withdrawal_strategy,
                withdrawal_rate: this.form.withdrawal_rate,
                annual_expenses: this.form.annual_expenses,
                filing_status: this.form.filing_status,
            };

            try {
                const url = '{{ "/api/scenarios/" + scenario.id if scenario else "/api/scenarios/" }}';
                const method = '{{ "PUT" if scenario else "POST" }}';

                const response = await fetch(url, {
                    method: method,
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(data),
                });

                if (response.ok) {
                    const result = await response.json();
                    window.location.href = '/scenarios/' + result.id;
                } else {
                    const error = await response.json();
                    alert('Error saving scenario: ' + (error.message || 'Unknown error'));
                }
            } catch (error) {
                alert('Error: ' + error.message);
            } finally {
                this.saving = false;
            }
        }
    };
}
```

## Step 3: Update Input Fields

Add validation attributes to each input field. Here are examples:

### Name Field
```html
<input
    type="text"
    x-model="form.name"
    @blur="touch('name'); validate('name', form.name)"
    @input="validate('name', form.name)"
    :class="inputClass('name', 'w-full border border-gray-300 rounded-lg px-3 py-2 focus:ring-2 focus:ring-blue-500 focus:border-blue-500')"
    required
/>
<p x-show="showError('name')"
   x-text="errors('name')[0]"
   class="text-red-600 text-sm mt-1"
   role="alert"
   x-cloak>
</p>
```

### Birth Date Field
```html
<input
    type="date"
    x-model="form.primary.birth_date"
    @blur="touch('primary.birth_date'); validate('primary.birth_date', form.primary.birth_date)"
    @input="validate('primary.birth_date', form.primary.birth_date)"
    :class="inputClass('primary.birth_date', 'w-full border border-gray-300 rounded-lg px-3 py-2')"
    required
/>
<p x-show="showError('primary.birth_date')"
   x-text="errors('primary.birth_date')[0]"
   class="text-red-600 text-sm mt-1"
   role="alert"
   x-cloak>
</p>
<p x-show="form.primary.birth_date && !hasError('primary.birth_date')"
   class="text-gray-600 text-sm mt-1"
   x-cloak>
    Current age: <span x-text="primaryAge"></span>
</p>
```

### Retirement Age Field with Custom Validation
```html
<input
    type="number"
    x-model.number="form.primary.retirement_age"
    @blur="touch('primary.retirement_age'); validatePrimaryRetirementAge()"
    @input="validatePrimaryRetirementAge()"
    :class="inputClass('primary.retirement_age', 'w-full border border-gray-300 rounded-lg px-3 py-2')"
    min="50"
    max="80"
/>
<p x-show="showError('primary.retirement_age')"
   x-text="errors('primary.retirement_age')[0]"
   class="text-red-600 text-sm mt-1"
   role="alert"
   x-cloak>
</p>
<p class="text-gray-500 text-xs mt-1">Must be between 50 and 85</p>
```

### Life Expectancy Field
```html
<input
    type="number"
    x-model.number="form.primary.life_expectancy"
    @blur="touch('primary.life_expectancy'); validatePrimaryLifeExpectancy()"
    @input="validatePrimaryLifeExpectancy()"
    :class="inputClass('primary.life_expectancy', 'w-full border border-gray-300 rounded-lg px-3 py-2')"
    min="70"
    max="120"
/>
<p x-show="showError('primary.life_expectancy')"
   x-text="errors('primary.life_expectancy')[0]"
   class="text-red-600 text-sm mt-1"
   role="alert"
   x-cloak>
</p>
```

### Withdrawal Rate Field
```html
<input
    type="number"
    x-model.number="form.withdrawal_rate"
    @blur="touch('withdrawal_rate'); validate('withdrawal_rate', form.withdrawal_rate)"
    @input="validate('withdrawal_rate', form.withdrawal_rate)"
    :class="inputClass('withdrawal_rate', 'w-full border border-gray-300 rounded-lg px-3 py-2')"
    step="0.01"
    min="0.01"
    max="0.1"
/>
<p x-show="showError('withdrawal_rate')"
   x-text="errors('withdrawal_rate')[0]"
   class="text-red-600 text-sm mt-1"
   role="alert"
   x-cloak>
</p>
<p class="text-gray-500 text-xs mt-1">
    Between 1% and 15% (enter as decimal: 0.04 = 4%)
</p>
```

## Step 4: Add Validation Summary (Optional)

Add a validation summary at the top of the form:

```html
<!-- Add this after the form opening tag -->
<div x-show="Object.keys(validationErrors).some(k => validationTouched[k] && validationErrors[k].length > 0)"
     class="bg-red-50 border border-red-200 rounded-lg p-4 mb-6"
     x-cloak>
    <h3 class="text-red-800 font-semibold mb-2 flex items-center gap-2">
        <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
            <path fill-rule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clip-rule="evenodd"/>
        </svg>
        Please fix the following errors:
    </h3>
    <ul class="list-disc list-inside text-red-700 text-sm space-y-1">
        <template x-for="(errors, field) in validationErrors" :key="field">
            <li x-show="validationTouched[field] && errors.length > 0">
                <strong x-text="field.replace('primary.', '').replace('_', ' ')"></strong>:
                <span x-text="errors[0]"></span>
            </li>
        </template>
    </ul>
</div>
```

## Step 5: Update Submit Button

Update the submit button to show validation state:

```html
<button
    type="submit"
    class="px-6 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition disabled:opacity-50 disabled:cursor-not-allowed"
    :disabled="saving || hasAnyErrors()"
>
    <span x-show="!saving">Save Scenario</span>
    <span x-show="saving" x-cloak>Saving...</span>
</button>
```

## Summary of Changes

1. **base.html**: Add validation script
2. **scenario/edit.html script**:
   - Integrate `createAlpineValidator()`
   - Add custom validation methods
   - Update `saveScenario()` to validate before submit
3. **Input fields**: Add validation attributes and error messages
4. **Optional**: Add validation summary and update submit button

## Testing

1. Open the scenario edit page
2. Try entering invalid values (e.g., empty name, invalid ages)
3. Fields should show red borders and error messages
4. Form should prevent submission until all errors are fixed
5. Valid fields should show green borders after blur

## Benefits

- Real-time validation feedback
- Prevents invalid data submission
- Accessible error messages
- Better user experience
- Reduces server-side validation errors
