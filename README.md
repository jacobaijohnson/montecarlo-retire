# 🎯 Monte Carlo Retire

**Monte Carlo retirement simulation with AI-powered insights.**

Run millions of simulations, model complex tax scenarios, stress-test against historical crises, and get personalized AI advice—all locally and privately.

![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)
![PostgreSQL 16+](https://img.shields.io/badge/postgresql-16+-blue.svg)
![Tests](https://img.shields.io/badge/tests-1269%20passed-brightgreen.svg)

---

## 🚀 Quick Start

### 1. Prerequisites

- **Python 3.10+** - `brew install python@3.14`
- **PostgreSQL 16+** - Optional! Only needed for multi-user features

### 2. Install & Run

```bash
# Install dependencies (creates .venv automatically)
python run.py --setup

# Start the app (smart start - auto-detects PostgreSQL)
python run.py

# Or start UI only (no database needed!)
python run.py ui
```

### 3. Database Management

The app intelligently manages PostgreSQL:

```bash
python run.py --db-status       # Check PostgreSQL status
python run.py --db-setup        # Set up user/database (local PostgreSQL)
python run.py --db-only         # Start PostgreSQL via Docker
python run.py --db-stop         # Stop PostgreSQL Docker container
```

**💡 No database needed for basic use!** The Streamlit UI with Monte Carlo simulations, tax calculations, and scenario comparisons works without PostgreSQL. Database is only needed for multi-user features and API access.

That's it! The app will:
- Create a virtual environment automatically
- Install all dependencies
- Start the API server at http://localhost:8000
- Start the Streamlit UI at http://localhost:8501
- Open API docs at http://localhost:8000/docs

**Press Ctrl+C to stop** — gracefully shuts down all services.

---

## 📖 Usage Guide

### Running the Application

```bash
# Default: Start both API + UI
python run.py

# API server only (with hot reload for development)
python run.py api --reload

# Streamlit UI only
python run.py ui

# Custom ports
python run.py --port 8502

# Show help
python run.py --help
```

### Running Tests

```bash
# Run all tests
python run.py --test

# Run specific tests
python run.py --test -k "test_auth"

# Run with coverage
python run.py --test --cov=retire

# Or directly with pytest (after activating venv)
source .venv/bin/activate
pytest tests/ -v
```

### Setup & Dependencies

```bash
# Install/update dependencies
python run.py --setup

# Manual venv activation
source .venv/bin/activate
```

---

## 🐳 Docker Deployment

For production or team environments, see the full [Deployment Guide](docs/DEPLOYMENT_GUIDE.md).

**Quick Docker start:**

```bash
# Start with Docker Compose
python run.py --docker

# Or manually
docker-compose up -d

# Stop
docker-compose down
```

Docker includes:
- PostgreSQL 16
- FastAPI backend
- Streamlit UI
- Ollama for AI features (optional)

---

## ⚙️ Configuration

### Environment Variables

Create a `.env` file or set environment variables:

```bash
# Required for production
RETIRE_AUTH_SECRET_KEY="your-secret-key-min-32-chars"  # Generate with: python -c "import secrets; print(secrets.token_urlsafe(32))"

# Database
RETIRE_DATABASE_URL="postgresql+asyncpg://user:pass@localhost:5432/retire"

# Environment
RETIRE_ENV="development"  # or "production", "testing"
RETIRE_DEBUG="true"       # Set to "false" in production

# Server
RETIRE_HOST="127.0.0.1"
RETIRE_PORT="8000"

# CORS (comma-separated origins)
RETIRE_CORS_ORIGINS="http://localhost:8501,http://localhost:3000"

# Auth
RETIRE_AUTH_MODE="optional"  # or "required", "disabled"
```

### Database Setup

```bash
# PostgreSQL via Homebrew
brew install postgresql@16
brew services start postgresql@16

# Create database
createdb retire

# Run migrations (automatic on startup, or manually)
python migrations.py
```

---

## 🧪 Testing

### Test Configuration

Tests use PostgreSQL by default for full integration testing:

```bash
# Set test database URL
export RETIRE_DATABASE_URL="postgresql+asyncpg://user:pass@localhost:5432/retire_test"
export RETIRE_ENV="testing"
export RETIRE_AUTH_SECRET_KEY="test-secret-key-for-testing-only-32chars!"

# Run tests
pytest tests/ -v
```

### Test Categories

| Category | Tests | Description |
|----------|-------|-------------|
| Unit Tests | 892 | Core business logic |
| Integration Tests | 248 | Database & API integration |
| API Tests | 58 | REST endpoint validation |
| Auth Tests | 71 | Authentication & security |

### CI/CD Integration

Example GitHub Actions workflow:

```yaml
name: Tests
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16-alpine
        env:
          POSTGRES_USER: retire_test
          POSTGRES_PASSWORD: retire_test_pw
          POSTGRES_DB: retire_test
        ports:
          - 5432:5432
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5

    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev]"

      - name: Run tests
        env:
          RETIRE_DATABASE_URL: postgresql+asyncpg://retire_test:retire_test_pw@localhost:5432/retire_test
          RETIRE_ENV: testing
          RETIRE_AUTH_SECRET_KEY: test-secret-key-for-testing-only-32chars!
        run: pytest tests/ -v --tb=short
```

---

## 🏗️ Architecture

```
retire/
├── src/retire/           # Main application
│   ├── api/              # FastAPI REST endpoints
│   ├── auth/             # Authentication (JWT, API keys, WebAuthn)
│   ├── db/               # Database models & repositories
│   ├── engine/           # Simulation engines
│   │   ├── monte_carlo.py    # Monte Carlo simulation
│   │   ├── tax_engine.py     # Federal & state tax calculations
│   │   └── withdrawal.py     # Withdrawal strategies
│   └── models/           # Domain models
├── tests/                # Test suite (1269 tests)
├── streamlit_app.py      # Streamlit UI
├── run.py                # Quick start script
├── migrations.py         # Database migrations
└── docker-compose.yml    # Docker deployment
```

### Key Features

- **Monte Carlo Simulation** - Run millions of retirement scenarios
- **Tax Engine** - Federal progressive brackets + 28 state tax systems (CA, NY, NJ, TX, FL, WA, etc.)
- **Withdrawal Strategies** - Fixed, guardrails, VPW, bucket strategies
- **Social Security** - Claiming optimization with mortality-weighted NPV
- **RMD Calculator** - Required Minimum Distributions with SECURE 2.0
- **Roth Conversion** - Tax-efficient conversion strategies
- **Multi-User Auth** - JWT tokens, API keys, WebAuthn/passkeys

---

## 📚 API Documentation

When running, visit http://localhost:8000/docs for interactive API documentation.

### API Versioning

All API endpoints use the `/api/v1/` prefix.

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/scenarios` | GET, POST | List/create scenarios |
| `/api/v1/scenarios/{id}` | GET, PUT, DELETE | Manage scenario |
| `/api/v1/scenarios/{id}/clone` | POST | Clone scenario |
| `/api/v1/simulations/{id}` | POST | Run simulation |
| `/api/v1/auth/register` | POST | Register user |
| `/api/v1/auth/login` | POST | Login |
| `/api/v1/auth/api-keys` | GET, POST | Manage API keys |
| `/health` | GET | Health check |

### List Filtering & Sorting

The `/api/v1/scenarios` endpoint supports:

```bash
# Query parameters
GET /api/v1/scenarios?search=retirement&sort_by=updated_at&sort_order=desc&limit=50&offset=0

# Available sort fields: name, created_at, updated_at, total_balance
# Sort order: asc, desc
```

---

## 🔒 Security

### Production Checklist

- [ ] Set `RETIRE_AUTH_SECRET_KEY` (required in production)
- [ ] Set `RETIRE_ENV=production`
- [ ] Set `RETIRE_DEBUG=false`
- [ ] Configure CORS origins (remove localhost)
- [ ] Use HTTPS in production
- [ ] Set strong database credentials

### Authentication Modes

```bash
RETIRE_AUTH_MODE="required"   # All endpoints require auth
RETIRE_AUTH_MODE="optional"   # Auth available but not required
RETIRE_AUTH_MODE="disabled"   # No authentication
```

---

## 🛠️ Development

### Project Setup

```bash
# Clone repository
git clone <repo-url>
cd retire

# Setup with dependencies
python run.py --setup

# Activate virtual environment
source .venv/bin/activate

# Run with hot reload
python run.py api --reload
```

### Code Quality

```bash
# Run linter
ruff check .

# Run type checker
mypy src/

# Format code
black src/ tests/
```

### Adding Tests

```bash
# Run specific test file
pytest tests/test_auth_service.py -v

# Run with coverage
pytest --cov=retire --cov-report=html

# Run in parallel
pytest -n auto
```

---

## 📄 License

MIT

---

## 🙏 Acknowledgments

- Monte Carlo methodology inspired by Kitces, Pfau, and Bengen
- Guardrails strategy based on Income Labs / "Beyond Monte Carlo"
- SSA Period Life Tables for mortality-weighted calculations
- SECURE 2.0 Act for updated RMD rules
