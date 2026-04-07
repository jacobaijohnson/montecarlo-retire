# Architecture

This document describes the system architecture of Monte Carlo Retire, a self-hosted retirement planning application built on a two-tier design: a **Next.js 15 frontend** handling authentication and UI, and a **FastAPI backend** providing the simulation engine and REST API.

---

## System Overview

```
┌─────────────────────────────────────────────────────┐
│                   Docker Container                   │
│  (LSIO single-container or multi-service compose)    │
│                                                      │
│  ┌──────────────────────┐  ┌──────────────────────┐ │
│  │   Next.js Frontend   │  │   FastAPI Backend     │ │
│  │   (Port 3000)        │  │   (Port 8000)         │ │
│  │                      │  │                       │ │
│  │  - Better Auth       │  │  - Monte Carlo Engine │ │
│  │  - React 19 UI       │  │  - Tax Engine         │ │
│  │  - Tailwind CSS v4   │  │  - Withdrawal Logic   │ │
│  │  - Admin Settings    │  │  - RMD Calculator     │ │
│  │  - User Management   │  │  - Social Security    │ │
│  │                      │  │  - AI Advisor (Ollama)│ │
│  └──────────┬───────────┘  └──────────┬────────────┘ │
│             │                         │               │
│  ┌──────────▼───────────┐  ┌──────────▼────────────┐ │
│  │   PostgreSQL         │  │   SQLite              │ │
│  │   (Auth database)    │  │   (Scenario data)     │ │
│  └──────────────────────┘  └──────────────────────┘  │
└─────────────────────────────────────────────────────┘
```

---

## Frontend Architecture

The frontend is a Next.js 15 application using the App Router with React 19 and Tailwind CSS v4. It serves as both the user interface and the authentication layer.

### Route Structure

| Route Group | Purpose | Auth Required |
| :--- | :--- | :--- |
| `(auth)/login` | Email and password login | No |
| `(auth)/register` | New user registration | No |
| `(auth)/forgot-password` | Password reset request | No |
| `(auth)/reset-password` | Password reset with token | No |
| `(dashboard)/scenarios` | Scenario management | Yes |
| `(dashboard)/settings` | User profile and app settings | Yes |
| `(dashboard)/admin/*` | User management and access control | Admin only |

### Authentication Flow

Authentication is handled by **Better Auth** with a PostgreSQL-backed session store:

1. User submits credentials to Better Auth via the Next.js API route (`/api/auth/[...all]`)
2. Better Auth validates credentials, creates a session, and sets an HTTP-only cookie
3. The frontend reads session state via `authClient.useSession()`
4. API routes verify the session server-side via `auth.api.getSession()`
5. The FastAPI backend receives a JWT (signed by Better Auth's JWKS) in the `Authorization` header and verifies it via the JWKS endpoint

### Shared Database Pool

All frontend API routes use a **singleton PostgreSQL connection pool** (`src/lib/db.ts`) to prevent connection exhaustion. The pool is configured with sensible defaults (max 20 connections, 30-second idle timeout) and is shared across all API route handlers.

### Security Headers

The Next.js configuration applies the following security headers to all responses: `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-DNS-Prefetch-Control: on`, and a restrictive `Permissions-Policy`.

---

## Backend Architecture

The FastAPI backend is a stateless REST API that provides the core simulation engine and financial calculation services.

### Module Structure

```
src/retire/
├── api/                    # FastAPI route handlers
│   ├── scenarios.py        # CRUD for retirement scenarios
│   ├── simulations.py      # Monte Carlo simulation endpoints
│   ├── comparisons.py      # Side-by-side scenario comparison
│   ├── advisor.py          # AI advisor (Ollama integration)
│   └── auth.py             # Backend auth routes
├── auth/                   # Authentication subsystem
│   ├── config.py           # Auth configuration (modes, CORS, JWKS)
│   ├── dependencies.py     # FastAPI dependency injection (require_auth)
│   ├── models.py           # Pydantic auth models (User, Token)
│   └── service.py          # Auth service (password hashing, JWT, sessions)
├── db/                     # Database layer
│   ├── engine.py           # SQLAlchemy async engine setup
│   ├── models.py           # ORM models (User, Scenario, RefreshToken)
│   ├── repository.py       # Data access layer
│   └── audit.py            # Audit logging
├── engine/                 # Core simulation engine
│   ├── simulator.py        # Monte Carlo simulation runner
│   ├── tax_engine.py       # Federal, state, capital gains, NIIT
│   ├── rmd.py              # Required Minimum Distribution (SECURE 2.0)
│   ├── social_security.py  # AIME, PIA, bend points, spousal benefits
│   ├── withdrawal.py       # Five withdrawal strategies + IRMAA
│   ├── sensitivity.py      # Sensitivity analysis
│   ├── monte_carlo.py      # Core MC return generator
│   ├── historical.py       # Historical S&P 500 bootstrap
│   ├── asset_allocation.py # Cholesky-correlated multi-asset returns
│   └── ollama_advisor.py   # Local LLM integration via Ollama
├── models/                 # Domain models (Pydantic v2)
│   ├── scenario.py         # Retirement scenario models
│   └── simulation.py       # Simulation result models
├── config.py               # Application settings (Pydantic BaseSettings)
└── main.py                 # FastAPI app factory with lifespan management
```

### Authentication Modes

The backend supports three authentication modes, configured via the `RETIRE_AUTH_MODE` environment variable:

| Mode | Behavior |
| :--- | :--- |
| `required` | All API endpoints require a valid JWT or session token |
| `optional` | Endpoints work with or without authentication |
| `local` | Authentication is bypassed; a synthetic local user is injected |

In production, the backend verifies JWTs issued by Better Auth using the **JWKS endpoint** (`/.well-known/jwks.json`). If JWKS verification fails, it falls back to local HS256 verification for backward compatibility.

### Rate Limiting

The backend implements in-memory rate limiting on authentication endpoints to prevent brute-force attacks.

---

## Data Architecture

The application uses two separate databases, each optimized for its workload.

**PostgreSQL** (managed by Better Auth) stores authentication data: users, sessions, accounts, and verification tokens. This database is accessed by the Next.js frontend via the shared connection pool.

**SQLite** (managed by the FastAPI backend) stores retirement scenario data, simulation results, and application state. SQLite was chosen for its zero-configuration deployment, single-file backup simplicity, and excellent read performance for the single-user or small-team use case.

---

## Deployment Architecture

Monte Carlo Retire supports two Docker deployment models.

### LSIO Single-Container (Recommended)

A single Docker container based on Alpine Linux runs both the Next.js frontend and FastAPI backend using **s6-overlay** as the process supervisor. This is the simplest deployment option and is recommended for most users.

### Multi-Service Compose

For advanced users who want to scale services independently, the `docker-compose.yml` runs each service in its own container with a shared Docker network.

---

## Design Decisions

**Better Auth over NextAuth/Auth.js**: Better Auth is the successor to Auth.js (which officially merged into Better Auth). It provides a simpler API, built-in email/password support, and first-class PostgreSQL session storage without the complexity of adapter patterns.

**SQLite for scenario data**: Retirement scenarios are per-user, read-heavy, and rarely concurrent. SQLite provides zero-configuration deployment, single-file backups, and excellent performance for this workload.

**Singleton connection pool**: Creating a new PostgreSQL connection pool per API request leads to connection exhaustion under load. The shared singleton pool in `src/lib/db.ts` ensures efficient connection reuse.

**Console-only password reset**: For a self-hosted application, SMTP configuration adds significant complexity. Password reset links are logged to stdout (visible via `docker logs`), and the admin provides the link to the user.

**Security headers in Next.js config**: Rather than relying on a reverse proxy to add security headers, they are configured directly in `next.config.js` to ensure they are always present regardless of the deployment topology.
