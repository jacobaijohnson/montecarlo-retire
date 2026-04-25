# Monte Carlo Retire

**Monte Carlo retirement simulation with AI-powered insights.**

Run millions of simulations, model complex tax scenarios, stress-test against historical crises, and get personalized AI advice — all locally and privately. Designed as a self-hosted, Docker-first application.

![Docker](https://img.shields.io/badge/docker-ready-blue.svg)
![Next.js 15](https://img.shields.io/badge/next.js-15-black.svg)
![FastAPI](https://img.shields.io/badge/fastapi-0.110+-009688.svg)
![CI](https://github.com/jacobaijohnson/montecarlo-retire/actions/workflows/ci.yml/badge.svg)

---

## App Preview

<details>
<summary><strong>Login</strong> — Secure authentication with email/password, invite codes, and admin-managed registration</summary>

![Login](docs/screenshots/login.png)

</details>

<details>
<summary><strong>Scenario Dashboard</strong> — Manage all your retirement scenarios at a glance with success rates, balances, and quick actions</summary>

![Dashboard](docs/screenshots/dashboard.png)

</details>

<details>
<summary><strong>Stress Testing</strong> — Test against 7 historical market crises, from the Great Depression to the 2022 Bear Market</summary>

![Stress Testing](docs/screenshots/stress-test.png)

</details>

<details>
<summary><strong>AI Retirement Advisor</strong> — Personalized retirement advice powered by a local Ollama LLM, no data leaves your server</summary>

![AI Advisor](docs/screenshots/advisor.png)

</details>

<details>
<summary><strong>Scenario Creation Wizard</strong> — Guided 6-step wizard covering income, expenses, assets, Social Security, and tax strategy</summary>

![New Scenario](docs/screenshots/new-scenario.png)

</details>

<details>
<summary><strong>Advanced Analytics</strong> — Sensitivity analysis, tax optimization insights, and what-if scenario modeling</summary>

![Analytics](docs/screenshots/analytics.png)

</details>

<details>
<summary><strong>Admin: User Management</strong> — Role-based access control with Admin, Trusted, and User tiers</summary>

![Admin Users](docs/screenshots/admin-users.png)

</details>

<details>
<summary><strong>Settings</strong> — Profile, invite codes, simulation engine, AI advisor, and compliance/branding options</summary>

![Settings](docs/screenshots/settings.png)

</details>

---

## Quick Start (Docker)

Monte Carlo Retire is distributed as a single-container Docker image (LSIO-style) that includes the frontend, backend, and SQLite database. Everything is configured through a `.env` file and a `docker-compose.lsio.yml`.

### 1. Prerequisites

- **Docker** and **Docker Compose** installed on your host machine.

### 2. Create the `.env` File

All secrets and configuration live in a single `.env` file placed in the same directory as `docker-compose.lsio.yml`. Copy the template and edit it:

```bash
cp .env.lsio.example .env
```

Here is the full `.env` file with all available options:

```dotenv
# ============================================================================
# Monte Carlo Retire — Environment Configuration
# Copy this file to .env and edit the values:
#   cp .env.lsio.example .env
# ============================================================================

# --- Required (change these before first boot) ---

# Admin account (created on first boot)
ADMIN_EMAIL=admin@localhost
ADMIN_PASSWORD=__REPLACE_ME_AT_FIRST_BOOT__

# Auth secrets (generate each with: openssl rand -base64 32)
BETTER_AUTH_SECRET=__GENERATE_VIA_openssl_rand_base64_32__
RETIRE_AUTH_SECRET_KEY=__GENERATE_VIA_openssl_rand_base64_32__

# --- Networking ---

# Public URL — change when using a reverse proxy or Cloudflare Tunnel
BETTER_AUTH_URL=http://localhost:4010

# CORS origins — must match BETTER_AUTH_URL
RETIRE_CORS_ORIGINS=http://localhost:4010

# --- Cloudflare Tunnel (optional — exposes app to the internet) ---
# 1. Create a tunnel at https://one.dash.cloudflare.com → Networks → Tunnels
# 2. Paste your tunnel token below
# 3. Update BETTER_AUTH_URL and RETIRE_CORS_ORIGINS to your public domain
#    e.g. https://retire.example.com
# When active, RETIRE_AUTH_MODE is automatically enforced to "required".
# TUNNEL_TOKEN=

# --- Optional ---

# Registration policy: closed | open | allowlist | invite | approval
REGISTRATION_POLICY=closed

# Timezone
TZ=America/Los_Angeles

# User/Group IDs (match your host user: run `id` to find yours)
PUID=1000
PGID=1000

# Ollama AI advisor (optional — comment out ollama service if not needed)
OLLAMA_HOST=http://ollama:11434
```

### 3. Docker Compose Configuration

Here is the full `docker-compose.lsio.yml` that powers the single-container deployment:

```yaml
services:
  montecarlo-retire:
    build:
      context: .
      dockerfile: Dockerfile.lsio
    container_name: montecarlo-retire
    environment:
      # LSIO standard
      - PUID=${PUID:-1000}
      - PGID=${PGID:-1000}
      - TZ=${TZ:-Etc/UTC}
      # Admin account (created on first boot)
      - ADMIN_EMAIL=${ADMIN_EMAIL:-admin@localhost}
      - ADMIN_PASSWORD=${ADMIN_PASSWORD:?Set ADMIN_PASSWORD in .env}
      # Auth secrets
      - BETTER_AUTH_SECRET=${BETTER_AUTH_SECRET:?Set BETTER_AUTH_SECRET in .env}
      - BETTER_AUTH_URL=${BETTER_AUTH_URL:-http://localhost:4010}
      - RETIRE_AUTH_SECRET_KEY=${RETIRE_AUTH_SECRET_KEY:?Set RETIRE_AUTH_SECRET_KEY in .env}
      - RETIRE_AUTH_MODE=required
      - RETIRE_CORS_ORIGINS=${RETIRE_CORS_ORIGINS:-http://localhost:4010}
      # Registration
      - REGISTRATION_POLICY=${REGISTRATION_POLICY:-closed}
      # AI Advisor (optional)
      - OLLAMA_HOST=${OLLAMA_HOST:-http://ollama:11434}
      # Cloudflare Tunnel (optional — set TUNNEL_TOKEN in .env to activate)
      - TUNNEL_TOKEN=${TUNNEL_TOKEN:-}
    volumes:
      - ./config:/config
    ports:
      - 4010:4010
    healthcheck:
      test: ["/etc/s6-overlay/scripts/healthcheck"]
      interval: 30s
      timeout: 10s
      start_period: 45s
      retries: 3
    restart: unless-stopped

  # Optional: Ollama AI Service (comment out if running separately)
  ollama:
    image: ollama/ollama:latest
    container_name: montecarlo-retire-ollama
    volumes:
      - ollama_data:/root/.ollama
    ports:
      - 11434:11434
    restart: unless-stopped

volumes:
  ollama_data:
    driver: local
```

### 4. Start the Application

```bash
docker compose -f docker-compose.lsio.yml up -d
```

The app will be available at **http://localhost:4010**. Log in with the `ADMIN_EMAIL` and `ADMIN_PASSWORD` you set in `.env`.

---

## Cloudflare Tunnel (Optional)

Expose the app to the internet without opening any ports or running a reverse proxy. The LSIO container has `cloudflared` built in — just provide a tunnel token.

1. Go to [Cloudflare Zero Trust](https://one.dash.cloudflare.com) and navigate to **Networks > Tunnels**.
2. Create a new tunnel and copy the **tunnel token**.
3. In your `.env` file, uncomment and set:
   ```dotenv
   TUNNEL_TOKEN=eyJhIjoiYWJjZGVm...your-token-here
   BETTER_AUTH_URL=https://retire.example.com
   RETIRE_CORS_ORIGINS=https://retire.example.com
   ```
4. Restart the container:
   ```bash
   docker compose -f docker-compose.lsio.yml up -d
   ```
5. Access the app at your Cloudflare domain — no port forwarding needed.

When `TUNNEL_TOKEN` is set, the container automatically enforces `RETIRE_AUTH_MODE=required` to prevent unauthenticated internet access. Tunnel logs are written to `./config/logs/cloudflared.log`.

---

## Health Checks

The container includes a built-in health check defined in `docker-compose.lsio.yml`. Docker runs it automatically every 30 seconds and reports the status in `docker compose ps`:

```bash
$ docker compose -f docker-compose.lsio.yml ps
NAME                  STATUS                  PORTS
montecarlo-retire     Up 2 minutes (healthy)  0.0.0.0:4010->4010/tcp
```

For detailed per-service status, run the health check script directly:

```bash
$ docker exec montecarlo-retire /etc/s6-overlay/scripts/healthcheck
[health] frontend: ok
[health] backend:  ok
[health] tunnel:   ok        (or "disabled" when no TUNNEL_TOKEN is set)
```

Individual service checks are also available:

```bash
docker exec montecarlo-retire curl -sf http://127.0.0.1:4010/        # Frontend
docker exec montecarlo-retire curl -sf http://127.0.0.1:8000/health   # Backend API
docker exec montecarlo-retire curl -sf http://127.0.0.1:2000/ready    # Tunnel (when active)
```

| Port | Service | Endpoint | Description |
| --- | --- | --- | --- |
| 4010 | Frontend (Next.js) | `/` | Web UI — the main entry point |
| 8000 | Backend (FastAPI) | `/health` | API health and `/docs` for Swagger UI |
| 2000 | Cloudflare Tunnel | `/ready` | Tunnel connectivity status (only when active) |

---

## Deployment Options

### Option A: Single Container (Recommended for Home Labs)

The `docker-compose.lsio.yml` file shown above uses the `Dockerfile.lsio` build, which packages the Next.js frontend, FastAPI backend, and SQLite database into a single Alpine-based container managed by `s6-overlay`.

This is the easiest way to deploy Monte Carlo Retire on a NAS, Unraid, or standard Linux server.

### Option B: Multi-Container (Recommended for Scale)

For higher concurrency or team environments, use the standard `docker-compose.yml` which splits the services and uses PostgreSQL:

```bash
cp .env.example .env
# Edit .env — replace all __REPLACE_ and __GENERATE_ sentinels

# Create the secrets directory (gitignored — never commit these files)
mkdir -p secrets
openssl rand -base64 32 > secrets/better_auth_secret.txt
echo "your-strong-db-password" > secrets/postgres_password.txt
chmod 600 secrets/*.txt

docker compose up -d
```

#### Docker Secrets Pattern

The multi-container stack uses [Docker secrets](https://docs.docker.com/compose/use-secrets/) to avoid exposing credentials via `docker inspect` or compose environment variable leakage:

| Secret file | Used by | Description |
|---|---|---|
| `secrets/better_auth_secret.txt` | `retire-frontend`, `retire-api` | Better Auth signing key |
| `secrets/postgres_password.txt` | `postgres`, `pgbouncer`, `retire-api`, `retire-frontend` | PostgreSQL password |

The `secrets/` directory is listed in `.gitignore`. Only `secrets/.gitkeep` is tracked in version control — all `*.txt` secret files are excluded automatically.

This stack includes: Next.js Frontend, FastAPI Backend, PostgreSQL Database, PgBouncer (Connection Pooling), and Ollama (Optional AI Advisor).

---

## Architecture

```
montecarlo-retire/
├── .env.lsio.example         # Environment template — copy to .env
├── docker-compose.lsio.yml   # Single-container stack
├── docker-compose.yml        # Multi-container stack
├── Dockerfile.lsio           # Single-container build (s6-overlay)
├── Dockerfile                # Backend-only build
├── frontend/                 # Next.js 15 React application
│   ├── src/app/              # App router pages
│   ├── src/components/       # UI components (Tailwind v4)
│   └── src/lib/              # Better Auth & API clients
├── src/retire/               # FastAPI Python backend
│   ├── api/                  # REST endpoints
│   ├── engine/               # Simulation engines (Monte Carlo, Tax, RMD)
│   └── db/                   # SQLite/PostgreSQL models
└── root/etc/s6-overlay/      # s6 service definitions
    ├── scripts/
    │   └── healthcheck       # Comprehensive health check script
    └── s6-rc.d/
        ├── svc-backend/      # FastAPI (port 8000)
        ├── svc-frontend/     # Next.js (port 4010)
        └── svc-cloudflared/  # Cloudflare Tunnel (optional, port 2000 metrics)
```

### Key Features

- **Monte Carlo Simulation** — Run millions of retirement scenarios locally
- **Tax Engine** — Federal progressive brackets + 28 state tax systems
- **Withdrawal Strategies** — Fixed, guardrails, VPW, bucket strategies
- **Social Security** — Claiming optimization with mortality-weighted NPV
- **RMD Calculator** — Required Minimum Distributions with SECURE 2.0
- **Multi-User Auth** — Secure authentication via Better Auth
- **Role-Based Access** — Admin, trusted, and viewer roles with invite codes
- **Cloudflare Tunnel** — Built-in secure internet exposure without port forwarding

---

## Data and Backups

All persistent data is stored in the `./config/` directory (mapped via Docker volume):

| Path | Contents |
| --- | --- |
| `./config/db/` | SQLite databases (retirement.db, auth.db) |
| `./config/logs/` | Service logs (backend.log, frontend.log, cloudflared.log) |
| `./config/backups/` | Automated backups |

Back up the entire `./config/` directory to preserve all data.

---

## Security

Monte Carlo Retire is designed for self-hosting with privacy in mind:

- **No external telemetry** or tracking.
- **Local AI** support via Ollama (no data sent to OpenAI/Anthropic unless configured).
- **Secure Auth** with bcrypt hashing, HTTP-only cookies, and CSRF protection.
- **Rate Limiting** on authentication endpoints to prevent brute-force attacks.
- **Automatic auth enforcement** when exposed via Cloudflare Tunnel.

See [SECURITY.md](SECURITY.md) for vulnerability reporting and architecture details.

---

## Development

If you want to modify the code or contribute, you can run the development environment using Docker:

```bash
# Start the development database
docker compose up -d db

# The frontend and backend can be run locally for hot-reloading
# See CONTRIBUTING.md for local development setup instructions
```

---

## License

MIT License. See [LICENSE](LICENSE) for details.

---

## Acknowledgments

- Monte Carlo methodology inspired by Kitces, Pfau, and Bengen
- Guardrails strategy based on Income Labs / "Beyond Monte Carlo"
- SSA Period Life Tables for mortality-weighted calculations
- SECURE 2.0 Act for updated RMD rules
