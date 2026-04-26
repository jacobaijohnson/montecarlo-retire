# Backend Python Review

**Reviewer:** Opus 4.7 deep-dive on `src/` and `tests/`. Counts: ~47 critical / ~75 high / ~100 medium / ~60 low.

**Overall:** Feature-rich but structurally fragile. Two dominant risk clusters: (1) **security** — IDOR on every resource route, CORS `*` blindspot, JWKS algorithm-confusion, refresh-token replay, SSRF surfaces in JWKS / Ollama / document_processor / LAN scan; (2) **financial correctness** — money as `float`, log-normal `mu` wrong in two engines, stochastic inflation silently collapsed, SS / PIA / AIME / WEP / GPO missing, Roth conversion math ignores standard deduction, Additional Medicare applied to retirement distributions, annuity life-expectancy inverted. Engine layer has massive duplication across four parallel `monte_carlo` modules. Test suite advertises coverage that is largely illusory.

---

## Critical — Security · Auth / Authz

- `src/retire/auth/jwks_verifier.py:138-148` — **JWKS algorithm confusion** — `algorithms=[signing_key.get("alg", "RS256")]` reads alg from the JWKS itself. Hard-pin to `["RS256","ES256"]`.
- `src/retire/auth/jwks_verifier.py:174-195` — **SSRF via `frontend_url`** — env-controlled URL fetched without scheme/host validation. Reject private/link-local/metadata IPs.
- `src/retire/api/scenarios.py:238-587` — **IDOR on every scenario route** — `get/update/delete/clone/quick_update_scenario` fetch by id only; `list_scenarios` returns all users' scenarios.
- `src/retire/api/{simulations,comparisons,advisor}.py` — IDOR across every scenario-scoped endpoint (run_simulation, get_latest_simulation, tax_optimization, sensitivity, what-if, guardrails, compare_scenarios, compare_metrics, batch_run_scenarios, analyze_scenario, ask_question, explain_scenario, merge_extracted_data).
- `src/retire/db/repository.py:28-288` — No tenant scoping; `ScenarioORM.owner_id` nullable.
- `src/retire/api/auth.py:172-215` + `service.py:171-210` — **Refresh token as query parameter + no rotation + no rate limit**. Tokens leak to access logs; replayable; brute-forceable.
- `src/retire/auth/dependencies.py:140-180` + `service.py:decode_token` — **No `token_type` enforcement** — refresh token usable as bearer access.
- `src/retire/auth/service.py:62-81,268-309` — **Username-enumeration timing + invalid `_DUMMY_HASH`** — `_DUMMY_HASH = "$2b$12$K4x5...g3h4"` <60 chars and contains `0` (not bcrypt base64) → `bcrypt.checkpw` raises immediately, "constant-time" branch never runs.
- `src/retire/main.py:204-212` + `config.py` — **CORS `allow_credentials=True` with no wildcard guard** — `RETIRE_CORS_ORIGINS="*"` passes through.
- `src/retire/api/rate_limit.py:146-163` — **Blindly trusts `X-Forwarded-For`** — header rotation bypasses login/register limits.
- `src/retire/api/auth.py:271-319` + `auth/seed.py` — **TOCTOU on first-admin creation** — check-then-insert with no DB UNIQUE.

## Critical — Security · LLM / Document / Network

- `src/retire/engine/ollama_advisor.py:1192-1243` — **Unsolicited LAN port scanning (default ON)** — `detect_ollama_servers(scan_lan=True)` enumerates 1–254 across every /24 of every detected interface.
- `src/retire/engine/ollama_advisor.py:37,257-309` — **No scheme/host validation on `OllamaConfig.host`** — SSRF to `169.254.169.254/` and internal services.
- `src/retire/engine/ollama_advisor.py:651,783-797,815-823,1085-1110` — **Prompt injection** — untrusted text concatenated into LLM prompts via f-strings.
- `src/retire/engine/document_processor.py:629-648` — **PDF text → LLM prompt** — only control-chars stripped.
- `src/retire/engine/document_processor.py:326-340` — **Path traversal + TOCTOU** — `startswith` instead of `Path.is_relative_to`; original `file_path` opened (not `resolved`).
- `src/retire/api/advisor.py:918-963` — **Authenticated SSRF via Ollama `pull_model`** — arbitrary model path forwarded to `/api/pull`.

## Critical — Correctness · Monte Carlo

- `src/retire/engine/advanced_monte_carlo.py:281` — **Wrong lognormal `mu` formula** — subtracts arithmetic variance instead of log-space `sigma²`. Same bug in `enhanced_monte_carlo.py:565`. `monte_carlo.py:63-65` is correct.
- `src/retire/engine/enhanced_monte_carlo.py:2370` — **`np.math.factorial` removed in NumPy 2.0** — Merton series crashes with AttributeError.
- `src/retire/engine/enhanced_monte_carlo.py:4222-4224` — **`stats.gamma` used as a function** — produces garbage / TypeError. Use `scipy.special.gammaln`.
- `src/retire/engine/stochastic_inflation.py:149` — **2-D array indexed as 1-D** — `len(inflation_path)` returns `n_sims`, `inflation_path[i]` returns a row.
- `src/retire/engine/simulator.py:1162-1171` — **Stochastic inflation collapsed to deterministic** — AR(1) paths generated then `np.mean(..., axis=0)`'d. Defeats the feature.
- `src/retire/engine/historical.py:159-160` — **`use_provided_data=True` → `np.tile(...)`** — every sim gets same deterministic sequence → success_rate is 0% or 100%.
- `src/retire/engine/historical.py:163,197` — **Unseeded bootstrap RNG** — non-reproducible.
- `src/retire/engine/parallel.py:128,210` — **Dropped failed simulations then `zip(scenarios, results)`** — scenario IDs misaligned to results.
- `src/retire/engine/simulator.py:301-302` — Mutating module-global `_CACHE_MAX_SIZE` from `__init__` without `_cache_lock`.
- `src/retire/engine/simulator.py:1259-1260` — `total_stream_income` added twice to MAGI → wrong IRMAA tier.
- `src/retire/engine/modern_techniques.py:892` — `inflation_rates = np.maximum(0, ...)` — deflation discarded; distorts correlation structure.
- `src/retire/engine/risk_metrics.py:334` — `annualized_return = (1+mean)**12 - 1` assumes monthly data but called with annual returns → Calmar inflated ~12×.

## Critical — Correctness · Financial

- `src/retire/engine/social_security.py:246` — **AIME wage cap uses single year** — 2024 $168,600 applied to every historical year. Need per-year `SS_WAGE_BASE_HISTORY`.
- `src/retire/engine/social_security.py` — **No WEP** (non-covered pension PIA reduction up to ~$558/mo).
- `src/retire/engine/social_security.py` — **No GPO** (2/3 govt-pension offset on spousal/survivor benefits).
- `src/retire/engine/social_security.py:251` — AIME indexing uses constant `wage_growth_rate` instead of SSA Average Wage Index. `AWI_HISTORY` exists but is unused.
- `src/retire/engine/withdrawal.py:287-326` — `get_irmaa_threshold/surcharge` always read 2024 values. Missing `year` param.
- `src/retire/engine/tax_engine.py:537` — SS taxation provisional income missing tax-exempt interest.
- `src/retire/engine/tax_engine.py:369-370,443-444` — **Additional Medicare Tax (0.9%) applied to all ordinary income** — only applies to wages + self-employment, not RMDs/pensions.
- `src/retire/engine/withdrawal.py:893` — SS income added at 100% to bracket-space ordinary income — max 85% taxable.
- `src/retire/engine/tax_optimizer.py:274,358-370` — **Roth conversion & RMD tax computed without standard deduction** — overstates by ~$3–6K/yr (10–12%).
- `src/retire/engine/annuity_integration.py:173-177` — **Life expectancy formula inverted** — `start_age=70` decreases expected years vs. `start_age=65`.

## Critical — Correctness · Data Layer

- `src/retire/db/transactions.py:269-306` — **`LedgerTransaction.commit()` persists nothing** — logs INFO, returns UUID, never inserts. Silent data loss.
- `src/retire/db/models.py` (entire file) and `src/retire/models/*.py` — **Money stored as `Float` / Pydantic `float`**. Only `models/debt.py` uses `Decimal`.
- `src/retire/db/models.py:146` — `ScenarioORM.owner_id` is nullable.
- `src/retire/db/engine.py:158-191` — No Alembic migrations.
- `src/retire/db/versioning.py:37-40` — Filename collision cross-tenant: `_scenario_dir` strips non-alphanumeric-`-_`.
- `src/retire/db/engine.py:38,47-62` — DB URL logged at INFO + echoed in ValueError → leaks credentials.

## Critical — Supply Chain / Build

- `pyproject.toml:31` — **`python-jose>=3.3` is vulnerable** — CVE-2024-33664 (DoS), CVE-2024-33663 (ECDSA alg confusion). Drop in favor of `pyjwt[crypto]`.
- `Dockerfile.lsio:117-118,137-138` — `ADD` of s6-overlay tarballs + `wget` of cloudflared with no SHA verification.
- `docker-compose.yml:140` / `.lsio.yml:50` — `ollama/ollama:latest` floating tag.
- `Dockerfile:67` — Dev stage `COPY tests/` but `.dockerignore:6` excludes `tests/` → dev build cannot succeed.

---

## High — Auth / API

- `src/retire/auth/jwks_verifier.py:120-135` — `verify_aud=False` when audience=None; `iss` typically differs from Better Auth's actual `iss` (`/api/auth`).
- `src/retire/auth/dependencies.py:101-119` — **Auto-provisioning synthetic `User` from JWT claims** with `role=USER`, no domain allowlist; bare `except Exception` swallows JWKS errors → silent fallback to local HS256.
- `src/retire/auth/service.py:148-169` — Local HS256 tokens set no `aud`/`iss` and verification doesn't check them.
- `src/retire/api/advisor.py:736-963`, `simulations.py:118,273,356,506,554,647,713,806,892`, `comparisons.py:37-127` — Read/AI/compare endpoints use `require_auth(required=False)`.
- `src/retire/api/simulations.py:65-423` — **CPU-bound `Simulator.run()` called directly in async routes**.
- `src/retire/auth/service.py:56-81` — **`bcrypt.hashpw`/`checkpw` sync in async** — ~100–300 ms blocking. Use `asyncio.to_thread`.
- `src/retire/api/simulations.py:208-260` — DB session reused across SSE generator thread (AsyncSession not thread-safe).
- `src/retire/api/rate_limit.py:31-93` — In-memory state, multi-worker bypass; unbounded dict growth; mutates dict while iterating.
- `src/retire/api/auth.py:421` — `delete_user` no cascade for user data.
- `src/retire/api/auth.py:353-392` — `update_user_role` accepts role as raw query param; owner can promote to owner.
- `src/retire/main.py:53` — `"localhost" in settings.cors_origins` substring match.
- `src/retire/main.py:81-92` — Admin seeded inside lifespan per worker — race without DB-level UNIQUE.

## High — Monte Carlo / Engine

- `src/retire/engine/advanced_monte_carlo.py:330-335` — `_transform_historical` bootstraps then rescales to normal — destroys skew/kurtosis.
- `src/retire/engine/advanced_monte_carlo.py:367-371` — Stationary distribution from eigenvector can have negatives; `rng.choice(p=...)` errors.
- Per-sim Python loops for regime transitions (`advanced_monte_carlo.py:392-396`, `enhanced_monte_carlo.py:670-673,750-768,801-818`, `monte_carlo.py:203-217`) — vectorizable with `np.searchsorted`.
- `src/retire/engine/enhanced_monte_carlo.py:2247-2253` — `MertonJumpDiffusion.generate_paths` non-vectorized.
- `src/retire/engine/enhanced_monte_carlo.py:2882` — Risk-neutral pricing advances RNG via `self.rng.integers(0, 2**31)` — reproducibility broken.
- `src/retire/engine/simulator.py:1255-1256` — `HealthcareCostEngine` rebuilt every year in per-sim loop.
- `src/retire/engine/simulator.py:1610-1614` — Roth-conversion tax computed per-sim via Python list comprehension.
- `src/retire/engine/simulator.py:1697-1721,1810-1832` — `float(np.mean(prev_pretax))` used as scalar for all sims — destroys per-sim variance.
- `src/retire/engine/historical.py:208-218` — Python loop for bootstrap; vectorizable.
- `src/retire/engine/parallel.py:84-89` — `model_dump(mode="json")` → `model_validate` round-trip will error on strict schemas.
- `src/retire/engine/simulator.py:1531-1537` — Antithetic transform after correlated returns with scalar mean — breaks correlation.
- `src/retire/engine/simulator.py:401-405,909,1058,1166-1171` — Two parallel inflation paths; chunk vs. sequential paths see different inflation.
- `src/retire/engine/simulator.py:615` — `chunk_size = 500_000` hard-coded; ignores `SimulationConfig.chunk_size`.
- `src/retire/engine/risk_metrics.py:80-85` — Off-by-one in VaR index; CVaR uses `sorted_outcomes[:var_index+1]` (6 of 100 for 95% CL).

## High — Financial Math

- `src/retire/engine/withdrawal.py:252` — `calculate_rmd_vectorized` defaults `rmd_start_age=73`; many callers never override for post-1960 cohort.
- `src/retire/engine/withdrawal.py:155-179` + `rmd.py:306-311` — Two parallel RMD-age implementations.
- `src/retire/engine/tax_optimizer.py:53-54,135-138` — Module-level `TAX_BRACKETS_MFJ_2024 = get_tax_brackets_for_year(2024,...)` — uses 2024 brackets even in 2026.
- `src/retire/engine/tax_optimizer.py:265,295-301` — Hard-coded 85% SS taxable; balance grows even when conversion is skipped.
- `src/retire/engine/tax_engine.py:466-485` — State tax ignores per-state standard deduction.
- `src/retire/engine/tax_engine.py:621-647` — `get_bracket_space` can return larger-than-bracket when income < std deduction.
- `src/retire/engine/tax_year_config.py:728` — `SS_WAGE_BASE` only has 2024+2025; `get_ss_wage_base(2026)` falls back to 2025.
- `src/retire/engine/fica.py:71` — FICA wage base projected with CPI; SSA uses AWI.
- `src/retire/engine/rsu_withholding.py:262-263,348-351` — Instance-state mutation (`ytd_gross_wages +=`) double-counts when `estimate_actual_tax` calls `calculate_withholding`.
- `src/retire/engine/withdrawal.py:869-870` — RMD capped at balance with no 25% excise-tax modeling.
- `src/retire/engine/withdrawal.py:914-918,881-885` — Last-resort pretax falls back without tax awareness; `gains_ratio` can go negative for embedded losses.
- `src/retire/engine/document_processor.py:334,373-378` — PDF restriction by suffix only; bare `except Exception`.
- `src/retire/engine/ollama_advisor.py:14-26,481-501` — Optional-imports set names to `None` but code still calls `ConversationContext(...)` and uses it as a type annotation at runtime — TypeError.
- `src/retire/utils/money.py:19,46,83` — Module-import mutates process-wide `getcontext().prec`; `money_round` docstring says "banker's" but uses `ROUND_HALF_UP`; `"999999999999"` as infinity sentinel.

## High — DB / Models

- `src/retire/db/engine.py:79-89,114,128-134,248-249` — `_EngineProxy.__getattr__` masks init errors; `async_session = get_async_session_factory` (function, not factory); `get_db` commits every request; `engine.pool.size()` errors on aiosqlite NullPool.
- `src/retire/db/transactions.py:95-110` — `SET TRANSACTION ISOLATION LEVEL` after `session.begin()` is too late in PG; double-rollback pattern.
- `src/retire/db/transactions.py:209-220,279-294` — `MONEY_PRECISION = Decimal('0.001')` but validator quantizes to `0.01`; `validate()` on empty entries returns balanced.
- `src/retire/db/jobs.py:206-241,266-285,341-359` — `FOR UPDATE SKIP LOCKED` + `RETURNING *` is PG-only; extra `get()` round-trip after RETURNING; retry off-by-one; linear backoff misnamed; no queue filter on cleanup.
- `src/retire/db/models.py:88,101-107,120,125,181-197,206,235` — Email uniqueness case-sensitive; `login_attempts` nullable; FKs lack `index=True, ondelete=CASCADE`; `revoked`/`expires_at` no index; JSON columns should be JSONB for Postgres.
- `src/retire/db/models.py:153-184` — **Plaintext PII/financial JSON** — `primary_person`, `spouse_person`, `income_streams`, `real_estate`, `debts`, `healthcare_config` have DOBs, names, SSN-adjacent earnings.
- `src/retire/db/audit.py:289-313` — `details = {'amount': amount,**kwargs} if amount else kwargs` drops `amount=0`.
- `src/retire/db/repository.py:51-58,191-235,290-340,431` — `func.lower().contains(search.lower())` defeats indexes + doesn't escape LIKE wildcards; `getattr(ScenarioORM, sort_by)` accepts any attribute; per-account UPDATE loop; silent `except` drops corrupt JSON to `[]`; `save()` only flushes.
- `src/retire/models/scenario.py:215-235` — Class-level mutable default `_balance_cache: dict = {}`; `threading.Lock` in async code; `object.__setattr__` Pydantic bypass.
- `src/retire/db/versioning.py:42-77,22-23` — Not atomic (no tmp+rename); `json.dumps(default=str)` silently coerces Decimals/dates; `~/.retire/backups` with 0644 default umask.
- `src/retire/models/onboarding.py:243,329,512-513` + `models/checkpoint.py:106` — Naive `datetime.now()` written to TIMESTAMPTZ columns.
- `src/retire/models/retirement_401k.py:180,219,220,427,706` — `oasdi_wage_base: float = None` etc.

## High — Scripts / Runtime / Docker

- `docker-compose.yml:20,43-44,143` — PostgreSQL/PgBouncer/Ollama published to host without `127.0.0.1`.
- `docker-compose.yml:25` — Healthcheck uses `$POSTGRES_USER` not `$$POSTGRES_USER` (expanded at parse time).
- `docker-compose.yml:115,118` — `BETTER_AUTH_SECRET` / DB password in env vars; visible via `docker inspect`. Use Docker secrets.
- `docker-compose.yml:4`, `docker-compose.test.yml:5` — Obsolete `version: '3.8'`.
- `docker-entrypoint.sh:2`, `scripts/run_integration_tests.sh:6` — `set -e` only; missing `-uo pipefail`.
- `docker-entrypoint.sh:13-18,33` — `2>/dev/null` hides import errors; `python migrations.py migrate` referenced but `migrations.py` doesn't exist.
- `scripts/run_integration_tests.sh:46,66,72,73-74` — Deprecated `docker-compose`; hard-codes `.venv/bin/python`; missing `migrations.py`.
- `root/etc/s6-overlay/s6-rc.d/svc-cloudflared/run:42-46,75` — `export RETIRE_AUTH_MODE=required` only affects cloudflared shell; token on cmd line visible via `ps aux`.
- `root/etc/s6-overlay/scripts/init-usersetup:35-42` — `useradd ... || usermod ...` swallows real failures.
- `root/etc/s6-overlay/scripts/autoscaler.py:64,73-83,110,127,206-213` — `os.kill(pid,0)` masks PermissionError; `pgrep` not installed in lsio image; `except Exception: return 0.0` for metrics; `if int(now)%60 < CHECK_INTERVAL` log race.
- `Dockerfile:128,90-131` — Healthcheck `curl --fail | grep` pipe semantics; `curl` resident in production for healthcheck only.
- `Dockerfile.lsio:159` — `shadow` package in final runtime.

## High — Tests

- `tests/conftest_auth.py:67-71,74-99,102-113` — Session-scoped `event_loop` conflicts with `pytest-asyncio>=0.23` + `asyncio_mode="auto"`.
- `tests/conftest.py:223` — `birth_year = date.today().year - current_age` time-dependent.
- `tests/test_better_auth.py:204-218,227-238` — `object.__setattr__(settings, "auth_mode", ...)` shared singleton across async tests.
- `tests/test_api_endpoints.py:22`, `test_e2e_simulation.py:13-14`, `test_req_remediation.py:23-24` — `sys.path.insert` at import time.
- `tests/test_api_endpoints.py:32-36` — `try/except ImportError` skip is dead code.
- `tests/test_integration.py:24,test_api_simulations.py:14,test_api_advisor.py:14` — Module-level `client = TestClient(app)` triggers lifespan on import.
- `tests/test_integration.py:32-212` — Heavy `MagicMock(ScenarioRepository)`.
- `tests/test_advanced_postgres.py:1-297` — Exclusively MagicMock despite name.
- `tests/test_repository.py:19-63` — Falls back to SQLite when `RETIRE_DATABASE_URL` unset.
- `tests/test_better_auth.py:248-326` — Asserts on filesystem paths under `frontend/src/...`.
- `tests/test_phase*.py, test_critical_fixes.py` — **Phase-named files test past bugs as assertions over source text**.

---

## Medium — Engine duplication and smells

- **Four parallel Monte Carlo engines** — overlapping lognormal generation, regime switching, antithetic, Sobol/LHS.
- **Two glide-path subsystems** — `modern_techniques.py:142-201,393-458` vs `glide_paths.py:31-200`.
- **Two hard-coded S&P-500 series** — `advanced_monte_carlo.py:113-127` and `historical.py:124-136` diverge (1939: 0.2892 vs 0.2928).
- `engine/historical.py:14-85` — "Historical" data includes 2024–2070 speculative projections.
- `engine/sequence_risk.py:27` — `withdrawal_rates` param unused.
- Two `calculate_sequence_risk_score` definitions with different signatures.
- `engine/advanced_monte_carlo.py:113-128` — `assert len(...) > 50` for data load (stripped by `python -O`).
- `engine/modern_techniques.py:117-132` — MWPS Python per-sim loop.
- `engine/modern_techniques.py:55-58` — `SURVIVAL_PROBABILITIES.get(age, 0.5)` — 110-year-old with 50%.
- `engine/modern_techniques.py:597-661` — Roth conversion savings compares FV to PV.
- `engine/risk_metrics.py:191,289-291,112` — Mutable default list; misleading non-zero deviation; CAPE adjustment docstring wrong.
- `engine/beyond_monte_carlo.py:401-408,663-676,438` — `_generate_array` is Latin-square not orthogonal; withdrawal double-counts inflation; `function: callable` lowercase.
- `engine/glide_paths.py:274-275,392` — Allocation may not sum to 1; magic 0.70 FI baseline.
- `engine/stochastic_inflation.py:90-92` — Initial inflation deterministic; unused `shocks[:, 0]`.
- `engine/simulator.py` — many: `str()` hashing; unlocked cache read; `NUM_WORKERS` frozen at import; bare `except Exception` ≥7×; `filing_status.lower()` brittle; `prior_withdrawal` hidden mutation; `np.full(n_sims, ss_income)` per year.

## Medium — Financial

- `tax_engine.py:155,312-372,402-407,542,643,651,657` — Mutable/None defaults typed `float`; Decimal constructed per iteration; no AMT; state rates flat single-marginal; HOH fallthrough.
- `tax_year_config.py:644-713,752-818` — 2026 brackets projected; out-of-range silent; super catch-up not per SECURE 2.0.
- `withdrawal.py:540-558,600,643-657,771-785` — Mutable None-defaults; VPW vectorized != scalar.
- `social_security.py:22-24,196-197,329-330,506-513` — Module-level `sys.path.insert`; off-by-one birth year; linear survivor reduction.
- `rmd.py:382-407,485-503` — Silent fallback `min(UNIFORM_LIFETIME_TABLE.values())`; Decimal loop never memoized.
- `rebalancing.py:48-57,135,142,207-208` — `should_rebalance(year)` ignores frequency; magic 50% gain ratio; transaction cost reduces rate.
- `asset_allocation.py:122,209-214,42-52` — Scaled correlation matrix becomes invalid; Cholesky fallback to identity loses structure.
- `dividend_yield.py:25-42,134-136` — Static yields; vectorized differs from per-asset.
- `annuity_integration.py:241,463-473,101` — Hard-coded 6% growth.
- `recommendations.py:111,300,471` — FRA constant 67 wrong for 1955–1959; reduction-per-year approximation; ACA $15K hard-coded.
- `benchmarks.py:97,271,461,535` — Hard-coded 7%, 2%, 4%.
- `memory_guardrails.py:60,45-46,62-71` — `page_size = 16384` Apple Silicon assumption; bare-except `vm_stat` parse.
- `institutional_models.py:267-274,351-356,752` — Python comprehension over utility; unseeded `np.random.normal`; hard-coded 7%.
- `document_processor.py:408-564,411-414,488` — Regex recompiled in nested loops (ReDoS); $10K filter too tight.
- `ollama_advisor.py:1140-1146,1326` — Connects to 8.8.8.8 for local IP; 250+ concurrent HTTP tasks.

## Medium — DB / Models

- `db/models.py:40-47,97,188-197,101,124-125` — String length inconsistency; FK missing; no DB-level cascade; `login_attempts` Python-default-only; `revoked`/`expires_at` indexes missing.
- `db/audit.py:91-208,381-383` — No retention; no composite index `(timestamp DESC, severity)`; `set_request_context` state leak.
- `db/jobs.py:33-50,101-104,324-339,341-359` — Overlapping `JobStatus`/`SimulationJobStatus`; no partial index on `status IN ('pending','retry')`; no max-limit clamp; no queue scoping on cleanup.
- `db/transactions.py:12,71-73` — Imports mid-file; jitter can be negative.
- `db/__init__.py:34-72` — `__all__` inconsistent with re-exports.
- `db/repository.py` — Mixed ORM+Core update styles; repeated `import logging` in except blocks.
- `models/*` — `field_validator` reads `info.data` for cross-field checks (Pydantic field-order risk) in `account.py:174-201`, `healthcare.py:176-185`, `income.py:91-110`, `debt.py:79-85`; `retirement_extras/*` has 3 duplicate `_STATE_TAX_RATES`/IRMAA tables/contribution-limit dicts; `retirement_extras/early_retirement.py:9-12` uses `PENALTY_FREE_AGE = 59` (should be 59.5); `retirement_extras/withdrawal_analysis.py:43-49` uses linearly extrapolated RMD divisors beyond age 100.
- `models/scenario.py:307-386,343-352` — Validator mutates state; allows expected_return ±50%.
- `models/simulation.py` — God model with 70+ fields; no inter-field validation.
- `models/tax.py:6-34` — `filing_status: str` should use enum; `max_income: float('inf')` breaks JSON.
- `models/healthcare.py:265,286-290,602-606` — Hard-coded `base_year=2024`; silent fallback to latest known brackets; recursive call with implicit age reset.
- `models/person.py:33-41,58-70,128-141` — Time-dependent `current_age` `computed_field`; FRA rounded for 1955–1959; `EarningsRecord` plaintext.
- `models/real_estate.py:199-209,230-237` — 150% LTV silently allowed; `years_owned` float.
- `models/onboarding.py:159-164,212-214` — Recomputes `step_order` per call; div-by-zero risk at `answered_count==1`.
- `models/debt.py:38` — `UUID` type vs `str(uuid4())` elsewhere → JSON round-trip mismatch.

## Medium — API / Auth

- `src/retire/api/advisor.py:36,44,257-264,359-437,996-1002,1037-1161` — `OllamaAdvisor` per-request (connection leak); dict/object polymorphism; file-size after buffered read; `merge_extracted_data` overwrites with no validation.
- `src/retire/api/auth.py:228-238,264-269,322-336,332-336,60-94,197-215` — `/auth/status` info disclosure; `SetupCreateAdmin.password` weaker than `UserCreate.validate_password`; re-imports `select`/`UserORM`; no pagination on `/users`; PII in logs.
- `src/retire/api/comparisons.py:91-210,117,154-165,177-181` — No `response_model` on `compare_metrics`; lazy-loaded `scenario.accounts` inside async; deprecated `asyncio.get_event_loop()`; N+1.
- `src/retire/api/scenarios.py:31-149,151-170,373-479,482-495,225-235,498-528,556-583,58-86` — `validate_scenario_id` only used once; `ScenarioResponse.success_rate` always None; untyped dict response fields; `JSONResponse` returned despite `response_model`; 200 for delete should be 204; eager-load assumption; clone doesn't re-owner accounts; `format_validation_errors` includes `error["input"]` (password echo risk).
- `src/retire/api/simulations.py:1-10,202-247,218,359,506-548` — Manual threading + SSE no cancellation; swallowed exceptions; `print` instead of logger; deprecated `asyncio.get_event_loop()`; unauthenticated 100k-sim `ge=1000,le=100000`; hard-coded UI metadata route.
- `src/retire/auth/config.py` — **Entire file dead code** — not imported anywhere.
- `src/retire/auth/seed.py:52-53` — `ADMIN_PASSWORD` lingers in process env.
- `src/retire/auth/jwks_verifier.py:54-55,80-90` — `_keys: dict = {}` unlocked concurrent mutation; cache miss hammers upstream.
- `src/retire/api/simulation_facade.py:32` — Re-exports `check_ollama_status` that may not exist.
- `src/retire/guards.py:49-82,74-81` — Auth-dep detection via `repr()` substring; matches any param annotation containing `"User"` (incl. `UserCreate`).
- `src/retire/main.py:118-127,46-60,280` — Imports `utils.background_simulation` from outside the package; insufficient CORS production check; `reload=True` hard-coded.

## Medium — Tests

- `pyproject.toml:34-51` — `httpx` in both `[dev]` and `[ai]`; missing `pytest-cov`/`pytest-xdist`/`pytest-mock`; audit tools not in `[dev]`; no `[tool.ruff|mypy|pyright|black]` config; no `markers=` (tests using `requires_postgres` emit `PytestUnknownMarkWarning` → fails with `filterwarnings=["error"]`).
- `pyproject.toml:63-74` — `asyncio_mode="auto"` with mostly-sync tests; `event_loop` deprecation.
- `vulture_whitelist.py:1-13` — Bare names match anywhere; `startup`/`shutdown` predate lifespan.
- `tests/test_models.py:34-55,242-259,530-543,633-643` — Time-dependent flakes; tautological `>= 0`; naive vs aware datetime.
- `tests/test_monte_carlo.py:76-85,188-207,602-627` — Assumes unseeded RNGs differ; arbitrary thresholds; regime test depends on RNG sequence.
- **No property-based tests on Monte Carlo.**
- `tests/test_critical_fixes.py:347-403` — Tautologies.
- `tests/test_phase2_3_4_fixes.py:121-148,265-364,457-471` — 10-thread concurrency too small; `>= 0` trivials; grep over source.
- `tests/test_phase5_fixes.py:107-178,287,312-426` — First 10 sims only; `>= 0` rebalance; manual `tempfile`; hard-codes 2026.
- `tests/test_repository.py:79-135` — Duplicate fixtures; semantics ambiguous.
- `tests/test_auth_service.py:246-300,283-300` — Conditional tz normalization hides regressions; tautological lockout.
- `tests/test_auth_api.py:30-83,96-181` — Explicit fixture import; `test_app` fixture mutates global `settings`; predictable email collisions.
- `tests/test_better_auth.py:43-153` — JWKS singleton leak; patches wrong path.
- `tests/test_api_endpoints.py:73-105` — Status code `in (200, 307, 302, 404)` = no assertion.
- `tests/test_api_simulations.py:386-413` — Tests mock pass-through.
- `scripts/check_error_exposure.py:30-82` — Only matches `str(e)`/`repr(e)` single-name; bare `except SyntaxError`; silently skips missing paths.

## Coverage gaps (no dedicated tests)

`engine/enhanced_monte_carlo.py`, `beyond_monte_carlo.py`, `advanced_monte_carlo.py` (only `monte_carlo.py` tested); `engine/ollama_advisor.py` (mocked only); `engine/document_processor.py`, `parallel.py`, `recommendations.py`, `tax_optimizer.py`, `institutional_models.py`; `api/comparisons.py`, `rate_limit.py`, `simulation_facade.py`; `auth/seed.py`, `config.py`; `db/versioning.py` (only `test_phase5_fixes`), `db/engine.py` (grep test only); `models/checkpoint.py`, `onboarding.py`, `provider.py`, `healthcare.py`, `debt.py`, `real_estate.py`, `retirement_401k.py`; `retire/main.py`, `exceptions.py`, `guards.py`, `constants.py`.

---

## Low / Nits (selection)

- `engine/enhanced_monte_carlo.py:129-130,1463` — `Tuple/List/Dict/Any` alongside lowercase generics; `NDArray` without dtype.
- `engine/risk_metrics.py:112`, `enhanced_monte_carlo.py:1696,3388,3534,4343`, `modern_techniques.py:216,253,293,363,395,463,500` — Mutable defaults.
- `engine/historical.py:171-184` — Two-pass list→`np.array`.
- `engine/advanced_monte_carlo.py:504` — `sorted(range(...))` instead of `np.argsort`.
- `engine/enhanced_monte_carlo.py:1110,1163,1185` — `_build_bridge_structure` dead.
- `engine/glide_paths.py:24` — Unused imports.
- `engine/parallel.py:31-32` — Re-import inside worker.
- `engine/beyond_monte_carlo.py:438-596` — `function: callable` (builtin not type).
- `engine/modern_techniques.py:139` — `from enum import Enum` mid-file.
- `engine/tax_engine.py:25,308` — Imports mid-method.
- `engine/social_security.py:43-58,70` — Fallback constants duplicate.
- `engine/rmd.py:32-197` — Sparse `JOINT_LIFE_TABLE` subset.
- `engine/recommendations.py:613` — Lazy import inside method.
- `engine/asset_allocation.py:101` — `_CORR_MATRIX` module alias.
- `engine/institutional_models.py:207` — `return -1e10` magic.
- `utils/money.py:200,207` — `if divisor == 0: return 0.0` silences bugs.
- `db/audit.py:14-15,120` — Stray blank lines; misleading hint.
- `db/versioning.py:90-102,166-169` — Lists every file per call; `shutil.rmtree(..., ignore_errors=True)`.
- `api/advisor.py:984-988,145-206,1-13` — Re-imports inside function; `datetime.utcnow` deprecated; unused imports.
- `auth/dependencies.py:33,226-281` — `tokenUrl="/api/auth/login"` (actual: `/api/v1/auth/login`).
- `main.py:198-200,251-265` — `/docs|/redoc|/openapi.json` exposed in production; duplicate redirects.
- `tests/conftest.py:226-245` — `create_person_with_age` silently clamps.
- `docker-entrypoint.sh:7-38,11` — Status `echo` to stdout; no exponential backoff.
- `Dockerfile:75-77,13-16` — Missing `PIP_NO_CACHE_DIR=1`/`UV_NO_CACHE=1`; implicit `apt-get clean`.
- `Dockerfile.lsio:28,57-58,78-80,117-121,243` — uv image not SHA-pinned; scipy subpackage prune; strip removes backtrace symbols.
- `docker-compose.lsio.yml:14,36,50` — No `cache_from`; `./config` bind collision; `ollama:latest`.

---

## Top remediation priorities (per reviewer)

1. Repository-level IDOR — owner_id scoping everywhere; `owner_id` NOT NULL.
2. JWKS — pin algorithms; validate `frontend_url`; check `aud`/`iss`; PyJWT.
3. Auth tokens — enforce `token_type=access`; rotate refresh; body-only; rate-limit.
4. Money as Decimal end-to-end.
5. Monte Carlo correctness — fix lognormal `mu` (both engines); repair stochastic inflation collapse; seed historical bootstrap; fix `np.math.factorial`, `stats.gamma`, 2-D inflation indexing.
6. Tax/SS correctness — std deduction in Roth; SS AIME per-year + AWI; WEP/GPO; Additional Medicare only on earned; IRMAA year param; annuity LE.
7. LLM/Doc security — prompt-injection mitigations; LAN scan opt-in; SSRF allowlist; PDF magic bytes; `Path.is_relative_to`.
8. CORS wildcard guard + trusted-proxy list.
9. Alembic; JSONB; DB cascade; indexed FKs; encrypted PII.
10. CPU-bound work to executor; bcrypt to thread.
11. Delete phase-named tests; redistribute; add hypothesis property tests.
12. Shell hardening; SHA-pin Dockerfile downloads; bind ports to `127.0.0.1`.
