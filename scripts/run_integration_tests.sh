#!/bin/bash
# Integration Test Runner Script
# Manages PostgreSQL container and runs integration tests

set -euo pipefail
IFS=$'\n\t'

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
COMPOSE_FILE="docker-compose.test.yml"
CONTAINER_NAME="retire-test-db"
MAX_WAIT_SECONDS=30

# Database connection details (must match docker-compose.test.yml)
export RETIRE_DATABASE_URL="postgresql+asyncpg://retire_test:retire_test_pw@localhost:5433/retire_test"
export RETIRE_ENV="testing"
export RETIRE_DEBUG="false"
export RETIRE_AUTH_SECRET_KEY="test-secret-key-for-testing-only-32chars!"
export RETIRE_AUTH_MODE="optional"

# Script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR"

# Functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

start_db() {
    log_info "Starting test PostgreSQL container..."
    docker-compose -f "$COMPOSE_FILE" up -d

    log_info "Waiting for PostgreSQL to be ready..."
    local count=0
    while [ $count -lt $MAX_WAIT_SECONDS ]; do
        if docker-compose -f "$COMPOSE_FILE" ps | grep -q "healthy"; then
            log_info "PostgreSQL is ready!"
            return 0
        fi
        sleep 1
        count=$((count + 1))
        echo -n "."
    done
    echo ""
    log_error "PostgreSQL failed to start within $MAX_WAIT_SECONDS seconds"
    return 1
}

stop_db() {
    log_info "Stopping test PostgreSQL container..."
    docker-compose -f "$COMPOSE_FILE" down -v
}

run_migrations() {
    log_info "Running database migrations..."
    if [ -f "migrations.py" ]; then
        .venv/bin/python migrations.py
    else
        log_warn "No migrations.py found, skipping migrations"
    fi
}

run_tests() {
    log_info "Running integration tests..."

    # Run all tests including DB-dependent ones
    .venv/bin/python -m pytest tests/ -v --tb=short "$@"
}

# Main
main() {
    case "${1:-all}" in
        start)
            start_db
            ;;
        stop)
            stop_db
            ;;
        run)
            shift
            run_tests "$@"
            ;;
        all)
            shift
            trap stop_db EXIT
            start_db
            run_migrations
            run_tests "$@"
            ;;
        *)
            echo "Usage: $0 {start|stop|run|all} [pytest args]"
            echo ""
            echo "Commands:"
            echo "  start  - Start the test database container"
            echo "  stop   - Stop the test database container"
            echo "  run    - Run tests (assumes DB is already running)"
            echo "  all    - Start DB, run migrations, run tests, stop DB (default)"
            echo ""
            echo "Examples:"
            echo "  $0                           # Run all integration tests"
            echo "  $0 all -k test_auth          # Run auth-related tests"
            echo "  $0 start                     # Start DB only (for manual testing)"
            echo "  $0 run tests/test_repository.py  # Run specific test file"
            exit 1
            ;;
    esac
}

main "$@"
