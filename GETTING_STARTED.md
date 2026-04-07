# 🚀 Getting Started Guide

This guide walks you through setting up the Monte Carlo Retire from scratch on a new computer.

---

## Prerequisites

Before starting, ensure you have:

| Software | Version | Check Command | Install |
|----------|---------|---------------|---------|
| Python | 3.10+ | `python3 --version` | [python.org](https://python.org) or `brew install python@3.14` |
| PostgreSQL | 16+ | `psql --version` | [postgresql.org](https://postgresql.org) or `brew install postgresql@16` |
| Git | 2.30+ | `git --version` | `brew install git` |

**Optional (for AI features):**
- [Ollama](https://ollama.ai) - Local LLM for AI-powered insights

---

## Step 1: Clone the Repository

```bash
# Clone the repository
git clone <repository-url>
cd retire

# Check structure is correct
ls -la
# Should see: run.py, pyproject.toml, src/, tests/, etc.
```

---

## Step 2: Set Up PostgreSQL

### macOS (Homebrew)

```bash
# Install PostgreSQL
brew install postgresql@16

# Start the service
brew services start postgresql@16

# Verify it's running
pg_isready
# Should output: "accepting connections"

# Create the database
createdb retire
```

### Linux (Ubuntu/Debian)

```bash
# Install PostgreSQL
sudo apt update
sudo apt install postgresql postgresql-contrib

# Start the service
sudo systemctl start postgresql
sudo systemctl enable postgresql

# Create database and user
sudo -u postgres createuser --interactive  # Enter: retire, n, n, n
sudo -u postgres createdb retire

# Set password (enter psql as postgres user)
sudo -u postgres psql
postgres=# ALTER USER retire PASSWORD 'retire_secure_pw';
postgres=# \q
```

### Docker (Alternative)

If you prefer Docker:

```bash
# Start PostgreSQL container
docker run --name retire-db \
  -e POSTGRES_USER=retire \
  -e POSTGRES_PASSWORD=retire_secure_pw \
  -e POSTGRES_DB=retire \
  -p 5432:5432 \
  -d postgres:16-alpine

# Verify
docker ps | grep retire-db
```

---

## Step 3: Configure Environment

```bash
# Copy the example environment file
cp .env.example .env

# Generate a secure secret key
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
# Copy the output

# Edit .env with your settings
# Option 1: Use a text editor
nano .env

# Option 2: Using sed (macOS)
sed -i '' 's/your-secret-key-change-in-production-min-32-chars/YOUR_GENERATED_KEY/' .env
```

### Minimum Required Settings

Edit `.env` and set at least:

```bash
# Required
RETIRE_AUTH_SECRET_KEY="<paste-your-generated-key-here>"

# Database (adjust if using different credentials)
RETIRE_DATABASE_URL="postgresql+asyncpg://retire:retire_secure_pw@localhost:5432/retire"
```

---

## Step 4: Start the Application

```bash
# Run the quick start script (handles everything!)
python3 run.py
```

The script will automatically:
1. ✅ Create a Python virtual environment (`.venv/`)
2. ✅ Install all dependencies
3. ✅ Run database migrations
4. ✅ Start the FastAPI backend server
5. ✅ Start the Streamlit UI

### Expected Output

```
╔═══════════════════════════════════════════╗
║     🎯 Monte Carlo Retire Quick Start     ║
╠═══════════════════════════════════════════╣
║  API Server:   http://localhost:8000      ║
║  API Docs:     http://localhost:8000/docs ║
║  Streamlit UI: http://localhost:8501      ║
║                                           ║
║  Press Ctrl+C to stop all services        ║
╚═══════════════════════════════════════════╝
```

---

## Step 5: Verify Installation

### Check the API

```bash
# Health endpoint
curl http://localhost:8000/health
# Expected: {"status":"healthy","database":"connected",...}

# Interactive docs
open http://localhost:8000/docs
```

### Check the UI

Open your browser to http://localhost:8501

You should see the Monte Carlo Retire dashboard.

### Run Tests (Optional but Recommended)

```bash
# Run the full test suite
python3 run.py --test

# Expected: 1269 passed, 0 failed
```

---

## First Time Usage

### Creating Your First Scenario

1. **Open the Streamlit UI** at http://localhost:8501
2. **Click "New Scenario"** in the sidebar
3. **Enter basic information:**
   - Name your scenario (e.g., "My Retirement Plan")
   - Enter birthdates for you (and spouse if applicable)
   - Set retirement age goals
4. **Add accounts:**
   - 401(k), IRA, Roth IRA, brokerage accounts
   - Enter current balances and contribution amounts
5. **Configure simulation:**
   - Set expected return assumptions
   - Choose withdrawal strategy
   - Configure tax settings
6. **Run simulation:**
   - Click "Run Monte Carlo"
   - View results and success probability

### API Usage (Alternative)

```bash
# Get API token (if auth is enabled)
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "your_user", "password": "your_pass"}'

# Create a scenario
curl -X POST http://localhost:8000/api/v1/scenarios \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{
    "name": "My Plan",
    "primary": {
      "name": "Me",
      "birth_date": "1985-06-15",
      "retirement_age": 65,
      "life_expectancy": 95,
      "state_of_residence": "CA"
    },
    "accounts": [{
      "name": "401k",
      "account_type": "traditional_401k",
      "owner": "primary",
      "balance": 100000,
      "annual_contribution": 23500
    }],
    "annual_expenses": 80000,
    "filing_status": "single"
  }'
```

---

## Troubleshooting

### Database Connection Issues

```bash
# Check PostgreSQL is running
pg_isready -h localhost -p 5432

# Check database exists
psql -l | grep retire

# Common fix: Start PostgreSQL
brew services start postgresql@16  # macOS
sudo systemctl start postgresql    # Linux

# Verify connection string
python3 -c "
from sqlalchemy import create_engine
engine = create_engine('postgresql://retire:retire_secure_pw@localhost:5432/retire')
conn = engine.connect()
print('Connected!')
conn.close()
"
```

### Port Already in Use

```bash
# Find process using port 8000
lsof -i :8000
# Kill it
kill -9 <PID>

# Or use a different port
python3 run.py --port 8001
```

### Python Version Issues

```bash
# Check Python version
python3 --version

# If using pyenv
pyenv install 3.12
pyenv local 3.12

# If using Homebrew
brew install python@3.12
/opt/homebrew/opt/python@3.12/bin/python3 run.py
```

### Virtual Environment Issues

```bash
# Remove and recreate
rm -rf .venv
python3 run.py --setup
```

### Tests Failing with Database Errors

```bash
# Ensure test database exists
createdb retire_test

# Set test environment
export RETIRE_ENV=testing
export RETIRE_DATABASE_URL="postgresql+asyncpg://retire:retire_secure_pw@localhost:5432/retire_test"

# Run tests
pytest tests/ -v
```

---

## Development Mode

For active development with hot reload:

```bash
# API only with hot reload
python3 run.py api --reload

# In a separate terminal: UI only
python3 run.py ui

# Run specific tests during development
python3 run.py --test -k "test_scenario"
```

---

## Docker Deployment (Alternative)

For a fully containerized setup:

```bash
# Copy environment
cp .env.example .env

# Edit .env (especially AUTH_SECRET_KEY)
nano .env

# Start all services
docker-compose up -d

# Check logs
docker-compose logs -f

# Stop services
docker-compose down
```

Access:
- API: http://localhost:8000
- UI: http://localhost:8501
- API Docs: http://localhost:8000/docs

---

## Next Steps

1. **Explore the UI** - Play with different scenarios
2. **Read API docs** - http://localhost:8000/docs
3. **Review architecture** - See `docs/MULTI_EXPERT_CODE_REVIEW.md`
4. **Run tests** - `python3 run.py --test`
5. **Configure OAuth** - Set up Google Sign-In for multi-user

---

## Getting Help

- **API Documentation**: http://localhost:8000/docs
- **Architecture Overview**: [docs/MULTI_EXPERT_CODE_REVIEW.md](docs/MULTI_EXPERT_CODE_REVIEW.md)
- **Code Health Report**: [CODE_REVIEW_REPORT.md](CODE_REVIEW_REPORT.md)

---

## Quick Reference

| Task | Command |
|------|---------|
| Start everything | `python3 run.py` |
| Start API only | `python3 run.py api` |
| Start UI only | `python3 run.py ui` |
| Run tests | `python3 run.py --test` |
| Setup/update deps | `python3 run.py --setup` |
| Docker start | `docker-compose up -d` |
| Docker stop | `docker-compose down` |
| Generate secret | `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
