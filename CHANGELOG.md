# Changelog

All notable changes to Monte Carlo Retire will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-04-07

### Added

- **Next.js 15 frontend** with Better Auth, React 19, and Tailwind CSS v4.
- **Forgot Password flow** with console-logged reset links (no SMTP dependency).
- **Change Password** form on the Settings > Profile page.
- **Role-based access control** with admin, trusted, and viewer roles.
- **Invite code system** for controlled user registration.
- **Admin settings panel** for simulation defaults, AI advisor config, and branding.
- **LSIO single-container deployment** via `Dockerfile.lsio` and `docker-compose.lsio.yml`.
- **Security headers** (CSP, X-Frame-Options, HSTS, Referrer-Policy) in `next.config.js`.
- **Docker health checks** in all Dockerfiles.
- **Error boundaries** and loading states for graceful failure recovery.
- **168 automated tests** across frontend and backend.

### Changed

- Upgraded Next.js from 14.2.35 to 15.5.14, patching 4 known CVEs.
- Consolidated 12 per-request `new Pool()` instances into a shared singleton.
- Moved `@types/*` packages from dependencies to devDependencies.
- Pruned 14 unused frontend dependencies (Radix UI, react-hook-form, zod, etc.).
- Switched LSIO base image from `ubuntu:24.04` to `alpine:3.20` for smaller image size.

### Security

- Fixed connection pool exhaustion vulnerability under concurrent load.
- Added Content-Security-Policy header to prevent XSS and data injection.
- Added X-Frame-Options DENY to prevent clickjacking.
- Ensured email enumeration protection on the forgot-password endpoint.

## [0.1.0] - 2026-02-09

### Added

- Initial release with Monte Carlo simulation engine.
- FastAPI backend with SQLite persistence.
- Streamlit UI for scenario management and visualization.
- Docker Compose deployment with PostgreSQL and PgBouncer.
- AI-powered retirement advisor via Ollama integration.
- Pre-commit hooks with Ruff linting.
