#!/usr/bin/env python3
"""
Monte Carlo Retire - Setup & Verification Script

This script helps set up and verify the development environment.
Works on macOS, Windows, and Linux.

Usage:
    python setup.py check     # Check environment and dependencies
    python setup.py venv      # Set up virtual environment
    python setup.py docker    # Set up and start Docker services
    python setup.py all       # Full setup (venv + docker)
    python setup.py test      # Run tests
"""

import os
import sys
import subprocess
import shutil
from pathlib import Path


# Colors for terminal output
class Colors:
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    BLUE = "\033[94m"
    RESET = "\033[0m"
    BOLD = "\033[1m"


def color(text: str, c: str) -> str:
    """Add color to text (disabled on Windows without proper terminal)."""
    if sys.platform == "win32" and not os.environ.get("WT_SESSION"):
        return text
    return f"{c}{text}{Colors.RESET}"


def print_header(text: str):
    print(f"\n{color('=' * 60, Colors.BLUE)}")
    print(color(f"  {text}", Colors.BOLD))
    print(f"{color('=' * 60, Colors.BLUE)}\n")


def print_success(text: str):
    print(f"  {color('✓', Colors.GREEN)} {text}")


def print_warning(text: str):
    print(f"  {color('⚠', Colors.YELLOW)} {text}")


def print_error(text: str):
    print(f"  {color('✗', Colors.RED)} {text}")


def print_info(text: str):
    print(f"  {color('ℹ', Colors.BLUE)} {text}")


def run_command(cmd: list, capture: bool = True) -> tuple[int, str, str]:
    """Run a command and return (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=capture,
            text=True,
            timeout=120,
        )
        return result.returncode, result.stdout or "", result.stderr or ""
    except FileNotFoundError:
        return 1, "", f"Command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 1, "", "Command timed out"


def check_python() -> bool:
    """Check Python version."""
    version = sys.version_info
    if version >= (3, 9):
        print_success(f"Python {version.major}.{version.minor}.{version.micro}")
        return True
    else:
        print_error(f"Python {version.major}.{version.minor} (need 3.9+)")
        return False


def check_uv() -> bool:
    """Check if uv is installed."""
    code, out, _ = run_command(["uv", "--version"])
    if code == 0:
        print_success(f"uv {out.strip()}")
        return True
    else:
        print_warning("uv not found (optional but recommended)")
        print_info("Install with: curl -LsSf https://astral.sh/uv/install.sh | sh")
        return False


def check_docker() -> bool:
    """Check if Docker is installed and running."""
    code, out, _ = run_command(["docker", "--version"])
    if code != 0:
        print_error("Docker not installed")
        return False

    print_success(f"Docker {out.strip().split()[-1].rstrip(',')}")

    # Check if Docker daemon is running
    code, _, _ = run_command(["docker", "info"])
    if code != 0:
        print_warning("Docker daemon not running")
        return False

    print_success("Docker daemon running")
    return True


def check_docker_compose() -> bool:
    """Check if docker-compose is available."""
    # Try docker compose (V2)
    code, out, _ = run_command(["docker", "compose", "version"])
    if code == 0:
        print_success(f"Docker Compose {out.strip().split()[-1]}")
        return True

    # Try docker-compose (V1)
    code, out, _ = run_command(["docker-compose", "--version"])
    if code == 0:
        print_success(f"docker-compose {out.strip().split()[-1]}")
        return True

    print_error("Docker Compose not found")
    return False


def check_postgres_running() -> bool:
    """Check if PostgreSQL container is running."""
    code, out, _ = run_command([
        "docker", "ps", "--filter", "name=retirement-db",
        "--format", "{{.Status}}"
    ])
    if code == 0 and "Up" in out:
        print_success("PostgreSQL container running")
        return True
    else:
        print_warning("PostgreSQL container not running")
        return False


def check_env_file() -> bool:
    """Check if .env file exists."""
    env_path = Path(__file__).parent / ".env"
    example_path = Path(__file__).parent / ".env.example"

    if env_path.exists():
        print_success(".env file exists")
        return True
    elif example_path.exists():
        print_warning(".env file missing")
        print_info("Copy .env.example to .env and update values")
        return False
    else:
        print_error("Neither .env nor .env.example found")
        return False


def check_venv() -> bool:
    """Check if virtual environment exists."""
    venv_path = Path(__file__).parent / ".venv"
    if venv_path.exists():
        print_success("Virtual environment exists (.venv)")
        return True
    else:
        print_warning("Virtual environment not found")
        return False


def setup_venv():
    """Set up virtual environment and install dependencies."""
    print_header("Setting Up Virtual Environment")

    project_dir = Path(__file__).parent
    venv_path = project_dir / ".venv"

    # Check for uv (preferred) or fall back to venv
    has_uv = shutil.which("uv") is not None

    if has_uv:
        print_info("Using uv for fast package installation")

        # Create venv if it doesn't exist
        if not venv_path.exists():
            print_info("Creating virtual environment...")
            code, _, err = run_command(["uv", "venv", str(venv_path)])
            if code != 0:
                print_error(f"Failed to create venv: {err}")
                return False
            print_success("Virtual environment created")

        # Install dependencies
        print_info("Installing dependencies...")
        code, _, err = run_command([
            "uv", "pip", "install", "-e", ".[dev,ai]",
        ], capture=False)
        if code != 0:
            print_error(f"Failed to install dependencies")
            return False
        print_success("Dependencies installed")

    else:
        print_info("Using standard venv (uv not found)")

        # Create venv
        if not venv_path.exists():
            print_info("Creating virtual environment...")
            code, _, err = run_command([sys.executable, "-m", "venv", str(venv_path)])
            if code != 0:
                print_error(f"Failed to create venv: {err}")
                return False
            print_success("Virtual environment created")

        # Determine pip path
        if sys.platform == "win32":
            pip_path = venv_path / "Scripts" / "pip.exe"
        else:
            pip_path = venv_path / "bin" / "pip"

        # Install dependencies
        print_info("Installing dependencies (this may take a while)...")
        code, _, err = run_command([
            str(pip_path), "install", "-e", ".[dev,ai]"
        ], capture=False)
        if code != 0:
            print_error(f"Failed to install dependencies")
            return False
        print_success("Dependencies installed")

    # Copy .env.example if needed
    env_path = project_dir / ".env"
    example_path = project_dir / ".env.example"
    if not env_path.exists() and example_path.exists():
        shutil.copy(example_path, env_path)
        print_success("Created .env from .env.example")

    print_success("Virtual environment setup complete!")
    print_info("Activate with:")
    if sys.platform == "win32":
        print_info("  .venv\\Scripts\\activate")
    else:
        print_info("  source .venv/bin/activate")

    return True


def setup_docker():
    """Set up and start Docker services."""
    print_header("Setting Up Docker Services")

    project_dir = Path(__file__).parent

    # Copy .env.example if needed
    env_path = project_dir / ".env"
    example_path = project_dir / ".env.example"
    if not env_path.exists() and example_path.exists():
        shutil.copy(example_path, env_path)
        print_success("Created .env from .env.example")

    # Start PostgreSQL
    print_info("Starting PostgreSQL...")
    code, _, err = run_command([
        "docker", "compose", "up", "-d", "postgres"
    ], capture=False)
    if code != 0:
        # Try docker-compose (V1)
        code, _, err = run_command([
            "docker-compose", "up", "-d", "postgres"
        ], capture=False)

    if code != 0:
        print_error("Failed to start PostgreSQL")
        return False

    print_success("PostgreSQL container started")

    # Wait for PostgreSQL to be ready
    print_info("Waiting for PostgreSQL to be ready...")
    import time
    for i in range(30):
        code, out, _ = run_command([
            "docker", "exec", "retirement-db",
            "pg_isready", "-U", "retire"
        ])
        if code == 0:
            print_success("PostgreSQL is ready!")
            break
        time.sleep(1)
    else:
        print_error("PostgreSQL did not become ready in time")
        return False

    # Run migrations
    print_info("Running database migrations...")

    # Determine python path
    venv_path = project_dir / ".venv"
    if sys.platform == "win32":
        python_path = venv_path / "Scripts" / "python.exe"
    else:
        python_path = venv_path / "bin" / "python"

    if python_path.exists():
        code, _, _ = run_command([
            str(python_path), "migrations.py", "migrate"
        ], capture=False)
    else:
        code, _, _ = run_command([
            sys.executable, "migrations.py", "migrate"
        ], capture=False)

    if code != 0:
        print_warning("Migration may have failed - check output above")
    else:
        print_success("Database migrations complete")

    print_success("Docker setup complete!")
    return True


def run_tests():
    """Run the test suite."""
    print_header("Running Tests")

    project_dir = Path(__file__).parent
    venv_path = project_dir / ".venv"

    # Determine pytest path
    if sys.platform == "win32":
        pytest_path = venv_path / "Scripts" / "pytest.exe"
    else:
        pytest_path = venv_path / "bin" / "pytest"

    if pytest_path.exists():
        cmd = [str(pytest_path)]
    else:
        cmd = [sys.executable, "-m", "pytest"]

    # Run tests
    print_info("Running test suite...")
    code, _, _ = run_command(cmd + [
        "tests/", "-v", "--tb=short",
        "-x",  # Stop on first failure
    ], capture=False)

    if code == 0:
        print_success("All tests passed!")
        return True
    else:
        print_error("Some tests failed")
        return False


def check_environment():
    """Check the development environment."""
    print_header("Environment Check")

    results = {
        "Python": check_python(),
        "uv": check_uv(),
        "Docker": check_docker(),
        "Docker Compose": check_docker_compose(),
        "PostgreSQL": check_postgres_running(),
        "Virtual Env": check_venv(),
        "Env File": check_env_file(),
    }

    print_header("Summary")

    required_ok = all([
        results["Python"],
        results["Docker"],
        results["Docker Compose"],
    ])

    all_ok = all(results.values())

    if all_ok:
        print_success("Environment is fully set up!")
    elif required_ok:
        print_warning("Environment partially set up")
        print_info("Run 'python setup.py all' to complete setup")
    else:
        print_error("Missing required components")
        if not results["Docker"]:
            print_info("Install Docker: https://docs.docker.com/get-docker/")

    return all_ok


def print_help():
    """Print help message."""
    print(__doc__)
    print("\nCommands:")
    print("  check   - Check environment and dependencies")
    print("  venv    - Set up virtual environment")
    print("  docker  - Start Docker services (PostgreSQL)")
    print("  all     - Full setup (venv + docker)")
    print("  test    - Run test suite")
    print("  help    - Show this help")


def main():
    """Main entry point."""
    os.chdir(Path(__file__).parent)

    if len(sys.argv) < 2:
        print_help()
        return

    command = sys.argv[1].lower()

    if command in ("--help", "-h", "help"):
        print_help()
    elif command == "check":
        check_environment()
    elif command == "venv":
        setup_venv()
    elif command == "docker":
        setup_docker()
    elif command == "all":
        if setup_venv():
            setup_docker()
    elif command == "test":
        run_tests()
    else:
        print(f"Unknown command: {command}")
        print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
