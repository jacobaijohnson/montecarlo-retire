"""
Data persistence utilities for the Monte Carlo Retire.

Handles loading, saving, and backup of scenario data and simulation results.
Uses in-memory caching to avoid repeated disk reads.
"""

import fcntl
import hashlib
import json
import logging
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Optional

logger: logging.Logger = logging.getLogger(__name__)

# File paths
DATA_DIR = Path(__file__).parent.parent / "data"
SCENARIOS_FILE = DATA_DIR / "scenarios.json"
LAST_SCENARIO_FILE = DATA_DIR / "last_scenario.txt"
SIMULATIONS_FILE = DATA_DIR / "simulation_results.json"


# In-Memory Cache
# Avoids repeated disk reads for scenario and simulation data.
# Cache is invalidated on save operations.

class _PersistenceCache:
    """In-memory cache for persistence data."""

    def __init__(self):
        self._scenarios: Optional[dict[str, dict[str, Any]]] = None
        self._scenarios_mtime: float = 0
        self._simulations: Optional[dict[str, dict[str, Any]]] = None
        self._simulations_mtime: float = 0

    def get_scenarios(self) -> Optional[dict[str, dict[str, Any]]]:
        """Get cached scenarios if still valid.

        SEC-002: replaced exists() + stat() with _stat_mtime_safe() to
        avoid a TOCTOU gap between the check and the read.
        """
        if self._scenarios is None:
            return None
        current_mtime = _stat_mtime_safe(SCENARIOS_FILE)
        if current_mtime == 0:
            # File was removed since we cached it
            self.invalidate_scenarios()
            return None
        if current_mtime != self._scenarios_mtime:
            self.invalidate_scenarios()
            return None  # Caller (load_scenarios) will read from disk
        return self._scenarios

    def set_scenarios(self, data: dict[str, dict[str, Any]]) -> None:
        """Cache scenarios data.

        SEC-002: use _stat_mtime_safe() instead of exists() + stat().
        """
        self._scenarios = data
        self._scenarios_mtime = _stat_mtime_safe(SCENARIOS_FILE)

    def invalidate_scenarios(self) -> None:
        """Invalidate scenarios cache."""
        self._scenarios = None
        self._scenarios_mtime = 0

    def get_simulations(self) -> Optional[dict[str, dict[str, Any]]]:
        """Get cached simulations if still valid.

        SEC-002: replaced exists() + stat() with _stat_mtime_safe().
        """
        if self._simulations is None:
            return None
        current_mtime = _stat_mtime_safe(SIMULATIONS_FILE)
        if current_mtime == 0:
            self.invalidate_simulations()
            return None
        if current_mtime != self._simulations_mtime:
            self.invalidate_simulations()
            return None
        return self._simulations

    def set_simulations(self, data: dict[str, dict[str, Any]]) -> None:
        """Cache simulations data.

        SEC-002: use _stat_mtime_safe() instead of exists() + stat().
        """
        self._simulations = data
        self._simulations_mtime = _stat_mtime_safe(SIMULATIONS_FILE)

    def invalidate_simulations(self) -> None:
        """Invalidate simulations cache."""
        self._simulations = None
        self._simulations_mtime = 0

    def clear_all(self) -> None:
        """Clear all caches."""
        self.invalidate_scenarios()
        self.invalidate_simulations()


# Global cache instance
_cache = _PersistenceCache()


@contextmanager
def _file_lock(filepath: Path):
    """Advisory file lock using fcntl.

    Prevents concurrent writes from corrupting data when
    multiple processes (e.g., Streamlit reruns) access the same file.
    """
    lock_path = filepath.with_suffix(filepath.suffix + '.lock')
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_file = None
    try:
        lock_file = open(lock_path, 'w')
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        except (IOError, OSError) as e:
            lock_file.close()
            raise RuntimeError(f"Failed to acquire lock on {lock_path}: {e}") from e
        yield
    finally:
        if lock_file:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            except (IOError, OSError):
                pass
            lock_file.close()


def read_cache_file_safely(cache_path: Path) -> Optional[dict]:
    """SEC-002: Use file locking to prevent TOCTOU race conditions.

    Instead of check-then-use (os.path.exists → open), we open directly
    and handle FileNotFoundError.  A shared flock prevents reads from
    racing with concurrent writes.
    """
    try:
        with open(cache_path, 'r', encoding='utf-8') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH)
            try:
                data = json.load(f)
                return data
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as e:
        logger.warning(f"Corrupted cache file {cache_path}: {e}")
        return None
    except PermissionError as e:
        logger.error(f"Permission denied reading {cache_path}: {e}")
        return None
    except Exception as e:
        logger.exception(f"Unexpected error reading {cache_path}: {e}")
        return None


def write_cache_file_safely(cache_path: Path, data: dict) -> bool:
    """SEC-002: Use exclusive file locking for atomic writes.

    Writes to a temp file under an exclusive lock, then performs an
    atomic POSIX rename so readers never see a partially-written file.
    """
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = cache_path.with_suffix('.tmp')
        with open(temp_path, 'w', encoding='utf-8') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                json.dump(data, f, indent=2, default=str)
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        # Atomic rename
        temp_path.rename(cache_path)
        return True
    except Exception as e:
        logger.error(f"Failed to write cache {cache_path}: {e}")
        if 'temp_path' in locals() and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass
        return False


def _stat_mtime_safe(path: Path) -> float:
    """Return the mtime of *path*, or 0 if the file doesn't exist.

    SEC-002: avoids a separate exists() check before stat().
    """
    try:
        return path.stat().st_mtime
    except (FileNotFoundError, OSError):
        return 0


def _scenario_hash(scenario: dict[str, Any]) -> str:
    """Generate a hash of scenario parameters that affect simulation results.

    Uses SHA-256 for collision resistance and security (SEC-004).
    Returns the full 64-character hex digest to minimize collision risk.
    Only includes parameters that would change simulation outcomes.
    Changes to name/description don't invalidate cache.
    """
    # Extract only the parameters that affect simulation
    relevant_keys = [
        'primary', 'spouse', 'accounts', 'expected_return', 'return_std_dev',
        'inflation_rate', 'withdrawal_rate', 'annual_expenses', 'withdrawal_strategy',
        'filing_status', 'roth_conversion_strategy', 'roth_conversion_limit'
    ]
    relevant_data = {k: scenario.get(k) for k in relevant_keys if k in scenario}

    # Create stable JSON string and hash with SHA-256 (full 64-char digest)
    json_str = json.dumps(relevant_data, sort_keys=True, default=str)
    return hashlib.sha256(json_str.encode()).hexdigest()


# Length of old MD5-based truncated hashes used before SEC-004 migration
_LEGACY_MD5_HASH_LENGTH = 16


def _is_legacy_hash(hash_value: str) -> bool:
    """Check if a hash is in the old 16-char truncated MD5 format."""
    return len(hash_value) == _LEGACY_MD5_HASH_LENGTH


def _scenario_hash_legacy(scenario: dict[str, Any]) -> str:
    """Generate old-format MD5 hash for backward compatibility during transition.

    Only used to validate against existing cached data that was hashed with MD5.
    Do NOT use for new data — use _scenario_hash() instead.
    """
    relevant_keys = [
        'primary', 'spouse', 'accounts', 'expected_return', 'return_std_dev',
        'inflation_rate', 'withdrawal_rate', 'annual_expenses', 'withdrawal_strategy',
        'filing_status', 'roth_conversion_strategy', 'roth_conversion_limit'
    ]
    relevant_data = {k: scenario.get(k) for k in relevant_keys if k in scenario}
    json_str = json.dumps(relevant_data, sort_keys=True, default=str)
    return hashlib.md5(json_str.encode()).hexdigest()[:16]


def _hashes_match(cached_hash: str, scenario: dict[str, Any]) -> bool:
    """Compare a cached hash against the current scenario, supporting both formats.

    Handles the transition from legacy 16-char MD5 hashes to full SHA-256 hashes.
    Legacy MD5 hashes are checked for backward compatibility with existing cache files.
    """
    current_hash = _scenario_hash(scenario)
    if cached_hash == current_hash:
        return True
    # Fall back to legacy MD5 comparison for old cached data
    if _is_legacy_hash(cached_hash):
        return cached_hash == _scenario_hash_legacy(scenario)
    return False


def load_scenarios() -> dict[str, dict[str, Any]]:
    """
    Load scenarios from JSON file with in-memory caching.

    Returns:
        Dictionary mapping scenario IDs to scenario data.
        Empty dict if file doesn't exist or is invalid.
    """
    # Check cache first
    cached = _cache.get_scenarios()
    if cached is not None:
        return cached

    # SEC-002: use read_cache_file_safely to avoid TOCTOU race between
    # exists() and open(). The helper opens directly and catches
    # FileNotFoundError instead of checking first.
    data = read_cache_file_safely(SCENARIOS_FILE)
    if data is not None:
        logger.info(f"Loaded {len(data)} scenarios from {SCENARIOS_FILE}")
        _cache.set_scenarios(data)
        return data

    # data is None — could be missing, corrupt, or unreadable.
    # Attempt auto-recovery from backup (same TOCTOU-safe pattern).
    backup = SCENARIOS_FILE.with_suffix('.json.bak')
    backup_data = read_cache_file_safely(backup)
    if backup_data is not None:
        logger.warning("Attempting auto-recovery from backup...")
        try:
            shutil.copy2(backup, SCENARIOS_FILE)
            logger.info(f"Recovered {len(backup_data)} scenarios from backup")
            _cache.set_scenarios(backup_data)
            return backup_data
        except Exception as be:
            logger.error(f"Failed to restore backup over corrupt file: {be}")

    return {}


def save_scenarios(scenarios: dict[str, dict[str, Any]]) -> bool:
    """
    Save scenarios to JSON file with automatic backup.

    Uses atomic write via temp file to prevent corruption if interrupted.
    Invalidates cache after save.

    Args:
        scenarios: Dictionary mapping scenario IDs to scenario data.

    Returns:
        True if save succeeded, False otherwise.
    """
    try:
        # Create data directory if needed
        SCENARIOS_FILE.parent.mkdir(parents=True, exist_ok=True)

        with _file_lock(SCENARIOS_FILE):
            # Create backup first
            if SCENARIOS_FILE.exists():
                backup = SCENARIOS_FILE.with_suffix('.json.bak')
                shutil.copy2(SCENARIOS_FILE, backup)

            # Atomic write using temp file
            with tempfile.NamedTemporaryFile(
                mode='w',
                dir=SCENARIOS_FILE.parent,
                suffix='.tmp',
                delete=False,
                encoding='utf-8'
            ) as f:
                json.dump(scenarios, f, indent=2, default=str)
                temp_path = Path(f.name)

            # Atomic rename
            temp_path.replace(SCENARIOS_FILE)

        # Invalidate cache and re-cache the new data
        _cache.invalidate_scenarios()
        _cache.set_scenarios(scenarios)

        logger.info(f"Saved {len(scenarios)} scenarios to {SCENARIOS_FILE}")
        return True

    except Exception as e:
        logger.error(f"Failed to save scenarios: {e}")
        # Clean up temp file on failure
        if 'temp_path' in locals() and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass
        return False


def get_last_scenario_id() -> Optional[str]:
    """
    Get the ID of the last used scenario.

    Returns:
        Scenario ID string, or None if not found.
    """
    # SEC-002: open directly and catch FileNotFoundError instead of
    # check-then-use to avoid TOCTOU race.
    try:
        with open(LAST_SCENARIO_FILE, 'r', encoding='utf-8') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_SH)
            try:
                scenario_id = f.read().strip()
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return scenario_id if scenario_id else None
    except FileNotFoundError:
        return None
    except Exception as e:
        logger.warning(f"Failed to read last scenario ID: {e}")
        return None


def save_last_scenario_id(scenario_id: str) -> bool:
    """
    Save the last used scenario ID.

    Args:
        scenario_id: The scenario ID to save.

    Returns:
        True if save succeeded, False otherwise.
    """
    # Validate scenario ID
    if not scenario_id or len(scenario_id) > 100:
        logger.warning("Invalid scenario ID: empty or too long")
        return False
    if not scenario_id.replace('_', '').replace('-', '').isalnum():
        logger.warning("Invalid scenario ID: contains invalid characters")
        return False

    try:
        LAST_SCENARIO_FILE.parent.mkdir(parents=True, exist_ok=True)
        LAST_SCENARIO_FILE.write_text(scenario_id, encoding='utf-8')
        return True
    except Exception as e:
        logger.warning(f"Failed to save last scenario ID: {e}")
        return False


def restore_from_backup() -> bool:
    """
    Restore scenarios from backup file.

    Returns:
        True if restore succeeded, False otherwise.
    """
    backup_path = SCENARIOS_FILE.with_suffix('.json.bak')

    # SEC-002: validate the backup is readable JSON before overwriting.
    # read_cache_file_safely avoids the TOCTOU race on the exists() check.
    backup_data = read_cache_file_safely(backup_path)
    if backup_data is None:
        logger.warning("No backup file found or backup is corrupt")
        return False

    try:
        # Write validated data back through the safe write path
        if not write_cache_file_safely(SCENARIOS_FILE, backup_data):
            return False
        _cache.invalidate_scenarios()
        logger.info(f"Restored scenarios from {backup_path}")
        return True
    except Exception as e:
        logger.error(f"Failed to restore from backup: {e}")
        return False


# Simulation Result Persistence

# Maximum runs to keep per (scenario_id, num_sims) pair
MAX_RUNS_PER_TIER = 3


def _make_cache_key(scenario_id: str, num_sims: int, timestamp: str) -> str:
    """Create cache key in format: {scenario_id}__{num_sims}__{timestamp}"""
    return f"{scenario_id}__{num_sims}__{timestamp}"


def _parse_cache_key(key: str) -> Optional[tuple[str, int, str]]:
    """Parse cache key back to (scenario_id, num_sims, timestamp). Returns None if invalid."""
    parts = key.split('__')
    if len(parts) >= 3:
        try:
            scenario_id = parts[0]
            num_sims = int(parts[1])
            timestamp = '__'.join(parts[2:])  # Handle timestamps with __ in them
            return (scenario_id, num_sims, timestamp)
        except (ValueError, IndexError):
            pass
    return None


def load_simulation_results() -> dict[str, dict[str, Any]]:
    """
    Load cached simulation results from JSON file with in-memory caching.

    Returns:
        Dictionary mapping scenario IDs to simulation result data.
        Each entry includes: result, scenario_hash, num_simulations, timestamp
    """
    # Check cache first
    cached = _cache.get_simulations()
    if cached is not None:
        return cached

    # SEC-002: use read_cache_file_safely to avoid TOCTOU race.
    data = read_cache_file_safely(SIMULATIONS_FILE)
    if data is not None:
        logger.info(f"Loaded {len(data)} cached simulation results")
        _cache.set_simulations(data)
        return data

    # Simulations are regenerable — if the file exists but was
    # corrupt (read returned None due to JSONDecodeError), remove it.
    try:
        SIMULATIONS_FILE.unlink(missing_ok=True)
    except OSError:
        pass
    return {}


def save_simulation_results(results: dict[str, dict[str, Any]]) -> bool:
    """
    Save simulation results to JSON file.
    Invalidates cache after save.

    Args:
        results: Dictionary mapping scenario IDs to simulation data.

    Returns:
        True if save succeeded, False otherwise.
    """
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)

        with _file_lock(SIMULATIONS_FILE):
            # Atomic write using temp file
            with tempfile.NamedTemporaryFile(
                mode='w',
                dir=DATA_DIR,
                suffix='.tmp',
                delete=False,
                encoding='utf-8'
            ) as f:
                json.dump(results, f, indent=2, default=str)
                temp_path = Path(f.name)

            temp_path.replace(SIMULATIONS_FILE)

        # Invalidate cache and re-cache the new data
        _cache.invalidate_simulations()
        _cache.set_simulations(results)

        logger.info(f"Saved {len(results)} simulation results to {SIMULATIONS_FILE}")
        return True

    except Exception as e:
        logger.error(f"Failed to save simulation results: {e}")
        # Clean up temp file on failure
        if 'temp_path' in locals() and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass
        return False


def get_cached_simulation(
    scenario_id: str,
    scenario_data: dict[str, Any],
    min_simulations: int = 0
) -> Optional[dict[str, Any]]:
    """
    Get cached simulation result if valid.

    Args:
        scenario_id: The scenario ID.
        scenario_data: Current scenario data (to check if params changed).
        min_simulations: Minimum number of simulations required.
                        If cached result has fewer, return None.

    Returns:
        Cached simulation result dict, or None if not found/invalid/insufficient.
    """
    all_results = load_simulation_results()

    if scenario_id not in all_results:
        logger.debug(f"No cached simulation for scenario {scenario_id}")
        return None

    cached = all_results[scenario_id]

    # Check if scenario parameters changed (supports legacy MD5 and new SHA-256 hashes)
    cached_hash = cached.get('scenario_hash', '')

    if not _hashes_match(cached_hash, scenario_data):
        logger.info(f"Scenario {scenario_id} changed, cached simulation invalid")
        return None

    # Check if we have enough simulations
    cached_sims = cached.get('num_simulations', 0)
    if cached_sims < min_simulations:
        logger.info(
            f"Cached simulation has {cached_sims:,} sims, "
            f"but {min_simulations:,} requested"
        )
        return None

    logger.info(
        f"Using cached simulation for {scenario_id} "
        f"({cached_sims:,} sims, hash={cached_hash})"
    )
    return cached.get('result')


def save_cached_simulation(
    scenario_id: str,
    scenario_data: dict[str, Any],
    result: dict[str, Any],
    num_simulations: int
) -> bool:
    """
    Save simulation result to cache.

    Only saves if this result has MORE simulations than existing cache.

    Args:
        scenario_id: The scenario ID.
        scenario_data: Current scenario data (for hash).
        result: Simulation result dict.
        num_simulations: Number of simulations run.

    Returns:
        True if saved, False otherwise.
    """
    from datetime import datetime

    all_results = load_simulation_results()

    # Check if we should save (only if more simulations than existing)
    if scenario_id in all_results:
        existing_sims = all_results[scenario_id].get('num_simulations', 0)
        existing_hash = all_results[scenario_id].get('scenario_hash', '')
        current_hash = _scenario_hash(scenario_data)

        # If same scenario and existing has more sims, don't overwrite
        if existing_hash == current_hash and existing_sims >= num_simulations:
            logger.debug(
                f"Not saving: existing cache has {existing_sims:,} sims, "
                f"new has {num_simulations:,}"
            )
            return False

    # Save the new result
    all_results[scenario_id] = {
        'result': result,
        'scenario_hash': _scenario_hash(scenario_data),
        'num_simulations': num_simulations,
        'timestamp': datetime.now().isoformat(),
    }

    saved = save_simulation_results(all_results)
    enforce_cache_size_limit()
    return saved


def clear_cached_simulation(scenario_id: str) -> bool:
    """
    Clear cached simulation for a specific scenario.

    Args:
        scenario_id: The scenario ID.

    Returns:
        True if cleared, False otherwise.
    """
    all_results = load_simulation_results()

    if scenario_id in all_results:
        del all_results[scenario_id]
        return save_simulation_results(all_results)

    return True


def get_cache_info(scenario_id: str) -> Optional[dict[str, Any]]:
    """
    Get metadata about cached simulation (without loading full result).

    Args:
        scenario_id: The scenario ID.

    Returns:
        Dict with num_simulations, timestamp, scenario_hash or None.
    """
    all_results = load_simulation_results()

    if scenario_id not in all_results:
        return None

    cached = all_results[scenario_id]
    return {
        'num_simulations': cached.get('num_simulations', 0),
        'timestamp': cached.get('timestamp', ''),
        'scenario_hash': cached.get('scenario_hash', ''),
    }


# Multi-Run Caching (New Key Format: {scenario_id}__{num_sims}__{timestamp})

def get_all_cached_runs(
    scenario_id: str,
    scenario_data: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """
    Get all cached runs for a scenario, optionally filtering by current scenario hash.

    Args:
        scenario_id: The scenario ID to look up.
        scenario_data: If provided, only return runs matching current scenario hash.

    Returns:
        List of dicts with: num_simulations, timestamp, cache_key, scenario_hash
        Sorted by num_simulations DESC, then timestamp DESC.
    """
    all_results = load_simulation_results()
    current_hash = _scenario_hash(scenario_data) if scenario_data else None

    runs = []
    for key, data in all_results.items():
        parsed = _parse_cache_key(key)
        if parsed:
            sid, num_sims, timestamp = parsed
            if sid == scenario_id:
                run_hash = data.get('scenario_hash', '')
                # Filter by hash if scenario_data provided
                if current_hash and run_hash != current_hash:
                    continue
                runs.append({
                    'num_simulations': num_sims,
                    'timestamp': timestamp,
                    'cache_key': key,
                    'scenario_hash': run_hash,
                })
        elif key == scenario_id:
            # Legacy format (just scenario_id) - also include
            run_hash = data.get('scenario_hash', '')
            if current_hash and run_hash != current_hash:
                continue
            runs.append({
                'num_simulations': data.get('num_simulations', 0),
                'timestamp': data.get('timestamp', ''),
                'cache_key': key,
                'scenario_hash': run_hash,
                'is_legacy': True,
            })

    # Sort by num_simulations DESC, then timestamp DESC
    runs.sort(key=lambda r: (r['num_simulations'], r['timestamp']), reverse=True)
    return runs


def get_cached_simulation_by_key(cache_key: str) -> Optional[dict[str, Any]]:
    """
    Get a specific cached simulation by its full cache key.

    Args:
        cache_key: The full cache key (e.g., "scenario123__1000000__2024-01-15T10:30:00")

    Returns:
        The simulation result dict, or None if not found.
    """
    all_results = load_simulation_results()
    cached = all_results.get(cache_key)
    if cached:
        return cached.get('result')
    return None


def get_best_cached_simulation(
    scenario_id: str,
    scenario_data: dict[str, Any],
    min_simulations: int = 0,
) -> Optional[dict[str, Any]]:
    """
    Get the best (largest) cached simulation for a scenario.

    This is the new version that supports multi-run caching.

    Args:
        scenario_id: The scenario ID.
        scenario_data: Current scenario data (to check hash match).
        min_simulations: Minimum number of simulations required.

    Returns:
        Dict with 'result', 'num_simulations', 'timestamp', 'cache_key' or None.
    """
    runs = get_all_cached_runs(scenario_id, scenario_data)

    for run in runs:  # Already sorted by num_sims DESC
        if run['num_simulations'] >= min_simulations:
            result = get_cached_simulation_by_key(run['cache_key'])
            if result:
                return {
                    'result': result,
                    'num_simulations': run['num_simulations'],
                    'timestamp': run['timestamp'],
                    'cache_key': run['cache_key'],
                }

    # Fallback to legacy format check
    legacy = get_cached_simulation(scenario_id, scenario_data, min_simulations)
    if legacy:
        all_results = load_simulation_results()
        cached = all_results.get(scenario_id, {})
        return {
            'result': legacy,
            'num_simulations': cached.get('num_simulations', 0),
            'timestamp': cached.get('timestamp', ''),
            'cache_key': scenario_id,
        }

    return None


def save_simulation_with_key(
    scenario_id: str,
    scenario_data: dict[str, Any],
    result: dict[str, Any],
    num_simulations: int,
    timestamp: Optional[str] = None,
) -> str:
    """
    Save simulation result with the new multi-run cache key format.

    Args:
        scenario_id: The scenario ID.
        scenario_data: Current scenario data (for hash).
        result: Simulation result dict.
        num_simulations: Number of simulations run.
        timestamp: Optional timestamp (defaults to now).

    Returns:
        The cache key used.
    """
    from datetime import datetime

    if timestamp is None:
        timestamp = datetime.now().isoformat()

    cache_key = _make_cache_key(scenario_id, num_simulations, timestamp)
    all_results = load_simulation_results()

    all_results[cache_key] = {
        'result': result,
        'scenario_hash': _scenario_hash(scenario_data),
        'num_simulations': num_simulations,
        'timestamp': timestamp,
    }

    # Prune old runs for this (scenario_id, num_sims) pair
    _prune_old_runs(all_results, scenario_id, num_simulations)

    save_simulation_results(all_results)
    enforce_cache_size_limit()
    return cache_key


def _prune_old_runs(
    all_results: dict[str, dict[str, Any]],
    scenario_id: str,
    num_sims: int,
) -> None:
    """
    Prune old runs for a (scenario_id, num_sims) pair, keeping only MAX_RUNS_PER_TIER.

    Modifies all_results in place.
    """
    # Find all runs for this (scenario_id, num_sims) pair
    matching_keys = []
    for key in list(all_results.keys()):
        parsed = _parse_cache_key(key)
        if parsed:
            sid, n, ts = parsed
            if sid == scenario_id and n == num_sims:
                matching_keys.append((key, ts))

    # Sort by timestamp DESC (newest first)
    matching_keys.sort(key=lambda x: x[1], reverse=True)

    # Remove oldest if we have too many
    if len(matching_keys) > MAX_RUNS_PER_TIER:
        for key, _ in matching_keys[MAX_RUNS_PER_TIER:]:
            del all_results[key]
            logger.debug(f"Pruned old cached run: {key}")


def get_cache_stats() -> dict:
    """Get cache size and run counts."""
    path = SIMULATIONS_FILE
    try:
        size_bytes = path.stat().st_size
    except FileNotFoundError:
        size_bytes = 0
    data = load_simulation_results()
    return {
        "total_runs": len(data),
        "total_bytes": size_bytes,
        "total_mb": size_bytes / (1024 * 1024),
    }


def clear_all_cache() -> bool:
    """Clear all cached simulation results."""
    _cache.invalidate_simulations()
    return save_simulation_results({})


def enforce_cache_size_limit(max_mb: float = 100.0) -> int:
    """Prune oldest cached runs if cache file exceeds max_mb. Returns runs pruned."""
    try:
        size_bytes = SIMULATIONS_FILE.stat().st_size
    except FileNotFoundError:
        return 0
    if size_bytes <= max_mb * 1024 * 1024:
        return 0
    data = load_simulation_results()
    # Sort by timestamp, remove oldest until under limit
    items = sorted(data.items(), key=lambda x: x[1].get('timestamp', ''), reverse=True)
    pruned = 0
    while len(items) > 1:
        key, _ = items.pop()  # remove oldest
        del data[key]
        pruned += 1
        # Re-check size estimate (rough: each run ~= total_size / total_runs)
        estimated_size = size_bytes * len(data) / (len(data) + pruned)
        if estimated_size <= max_mb * 1024 * 1024:
            break
    if pruned > 0:
        save_simulation_results(data)
        logger.info(f"Cache size limit: pruned {pruned} old runs")
    return pruned


def clear_all_cached_runs(scenario_id: str) -> int:
    """
    Clear all cached simulation runs for a specific scenario.

    Args:
        scenario_id: The scenario ID.

    Returns:
        Number of runs cleared.
    """
    all_results = load_simulation_results()
    keys_to_remove = []

    for key in list(all_results.keys()):
        parsed = _parse_cache_key(key)
        if parsed:
            sid, _, _ = parsed
            if sid == scenario_id:
                keys_to_remove.append(key)
        elif key == scenario_id:  # Legacy format
            keys_to_remove.append(key)

    for key in keys_to_remove:
        del all_results[key]

    if keys_to_remove:
        save_simulation_results(all_results)

    return len(keys_to_remove)


MAX_MERGED_SIMS = 50_000_000


def aggregate_simulation_results(
    scenario_id: str,
    scenario_data: dict,
) -> Optional[dict[str, Any]]:
    """Aggregate all cached runs for a scenario into combined statistics.

    Merges percentile bands and success rates from multiple independent runs
    using weighted averages (weighted by num_simulations). This gives the
    statistical equivalent of a single large run without the memory cost.

    If total simulations exceed MAX_MERGED_SIMS, only enough runs (largest
    first) are included to stay near the cap.

    IMPORTANT: Starts with a FULL COPY of the largest run's result to ensure
    all required fields (years, sample_runs, simulation_years, etc.) are present.
    Only the statistically-mergeable fields are then overridden with weighted averages.

    Args:
        scenario_id: The scenario ID to aggregate runs for.
        scenario_data: Current scenario data (for hash matching).

    Returns:
        A merged SimulationResult dict, or None if fewer than 2 runs exist.
    """
    runs = get_all_cached_runs(scenario_id, scenario_data)
    if len(runs) < 2:
        return None

    # Load all results
    results: list[tuple[int, dict[str, Any]]] = []
    total_sims = 0
    for run in runs:
        result = get_cached_simulation_by_key(run['cache_key'])
        if result:
            n = run['num_simulations']
            results.append((n, result))
            total_sims += n

    if len(results) < 2:
        return None

    # Cap at MAX_MERGED_SIMS to bound memory and computation
    if total_sims > MAX_MERGED_SIMS:
        selected: list[tuple[int, dict[str, Any]]] = []
        running_total = 0
        for run in runs:  # already sorted largest first
            result = get_cached_simulation_by_key(run['cache_key'])
            if result:
                selected.append((run['num_simulations'], result))
                running_total += run['num_simulations']
                if running_total >= MAX_MERGED_SIMS:
                    break
        results = selected
        total_sims = running_total
        logger.info(
            f"Capped merge at {total_sims:,} sims "
            f"({len(results)} runs, max {MAX_MERGED_SIMS:,})"
        )

    # Start with a FULL COPY of the largest run's result
    # This ensures all fields (years, sample_runs, simulation_years, etc.) are present
    largest_n, largest_result = max(results, key=lambda x: x[0])
    merged: dict[str, Any] = dict(largest_result)

    # Override fields that should be weighted-averaged
    # Scalar metrics that should be combined across runs
    scalar_fields = [
        'success_rate', 'median_final_balance', 'mean_final_balance',
        'average_withdrawal', 'average_effective_tax_rate',
        'safe_withdrawal_rate_90', 'partial_success_rate',
        'average_funded_ratio', 'median_funded_ratio',
        'median_years_lasted', 'median_legacy', 'mean_legacy',
        'probability_leave_inheritance', 'median_inheritance',
        'mortality_weighted_success_rate', 'expected_shortfall',
        'spending_flexibility_score', 'worst_decade_return',
        'best_decade_return', 'sequence_risk_score',
        'funded_ratio_p10', 'funded_ratio_p25',
        'average_shortfall_years', 'conditional_shortfall_pct',
        'var_95_amount', 'var_99_amount', 'cvar_95_amount', 'cvar_99_amount',
        'risk_score', 'max_drawdown', 'sortino_ratio', 'downside_deviation',
        'equity_at_retirement', 'safe_withdrawal_rate_95',
        # Final balance percentiles (must be weighted-averaged, not just copied)
        'percentile_5_balance', 'percentile_10_balance', 'percentile_25_balance',
        'percentile_75_balance', 'percentile_90_balance', 'percentile_95_balance',
    ]
    for field in scalar_fields:
        values = [(n, r.get(field, 0)) for n, r in results]
        # Only compute weighted average if at least one run has a non-zero value
        if any(v != 0 for _, v in values):
            merged[field] = sum(n * v for n, v in values) / total_sims

    # Weighted average for percentile arrays (time-series data for charts)
    # Weighted average of percentiles is approximate but reasonable for visualization
    array_fields = [
        'balance_p5', 'balance_p10', 'balance_p25', 'balance_p50',
        'balance_p75', 'balance_p90', 'balance_p95',
        'withdrawal_p25', 'withdrawal_p50', 'withdrawal_p75',
        'ruin_probability_by_year',
    ]
    for field in array_fields:
        arrays = [(n, r.get(field, [])) for n, r in results]
        # Filter to valid non-empty arrays
        valid = [(n, a) for n, a in arrays if a and len(a) > 0]
        if valid:
            max_len = max(len(a) for _, a in valid)
            weighted = [0.0] * max_len
            for n, arr in valid:
                for i in range(min(len(arr), max_len)):
                    weighted[i] += n * arr[i]
            merged[field] = [v / total_sims for v in weighted]

    # Update metadata fields
    merged['num_simulations'] = total_sims
    merged['scenario_id'] = scenario_id

    # Ensure required SimulationResult fields are present
    if 'simulation_years' not in merged or merged['simulation_years'] == 0:
        merged['simulation_years'] = largest_result.get('simulation_years', 0)

    # Ensure years list is present (required for charts)
    if 'years' not in merged or not merged['years']:
        merged['years'] = largest_result.get('years', [])

    logger.info(
        f"Aggregated {len(results)} runs for scenario {scenario_id}: "
        f"{total_sims:,} total simulations"
    )
    return merged
