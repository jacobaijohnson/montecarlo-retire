"""Behavioral tests for src/retire/db/versioning.py — Phase 8.2c coverage fill.

Refs: Backend review §Coverage gaps; Plan Phase 8.2c
"""

from __future__ import annotations

import json
import os
import stat
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest

from retire.adapters.outbound.postgres.versioning import ScenarioVersionManager


@pytest.fixture
def tmp_mgr(tmp_path):
    """ScenarioVersionManager backed by a fresh temp directory."""
    return ScenarioVersionManager(backup_dir=tmp_path)


# ─────────────────────────────────────────────────────────────────────────────
# File-existence and JSON validity
# ─────────────────────────────────────────────────────────────────────────────


def test_save_scenario_snapshot_creates_file(tmp_mgr, tmp_path):
    """save_version() must write at least one valid JSON file under the scenario dir."""
    data = {"name": "Retirement Scenario", "balance": 500_000}
    tmp_mgr.save_version("my-scenario", data)

    scenario_dir = tmp_path / "my-scenario"
    assert scenario_dir.exists(), "Scenario directory was not created"

    files = list(scenario_dir.glob("v_*.json"))
    assert len(files) == 1, f"Expected 1 version file, found {len(files)}"

    raw = files[0].read_text()
    parsed = json.loads(raw)  # must not raise
    assert isinstance(parsed, dict)


def test_load_scenario_snapshot_round_trip(tmp_mgr):
    """save_version then restore_version must return an equal dict."""
    original = {
        "name": "Test",
        "accounts": [{"id": "a", "balance": 123_456}],
        "notes": "round-trip check",
    }
    version = tmp_mgr.save_version("rt-scenario", original)
    restored = tmp_mgr.restore_version("rt-scenario", version)
    assert restored == original


# ─────────────────────────────────────────────────────────────────────────────
# Atomic write — partial files must not survive a failed save
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.xfail(
    reason=(
        "versioning.py uses Path.write_text() directly without a tmp+rename "
        "pattern, so a mid-write crash can leave a corrupt file on disk "
        "(Backend §Critical Data Layer — pending fix)"
    ),
    strict=False,
)
def test_versioning_atomic_write(tmp_path):
    """A failed save must not leave a corrupt/partial JSON file on disk."""
    mgr = ScenarioVersionManager(backup_dir=tmp_path)
    data = {"critical": "pension data", "balance": 999_999}

    # Intercept write_text to write truncated (invalid) JSON then raise,
    # simulating a crash or out-of-disk-space condition mid-write.
    def partial_write(self, content, *args, **kwargs):
        self.parent.mkdir(parents=True, exist_ok=True)
        with open(self, "wb") as fh:
            fh.write(content[:8].encode() if isinstance(content, str) else content[:8])
        raise OSError("Simulated: disk full")

    with patch.object(Path, "write_text", partial_write):
        with pytest.raises(OSError):
            mgr.save_version("atomic-test", data)

    # No corrupt (non-parseable) file should remain.
    scenario_dir = tmp_path / "atomic-test"
    if scenario_dir.exists():
        for f in scenario_dir.glob("v_*.json"):
            raw = f.read_text()
            try:
                json.loads(raw)
            except json.JSONDecodeError:
                pytest.fail(
                    f"Corrupt (non-atomic) version file left on disk: {f.name!r}"
                )


# ─────────────────────────────────────────────────────────────────────────────
# Filename collision — "abc/def" vs "abcdef"
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.xfail(
    reason=(
        "ScenarioVersionManager._scenario_dir strips '/' without inserting a "
        "separator, so 'abc/def' and 'abcdef' both sanitise to 'abcdef' and "
        "collide to the same backup directory "
        "(Backend §Critical Data Layer — regression)"
    ),
    strict=False,
)
def test_versioning_filename_collision_prevention(tmp_path):
    """'abc/def' and 'abcdef' must map to DIFFERENT backup directories."""
    mgr = ScenarioVersionManager(backup_dir=tmp_path)

    v1 = mgr.save_version("abc/def", {"owner": "slash-variant"})
    v2 = mgr.save_version("abcdef", {"owner": "no-slash-variant"})

    r1 = mgr.restore_version("abc/def", v1)
    r2 = mgr.restore_version("abcdef", v2)

    assert r1 is not None, "'abc/def' version not found after save"
    assert r2 is not None, "'abcdef' version not found after save"
    assert (
        r1 != r2
    ), "'abc/def' and 'abcdef' resolved to the same directory — collision bug!"


# ─────────────────────────────────────────────────────────────────────────────
# Decimal serialisation
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.xfail(
    reason=(
        "versioning.py uses json.dumps(default=str), so Decimal values are "
        "serialised as plain strings and deserialised back as str, not Decimal"
    ),
    strict=False,
)
def test_versioning_decimal_serialization(tmp_mgr):
    """Decimal('0.07') must survive a save/restore cycle as Decimal, not float or str."""
    original = {"rate": Decimal("0.07")}
    version = tmp_mgr.save_version("decimal-test", original)
    restored = tmp_mgr.restore_version("decimal-test", version)

    assert "rate" in restored
    assert isinstance(
        restored["rate"], Decimal
    ), f"Expected Decimal, got {type(restored['rate'])}: {restored['rate']!r}"
    assert restored["rate"] == Decimal("0.07")


# ─────────────────────────────────────────────────────────────────────────────
# File-mode security — 0o600 only
# ─────────────────────────────────────────────────────────────────────────────


@pytest.mark.xfail(
    reason=(
        "versioning.py does not set explicit file permissions; files inherit "
        "the process umask (typically 0o644), not 0o600"
    ),
    strict=False,
)
def test_versioning_secure_umask(tmp_path):
    """Version files must be created with mode 0o600 (owner read/write only)."""
    mgr = ScenarioVersionManager(backup_dir=tmp_path)
    mgr.save_version("umask-test", {"secret": "retirement data"})

    scenario_dir = tmp_path / "umask-test"
    files = list(scenario_dir.glob("v_*.json"))
    assert files, "No version file created"

    for f in files:
        mode = stat.S_IMODE(os.stat(f).st_mode)
        assert mode == 0o600, f"{f.name}: expected mode 0o600, got 0o{mode:o}"


# ─────────────────────────────────────────────────────────────────────────────
# Path traversal prevention
# ─────────────────────────────────────────────────────────────────────────────


def test_versioning_restrictive_path(tmp_path):
    """A scenario_id with path-traversal sequences must not escape the backup dir.

    The current implementation sanitises IDs by stripping any character that is
    not alphanumeric or in '-_', so '../../../tmp/evil' becomes 'tmpevil'.
    This test documents that behaviour and acts as a regression guard.
    """
    mgr = ScenarioVersionManager(backup_dir=tmp_path)
    traversal_id = "../../../tmp/evil"

    try:
        mgr.save_version(traversal_id, {"payload": "evil"})
    except (ValueError, OSError):
        # Explicit rejection is the preferred (and stricter) behaviour.
        return

    # If save succeeded, verify every created file lives under tmp_path.
    for f in tmp_path.rglob("*"):
        if f.is_file():
            assert str(f.resolve()).startswith(
                str(tmp_path.resolve())
            ), f"File escaped backup directory: {f}"

    # Belt-and-suspenders: nothing written directly to /tmp/evil.
    assert not Path(
        "/tmp/evil"
    ).exists(), "Path traversal succeeded — file written to /tmp/evil!"
