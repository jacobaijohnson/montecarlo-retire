# Architecture / Design Review

**Reviewer:** Opus 4.7.

**Executive summary:** Ambitious, feature-rich self-hosted retirement planner that grew organically from a single-author SQLite tool into a multi-user, multi-container, AI-assisted product. Breadth is impressive — Monte Carlo with regime switching / EVT / antithetic, tax engine, RMD, SS, glide paths, annuities, sensitivity analysis, Ollama bridge, JWKS auth — but **structural maturity has not kept up with feature surface**. Codebase *names* the right abstractions (protocols, repository, façade, hexagonal-ish layout) yet implements them as a god-class simulator with a 2,604-line file (`engine/simulator.py`). System held together by global module-state caches, defensive `try/except ImportError` against modules that don't exist (`utils.*`), no migrations, **no per-user data isolation in the scenario API**, and a parallel Better-Auth-and-local-JWT auth stack whose two halves don't agree on what a "user" is. Deployment story (LSIO single-container + Postgres multi-container) is the most polished and reusable layer.

---

## Strengths

- **Deployment topology is genuinely good.** `Dockerfile.lsio` (multi-stage, scipy-trimmed, OpenBLAS dedup, debug-stripped) plus `s6-overlay`-supervised `svc-backend` / `svc-frontend` / `svc-cloudflared`. Optional Cloudflare Tunnel + auto-enforced `RETIRE_AUTH_MODE=required`.
- **Variance reduction & dynamics are first-class concepts.** Antithetic, LHS, Sobol, jump diffusion, regime switching, EVT tails plumbed through a `dynamics_model` switch.
- **Sequence-of-returns risk is a first-class concept** (`engine/sequence_risk.py`, `_in_risk_zone`).
- **Architectural test enforcement** — `tests/test_architecture.py` programmatically asserts auth-on-mutating-routes, rate-limit-on-auth-routes, no `str(exception)` leakage in API code.
- **PgBouncer `FOR UPDATE SKIP LOCKED` job queue** (`db/jobs.py`) is the right primitive.
- **JWKS bridge** (`auth/jwks_verifier.py`) is the modern correct pattern.
- **Decimal-based money math** (`utils/money.py`) for non-vectorized financial calculations exists.
- **Pydantic v2 + SQLAlchemy 2.0 async + asyncpg** are the right modern Python choices.

---

## Critical Design Issues

### C1. No per-user data isolation (multi-tenancy is broken)
`src/retire/api/scenarios.py:186-235,238-287`; `src/retire/db/repository.py:28-77`. `owner_id` exists on `ScenarioORM` but is *nullable* "for backward compatibility." `get_all` and `get_by_id` never filter by `owner_id`. `list_scenarios` uses `require_auth(required=False)` and ignores `user`. **Direction:** non-null indexed `owner_id`; tenant-scoping decorator/dependency injecting `WHERE owner_id = :current_user_id`; SQLAlchemy `with_loader_criteria`.

### C2. The `Simulator` is a 2,604-line god class
`src/retire/engine/simulator.py`. Single class responsible for: input validation, return generation (3 paths), correlated multi-asset draws, glide paths, CAPE adjustments, withdrawal routing, RMDs (primary + spouse), Social Security with COLA, FICA, healthcare costs, debt amortization, real-estate cash flows + sales, dividend reinvestment, qualified vs. ordinary dividend tax, expense-ratio drag, rebalancing, Roth conversion, cost-basis tracking, percentile aggregation, sample-run extraction, VaR/CVaR/Sortino/risk-grade, stress tests, result assembly. Module-level cache, mutates `_CACHE_MAX_SIZE`. Two near-identical chunk paths. **Direction:** decompose into pipeline of small components implementing protocols.

### C3. No schema migrations
`src/retire/db/engine.py:137-177`. `init_db` calls `Base.metadata.create_all`; no Alembic. **Direction:** Alembic; `alembic upgrade head` in entrypoint.

### C4. CPU-bound simulator runs synchronously inside async routes
`src/retire/api/simulations.py:65-115`. SSE variant works around it with `threading.Thread + queue.Queue + run_in_executor` polling. "in-flight job recovery" imports `utils.background_simulation` **that does not exist in the repo**, silently swallows `ImportError`. **Direction:** Use `db/jobs.py` (already 80% present); `POST /simulations/{id}/run` enqueues + returns `202 Accepted + job_id`.

### C5. Two auth systems with inconsistent identity
`src/retire/auth/dependencies.py:48-137`. Better Auth (frontend) + local HS256 (backend). Tries JWKS, then HS256. JWKS-verified user not in local DB → fabricates synthetic `User(id=claims.sub, role=USER, created_at=None)`. Anything joining `scenarios.owner_id → users.id` is a phantom FK. Roles in Better Auth tables invisible to backend. **Direction:** Better Auth authoritative; upsert local `UserORM` keyed by `provider_id = claims.sub` on first JWKS-verified request.

---

## Major Design Issues

- **M1.** Engine not pluggable — `protocols.py` decorative; `simulator.py:354-392,1450-1537` instantiates concrete classes via `if/elif` on enums. **Direction:** Registry pattern.
- **M2.** Domain model anemic and unit-less — Money is `float`; Rates are `float`; Ages are `int`. Mixes "$" / "decimal rate" / "percent" with no type help.
- **M3.** `Scenario` Pydantic model carries mutable cache + `threading.Lock`. Pydantic models are values; values shouldn't have hidden state.
- **M4.** JSON-blob denormalization in scenario table — `db/models.py:153-184`. `primary_person`, `spouse_person`, `income_streams`, `real_estate`, `debts`, `healthcare_config` all `Column(JSON)`.
- **M5.** SQLAlchemy 1.x-style `Column(...)` columns under 2.x `DeclarativeBase`. Missing `Mapped[T] = mapped_column(...)`.
- **M6.** Dual cache layer with global mutable state — `_simulation_cache`, `_CACHE_MAX_SIZE`, `cache_simulation_result` (lines 59-103) plus `lru_cache` on `_get_cached_tax_engine`/`_get_cached_rmd_calculator`/`_get_cached_ss_calculator` (lines 137-185). `_CACHE_MAX_SIZE` mutated by `Simulator.__init__`.
- **M7.** AI integration ambition exceeds safeguards — `ollama_advisor.py` (1,384 lines). Five system prompts, per-method context-stuffing, conversation-history logging that imports `utils.conversation_history` (**module does not exist**, silently no-ops), LAN-scanning of `192.168.x.x` and `10.0.x.x`, prompts producing numbers like "your success rate could improve by 5–8%" with no grounding back to simulator.
- **M8.** Frontend ↔ backend contract unsynchronized — bespoke Pydantic per route, hand-typed TS interfaces, no zod, no OpenAPI codegen.
- **M9.** Two simulation entry points with subtly different semantics — `_run_sequential` calls `_simulate_year` plus applies real-estate/debt/healthcare/income-stream extras; `_run_chunk_simulation` / parallel workers call `_simulate_year` *without* those extras. Same scenario produces materially different results depending on simulation count.
- **M10.** Memory guardrails silently lower simulation count — API path raises 400; engine path silently auto-reduces and mutates `self.config.num_simulations`.

---

## Refactoring Opportunities

- **R1.** Collapse the four "advanced" engine modules — `monte_carlo`, `enhanced_monte_carlo` (4,485 lines!), `advanced_monte_carlo`, `beyond_monte_carlo`, `modern_techniques`. One module per concept, files ~400 lines.
- **R2.** Tax knowledge leaks — `_estimate_effective_tax_rate`, `_calculate_roth_conversion`, `withdrawal.py` IRMAA tables. Centralize behind `TaxRegime`.
- **R3.** Make `simulation_facade.py` actually load-bearing or delete it.
- **R4.** Repository scenario update is N+1 — `repository.py:195-215` runs `update(...)` per modified account.
- **R5.** SSE endpoint should be SSE-native, not thread+queue+poll.
- **R6.** Healthcheck depth — `/health` only checks DB; add `/ready` (deeper) vs `/live`.
- **R7.** Vestigial `utils.*` imports — `utils.background_simulation`, `utils.conversation_history`, `utils.constants`. Restore or delete.
- **R8.** Observability is stdlib-only — no `structlog`, no correlation IDs, no metrics, no tracing.

---

## Architecture target (hexagonal)

```
src/retire/domain/          # pure, no I/O, no fastapi, no sqlalchemy
src/retire/application/     # use cases
src/retire/ports/           # protocols
src/retire/adapters/
    inbound/{http,sse,cli}/
    outbound/{postgres,sqlite,ollama,better_auth}/
```

Engine ≈ domain; `db/` + `auth/jwks_verifier.py` ≈ outbound adapters; `api/` ≈ inbound adapter. Renaming + import-linter ruleset.

---

## Naming / Convention nits

- Four "advanced" Monte Carlo modules — pick one taxonomy.
- `_run_chunk_simulation` vs `_run_chunk_simulation_with_progress` — duplicated bodies.
- Issue tags as code comments — `FIN-004 FIX`, `DS-002`, `Critical Fix #3`. Belong in commits/CHANGELOG.
- `WithdrawalStrategy` enum — `GUARDRAILS` proper-noun-ish; `DYNAMIC_PERCENTAGE` (Guyton-Klinger) and `VARIABLE_PERCENTAGE` (VPW) easy to confuse. Rename.
- `scenario.filing_status.lower()` — already a string enum; `.lower()` brittle.
- `is_pretax`, `is_roth` `@computed_field` peers but no `is_taxable`/`is_hsa`.
- `IRMAA_THRESHOLDS_BY_YEAR` lives in `withdrawal.py` — move to `tax_year_config.py`.
- `_balance_cache: dict = {}` class-attribute on `Scenario` is a Python footgun.
- `models/retirement_extras/` subfolder is a junk-drawer; eight files, none imported by `simulator.py`.
- Module-level `print(f"Warning:...")` in `simulations.py:247`.
- `pyproject.toml` says `requires-python = ">=3.9"` but Dockerfile uses 3.13 syntax.
- `vulture_whitelist.py` exists; would have caught `utils.*` ghost imports.
- `simulation_facade.py` is named for a pattern but only re-exports.

---

## TL;DR (4 things to do first)

1. **Add `owner_id` enforcement + Alembic migrations** (C1 + C3).
2. **Decompose `Simulator` into a pipeline** consuming `protocols.py` (C2 + M1).
3. **Wire `db/jobs.py` to the simulation API** and delete the in-route execution + thread/queue dance (C4 + R5).
4. **One auth identity** — Better Auth authoritative; upsert local user rows on first JWKS verification; retire local HS256 (C5).
