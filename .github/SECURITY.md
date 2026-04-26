# Security Policy

> **Canonical location:** This file lives at `.github/SECURITY.md` and is
> automatically displayed by GitHub on the repository's Security tab.

---

## Supported Versions

| Version | Supported          |
| :------ | :----------------- |
| 0.3.x   | ✅ Yes             |
| 0.2.x   | ✅ Yes (security patches only) |
| < 0.2   | ❌ No              |

---

## Reporting a Vulnerability

**Do not open a public GitHub issue for security vulnerabilities.**

### Preferred channel — GitHub Private Advisories (GHSA)

Use GitHub's built-in private vulnerability reporting:
<https://github.com/jacobaijohnson/montecarlo-retire/security/advisories>

Click **"Report a vulnerability"** to open a confidential draft advisory.
Maintainers are notified immediately and the report stays private until a fix
is coordinated and released.

### Alternative — Email

If you prefer email, send a report to:

```
security@[placeholder — set SECURITY_CONTACT in your fork's env]
```

*(Replace this placeholder with a real address before deploying your own
instance.)*

### What to include

1. A description of the vulnerability and its potential impact.
2. Step-by-step reproduction instructions (curl commands, request bodies, …).
3. The Monte Carlo Retire version you are testing (output of
   `curl http://localhost:8000/api/v1/version` or the Docker image tag).
4. Your deployment environment (Docker, bare metal, OS, architecture).
5. Any proof-of-concept code or screenshots (attach to the GHSA draft).

---

## Response SLA

| Severity | Acknowledgement | Fix / Mitigation Target |
| :------- | :-------------- | :---------------------- |
| **Critical** (CVSS ≥ 9.0) | 48 hours | 7 calendar days |
| **High** (CVSS 7.0–8.9)   | 48 hours | 5 business days |
| **Medium** (CVSS 4.0–6.9) | 5 business days | 30 calendar days |
| **Low** (CVSS < 4.0)      | Next release cycle | Best effort |

The SLA clock starts when the report is **received and triaged** (not when
first submitted).  Critical findings may warrant an out-of-band patch release
outside the normal release cadence.

---

## Security Architecture

### Authentication — Better Auth + JWKS Bridge + JWT Verification

```mermaid
sequenceDiagram
    participant U  as User / Browser
    participant FE as Next.js Frontend<br/>(Better Auth)
    participant BE as FastAPI Backend

    U->>FE: POST /api/auth/sign-in (email + password)
    FE->>FE: bcrypt verify; create session cookie (HTTP-only, SameSite=Lax)
    FE-->>U: Set-Cookie: better-auth.session_token

    U->>BE: GET /api/v1/scenarios<br/>Authorization: Bearer <JWT>
    BE->>FE: GET <frontend_url>/api/auth/jwks (JWKS public keys, cached 5 min)
    FE-->>BE: { keys: [ RS256 public key ] }
    BE->>BE: pyjwt.decode(token, key, algorithms=["RS256","ES256"])<br/>validate iss, aud, exp, token_type=access
    BE->>BE: Scope query: WHERE owner_id = claims.sub
    BE-->>U: 200 OK { scenarios: [...] }
```

Key properties:

* **Algorithm allow-list** — only `RS256` and `ES256`; `none` / `HS256` are
  rejected at the JWKS verifier level.
* **SSRF protection on JWKS URL** — private/link-local/metadata IPs are
  blocked; only the configured `RETIRE_FRONTEND_URL` is contacted.
* **`token_type` claim** — access tokens must carry `token_type=access`;
  refresh tokens are rejected on bearer endpoints.
* **Local user row** — on first verified JWKS request a `UserORM` row is
  upserted keyed by `provider_id = claims.sub`; no synthetic users.

### CSP / Cookie Attributes / CSRF

| Mechanism | Configuration |
| :-------- | :------------ |
| **Content-Security-Policy** | Set by `next.config.js`; no `unsafe-eval`; `unsafe-inline` replaced by per-response nonce (P2.5). |
| **Session cookie** | `HttpOnly`, `SameSite=Lax`, `Secure` in production.  Set by Better Auth. |
| **CSRF** | Better Auth's origin-check middleware validates the `Origin` / `Referer` header on state-mutating requests. |
| **CORS** | `allow_credentials=True` only with an explicit origin allow-list; `*` is rejected. |
| **X-Frame-Options** | `DENY` — prevents clickjacking. |
| **X-Request-ID** | Every response carries a UUID correlating backend logs to client requests. |

### Authorization — Row-Level Scoping

Every SQL query in `db/repository.py` that reads or writes a scenario,
simulation result, or comparison injects `WHERE owner_id = :user_id`.  The
`user_id` is taken from the verified JWT `sub` claim — never from user-supplied
request parameters.

### Transport Security

Monte Carlo Retire does not terminate TLS itself.  Deploy behind a reverse
proxy (Nginx, Caddy, Traefik) or cloud load balancer that enforces HTTPS in
production.

---

## Dependency Management

Dependencies are locked via `pnpm-lock.yaml` (frontend) and `uv.lock`
(backend).  Run the following periodically:

```bash
pnpm audit          # frontend
pip-audit           # backend (install with: pip install pip-audit)
trivy image ghcr.io/jacobaijohnson/montecarlo-retire-backend:latest
```

Dependabot is configured (`.github/dependabot.yml`) to open weekly PRs for
pip, npm, Docker, and GitHub Actions dependency updates.
