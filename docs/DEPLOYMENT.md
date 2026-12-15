# AeroTrace — Deployment

> For the current pilot see [engineering workflows and contracts](ENGINEERING.md#deployment-and-recovery) and [verified results](STATUS.md). The foundation notes below document earlier scope.

## Local (development)

```powershell
pwsh ./scripts/bootstrap.ps1      # .env + secrets/dev RSA keys
pwsh ./scripts/up.ps1             # docker compose up -d --wait
pwsh ./scripts/migrate.ps1        # four Alembic migrations plus operations schemas
pwsh ./scripts/run-services.ps1   # six backend services on the host
Set-Location apps/web
npm.cmd ci
npm.cmd run dev
```

Application services run on the **host** in Phase 0 (ADR-0002). Compose provides infrastructure only.

## Ports

| Surface | URL |
|---|---|
| Web (Vite) | http://localhost:5173 |
| Gateway / OpenAPI | http://localhost:8000 · `/api/v1/openapi.json` |
| Identity | http://localhost:8001 |
| Vehicle | http://localhost:8002 |
| Audit | http://localhost:8003 |
| Inventory | http://localhost:8004 |
| Operations | http://localhost:8005 |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |
| Jaeger | http://localhost:16686 |
| Redpanda Console | http://localhost:8080 |
| MinIO console | http://localhost:9001 (profile `object-storage`) |

## Compose profiles

- Default: Postgres, Redis, Redpanda + Console, Prometheus, Grafana, Jaeger, OTel Collector, Loki,
  Promtail.
- `--profile object-storage`: adds MinIO + bucket init (not required for Phase 0).

## Database reset

The Postgres init script runs only on a fresh volume:

```powershell
docker compose down -v
docker compose up -d --wait
pwsh ./scripts/migrate.ps1
```

## Migrations

Schema is owned by Alembic per service: `services/<svc>/alembic.ini` + `migrations/`.
`AUTO_CREATE_SCHEMA=true` in the dev `.env` also creates tables at startup (ADR-0019); disable it for a
migrations-only environment.

