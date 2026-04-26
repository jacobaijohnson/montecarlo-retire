#!/bin/bash
set -euo pipefail
IFS=$'\n\t'

# Docker entrypoint script for production deployment
# Handles migrations and startup

echo "Starting Monte Carlo Retire API..."

# ---------------------------------------------------------------------------
# Sentinel detection — abort if any required secret was never replaced.
# The .env.example ships with __REPLACE_* / __GENERATE_* placeholders that
# are deliberately invalid.  If the operator boots without editing .env the
# application would silently run with an insecure configuration; instead we
# fail fast with an actionable message.
# ---------------------------------------------------------------------------
_sentinel_vars=()
_check_sentinel() {
    local var_name="$1"
    local var_value="${!var_name:-}"
    if echo "${var_value}" | grep -qE '__REPLACE_|__GENERATE_'; then
        _sentinel_vars+=("${var_name}")
    fi
}

_check_sentinel POSTGRES_PASSWORD
_check_sentinel AUTH_SECRET_KEY
_check_sentinel BETTER_AUTH_SECRET
_check_sentinel RETIRE_AUTH_SECRET_KEY

if [ "${#_sentinel_vars[@]}" -gt 0 ]; then
    echo ""
    echo "ERROR: The following environment variables still contain placeholder sentinel values."
    echo "       Replace each one in your .env file before starting the application."
    echo ""
    for var in "${_sentinel_vars[@]}"; do
        echo "  - ${var}=${!var}"
    done
    echo ""
    echo "Tip: Generate secrets with: openssl rand -base64 32"
    echo "     or:                    python -c \"import secrets; print(secrets.token_urlsafe(32))\""
    echo ""
    exit 1
fi

# Wait for database to be ready
echo "Waiting for database to be ready..."
max_retries=30
counter=0
until python -c "
from retire.db.engine import check_db_connection
import asyncio
result = asyncio.run(check_db_connection())
exit(0 if result else 1)
" 2>/dev/null; do
    counter=$((counter + 1))
    if [ $counter -ge $max_retries ]; then
        echo "Database not available after $max_retries attempts. Exiting."
        exit 1
    fi
    echo "Waiting for database... attempt $counter/$max_retries"
    sleep 2
done

echo "Database is ready!"

# Run migrations if requested
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    echo "Running database migrations..."
    alembic upgrade head
    echo "Migrations complete!"
fi

# Start the application
echo "Starting uvicorn server..."
exec "$@"
