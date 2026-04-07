"""Tax bracket models."""

from pydantic import BaseModel, Field


class TaxBracket(BaseModel):
    """A single tax bracket."""

    min_income: float = Field(ge=0)
    max_income: float  # Use float('inf') for top bracket
    rate: float = Field(ge=0, le=1)


class TaxConfiguration(BaseModel):
    """Tax configuration for a given year and filing status."""

    year: int
    filing_status: str  # single, married_filing_jointly, etc.

    # Income tax
    federal_brackets: list[TaxBracket]
    state_brackets: list[TaxBracket] = Field(default_factory=list)
    standard_deduction: float

    # Capital gains
    capital_gains_brackets: list[TaxBracket]

    # Additional taxes
    niit_threshold: float = 200000  # Net Investment Income Tax threshold
    niit_rate: float = 0.038

    # Social Security taxation thresholds (provisional income)
    ss_tax_threshold_1: float = 32000  # 50% taxable above this (MFJ)
    ss_tax_threshold_2: float = 44000  # 85% taxable above this (MFJ)
