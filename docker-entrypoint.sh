#!/bin/bash
set -euo pipefail
IFS=$'\n\t'

# Docker entrypoint script for production deployment
# Handles migrations and startup

echo "Starting Monte Carlo Retire API..."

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
    python migrations.py migrate
    echo "Migrations complete!"
fi

# Start the application
echo "Starting uvicorn server..."
exec "$@"
