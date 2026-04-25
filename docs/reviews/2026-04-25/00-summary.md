# Six-Reviewer Audit — 2026-04-25

This directory contains the artifact reports from a six-stream code review run on the
codebase at commit `603cce3b517abfded4894064853ef624d6cf8c27`. The reports are preserved
in-tree because the remediation that follows (tracked across multiple branches and a
single umbrella PR) cites specific findings by reviewer.

## Reviewers

| File | Reviewer | Model | Severity counts |
|---|---|---|---|
| `01-backend-python.md` | Backend Python deep-dive | Opus 4.7 | ~47 C / ~75 H / ~100 M / ~60 L |
| `02-frontend.md` | Frontend code | Opus 4.7 | 4 C / 11 H / 14 M / 12 L |
| `03-infra-devops-security.md` | Infra / DevOps / Security | Opus 4.7 | 4 C / 11 H / 13 M / 14 L |
| `04-architecture.md` | Architecture / design | Opus 4.7 | 5 critical structural issues + 10 major |
| `05-ui-ux.md` | UX / UI design | Opus 4.7 | 8 C / 15 H / 17 M / 17 L |
| `06-ai-slop.md` | AI-slop hunter | Opus 4.7 | Slop score 9 / 10; ~6–7 K LOC removable scaffolding |

## Combined headline numbers

- ~68 critical findings
- ~122 high-severity findings
- ~144 medium findings
- ~103 low / nits
- ~6,000–7,000 lines of LLM-generated scaffolding identified for deletion

## Dominant risk clusters

1. **Security** — IDOR on every scenario route; JWKS algorithm confusion; refresh-token
   replay; SSRF via JWKS / Ollama / document_processor; default-on LAN port scanning;
   CORS `*` + `allow_credentials=True`; `python-jose` CVEs.
2. **Financial correctness** — wrong log-normal `μ` in two of four Monte Carlo engines;
   stochastic inflation silently collapsed to deterministic; AIME wage cap reused across
   all historical years; missing WEP / GPO; Additional Medicare on non-wage income;
   annuity life-expectancy inverted; Roth-conversion tax ignores standard deduction;
   `LedgerTransaction.commit()` silently persists nothing; money stored as binary
   `float`.
3. **Architecture** — `Simulator` god class (2,604 lines); four parallel Monte Carlo
   modules; `protocols.py` and `simulation_facade.py` with zero callers; `utils.*`
   imports that don't exist anywhere in the repo silently swallowed by `except
   ImportError`; mock-only "integration" tests; phase-named test files that grep source
   rather than exercise behavior.
4. **UX / product correctness** — raw decimal percentage inputs (typo `0.7` → 70 %
   return); `MOCK_SCENARIOS` shipped to production with no disclosure; fan chart
   percentile bands rendered by opaque-background overlay trick that breaks legend; no
   "can I retire?" headline answer; AI advisor with zero compliance scaffolding.
5. **Infra** — all GH Actions pinned to floating tags; Dockerfile `ADD` / `wget` of
   s6-overlay and cloudflared with no checksum; compose binds Postgres / PgBouncer /
   Ollama / Frontend to `0.0.0.0`; `docker-entrypoint.sh` is dead code (never wired as
   `ENTRYPOINT`); `.env.lsio.example` ships `changeme` secrets.

## Remediation plan

The full phased remediation plan is at
`/Users/jacobj/.llms/plans/montecarlo_retire_remediation.plan.md` (not in-repo). It
groups the findings into 25+ branches across 8 phases targeting the umbrella PR.
