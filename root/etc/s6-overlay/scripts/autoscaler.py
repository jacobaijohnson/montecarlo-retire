#!/opt/venv/bin/python3
"""
Dynamic Worker Autoscaler for Gunicorn
=======================================

Monitors system load and dynamically scales Gunicorn workers up/down
within the resource cap. Runs as an s6-managed longrun service.

Scaling Logic:
  - Scale UP when: CPU > 70% sustained for 3 checks (30s)
  - Scale DOWN when: CPU < 20% sustained for 6 checks (60s)
  - Respects RETIRE_MAX_WORKERS as the ceiling
  - Minimum 1 worker always running
  - Cooldown period after each scaling event (30s)

Signals:
  - SIGTTIN → Gunicorn adds 1 worker
  - SIGTTOU → Gunicorn removes 1 worker

Environment Variables:
  RETIRE_MAX_WORKERS   — Maximum workers allowed (set by svc-backend)
  RETIRE_AUTOSCALE     — "true" (default) or "false" to disable
  RETIRE_SCALE_UP_CPU  — CPU% threshold to scale up (default: 70)
  RETIRE_SCALE_DN_CPU  — CPU% threshold to scale down (default: 20)
  RETIRE_SCALE_INTERVAL — Check interval in seconds (default: 10)
"""

import logging
import os
import signal
import subprocess
import sys
import time

# ---- Configuration ----
MAX_WORKERS = int(os.environ.get("RETIRE_MAX_WORKERS", "4"))
SCALE_UP_CPU = int(os.environ.get("RETIRE_SCALE_UP_CPU", "70"))
SCALE_DOWN_CPU = int(os.environ.get("RETIRE_SCALE_DN_CPU", "20"))
CHECK_INTERVAL = int(os.environ.get("RETIRE_SCALE_INTERVAL", "10"))
COOLDOWN = 30  # seconds after a scaling event before next action
PID_FILE = "/tmp/gunicorn.pid"

# Scale-up requires 3 consecutive high-load checks (30s sustained)
SCALE_UP_THRESHOLD = 3
# Scale-down requires 6 consecutive low-load checks (60s sustained)
SCALE_DOWN_THRESHOLD = 6

# ---- Logging ----
logging.basicConfig(
    level=logging.INFO,
    format="[autoscaler] %(asctime)s %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
log = logging.getLogger("autoscaler")


def get_gunicorn_pid() -> int | None:
    """Read the Gunicorn master PID from the PID file."""
    try:
        with open(PID_FILE) as f:
            pid = int(f.read().strip())
        # Verify the process exists
        os.kill(pid, 0)
        return pid
    except (FileNotFoundError, ValueError, ProcessLookupError, PermissionError):
        return None


def get_worker_count(master_pid: int) -> int:
    """Count the number of Gunicorn worker processes."""
    try:
        result = subprocess.run(
            ["pgrep", "-P", str(master_pid)],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return len(result.stdout.strip().split("\n"))
        return 0
    except Exception:
        return 0


def get_cpu_usage() -> float:
    """Get overall CPU usage percentage from /proc/stat."""
    try:
        with open("/proc/stat") as f:
            line1 = f.readline()
        fields1 = [int(x) for x in line1.split()[1:]]
        idle1 = fields1[3]
        total1 = sum(fields1)

        time.sleep(1)

        with open("/proc/stat") as f:
            line2 = f.readline()
        fields2 = [int(x) for x in line2.split()[1:]]
        idle2 = fields2[3]
        total2 = sum(fields2)

        idle_delta = idle2 - idle1
        total_delta = total2 - total1

        if total_delta == 0:
            return 0.0

        return ((total_delta - idle_delta) / total_delta) * 100
    except Exception:
        return 0.0


def get_memory_usage() -> float:
    """Get memory usage percentage from /proc/meminfo."""
    try:
        with open("/proc/meminfo") as f:
            lines = f.readlines()
        mem_info = {}
        for line in lines[:5]:
            parts = line.split()
            mem_info[parts[0].rstrip(":")] = int(parts[1])
        total = mem_info.get("MemTotal", 1)
        available = mem_info.get("MemAvailable", total)
        return ((total - available) / total) * 100
    except Exception:
        return 0.0


def scale_up(master_pid: int, current_workers: int) -> bool:
    """Add one worker by sending SIGTTIN to Gunicorn master."""
    if current_workers >= MAX_WORKERS:
        return False
    try:
        os.kill(master_pid, signal.SIGTTIN)
        log.info(
            "SCALE UP: %d → %d workers (max: %d)",
            current_workers,
            current_workers + 1,
            MAX_WORKERS,
        )
        return True
    except (ProcessLookupError, PermissionError) as e:
        log.error("Failed to scale up: %s", e)
        return False


def scale_down(master_pid: int, current_workers: int) -> bool:
    """Remove one worker by sending SIGTTOU to Gunicorn master."""
    if current_workers <= 1:
        return False
    try:
        os.kill(master_pid, signal.SIGTTOU)
        log.info(
            "SCALE DOWN: %d → %d workers (min: 1)",
            current_workers,
            current_workers - 1,
        )
        return True
    except (ProcessLookupError, PermissionError) as e:
        log.error("Failed to scale down: %s", e)
        return False


def main():
    """Main autoscaler loop."""
    log.info(
        "Starting autoscaler (max_workers=%d, up>%d%%, down<%d%%, interval=%ds)",
        MAX_WORKERS,
        SCALE_UP_CPU,
        SCALE_DOWN_CPU,
        CHECK_INTERVAL,
    )

    if MAX_WORKERS <= 1:
        log.info("Max workers is 1 — autoscaler has nothing to do. Sleeping.")
        while True:
            time.sleep(3600)

    # Wait for Gunicorn to start and write its PID file
    log.info("Waiting for Gunicorn master PID...")
    for _ in range(60):
        pid = get_gunicorn_pid()
        if pid:
            log.info("Gunicorn master found: PID %d", pid)
            break
        time.sleep(2)
    else:
        log.error("Gunicorn PID not found after 120s — exiting")
        sys.exit(1)

    high_load_count = 0
    low_load_count = 0
    last_scale_time = 0

    while True:
        time.sleep(CHECK_INTERVAL)

        master_pid = get_gunicorn_pid()
        if not master_pid:
            log.warning("Gunicorn master not found — waiting...")
            high_load_count = 0
            low_load_count = 0
            continue

        current_workers = get_worker_count(master_pid)
        cpu = get_cpu_usage()
        mem = get_memory_usage()
        now = time.time()

        # Log status every 6th check (~60s)
        if int(now) % 60 < CHECK_INTERVAL:
            log.info(
                "Status: workers=%d/%d cpu=%.1f%% mem=%.1f%% high_streak=%d low_streak=%d",
                current_workers,
                MAX_WORKERS,
                cpu,
                mem,
                high_load_count,
                low_load_count,
            )

        # Check cooldown
        if now - last_scale_time < COOLDOWN:
            continue

        # ---- Scale UP logic ----
        if cpu > SCALE_UP_CPU and current_workers < MAX_WORKERS:
            high_load_count += 1
            low_load_count = 0
            if high_load_count >= SCALE_UP_THRESHOLD:
                if scale_up(master_pid, current_workers):
                    last_scale_time = now
                    high_load_count = 0
        # ---- Scale DOWN logic ----
        elif cpu < SCALE_DOWN_CPU and current_workers > 1:
            low_load_count += 1
            high_load_count = 0
            if low_load_count >= SCALE_DOWN_THRESHOLD:
                if scale_down(master_pid, current_workers):
                    last_scale_time = now
                    low_load_count = 0
        else:
            # Reset counters when in the middle range
            high_load_count = 0
            low_load_count = 0


if __name__ == "__main__":
    main()
