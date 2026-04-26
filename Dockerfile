# Retirement Planner API - Production Dockerfile
# Multi-stage build for smaller, secure image
# Supports both development and production builds

# ============================================================================
# BUILD STAGE (Common)
# ============================================================================
FROM python:3.13.13-slim@sha256:d2462a6bed37b4fc6cabecf5a2132ae70df772fe03c7393c4d98a0c2fb48aa2e AS builder

WORKDIR /build

# Install build dependencies (required for some Python packages)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Pin uv version for reproducible builds and layer caching (DEV-003)
COPY --from=ghcr.io/astral-sh/uv:0.11.3 /uv /usr/local/bin/uv

# Copy project files (README.md required by hatchling build system)
COPY pyproject.toml README.md ./
COPY uv.lock ./
COPY src/ ./src/

# Create virtual environment
RUN uv venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# ============================================================================
# DEVELOPMENT BUILD
# Install all dependencies including dev tools
# ============================================================================
FROM builder AS dev-builder
RUN uv pip install -e ".[dev,ai]"

# ============================================================================
# PRODUCTION BUILD
# Install only production dependencies (smaller image, reduced attack surface)
# ============================================================================
FROM builder AS prod-builder
RUN uv pip install -e ".[ai]"

# ============================================================================
# DEVELOPMENT STAGE
# Full development environment with dev tools
# ============================================================================
FROM python:3.13.13-slim@sha256:d2462a6bed37b4fc6cabecf5a2132ae70df772fe03c7393c4d98a0c2fb48aa2e AS development

WORKDIR /app

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from dev builder
COPY --from=dev-builder /opt/venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application code
COPY src/ ./src/
COPY tests/ ./tests/

# Create non-root user for security
RUN useradd -m -u 1000 -s /bin/bash appuser && \
    chown -R appuser:appuser /app
USER appuser

# Environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV RETIRE_ENV=development
ENV RETIRE_DEBUG=true

# Expose API port
EXPOSE 8000

# Default command for development
CMD ["uvicorn", "retire.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# ============================================================================
# PRODUCTION STAGE
# Minimal production image
# ============================================================================
FROM python:3.13.13-slim@sha256:d2462a6bed37b4fc6cabecf5a2132ae70df772fe03c7393c4d98a0c2fb48aa2e AS production

WORKDIR /app

# Install runtime dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    tini \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from production builder
COPY --from=prod-builder /opt/venv /opt/venv
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application code (no tests in production)
COPY src/ ./src/

# Copy and set entrypoint script
COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

# Create non-root user for security
RUN useradd -m -u 1000 -s /bin/bash appuser && \
    chown -R appuser:appuser /app
USER appuser

# Environment variables (can be overridden at runtime)
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV RETIRE_ENV=production
ENV RETIRE_DEBUG=false

# Expose API port
EXPOSE 8000

# Readiness probe — checks DB reachability and Alembic migration state.
# start-period=60s gives the DB time to accept connections on cold start.
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl --fail http://localhost:8000/ready | grep -q '"status":"ready"' || exit 1

ENTRYPOINT ["/usr/bin/tini", "--", "docker-entrypoint.sh"]
CMD ["uvicorn", "retire.main:app", "--host", "0.0.0.0", "--port", "8000"]
