# Contributing to Monte Carlo Retire

Welcome! This guide helps you contribute effectively to the Monte Carlo Retire project.

---

## Table of Contents

- [Getting Started](#getting-started)
- [Project Structure](#project-structure)
- [Code Style](#code-style)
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

## Testing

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
