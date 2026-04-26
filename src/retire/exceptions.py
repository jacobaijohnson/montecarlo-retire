"""Custom exceptions for the retirement planning application."""


class RetireError(Exception):
    """Base exception for all Monte Carlo Retire errors."""


# Validation Errors
class ValidationError(RetireError):
    """Raised when input validation fails."""


class AgeValidationError(ValidationError):
    """Raised when age-related validation fails."""


# Simulation Errors
class SimulationError(RetireError):
    """Base exception for simulation-related errors."""


# External Service Errors
class ExternalServiceError(RetireError):
    """Base exception for external service failures."""


class OllamaError(ExternalServiceError):
    """Raised when Ollama AI service fails."""


# Tax Calculation Errors
class TaxCalculationError(RetireError):
    """Raised when tax calculation fails."""


class InvalidFilingStatusError(TaxCalculationError):
    """Raised when filing status is invalid."""


class InvalidStateError(TaxCalculationError):
    """Raised when state code is invalid."""
