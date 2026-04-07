"""Checkpoint models for historical tracking and lock-in functionality."""

from datetime import date, datetime
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


class LifeEventType(str, Enum):
    """Types of significant life events that impact financial planning."""

    JOB_CHANGE = "job_change"
    MARRIAGE = "marriage"
    DIVORCE = "divorce"
    CHILD_BORN = "child_born"
    INHERITANCE = "inheritance"
    HOME_PURCHASE = "home_purchase"
    HOME_SALE = "home_sale"
    HEALTH_EVENT = "health_event"
    RETIREMENT_START = "retirement_start"
    OTHER = "other"


class LifeEvent(BaseModel):
    """A significant life event that may impact financial planning."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    date: date
    event_type: LifeEventType
    description: str = ""
    financial_impact: float = Field(
        default=0.0,
        description="Net financial impact (positive = gain, negative = cost)",
    )

    @field_validator("date")
    @classmethod
    def validate_date_not_future(cls, v: "date") -> "date":
        """Validate date is not in the future."""
        from datetime import date as date_type

        if v > date_type.today():
            raise ValueError(
                f"Life event date cannot be in the future. Received: {v}"
            )
        return v


class ProjectionSnapshot(BaseModel):
    """Snapshot of projection metrics at a point in time."""

    projected_success_rate: float = Field(ge=0, le=1)
    projected_balance_at_retirement: float = Field(ge=0)
    projected_annual_withdrawal: float = Field(default=0, ge=0)
    projected_final_balance_median: float = Field(default=0)


class AnnualCheckpoint(BaseModel):
    """Annual checkpoint capturing actual financial state vs projections."""

    id: str = Field(default_factory=lambda: str(uuid4()))
    scenario_id: str
    checkpoint_date: date
    year: int

    # Actual account balances: account_id -> balance
    actual_balances: dict[str, float] = Field(default_factory=dict)

    # Actual contributions during the year: account_id -> contribution
    actual_contributions: dict[str, float] = Field(default_factory=dict)

    # Actual withdrawals during the year
    actual_withdrawals: float = Field(default=0, ge=0)

    # Actual market return for the year
    actual_return: float = Field(
        default=0,
        description="Actual market return rate (e.g., 0.07 for 7%)",
    )

    # Actual inflation for the year
    actual_inflation: float = Field(
        default=0,
        description="Actual inflation rate (e.g., 0.03 for 3%)",
    )

    # Actual Social Security received
    actual_ss_received: float = Field(default=0, ge=0)

    # Life events during this year
    life_events: list[LifeEvent] = Field(default_factory=list)

    # Projection snapshot at checkpoint time
    projection_snapshot: Optional[ProjectionSnapshot] = None

    # Variance from previous projection
    variance_from_last_projection: float = Field(
        default=0,
        description="Difference between actual total balance and last projected balance",
    )

    # Notes and metadata
    notes: str = ""
    created_at: datetime = Field(default_factory=datetime.now)

    # Lock status - once locked, checkpoint cannot be edited
    is_locked: bool = False

    @property
    def total_actual_balance(self) -> float:
        """Sum of all actual account balances."""
        return sum(self.actual_balances.values())

    @property
    def total_actual_contributions(self) -> float:
        """Sum of all actual contributions."""
        return sum(self.actual_contributions.values())

    @field_validator("actual_balances", "actual_contributions")
    @classmethod
    def validate_non_negative_values(cls, v: dict[str, float]) -> dict[str, float]:
        """Validate all values in the dictionary are non-negative."""
        for key, value in v.items():
            if value < 0:
                raise ValueError(
                    f"Value for '{key}' must be non-negative. Received: {value}"
                )
        return v

    @field_validator("year")
    @classmethod
    def validate_year_reasonable(cls, v: int) -> int:
        """Validate year is within reasonable bounds."""
        current_year = date.today().year
        if v < 1900 or v > current_year:
            raise ValueError(
                f"Year must be between 1900 and {current_year}. Received: {v}"
            )
        return v

    @model_validator(mode="after")
    def validate_checkpoint_date_matches_year(self) -> "AnnualCheckpoint":
        """Validate checkpoint_date year matches the year field."""
        if self.checkpoint_date.year != self.year:
            raise ValueError(
                f"Checkpoint date year ({self.checkpoint_date.year}) must match "
                f"the year field ({self.year})"
            )
        return self


class ProjectionActualComparison(BaseModel):
    """Comparison between projected and actual values for a checkpoint."""

    checkpoint_id: str
    year: int
    checkpoint_date: date

    # Projected values
    projected_balance: float
    projected_success_rate: float

    # Actual values
    actual_balance: float
    actual_return: float
    actual_inflation: float

    # Variances
    balance_variance: float  # actual - projected
    balance_variance_pct: float  # (actual - projected) / projected
    return_variance: float  # actual return - expected return

    # Life events impact
    life_events_count: int
    life_events_financial_impact: float


class CheckpointManager:
    """Manager for creating and managing annual checkpoints."""

    def __init__(self) -> None:
        """Initialize the checkpoint manager."""
        self._checkpoints: dict[str, AnnualCheckpoint] = {}
        self._scenario_checkpoints: dict[str, list[str]] = {}

    def create_checkpoint(
        self,
        scenario_id: str,
        checkpoint_date: date,
        actual_balances: dict[str, float],
        actual_contributions: Optional[dict[str, float]] = None,
        actual_withdrawals: float = 0,
        actual_return: float = 0,
        actual_inflation: float = 0,
        actual_ss_received: float = 0,
        life_events: Optional[list[LifeEvent]] = None,
        projection_snapshot: Optional[ProjectionSnapshot] = None,
        notes: str = "",
    ) -> AnnualCheckpoint:
        """
        Create a new checkpoint for a scenario.

        Args:
            scenario_id: ID of the scenario this checkpoint belongs to
            checkpoint_date: Date of the checkpoint
            actual_balances: Dictionary of account_id -> balance
            actual_contributions: Dictionary of account_id -> contribution amount
            actual_withdrawals: Total withdrawals during the period
            actual_return: Actual market return rate
            actual_inflation: Actual inflation rate
            actual_ss_received: Actual Social Security received
            life_events: List of life events during the period
            projection_snapshot: Current projection metrics
            notes: Additional notes

        Returns:
            The created checkpoint
        """
        # Calculate variance from previous projection if we have history
        variance = 0.0
        previous_checkpoints = self.get_checkpoints_for_scenario(scenario_id)
        if previous_checkpoints:
            last_checkpoint = previous_checkpoints[-1]
            if last_checkpoint.projection_snapshot:
                projected_balance = last_checkpoint.projection_snapshot.projected_balance_at_retirement
                actual_balance = sum(actual_balances.values())
                variance = self.calculate_variance(actual_balance, projected_balance)

        checkpoint = AnnualCheckpoint(
            scenario_id=scenario_id,
            checkpoint_date=checkpoint_date,
            year=checkpoint_date.year,
            actual_balances=actual_balances,
            actual_contributions=actual_contributions or {},
            actual_withdrawals=actual_withdrawals,
            actual_return=actual_return,
            actual_inflation=actual_inflation,
            actual_ss_received=actual_ss_received,
            life_events=life_events or [],
            projection_snapshot=projection_snapshot,
            variance_from_last_projection=variance,
            notes=notes,
        )

        self._checkpoints[checkpoint.id] = checkpoint

        if scenario_id not in self._scenario_checkpoints:
            self._scenario_checkpoints[scenario_id] = []
        self._scenario_checkpoints[scenario_id].append(checkpoint.id)

        return checkpoint

    def lock_checkpoint(self, checkpoint_id: str) -> bool:
        """
        Lock a checkpoint to prevent further edits.

        Args:
            checkpoint_id: ID of the checkpoint to lock

        Returns:
            True if successfully locked, False if checkpoint not found
        """
        checkpoint = self._checkpoints.get(checkpoint_id)
        if checkpoint is None:
            return False

        if checkpoint.is_locked:
            return True

        # Create a new locked version (Pydantic models are immutable by default)
        locked_checkpoint = checkpoint.model_copy(update={"is_locked": True})
        self._checkpoints[checkpoint_id] = locked_checkpoint

        return True

    def get_checkpoint(self, checkpoint_id: str) -> Optional[AnnualCheckpoint]:
        """
        Get a checkpoint by ID.

        Args:
            checkpoint_id: ID of the checkpoint

        Returns:
            The checkpoint or None if not found
        """
        return self._checkpoints.get(checkpoint_id)

    def get_checkpoints_for_scenario(
        self, scenario_id: str
    ) -> list[AnnualCheckpoint]:
        """
        Get all checkpoints for a scenario, sorted by date.

        Args:
            scenario_id: ID of the scenario

        Returns:
            List of checkpoints sorted by checkpoint_date
        """
        checkpoint_ids = self._scenario_checkpoints.get(scenario_id, [])
        checkpoints = [
            self._checkpoints[cid]
            for cid in checkpoint_ids
            if cid in self._checkpoints
        ]
        return sorted(checkpoints, key=lambda c: c.checkpoint_date)

    def calculate_variance(
        self, actual_balance: float, projected_balance: float
    ) -> float:
        """
        Calculate the variance between actual and projected balance.

        Args:
            actual_balance: The actual total balance
            projected_balance: The projected balance from previous checkpoint

        Returns:
            The variance (actual - projected)
        """
        return actual_balance - projected_balance

    def get_projection_vs_actual_summary(
        self, scenario_id: str, expected_return: float = 0.07
    ) -> list[ProjectionActualComparison]:
        """
        Get a summary comparing projections vs actual for all checkpoints.

        Args:
            scenario_id: ID of the scenario
            expected_return: Expected return rate used in projections

        Returns:
            List of comparison objects for each checkpoint
        """
        checkpoints = self.get_checkpoints_for_scenario(scenario_id)
        comparisons: list[ProjectionActualComparison] = []

        for i, checkpoint in enumerate(checkpoints):
            # Get projected values from previous checkpoint's projection
            prev_snapshot = checkpoints[i - 1].projection_snapshot if i > 0 else None
            curr_snapshot = checkpoint.projection_snapshot

            if prev_snapshot is not None:
                projected_balance = prev_snapshot.projected_balance_at_retirement
                projected_success_rate = prev_snapshot.projected_success_rate
            elif curr_snapshot is not None:
                projected_balance = curr_snapshot.projected_balance_at_retirement
                projected_success_rate = curr_snapshot.projected_success_rate
            else:
                projected_balance = 0.0
                projected_success_rate = 0.0

            actual_balance = checkpoint.total_actual_balance

            # Calculate variances
            balance_variance = actual_balance - projected_balance
            balance_variance_pct = (
                balance_variance / projected_balance if projected_balance > 0 else 0
            )
            return_variance = checkpoint.actual_return - expected_return

            # Life events summary
            life_events_count = len(checkpoint.life_events)
            life_events_financial_impact = sum(
                event.financial_impact for event in checkpoint.life_events
            )

            comparison = ProjectionActualComparison(
                checkpoint_id=checkpoint.id,
                year=checkpoint.year,
                checkpoint_date=checkpoint.checkpoint_date,
                projected_balance=projected_balance,
                projected_success_rate=projected_success_rate,
                actual_balance=actual_balance,
                actual_return=checkpoint.actual_return,
                actual_inflation=checkpoint.actual_inflation,
                balance_variance=balance_variance,
                balance_variance_pct=balance_variance_pct,
                return_variance=return_variance,
                life_events_count=life_events_count,
                life_events_financial_impact=life_events_financial_impact,
            )
            comparisons.append(comparison)

        return comparisons

    def update_checkpoint(
        self, checkpoint_id: str, **updates: object
    ) -> Optional[AnnualCheckpoint]:
        """
        Update a checkpoint if it's not locked.

        Args:
            checkpoint_id: ID of the checkpoint to update
            **updates: Fields to update

        Returns:
            Updated checkpoint or None if locked/not found
        """
        checkpoint = self._checkpoints.get(checkpoint_id)
        if checkpoint is None:
            return None

        if checkpoint.is_locked:
            raise ValueError(
                f"Cannot update locked checkpoint {checkpoint_id}. "
                "Locked checkpoints are immutable for historical integrity."
            )

        # Prevent unlocking through update
        if "is_locked" in updates and updates["is_locked"] is False:
            raise ValueError("Cannot unlock a checkpoint through update.")

        updated_checkpoint = checkpoint.model_copy(update=updates)
        self._checkpoints[checkpoint_id] = updated_checkpoint

        return updated_checkpoint

    def delete_checkpoint(self, checkpoint_id: str) -> bool:
        """
        Delete a checkpoint if it's not locked.

        Args:
            checkpoint_id: ID of the checkpoint to delete

        Returns:
            True if deleted, False if not found or locked
        """
        checkpoint = self._checkpoints.get(checkpoint_id)
        if checkpoint is None:
            return False

        if checkpoint.is_locked:
            raise ValueError(
                f"Cannot delete locked checkpoint {checkpoint_id}. "
                "Locked checkpoints cannot be removed for historical integrity."
            )

        # Remove from scenario index
        scenario_id = checkpoint.scenario_id
        if scenario_id in self._scenario_checkpoints:
            self._scenario_checkpoints[scenario_id] = [
                cid
                for cid in self._scenario_checkpoints[scenario_id]
                if cid != checkpoint_id
            ]

        del self._checkpoints[checkpoint_id]
        return True

    def get_checkpoint_years(self, scenario_id: str) -> list[int]:
        """
        Get list of years that have checkpoints for a scenario.

        Args:
            scenario_id: ID of the scenario

        Returns:
            Sorted list of years with checkpoints
        """
        checkpoints = self.get_checkpoints_for_scenario(scenario_id)
        return sorted(set(c.year for c in checkpoints))

    def get_latest_checkpoint(
        self, scenario_id: str
    ) -> Optional[AnnualCheckpoint]:
        """
        Get the most recent checkpoint for a scenario.

        Args:
            scenario_id: ID of the scenario

        Returns:
            The latest checkpoint or None if no checkpoints exist
        """
        checkpoints = self.get_checkpoints_for_scenario(scenario_id)
        return checkpoints[-1] if checkpoints else None
