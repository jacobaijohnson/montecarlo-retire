"""Custom exceptions for the retirement planning application."""


class RetireError(Exception):
    """Base exception for all Monte Carlo Retire errors."""

    def __str__(self):
        return self.message if hasattr(self, "message") else super().__str__()


# Validation Errors
class ValidationError(RetireError):
    """Raised when input validation fails."""

    def __str__(self):
        return self.message if hasattr(self, "message") else super().__str__()


class AgeValidationError(ValidationError):
    """Raised when age-related validation fails."""

    def __str__(self):
        return self.message if hasattr(self, "message") else super().__str__()


# Simulation Errors
class SimulationError(RetireError):
    """Base exception for simulation-related errors."""

    def __str__(self):
        return self.message if hasattr(self, "message") else super().__str__()


# External Service Errors
class ExternalServiceError(RetireError):
    """Base exception for external service failures."""

    def __str__(self):
        return self.message if hasattr(self, "message") else super().__str__()


class OllamaError(ExternalServiceError):
    """Raised when Ollama AI service fails."""

    def __str__(self):
        return self.message if hasattr(self, "message") else super().__str__()


# Tax Calculation Errors
class TaxCalculationError(RetireError):
    """Raised when tax calculation fails."""

    def __str__(self):
        return self.message if hasattr(self, "message") else super().__str__()


class InvalidFilingStatusError(TaxCalculationError):
    """Raised when filing status is invalid."""

    def __str__(self):
        return self.message if hasattr(self, "message") else super().__str__()


class InvalidStateError(TaxCalculationError):
    """Raised when state code is invalid."""

    def __str__(self):
        return self.message if hasattr(self, "message") else super().__str__()
