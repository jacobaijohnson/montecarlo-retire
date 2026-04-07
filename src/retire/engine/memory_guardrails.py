"""Memory estimation and guardrails for Monte Carlo simulations."""
from dataclasses import dataclass
import platform
import subprocess


@dataclass
class MemoryEstimate:
    """Memory estimate for simulation parameters."""
    base_bytes: int
    worker_bytes: int
    total_bytes: int
    total_gb: float


def estimate_simulation_memory(n_sims: int, n_years: int, n_workers: int) -> MemoryEstimate:
    """Estimate memory required for simulation arrays.

    Arrays: 9 float32 + 1 float64 per (n_sims × n_years), with 25% overhead.
    """
    elements = n_sims * n_years
    float32_bytes = 9 * elements * 4
    float64_bytes = 1 * elements * 8
    base_bytes = int((float32_bytes + float64_bytes) * 1.25)
    worker_bytes = base_bytes * n_workers
    total_bytes = base_bytes + worker_bytes
    return MemoryEstimate(
        base_bytes=base_bytes,
        worker_bytes=worker_bytes,
        total_bytes=total_bytes,
        total_gb=total_bytes / (1024**3),
    )


def get_available_memory() -> int:
    """Get available system memory in bytes. Returns 0 if detection fails."""
    system = platform.system()
    try:
        if system == "Linux":
            return _get_linux_memory()
        elif system == "Darwin":
            return _get_macos_memory()
        elif system == "Windows":
            return _get_windows_memory()
    except Exception:
        pass
    return 0


def _get_linux_memory() -> int:
    with open("/proc/meminfo", "r") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    return 0


def _get_macos_memory() -> int:
    vm = subprocess.run(["vm_stat"], capture_output=True, text=True, check=True)
    page_size = 16384
    free_pages = 0
    for line in vm.stdout.splitlines():
        if "page size" in line.lower():
            page_size = int(line.split()[-2])
        elif "Pages free:" in line:
            free_pages += int(line.split()[-1].rstrip("."))
        elif "Pages inactive:" in line:
            free_pages += int(line.split()[-1].rstrip("."))
        elif "Pages purgeable:" in line:
            free_pages += int(line.split()[-1].rstrip("."))
    return free_pages * page_size


def _get_windows_memory() -> int:
    import ctypes

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    stat = MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(stat)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
    return stat.ullAvailPhys


def check_memory_budget(
    n_sims: int, n_years: int, n_workers: int
) -> tuple[bool, str, int]:
    """Check if simulation fits in memory budget.

    Returns (ok, message, max_safe_sims). Reserves 20% for OS headroom.
    """
    available = get_available_memory()
    if available == 0:
        return True, "Memory detection unavailable, proceeding without guardrails", n_sims

    usable = int(available * 0.8)
    estimate = estimate_simulation_memory(n_sims, n_years, n_workers)
    max_safe = calculate_max_safe_sims(available, n_years, n_workers)

    if estimate.total_bytes <= usable:
        return True, f"Memory OK: {estimate.total_gb:.2f} GB required", max_safe

    return (
        False,
        f"Insufficient memory: {estimate.total_gb:.2f} GB required, "
        f"{usable / (1024**3):.2f} GB available. Max safe sims: {max_safe}",
        max_safe,
    )


def calculate_max_safe_sims(available_bytes: int, n_years: int, n_workers: int) -> int:
    """Calculate maximum safe simulation count given available memory."""
    if available_bytes <= 0 or n_years <= 0:
        return 0
    usable = int(available_bytes * 0.8)
    bytes_per_sim_year = int((9 * 4 + 1 * 8) * 1.25)
    total_multiplier = 1 + n_workers
    max_sims = usable // (bytes_per_sim_year * n_years * total_multiplier)
    return max(0, max_sims)
