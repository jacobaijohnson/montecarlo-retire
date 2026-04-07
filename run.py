#!/usr/bin/env python3
"""
Monte Carlo Retire - Quick Start Script

Usage:
    python run.py              # Smart start (auto-detects PostgreSQL)
    python run.py ui           # Start the Streamlit UI only (no database needed)
    python run.py api          # Start the FastAPI backend only (needs PostgreSQL)
    python run.py all          # Start both API + UI (needs PostgreSQL)
    python run.py --setup      # Install dependencies first
    python run.py --test       # Run tests
    python run.py --docker     # Start with Docker (includes PostgreSQL + Ollama)
    python run.py --db-only    # Start only PostgreSQL via Docker

Options:
    --port PORT    Set port (default: 8000 for API, 8501 for UI)
    --host HOST    Set host (default: 127.0.0.1)
    --reload       Enable auto-reload for development (API only)

Examples:
    python run.py                        # Smart start - detects best option
    python run.py ui                     # UI only (simulations work without DB)
    python run.py --db-only              # Start PostgreSQL in Docker
    python run.py all                    # Full stack (after DB is running)
    python run.py --docker               # Everything in Docker
    python run.py --test -k "test_auth"  # Run specific tests
"""

import subprocess
import sys
import os
import signal
import secrets
import atexit
import socket
import shutil
from pathlib import Path
from typing import Optional, List, Tuple

ROOT = Path(__file__).parent
VENV_DIR = ROOT / ".venv"

# Database configuration
DB_HOST = os.environ.get("RETIRE_DB_HOST", "localhost")
DB_PORT = int(os.environ.get("RETIRE_DB_PORT", "5432"))
DB_USER = os.environ.get("RETIRE_DB_USER", "retire")
DB_PASSWORD = os.environ.get("RETIRE_DB_PASSWORD") or secrets.token_urlsafe(16)
DB_NAME = os.environ.get("RETIRE_DB_NAME", "retire")

# Homebrew PostgreSQL paths (macOS)
HOMEBREW_PG_PATHS = [
    "/opt/homebrew/opt/postgresql@16/bin",
    "/opt/homebrew/opt/postgresql@15/bin",
    "/opt/homebrew/opt/postgresql/bin",
    "/usr/local/opt/postgresql@16/bin",
    "/usr/local/opt/postgresql@15/bin",
    "/usr/local/opt/postgresql/bin",
]


def find_psql() -> Optional[str]:
    """Find the psql command, checking Homebrew paths if not in PATH."""
    # First check if it's in PATH
    psql_path = shutil.which("psql")
    if psql_path:
        return psql_path

    # Check Homebrew paths
    for pg_path in HOMEBREW_PG_PATHS:
        psql_path = Path(pg_path) / "psql"
        if psql_path.exists():
            return str(psql_path)

    return None

# Track running processes for cleanup
_running_processes: List[subprocess.Popen] = []

# DATABASE DETECTION & MANAGEMENT

def check_port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    """Check if a port is open (service running)."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False


def check_postgres_local() -> Tuple[bool, str]:
    """
    Check if PostgreSQL is running locally AND can connect with our credentials.
    Returns (is_running, status_message).
    """
    if not check_port_open(DB_HOST, DB_PORT):
        return False, "PostgreSQL not running"

    psql = find_psql()
    if not psql:
        return False, "Port 5432 in use (psql not found to verify)"

    # Port is open, try to connect with our credentials using psql
    try:
        # First try connecting with the retire user
        result = subprocess.run(
            [psql, "-h", DB_HOST, "-p", str(DB_PORT),
             "-U", DB_USER, "-d", DB_NAME, "-c", "SELECT 1"],
            capture_output=True, text=True, timeout=5,
            env={**os.environ, "PGPASSWORD": DB_PASSWORD}
        )
        if result.returncode == 0:
            return True, "PostgreSQL running (credentials verified)"
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    # Check if PostgreSQL is running but needs setup
    try:
        # Try to connect as current user (macOS default)
        result = subprocess.run(
            [psql, "-h", DB_HOST, "-p", str(DB_PORT), "-c", "SELECT 1"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            return False, f"PostgreSQL running but needs setup (run: python run.py --db-setup)"
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    # Port open but can't verify
    return False, f"Port 5432 in use but can't connect (missing '{DB_USER}' user?)"


def setup_local_postgres() -> bool:
    """
    Set up the retire user and database on local PostgreSQL.
    Requires PostgreSQL to be running and psql to be available.
    Returns True if successful.
    """
    print("🔧 Setting up PostgreSQL for Monte Carlo Retire...")

    # Check if psql is available
    psql = find_psql()
    if not psql:
        print("❌ psql command not found.")
        print("   Add PostgreSQL to PATH: export PATH=\"/opt/homebrew/opt/postgresql@16/bin:$PATH\"")
        return False

    # Check if PostgreSQL is running
    if not check_port_open(DB_HOST, DB_PORT):
        print("❌ PostgreSQL is not running on port 5432")
        print("   Start it with: brew services start postgresql@16")
        return False

    # Get the current username for macOS Homebrew PostgreSQL (default superuser)
    current_user = os.environ.get("USER", "")

    # Try to create user and database
    # On macOS with Homebrew, connect to the default database (same as username)
    commands = [
        f"CREATE USER {DB_USER} WITH PASSWORD '{DB_PASSWORD}';",
        f"CREATE DATABASE {DB_NAME} OWNER {DB_USER};",
        f"GRANT ALL PRIVILEGES ON DATABASE {DB_NAME} TO {DB_USER};"
    ]

    for cmd in commands:
        print(f"   Running: {cmd[:50]}...")

        # Try connecting to default database (username) as current user
        result = subprocess.run(
            [psql, "-h", DB_HOST, "-p", str(DB_PORT), "-d", current_user, "-c", cmd],
            capture_output=True, text=True
        )

        # Check result
        if result.returncode == 0:
            continue

        stderr = result.stderr.lower()
        if "already exists" in stderr:
            print(f"   ✓ Already exists")
            continue

        # Try postgres database as fallback
        result = subprocess.run(
            [psql, "-h", DB_HOST, "-p", str(DB_PORT), "-d", "postgres", "-c", cmd],
            capture_output=True, text=True
        )

        if result.returncode == 0:
            continue

        if "already exists" in result.stderr.lower():
            print(f"   ✓ Already exists")
            continue

        print(f"   ⚠️  Warning: {result.stderr.strip()}")

    # Verify connection works now
    print("   Verifying connection...")
    result = subprocess.run(
        [psql, "-h", DB_HOST, "-p", str(DB_PORT),
         "-U", DB_USER, "-d", DB_NAME, "-c", "SELECT 1"],
        capture_output=True, text=True, timeout=5,
        env={**os.environ, "PGPASSWORD": DB_PASSWORD}
    )

    if result.returncode == 0:
        print("✅ PostgreSQL setup complete!")
        print(f"\n📝 Connection string:")
        print(f"   postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")
        if not os.environ.get("RETIRE_DB_PASSWORD"):
            print("   ⚠️  Using auto-generated password. Set RETIRE_DB_PASSWORD env var for a persistent password.")
        return True
    else:
        print(f"❌ Setup failed: {result.stderr}")
        print("\n   Manual setup (run these commands):")
        print(f"   {psql} -d {current_user} -c \"CREATE USER {DB_USER} WITH PASSWORD '{DB_PASSWORD}';\"")
        print(f"   {psql} -d {current_user} -c \"CREATE DATABASE {DB_NAME} OWNER {DB_USER};\"")
        if not os.environ.get("RETIRE_DB_PASSWORD"):
            print("   ⚠️  Using auto-generated password. Set RETIRE_DB_PASSWORD env var for a persistent password.")
        return False


def check_postgres_docker() -> Tuple[bool, str]:
    """
    Check if PostgreSQL is running in Docker.
    Returns (is_running, container_name or status).
    """
    if not shutil.which("docker"):
        return False, "Docker not installed"

    try:
        result = subprocess.run(
            ["docker", "ps", "--filter", "ancestor=postgres", "--format", "{{.Names}}"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0 and result.stdout.strip():
            containers = result.stdout.strip().split('\n')
            return True, f"PostgreSQL in Docker: {containers[0]}"

        # Also check for retirement-db specifically
        result = subprocess.run(
            ["docker", "ps", "--filter", "name=retirement-db", "--format", "{{.Names}}"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0 and result.stdout.strip():
            return True, "PostgreSQL in Docker: retirement-db"

    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass

    return False, "No PostgreSQL container running"


def check_docker_available() -> bool:
    """Check if Docker is installed and running."""
    if not shutil.which("docker"):
        return False
    try:
        result = subprocess.run(
            ["docker", "info"], capture_output=True, timeout=5
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def start_postgres_docker() -> bool:
    """
    Start PostgreSQL using Docker (just the database, not full compose).
    Returns True if successful.
    """
    print("🐳 Starting PostgreSQL in Docker...")

    # Check if container already exists but is stopped
    result = subprocess.run(
        ["docker", "ps", "-a", "--filter", "name=retirement-db", "--format", "{{.Names}}"],
        capture_output=True, text=True
    )

    if result.stdout.strip() == "retirement-db":
        # Container exists, just start it
        print("   Starting existing container...")
        result = subprocess.run(["docker", "start", "retirement-db"], capture_output=True)
        if result.returncode == 0:
            print("✅ PostgreSQL started!")
            return _wait_for_postgres()
        else:
            print("⚠️  Failed to start existing container, recreating...")
            subprocess.run(["docker", "rm", "retirement-db"], capture_output=True)

    # Create and start new container
    cmd = [
        "docker", "run", "-d",
        "--name", "retirement-db",
        "-e", f"POSTGRES_USER={DB_USER}",
        "-e", f"POSTGRES_PASSWORD={DB_PASSWORD}",
        "-e", f"POSTGRES_DB={DB_NAME}",
        "-p", f"{DB_PORT}:5432",
        "--health-cmd", f"pg_isready -U {DB_USER} -d {DB_NAME}",
        "--health-interval", "5s",
        "--health-timeout", "3s",
        "--health-retries", "5",
        "postgres:16-alpine"
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"❌ Failed to start PostgreSQL: {result.stderr}")
        return False

    print("✅ PostgreSQL container created!")
    return _wait_for_postgres()


def _wait_for_postgres(max_wait: int = 30) -> bool:
    """Wait for PostgreSQL to be ready to accept connections."""
    import time

    print("   Waiting for PostgreSQL to be ready", end="", flush=True)

    for i in range(max_wait):
        if check_port_open(DB_HOST, DB_PORT):
            # Port open, check if actually ready
            try:
                result = subprocess.run(
                    ["docker", "exec", "retirement-db",
                     "pg_isready", "-U", DB_USER, "-d", DB_NAME],
                    capture_output=True, timeout=3
                )
                if result.returncode == 0:
                    print(" Ready!")
                    return True
            except (subprocess.TimeoutExpired, FileNotFoundError):
                pass

        print(".", end="", flush=True)
        time.sleep(1)

    print(" Timeout!")
    return False


def stop_postgres_docker() -> bool:
    """Stop the PostgreSQL Docker container."""
    print("🛑 Stopping PostgreSQL Docker container...")
    result = subprocess.run(["docker", "stop", "retirement-db"], capture_output=True)
    if result.returncode == 0:
        print("✅ PostgreSQL stopped")
        return True
    print("⚠️  Container not running or doesn't exist")
    return False


def get_database_status() -> dict:
    """
    Get comprehensive database status.
    Returns dict with status info.
    """
    status = {
        "available": False,
        "source": None,
        "message": "",
        "docker_available": check_docker_available(),
    }

    # Check local PostgreSQL first
    local_running, local_msg = check_postgres_local()
    if local_running:
        status["available"] = True
        status["source"] = "local"
        status["message"] = local_msg
        return status

    # Check Docker PostgreSQL
    docker_running, docker_msg = check_postgres_docker()
    if docker_running:
        status["available"] = True
        status["source"] = "docker"
        status["message"] = docker_msg
        return status

    status["message"] = "PostgreSQL not available"
    return status


def print_db_status(status: dict):
    """Print database status in a nice format."""
    if status["available"]:
        print(f"✅ Database: {status['message']}")
    else:
        print(f"❌ Database: {status['message']}")
        if status["docker_available"]:
            print("   💡 Docker is available - can auto-start PostgreSQL")
        else:
            print("   💡 Install Docker to auto-manage PostgreSQL")


def run_db_only():
    """Start only the PostgreSQL database via Docker."""
    if not check_docker_available():
        print("❌ Docker is not installed or not running")
        print("\n💡 Install Docker Desktop: https://docker.com/products/docker-desktop")
        print("   Or install PostgreSQL directly: brew install postgresql@16")
        sys.exit(1)

    # Check if already running
    running, msg = check_postgres_docker()
    if running:
        print(f"✅ {msg}")
        print(f"\n📝 Connection string:")
        print(f"   postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")
        if not os.environ.get("RETIRE_DB_PASSWORD"):
            print("   ⚠️  Using auto-generated password. Set RETIRE_DB_PASSWORD env var for a persistent password.")
        return

    if start_postgres_docker():
        print(f"\n📝 Connection string:")
        print(f"   postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")
        if not os.environ.get("RETIRE_DB_PASSWORD"):
            print("   ⚠️  Using auto-generated password. Set RETIRE_DB_PASSWORD env var for a persistent password.")
        print(f"\n🛑 To stop: python run.py --db-stop")
    else:
        print("❌ Failed to start PostgreSQL")
        sys.exit(1)


def smart_start(host: str = "127.0.0.1", ui_port: int = 8501, api_port: int = 8000):
    """
    Smart startup that detects environment and starts appropriately.

    Logic:
    1. Check if PostgreSQL is available (local or Docker)
    2. If yes: Start full stack (API + UI)
    3. If no but Docker available: Offer to start PostgreSQL
    4. If no Docker: Start UI-only mode (simulations still work!)
    """
    print("🔍 Checking environment...\n")

    status = get_database_status()
    print_db_status(status)

    if status["available"]:
        # PostgreSQL is running, start full stack
        print("\n🚀 Starting full stack (API + UI)...")
        run_all(api_port=api_port, ui_port=ui_port, host=host)

    elif status["docker_available"]:
        # Docker available, offer to start PostgreSQL
        print("\n" + "="*50)
        print("PostgreSQL is not running. Options:")
        print("="*50)
        print("\n  1. Start PostgreSQL with Docker (recommended)")
        print("     Run: python run.py --db-only")
        print("     Then: python run.py")
        print("\n  2. Start UI only (no database needed)")
        print("     Run: python run.py ui")
        print("     Note: Simulations work! Only user accounts need DB.")
        print("\n  3. Use Docker Compose for everything")
        print("     Run: python run.py --docker")
        print("\n" + "="*50)

        # Ask user what to do
        try:
            choice = input("\n🤔 Auto-start PostgreSQL with Docker? [Y/n/ui]: ").strip().lower()

            if choice in ('', 'y', 'yes'):
                if start_postgres_docker():
                    print("\n🚀 Starting full stack...")
                    run_all(api_port=api_port, ui_port=ui_port, host=host)
                else:
                    print("\n⚠️  Failed to start PostgreSQL. Starting UI only...")
                    run_streamlit(host=host, port=ui_port)
            elif choice == 'ui':
                print("\n🚀 Starting UI only...")
                run_streamlit(host=host, port=ui_port)
            else:
                print("\n💡 To start later:")
                print("   Database: python run.py --db-only")
                print("   UI only:  python run.py ui")
                print("   Full:     python run.py all")

        except (KeyboardInterrupt, EOFError):
            print("\n\n👋 Cancelled")
            sys.exit(0)

    else:
        # No Docker, start UI only
        print("\n" + "="*50)
        print("Starting UI-only mode (no database)")
        print("="*50)
        print("\n💡 The UI works great without a database!")
        print("   - Monte Carlo simulations ✅")
        print("   - Tax calculations ✅")
        print("   - Scenario comparisons ✅")
        print("\n   Database only needed for: user accounts, cloud sync")
        print("\n   To enable full features, install Docker or PostgreSQL")
        print("="*50 + "\n")

        run_streamlit(host=host, port=ui_port)


def cleanup_processes():
    """Clean up all running subprocesses."""
    for proc in _running_processes:
        if proc.poll() is None:  # Still running
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            except Exception:
                pass
    _running_processes.clear()


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully."""
    print("\n\n🛑 Shutting down...")
    cleanup_processes()
    sys.exit(0)


# Register signal handlers and cleanup
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)
atexit.register(cleanup_processes)


def get_venv_python():
    """Get the path to the venv Python executable."""
    if sys.platform == "win32":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def get_venv_pip():
    """Get the path to the venv pip executable."""
    if sys.platform == "win32":
        return VENV_DIR / "Scripts" / "pip.exe"
    return VENV_DIR / "bin" / "pip"


def create_venv():
    """Create virtual environment if it doesn't exist."""
    if not VENV_DIR.exists():
        print("📦 Creating virtual environment...")
        subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], check=True)
        print(f"✅ Created venv at {VENV_DIR}")
    return get_venv_python(), get_venv_pip()


def check_dependencies(venv_python: Path) -> bool:
    """Check if required dependencies are installed."""
    try:
        subprocess.run(
            [str(venv_python), "-c", "import fastapi; import streamlit"],
            check=True, capture_output=True
        )
        return True
    except subprocess.CalledProcessError:
        return False


def setup():
    """Install dependencies in virtual environment."""
    venv_python, venv_pip = create_venv()

    print("📦 Installing dependencies...")
    subprocess.run([str(venv_pip), "install", "--upgrade", "pip"], check=True)

    # Install requirements if they exist
    req_files = ["requirements.txt", "requirements-streamlit.txt"]
    for req_file in req_files:
        if (ROOT / req_file).exists():
            subprocess.run([str(venv_pip), "install", "-r", req_file], check=True)

    # Install the package in editable mode
    subprocess.run([str(venv_pip), "install", "-e", "."], check=True)

    print("✅ Setup complete!")
    print(f"\n💡 Virtual environment: {VENV_DIR}")
    print(f"   Activate manually with: source {VENV_DIR}/bin/activate")


def run_tests(extra_args: Optional[List[str]] = None):
    """Run test suite."""
    venv_python, _ = create_venv()
    print("🧪 Running tests...")

    cmd = [str(venv_python), "-m", "pytest", "tests/", "-v"]
    if extra_args:
        cmd.extend(extra_args)

    subprocess.run(cmd)


def run_docker():
    """Start with Docker Compose."""
    print("🐳 Starting Docker containers...")
    subprocess.run(["docker-compose", "up", "-d"], check=True)
    print("\n✅ Started! Open http://localhost:8501")
    print("\n📝 First time? Run: docker exec -it retirement-ollama ollama pull llama3.2:3b")
    print("🛑 To stop: docker-compose down")


def run_api(host: str = "127.0.0.1", port: int = 8000, reload: bool = False):
    """Run FastAPI backend server."""
    venv_python, _ = create_venv()

    if not check_dependencies(venv_python):
        print("⚠️  Dependencies not installed. Running setup first...")
        setup()

    print(f"🚀 Starting API server at http://{host}:{port}")
    print(f"📚 API docs at http://{host}:{port}/docs")
    print("   Press Ctrl+C to stop\n")

    cmd = [
        str(venv_python), "-m", "uvicorn",
        "retire.main:app",
        "--host", host,
        "--port", str(port),
    ]
    if reload:
        cmd.append("--reload")

    proc = subprocess.Popen(cmd)
    _running_processes.append(proc)

    try:
        proc.wait()
    except KeyboardInterrupt:
        pass


def run_streamlit(host: str = "127.0.0.1", port: int = 8501):
    """Run Streamlit app from virtual environment."""
    venv_python, _ = create_venv()

    if not check_dependencies(venv_python):
        print("⚠️  Dependencies not installed. Running setup first...")
        setup()

    print(f"🚀 Starting Monte Carlo Retire UI at http://{host}:{port}")
    print("   Press Ctrl+C to stop\n")

    proc = subprocess.Popen([
        str(venv_python), "-m", "streamlit", "run", "streamlit_app.py",
        "--server.address", host,
        "--server.port", str(port),
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false",
    ])
    _running_processes.append(proc)

    try:
        proc.wait()
    except KeyboardInterrupt:
        pass


def run_all(api_port: int = 8000, ui_port: int = 8501, host: str = "127.0.0.1"):
    """Run both API and Streamlit UI."""
    venv_python, _ = create_venv()

    if not check_dependencies(venv_python):
        print("⚠️  Dependencies not installed. Running setup first...")
        setup()

    print(f"🚀 Starting Monte Carlo Retire")
    print(f"   API:  http://{host}:{api_port}")
    print(f"   UI:   http://{host}:{ui_port}")
    print(f"   Docs: http://{host}:{api_port}/docs")
    print("   Press Ctrl+C to stop\n")

    # Start API server
    api_proc = subprocess.Popen([
        str(venv_python), "-m", "uvicorn",
        "retire.main:app",
        "--host", host,
        "--port", str(api_port),
    ])
    _running_processes.append(api_proc)

    # Start Streamlit UI
    ui_proc = subprocess.Popen([
        str(venv_python), "-m", "streamlit", "run", "streamlit_app.py",
        "--server.address", host,
        "--server.port", str(ui_port),
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false",
    ])
    _running_processes.append(ui_proc)

    # Wait for both
    try:
        while True:
            # Check if either process has died
            if api_proc.poll() is not None:
                print("❌ API server stopped unexpectedly")
                break
            if ui_proc.poll() is not None:
                print("❌ UI server stopped unexpectedly")
                break

            import time
            time.sleep(1)
    except KeyboardInterrupt:
        pass


def parse_args(args: List[str]):
    """Parse command line arguments."""
    result = {
        'command': 'smart',  # default: smart start (auto-detect)
        'host': '127.0.0.1',
        'port': None,  # will be set based on command
        'reload': False,
        'extra_args': [],
    }

    i = 0
    while i < len(args):
        arg = args[i]

        if arg in ('api', 'ui', 'all'):
            result['command'] = arg
        elif arg == '--setup':
            result['command'] = 'setup'
        elif arg == '--test':
            result['command'] = 'test'
            # Collect remaining args for pytest
            result['extra_args'] = args[i+1:]
            break
        elif arg == '--docker':
            result['command'] = 'docker'
        elif arg == '--db-only':
            result['command'] = 'db-only'
        elif arg == '--db-stop':
            result['command'] = 'db-stop'
        elif arg == '--db-status':
            result['command'] = 'db-status'
        elif arg == '--db-setup':
            result['command'] = 'db-setup'
        elif arg == '--clear-cache':
            result['command'] = 'clear-cache'
        elif arg == '--port':
            i += 1
            result['port'] = int(args[i])
        elif arg == '--host':
            i += 1
            result['host'] = args[i]
        elif arg == '--reload':
            result['reload'] = True
        elif arg in ('-h', '--help'):
            result['command'] = 'help'

        i += 1

    # Set default ports based on command
    if result['port'] is None:
        if result['command'] == 'api':
            result['port'] = 8000
        else:
            result['port'] = 8501

    return result


def print_help():
    """Print help message."""
    print(__doc__)


def main():
    os.chdir(ROOT)

    args = parse_args(sys.argv[1:])
    command = args['command']

    if command == 'help':
        print_help()
    elif command == 'setup':
        setup()
    elif command == 'test':
        run_tests(args['extra_args'] or None)
    elif command == 'docker':
        run_docker()
    elif command == 'db-only':
        run_db_only()
    elif command == 'db-stop':
        stop_postgres_docker()
    elif command == 'db-status':
        status = get_database_status()
        print_db_status(status)
    elif command == 'db-setup':
        setup_local_postgres()
    elif command == 'clear-cache':
        from utils.persistence import clear_all_cache, get_cache_stats
        stats = get_cache_stats()
        print(f"Cache: {stats['total_runs']} runs, {stats['total_mb']:.1f} MB")
        if clear_all_cache():
            print("Cache cleared.")
        else:
            print("Failed to clear cache.")
    elif command == 'api':
        run_api(host=args['host'], port=args['port'], reload=args['reload'])
    elif command == 'ui':
        run_streamlit(host=args['host'], port=args['port'])
    elif command == 'all':
        run_all(api_port=8000, ui_port=args['port'], host=args['host'])
    elif command == 'smart':
        # Default: smart start (auto-detect environment)
        smart_start(host=args['host'], ui_port=args['port'], api_port=8000)
    else:
        # Fallback to smart start
        smart_start(host=args['host'], ui_port=args['port'], api_port=8000)


if __name__ == "__main__":
    main()
