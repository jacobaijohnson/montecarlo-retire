# Changelog

All notable changes to Monte Carlo Retire will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.4.0] — 2026-04-26

This release closes a six-stream code review (2026-04-25, see `docs/reviews/2026-04-25/`)
addressing ~437 findings across security, financial correctness, architecture, frontend,
infra, UX, and AI-slop dimensions. The cumulative changeset spans 30+ stacked PRs covering
foundations (Alembic, tooling, dead-code removal), security hardening (auth, JWKS, CSP,
prompt-injection, IDOR), financial-math correctness (Monte Carlo, SS, tax, annuity,
Decimal), architecture (job queue, engine consolidation), frontend (UX bugs, design-system
primitives, IA pivot), infra (SHA-pinned actions, Docker hardening), and observability
(structlog, Prometheus, /live, /ready).

This is a 0.x release — the API is settling but not yet committed. Breaking changes
between minor versions remain possible until 1.0.

### ⚠️ Breaking changes

- **Refresh token API**: `/auth/refresh` now requires the token in the request body
  (was query parameter). Old clients passing `?refresh_token=...` will fail with 422.
- **JWKS configuration**: `RETIRE_JWKS_AUDIENCE` and `RETIRE_JWKS_ISSUER` env vars are now
  REQUIRED. Startup fails if unset. Audience and issuer are now verified.
- **JWKS algorithms**: hard-pinned to `RS256` and `ES256`. Tokens signed with `HS256`
  or `none` are rejected before decode.
- **Bearer token type enforcement**: refresh tokens used as bearer access are rejected.
  Clients must use access tokens for authenticated requests.
- **Schema migration**: `scenarios.owner_id` is now `NOT NULL` and indexed. Existing
  installations must run `alembic stamp head && alembic upgrade head` after upgrade.
  Orphan scenarios (owner_id IS NULL) are backfilled to the first user; if you have
  multiple users, REVIEW BEFORE UPGRADING.
- **Per-user data isolation**: All scenario-scoped routes now require authentication
  and filter by `owner_id`. Cross-user access returns 404 (not 403, to avoid leaking
  existence). Anonymous read access (previously allowed in `OPTIONAL` auth mode) is
  removed.
- **Money serialization**: API responses serialize `Decimal` as JSON strings (e.g.
  `"1000.50"` instead of `1000.5`). Clients parsing as `Number` will receive strings;
  parse via `parseFloat`/`Decimal.from_str`.
- **LedgerTransaction.commit()**: raises `NotImplementedError` instead of silently
  returning a UUID without persisting. Use `scenario.update_balances()` directly until
  ledger persistence is implemented.
- **Frontend demo mode**: client-side auth-store no longer attempts demo paths. Demo
  mode is now isolated under `/api/demo/*` with HMAC-signed cookies and is intended
  for separate deployments.
- **Frontend BFF rewrite**: Next.js `/api/*` rewrite tightened to `/api/v1/*` only.
  Backend endpoints under `/api/v2`, `/api/admin`, etc. are no longer proxied — they
  are owned by the BFF. If you depend on transparent proxying, update your client.
- **CSP**: `unsafe-eval` and `unsafe-inline` removed from `script-src`. Per-response
  nonce required. Inline scripts will be blocked unless they carry a matching nonce.
- **Compose port binding**: Postgres, PgBouncer, Frontend, Ollama bound to
  `127.0.0.1` only. To expose externally, configure a reverse proxy.
- **`.env*.example` sentinels**: Placeholder secrets like `changeme` replaced with
  `__REPLACE_ME_AT_FIRST_BOOT__`. Entrypoint refuses to start with sentinels present.
- **Dockerfile entrypoint**: `docker-entrypoint.sh` is now actually wired as the
  container entrypoint (was previously dead code). Migrations run on boot. If you have
  custom entrypoint overrides, verify they don't conflict.
- **Healthcheck split**: `/health` removed in favor of `/live` and `/ready`. Update
  any external health probes.
- **`python-jose` dependency removed** (CVEs); migrated to `pyjwt[crypto]`. Custom
  code that imported `from jose import ...` will fail.
- **Removed dead code (~3,800 LOC)**: `simulation_facade.py`, `OrthogonalArrayEngine`,
  fictional 2024-2070 historical projections, IRMAA backward-compat aliases, six
  phase-named test files. If you had imports targeting these, switch to the canonical
  source per the migration notes.

### Security

- JWKS algorithm allow-list (`RS256`, `ES256`); reject `HS256`/`none` before decode (#48)
- JWKS host SSRF guard — reject private/link-local/metadata IPs (#48)
- JWKS audience and issuer verification required (#48)
- Refresh-token rotation on use; revoke all on replay (#55)
- Refresh token body-only (was query string); rate-limited (#55)
- Bcrypt moved off the event loop via `asyncio.to_thread` (#55)
- `_DUMMY_HASH` actually exercised — closes timing side-channel (#55)
- CORS wildcard rejected when `allow_credentials=True` (#55)
- `X-Forwarded-For` trusted only from configured proxies (#55)
- Per-user data isolation across all scenario-scoped routes (P2.1, follow-up)
- Default-OFF Ollama LAN port scan; restricted to RFC1918 when enabled (#51)
- Ollama host SSRF guard — reject metadata IPs / hostnames (#51)
- Prompt-injection fence + system-prompt guardrail on all LLM calls (#51)
- Circuit breaker on Ollama outages (#51)
- PDF magic-byte verification + path-traversal hardening with `Path.is_relative_to` (#51)
- Allow-list for Ollama model pulls (was authenticated SSRF) (#51)
- Frontend demo-mode HMAC-signed cookies; Better Auth-only client store (#50)
- BFF rewrite tightened to `/api/v1` only (#50)
- CSP per-response nonce; `unsafe-eval` removed (#50)
- HTML-escaped `user.name` in password-reset email (#50)
- DB URL credential redaction in logs and ValueError (#52)
- Compose ports bound to `127.0.0.1` only (#52)
- `cap_drop: [ALL]` + `no-new-privileges` + `read_only` on every service (#52)
- `BETTER_AUTH_SECRET` and DB password via Docker secrets (#52)
- All GitHub Actions SHA-pinned to 40-char commit SHAs (#54)
- Trivy CRITICAL+HIGH scan blocks release on CVE (#54)
- Cosign keyless signing + SBOM attestation on every released image (#54)
- SHA256-verified s6-overlay and cloudflared downloads in `Dockerfile.lsio` (#57)
- `tini` as PID 1 for proper signal handling (#57)
- Sentinel secrets in `.env*.example` refuse to boot when uncorrected (#52)

### Correctness — Monte Carlo & Financial

- Lognormal `μ` formula corrected in `advanced_monte_carlo.py` and
  `enhanced_monte_carlo.py` (#53)
- Stochastic inflation no longer collapsed to deterministic; per-sim AR(1) paths
  preserved (#53)
- Historical bootstrap RNG seeded — results reproducible (#53)
- Parallel and sequential simulation paths produce identical results for the same
  scenario (income streams, debts, healthcare, real estate now in both) (#53)
- VaR off-by-one fixed; Calmar annualization no longer assumes monthly data (#53)
- Antithetic transform applied at draw stage (preserves correlation structure) (#53)
- Deflation no longer clamped to zero in inflation correlation matrix (#53)
- `np.math.factorial` (removed in NumPy 2) replaced with `math.factorial` (#53)
- `stats.gamma` misuse replaced with `scipy.special.gammaln` (#53)
- Hypothesis-based property tests cover lognormal moment-matching, correlation
  PSD, parallel/sequential agreement (#53)
- Social Security AIME uses per-year `SS_WAGE_BASE_HISTORY` (1937-2025) (#58)
- AIME indexing uses SSA Average Wage Index (was constant growth rate) (#58)
- WEP (Windfall Elimination Provision) implemented (#58)
- GPO (Government Pension Offset) implemented (#58)
- SS taxation provisional income includes tax-exempt interest (#58)
- SS taxable income capped at 85% in withdrawal bracket-space calc (#58)
- Additional Medicare Tax (0.9%) applied only to wages + self-employment (#62)
- Standard deduction subtracted in Roth conversion and RMD tax computation (#62)
- IRMAA threshold/surcharge functions require `year` parameter (#62)
- AMT scaffold added; `final_tax = max(regular_tax, amt)` (#62)
- FICA wage base projected via AWI (was CPI) (#62)
- RSU withholding no longer double-counts via instance-state mutation (#62)
- Annuity life-expectancy formula no longer inverted; `conditional_le(70) >
  conditional_le(65) - 5` (#56)
- VPW scalar and vectorized strategies unified around the annuity-factor formula (#56)
- Single RMD-age source of truth in `rmd.py` (#56)
- Cohort-aware RMD start age (1960+ uses 75 per SECURE 2.0) (#56)
- Per-lot cost basis with FIFO/LIFO/AVERAGE methods (#56)
- 25% missed-RMD excise tax modeled (#56)
- `LedgerTransaction.commit()` raises instead of silently no-op'ing (#61)
- `MONEY_PRECISION` unified to `Decimal('0.01')` cents (#61)
- Empty ledger transactions correctly report as not balanced (#61)
- Money fields use `Decimal` at the Pydantic boundary (#66)
- `money_round` renamed to `money_round_half_up`; `money_round_banker` added (#66)
- Removed process-wide `getcontext().prec` mutation in `utils/money.py` (#66)

### Architecture

- Alembic introduced; baseline revision matches commit `603cce3`; entrypoint runs
  `alembic upgrade head` on boot (#46)
- `Base.metadata.create_all` scoped to test environment only (#46)
- `simulation_facade.py` (43 lines, zero callers) deleted (#49)
- Six phase-named test files (~3,400 LOC) deleted; salvaged behavioral asserts
  redistributed to per-module test files (#49 + #68)
- `OrthogonalArrayEngine` (~200 LOC, zero callers) deleted (#49)
- Fictional 2024–2070 market projections in `historical.py` deleted (#49)
- `__str__` no-op overrides on exception classes deleted (#49)
- IRMAA backward-compat aliases deleted; `IRMAA_THRESHOLDS_BY_YEAR` is canonical (#49)
- Six `try/except ImportError` chains for non-existent `utils.*` modules inlined (#49)

### Frontend / UX

- `MOCK_SCENARIOS` removed from production scenarios page; wired to `useScenarios()` (#65)
- Number inputs treat empty as undefined; gate via `Number.isFinite` (no more `NaN`
  in scenario forms) (#65)
- Delete and clone buttons wired to mutations with Radix `AlertDialog` confirm + 5s
  undo toast (#65)
- React Query cache cleared on logout; per-user query keys (#65)
- Per-call timeout overrides; long endpoints (advisor, simulation) use `timeout: 0` (#65)
- New design-system input primitives: `<MoneyInput>`, `<PercentInput>`, `<AgeInput>`,
  `<DateInput>` — replace raw decimal-percentage inputs (#63)
- Fan chart bands rendered correctly via paired `<Area>`; legend explains 90%/50%
  bands; data-table fallback for screen readers (#63)
- Locale-aware `formatCurrency` and new `formatCurrencyCompact` helper (#63)

### Observability

- `structlog` with JSON renderer in production; pretty-printer in dev (#64)
- Per-request `X-Request-ID` middleware with structlog binding (#64)
- Prometheus metrics: request duration, simulation count, job queue depth, Ollama
  latency. `/metrics` endpoint protected by `RETIRE_METRICS_TOKEN` (#64)
- `/live` (always 200) and `/ready` (DB / JWKS / Alembic-at-head / Ollama if enabled)
  split (#64)
- `.github/SECURITY.md` expanded with SLA, GHSA reporting, mermaid JWKS flow diagram (#64)
- `docs/methodology.md` documents data sources, return models, tax tables (#64)

### Build / CI

- `ruff` + `mypy` + `black` + `pyright` configured in `pyproject.toml` (#47)
- `pytest-cov`, `pytest-xdist`, `pytest-mock`, `hypothesis` added to dev extras (#47)
- pytest `asyncio_mode = "strict"`; markers registered; selective `filterwarnings` (#47)
- Pre-commit hooks: `ruff`, `ruff-format`, `mypy`, `bandit` (broadened scope) (#47)
- Brittle `bash -c grep` pre-commit hooks rewritten as Python under `scripts/checks/` (#47)
- `check_error_exposure.py` rewritten with AST to catch f-strings, concatenation,
  `logger.error(e)` patterns (#47)
- All GitHub Actions pinned to 40-char SHAs (#54)
- Multi-arch builds (`linux/amd64,linux/arm64`) with `provenance: true` and
  `sbom: true` (#54)
- Trivy + Cosign + SBOM in release workflow (#54)
- Workflow permissions reduced to least-privilege (#54)
- `uv sync --frozen` in CI for reproducible installs (#54)
- Test secrets moved to repo Settings → Secrets and variables → Actions (#54)
- `set -euo pipefail` in entrypoint and helper scripts (#57)
- `tini` as PID 1; `docker-entrypoint.sh` wired as ENTRYPOINT (was dead code) (#57)
- Base images pinned to immutable digests (#57)
- s6-overlay and cloudflared downloads SHA-verified (#57)
- `shadow` package dropped from runtime layer (#57)
- `docker-compose.dev.yml` created (was referenced by CONTRIBUTING but missing) (#57)

### Tests

- 4 Hypothesis property test modules: tax invariants, SS invariants, withdrawal
  invariants, simulator determinism (#68)
- 21 new tax-engine correctness tests (#62)
- 9 new SS correctness tests (#58)
- 17 new annuity / VPW / RMD / per-lot / missed-RMD tests (#56)
- Architecture tests forbid `test_phase*.py` re-introduction and grep-as-assertion
  patterns (#68)
- Salvaged behavioral asserts redistributed to module-named test files (#68)

### Migration / upgrade notes

1. Set `RETIRE_JWKS_AUDIENCE` and `RETIRE_JWKS_ISSUER` before deploy.
2. Set `CI_TEST_RETIRE_AUTH_SECRET` and `CI_TEST_BETTER_AUTH_SECRET` in repo Settings.
3. Provision `secrets/better_auth_secret.txt` and `secrets/postgres_password.txt` if
   using Docker secrets per #52.
4. After deploying the new image, run `alembic stamp head` ONCE on each existing
   installation to mark the baseline, then subsequent deploys auto-upgrade via
   the entrypoint.
5. Replace any `cp .env.lsio.example .env` with `cp .env.lsio.example .env` AND
   replace every `__REPLACE_*` / `__GENERATE_*` sentinel before booting.
6. If you depended on the `OPTIONAL` auth mode allowing unauthenticated access to
   scenarios, that's gone — every request must now be authenticated.
7. If you have orphan scenarios (owner_id IS NULL), they will be backfilled to the
   first user. If you have multiple users, audit before deploying.
8. If you depended on `python-jose`, switch to `pyjwt[crypto]`.
9. If you have client code that parses `Decimal` JSON fields as `Number`, update
   to handle string responses.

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
- Web UI for scenario management and visualization.
- Docker Compose deployment with PostgreSQL and PgBouncer.
- AI-powered retirement advisor via Ollama integration.
- Pre-commit hooks with Ruff linting.
