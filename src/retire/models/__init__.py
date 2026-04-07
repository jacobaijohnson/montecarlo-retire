"""Pydantic models package."""

from retire.models.person import Person
from retire.models.account import Account, AccountType, TaxTreatment
from retire.models.scenario import Scenario, WithdrawalStrategy, ReturnModel, FilingStatus
from retire.models.simulation import SimulationResult, YearlySnapshot
from retire.models.income import IncomeStream, IncomeType, COLAType, IncomeTaxTreatment, PensionDetails, IncomeProjector
from retire.models.real_estate import RealEstateAsset, PropertyType, RealEstatePortfolio
from retire.models.debt import Debt, DebtType, PayoffStrategy, DebtPayoffOptimizer
from retire.models.healthcare import HealthcareConfig, HealthcareCostEngine, IRMAACalculator

__all__ = [
    "Person",
    "Account",
    "AccountType",
    "TaxTreatment",
    "Scenario",
    "WithdrawalStrategy",
    "ReturnModel",
    "FilingStatus",
    "SimulationResult",
    "YearlySnapshot",
    "IncomeStream",
    "IncomeType",
    "COLAType",
    "IncomeTaxTreatment",
    "PensionDetails",
    "IncomeProjector",
    "RealEstateAsset",
    "PropertyType",
    "RealEstatePortfolio",
    "Debt",
    "DebtType",
    "PayoffStrategy",
    "DebtPayoffOptimizer",
    "HealthcareConfig",
    "HealthcareCostEngine",
    "IRMAACalculator",
]
