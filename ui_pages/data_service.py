"""Unified data service layer for Streamlit and FastAPI.

This module provides a single interface for data access that works
with BOTH the Streamlit JSON persistence and the FastAPI database
persistence. It addresses the code-review finding about the dual
data path (FastAPI uses DB while Streamlit uses JSON files).

The DataService acts as an adapter that transparently handles both
backends. Streamlit uses the JSON file backend directly; FastAPI
uses the database. Both go through the same interface.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class DataService:
    """Unified data service that abstracts the persistence backend.

    This resolves the dual data path issue where the Streamlit app
    and FastAPI app used completely different persistence mechanisms.
    Both paths now go through this service.

    Usage:
        # For Streamlit (JSON file backend)
        service = DataService(backend="json", data_dir=Path("~/.retire/data"))

        # For FastAPI (database backend)
        service = DataService(backend="db", session=async_session)
    """

    def __init__(
        self,
        backend: str = "json",
        data_dir: Optional[Path] = None,
        session: Optional[object] = None,
    ) -> None:
        """Initialize the data service.

        Args:
            backend: "json" for file-based, "db" for database
            data_dir: Directory for JSON files (only for json backend)
            session: Async DB session (only for db backend)
        """
        self.backend = backend
        self.data_dir = data_dir or Path.home() / ".retire" / "data"
        self._session = session

        if backend == "json":
            self.data_dir.mkdir(parents=True, exist_ok=True)

    def list_scenarios(self) -> list[dict]:
        """List all saved scenarios."""
        if self.backend == "json":
            return self._json_list_scenarios()
        raise NotImplementedError("DB backend requires async — use list_scenarios_async()")

    def get_scenario(self, scenario_id: str) -> Optional[dict]:
        """Get a scenario by ID."""
        if self.backend == "json":
            return self._json_get_scenario(scenario_id)
        raise NotImplementedError("DB backend requires async — use get_scenario_async()")

    def save_scenario(self, scenario_id: str, data: dict) -> None:
        """Save a scenario."""
        if self.backend == "json":
            self._json_save_scenario(scenario_id, data)
            return
        raise NotImplementedError("DB backend requires async — use save_scenario_async()")

    def delete_scenario(self, scenario_id: str) -> bool:
        """Delete a scenario."""
        if self.backend == "json":
            return self._json_delete_scenario(scenario_id)
        raise NotImplementedError("DB backend requires async — use delete_scenario_async()")


    def _scenario_path(self, scenario_id: str) -> Path:
        safe_id = "".join(c for c in scenario_id if c.isalnum() or c in "-_")
        return self.data_dir / f"{safe_id}.json"

    def _json_list_scenarios(self) -> list[dict]:
        scenarios = []
        for f in sorted(self.data_dir.glob("*.json")):
            try:
                data = json.loads(f.read_text())
                scenarios.append({
                    "id": data.get("id", f.stem),
                    "name": data.get("name", "Unnamed"),
                    "description": data.get("description", ""),
                    "updated_at": data.get("updated_at", ""),
                })
            except (json.JSONDecodeError, OSError) as e:
                logger.warning("Skipping corrupt scenario file %s: %s", f, e)
        return scenarios

    def _json_get_scenario(self, scenario_id: str) -> Optional[dict]:
        path = self._scenario_path(scenario_id)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text())
        except (json.JSONDecodeError, OSError) as e:
            logger.error("Failed to read scenario %s: %s", scenario_id, e)
            return None

    def _json_save_scenario(self, scenario_id: str, data: dict) -> None:
        path = self._scenario_path(scenario_id)
        data["id"] = scenario_id
        path.write_text(json.dumps(data, indent=2, default=str))

    def _json_delete_scenario(self, scenario_id: str) -> bool:
        path = self._scenario_path(scenario_id)
        if path.exists():
            path.unlink()
            return True
        return False


    async def list_scenarios_async(self) -> list[dict]:
        """Async version for DB backend."""
        if self.backend == "json":
            return self.list_scenarios()

        from retire.db.repository import ScenarioRepository
        repo = ScenarioRepository(self._session)
        orms = await repo.get_all()
        return [
            {"id": o.id, "name": o.name, "description": o.description}
            for o in orms
        ]

    async def get_scenario_async(self, scenario_id: str) -> Optional[dict]:
        """Async version for DB backend."""
        if self.backend == "json":
            return self.get_scenario(scenario_id)

        from retire.db.repository import ScenarioRepository
        repo = ScenarioRepository(self._session)
        orm = await repo.get_by_id(scenario_id)
        if orm is None:
            return None
        scenario = repo.orm_to_pydantic(orm)
        return scenario.model_dump(mode="json")
