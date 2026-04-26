# Infra / DevOps / Security Review

**Reviewer:** Opus 4.7. Counts: 4 critical / 11 high / 13 medium / 14 low.

**Overall:** Above-average for an OSS self-hosted project but with several real security gaps. Solid intent (multi-stage builds, non-root users in multi-container path, dependabot for 4 ecosystems, healthchecks, Better Auth + JWKS bridge, security headers, bandit hook). However, the LSIO single-container image runs all services as root; all GitHub Actions are pinned to floating major tags (not SHAs); build-stage downloads have no checksum verification; the production compose file binds Postgres/PgBouncer/Ollama to `0.0.0.0`; no `cap_drop`/`no-new-privileges`/`read_only`; `docker-entrypoint.sh` is `set -e` only. No SBOM, no image signing/Cosign, no Trivy/Grype scan in CI; several committed example secrets use `changeme`.

---

## Critical

- **C1 — `Dockerfile.lsio:98-247`** — Final LSIO image runs all services as root. `s6-overlay`'s `/init` runs as root, and `init-config` does `chown -R "${PUID}:${PGID}" /config`, but `init-usersetup` runs as root and many `s6-rc.d/svc-*/run` scripts wrap with `s6-setuidgid retire` (good) — but any script that omits `s6-setuidgid` runs as root. Pin final `USER` after init scripts complete.
- **C2 — `.github/workflows/ci.yml:21,24,29,39,77,80,85` & `release.yml:22,26,29,37,46,58,67,79,88,107,113`** — All third-party GitHub Actions pinned to floating tags, not SHAs. `actions/checkout@v4`, `pnpm/action-setup@v5`, `astral-sh/setup-uv@v7`, `docker/login-action@v4`, `docker/build-push-action@v7`, `docker/metadata-action@v6`, `softprops/action-gh-release@v2`. Mutable; compromised action steals `GITHUB_TOKEN`, pushes malicious `ghcr.io` image.
- **C3 — `Dockerfile.lsio:117-143`** — `ADD https://github.com/.../s6-overlay-*.tar.xz` and `wget -q -O /usr/local/bin/cloudflared "..."` — no `sha256sum -c`, no GPG. GitHub release-asset replacement = arbitrary code in runtime image. Hard-code SHA256 sums.
- **C4 — `docker-compose.yml:20,44,109,143`** — Postgres (5432), PgBouncer (6432), Frontend (3000), Ollama (11434) bind to `0.0.0.0` by default. Bind to `127.0.0.1` or remove host-side mapping.

## High

- **H1 — `Dockerfile.lsio:9,19,98,162,177` + `frontend/Dockerfile:2,8,19`** — `node:24-alpine` / `python:3.13-alpine` floating major tags. Pin to digests.
- **H2 — `docker-compose.yml:9,140` & `.lsio.yml:50`** — `ollama/ollama:latest` and other `:latest` references. Pin to specific Ollama version + digest.
- **H3 — All compose files** — No `security_opt: ["no-new-privileges:true"]`, no `cap_drop: [ALL]`, no `read_only: true`, no `tmpfs:` for writable paths.
- **H4 — `docker-entrypoint.sh:2`** — Only `set -e`; missing `-u -o pipefail`.
- **H5 — `docker-entrypoint.sh`** — Not registered as PID 1 in production Dockerfile. `Dockerfile:108-110` copies the script and `chmod +x ... || true` (silently ignores chmod failure!), but production stage never `ENTRYPOINT [...]`. **Migration & DB-wait logic never runs in production.**
- **H6 — `Dockerfile:84,131`** — `uvicorn` invoked directly; no `tini`/init for PID-1 signal handling.
- **H7 — `Dockerfile.lsio:206-208`** — Production CORS origins default to `http://localhost:4010`. Hardcoded localhost CORS in image is a footgun.
- **H8 — `release.yml:14-96`** — `build-and-push` job has both `permissions: contents: write` AND `packages: write`. Split: build only needs `packages: write`.
- **H9 — `release.yml` & `ci.yml`** — No image vulnerability scanning, no SBOM, no provenance/Sigstore signing.
- **H10 — `.env.lsio.example:11,14,15`** — `ADMIN_PASSWORD=changeme` (literal weak); `BETTER_AUTH_SECRET=CHANGE_ME_GENERATE_WITH_openssl_rand_base64_32` satisfies length checks but is publicly known.
- **H11 — `.github/workflows/ci.yml:90`** — `uv pip install --system -e ".[dev,ai]"` from `pyproject.toml` ranges, despite committed `uv.lock`. Use `uv sync --frozen --extra dev --extra ai`.

## Medium

- M1 — `Dockerfile:127-128` — Healthcheck pipes through `grep -q`; no quotes around defaults.
- M2 — `docker-compose.test.yml:13-15` — Hardcoded test creds `retire_test/retire_test_pw`; binds `5433:5432` to `0.0.0.0`.
- M3 — `scripts/run_integration_tests.sh:22` — Hardcoded test secret.
- M4 — `.github/workflows/ci.yml:96,99` — Test secrets in workflow file.
- M5 — `docker-compose.yml:66` — Volume bind `./src:/app/src:ro` in production-style compose.
- M6 — `Dockerfile.lsio:38` — `uv pip install ".[ai]" python-dateutil aiosqlite scipy "python-jose[cryptography]"` adds extras not declared in `pyproject.toml`.
- M7 — `Dockerfile:43,90,131` — `uv pip install -e ".[ai]"` editable in production.
- M8 — `Dockerfile:54,70,113` — `useradd -m -u 1000` collides with PUID 1000; no ARG to override; venv stays root-owned.
- M9 — `Dockerfile.lsio:159` — Installs `shadow` package permanently (setuid binaries).
- M10 — `pyproject.toml:60-61` — Bandit `skips=["B101"]` globally + `exclude_dirs=["tests","scripts"]`; pre-commit hook only runs `src/`.
- M11 — `pyproject.toml:34-51` — `semgrep` declared as `[audit]` extra but `.pre-commit-config.yaml` never invokes it.
- M12 — `.pre-commit-config.yaml:39,46,59` — Ad-hoc `bash -c 'grep …'` linters with `'\x27'` escapes are brittle.
- M13 — `root/etc/s6-overlay/s6-rc.d/svc-cloudflared/run:42-46` — Token-only auth enforcement is process-local; doesn't affect already-running backend.

## Low / Nits

- L1 — `docker-compose.yml:4` & `docker-compose.test.yml:5` — `version: '3.8'` obsolete.
- L2 — `Dockerfile:13-16,54-58,95-98` — `apt-get install` without `--no-install-recommends` in some lines.
- L3 — `Dockerfile:8` — Build stage missing `--platform=$BUILDPLATFORM` for cross-arch.
- L4 — `Dockerfile.lsio:117-121` — `ADD https://...` then `tar -C / -Jxpf` extracts arbitrary tarball over root.
- L5 — `Dockerfile.lsio:197-201` — `ENV PUID=1000 PGID=1000` baked at build time (misleading).
- L6 — `release.yml:43,63,85` — `type=raw,value=latest` always tags `:latest` (clobbers RC).
- L7 — `release.yml:25` — `docker/setup-buildx-action@v4` without `platforms: linux/amd64,linux/arm64` on `build-push-action`. Multi-arch claimed but not built.
- L8 — `CONTRIBUTING.md:31` — References missing `docker-compose.dev.yml`.
- L9 — `SECURITY.md:14` — "Email the maintainer directly" with no email address.
- L10 — `SECURITY.md` — No threat model, no scope, no PGP, no SLA, no architecture note.
- L11 — `LICENSE:3` — Future-dated copyright (2026).
- L12 — Missing canonical `.github/SECURITY.md`.
- L13 — `.dockerignore.lsio` exists but Docker only honors `.dockerignore`.
- L14 — `pyproject.toml:11` — `requires-python = ">=3.9"` while Dockerfile uses 3.13.

---

## Top 5 to fix this week

1. C2 — Pin all GH Actions to SHAs (single search-and-replace, biggest supply-chain win).
2. C4 — Bind compose ports to `127.0.0.1` (one-line per service).
3. C3 — Add SHA256 verification for s6-overlay & cloudflared downloads.
4. H5 — Wire `docker-entrypoint.sh` as `ENTRYPOINT` or delete it.
5. H10 — Replace `.env.lsio.example` placeholder secrets with sentinel values + boot-time refusal.
