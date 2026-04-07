/**
 * Comprehensive Form Validation Module for Retirement Planning App
 *
 * Features:
 * - Real-time validation with debouncing
 * - Visual feedback with error/success states
 * - ARIA attributes for accessibility
 * - Integration with Alpine.js
 * - Customizable validation rules
 * - Form submission prevention if invalid
 */

// ============================================================================
// Validation Rules
// ============================================================================

const ValidationRules = {
    /**
     * Required field validator
     */
    required(value) {
        const isEmpty = value === null || value === undefined || value === '' ||
                       (typeof value === 'string' && value.trim() === '');
        return {
            valid: !isEmpty,
            message: 'This field is required'
        };
    },

    /**
     * Minimum length validator
     */
    minLength(value, min) {
        if (!value) return { valid: true, message: '' };
        const str = String(value);
        return {
            valid: str.length >= min,
            message: `Must be at least ${min} characters`
        };
    },

    /**
     * Maximum length validator
     */
    maxLength(value, max) {
        if (!value) return { valid: true, message: '' };
        const str = String(value);
        return {
            valid: str.length <= max,
            message: `Must be at most ${max} characters`
        };
    },

    /**
     * Numeric range validator
     */
    range(value, min, max) {
        if (value === null || value === undefined || value === '') {
            return { valid: true, message: '' };
        }
        const num = parseFloat(value);
        if (isNaN(num)) {
            return { valid: false, message: 'Must be a valid number' };
        }
        if (num < min || num > max) {
            return { valid: false, message: `Must be between ${min} and ${max}` };
        }
        return { valid: true, message: '' };
    },

    /**
     * Minimum value validator
     */
    min(value, min) {
        if (value === null || value === undefined || value === '') {
            return { valid: true, message: '' };
        }
        const num = parseFloat(value);
        if (isNaN(num)) {
            return { valid: false, message: 'Must be a valid number' };
        }
        return {
            valid: num >= min,
            message: `Must be at least ${min}`
        };
    },

    /**
     * Maximum value validator
     */
    max(value, max) {
        if (value === null || value === undefined || value === '') {
            return { valid: true, message: '' };
        }
        const num = parseFloat(value);
        if (isNaN(num)) {
            return { valid: false, message: 'Must be a valid number' };
        }
        return {
            valid: num <= max,
            message: `Must be at most ${max}`
        };
    },

    /**
     * Email format validator
     */
    email(value) {
        if (!value) return { valid: true, message: '' };
        const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        return {
            valid: emailRegex.test(value),
            message: 'Must be a valid email address'
        };
    },

    /**
     * Date validator - must be a valid date
     */
    date(value) {
        if (!value) return { valid: true, message: '' };
        const date = new Date(value);
        return {
            valid: !isNaN(date.getTime()),
            message: 'Must be a valid date'
        };
    },

    /**
     * Past date validator - date must be in the past
     */
    pastDate(value) {
        if (!value) return { valid: true, message: '' };
        const date = new Date(value);
        const today = new Date();
        today.setHours(0, 0, 0, 0);
        return {
            valid: date < today,
            message: 'Date must be in the past'
        };
    },

    /**
     * Future date validator - date must be in the future
     */
    futureDate(value) {
        if (!value) return { valid: true, message: '' };
        const date = new Date(value);
        const today = new Date();
        today.setHours(0, 0, 0, 0);
        return {
            valid: date > today,
            message: 'Date must be in the future'
        };
    },

    /**
     * Percentage validator (0-100)
     */
    percentage(value) {
        if (value === null || value === undefined || value === '') {
            return { valid: true, message: '' };
        }
        const num = parseFloat(value);
        if (isNaN(num)) {
            return { valid: false, message: 'Must be a valid number' };
        }
        return {
            valid: num >= 0 && num <= 100,
            message: 'Must be between 0 and 100'
        };
    },

    /**
     * Decimal percentage validator (0-1)
     */
    decimalPercentage(value, min = 0, max = 1) {
        if (value === null || value === undefined || value === '') {
            return { valid: true, message: '' };
        }
        const num = parseFloat(value);
        if (isNaN(num)) {
            return { valid: false, message: 'Must be a valid number' };
        }
        return {
            valid: num >= min && num <= max,
            message: `Must be between ${min} and ${max}`
        };
    },

    /**
     * Integer validator
     */
    integer(value) {
        if (value === null || value === undefined || value === '') {
            return { valid: true, message: '' };
        }
        const num = parseFloat(value);
        return {
            valid: Number.isInteger(num),
            message: 'Must be a whole number'
        };
    },

    /**
     * Positive number validator
     */
    positive(value) {
        if (value === null || value === undefined || value === '') {
            return { valid: true, message: '' };
        }
        const num = parseFloat(value);
        return {
            valid: num > 0,
            message: 'Must be a positive number'
        };
    },

    /**
     * Non-negative number validator
     */
    nonNegative(value) {
        if (value === null || value === undefined || value === '') {
            return { valid: true, message: '' };
        }
        const num = parseFloat(value);
        return {
            valid: num >= 0,
            message: 'Must be 0 or greater'
        };
    }
};

// ============================================================================
// Field-Specific Validation Configurations
// ============================================================================

const FieldValidators = {
    // Basic Information
    name: [
        { rule: 'required' },
        { rule: 'minLength', params: [2] }
    ],

    description: [
        { rule: 'maxLength', params: [500] }
    ],

    // Person Fields
    birth_date: [
        { rule: 'required' },
        { rule: 'date' },
        { rule: 'pastDate' }
    ],

    retirement_age: [
        { rule: 'required' },
        { rule: 'integer' },
        { rule: 'range', params: [50, 85] }
    ],

    life_expectancy: [
        { rule: 'required' },
        { rule: 'integer' },
        { rule: 'range', params: [60, 120] }
    ],

    ss_claiming_age: [
        { rule: 'integer' },
        { rule: 'range', params: [62, 70] }
    ],

    estimated_ss_benefit: [
        { rule: 'nonNegative' }
    ],

    // Account Fields
    balance: [
        { rule: 'nonNegative' }
    ],

    annual_contribution: [
        { rule: 'nonNegative' }
    ],

    employer_match_percent: [
        { rule: 'decimalPercentage', params: [0, 1] }
    ],

    // Simulation Fields
    withdrawal_rate: [
        { rule: 'required' },
        { rule: 'decimalPercentage', params: [0.01, 0.15] }
    ],

    expected_return: [
        { rule: 'required' },
        { rule: 'decimalPercentage', params: [-0.1, 0.3] }
    ],

    return_std_dev: [
        { rule: 'required' },
        { rule: 'decimalPercentage', params: [0, 0.5] }
    ],

    inflation_rate: [
        { rule: 'required' },
        { rule: 'decimalPercentage', params: [0, 0.1] }
    ],

    annual_expenses: [
        { rule: 'required' },
        { rule: 'positive' }
    ],

    // Email (if applicable)
    email: [
        { rule: 'email' }
    ]
};

// ============================================================================
// Custom Validators
// ============================================================================

const CustomValidators = {
    /**
     * Validates that retirement age is greater than current age
     */
    retirementAgeGreaterThanCurrent(retirementAge, birthDate) {
        if (!retirementAge || !birthDate) {
            return { valid: true, message: '' };
        }

        const birth = new Date(birthDate);
        const today = new Date();
        const currentAge = Math.floor((today - birth) / (365.25 * 24 * 60 * 60 * 1000));

        return {
            valid: retirementAge > currentAge,
            message: `Retirement age must be greater than current age (${currentAge})`
        };
    },

    /**
     * Validates that life expectancy is greater than retirement age
     */
    lifeExpectancyGreaterThanRetirement(lifeExpectancy, retirementAge) {
        if (!lifeExpectancy || !retirementAge) {
            return { valid: true, message: '' };
        }

        return {
            valid: lifeExpectancy > retirementAge,
            message: 'Life expectancy must be greater than retirement age'
        };
    },

    /**
     * Validates that SS claiming age is between retirement age and life expectancy
     */
    ssClaimingAgeInRange(ssClaimingAge, retirementAge, lifeExpectancy) {
        if (!ssClaimingAge || !retirementAge || !lifeExpectancy) {
            return { valid: true, message: '' };
        }

        if (ssClaimingAge < retirementAge) {
            return {
                valid: false,
                message: 'SS claiming age cannot be before retirement age'
            };
        }

        if (ssClaimingAge > lifeExpectancy) {
            return {
                valid: false,
                message: 'SS claiming age cannot be after life expectancy'
            };
        }

        return { valid: true, message: '' };
    },

    /**
     * Validates age based on birth date
     */
    ageInRange(birthDate, minAge, maxAge) {
        if (!birthDate) {
            return { valid: true, message: '' };
        }

        const birth = new Date(birthDate);
        const today = new Date();
        const age = Math.floor((today - birth) / (365.25 * 24 * 60 * 60 * 1000));

        if (age < minAge || age > maxAge) {
            return {
                valid: false,
                message: `Age must be between ${minAge} and ${maxAge} (current age: ${age})`
            };
        }

        return { valid: true, message: '' };
    }
};

// ============================================================================
// FormValidator Class
// ============================================================================

class FormValidator {
    constructor(options = {}) {
        this.fields = new Map();
        this.errors = new Map();
        this.touched = new Set();
        this.debounceTimers = new Map();
        this.debounceDelay = options.debounceDelay || 300;
        this.validateOnBlur = options.validateOnBlur !== false;
        this.validateOnInput = options.validateOnInput !== false;
        this.customValidators = { ...CustomValidators, ...(options.customValidators || {}) };
    }

    /**
     * Register a field for validation
     */
    registerField(fieldName, validators = [], element = null) {
        this.fields.set(fieldName, {
            validators: validators || FieldValidators[fieldName] || [],
            element: element
        });
        this.errors.set(fieldName, []);
    }

    /**
     * Validate a single field
     */
    validateField(fieldName, value, context = {}) {
        const field = this.fields.get(fieldName);
        if (!field) return { valid: true, errors: [] };

        const errors = [];

        // Run built-in validators
        for (const validator of field.validators) {
            const rule = ValidationRules[validator.rule];
            if (!rule) continue;

            const params = validator.params || [];
            const result = rule(value, ...params);

            if (!result.valid) {
                errors.push(result.message);
            }
        }

        this.errors.set(fieldName, errors);
        return {
            valid: errors.length === 0,
            errors: errors
        };
    }

    /**
     * Validate multiple fields
     */
    validateFields(fieldValues, context = {}) {
        const results = {};
        let allValid = true;

        for (const [fieldName, value] of Object.entries(fieldValues)) {
            if (this.fields.has(fieldName)) {
                const result = this.validateField(fieldName, value, context);
                results[fieldName] = result;
                if (!result.valid) {
                    allValid = false;
                }
            }
        }

        return {
            valid: allValid,
            fields: results
        };
    }

    /**
     * Run custom validator
     */
    runCustomValidator(validatorName, ...args) {
        const validator = this.customValidators[validatorName];
        if (!validator) {
            console.warn(`Custom validator "${validatorName}" not found`);
            return { valid: true, message: '' };
        }
        return validator(...args);
    }

    /**
     * Mark field as touched
     */
    markTouched(fieldName) {
        this.touched.add(fieldName);
    }

    /**
     * Check if field is touched
     */
    isTouched(fieldName) {
        return this.touched.has(fieldName);
    }

    /**
     * Get errors for a field
     */
    getErrors(fieldName) {
        return this.errors.get(fieldName) || [];
    }

    /**
     * Check if field has errors
     */
    hasErrors(fieldName) {
        const errors = this.errors.get(fieldName) || [];
        return errors.length > 0;
    }

    /**
     * Check if any field has errors
     */
    hasAnyErrors() {
        for (const errors of this.errors.values()) {
            if (errors.length > 0) return true;
        }
        return false;
    }

    /**
     * Clear errors for a field
     */
    clearErrors(fieldName) {
        this.errors.set(fieldName, []);
    }

    /**
     * Clear all errors
     */
    clearAllErrors() {
        this.errors.clear();
        this.touched.clear();
    }

    /**
     * Update visual feedback for a field
     */
    updateFieldUI(fieldName, element) {
        if (!element) {
            const field = this.fields.get(fieldName);
            element = field?.element;
        }

        if (!element) return;

        const errors = this.getErrors(fieldName);
        const hasError = errors.length > 0;
        const isTouched = this.isTouched(fieldName);

        // Update input classes
        element.classList.remove('border-red-500', 'border-green-500', 'focus:ring-red-500', 'focus:ring-green-500');

        if (isTouched) {
            if (hasError) {
                element.classList.add('border-red-500', 'focus:ring-red-500');
                element.setAttribute('aria-invalid', 'true');
            } else {
                element.classList.add('border-green-500', 'focus:ring-green-500');
                element.setAttribute('aria-invalid', 'false');
            }
        }

        // Update or create error message element
        const errorId = `${fieldName}-error`;
        let errorElement = document.getElementById(errorId);

        if (hasError && isTouched) {
            if (!errorElement) {
                errorElement = document.createElement('p');
                errorElement.id = errorId;
                errorElement.className = 'text-red-600 text-sm mt-1';
                errorElement.setAttribute('role', 'alert');
                element.parentElement.appendChild(errorElement);
            }
            errorElement.textContent = errors[0];
            element.setAttribute('aria-describedby', errorId);
        } else if (errorElement) {
            errorElement.remove();
            element.removeAttribute('aria-describedby');
        }
    }

    /**
     * Debounced validation
     */
    validateWithDebounce(fieldName, value, callback) {
        // Clear existing timer
        if (this.debounceTimers.has(fieldName)) {
            clearTimeout(this.debounceTimers.get(fieldName));
        }

        // Set new timer
        const timer = setTimeout(() => {
            const result = this.validateField(fieldName, value);
            if (callback) callback(result);
            this.debounceTimers.delete(fieldName);
        }, this.debounceDelay);

        this.debounceTimers.set(fieldName, timer);
    }

    /**
     * Attach event listeners to an input element
     */
    attachToElement(fieldName, element, validators = null) {
        if (validators) {
            this.registerField(fieldName, validators, element);
        }

        if (this.validateOnInput) {
            element.addEventListener('input', (e) => {
                this.validateWithDebounce(fieldName, e.target.value, () => {
                    if (this.isTouched(fieldName)) {
                        this.updateFieldUI(fieldName, element);
                    }
                });
            });
        }

        if (this.validateOnBlur) {
            element.addEventListener('blur', (e) => {
                this.markTouched(fieldName);
                this.validateField(fieldName, e.target.value);
                this.updateFieldUI(fieldName, element);
            });
        }

        element.addEventListener('focus', () => {
            // Clear debounce timer when focused
            if (this.debounceTimers.has(fieldName)) {
                clearTimeout(this.debounceTimers.get(fieldName));
                this.debounceTimers.delete(fieldName);
            }
        });
    }

    /**
     * Validate entire form before submission
     */
    validateForm(formData, touchAll = true) {
        if (touchAll) {
            for (const fieldName of this.fields.keys()) {
                this.markTouched(fieldName);
            }
        }

        const result = this.validateFields(formData);

        // Update UI for all fields
        for (const fieldName of this.fields.keys()) {
            const field = this.fields.get(fieldName);
            if (field.element) {
                this.updateFieldUI(fieldName, field.element);
            }
        }

        return result;
    }
}

// ============================================================================
// Alpine.js Integration Helpers
// ============================================================================

/**
 * Creates an Alpine.js validation data object
 */
function createAlpineValidator(fields = {}) {
    const validator = new FormValidator();

    return {
        validator: validator,
        validationErrors: {},
        validationTouched: {},

        // Initialize validators for fields
        initValidation() {
            for (const [fieldName, validators] of Object.entries(fields)) {
                this.validator.registerField(fieldName, validators);
                this.validationErrors[fieldName] = [];
                this.validationTouched[fieldName] = false;
            }
        },

        // Validate a field
        validate(fieldName, value) {
            const result = this.validator.validateField(fieldName, value);
            this.validationErrors[fieldName] = result.errors;
            return result.valid;
        },

        // Mark field as touched
        touch(fieldName) {
            this.validationTouched[fieldName] = true;
            this.validator.markTouched(fieldName);
        },

        // Get field errors
        errors(fieldName) {
            return this.validationErrors[fieldName] || [];
        },

        // Check if field has errors
        hasError(fieldName) {
            return this.validationErrors[fieldName]?.length > 0;
        },

        // Check if field should show error (touched and has errors)
        showError(fieldName) {
            return this.validationTouched[fieldName] && this.hasError(fieldName);
        },

        // Get CSS classes for input
        inputClass(fieldName, baseClass = '') {
            let classes = baseClass;
            if (this.validationTouched[fieldName]) {
                if (this.hasError(fieldName)) {
                    classes += ' border-red-500 focus:ring-red-500';
                } else {
                    classes += ' border-green-500 focus:ring-green-500';
                }
            }
            return classes;
        },

        // Validate entire form
        validateForm(formData) {
            // Mark all fields as touched
            for (const fieldName of Object.keys(fields)) {
                this.validationTouched[fieldName] = true;
            }

            const result = this.validator.validateFields(formData);

            // Update validation errors
            for (const [fieldName, fieldResult] of Object.entries(result.fields)) {
                this.validationErrors[fieldName] = fieldResult.errors;
            }

            return result.valid;
        },

        // Run custom validator
        customValidate(validatorName, ...args) {
            return this.validator.runCustomValidator(validatorName, ...args);
        }
    };
}

/**
 * Alpine.js directive for automatic validation
 * Usage: x-validate="fieldName"
 */
function alpineValidateDirective(validator) {
    return (el, { expression }, { evaluate, effect, cleanup }) => {
        const fieldName = expression;

        const inputHandler = (e) => {
            validator.validateWithDebounce(fieldName, e.target.value, () => {
                if (validator.isTouched(fieldName)) {
                    validator.updateFieldUI(fieldName, el);
                }
            });
        };

        const blurHandler = (e) => {
            validator.markTouched(fieldName);
            validator.validateField(fieldName, e.target.value);
            validator.updateFieldUI(fieldName, el);
        };

        el.addEventListener('input', inputHandler);
        el.addEventListener('blur', blurHandler);

        cleanup(() => {
            el.removeEventListener('input', inputHandler);
            el.removeEventListener('blur', blurHandler);
        });
    };
}

// ============================================================================
// Utility Functions
// ============================================================================

/**
 * Calculate age from birth date
 */
function calculateAge(birthDate) {
    if (!birthDate) return null;
    const birth = new Date(birthDate);
    const today = new Date();
    return Math.floor((today - birth) / (365.25 * 24 * 60 * 60 * 1000));
}

/**
 * Format percentage for display
 */
function formatPercentage(value, decimals = 2) {
    if (value === null || value === undefined) return '';
    return (value * 100).toFixed(decimals) + '%';
}

/**
 * Format currency for display
 */
function formatCurrency(value) {
    if (value === null || value === undefined) return '';
    return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD',
        minimumFractionDigits: 0,
        maximumFractionDigits: 0
    }).format(value);
}

/**
 * Prevent form submission if validation fails
 */
function preventInvalidSubmit(formElement, validator, formDataGetter) {
    formElement.addEventListener('submit', (e) => {
        const formData = formDataGetter();
        const result = validator.validateForm(formData);

        if (!result.valid) {
            e.preventDefault();
            e.stopPropagation();

            // Focus first invalid field
            for (const [fieldName, field] of validator.fields.entries()) {
                if (validator.hasErrors(fieldName) && field.element) {
                    field.element.focus();
                    break;
                }
            }

            return false;
        }
    });
}

// ============================================================================
// Export for use in templates
// ============================================================================

// Make available globally
if (typeof window !== 'undefined') {
    window.FormValidator = FormValidator;
    window.ValidationRules = ValidationRules;
    window.FieldValidators = FieldValidators;
    window.CustomValidators = CustomValidators;
    window.createAlpineValidator = createAlpineValidator;
    window.alpineValidateDirective = alpineValidateDirective;
    window.calculateAge = calculateAge;
    window.formatPercentage = formatPercentage;
    window.formatCurrency = formatCurrency;
    window.preventInvalidSubmit = preventInvalidSubmit;
}

// Note: ES Module exports removed to allow loading as regular script
// The classes and functions are available globally via window.* assignments above
