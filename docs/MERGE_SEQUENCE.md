# Merge Sequence Checklist — 29 Open PRs

> Snapshot: 2026-04-26. Reflects all 29 draft PRs open against `jacobaijohnson/montecarlo-retire` after the P4.1c addition (#93). Already-merged work (#45–53, #55–56, #58, #61–62, plus reverted #66/#71) is **not** in this checklist.

## Dependency graph

```mermaid
flowchart LR
  classDef done fill:#1f883d,stroke:#1f883d,color:#fff
  classDef ready fill:#0969da,stroke:#0969da,color:#fff
  classDef chained fill:#9a6700,stroke:#9a6700,color:#fff
  classDef late fill:#cf222e,stroke:#cf222e,color:#fff
  classDef last fill:#6639ba,stroke:#6639ba,color:#fff

  main[(origin/main<br/>5c017a0+)]:::done

  %% Tier 1 — independent
  subgraph t1[Tier 1 — independent regen + single-shot PRs]
    PR89[#89 Decimal regen<br/>refactor/money-as-decimal-pydantic]:::ready
    PR92[#92 owner-scoping regen<br/>security/owner-scoping]:::ready
    PR54[#54 GH Actions hardening]:::ready
    PR57[#57 Docker hardening]:::ready
    PR70[#70 Job queue P4.4]:::ready
    PR64[#64 Observability P7.1]:::ready
    PR65[#65 Frontend form bugs P5.1]:::ready
    PR63[#63 Design-system inputs P5.2]:::ready
  end

  %% Tier 2 — additive test coverage
  subgraph t2[Tier 2 — additive coverage]
    PR68[#68 Test redistribution + property]:::ready
    PR72[#72 db coverage]:::ready
    PR73[#73 models+main coverage]:::ready
    PR74[#74 api+auth coverage]:::ready
    PR75[#75 engine coverage]:::ready
  end

  %% Tier 3 — engine consolidation chain
  subgraph t3[Tier 3 — engine consolidation P4.3]
    PR76[#76 returns/]:::chained
    PR77[#77 sampling/]:::chained
    PR78[#78 dynamics/]:::chained
    PR79[#79 cleanup capstone]:::chained
    PR76 --> PR77 --> PR78 --> PR79
  end

  %% Tier 4 — Simulator decomposition chain
  subgraph t4[Tier 4 — Simulator decomp P4.2]
    PR80[#80 ReturnGenerator]:::chained
    PR84[#84 TaxApplier]:::chained
    PR85[#85 WithdrawalRouter]:::chained
    PR86[#86 IncomeStreams + Rebalancer]:::chained
    PR90[#90 RothPlanner + orchestrator]:::chained
    PR80 --> PR84 --> PR85 --> PR86 --> PR90
  end

  %% Tier 5 — Plan Workspace IA chain
  subgraph t5[Tier 5 — frontend IA pivot P5.3]
    PR81[#81 workspace routes]:::chained
    PR83[#83 autosave + microcopy]:::chained
    PR87[#87 advisor + stress-test + analytics]:::chained
    PR81 --> PR83 --> PR87
  end

  %% Tier 6 — Hexagonal layout chain LAST
  subgraph t6[Tier 6 — hexagonal P4.1 LATE]
    PR88[#88 engine→domain]:::late
    PR91[#91 db+auth→adapters/outbound]:::late
    PR93[#93 api→adapters/inbound]:::late
    PR88 --> PR91 --> PR93
  end

  %% Tier 7 — release LAST
  subgraph t7[Tier 7 — release]
    PR82[#82 release 0.4.0]:::last
  end

  main --> t1
  main --> t2
  main --> t3
  main --> t4
  main --> t5
  t3 --> t6
  t4 --> t6
  t5 --> t6
  t6 --> t7

  %% Cross-tier conflict notes
  PR89 -.conflict-risk.-> PR86
  PR92 -.conflict-risk.-> PR93
  PR75 -.conflict-risk.-> PR79
  PR75 -.conflict-risk.-> PR90
```

**Legend:**
- 🟦 Ready to merge in any order
- 🟧 Chained (must merge in stack order)
- 🟥 Late (renames the world; merge after everything else stabilizes)
- 🟪 Absolute last

---

## Ordered checklist

Use this in your GitHub PR queue. Items in the same tier can be merged in any order **unless** marked with a conflict risk.

### Phase A — Critical regenerations FIRST (fixes the reverted work)

These restore important functionality that the reverts removed. Land before anything in Tier 4/5 that touches the same files.

- [ ] **#89** `refactor(money)`: Decimal at Pydantic boundary [REGEN]
  - **Conflict risk:** touches `src/retire/models/account.py`. Already verified to preserve P3.4's `CostBasisLot` (the original conflict was the reason for the revert).
  - **After merging:** check if any open PR (notably #86 P4.2d) needs a one-line rebase to keep its Decimal-aware additions in sync.

- [ ] **#92** `security(api+db)`: per-user data isolation [REGEN]
  - **Schema migration**: ships an Alembic revision (`scenarios.owner_id NOT NULL` backfill).
  - **Conflict risk:** touches `src/retire/api/{scenarios,simulations,comparisons,advisor}.py` and `src/retire/db/repository.py`. After this lands, any open PR that touches these files needs a rebase.
  - **Production migration step:** existing installations must run `alembic upgrade head` after deploy.

### Phase B — Independent backend / infra (any order)

- [ ] **#70** `feat(api)`: job queue (202 + LISTEN/NOTIFY + worker + recovery) [P4.4]
  - **Touches:** `src/retire/api/simulations.py`, `src/retire/db/jobs.py`, new `src/retire/workers/`, `root/etc/s6-overlay/...`
- [ ] **#54** `security(ci)`: SHA-pinned actions + Trivy + Cosign + multi-arch [P6.1]
  - **Touches:** `.github/workflows/`. Zero overlap with any other PR.
  - **⚠️ Action required after merge:** add repo secrets `CI_TEST_RETIRE_AUTH_SECRET` and `CI_TEST_BETTER_AUTH_SECRET` in Settings → Secrets and variables → Actions.
- [ ] **#57** `build(docker)`: SHA-verified downloads + tini + ENTRYPOINT wired [P6.2]
  - **Touches:** `Dockerfile`, `Dockerfile.lsio`, `docker-compose.*.yml`, s6 scripts.
  - **⚠️ Action required:** if you provision via Docker secrets, create `secrets/better_auth_secret.txt` and `secrets/postgres_password.txt`.
- [ ] **#64** `feat(observability)`: structlog + Prometheus + /live + /ready [P7.1]
  - **Touches:** `src/retire/main.py`, new `src/retire/observability/`, `.github/SECURITY.md`, `docs/methodology.md`.
  - **⚠️ Action required:** set `RETIRE_METRICS_TOKEN` env var to enable `/metrics`.

### Phase C — Frontend single-shots (any order)

- [ ] **#65** `fix(frontend)`: MOCK_SCENARIOS + NaN inputs + cache clear + AlertDialog + timeouts [P5.1]
  - **Touches:** `frontend/src/app/(dashboard)/scenarios/page.tsx`, `frontend/src/lib/store/auth-store.ts`, `frontend/src/lib/api/client.ts`. **Conflict risk** with #81 (workspace IA pivot) which moves files.
- [ ] **#63** `feat(ui)`: MoneyInput / PercentInput / AgeInput / DateInput + fan-chart band fix [P5.2]
  - **Touches:** new `frontend/src/components/ui/inputs/`, `frontend/src/components/charts/balance-fan-chart.tsx`.

### Phase D — Test coverage (additive, any order)

- [ ] **#68** `test`: redistribution + hypothesis property tests [P8.1]
  - Was stacked on #49 (already merged). **Rebase to main before merging.**
- [ ] **#72** `test(db)`: versioning + engine coverage [P8.2c]
  - 6 xfails document open bugs.
- [ ] **#73** `test(models+main)`: 11 modules, 239 passing + 8 xfail [P8.2d]
- [ ] **#74** `test(api+auth)`: comparisons + rate_limit + auth/seed [P8.2b]
- [ ] **#75** `test(engine)`: 9 modules + parallel-alignment regression [P8.2a]
  - **Conflict risk:** the engine tests target current `src/retire/engine/` paths. After Tier 6 (hexagonal) lands, these need a path-rename rebase to `src/retire/domain/` (or rely on the deprecation shims).

### Phase E — Engine consolidation chain (in order)

- [ ] **#76** `refactor(engine)`: extract `returns/` folder [P4.3a]
- [ ] **#77** `refactor(engine)`: extract `sampling/` folder [P4.3b]
- [ ] **#78** `refactor(engine)`: extract `dynamics/` folder [P4.3c]
- [ ] **#79** `chore(engine)`: cleanup capstone — −1,180 LOC [P4.3d]

**Why in order:** each rebases on the previous; out-of-order merge produces non-trivial conflicts.

### Phase F — Simulator decomposition chain (in order)

- [ ] **#80** `refactor(simulator)`: extract `ReturnGenerator` Protocol [P4.2a]
- [ ] **#84** `refactor(simulator)`: extract `TaxApplier` Protocol [P4.2b]
- [ ] **#85** `refactor(simulator)`: extract `WithdrawalRouter` Protocol [P4.2c]
- [ ] **#86** `refactor(simulator)`: extract `IncomeStreamCalculator` + `Rebalancer` [P4.2d]
- [ ] **#90** `refactor(simulator)`: `RothConversionPlanner` + cachetools + chunk collapse [P4.2e]

**Why in order:** every link extends the same `Simulator.__init__` signature.

**Conflict risk with Phase E:** both add files under `src/retire/engine/`. Land Phase E first if possible (engine taxonomy stabilizes before god-class decomposition).

### Phase G — Plan Workspace IA chain (in order, frontend-only)

- [ ] **#81** `feat(workspace)`: scenario-centric IA pivot [P5.3a]
- [ ] **#83** `feat(workspace)`: draft autosave + skeletons + compact currency [P5.3b]
- [ ] **#87** `feat(workspace)`: advisor compliance + stress-test runs + analytics viz [P5.3c]

**Fully independent of all backend phases.** Can run in parallel with A/B/D/E/F.

### Phase H — Hexagonal layout chain LATE (in order)

- [ ] **#88** `chore(rename)`: `engine/` → `domain/` (1/3) [P4.1a]
- [ ] **#91** `chore(rename)`: `db/` + `auth/jwks_verifier` → `adapters/outbound/` (2/3) [P4.1b]
- [ ] **#93** `chore(rename)`: `api/` → `adapters/inbound/http/` (3/3) [P4.1c]

**Why LATE:** these renames touch every file. If any Phase E/F PR is still open when these merge, expect mechanical merge conflicts at the rename boundary. **Best practice:** drain Phases A–G fully before opening these for merge.

**Known follow-up:** `.importlinter` Contract 3 (inbound→outbound forbidden) is **intentionally broken** in #93 — needs a separate DI-refactor PR after.

### Phase I — Release ABSOLUTE LAST

- [ ] **#82** `chore(release)`: 0.4.0 — version bump + comprehensive CHANGELOG [P9.1]
  - **Do not merge before everything else.** The CHANGELOG references all the prior PRs by number; if you merge this earlier, the CHANGELOG describes commits not yet on main.

After #82 lands:
- [ ] Tag `v0.4.0`
- [ ] Release workflow (#54 must be merged first) builds + signs + pushes multi-arch images
- [ ] Verify `ghcr.io/jacobaijohnson/montecarlo-retire-{backend,frontend}:0.4.0` published with provenance + SBOM

---

## Cross-tier conflict-risk matrix

| If you've merged | Watch out when merging | Why |
|---|---|---|
| #89 (Decimal regen) | #86, #80, #84, #85, #90 | Decimal types in models propagate into Simulator decomposition components |
| #92 (owner-scoping regen) | #93 (api→inbound rename), #70 (job queue API) | All touch `src/retire/api/{scenarios,simulations,...}.py` |
| #75, #74, #72, #73 (tests) | Phase H (hexagonal renames) | Tests use current paths; need post-rename rebase or rely on deprecation shims |
| Phase E chain (#76–#79) | Phase F chain (#80–#90) | Both add to `src/retire/engine/`. Resolve by merging E first then rebasing F |
| Phase H chain (#88–#93) | Anything still open | Renames every file; do not start until A–G complete |

## Quick-reference cheat sheet

```
DAY 1 — Phase A (critical regens):           #89, #92            (2 PRs)
DAY 1 — Phase B (independent infra):         #70, #54, #57, #64  (4 PRs)
DAY 1 — Phase C (frontend single-shots):     #65, #63            (2 PRs)
DAY 1 — Phase D (test coverage):             #68, #72, #73, #74, #75  (5 PRs)
DAY 2 — Phase E (engine chain):              #76 → #77 → #78 → #79     (4 PRs in order)
DAY 2 — Phase F (Simulator chain):           #80 → #84 → #85 → #86 → #90  (5 PRs in order)
DAY 2 — Phase G (frontend IA chain):         #81 → #83 → #87           (3 PRs in order)
DAY 3 — Phase H (hexagonal LATE):            #88 → #91 → #93           (3 PRs in order)
DAY 3 — Phase I (release LAST):              #82                       (1 PR)
                                                                       ───
                                                              Total: 29 PRs
```

Practical rhythm: Phases A–D in one session (≈ 13 PRs, mostly low-risk), Phases E–G in a second session (12 PRs, mostly chains so do them sequentially), Phase H+I in a final session after smoke-testing main.
