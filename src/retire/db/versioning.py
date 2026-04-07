"""Data versioning and backup for scenario persistence.

Provides automatic versioning of scenario data with backup/restore
capabilities. Each save creates a versioned snapshot that can be
rolled back to.

Addresses the code-review finding that there was no data versioning
or backup mechanism.
"""

from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_BACKUP_DIR = Path.home() / ".retire" / "backups"
MAX_BACKUPS_PER_SCENARIO = 20


class ScenarioVersionManager:
    """Manages versioned backups of scenario data.

    Each scenario gets a directory under the backup root. Saves are
    timestamped JSON files that can be listed and restored.
    """

    def __init__(self, backup_dir: Optional[Path] = None) -> None:
        self.backup_dir = backup_dir or DEFAULT_BACKUP_DIR
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def _scenario_dir(self, scenario_id: str) -> Path:
        # Sanitize ID for filesystem safety
        safe_id = "".join(c for c in scenario_id if c.isalnum() or c in "-_")
        return self.backup_dir / safe_id

    def save_version(
        self,
        scenario_id: str,
        scenario_data: dict,
        description: str = "",
    ) -> str:
        """Save a versioned backup of scenario data.

        Args:
            scenario_id: Unique scenario identifier
            scenario_data: Full scenario dict (from model_dump)
            description: Optional description of this version

        Returns:
            Version identifier (timestamp string).
        """
        scenario_dir = self._scenario_dir(scenario_id)
        scenario_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        version_file = scenario_dir / f"v_{timestamp}.json"

        version_data = {
            "version": timestamp,
            "description": description,
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "scenario": scenario_data,
        }

        version_file.write_text(json.dumps(version_data, indent=2, default=str))
        logger.info("Saved version %s for scenario %s", timestamp, scenario_id)

        # Prune old versions
        self._prune_old_versions(scenario_id)

        return timestamp

    def list_versions(self, scenario_id: str) -> list[dict]:
        """List all available versions for a scenario.

        Returns:
            List of dicts with version, description, saved_at.
        """
        scenario_dir = self._scenario_dir(scenario_id)
        if not scenario_dir.exists():
            return []

        versions = []
        for f in sorted(scenario_dir.glob("v_*.json"), reverse=True):
            try:
                data = json.loads(f.read_text())
                versions.append({
                    "version": data.get("version", f.stem),
                    "description": data.get("description", ""),
                    "saved_at": data.get("saved_at", ""),
                    "file": f.name,
                })
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("Skipping corrupt version file %s: %s", f, e)

        return versions

    def restore_version(
        self,
        scenario_id: str,
        version: str,
    ) -> Optional[dict]:
        """Restore scenario data from a specific version.

        Args:
            scenario_id: Scenario identifier
            version: Version timestamp to restore

        Returns:
            Scenario data dict, or None if not found.
        """
        scenario_dir = self._scenario_dir(scenario_id)
        version_file = scenario_dir / f"v_{version}.json"

        if not version_file.exists():
            logger.warning("Version %s not found for scenario %s", version, scenario_id)
            return None

        try:
            data = json.loads(version_file.read_text())
            return data.get("scenario")
        except (json.JSONDecodeError, OSError) as e:
            logger.error("Failed to restore version %s: %s", version, e)
            return None

    def get_latest_version(self, scenario_id: str) -> Optional[dict]:
        """Get the most recent version of a scenario.

        Returns:
            Scenario data dict, or None if no versions exist.
        """
        versions = self.list_versions(scenario_id)
        if not versions:
            return None
        return self.restore_version(scenario_id, versions[0]["version"])

    def _prune_old_versions(self, scenario_id: str) -> None:
        """Remove old versions beyond the maximum retention limit."""
        scenario_dir = self._scenario_dir(scenario_id)
        files = sorted(scenario_dir.glob("v_*.json"), reverse=True)

        if len(files) > MAX_BACKUPS_PER_SCENARIO:
            for f in files[MAX_BACKUPS_PER_SCENARIO:]:
                try:
                    f.unlink()
                    logger.debug("Pruned old version: %s", f.name)
                except OSError as e:
                    logger.warning("Failed to prune %s: %s", f.name, e)

    def delete_all_versions(self, scenario_id: str) -> int:
        """Delete all versions for a scenario.

        Returns:
            Number of versions deleted.
        """
        scenario_dir = self._scenario_dir(scenario_id)
        if not scenario_dir.exists():
            return 0

        count = len(list(scenario_dir.glob("v_*.json")))
        shutil.rmtree(scenario_dir, ignore_errors=True)
        logger.info("Deleted %d versions for scenario %s", count, scenario_id)
        return count

    def export_scenario(
        self,
        scenario_id: str,
        output_path: Path,
        version: Optional[str] = None,
    ) -> bool:
        """Export a scenario version to a standalone JSON file.

        Args:
            scenario_id: Scenario identifier
            output_path: Where to write the export
            version: Specific version (or None for latest)

        Returns:
            True if export succeeded.
        """
        if version:
            data = self.restore_version(scenario_id, version)
        else:
            data = self.get_latest_version(scenario_id)

        if data is None:
            return False

        output_path.write_text(json.dumps(data, indent=2, default=str))
        return True

    def import_scenario(
        self,
        scenario_id: str,
        import_path: Path,
        description: str = "imported",
    ) -> Optional[str]:
        """Import a scenario from a JSON file.

        Args:
            scenario_id: Scenario identifier to save as
            import_path: Path to the JSON file
            description: Description for the imported version

        Returns:
            Version identifier, or None if import failed.
        """
        try:
            data = json.loads(import_path.read_text())
            return self.save_version(scenario_id, data, description)
        except (json.JSONDecodeError, OSError) as e:
            logger.error("Failed to import scenario: %s", e)
            return None
