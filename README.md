# AeroTrace

**A digital engineering workspace for UAV development, testing, quality, and production.**

AeroTrace brings vehicle configurations, parts, test campaigns, flight evidence, production records, and corrective actions together. Teams can follow a finding from the aircraft and installed part back to the configuration and evidence that produced it.

> **Engineering pilot. Synthetic data only. Not for flight operations, certification, or safety decisions.** See [current status and open release checks](docs/STATUS.md) before evaluating deployment.

**Project showcase:** [ravikantbedi.github.io/AeroTrace](https://ravikantbedi.github.io/AeroTrace/) · **Source code:** [GitHub repository](https://github.com/RavikantBedi/AeroTrace)

The public showcase is a static project page. The interactive application requires the backend and infrastructure described below; it is not hosted by GitHub Pages.

## What problem does it solve?

Engineering evidence often lives in separate spreadsheets, logs, documents, and tools. When a test finds a problem, it can take time to establish which aircraft configuration and installed parts were involved, whether a retest fixed the issue, and which evidence supports the decision.

AeroTrace provides a connected record for that work. Its synthetic demonstration follows a voltage excursion from a flight log through configuration and part history, an issue and corrective action, a comparison retest, reviewer approval, and a generated PDF evidence pack.

## See the application

These screenshots show the local web application with synthetic records.

### Flight review

Review a recorded flight, its measurements, excursions, and linked evidence.

![AeroTrace flight review screen](docs/images/flight-review.png)

### Flight evidence reports

Generate and retrieve a PDF evidence pack for a selected flight and analysis.

![AeroTrace flight reports screen](docs/images/flight-reports.png)

<details>
<summary>More screens: flight review, quality, corrective actions, and mobile reports</summary>

| Flight review | Quality and CAPA |
|---|---|
| <img src="docs/images/flight-review-dark.png" alt="Dark flight review screen with telemetry and evidence" width="480"> | <img src="docs/images/quality.png" alt="Issue and corrective action workflow" width="480"> |

| Issues and corrective actions | Mobile report view |
|---|---|
| <img src="docs/images/issues-capa.png" alt="Issues and CAPA page" width="480"> | <img src="docs/images/reports-mobile.png" alt="Reports page on a mobile screen" width="240"> |

</details>

## How the workflow fits together

```mermaid
flowchart LR
    A[Vehicle and configuration] --> B[Parts and BOM]
    B --> C[Test campaign and flight]
    C --> D[Telemetry and evidence]
    D --> E[Analysis and excursions]
    E --> F[Issue and corrective action]
    F --> G[Retest and review]
    G --> H[Approved record and PDF report]
    H --> I[Production and part history]
    I -. feedback .-> A
```

## Architecture

The React web application sends authenticated requests through a FastAPI gateway. The gateway checks tokens and permissions, applies rate limits, and routes requests to domain services. Services own their records in PostgreSQL and publish changes through a transactional outbox to Redpanda. The audit service consumes those events into an append-only audit trail. Redis supports rate limiting; Prometheus, Grafana, Jaeger, Loki, and OpenTelemetry support local monitoring and tracing.

```mermaid
flowchart TB
    User[Engineer or reviewer] --> Web[Web UI · React and TypeScript]
    Web --> Gateway[API gateway · FastAPI]
    Gateway --> Identity[Identity · OAuth2, JWT, RBAC]
    Gateway --> Vehicle[Vehicle and configuration]
    Gateway --> Inventory[Parts, BOM, genealogy]
    Gateway --> Operations[Tests, flights, telemetry, quality, reports, production]
    Vehicle --> VDB[(Vehicle database)]
    Inventory --> IDB[(Inventory database)]
    Operations --> ODB[(Operations domain databases)]
    Identity --> UDB[(Identity database)]
    Vehicle --> Broker[Redpanda event broker]
    Inventory --> Broker
    Operations --> Broker
    Identity --> Broker
    Broker --> Audit[Audit event consumer]
    Audit --> ADB[(Audit database)]
    Gateway --> Redis[(Redis rate limits)]
    Obs[OpenTelemetry · Prometheus · Grafana · Jaeger · Loki] -. telemetry .-> Gateway
    Obs -. telemetry .-> Operations
```

Each domain service owns its data. Cross-service updates are shared as versioned events, while the gateway presents a single API entry point to the web application. For service boundaries, event contracts, and deployment details, see [architecture](docs/ARCHITECTURE.md), [API notes](docs/API.md), and [deployment guide](docs/DEPLOYMENT.md).

## Start a local development environment

### Requirements

- Docker Desktop with Docker Compose v2
- PowerShell 7 (`pwsh`)
- `uv` and Python 3.12 (the workspace can manage Python through `uv`)
- Node.js 20.19 or newer and npm

### Start the services

From the repository root, run:

```powershell
# Create a local environment file and development signing keys
pwsh ./scripts/bootstrap.ps1

# Start PostgreSQL, Redis, Redpanda, and local observability tools
pwsh ./scripts/up.ps1

# Install the Python workspace and create database tables
uv sync --all-packages --frozen
pwsh ./scripts/migrate.ps1

# Start backend services in a terminal
pwsh ./scripts/run-services.ps1
```

In a second terminal, start the web application:

```powershell
Set-Location apps/web
npm ci
npm run dev
```

Open **http://localhost:5173**. Local service addresses and optional tools are listed in [the engineering guide](docs/ENGINEERING.md). The bootstrap script creates local development settings; do not reuse those settings or keys in a deployed environment.

## Try the guided demonstration

With the local stack running, execute:

```powershell
uv run pytest tests/smoke/test_engineering.py -v
```

Then use **Flight review** to compare the paired synthetic flights, follow the linked issue and corrective action, and open **Reports** to generate a PDF evidence pack. The [engineering guide](docs/ENGINEERING.md) walks through the screens and explains the recorded evidence.

## What is in the repository?

| Path | Purpose |
|---|---|
| `apps/web` | React and TypeScript engineering workspace |
| `apps/gateway` | Authenticated API entry point and request routing |
| `services/identity` | Users, roles, permissions, and token issuance |
| `services/vehicle` | Vehicle records and configuration snapshots |
| `services/inventory` | Suppliers, parts, BOMs, and installation history |
| `services/operations` | Tests, flights, telemetry, analysis, quality, reports, and production workflows |
| `services/audit` | Append-only event audit trail |
| `packages` | Shared Python libraries and event contracts |
| `infra` | Compose, Helm, and local monitoring configuration |
| `docs` | Architecture, setup, security, operations, and project status |
| `tests` | Unit, integration, smoke, and load checks |

## Production and safety status

AeroTrace is built as a production-oriented engineering pilot, but the repository does not claim production or flight-safety readiness. Before any real deployment, follow the current [status and verification record](docs/STATUS.md) and [security notes](docs/SECURITY.md). They identify open work such as deployment hardening, recovery and storage validation, and end-to-end release checks. Use synthetic data unless your own safety, security, privacy, and operational reviews approve another use.

## More information

- [Guided engineering workflow](docs/ENGINEERING.md)
- [Architecture and service boundaries](docs/ARCHITECTURE.md)
- [API overview](docs/API.md)
- [Security notes](docs/SECURITY.md)
- [Deployment guide](docs/DEPLOYMENT.md)
- [Current implementation status](docs/STATUS.md)
- [Roadmap and acceptance criteria](docs/ROADMAP.md)

## License

This repository is an internal demonstration project. No open-source license is currently provided.
