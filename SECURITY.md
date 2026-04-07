# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| 0.2.x | Yes |
| < 0.2 | No |

## Reporting a Vulnerability

If you discover a security vulnerability in Monte Carlo Retire, please report it responsibly. **Do not open a public GitHub issue.**

Instead, please email the maintainer directly or use GitHub's private vulnerability reporting feature (Security tab > "Report a vulnerability").

When reporting, please include:

1. A description of the vulnerability and its potential impact.
2. Steps to reproduce the issue.
3. The version of Monte Carlo Retire you are running.
4. Your deployment environment (Docker, bare metal, OS, etc.).

We will acknowledge receipt within 48 hours and aim to provide a fix or mitigation within 7 days for critical issues.

## Security Architecture

Monte Carlo Retire is designed as a self-hosted application with the following security properties:

**Authentication** is handled by Better Auth with bcrypt password hashing, secure HTTP-only session cookies, and CSRF protection via the `better-auth` origin check. Password reset tokens are time-limited (1 hour) and single-use.

**Authorization** is enforced at two layers. The Next.js frontend API routes verify the session and check the user's role (`admin`, `trusted`, `viewer`) before processing requests. The FastAPI backend independently validates JWTs via JWKS and scopes all database queries to the authenticated user's ID.

**Data isolation** ensures that each user can only access their own retirement scenarios and simulation results. All SQL queries are parameterized to prevent injection attacks.

**Transport security** is the deployer's responsibility. Monte Carlo Retire does not terminate TLS itself; it expects a reverse proxy (Nginx, Caddy, Traefik) or cloud load balancer to handle HTTPS in production.

**Security headers** are configured in `next.config.js` and include Content-Security-Policy, X-Frame-Options (DENY), X-Content-Type-Options (nosniff), Referrer-Policy, and Permissions-Policy.

## Dependency Management

Dependencies are locked via `pnpm-lock.yaml` (frontend) and `uv.lock` (backend). We recommend running `pnpm audit` and `pip-audit` periodically to check for known vulnerabilities in transitive dependencies.
