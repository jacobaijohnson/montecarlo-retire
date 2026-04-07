# Monte Carlo Retire

**Monte Carlo retirement simulation with AI-powered insights.**

Run millions of simulations, model complex tax scenarios, stress-test against historical crises, and get personalized AI advice — all locally and privately. Designed as a self-hosted, Docker-first application.

![Docker](https://img.shields.io/badge/docker-ready-blue.svg)
![Next.js 15](https://img.shields.io/badge/next.js-15-black.svg)
![FastAPI](https://img.shields.io/badge/fastapi-0.110+-009688.svg)
![CI](https://github.com/jacobaijohnson/montecarlo-retire/actions/workflows/ci.yml/badge.svg)

---

## Quick Start (Docker)

Monte Carlo Retire is distributed as a single-container Docker image (LSIO-style) that includes the frontend, backend, and SQLite database.

### 1. Prerequisites

- **Docker** and **Docker Compose** installed on your host machine.

### 2. Create the `.env` File

All secrets and configuration live in a single `.env` file next to `docker-compose.lsio.yml`. Copy the template and edit it:

```bash
cp .env.lsio.example .env
```

Open `.env` in your editor and set the **required** values:

```dotenv
# --- Required (change these before first boot) ---

# Admin account (created on first boot)
ADMIN_EMAIL=admin@localhost
ADMIN_PASSWORD=changeme                # ← pick a strong password

# Auth secrets (generate each with: openssl rand -base64 32)
BETTER_AUTH_SECRET=<paste-random-string-here>
RETIRE_AUTH_SECRET_KEY=<paste-random-string-here>

# --- Networking ---

# Public URL — change when using a reverse proxy or Cloudflare Tunnel
BETTER_AUTH_URL=http://localhost:4010
RETIRE_CORS_ORIGINS=http://localhost:4010

# --- Cloudflare Tunnel (optional — exposes app to the internet) ---
# See the "Cloudflare Tunnel" section below for setup instructions.
# TUNNEL_TOKEN=

# --- Optional ---

REGISTRATION_POLICY=closed             # closed | open | allowlist | invite
TZ=America/Los_Angeles
PUID=1000
PGID=1000
OLLAMA_HOST=http://ollama:11434
```

### 3. Start the Application

```bash
docker compose -f docker-compose.lsio.yml up -d
```

The app will be available at **http://localhost:4010**. Log in with the `ADMIN_EMAIL` and `ADMIN_PASSWORD` you set in `.env`.

---

## Cloudflare Tunnel (Optional)

Expose the app to the internet without opening any ports or running a reverse proxy. The LSIO container has `cloudflared` built in — just provide a tunnel token.

1. Go to [Cloudflare Zero Trust](https://one.dash.cloudflare.com) and navigate to **Networks > Tunnels**.
2. Create a new tunnel and copy the **tunnel token**.
3. In your `.env` file, add:
   ```dotenv
   TUNNEL_TOKEN=<your-tunnel-token>
   BETTER_AUTH_URL=https://retire.example.com
   RETIRE_CORS_ORIGINS=https://retire.example.com
   ```
4. Restart the container:
   ```bash
   docker compose -f docker-compose.lsio.yml up -d
   ```
5. Access the app at your Cloudflare domain — no port forwarding needed.

When `TUNNEL_TOKEN` is set, the container automatically enforces `RETIRE_AUTH_MODE=required` to prevent unauthenticated internet access.

---

## Health Checks

The container includes a comprehensive health check that monitors all running services. Docker automatically runs this every 30 seconds, but you can also check manually:

```bash
# Full health check (frontend + backend + tunnel if active)
docker exec montecarlo-retire /etc/s6-overlay/scripts/healthcheck

# Individual service checks
docker exec montecarlo-retire curl -sf http://127.0.0.1:4010/     # Frontend
docker exec montecarlo-retire curl -sf http://127.0.0.1:8000/health  # Backend API
docker exec montecarlo-retire curl -sf http://127.0.0.1:2000/ready   # Tunnel (when active)
```

The health check script reports the status of each service:

```
[health] frontend: ok
[health] backend:  ok
[health] tunnel:   ok        (or "disabled" when no TUNNEL_TOKEN is set)
```

---

## Deployment Options

### Option A: Single Container (Recommended for Home Labs)

The `docker-compose.lsio.yml` file uses the `Dockerfile.lsio` build, which packages the Next.js frontend, FastAPI backend, and SQLite database into a single Alpine-based container managed by `s6-overlay`.

This is the easiest way to deploy Monte Carlo Retire on a NAS, Unraid, or standard Linux server.

### Option B: Multi-Container (Recommended for Scale)

For higher concurrency or team environments, use the standard `docker-compose.yml` which splits the services and uses PostgreSQL:

```bash
cp .env.example .env
# Edit .env with your secrets
docker compose up -d
```

This stack includes: Next.js Frontend, FastAPI Backend, PostgreSQL Database, PgBouncer (Connection Pooling), and Ollama (Optional AI Advisor).

---

## Architecture

```
montecarlo-retire/
├── frontend/                 # Next.js 15 React application
│   ├── src/app/              # App router pages
│   ├── src/components/       # UI components (Tailwind v4)
│   └── src/lib/              # Better Auth & API clients
├── src/retire/               # FastAPI Python backend
│   ├── api/                  # REST endpoints
│   ├── engine/               # Simulation engines (Monte Carlo, Tax, RMD)
│   └── db/                   # SQLite/PostgreSQL models
├── root/etc/s6-overlay/      # s6 service definitions
│   └── s6-rc.d/
│       ├── svc-backend/      # FastAPI (port 8000)
│       ├── svc-frontend/     # Next.js (port 4010)
│       └── svc-cloudflared/  # Cloudflare Tunnel (optional)
├── Dockerfile.lsio           # Single-container build
├── docker-compose.lsio.yml   # Single-container stack
└── docker-compose.yml        # Multi-container stack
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

All persistent data is stored in the `./config/` directory:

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
