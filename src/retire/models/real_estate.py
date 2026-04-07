"""Real estate asset modeling for retirement planning."""

from datetime import date
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field, computed_field, field_validator, model_validator


class PropertyType(str, Enum):
    """Types of real estate properties."""

    PRIMARY_RESIDENCE = "primary_residence"
    RENTAL_PROPERTY = "rental_property"
    VACATION_HOME = "vacation_home"


class MortgageType(str, Enum):
    """Types of mortgage arrangements."""

    FIXED_30 = "fixed_30"  # 30-year fixed rate
    FIXED_15 = "fixed_15"  # 15-year fixed rate
    ARM_5_1 = "arm_5_1"  # 5/1 adjustable rate mortgage
    PAID_OFF = "paid_off"  # No mortgage


class RealEstateAsset(BaseModel):
    """
    A real estate property asset for retirement planning.

    Models property value, mortgage details, expenses, and rental income
    to project net worth and cash flows during retirement.
    """

    # Basic info
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(..., description="Property name or address")
    property_type: PropertyType

    # Value fields
    current_value: float = Field(..., gt=0, description="Current market value")
    purchase_price: float = Field(..., gt=0, description="Original purchase price")
    purchase_date: date = Field(..., description="Date of purchase")
    appreciation_rate: float = Field(
        default=0.03, ge=0, le=0.20, description="Annual appreciation rate (default 3%)"
    )

    # Mortgage fields
    mortgage_type: MortgageType = Field(default=MortgageType.PAID_OFF)
    mortgage_balance: float = Field(
        default=0, ge=0, description="Remaining mortgage balance"
    )
    mortgage_rate: float = Field(
        default=0, ge=0, le=0.20, description="Annual mortgage interest rate"
    )
    mortgage_payment_monthly: float = Field(
        default=0, ge=0, description="Monthly mortgage payment (P&I)"
    )
    mortgage_payoff_date: Optional[date] = Field(
        default=None, description="Expected mortgage payoff date"
    )

    # Expense fields
    property_tax_annual: float = Field(
        default=0, ge=0, description="Annual property tax"
    )
    insurance_annual: float = Field(
        default=0, ge=0, description="Annual homeowner's insurance"
    )
    maintenance_annual: float = Field(
        default=0, ge=0, description="Annual maintenance/repair budget"
    )
    hoa_monthly: float = Field(default=0, ge=0, description="Monthly HOA fees")

    # Rental fields (primarily for RENTAL_PROPERTY)
    rental_income_monthly: float = Field(
        default=0, ge=0, description="Monthly rental income"
    )
    vacancy_rate: float = Field(
        default=0.05,
        ge=0,
        le=1.0,
        description="Expected vacancy rate (default 5%)",
    )
    property_manager_fee: float = Field(
        default=0,
        ge=0,
        le=1.0,
        description="Property management fee as percentage of rent",
    )

    # Sale planning
    planned_sale_age: Optional[int] = Field(
        default=None,
        ge=0,
        le=120,
        description="Age at which property will be sold",
    )
    sale_costs_percent: float = Field(
        default=0.08,
        ge=0,
        le=0.20,
        description="Sale transaction costs as percentage (default 8%)",
    )

    @computed_field
    @property
    def equity(self) -> float:
        """Calculate current equity (value minus mortgage balance)."""
        return self.current_value - self.mortgage_balance

    @computed_field
    @property
    def loan_to_value(self) -> float:
        """Calculate loan-to-value ratio."""
        if self.current_value <= 0:
            return 0.0
        return self.mortgage_balance / self.current_value

    @computed_field
    @property
    def net_rental_income_monthly(self) -> float:
        """
        Calculate net monthly rental income after vacancy and management fees.

        Net = Gross Rent * (1 - vacancy_rate) * (1 - manager_fee)
        """
        if self.rental_income_monthly <= 0:
            return 0.0

        effective_rent = self.rental_income_monthly * (1 - self.vacancy_rate)
        return effective_rent * (1 - self.property_manager_fee)

    @computed_field
    @property
    def net_rental_income_annual(self) -> float:
        """Calculate net annual rental income."""
        return self.net_rental_income_monthly * 12

    @computed_field
    @property
    def annual_carrying_cost(self) -> float:
        """
        Calculate total annual cost to carry the property.

        Includes: mortgage payments, taxes, insurance, maintenance, HOA
        """
        mortgage_annual = self.mortgage_payment_monthly * 12
        hoa_annual = self.hoa_monthly * 12
        return (
            mortgage_annual
            + self.property_tax_annual
            + self.insurance_annual
            + self.maintenance_annual
            + hoa_annual
        )

    @computed_field
    @property
    def annual_cash_flow(self) -> float:
        """
        Calculate net annual cash flow from the property.

        For rentals: rental income minus carrying costs
        For primary/vacation: negative carrying costs
        """
        return self.net_rental_income_annual - self.annual_carrying_cost

    @computed_field
    @property
    def cap_rate(self) -> float:
        """
        Calculate capitalization rate for investment analysis.

        Cap Rate = Net Operating Income / Current Value
        Only meaningful for rental properties.
        """
        if self.current_value <= 0 or self.property_type != PropertyType.RENTAL_PROPERTY:
            return 0.0

        noi = (
            self.net_rental_income_annual
            - self.property_tax_annual
            - self.insurance_annual
            - self.maintenance_annual
            - (self.hoa_monthly * 12)
        )
        return noi / self.current_value

    @computed_field
    @property
    def net_sale_proceeds(self) -> float:
        """Calculate net proceeds if property were sold today."""
        gross_proceeds = self.current_value
        sale_costs = gross_proceeds * self.sale_costs_percent
        return gross_proceeds - sale_costs - self.mortgage_balance

    @field_validator("mortgage_balance")
    @classmethod
    def validate_mortgage_balance(cls, v: float, info) -> float:
        """Validate mortgage balance doesn't exceed property value."""
        current_value = info.data.get("current_value")
        if current_value and v > current_value * 1.5:
            raise ValueError(
                f"Mortgage balance (${v:,.2f}) significantly exceeds property value "
                f"(${current_value:,.2f}). Please verify the values."
            )
        return v

    @model_validator(mode="after")
    def validate_mortgage_consistency(self) -> "RealEstateAsset":
        """Validate mortgage fields are consistent."""
        if self.mortgage_type == MortgageType.PAID_OFF:
            if self.mortgage_balance > 0:
                raise ValueError(
                    "Mortgage balance must be 0 when mortgage type is PAID_OFF"
                )
            if self.mortgage_payment_monthly > 0:
                raise ValueError(
                    "Mortgage payment must be 0 when mortgage type is PAID_OFF"
                )
        else:
            if self.mortgage_balance > 0 and self.mortgage_payment_monthly <= 0:
                raise ValueError(
                    "Mortgage payment required when there is an outstanding balance"
                )
        return self

    def project_value(self, years: int) -> float:
        """Project property value after given number of years."""
        return self.current_value * ((1 + self.appreciation_rate) ** years)

    def years_owned(self) -> float:
        """Calculate years since purchase."""
        delta = date.today() - self.purchase_date
        return delta.days / 365.25


class RealEstatePortfolio(BaseModel):
    """
    A collection of real estate assets for portfolio-level analysis.

    Provides aggregate metrics and filtering capabilities for retirement planning.
    """

    properties: list[RealEstateAsset] = Field(default_factory=list)

    @computed_field
    @property
    def total_value(self) -> float:
        """Calculate total market value of all properties."""
        return sum(p.current_value for p in self.properties)

    @computed_field
    @property
    def total_equity(self) -> float:
        """Calculate total equity across all properties."""
        return sum(p.equity for p in self.properties)

    @computed_field
    @property
    def total_mortgage_balance(self) -> float:
        """Calculate total outstanding mortgage balance."""
        return sum(p.mortgage_balance for p in self.properties)

    @computed_field
    @property
    def total_annual_cash_flow(self) -> float:
        """Calculate total annual cash flow from all properties."""
        return sum(p.annual_cash_flow for p in self.properties)

    @computed_field
    @property
    def total_annual_carrying_cost(self) -> float:
        """Calculate total annual carrying costs."""
        return sum(p.annual_carrying_cost for p in self.properties)

    @computed_field
    @property
    def total_net_rental_income(self) -> float:
        """Calculate total net rental income annually."""
        return sum(p.net_rental_income_annual for p in self.properties)

    @computed_field
    @property
    def property_count(self) -> int:
        """Return number of properties in portfolio."""
        return len(self.properties)

    @computed_field
    @property
    def portfolio_ltv(self) -> float:
        """Calculate weighted average loan-to-value ratio."""
        if self.total_value <= 0:
            return 0.0
        return self.total_mortgage_balance / self.total_value

    def add_property(self, prop: RealEstateAsset) -> None:
        """Add a property to the portfolio."""
        if any(p.id == prop.id for p in self.properties):
            raise ValueError(f"Property with id '{prop.id}' already exists in portfolio")
        self.properties.append(prop)

    def remove_property(self, property_id: str) -> Optional[RealEstateAsset]:
        """Remove a property from the portfolio by id."""
        for i, prop in enumerate(self.properties):
            if prop.id == property_id:
                return self.properties.pop(i)
        return None

    def get_property(self, property_id: str) -> Optional[RealEstateAsset]:
        """Get a property by id."""
        for prop in self.properties:
            if prop.id == property_id:
                return prop
        return None

    def get_by_type(self, property_type: PropertyType) -> list[RealEstateAsset]:
        """Get all properties of a specific type."""
        return [p for p in self.properties if p.property_type == property_type]

    def get_rental_properties(self) -> list[RealEstateAsset]:
        """Get all rental properties."""
        return self.get_by_type(PropertyType.RENTAL_PROPERTY)

    def get_properties_with_mortgage(self) -> list[RealEstateAsset]:
        """Get all properties with outstanding mortgages."""
        return [p for p in self.properties if p.mortgage_balance > 0]

    def get_properties_to_sell_by_age(self, age: int) -> list[RealEstateAsset]:
        """Get properties planned for sale at or before a given age."""
        return [
            p
            for p in self.properties
            if p.planned_sale_age is not None and p.planned_sale_age <= age
        ]

    def project_total_value(self, years: int) -> float:
        """Project total portfolio value after given years."""
        return sum(p.project_value(years) for p in self.properties)

    def summary(self) -> dict:
        """Generate a summary of the portfolio."""
        return {
            "property_count": self.property_count,
            "total_value": self.total_value,
            "total_equity": self.total_equity,
            "total_mortgage_balance": self.total_mortgage_balance,
            "portfolio_ltv": self.portfolio_ltv,
            "total_annual_cash_flow": self.total_annual_cash_flow,
            "total_net_rental_income": self.total_net_rental_income,
            "total_annual_carrying_cost": self.total_annual_carrying_cost,
            "primary_residences": len(self.get_by_type(PropertyType.PRIMARY_RESIDENCE)),
            "rental_properties": len(self.get_by_type(PropertyType.RENTAL_PROPERTY)),
            "vacation_homes": len(self.get_by_type(PropertyType.VACATION_HOME)),
        }
