"""Behavioral tests for retire.models.checkpoint.

Refs: Backend review §Coverage gaps; Plan Phase 8.2d
"""

from datetime import date
from uuid import UUID

import pytest

from retire.models.checkpoint import (
    AnnualCheckpoint,
    CheckpointManager,
    LifeEvent,
    LifeEventType,
    ProjectionSnapshot,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_checkpoint(**kwargs) -> AnnualCheckpoint:
    defaults = dict(
        scenario_id="sc-001",
        checkpoint_date=date(2024, 12, 31),
        year=2024,
        actual_balances={"401k": 150_000.0, "ira": 50_000.0},
    )
    defaults.update(kwargs)
    return AnnualCheckpoint(**defaults)


# ---------------------------------------------------------------------------
# Construction — valid input
# ---------------------------------------------------------------------------


class TestAnnualCheckpointConstruction:
    def test_valid_construction_succeeds(self):
        cp = _make_checkpoint()
        assert cp.scenario_id == "sc-001"
        assert cp.year == 2024
        assert cp.total_actual_balance == 200_000.0

    def test_id_is_generated_as_uuid_string(self):
        cp = _make_checkpoint()
        # Must not raise
        UUID(cp.id)

    def test_default_fields_are_sensible(self):
        cp = _make_checkpoint()
        assert cp.actual_withdrawals == 0
        assert cp.is_locked is False
        assert cp.notes == ""
        assert cp.projection_snapshot is None


# ---------------------------------------------------------------------------
# Validation — invalid input
# ---------------------------------------------------------------------------


class TestAnnualCheckpointValidation:
    def test_year_too_old_rejected(self):
        with pytest.raises(ValueError, match="1900"):
            _make_checkpoint(
                checkpoint_date=date(1800, 1, 1),
                year=1800,
            )

    def test_year_in_future_rejected(self):
        future_year = date.today().year + 1
        with pytest.raises(ValueError):
            _make_checkpoint(
                checkpoint_date=date(future_year, 1, 1),
                year=future_year,
            )

    def test_checkpoint_date_year_mismatch_rejected(self):
        with pytest.raises(ValueError, match="must match"):
            AnnualCheckpoint(
                scenario_id="sc-x",
                checkpoint_date=date(2023, 6, 1),  # year 2023
                year=2024,  # mismatch
            )

    def test_negative_actual_balance_rejected(self):
        with pytest.raises(ValueError, match="non-negative"):
            _make_checkpoint(actual_balances={"401k": -1000.0})

    def test_negative_contribution_rejected(self):
        with pytest.raises(ValueError, match="non-negative"):
            _make_checkpoint(actual_contributions={"401k": -500.0})

    def test_negative_withdrawals_rejected(self):
        with pytest.raises(ValueError):
            _make_checkpoint(actual_withdrawals=-1.0)


# ---------------------------------------------------------------------------
# Computed properties
# ---------------------------------------------------------------------------


class TestComputedProperties:
    def test_total_actual_balance_sums_correctly(self):
        cp = _make_checkpoint(
            actual_balances={"a": 10_000.0, "b": 20_000.0, "c": 5_000.0}
        )
        assert cp.total_actual_balance == 35_000.0

    def test_total_actual_contributions_sums_correctly(self):
        cp = _make_checkpoint(actual_contributions={"401k": 6_000.0, "ira": 1_000.0})
        assert cp.total_actual_contributions == 7_000.0

    def test_empty_balances_gives_zero_total(self):
        cp = _make_checkpoint(actual_balances={})
        assert cp.total_actual_balance == 0.0


# ---------------------------------------------------------------------------
# Backend §Medium — naive datetime issue
# ---------------------------------------------------------------------------


@pytest.mark.xfail(
    reason="Backend §Medium: created_at uses datetime.now() which is timezone-naive; "
    "post-fix should use datetime.now(timezone.utc)",
    strict=True,
)
def test_naive_datetime_rejected_or_coerced_to_aware():
    """AnnualCheckpoint.created_at should be timezone-aware."""
    cp = _make_checkpoint()
    assert cp.created_at.tzinfo is not None, (
        "created_at must be tz-aware (datetime.now(timezone.utc)), "
        "not naive (datetime.now())"
    )


# ---------------------------------------------------------------------------
# CheckpointManager
# ---------------------------------------------------------------------------


class TestCheckpointManager:
    def _manager_with_one_checkpoint(
        self,
    ) -> tuple[CheckpointManager, AnnualCheckpoint]:
        mgr = CheckpointManager()
        cp = mgr.create_checkpoint(
            scenario_id="sc-1",
            checkpoint_date=date(2024, 12, 31),
            actual_balances={"401k": 200_000.0},
        )
        return mgr, cp

    def test_create_checkpoint_returns_annual_checkpoint(self):
        mgr, cp = self._manager_with_one_checkpoint()
        assert isinstance(cp, AnnualCheckpoint)
        assert cp.scenario_id == "sc-1"

    def test_get_checkpoint_by_id(self):
        mgr, cp = self._manager_with_one_checkpoint()
        fetched = mgr.get_checkpoint(cp.id)
        assert fetched is not None
        assert fetched.id == cp.id

    def test_get_unknown_checkpoint_returns_none(self):
        mgr = CheckpointManager()
        assert mgr.get_checkpoint("nonexistent-id") is None

    def test_lock_checkpoint_prevents_update(self):
        mgr, cp = self._manager_with_one_checkpoint()
        mgr.lock_checkpoint(cp.id)
        with pytest.raises(ValueError, match="locked"):
            mgr.update_checkpoint(cp.id, notes="new note")

    def test_lock_checkpoint_prevents_delete(self):
        mgr, cp = self._manager_with_one_checkpoint()
        mgr.lock_checkpoint(cp.id)
        with pytest.raises(ValueError, match="locked"):
            mgr.delete_checkpoint(cp.id)

    def test_delete_unlocked_checkpoint(self):
        mgr, cp = self._manager_with_one_checkpoint()
        result = mgr.delete_checkpoint(cp.id)
        assert result is True
        assert mgr.get_checkpoint(cp.id) is None

    def test_get_latest_checkpoint_returns_newest(self):
        mgr = CheckpointManager()
        mgr.create_checkpoint("sc-x", date(2022, 12, 31), {"a": 100.0})
        mgr.create_checkpoint("sc-x", date(2024, 12, 31), {"a": 200.0})
        mgr.create_checkpoint("sc-x", date(2023, 12, 31), {"a": 150.0})
        latest = mgr.get_latest_checkpoint("sc-x")
        assert latest is not None
        assert latest.checkpoint_date == date(2024, 12, 31)

    def test_checkpoint_years_sorted(self):
        mgr = CheckpointManager()
        for y in [2022, 2024, 2023]:
            mgr.create_checkpoint("sc-x", date(y, 12, 31), {"a": float(y)})
        years = mgr.get_checkpoint_years("sc-x")
        assert years == [2022, 2023, 2024]


# ---------------------------------------------------------------------------
# LifeEvent
# ---------------------------------------------------------------------------


class TestLifeEvent:
    def test_valid_life_event(self):
        evt = LifeEvent(
            date=date.today(),
            event_type=LifeEventType.JOB_CHANGE,
            description="New job",
            financial_impact=5000.0,
        )
        assert evt.event_type == LifeEventType.JOB_CHANGE

    def test_future_date_rejected(self):
        from datetime import timedelta

        future = date.today() + timedelta(days=30)
        with pytest.raises(ValueError, match="future"):
            LifeEvent(date=future, event_type=LifeEventType.OTHER)


# ---------------------------------------------------------------------------
# Serialisation round-trip
# ---------------------------------------------------------------------------


def test_serialization_round_trip():
    cp = _make_checkpoint(
        projection_snapshot=ProjectionSnapshot(
            projected_success_rate=0.85,
            projected_balance_at_retirement=1_000_000.0,
        )
    )
    data = cp.model_dump(mode="json")
    restored = AnnualCheckpoint.model_validate(data)
    assert restored.year == cp.year
    assert restored.total_actual_balance == cp.total_actual_balance
    assert restored.projection_snapshot is not None
    assert restored.projection_snapshot.projected_success_rate == pytest.approx(0.85)
