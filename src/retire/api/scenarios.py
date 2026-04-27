"""Scenario CRUD API endpoints."""

from datetime import UTC, date, datetime
from enum import Enum
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from retire.auth.dependencies import require_auth
from retire.auth.models import User
from retire.adapters.outbound.postgres.engine import get_db
from retire.adapters.outbound.postgres.repository import ScenarioRepository
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import ReturnModel, Scenario, WithdrawalStrategy

router = APIRouter(
    prefix="",
    tags=["Scenarios"],
    responses={
        404: {"description": "Scenario not found"},
        422: {"description": "Validation error"},
    },
)


def validate_scenario_id(scenario_id: str) -> str:
    """
    Validate that scenario_id is a valid UUID format.

    Prevents injection attacks and ensures consistent ID format.

    Args:
        scenario_id: The ID to validate

    Returns:
        The validated ID (unchanged if valid)

    Raises:
        HTTPException: If the ID format is invalid
    """
    try:
        # Attempt to parse as UUID - this validates format
        UUID(scenario_id)
        return scenario_id
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid scenario ID format: '{scenario_id}'. Must be a valid UUID.",
        )


# Validation error handler
def format_validation_errors(exc: ValidationError) -> dict:
    """Format Pydantic validation errors into user-friendly messages."""
    errors = []
    for error in exc.errors():
        field_path = " -> ".join(str(loc) for loc in error["loc"])
        message = error["msg"]

        # Extract the error value if present in the context
        error_dict = {
            "field": field_path,
            "message": message,
            "type": error["type"],
        }

        # Add input value if available (convert to string for serialization)
        if "input" in error:
            try:
                import json as _json

                _json.dumps(error["input"])
                error_dict["input"] = error["input"]
            except (TypeError, ValueError):
                error_dict["input"] = str(error["input"])

        errors.append(error_dict)

    return {
        "detail": "Validation failed",
        "errors": errors,
    }


# Request/Response models
class PersonCreate(BaseModel):
    """Person creation request."""

    name: str
    birth_date: date
    retirement_age: int = 65
    life_expectancy: int = 95
    ss_claiming_age: int = 67
    estimated_ss_benefit: float | None = None
    state_of_residence: str = "CA"


class AccountCreate(BaseModel):
    """Account creation request."""

    name: str
    account_type: AccountType
    owner: str = "primary"
    balance: float
    cost_basis: float = 0
    annual_contribution: float = 0
    contribution_start_age: int | None = None
    contribution_end_age: int | None = None
    employer_match_percent: float = 0
    employer_match_limit: float = 0
    expense_ratio: float = Field(default=0.001, ge=0.0, le=0.05)


class ScenarioCreate(BaseModel):
    """Scenario creation request."""

    name: str
    description: str = ""
    primary: PersonCreate
    spouse: PersonCreate | None = None
    accounts: list[AccountCreate] = Field(default_factory=list)
    return_model: ReturnModel = ReturnModel.MONTE_CARLO
    expected_return: float = 0.07
    return_std_dev: float = 0.15
    inflation_rate: float = 0.03
    withdrawal_strategy: WithdrawalStrategy = WithdrawalStrategy.FIXED_PERCENTAGE
    withdrawal_rate: float = 0.04
    annual_expenses: float = 80000
    target_monthly_income: float | None = None
    target_annual_income: float | None = None
    filing_status: str = "married_filing_jointly"
    include_state_tax: bool = True
    roth_conversion_strategy: bool = False
    roth_conversion_limit: float = 50000


class ScenarioResponse(BaseModel):
    """Scenario response with standardized datetime fields."""

    id: str
    name: str
    description: str
    created_at: datetime
    updated_at: datetime
    total_balance: float
    success_rate: float | None = None

    model_config = ConfigDict(from_attributes=True)


class ScenarioDetailResponse(BaseModel):
    """Detailed scenario response."""

    id: str
    name: str
    description: str
    primary: dict
    spouse: dict | None
    accounts: list[dict]
    return_model: str
    expected_return: float
    return_std_dev: float
    inflation_rate: float
    withdrawal_strategy: str
    withdrawal_rate: float
    annual_expenses: float
    filing_status: str
    include_state_tax: bool
    roth_conversion_strategy: bool
    roth_conversion_limit: float


class SortOrder(str, Enum):
    """Sort order options."""

    asc = "asc"
    desc = "desc"


class SortField(str, Enum):
    """Sortable fields for scenarios."""

    name = "name"
    created_at = "created_at"
    updated_at = "updated_at"
    total_balance = "total_balance"


@router.get("/", response_model=list[ScenarioResponse])
async def list_scenarios(
    user: User = Depends(require_auth()),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=100, ge=1, le=1000, description="Maximum scenarios to return"),
    offset: int = Query(default=0, ge=0, description="Number of scenarios to skip"),
    search: str | None = Query(
        default=None,
        min_length=1,
        max_length=100,
        description="Search by scenario name (case-insensitive)",
    ),
    sort_by: SortField = Query(default=SortField.updated_at, description="Field to sort by"),
    sort_order: SortOrder = Query(
        default=SortOrder.desc, description="Sort direction (asc or desc)"
    ),
):
    """
    List all scenarios with pagination, filtering, and sorting.

    **Pagination:**
    - `limit`: Maximum number of scenarios to return (1-1000, default 100)
    - `offset`: Number of scenarios to skip (default 0)

    **Filtering:**
    - `search`: Filter scenarios by name (case-insensitive partial match)

    **Sorting:**
    - `sort_by`: Field to sort by (name, created_at, updated_at, total_balance)
    - `sort_order`: Sort direction (asc or desc, default desc)

    **Examples:**
    - Get first 10 scenarios: `?limit=10`
    - Search by name: `?search=retirement`
    - Sort by name ascending: `?sort_by=name&sort_order=asc`
    - Combine options: `?search=401k&sort_by=total_balance&sort_order=desc&limit=20`
    """
    repo = ScenarioRepository(db)
    scenarios = await repo.get_all(
        user_id=user.id,
        limit=limit,
        offset=offset,
        search=search,
        sort_by=sort_by.value,
        sort_order=sort_order.value,
    )

    return [
        ScenarioResponse(
            id=s.id,
            name=s.name,
            description=s.description,
            created_at=s.created_at,
            updated_at=s.updated_at,
            total_balance=sum(a.balance for a in s.accounts),
        )
        for s in scenarios
    ]


@router.get("/{scenario_id}", response_model=ScenarioDetailResponse)
async def get_scenario(
    scenario_id: str = Path(..., description="Scenario UUID"),
    user: User = Depends(require_auth()),
    db: AsyncSession = Depends(get_db),
):
    """Get a specific scenario."""
    # Validate UUID format
    validate_scenario_id(scenario_id)

    repo = ScenarioRepository(db)
    scenario = await repo.get_by_id(scenario_id, user_id=user.id)

    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    return ScenarioDetailResponse(
        id=scenario.id,
        name=scenario.name,
        description=scenario.description,
        primary=scenario.primary_person,
        spouse=scenario.spouse_person,
        accounts=[
            {
                "id": a.id,
                "name": a.name,
                "account_type": a.account_type,
                "owner": a.owner,
                "balance": a.balance,
                "cost_basis": a.cost_basis,
                "annual_contribution": a.annual_contribution,
                "contribution_start_age": a.contribution_start_age,
                "contribution_end_age": a.contribution_end_age,
                "employer_match_percent": a.employer_match_percent,
                "employer_match_limit": a.employer_match_limit,
            }
            for a in scenario.accounts
        ],
        return_model=scenario.return_model,
        expected_return=scenario.expected_return,
        return_std_dev=scenario.return_std_dev,
        inflation_rate=scenario.inflation_rate,
        withdrawal_strategy=scenario.withdrawal_strategy,
        withdrawal_rate=scenario.withdrawal_rate,
        annual_expenses=scenario.annual_expenses,
        filing_status=scenario.filing_status,
        include_state_tax=scenario.include_state_tax,
        roth_conversion_strategy=scenario.roth_conversion_strategy,
        roth_conversion_limit=scenario.roth_conversion_limit,
    )


@router.post("/", response_model=ScenarioResponse)
async def create_scenario(
    data: ScenarioCreate,
    user: User = Depends(require_auth()),
    db: AsyncSession = Depends(get_db),
):
    """Create a new scenario."""
    try:
        # Convert to domain models
        primary = Person(
            name=data.primary.name,
            birth_date=data.primary.birth_date,
            retirement_age=data.primary.retirement_age,
            life_expectancy=data.primary.life_expectancy,
            ss_claiming_age=data.primary.ss_claiming_age,
            estimated_ss_benefit=data.primary.estimated_ss_benefit,
            state_of_residence=data.primary.state_of_residence,
        )

        spouse = None
        if data.spouse:
            spouse = Person(
                name=data.spouse.name,
                birth_date=data.spouse.birth_date,
                retirement_age=data.spouse.retirement_age,
                life_expectancy=data.spouse.life_expectancy,
                ss_claiming_age=data.spouse.ss_claiming_age,
                estimated_ss_benefit=data.spouse.estimated_ss_benefit,
                state_of_residence=data.spouse.state_of_residence,
            )

        accounts = [
            Account(
                name=a.name,
                account_type=a.account_type,
                owner=a.owner,
                balance=a.balance,
                cost_basis=a.cost_basis,
                annual_contribution=a.annual_contribution,
                contribution_start_age=a.contribution_start_age,
                contribution_end_age=a.contribution_end_age,
                employer_match_percent=a.employer_match_percent,
                employer_match_limit=a.employer_match_limit,
            )
            for a in data.accounts
        ]

        scenario = Scenario(
            name=data.name,
            description=data.description,
            primary=primary,
            spouse=spouse,
            accounts=accounts,
            return_model=data.return_model,
            expected_return=data.expected_return,
            return_std_dev=data.return_std_dev,
            inflation_rate=data.inflation_rate,
            withdrawal_strategy=data.withdrawal_strategy,
            withdrawal_rate=data.withdrawal_rate,
            annual_expenses=data.annual_expenses,
            target_monthly_income=data.target_monthly_income,
            target_annual_income=data.target_annual_income,
            filing_status=data.filing_status,
            include_state_tax=data.include_state_tax,
            roth_conversion_strategy=data.roth_conversion_strategy,
            roth_conversion_limit=data.roth_conversion_limit,
        )

        repo = ScenarioRepository(db)
        created = await repo.create(scenario, user_id=user.id)

        # Use the input accounts for total_balance to avoid lazy loading issues
        total_balance = sum(a.balance for a in accounts)

        return ScenarioResponse(
            id=created.id,
            name=created.name,
            description=created.description,
            created_at=created.created_at,
            updated_at=created.updated_at,
            total_balance=total_balance,
        )

    except ValidationError as e:
        # Return 422 with formatted validation errors
        error_response = format_validation_errors(e)
        return JSONResponse(
            status_code=422,
            content=error_response,
        )


@router.put("/{scenario_id}", response_model=ScenarioResponse)
async def update_scenario(
    scenario_id: str,
    data: ScenarioCreate,
    user: User = Depends(require_auth()),
    db: AsyncSession = Depends(get_db),
):
    """Update an existing scenario."""
    repo = ScenarioRepository(db)

    # Check exists — returns None for non-existent OR mismatched owner (→ 404, no existence leak)
    existing = await repo.get_by_id(scenario_id, user_id=user.id)
    if not existing:
        raise HTTPException(status_code=404, detail="Scenario not found")

    try:
        # Convert and update
        primary = Person(
            name=data.primary.name,
            birth_date=data.primary.birth_date,
            retirement_age=data.primary.retirement_age,
            life_expectancy=data.primary.life_expectancy,
            ss_claiming_age=data.primary.ss_claiming_age,
            estimated_ss_benefit=data.primary.estimated_ss_benefit,
            state_of_residence=data.primary.state_of_residence,
        )

        spouse = None
        if data.spouse:
            spouse = Person(
                name=data.spouse.name,
                birth_date=data.spouse.birth_date,
                retirement_age=data.spouse.retirement_age,
                life_expectancy=data.spouse.life_expectancy,
                ss_claiming_age=data.spouse.ss_claiming_age,
                estimated_ss_benefit=data.spouse.estimated_ss_benefit,
                state_of_residence=data.spouse.state_of_residence,
            )

        accounts = [
            Account(
                name=a.name,
                account_type=a.account_type,
                owner=a.owner,
                balance=a.balance,
                cost_basis=a.cost_basis,
                annual_contribution=a.annual_contribution,
                contribution_start_age=a.contribution_start_age,
                contribution_end_age=a.contribution_end_age,
                employer_match_percent=a.employer_match_percent,
                employer_match_limit=a.employer_match_limit,
            )
            for a in data.accounts
        ]

        scenario = Scenario(
            id=scenario_id,
            name=data.name,
            description=data.description,
            primary=primary,
            spouse=spouse,
            accounts=accounts,
            return_model=data.return_model,
            expected_return=data.expected_return,
            return_std_dev=data.return_std_dev,
            inflation_rate=data.inflation_rate,
            withdrawal_strategy=data.withdrawal_strategy,
            withdrawal_rate=data.withdrawal_rate,
            annual_expenses=data.annual_expenses,
            target_monthly_income=data.target_monthly_income,
            target_annual_income=data.target_annual_income,
            filing_status=data.filing_status,
            include_state_tax=data.include_state_tax,
            roth_conversion_strategy=data.roth_conversion_strategy,
            roth_conversion_limit=data.roth_conversion_limit,
        )

        updated = await repo.update(scenario_id, scenario, user_id=user.id)

        # Use the input accounts for total_balance to avoid lazy loading issues
        total_balance = sum(a.balance for a in accounts)

        return ScenarioResponse(
            id=updated.id,
            name=updated.name,
            description=updated.description,
            created_at=updated.created_at,
            updated_at=updated.updated_at,
            total_balance=total_balance,
        )

    except ValidationError as e:
        # Return 422 with formatted validation errors
        error_response = format_validation_errors(e)
        return JSONResponse(
            status_code=422,
            content=error_response,
        )


@router.delete("/{scenario_id}")
async def delete_scenario(
    scenario_id: str,
    user: User = Depends(require_auth()),
    db: AsyncSession = Depends(get_db),
):
    """Delete a scenario."""
    repo = ScenarioRepository(db)
    deleted = await repo.delete(scenario_id, user_id=user.id)

    if not deleted:
        raise HTTPException(status_code=404, detail="Scenario not found")

    return {"status": "deleted"}


class CloneRequest(BaseModel):
    """Clone scenario request."""

    new_name: str = Field(
        ..., min_length=1, max_length=255, description="Name for the cloned scenario"
    )


@router.post("/{scenario_id}/clone", response_model=ScenarioResponse)
async def clone_scenario(
    scenario_id: str,
    clone_data: CloneRequest,
    user: User = Depends(require_auth()),
    db: AsyncSession = Depends(get_db),
):
    """
    Clone a scenario with a new name.

    Creates a complete copy of the scenario including all accounts and settings.
    """
    repo = ScenarioRepository(db)
    cloned = await repo.clone(scenario_id, clone_data.new_name, user_id=user.id)

    if not cloned:
        raise HTTPException(status_code=404, detail="Scenario not found")

    return ScenarioResponse(
        id=cloned.id,
        name=cloned.name,
        description=cloned.description,
        created_at=cloned.created_at,
        updated_at=cloned.updated_at,
        total_balance=sum(a.balance for a in cloned.accounts),
    )


class QuickUpdateRequest(BaseModel):
    """Quick update request for What-If optimizer."""

    retirement_age: int | None = None
    withdrawal_rate: float | None = None
    expected_return: float | None = None


@router.patch("/{scenario_id}/quick-update")
async def quick_update_scenario(
    scenario_id: str,
    data: QuickUpdateRequest,
    user: User = Depends(require_auth()),
    db: AsyncSession = Depends(get_db),
):
    """
    Quick update specific scenario fields from What-If optimizer.

    Performs validation after updates to ensure data integrity.
    """
    repo = ScenarioRepository(db)
    scenario_orm = await repo.get_by_id(scenario_id, user_id=user.id)

    if not scenario_orm:
        raise HTTPException(status_code=404, detail="Scenario not found")

    # Update only the fields that were provided
    if data.retirement_age is not None:
        # Update retirement age in the primary_person JSON
        primary_data = scenario_orm.primary_person.copy()
        primary_data["retirement_age"] = data.retirement_age
        scenario_orm.primary_person = primary_data

    if data.withdrawal_rate is not None:
        scenario_orm.withdrawal_rate = data.withdrawal_rate

    if data.expected_return is not None:
        scenario_orm.expected_return = data.expected_return

    scenario_orm.updated_at = datetime.now(UTC)

    # Re-validate the full scenario after updates to ensure cross-field
    # validators are applied (e.g., retirement_age > current_age)
    try:
        # Convert to Pydantic model for full validation
        scenario_pydantic = repo.orm_to_pydantic(scenario_orm)
        # This will trigger all validators including cross-field ones
        Scenario.model_validate(scenario_pydantic.model_dump())
    except ValidationError as e:
        error_response = format_validation_errors(e)
        return JSONResponse(
            status_code=422,
            content=error_response,
        )

    await db.flush()

    return {"status": "updated", "scenario_id": scenario_id}
