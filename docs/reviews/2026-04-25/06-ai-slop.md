# AI-Slop Review

**Reviewer:** Opus 4.7. **Slop score: 9 / 10.** Most pointed report of the set.

**Headline:** A 25,000-line backend largely composed of grandiose, unused, and frequently fictitious "institutional-grade" scaffolding wrapped around a small, sound Monte-Carlo + tax kernel. The README is mostly real; the engine is mostly aspirational LLM output.

---

## Hallucinated APIs / imports

- `src/retire/engine/tax_engine.py:11-18`, `src/retire/engine/withdrawal.py:25-31` — `try: from retire.utils.constants_bridge import DEFAULT_INFLATION_RATE` → fallback to `0.03`. **Neither `retire.utils.constants_bridge` nor `utils.constants` exists in the repo.** Fallback is the only path ever taken. Same pattern at `social_security.py:26-58` (10 fictional constants).
- `src/retire/engine/ollama_advisor.py:14-26` — `try: from utils.conversation_history import (get_conversation_history, ConversationType, AdvisorRole, ConversationContext)`. Module doesn't exist; names bound to `None` and never tested for falsy in the rest of the file.
- `src/retire/main.py:117-126` — `from utils.background_simulation import recover_interrupted_jobs, cleanup_old_jobs`. Module not present in repo. `try/except Exception` swallows `ImportError`; recovery feature silently no-ops.
- `src/retire/engine/simulator.py:21-71` — `_hash_scenario` and `_get_cache_key` use `scenario.total_balance`, `scenario.expected_return`, etc. as if they exist; SHA256-of-`str(tuple)` cache key in front of an `lru_cache` wrapper is over-engineered.

---

## Over-engineering & speculative generality

- `src/retire/engine/protocols.py` (140 lines): six `@runtime_checkable Protocol` classes. **Repo-wide grep returns zero hits outside this file.** Header docstring says: *"Addresses the code-review finding that there were no interface/protocol definitions."* Pure scaffolding generated to "fix" an imaginary review.
- `src/retire/api/simulation_facade.py` (43 lines): re-exports three names with rationale *"Allows the engine to be refactored without breaking UI imports … Enables future migration to a distributed architecture (Celery, etc.)"*. **Zero callers.**
- `src/retire/engine/enhanced_monte_carlo.py`: **4,485 lines** — `HamiltonianMonteCarlo`, `VineCopula` (C-vine/D-vine/R-vine), `HestonStochasticVolatility` (Euler/Milstein/QE), `MertonJumpDiffusion`, `FilteredHistoricalSimulation`, `BrownianBridge` with Sobol, `EnhancedSobol`, `ExtremeValueTheory`, plus 125-line ASCII-art "TECHNIQUE SELECTION GUIDE" docstring. For a self-hosted retirement calculator. Only consumer is `simulator.py` exposing 5 mode strings.
- Four near-parallel "Monte Carlo" modules: `monte_carlo.py`, `advanced_monte_carlo.py`, `enhanced_monte_carlo.py`, `beyond_monte_carlo.py`. Some functionality overlaps (regime switching exists in 3).
- `src/retire/engine/beyond_monte_carlo.py:305-498`: `OrthogonalArrayEngine` with hard-coded L9, L12, "ANOVA-style" analyzer, `_generate_array` that builds a Latin square (not orthogonal array). Solves a problem nobody has.
- `src/retire/engine/simulator.py:73-103` `cache_simulation_result` decorator + `_simulation_cache` dict + `_cache_lock` + `_CACHE_MAX_SIZE` + manual FIFO eviction, *plus* `@lru_cache` factories at lines 137-185.
- `src/retire/engine/withdrawal.py:788-814` `get_withdrawal_strategy()` factory wraps `cls(**kwargs)` for 5 enum cases.

---

## Verbose try/except scaffolding

- `src/retire/exceptions.py:1-69` — 8 exception classes with same copy-pasted `def __str__(self): return self.message if hasattr(self, 'message') else super().__str__()`. **`self.message` is never set**, so `hasattr` always false and `super().__str__()` always runs. Override functionally identical to no override. Delete all `__str__`; collapses to ~12 lines.
- `src/retire/engine/monte_carlo.py:130-143`: validates positive-semi-definiteness via eigenvalues at lines 121-128, *then* wraps `np.linalg.cholesky` in `try/except LinAlgError` that adds `1e-6 * I`, *then* wraps that in another `try/except`.
- `src/retire/main.py`: 8 `except Exception` in 250 lines (lines 42, 78, 90, 103, 113, 125, 138, 243), each downgrading or swallowing.
- `src/retire/engine/ollama_advisor.py:184-194`: catches `httpx.ConnectError`, `httpx.HTTPStatusError`, *and* `Exception`, wraps each in `OllamaConnectionError`. `f"Unexpected error connecting to Ollama: {e}"` adds nothing.

---

## Copy-paste duplication

- **Two unrelated `GuardrailsStrategy` classes:** `engine/withdrawal.py:629` (subclasses `WithdrawalStrategy` ABC, uses `upper_guardrail`/`lower_guardrail`/`adjustment_to_rate`) vs `engine/beyond_monte_carlo.py:87` (independent class with `mild/moderate/severe_decline_threshold`, `recovery_threshold`, peak tracking). Both produce a "guardrails" withdrawal but follow incompatible APIs.
- **Two `calculate_sequence_risk_score` with different signatures:** `engine/sequence_risk.py:25` (`returns, withdrawal_rates, years_in_retirement, decay_constant`) returns `NDArray`; `engine/modern_techniques.py:759` (`returns, retirement_year, withdrawal_rate`) returns `float`. Different math.
- **Two `RECOMMENDED_MODELS` dicts** with totally different schemas: `api/advisor.py:54` rich nested vs `engine/ollama_advisor.py:48` flat str→str. Models in the two lists don't agree.
- FICA constants triple-defined: `engine/fica.py:14-32`, `engine/rsu_withholding.py:35-49`, `engine/tax_engine.py:217-218,368-370`.
- `IRMAA_THRESHOLDS_BY_YEAR` in `engine/withdrawal.py:85-118` plus backward-compat globals `IRMAA_THRESHOLDS_SINGLE`/`MFJ` (lines 130-131).

---

## Boilerplate emoji/header banners

- `src/retire/engine/beyond_monte_carlo.py:181,194,205,222,233,244,255` — emoji baked into core engine return values: `reason=f"⚠️ Portfolio down ... SEVERE decline."`, `reason=f"✅ Portfolio up ..."`, `reason=f"🛑 Spending floor reached..."`. UI/print/logs all get the emoji.
- Same in `src/retire/api/simulations.py:786-803`: `"✅ Guardrails wins…"`, `"🛑 Both strategies failed…"`, `"📊 Results are similar…"`.
- ASCII bars in `src/retire/constants.py:8-15` and `engine/rsu_withholding.py:35-38`.
- All-caps section banners scattered through engine files: `# BEYOND MONTE CARLO ENDPOINTS`, `# QUICK WIN 1: ANTITHETIC VARIATES`, `# PART 1: GUARDRAILS WITHDRAWAL STRATEGY`.

---

## Fake / vacuous error messages

- `src/retire/api/simulations.py:202-204`: `result_container["error"] = "An error occurred while running the simulation."` — `e` discarded.
- `src/retire/api/advisor.py:357`: `yield {"status": "error", "error": "An error occurred while pulling the model."}`
- `src/retire/engine/ollama_advisor.py:194,309,376`: `raise OllamaConnectionError(f"Unexpected error connecting to Ollama: {e}") from e`. Adds zero context.

---

## Hand-wavy domain assertions in finance code

- `src/retire/engine/historical.py:13-85`: hardcoded "MARKET_DATA" table covering **2024 through 2070** with confident annotations:
  ```
  2027: {"return": 0.118, "phase": "AI Productivity Surge", "bear": False},
  2038: {"return": -0.167, "phase": "BEAR MARKET", "bear": True},
  2063: {"return": 0.152, "phase": "Fusion Energy Revolution", "bear": False},
  2065: {"return": 0.091, "phase": "Mature Space Economy", "bear": False},
  2066: {"return": 0.134, "phase": "Life Extension Boom", "bear": False},
  2067: {"return": 0.108, "phase": "Nanotechnology Wave", "bear": False},
  ```
  LLM-fabricated speculative futures presented as data. `HistoricalEngine.generate_returns(use_provided_data=True)` (default) **tiles this single fixed sequence across all simulations**.
- `src/retire/engine/modern_techniques.py:801-803`: `score = (bad_start_pct * 0.6 + wr_factor * 20) * 1.2` — invented formula presented as a "sequence-of-returns risk score." `sequence_risk.py:62-69` uses *yet another* invented amplifier.
- `src/retire/engine/withdrawal.py:34-44` `CAPE_WITHDRAWAL_ADJUSTMENTS` introduced with: *"Based on Kitces research showing 0.77 correlation."* The 0.77 number appears 4× across the repo. Real Kitces work discusses CAPE-SWR correlation but the specific tier values (`+1.5%`, `+1.0%`, `-1.0%`) are not Kitces — a lookup table dressed up with a citation.
- `src/retire/engine/asset_allocation.py:54-98` three fully-populated 8×8 correlation matrices attributed to *"long-run (1970-2023) averages"*, *"Vanguard's 2022-2023 research"*, and *"in a crisis, all correlations go to 1"*. Numbers made up — `commodities↔TIPS = 0.50` in high-inflation regime is invented.
- `src/retire/constants.py:9-15` claims disclaimer satisfies "SEC Rule 206(4)-1 and FINRA Rule 2210." **Neither applies to a self-hosted MIT-licensed open-source calculator.** Same module: `REQ-015`, `FIN-003/004/005`, `CRITICAL-004` reference an issue tracker that doesn't exist.
- `src/retire/engine/withdrawal.py:752-769` (scalar VPW) uses 3% real-return annuity factor; vectorized version on lines 779-785 uses `vpw_rate = 1.0 / years_remaining` (totally different formula).
- `src/retire/engine/institutional_models.py:37-41` `HumanCapitalParams` defaults `employment_probability: float = 0.97`, `income_volatility: float = 0.10` — magic numbers in a "BlackRock-inspired" model.

---

## Comments contradicting code

- `src/retire/engine/withdrawal.py:1-15` module docstring lists `CAPEAdjustedStrategy`. **No `CAPEAdjustedStrategy` class in the file.**
- `src/retire/engine/withdrawal.py:741-769` vs `771-785`: scalar `VariablePercentageStrategy.calculate_withdrawal` uses 3% real-return annuity factor; vectorized counterpart uses naive `1/years`. Docstring says they implement the same VPW.

---

## Unrealistic exhaustive checks

- `src/retire/engine/monte_carlo.py:103-128`: validates correlation matrix for shape, symmetry, diagonal-of-ones, value range `[-1,1]`, *and* eigenvalue PSD-ness — then still wraps Cholesky in `try/except`. For internal callers with statically-shaped inputs.
- `src/retire/engine/modern_techniques.py:71-73`: validates `if not (0 <= current_age <= 120)` for an internal `get_mortality_weights` helper.

---

## Tests that assert obvious truths

- `tests/test_critical_fixes.py:133,143,171,188,189`: `tax = te.calculate_federal_tax(100_000, year_offset=0); assert isinstance(tax, float)` — function annotated `-> float`. Asserting Python annotations.
- `tests/test_rsu_withholding.py:395`: `assert isinstance(estimate.withholding_shortfall, float)` on a dataclass field typed `float`.
- `tests/test_phase2_3_4_fixes.py:60-66`: `assert len(FEDERAL_BRACKETS_HOH_2024) == 7; assert FEDERAL_BRACKETS_HOH_2024[0].rate == 0.10` — tests hard-coded list contains hard-coded values.

---

## Phase / "fixes" / "remediation" test files

`tests/test_phase2_3_4_fixes.py`, `test_phase4_integration.py`, `test_phase5_fixes.py`, `test_critical_fixes.py`, `test_req_remediation.py`, `test_wiring_verification.py`. Names track LLM's invented project phases, not system under test. Each sweeps in unrelated assertions. Real test files would be organized by module/feature.

---

## README / docs vs. code

- `README.md:86-88,279`: `cp .env.lsio.example .env` and `cp .env.example .env`. Files do exist; verify the path examples.
- `CHANGELOG.md:8`: claims version `0.2.0` released `2026-04-07` with `"168 automated tests"`. Repo has ~40 test files / thousands of test functions. `CI_CD_SUMMARY.md:47` says "1,330 passed / 21 failed / 1 error" — numbers contradict.
- `CI_CD_SUMMARY.md:56` admits 22 unfixed failures in a "Note:" parenthetical while parent doc claims a "robust" pipeline.
- `README.md:316-323` lists "Cloudflare Tunnel — Built-in secure internet exposure" and "Multi-User Auth — Secure authentication via Better Auth" — verify real, not promised.

---

## LLM-cadence (prose markers)

- Phrase **"Addresses the code-review finding that …"** appears as the second sentence of *seven* module docstrings: `engine/sequence_risk.py:6`, `stochastic_inflation.py:7`, `fica.py:4`, `asset_allocation.py:7`, `dividend_yield.py:7`, `protocols.py:7`, `rebalancing.py:4`, `db/versioning.py:7`. **No code-review document exists in the repo.**
- `engine/beyond_monte_carlo.py:95,533`: *"This addresses the criticism that …"*
- The word **"comprehensive"** appears 84+ times.
- LLM-style enthusiasm in user-facing strings: `"💰 Guardrails allowed …"`, `"⚖️ Trade-off:…"`, `"🚀"`, `"🎯 Target Retirement"`.
- `engine/enhanced_monte_carlo.py:32-49`: "TIER 1 / TIER 2 / TIER 3 / TIER 4 — GEN3 STATE-OF-THE-ART (Research-grade, maximum realism)".

---

## Misc

- `src/retire/engine/document_processor.py:167` `"images (placeholder for OCR)"` — placeholder language shipped.
- `src/retire/engine/ollama_advisor.py:1119-1243` — 124-line `_get_lan_hosts_to_scan` that **port-scans 254 IPs across multiple /24 subnets** on first run.
- `src/retire/engine/ollama_advisor.py:93-106` `SYSTEM_PROMPT_ELI5` includes hard-coded UI emoji in the *system prompt* (`"You're doing great! ✅"`, `"This needs fixing 🔧"`).

---

## Recommended high-impact deletions / consolidations

| Delete or fold | Lines | Reason |
|---|---|---|
| `engine/protocols.py` | 140 | unused |
| `api/simulation_facade.py` | 43 | unused |
| `engine/historical.py` lines 38-85 | 47 | fictional 2026-2070 projections |
| `engine/enhanced_monte_carlo.py` | 4485 | 95% unused; keep only what `simulator.py` dispatches to |
| `engine/beyond_monte_carlo.py` (`OrthogonalArrayEngine`) | ~200 | speculative DOE |
| Duplicate `GuardrailsStrategy` (pick one) | ~150 | API conflict |
| Duplicate `calculate_sequence_risk_score` (pick one) | ~50 | API conflict |
| `exceptions.py` `__str__` overrides | 32 | no-op |
| `try/except ImportError` chains for `constants_bridge`, `utils.constants`, `utils.conversation_history`, `utils.background_simulation` | ~40 | modules don't exist |
| `tests/test_phase*` and `test_critical_fixes.py` reorganization | thousands | rename/move into module-named tests |

**~6,000-7,000 LOC removable without any feature loss.**
