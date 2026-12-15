# AeroTrace — Testing (Phases 0 and 1)

> For the current pilot see [engineering workflows and contracts](ENGINEERING.md#reproduce-the-demonstration) and [verified results](STATUS.md). The foundation notes below document earlier scope.

## Commands

```powershell
pwsh ./scripts/test.ps1        # pytest + ruff + mypy + bandit
uv run pytest                  # tests only
uv run pytest -m smoke         # infra smoke (needs the running stack)
cd apps/web; npm run build      # web type-check + build
```

## Layout

| Path | Kind |
|---|---|
| `packages/event-schemas/tests` | envelope, topics, registry unit tests |
| `packages/shared-python/tests` | JWT/RBAC, retry, error-envelope unit tests |
| `tests/integration` | service logic against a real SQLite database (identity auth, vehicle outbox, audit idempotency) |
| `tests/smoke` | Phase 0 and 1 end-to-end via the running gateway (skipped if unreachable) |

## Markers

- `integration`: requires Docker infrastructure (none currently; the DB tests use SQLite).
- `smoke`: Phase 0 and 1 end-to-end; auto-skips when the gateway is not running.

## What is covered

- Event envelope round-trip and validation; topic/DLQ naming; payload registry.
- JWT issuance/validation, audience/expiry rejection, JWKS shape, permission expansion.
- Retry/backoff semantics; error-envelope mapping.
- Identity: bootstrap, login, wrong-password audit, refresh rotation + reuse rejection, user creation.
- Vehicle: create + one outbox event, duplicate serial rejection, update before/after event.
- Audit: duplicate delivery → exactly one row; distinct events recorded separately.
- Smoke coverage includes concurrent token rotation, supplier and lot creation, BOM validation
  and release, configuration freeze, bidirectional traceability, removal and resource-specific audit checks.

## Not yet covered

Hosted browser automation, full failure injection and migration round-trip in CI. See STATUS.md for local browser, worker and k6 results.

## Current result

See [STATUS.md](STATUS.md) for the dated local regression, browser and hosted CI status.
