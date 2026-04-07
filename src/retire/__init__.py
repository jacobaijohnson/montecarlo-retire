"""Retirement planning application."""

__version__ = "0.1.0"

from retire.exceptions import (
    RetireError,
    ValidationError,
    AgeValidationError,
    SimulationError,
    ExternalServiceError,
    OllamaError,
    TaxCalculationError,
    InvalidFilingStatusError,
    InvalidStateError,
)

__all__ = [
    "RetireError",
    "ValidationError",
    "AgeValidationError",
    "SimulationError",
    "ExternalServiceError",
    "OllamaError",
    "TaxCalculationError",
    "InvalidFilingStatusError",
    "InvalidStateError",
]
