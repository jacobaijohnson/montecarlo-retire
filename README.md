# 🎯 Monte Carlo Retire

**Monte Carlo retirement simulation with AI-powered insights.**

Run millions of simulations, model complex tax scenarios, stress-test against historical crises, and get personalized AI advice—all locally and privately. Designed as a self-hosted, Docker-first application.

![Docker](https://img.shields.io/badge/docker-ready-blue.svg)
![Next.js 15](https://img.shields.io/badge/next.js-15-black.svg)
![FastAPI](https://img.shields.io/badge/fastapi-0.110+-009688.svg)
![Tests](https://img.shields.io/badge/tests-168%20passed-brightgreen.svg)

---

## 🚀 Quick Start (Docker)

Monte Carlo Retire is distributed as a single-container Docker image (LSIO-style) that includes the frontend, backend, and SQLite database.

### 1. Prerequisites

- **Docker** and **Docker Compose** installed on your host machine.

### 2. Configure Environment

Create a `.env` file from the template:

```bash
cp .env.lsio.example .env
```

Edit the `.env` file to set your secure secrets:

```bash
# Generate a secure 32-character secret
# e.g., openssl rand -hex 32
RETIRE_AUTH_SECRET_KEY="your-secure-random-string-here"

# Set the URL where you will access the app
BETTER_AUTH_URL="http://localhost:3000"
```

### 3. Start the Application

Start the container using Docker Compose:

```bash
docker-compose -f docker-compose.lsio.yml up -d
```

That's it! The app will be available at:
- **Frontend UI:** http://localhost:3000
- **Backend API Docs:** http://localhost:8000/docs

---

## 🐳 Deployment Options

### Option A: Single Container (Recommended for Home Labs)

The `docker-compose.lsio.yml` file uses the `Dockerfile.lsio` build, which packages the Next.js frontend, FastAPI backend, and SQLite database into a single Alpine-based container managed by `s6-overlay`.

This is the easiest way to deploy Monte Carlo Retire on a NAS, Unraid, or standard Linux server.

### Option B: Multi-Container (Recommended for Scale)

For higher concurrency or team environments, use the standard `docker-compose.yml` which splits the services and uses PostgreSQL:

```bash
cp .env.example .env
# Edit .env with your secrets
docker-compose up -d
```

This stack includes:
- Next.js Frontend
- FastAPI Backend
- PostgreSQL 16 Database
- PgBouncer (Connection Pooling)
- Ollama (Optional AI Advisor)

See the full [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) for advanced configurations, reverse proxy setup, and backup strategies.

---

## 🏗️ Architecture

```
montecarlo-retire/
├── frontend/             # Next.js 15 React application
│   ├── src/app/          # App router pages
│   ├── src/components/   # UI components (Tailwind v4)
│   └── src/lib/          # Better Auth & API clients
├── src/retire/           # FastAPI Python backend
│   ├── api/              # REST endpoints
│   ├── engine/           # Simulation engines (Monte Carlo, Tax, RMD)
│   └── db/               # SQLite/PostgreSQL models
├── Dockerfile.lsio       # Single-container build
├── docker-compose.yml    # Multi-container stack
└── docker-compose.lsio.yml # Single-container stack
```

### Key Features

- **Monte Carlo Simulation** - Run millions of retirement scenarios locally
- **Tax Engine** - Federal progressive brackets + 28 state tax systems
- **Withdrawal Strategies** - Fixed, guardrails, VPW, bucket strategies
- **Social Security** - Claiming optimization with mortality-weighted NPV
- **RMD Calculator** - Required Minimum Distributions with SECURE 2.0
- **Multi-User Auth** - Secure authentication via Better Auth
- **Role-Based Access** - Admin, trusted, and viewer roles with invite codes

---

## 🔒 Security

Monte Carlo Retire is designed for self-hosting with privacy in mind:

- **No external telemetry** or tracking.
- **Local AI** support via Ollama (no data sent to OpenAI/Anthropic unless configured).
- **Secure Auth** with bcrypt hashing, HTTP-only cookies, and CSRF protection.
- **Strict Security Headers** (CSP, X-Frame-Options, HSTS) enforced by Next.js.
- **Connection Pooling** to prevent database exhaustion under load.

See [SECURITY.md](SECURITY.md) for vulnerability reporting and architecture details.

---

## 🛠️ Development

If you want to modify the code or contribute, you can run the development environment using Docker:

```bash
# Start the development database
docker-compose up -d db

# The frontend and backend can be run locally for hot-reloading
# See CONTRIBUTING.md for local development setup instructions
```

---

## 📄 License

MIT License. See [LICENSE](LICENSE) for details.

---

## 🙏 Acknowledgments

- Monte Carlo methodology inspired by Kitces, Pfau, and Bengen
- Guardrails strategy based on Income Labs / "Beyond Monte Carlo"
- SSA Period Life Tables for mortality-weighted calculations
- SECURE 2.0 Act for updated RMD rules
