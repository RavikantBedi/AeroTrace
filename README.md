# AeroTrace

**UAV Engineering, Test, Reliability & Production Digital Thread Platform**

> All data in this repository is **SYNTHETIC** or public. It is **not** operational, not
> flight-safety relevant, and not derived from any organization's confidential material.
> **SYNTHETIC DATA — NOT FOR OPERATIONAL USE.**

AeroTrace is a production-oriented, event-driven microservices platform that connects the full
engineering digital thread of an unmanned aerial vehicle programme:

```
requirement → vehicle configuration → BOM / part genealogy → build & QC → pre-flight
→ flight test → telemetry ingestion → analysis → anomaly detection → issue / NCR
→ root cause → corrective action → retest → verification → approved configuration
→ production → part life & maintenance → continuous engineering feedback
```

## Status

**Local engineering pilot, 14 December 2026.** Start with the [guided demo](docs/ENGINEERING.md).
The example traces a voltage excursion from the installed serial number and frozen configuration
through a corrective action, retest comparison, approval and PDF. Use the [verification log](docs/STATUS.md)
for tested scope and open production gates across phases 0 through 10.

## Documentation map

| Document | Purpose |
|---|---|
| [docs/PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md) | The authoritative specification and project memory |
| [docs/STATUS.md](docs/STATUS.md) | What is actually implemented, verified, and known-broken |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Phase plan and acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Services, data ownership, eventing, diagrams |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture decision records |
| [docs/DATA_MODEL.md](docs/DATA_MODEL.md) | Per-service schemas |
| [docs/EVENT_CATALOG.md](docs/EVENT_CATALOG.md) | Versioned event contracts |
| [docs/API.md](docs/API.md) | Public API surface and versioning |
| [docs/SECURITY.md](docs/SECURITY.md) | Threat model, authN/Z, controls |
| [docs/TESTING.md](docs/TESTING.md) | Test strategy and commands |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Local, CI, and Kubernetes deployment |
| [docs/DEMO.md](docs/DEMO.md) | Synthetic demo script |
| [docs/PILOT_ACCEPTANCE.md](docs/PILOT_ACCEPTANCE.md) | Manager and independent reviewer acceptance checks |
| [docs/ROI.md](docs/ROI.md) | ROI model (estimate, never actual company data) |

## Quick start (development)

Prerequisites: Docker Desktop (with Compose v2), `uv`, Python 3.12 (managed by `uv`), Node.js 22.12+ and PowerShell 7.

```powershell
# 1. Environment + dev RSA keys
pwsh ./scripts/bootstrap.ps1

# 2. Start infrastructure (Postgres, Redis, Redpanda, Prometheus, Grafana, Jaeger, Loki, OTel)
pwsh ./scripts/up.ps1
#    Object storage (MinIO) is optional for development (local storage by default):
#    docker compose --profile object-storage up -d

# 3. Install Python workspace and run migrations
uv sync --all-packages --frozen
pwsh ./scripts/migrate.ps1

# 4. Start the backend services (separate terminals) and the web app
pwsh ./scripts/run-services.ps1

# In a second terminal from the repository root
Set-Location apps/web
npm.cmd ci
npm.cmd run dev
```

Then open:

| Surface | URL |
|---|---|
| Web UI | http://localhost:5173 |
| API Gateway / OpenAPI | http://localhost:8000/api/v1/openapi.json |
| Identity service | http://localhost:8001 |
| Vehicle service | http://localhost:8002 |
| Audit service | http://localhost:8003 |
| Inventory service | http://localhost:8004 |
| Engineering OpenAPI | http://localhost:8005/docs |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |
| Jaeger | http://localhost:16686 |
| MinIO console (optional object-storage profile) | http://localhost:9001 |
| Redpanda console | http://localhost:8080 |

Default development login (synthetic, local only): `admin@aerotrace.local` / `ChangeMe-Admin-123!`
— override with `BOOTSTRAP_ADMIN_*` in `.env`.

## Repository layout

```
apps/web/                  React + TypeScript control room UI
apps/gateway/              Public API gateway (authN, rate limit, routing, telemetry)
services/identity/         Users, roles, permissions, OAuth2/JWT issuance, JWKS
services/vehicle/          Vehicles, configuration revisions + immutable snapshots (outbox publisher)
services/inventory/        Parts, part numbers, lots, suppliers, BOM, install/remove genealogy
services/operations/       Test, flight, telemetry, analytics, report, issue, production, simulator and evidence
infra/                     Helm chart and web proxy configuration
services/audit/            Append-only audit trail, event consumer
packages/shared-python/    Shared runtime: config, logging, outbox, kafka, otel, security
packages/event-schemas/    Versioned event envelope + payload contracts
packages/shared-typescript/ Generated API/event types for the web app
infrastructure/            Compose-time configuration (Prometheus, Grafana, OTel, Loki, Postgres init)
data/                      Synthetic fixtures and generated sample telemetry
docs/                      Project memory
tests/                     Cross-service integration, contract, e2e, load tests
scripts/                   Bootstrap, run, migrate, security and smoke scripts
```

## Security notes

* No secrets are committed. `.env` is git-ignored; development keys live in `secrets/` (ignored).
* All services validate JWTs issued by the identity service (RS256, JWKS).
* Authorization is enforced per route with least-privilege roles.
* Uploads are limited to 8 MiB. See the [parser boundaries](docs/ENGINEERING.md#api-reference)
  and isolate the worker before accepting external data.

## License

Internal demonstration project. Synthetic data only.
