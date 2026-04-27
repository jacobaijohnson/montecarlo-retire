"""Repository pattern for data access."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from retire.adapters.outbound.postgres.models import AccountORM, ScenarioORM, SimulationResultORM
from retire.models.account import Account, AccountType
from retire.models.debt import Debt
from retire.models.healthcare import HealthcareConfig
from retire.models.income import IncomeStream
from retire.models.person import Person
from retire.models.real_estate import RealEstateAsset
from retire.models.scenario import ReturnModel, Scenario, WithdrawalStrategy
from retire.models.simulation import SimulationResult


class ScenarioRepository:
    """Repository for scenario CRUD operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(
        self,
        *,
        user_id: str,
        limit: int = 100,
        offset: int = 0,
        search: str | None = None,
        sort_by: str = "updated_at",
        sort_order: str = "desc",
    ) -> list[ScenarioORM]:
        """
        Get all scenarios owned by *user_id* with pagination, filtering, and sorting.

        Args:
            user_id: Caller's user ID — only their scenarios are returned
            limit: Maximum number of scenarios to return (default 100)
            offset: Number of scenarios to skip (default 0)
            search: Optional case-insensitive search on scenario name
            sort_by: Field to sort by (name, created_at, updated_at)
            sort_order: Sort direction (asc or desc)

        Returns:
            List of scenarios owned by user_id matching the criteria
        """
        from sqlalchemy import func

        query = (
            select(ScenarioORM)
            .options(selectinload(ScenarioORM.accounts))
            .where(ScenarioORM.owner_id == user_id)
        )

        # Apply search filter if provided
        if search:
            query = query.where(func.lower(ScenarioORM.name).contains(search.lower()))

        # Apply sorting
        sort_column = getattr(ScenarioORM, sort_by, ScenarioORM.updated_at)
        if sort_order == "asc":
            query = query.order_by(sort_column.asc())
        else:
            query = query.order_by(sort_column.desc())

        # Apply pagination
        query = query.limit(limit).offset(offset)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_by_id(self, scenario_id: str, *, user_id: str) -> ScenarioORM | None:
        """Get a scenario by ID, scoped to the owning user."""
        result = await self.session.execute(
            select(ScenarioORM)
            .options(selectinload(ScenarioORM.accounts))
            .where(
                ScenarioORM.id == scenario_id,
                ScenarioORM.owner_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def create(self, scenario: Scenario, *, user_id: str) -> ScenarioORM:
        """Create a new scenario owned by *user_id*."""
        orm_obj = ScenarioORM(
            id=scenario.id or str(uuid.uuid4()),
            owner_id=user_id,
            name=scenario.name,
            description=scenario.description,
            primary_person=scenario.primary.model_dump(mode="json"),
            spouse_person=scenario.spouse.model_dump(mode="json") if scenario.spouse else None,
            return_model=scenario.return_model.value,
            expected_return=scenario.expected_return,
            return_std_dev=scenario.return_std_dev,
            inflation_rate=scenario.inflation_rate,
            withdrawal_strategy=scenario.withdrawal_strategy.value,
            withdrawal_rate=scenario.withdrawal_rate,
            # Decimal→float for ORM Float columns. TODO(P3.6-followup): Alembic Numeric migration.
            annual_expenses=float(scenario.annual_expenses),
            target_monthly_income=float(scenario.target_monthly_income) if scenario.target_monthly_income is not None else None,
            target_annual_income=float(scenario.target_annual_income) if scenario.target_annual_income is not None else None,
            filing_status=scenario.filing_status,
            include_state_tax=scenario.include_state_tax,
            roth_conversion_strategy=scenario.roth_conversion_strategy,
            roth_conversion_limit=float(scenario.roth_conversion_limit),
            roth_conversion_start_age=scenario.roth_conversion_start_age,
            roth_conversion_end_age=scenario.roth_conversion_end_age,
            income_streams=[s.model_dump(mode="json") for s in scenario.income_streams]
            if scenario.income_streams
            else None,
            real_estate=[r.model_dump(mode="json") for r in scenario.real_estate]
            if scenario.real_estate
            else None,
            debts=[d.model_dump(mode="json") for d in scenario.debts] if scenario.debts else None,
            healthcare_config=scenario.healthcare_config.model_dump(mode="json")
            if scenario.healthcare_config
            else None,
        )

        # Add accounts
        for account in scenario.accounts:
            account_orm = AccountORM(
                id=account.id or str(uuid.uuid4()),
                name=account.name,
                account_type=account.account_type.value,
                owner=account.owner,
                # Decimal→float: ORM Float column stores 64-bit float.
                # TODO(P3.6-followup): migrate to Numeric(18,2) via Alembic.
                balance=float(account.balance),
                cost_basis=float(account.cost_basis),
                annual_contribution=float(account.annual_contribution),
                contribution_start_age=account.contribution_start_age,
                contribution_end_age=account.contribution_end_age,
                employer_match_percent=account.employer_match_percent,
                employer_match_limit=float(account.employer_match_limit),
                expense_ratio=account.expense_ratio,
            )
            orm_obj.accounts.append(account_orm)
        self.session.add(orm_obj)
        await self.session.flush()
        return orm_obj

    async def update(self, scenario_id: str, scenario: Scenario, *, user_id: str) -> ScenarioORM | None:
        """
        Update an existing scenario using upsert pattern for accounts.

        Only updates the scenario when it is owned by *user_id*. Returns
        None (→ 404 at the API layer) when the ID exists but belongs to a
        different user, avoiding an existence-leaking 403.

        This uses an efficient upsert pattern instead of delete-then-insert:
        1. Identifies accounts to delete (existed before but not in new list)
        2. Identifies accounts to update (exist in both old and new)
        3. Identifies accounts to insert (new accounts not in existing)

        Benefits:
        - Preserves account IDs for unchanged accounts
        - Fewer database operations
        - More efficient for scenarios with many accounts
        """
        orm_obj = await self.get_by_id(scenario_id, user_id=user_id)
        if not orm_obj:
            return None

        # Update scenario fields
        orm_obj.name = scenario.name
        orm_obj.description = scenario.description
        orm_obj.primary_person = scenario.primary.model_dump(mode="json")
        orm_obj.spouse_person = scenario.spouse.model_dump(mode="json") if scenario.spouse else None
        orm_obj.return_model = scenario.return_model.value
        orm_obj.expected_return = scenario.expected_return
        orm_obj.return_std_dev = scenario.return_std_dev
        orm_obj.inflation_rate = scenario.inflation_rate
        orm_obj.withdrawal_strategy = scenario.withdrawal_strategy.value
        orm_obj.withdrawal_rate = scenario.withdrawal_rate
        # Decimal→float for ORM Float columns. TODO(P3.6-followup): Alembic Numeric migration.
        orm_obj.annual_expenses = float(scenario.annual_expenses)
        orm_obj.filing_status = scenario.filing_status
        orm_obj.include_state_tax = scenario.include_state_tax
        orm_obj.roth_conversion_strategy = scenario.roth_conversion_strategy
        orm_obj.roth_conversion_limit = float(scenario.roth_conversion_limit)
        orm_obj.roth_conversion_start_age = scenario.roth_conversion_start_age
        orm_obj.roth_conversion_end_age = scenario.roth_conversion_end_age
        orm_obj.income_streams = (
            [s.model_dump(mode="json") for s in scenario.income_streams]
            if scenario.income_streams
            else None
        )
        orm_obj.real_estate = (
            [r.model_dump(mode="json") for r in scenario.real_estate]
            if scenario.real_estate
            else None
        )
        orm_obj.debts = (
            [d.model_dump(mode="json") for d in scenario.debts] if scenario.debts else None
        )
        orm_obj.healthcare_config = (
            scenario.healthcare_config.model_dump(mode="json")
            if scenario.healthcare_config
            else None
        )
        orm_obj.updated_at = datetime.now(UTC)

        # Upsert pattern for accounts
        # Get existing account IDs
        existing_account_ids = {acc.id for acc in orm_obj.accounts}

        # Build map of incoming accounts by ID (accounts with IDs)
        incoming_accounts_by_id = {}
        new_accounts_without_id = []

        for account in scenario.accounts:
            if account.id:
                incoming_accounts_by_id[account.id] = account
            else:
                new_accounts_without_id.append(account)

        incoming_account_ids = set(incoming_accounts_by_id.keys())

        # 1. Delete accounts that existed but are no longer present
        accounts_to_delete = existing_account_ids - incoming_account_ids
        if accounts_to_delete:
            await self.session.execute(
                delete(AccountORM).where(AccountORM.id.in_(accounts_to_delete))
            )

        # 2. Update accounts that exist in both old and new
        accounts_to_update = existing_account_ids & incoming_account_ids
        for account_id in accounts_to_update:
            account = incoming_accounts_by_id[account_id]
            await self.session.execute(
                update(AccountORM)
                .where(AccountORM.id == account_id)
                .values(
                    name=account.name,
                    account_type=account.account_type.value,
                    owner=account.owner,
                    balance=float(account.balance),       # Decimal→float for ORM Float column
                    cost_basis=float(account.cost_basis),
                    annual_contribution=float(account.annual_contribution),
                    contribution_start_age=account.contribution_start_age,
                    contribution_end_age=account.contribution_end_age,
                    employer_match_percent=account.employer_match_percent,
                    employer_match_limit=float(account.employer_match_limit),
                    expense_ratio=account.expense_ratio,
                )
            )

        # 3. Insert new accounts (accounts with IDs that didn't exist, plus accounts without IDs)
        accounts_to_insert = incoming_account_ids - existing_account_ids
        for account_id in accounts_to_insert:
            account = incoming_accounts_by_id[account_id]
            account_orm = AccountORM(
                id=account_id,
                scenario_id=scenario_id,
                name=account.name,
                account_type=account.account_type.value,
                owner=account.owner,
                balance=float(account.balance),
                cost_basis=float(account.cost_basis),
                annual_contribution=float(account.annual_contribution),
                contribution_start_age=account.contribution_start_age,
                contribution_end_age=account.contribution_end_age,
                employer_match_percent=account.employer_match_percent,
                employer_match_limit=float(account.employer_match_limit),
                expense_ratio=account.expense_ratio,
            )
            self.session.add(account_orm)

        # Insert accounts that had no ID (completely new accounts)
        for account in new_accounts_without_id:
            account_orm = AccountORM(
                id=str(uuid.uuid4()),
                scenario_id=scenario_id,
                name=account.name,
                account_type=account.account_type.value,
                owner=account.owner,
                balance=float(account.balance),
                cost_basis=float(account.cost_basis),
                annual_contribution=float(account.annual_contribution),
                contribution_start_age=account.contribution_start_age,
                contribution_end_age=account.contribution_end_age,
                employer_match_percent=account.employer_match_percent,
                employer_match_limit=float(account.employer_match_limit),
                expense_ratio=account.expense_ratio,
            )
            self.session.add(account_orm)

        # Expire the cached accounts relationship so it gets reloaded
        self.session.expire(orm_obj, ["accounts"])

        await self.session.flush()
        return orm_obj

    async def delete(self, scenario_id: str, *, user_id: str) -> bool:
        """Delete a scenario owned by *user_id*. Returns False when not found or not owned."""
        orm_obj = await self.get_by_id(scenario_id, user_id=user_id)
        if not orm_obj:
            return False

        await self.session.delete(orm_obj)
        await self.session.flush()
        return True

    async def clone(self, scenario_id: str, new_name: str, *, user_id: str) -> ScenarioORM | None:
        """Clone a scenario with a new name, re-owning the copy to *user_id*."""
        original = await self.get_by_id(scenario_id, user_id=user_id)
        if not original:
            return None

        # Convert to Pydantic and back
        scenario = self.orm_to_pydantic(original)
        scenario.id = None
        scenario.name = new_name

        # Clear account IDs so new ones are generated
        for account in scenario.accounts:
            account.id = None

        return await self.create(scenario, user_id=user_id)

    def orm_to_pydantic(self, orm: ScenarioORM) -> Scenario:
        """Convert ORM model to Pydantic model."""
        primary = Person(**orm.primary_person)
        spouse = Person(**orm.spouse_person) if orm.spouse_person else None

        accounts = [
            Account(
                id=acc.id,
                name=acc.name,
                account_type=AccountType(acc.account_type),
                owner=acc.owner,
                balance=acc.balance,
                cost_basis=acc.cost_basis,
                annual_contribution=acc.annual_contribution,
                contribution_end_age=acc.contribution_end_age,
                contribution_start_age=getattr(acc, "contribution_start_age", None),
                employer_match_percent=acc.employer_match_percent,
                employer_match_limit=acc.employer_match_limit,
                expense_ratio=getattr(acc, "expense_ratio", 0.0),
            )
            for acc in orm.accounts
        ]

        # Defensive deserialization for JSON fields stored in DB
        try:
            income_streams = (
                [IncomeStream(**s) for s in orm.income_streams] if orm.income_streams else []
            )
        except (TypeError, ValueError) as e:
            import logging

            logging.getLogger(__name__).warning(f"Invalid income stream data: {e}")
            income_streams = []

        try:
            real_estate = [RealEstateAsset(**r) for r in orm.real_estate] if orm.real_estate else []
        except (TypeError, ValueError) as e:
            import logging

            logging.getLogger(__name__).warning(f"Invalid real estate data: {e}")
            real_estate = []

        try:
            debts = [Debt(**d) for d in orm.debts] if orm.debts else []
        except (TypeError, ValueError) as e:
            import logging

            logging.getLogger(__name__).warning(f"Invalid debt data: {e}")
            debts = []

        try:
            healthcare_config = (
                HealthcareConfig(**orm.healthcare_config) if orm.healthcare_config else None
            )
        except (TypeError, ValueError) as e:
            import logging

            logging.getLogger(__name__).warning(f"Invalid healthcare config data: {e}")
            healthcare_config = None

        return Scenario(
            id=orm.id,
            name=orm.name,
            description=orm.description,
            created_at=orm.created_at,
            updated_at=orm.updated_at,
            primary=primary,
            spouse=spouse,
            accounts=accounts,
            return_model=ReturnModel(orm.return_model),
            expected_return=orm.expected_return,
            return_std_dev=orm.return_std_dev,
            inflation_rate=orm.inflation_rate,
            withdrawal_strategy=WithdrawalStrategy(orm.withdrawal_strategy),
            withdrawal_rate=orm.withdrawal_rate,
            # ORM Float columns → field_validator(mode='before') coerces float→Decimal.
            annual_expenses=orm.annual_expenses,       # float→Decimal via validator
            target_monthly_income=orm.target_monthly_income,
            target_annual_income=orm.target_annual_income,
            filing_status=orm.filing_status,
            include_state_tax=orm.include_state_tax,
            roth_conversion_strategy=orm.roth_conversion_strategy,
            roth_conversion_limit=orm.roth_conversion_limit,  # float→Decimal via validator
            roth_conversion_start_age=orm.roth_conversion_start_age,
            roth_conversion_end_age=orm.roth_conversion_end_age,
            income_streams=income_streams,
            real_estate=real_estate,
            debts=debts,
            healthcare_config=healthcare_config,
        )


class SimulationResultRepository:
    """Repository for simulation result operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_latest(self, scenario_id: str) -> SimulationResultORM | None:
        """Get the most recent simulation result for a scenario."""
        result = await self.session.execute(
            select(SimulationResultORM)
            .where(SimulationResultORM.scenario_id == scenario_id)
            .order_by(SimulationResultORM.run_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_all_for_scenario(self, scenario_id: str) -> list[SimulationResultORM]:
        """Get all simulation results for a scenario."""
        result = await self.session.execute(
            select(SimulationResultORM)
            .where(SimulationResultORM.scenario_id == scenario_id)
            .order_by(SimulationResultORM.run_at.desc())
        )
        return list(result.scalars().all())

    async def save(
        self,
        scenario_id: str,
        result: SimulationResult,
    ) -> SimulationResultORM:
        """Save a simulation result."""
        orm_obj = SimulationResultORM(
            scenario_id=scenario_id,
            num_simulations=result.num_simulations,
            success_rate=result.success_rate,
            median_final_balance=result.median_final_balance,
            mean_final_balance=result.mean_final_balance,
            percentile_5_balance=result.percentile_5_balance,
            percentile_95_balance=result.percentile_95_balance,
            detailed_results={
                "years": result.years,
                "balance_p5": result.balance_p5,
                "balance_p10": result.balance_p10,
                "balance_p25": result.balance_p25,
                "balance_p50": result.balance_p50,
                "balance_p75": result.balance_p75,
                "balance_p90": result.balance_p90,
                "balance_p95": result.balance_p95,
                "withdrawal_p25": result.withdrawal_p25,
                "withdrawal_p50": result.withdrawal_p50,
                "withdrawal_p75": result.withdrawal_p75,
                "average_withdrawal": result.average_withdrawal,
                "average_tax_rate": result.average_effective_tax_rate,
            },
        )

        self.session.add(orm_obj)
        await (
            self.session.flush()
        )  # Use flush() like other repository methods for transaction consistency
        return orm_obj
