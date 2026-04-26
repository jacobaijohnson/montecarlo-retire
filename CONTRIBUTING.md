# Contributing to Monte Carlo Retire

Welcome! This guide helps you contribute effectively to the Monte Carlo Retire project.

---

## Table of Contents

- [Getting Started](#getting-started)
- [Project Structure](#project-structure)
- [Code Style](#code-style)
- [Observability Conventions](#observability-conventions)
- [Testing](#testing)
- [Submitting Changes](#submitting-changes)

---

## Getting Started

Monte Carlo Retire is developed and deployed using Docker. You do not need to install Python, Node.js, or PostgreSQL directly on your host machine.

```bash
# Clone the repository
git clone <repository-url>
cd montecarlo-retire

# Copy environment templates
cp .env.example .env
cp frontend/.env.example frontend/.env.local

# Start the development environment (includes hot-reloading)
docker-compose -f docker-compose.dev.yml up -d
```

The development stack includes:
- **Frontend:** `http://localhost:3000` (Next.js with hot-reload)
- **Backend:** `http://localhost:8000` (FastAPI with hot-reload)
- **Database:** PostgreSQL 16 on port 5432

---

## Project Structure

```
montecarlo-retire/
├── frontend/             # Next.js 15 React application
│   ├── src/app/          # App router pages
│   ├── src/components/   # UI components (Tailwind v4)
│   └── src/lib/          # Better Auth & API clients
├── src/retire/           # FastAPI Python backend
│   ├── api/              # REST endpoints
│   ├── auth/             # Authentication (JWT verification)
│   ├── db/               # Database models & repositories
│   ├── engine/           # Simulation engines
│   └── models/           # Pydantic domain models
├── tests/                # Backend test suite
├── frontend/tests/       # Frontend test suite
├── Dockerfile            # Backend production build
├── Dockerfile.lsio       # Single-container production build
└── docker-compose.yml    # Multi-container production stack
```

---

## Code Style

### Python (Backend)

- **Type hints** - Use strict type hints for all function signatures
- **Formatting** - We use `ruff` for linting and formatting
- **Line length** - 100 characters max

```bash
# Run the linter via Docker
docker-compose exec backend ruff check .
docker-compose exec backend ruff format .
```

### TypeScript (Frontend)

- **Strict Mode** - TypeScript strict mode is enabled
- **Components** - Use React Server Components by default; add `"use client"` only when necessary
- **Styling** - Use Tailwind CSS v4 utility classes

```bash
# Run the linter via Docker
docker-compose exec frontend pnpm lint
```

---

## Observability Conventions

### Structured Logging with structlog

All Python modules **must** obtain loggers via `structlog`, not `logging`:

```python
# ✅ Correct
import structlog
logger = structlog.get_logger(__name__)

logger.info("scenario created", scenario_id=scenario.id, user_id=user.id)
logger.warning("rate limit hit", path=request.url.path, ip=client_ip)
logger.error("db connection failed", error=str(e))

# ❌ Wrong — do not use stdlib logging directly in application code
import logging
logger = logging.getLogger(__name__)
logger.info("scenario created")  # loses structured context
```

Key rules:

* Log **events** as the first positional argument; additional context as keyword
  arguments.  Avoid f-strings in log calls — use keyword args instead.
* Every request automatically has `request_id`, `path`, `method`, and `user_id`
  bound to its context by `RequestIDMiddleware`.  You do not need to include
  these in individual log calls.
* Third-party libraries (SQLAlchemy, uvicorn, httpx) use stdlib `logging`
  internally — that is expected and handled by the structlog bridge in
  `src/retire/observability/logging.py`.

### Health Check Endpoints

The application exposes two probe endpoints (see
`docs/methodology/healthchecks.md` for details):

| Endpoint | Purpose | Use for |
| :------- | :------ | :------ |
| `GET /live` | Process alive? | Kubernetes **liveness** probe |
| `GET /ready` | All dependencies up? | Kubernetes **readiness** probe |

When adding a new required external dependency (database table, third-party
API, etc.), add a corresponding check to the `readiness()` function in
`src/retire/main.py`.

### Prometheus Metrics

Metrics are defined in `src/retire/observability/metrics.py`.  To instrument
new code:

```python
from retire.observability.metrics import simulation_count_total

# In your simulation runner:
simulation_count_total.labels(return_model="lognormal").inc()
```

Available metrics:

| Metric | Type | Labels | Purpose |
| :----- | :--- | :----- | :------ |
| `retire_request_duration_seconds` | Histogram | `method`, `path`, `status` | HTTP latency |
| `retire_simulation_count_total` | Counter | `return_model` | Simulation throughput |
| `retire_job_queue_depth` | Gauge | — | Job backlog |
| `retire_ollama_request_duration_seconds` | Histogram | `operation` | AI advisor latency |

The `/metrics` endpoint is protected by `RETIRE_METRICS_TOKEN` (Bearer auth)
when that environment variable is set.  Leave it unset in local development to
allow unauthenticated scraping.

---


All tests should be run inside the Docker containers to ensure environment consistency.

### Backend Tests

```bash
# Run all backend tests
docker-compose exec backend pytest tests/ -v

# Run specific test file
docker-compose exec backend pytest tests/test_engine.py -v

# Run with coverage
docker-compose exec backend pytest --cov=src/retire
```

### Frontend Tests

```bash
# Run all frontend tests
docker-compose exec frontend pnpm test

# Run tests in watch mode
docker-compose exec frontend pnpm test:watch
```

---

## Submitting Changes

### Before Submitting

1. **Run all tests** - Both frontend and backend tests must pass.
2. **Check linting** - No `ruff` or `eslint` errors.
3. **Update documentation** - If you added a feature, update `README.md` or `GETTING_STARTED.md`.

### Commit Message Format

We follow conventional commits:

```
feat: add Roth conversion modeling
fix: resolve connection pool leak
docs: update deployment guide
test: add coverage for tax engine
chore: update dependencies
```

### Code Review Checklist

- [ ] Tests pass (frontend and backend)
- [ ] No lint errors
- [ ] Documentation updated
- [ ] No hardcoded secrets or PII
- [ ] Database migrations included (if schema changed)
