# Health Check Endpoints

Monte Carlo Retire exposes two separate health endpoints following the
Kubernetes / cloud-native probe model.

---

## `/live` — Liveness Probe

| Property | Value |
| :------- | :---- |
| **Method** | `GET` |
| **Auth required** | No |
| **Performs I/O** | No |
| **Response time** | < 5 ms |
| **Success** | `200 {"status": "alive"}` |

Use `/live` as the **liveness** probe in Kubernetes / Docker health checks.
The container is restarted only when this endpoint stops responding — it never
performs external calls, so it distinguishes "process is dead or deadlocked"
from "a downstream dependency is temporarily unavailable".

```bash
curl http://localhost:8000/live
# {"status":"alive"}
```

---

## `/ready` — Readiness Probe

| Property | Value |
| :------- | :---- |
| **Method** | `GET` |
| **Auth required** | No |
| **Performs I/O** | Yes — DB, JWKS, optional Ollama |
| **Response time** | < 5 s (timeout per check) |
| **Success** | `200 {"status": "ready", "checks": {...}}` |
| **Failure** | `503 {"status": "not_ready", "checks": {...}}` |

Use `/ready` as the **readiness** probe.  Traffic is withheld from the pod
until all enabled checks pass.  This prevents load-balanced traffic from
reaching an instance whose database connection is not yet established.

### Checks performed

| Check | Condition | Fatal on failure? |
| :---- | :-------- | :---------------- |
| `database` | `SELECT 1` via async SQLAlchemy engine | **Yes** |
| `jwks` | `GET <RETIRE_FRONTEND_URL>/api/auth/jwks` | Yes (when `RETIRE_JWKS_ENABLED=true`) |
| `alembic` | Current DB head == script head | Yes (when `alembic.ini` present) |
| `ollama` | Ollama `/api/version` responds | **No** — non-fatal; noted in checks map |

```bash
curl http://localhost:8000/ready
# {"status":"ready","checks":{"database":"ok","jwks":"ok","alembic":"at_head"}}
```

---

## Dockerfile `HEALTHCHECK`

The production `Dockerfile` uses `/ready` with a `start-period=60s` to allow
the database sufficient time to accept connections on cold start:

```dockerfile
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl --fail http://localhost:8000/ready | grep -q '"status":"ready"' || exit 1
```

---

## Legacy `/health`

The original `/health` endpoint is retained for backward compatibility with
existing monitoring configurations.  It performs a single DB ping and returns
`{"status": "healthy"}`.  New integrations should prefer `/ready`.
