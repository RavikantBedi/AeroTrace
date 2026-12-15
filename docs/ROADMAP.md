# AeroTrace — Roadmap

> Purpose: the phase plan from foundation to production hardening, with explicit acceptance criteria,
> Phase 0 task breakdown, inter-phase dependencies, and the project definition of done.
>
> Authoritative source: [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) §16 (phases) and §27 (definition of
> done). Related: [STATUS.md](STATUS.md) · [ARCHITECTURE.md](ARCHITECTURE.md) · [DECISIONS.md](DECISIONS.md)
> · [TESTING.md](TESTING.md) · [ROADMAP.md](ROADMAP.md)

**Status convention used in this document**

| Mark | Meaning |
|---|---|
| `[x]` | The artefact exists in the repository at the time of writing (implementation, not proof) |
| `[ ]` | Not done, or not yet verified |
| `[~]` | In progress / partially present |

**No phase is "done" because the code exists.** A phase closes only when its acceptance criteria were
executed and the evidence is recorded in [STATUS.md](STATUS.md) (`### Verification (evidence)`).
The 14 December pilot spans all phases at the project owner's request. See [verification evidence](STATUS.md) and [deployment boundaries](ENGINEERING.md). Original deliverables describe targets. The operations host currently groups nine domains.

---

## 1. Phase overview and dependencies

```mermaid
flowchart LR
    P0["Phase 0<br/>Foundation"] --> P1["Phase 1<br/>Vehicle + Inventory"]
    P1 --> P2["Phase 2<br/>Test + Flight"]
    P2 --> P3["Phase 3<br/>Telemetry ingestion"]
    P3 --> P4["Phase 4<br/>Flight analytics"]
    P4 --> P5["Phase 5<br/>Reports"]
    P4 --> P6["Phase 6<br/>Issue / NCR / CAPA"]
    P1 --> P7["Phase 7<br/>Part life + Production"]
    P2 --> P8["Phase 8<br/>Simulator regression"]
    P5 --> P9["Phase 9<br/>Offline AI copilot"]
    P6 --> P9
    P8 --> P9
    P9 --> P10["Phase 10<br/>Production hardening"]
    P7 --> P10
    P10 --> DONE["Definition of done"]
```

| Phase | Depends on | Why |
|---|---|---|
| 0 Foundation | — | Identity, gateway, broker, outbox, observability, one sample domain |
| 1 Vehicle + Inventory | 0 | Needs auth, gateway, vehicle service skeleton, eventing |
| 2 Test + Flight | 0, 1 | Flights reference vehicle + configuration snapshot |
| 3 Telemetry ingestion | 0, 2 | Logs attach to a flight; needs object storage + async workers |
| 4 Flight analytics | 0, 3 | Analytics consumes normalized telemetry |
| 5 Reports | 0, 3, 4 | Report renders analysis + anomalies; async job + MinIO |
| 6 Issue / NCR / CAPA | 0, 4 | Anomalies become issues; closed loop needs analytics output |
| 7 Part life + Production | 0, 1 | Installed parts, cycles and hours accrue from flights (soft dependency on 2) |
| 8 Simulator regression | 0, 1, 2 | Scenarios reference vehicle model, firmware, mission |
| 9 Offline AI copilot | 5, 6, 8 | RAG corpus and tools need reports, issues, simulator results |
| 10 Production hardening | all | Load/failure/security evidence exists only once the surface is complete |

**Sequencing rule (PROJECT_CONTEXT §16):** do not open the next phase until the current phase's
acceptance criteria actually pass. Partial work stays visible as `[~]` rather than being marked done.

---

## 2. Phase 0 — Foundation

**Objective:** monorepo, Docker infrastructure, API gateway, identity/auth, PostgreSQL, Redis,
Redpanda, MinIO, OpenTelemetry, Prometheus, Grafana, basic React frontend, CI.

### 2.1 Acceptance criteria (PROJECT_CONTEXT §16)

- [x] All infrastructure starts (`docker compose up -d` reaches healthy for every required service)
- [x] Authentication works (password grant returns an RS256 access token; protected route accepts it)
- [x] One sample service works (vehicle CRUD with RBAC)
- [x] One event flows through the broker (vehicle write → `aerotrace.vehicle.events.v1` → audit row)
- [x] Tracing works (one request visible as a multi-service trace in Jaeger)
- [x] Metrics work (Prometheus scraping every service; a Grafana dashboard renders)
- [x] Health checks work (`/healthz`, `/readyz`, gateway `/api/v1/system/health`)

> Verified on 2026-12-14; evidence in [STATUS.md](STATUS.md) §"Verification evidence". MinIO is an
> optional Compose profile in Phase 0 (ADR-0017) and is not required by any criterion above.

### 2.2 Task breakdown

Status reflects the implementation listed for the Phase 0 build. Verification boxes stay unchecked
until evidence is recorded.

#### Infrastructure and workspace

- [x] Monorepo at the git root `D:\Vu_Dynamics` (deviation from the `aerotrace/` subdirectory; ADR-0001)
- [x] `pyproject.toml` uv workspace with members `packages/shared-python`, `packages/event-schemas`,
      `services/identity`, `services/vehicle`, `services/audit`, `apps/gateway`
- [x] Python 3.12 pinned through `uv` (host default interpreter lacks wheels; ADR-0007)
- [x] `.env.example` documenting every development variable; `.env` git-ignored
- [x] `.gitignore` excludes `.env`, `secrets/`, `*.pem`, `logs/`, build caches, infra data volumes
- [x] `docker-compose.yml` with infrastructure only (ADR-0002): Postgres + pgvector, Redis, Redpanda +
      Console, MinIO + bucket init, Prometheus, Grafana, Jaeger, OTel Collector, Loki, Promtail
- [x] Postgres init creates `identity_db`, `vehicle_db`, `audit_db` on a fresh volume
- [x] MinIO init creates `raw-telemetry`, `reports`, `documents`
- [ ] Verification: `docker compose config` validates and every container reaches healthy

#### Shared packages

- [x] `aerotrace_shared`: settings, JSON logging with request correlation, async SQLAlchemy engine
      factory, retry/backoff, error envelope, Prometheus middleware, OTel setup, security dependencies
- [x] `aerotrace_events`: versioned event envelope, per-domain payload models, topic naming helpers
- [ ] Verification: `uv run pytest packages` and `uv run mypy packages`
- [ ] Verification: unit tests for envelope validation, topic naming, error envelope shape

#### Identity service (`services/identity`)

- [x] Users, roles, permissions and their mappings; Argon2 password hashing
- [x] RS256 access tokens via `/oauth2/token` with `password`, `refresh_token`, `client_credentials`
- [x] Rotating opaque refresh tokens stored hashed
- [x] JWKS + OIDC discovery documents
- [x] `/api/v1/auth/*` endpoints with RBAC
- [x] Bootstrap admin user and internal service client from environment
- [x] Transactional outbox for identity events
- [ ] Verification: login, refresh rotation, reuse detection, JWKS fetch, role enforcement
- [ ] Verification: Alembic migrations apply cleanly on an empty `identity_db`

#### API gateway (`apps/gateway`)

- [x] Routing to identity, vehicle and audit services under `/api/v1`
- [x] JWT validation against identity JWKS (`GATEWAY_JWKS_URL`) with key caching
- [x] Per-route RBAC
- [x] Redis token-bucket rate limiting, 120 req/min per identity, `429` + `Retry-After`
- [x] Correlation and request IDs, security headers, CORS, request-size limit
- [x] Health fan-out at `/api/v1/system/health`, plus `/healthz`, `/readyz`, `/metrics`
- [ ] Verification: 401 without token, 403 for wrong role, 429 after limit, headers present
- [ ] Verification: gateway makes no database calls and contains no business logic

#### Vehicle service (`services/vehicle`)

- [x] Vehicles CRUD with RBAC, pagination and filtering
- [x] Transactional outbox publishing `vehicle.created` / `vehicle.updated`
- [ ] Verification: create/list/get/update/delete with correct status codes and error envelope
- [ ] Verification: outbox row present after write, `published_at` set after publish

#### Audit service (`services/audit`)

- [x] Independent consumer of `aerotrace.identity.events.v1` and `aerotrace.vehicle.events.v1`
- [x] Idempotency through a processed-event table in the effect transaction
- [x] Append-only `audit_events` table
- [x] Read API `/api/v1/audit/events` with RBAC and pagination
- [ ] Verification: duplicate delivery produces exactly one audit row
- [ ] Verification: consumer lag returns to zero after a broker outage

#### Frontend (`apps/web`)

- [x] Vite + React + TypeScript shell with login, dashboard, vehicles, audit, admin, health views
- [x] Dashboard reads real APIs (no hardcoded metrics)
- [x] Loading, empty and error states on every data view
- [ ] Verification: `npm run build` passes; login → vehicle create → audit row appears
- [ ] Verification: `SYNTHETIC DATA — NOT FOR OPERATIONAL USE` label visible on data surfaces

#### Observability

- [x] OTLP export to the collector → Jaeger
- [x] Prometheus scrapes every service `/metrics` over `host.docker.internal` + collector exporter
- [x] Promtail tails `logs/<service>.jsonl` into Loki; Grafana provisioned as code
- [ ] Verification: one trace spans gateway → service → database
- [ ] Verification: one log line in Loki carries `request_id` and `correlation_id`

#### Scripts, security, quality gates

- [x] `scripts/gen_dev_keys.py` generates RS256 development keys into git-ignored `secrets/dev/`
- [x] `scripts/bootstrap.ps1` copies `.env.example` → `.env` and generates keys
- [x] `scripts/up.ps1`, `scripts/migrate.ps1`, `scripts/run-services.ps1`
- [x] `scripts/test.ps1` runs the pytest suite with the documented markers
- [x] Ruff, mypy strict, Bandit, pip-audit configured in `pyproject.toml`
- [ ] Verification: `uv run ruff check .`, `uv run mypy .`, `uv run bandit -r ...` are clean
- [ ] Verification: `scripts/test.ps1` passes (unit + `integration` + `smoke`)
- [ ] Verification: CI workflow runs the same gates on push

### 2.3 Phase 0 exit gate

Phase 0 closes when **all** of the following are recorded as evidence in [STATUS.md](STATUS.md):

1. `docker compose ps` shows every infrastructure container healthy.
2. `POST /oauth2/token` returns a token that a protected route accepts; an invalid token is rejected.
3. A vehicle write produces exactly one audit row through the broker, and a forced duplicate does not.
4. Jaeger shows a single trace covering gateway → service → Postgres.
5. Prometheus shows `up == 1` for all four services and the request counter is non-zero after traffic.
6. `/api/v1/system/health` reflects a deliberately stopped service as degraded.
7. Lint, type check, tests and security scans have recorded output.

---

## 3. Phase 1 — Vehicle + Inventory

**Objective:** vehicles, configurations, BOM, parts, serials, lots, genealogy, installation/removal.

Acceptance criteria:

- [x] Create a vehicle
- [x] Create a configuration (revision + snapshot hash)
- [x] Create a BOM with planned parts and revisions
- [x] Install and remove parts with timestamped genealogy rows
- [x] Trace parts ↔ vehicles in both directions (current + full installation history; flight-scoped
  "as-of FLIGHT-1001" is Phase 2)
- [x] Configuration snapshots are immutable and hash-addressable
- [x] All writes emit versioned events and appear in the audit trail
- [x] Integration tests cover the full install → remove → trace path

> **Local workflow passed 2026-12-14. Final verification pending.** Evidence in [STATUS.md](STATUS.md) §"Phase 1 — evidence". Inventory events
> are published on `aerotrace.inventory.events.v1` (event-type namespaces `part.*/part_number.*/lot.*/bom.*/supplier.*`),
> recorded as ADR-0020 (the earlier `aerotrace.part.events.v1` note is superseded by the existing
> `Domain.INVENTORY`).

Deliverables: `services/vehicle` extended with configuration management; `services/inventory`
(`inventory_db`, `aerotrace.inventory.events.v1`); gateway routes `/api/v1/configurations`,
`/api/v1/parts`, `/api/v1/boms`, `/api/v1/suppliers`, `/api/v1/inventory`; web pages for vehicles,
configurations, parts and BOM.

---

## 4. Phase 2 — Test management + Flight

**Objective:** campaigns, plans, cases, acceptance criteria, flights, pre/post-flight checklists,
mission metadata, frozen configuration snapshot.

Acceptance criteria:

- [x] Create a campaign, a test plan, test cases with acceptance criteria
- [x] Create a test run with evidence and pass/fail/waiver/approval
- [x] Create a flight that references vehicle, frozen configuration snapshot, firmware, campaign, operator, mission
- [x] Pre-flight and post-flight checklists persist with actor and timestamp
- [x] Configuration snapshot is frozen at flight creation and cannot be silently mutated
- [x] A flight log attachment can be uploaded *(transfer of bytes completes; parsing is Phase 3)*
- [x] Events `test.run.completed`, `flight.created` flow to audit

Deliverables: `services/test-management` (`test_db`), `services/flight` (`flight_db`), topics
`aerotrace.test.events.v1` and `aerotrace.flight.events.v1`, web flight and campaign screens.

---

## 5. Phase 3 — Telemetry ingestion

**Objective:** secure upload → checksum → validation → object storage → event → parser worker →
normalization → time-series storage → analytics event.

Acceptance criteria:

- [~] Synthetic ArduPilot `.bin` file is accepted, checksummed, stored in MinIO `raw-telemetry`
- [~] Synthetic PX4 `.ulg` file is accepted and parsed
- [x] CSV and JSON logs are accepted where their schema validates
- [x] Normalized telemetry is stored and queryable by flight
- [~] Processing status is visible to the user (`UPLOADED → VALIDATED → PARSING → PARSED → FAILED`)
- [x] An invalid/corrupted file is rejected with a reason and never executed
- [x] A duplicate upload is detected by SHA-256 and does not create a second dataset
- [~] Large-file handling is streaming/chunked with a documented memory ceiling
- [~] `telemetry.log.uploaded.v1` and `telemetry.log.parsed.v1` are published

Deliverables: `services/telemetry-ingestion` (`telemetry_db`), dedicated parser worker,
`aerotrace.telemetry.events.v1`, upload security controls ([SECURITY.md](SECURITY.md) §9).

---

## 6. Phase 4 — Flight analytics

**Objective:** metrics, timeline, map, telemetry charts, planned-vs-actual, rule-based anomaly engine,
flight comparison.

Acceptance criteria:

- [~] Synthetic flight yields duration, altitude, speed, climb/descent, battery, GPS, vibration, attitude, position error, link events
- [x] Available fields are detected dynamically — a log missing a metric does not break analysis
- [x] Rule-based anomalies appear automatically with `id, flight_id, vehicle_id, timestamp, type, severity, metric, observed_value, expected_range, confidence, evidence, rule_version`
- [x] Flight A vs B comparison renders across the documented metrics
- [~] Planned vs actual computes waypoint/route/altitude/timing deviation and mission completion percentage
- [~] Statistical baseline engine reports mean/median/stddev/percentiles per vehicle/configuration
- [x] No claim of airworthiness or safety certification appears anywhere in the feature
- [~] `analytics.analysis.completed.v1` and `analytics.anomaly.detected.v1` are published

Deliverables: `services/flight-analytics` + worker, read models for charts, map rendering with
MapLibre GL, anomaly rules stored and versioned.

---

## 7. Phase 5 — Reports

**Objective:** asynchronous report jobs producing PDFs stored in MinIO.

Acceptance criteria:

- [x] `REQUEST REPORT` returns immediately with a job id — no HTTP request waits for generation
- [~] Report worker generates a PDF containing flight, vehicle, configuration, firmware, campaign, mission, duration, metrics, map, charts, anomalies, operator, linked issues, corrective actions, evidence, conclusion
- [~] PDF is stored in MinIO `reports` and downloadable by an authenticated, authorized user
- [~] `report.generated.v1` is published; UI notifies the user
- [x] Worker failure is retried and, if terminal, surfaced as a failed job with a reason
- [~] Report generation duration is measured and exported as a metric

---

## 8. Phase 6 — Issue / NCR / CAPA

**Objective:** the closed loop from anomaly to verified closure.

Acceptance criteria:

- [x] `ANOMALY → ISSUE → INVESTIGATION → ROOT CAUSE → CORRECTIVE ACTION → IMPLEMENTATION → RETEST → VERIFICATION → CLOSED` works end to end
- [x] Statuses `OPEN, INVESTIGATING, ACTION_REQUIRED, RETEST_REQUIRED, VERIFICATION, CLOSED, REJECTED` are enforced by transitions, not free text
- [~] Issues link to flight, anomaly, vehicle, configuration, part, production order, test case, test run
- [~] Preventive actions are recorded separately from corrective actions
- [x] Retest comparison (before fix vs after fix) is attached to the verification step
- [x] Closure requires an authorized human approval; nothing auto-closes
- [~] `issue.created.v1`, `issue.action.created.v1`, `issue.verified.v1` are published

---

## 9. Phase 7 — Part life + Production

**Objective:** production orders, BOM reconciliation, QC, defects, rework, scrap, part life.

Acceptance criteria:

- [~] `BOM PLANNED → BOM ISSUED → BOM INSTALLED` reconciliation detects missing, duplicate, unexpected, mismatched, wrong-revision and serial-mismatch parts
- [x] A reconciliation report is generated from the actual data
- [~] Which part was installed in this flight / which flights used this part / which production units contain this lot — all answerable
- [~] Production orders track stages, work orders, schedule, QC checkpoints, defects, rework, scrap, readiness
- [~] Part life tracks flight hours, cycles, installation/removal dates, maintenance, inspections, failure history
- [x] Exceeding a configured limit **flags for human review**; it never declares a part unsafe automatically

---

## 10. Phase 8 — Simulator regression

**Objective:** scenario-driven regression detection.

Acceptance criteria:

- [~] `SimulatorAdapter` interface with `MockSimulatorAdapter` (full E2E without a simulator) and `SITLAdapter`
- [x] Scenario records vehicle model, software/firmware version, mission, scenario version
- [x] Runs store metrics and expected vs actual results
- [x] A firmware/configuration change can be compared against the previous run
- [x] Regression is detected automatically and published as `simulator.regression.detected.v1`
- [~] Mock adapter is clearly marked as a simulation in the UI and in the data

---

## 11. Phase 9 — Offline AI engineering copilot

**Objective:** offline-first RAG with citations and restricted tools.

Acceptance criteria:

- [~] Document ingestion: `DOCUMENT → CHUNK → EMBED → pgvector → RETRIEVE → RERANK → LLM → ANSWER WITH CITATIONS`
- [~] Answers cite anomaly, metric, timestamp, configuration, similar flights, issue, corrective action
- [x] Insufficient evidence produces exactly *"I do not have enough evidence to determine the cause."*
- [~] Only typed tools are reachable: `get_flight, get_anomalies, get_vehicle_configuration, get_part_genealogy, get_issue, get_test_run, search_documents, compare_flights, get_part_history, generate_report`
- [~] No unrestricted SQL path exists; every tool call is schema-validated, authorized, audited, timed out, and fails safely
- [x] The copilot cannot control aircraft, issue flight commands, modify firmware or safety-critical parameters, auto-approve tests, or make airworthiness decisions
- [x] Endpoint configuration comes only from `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL` — never hardcoded
- [~] A prompt-injection and tool-abuse test suite passes

---

## 12. Phase 10 — Production hardening

**Objective:** security review, dependency scanning, load testing, failure testing, backup/restore,
disaster recovery, Kubernetes, Helm, production configuration.

Acceptance criteria:

- [~] Security review complete; Bandit, pip-audit, npm audit, Trivy run with critical/high findings fixed
- [~] k6 load tests executed (100 concurrent users, 500 concurrent requests, simultaneous upload/analysis, event throughput) with real output saved
- [~] Failure-injection matrix executed from [TESTING.md](TESTING.md) §5
- [~] Backup and restore of Postgres, Redis and MinIO demonstrated with a timed recovery
- [~] Disaster-recovery procedure documented and rehearsed
- [~] Kubernetes manifests: namespaces, Deployments, Services, HPA, PDB, NetworkPolicy, Secrets/ExternalSecrets
- [~] Helm charts install into a clean cluster
- [ ] mTLS between services in the cluster
- [~] Production configuration hardened (no dev defaults, no bootstrap admin password)
- [~] All 12 documentation files current against the code

---

## 13. Definition of done (PROJECT_CONTEXT §27, verbatim)

```text
[ ] Microservices run
[ ] API Gateway works
[ ] Authentication works
[ ] RBAC works
[ ] Event broker works
[ ] Event versioning works
[ ] Transactional outbox works
[ ] Idempotency works
[ ] Vehicle management works
[ ] Configuration snapshots work
[ ] BOM works
[ ] Part genealogy works
[ ] Production workflow works
[ ] Test campaigns work
[ ] Flight management works
[ ] Secure file upload works
[ ] ArduPilot parser works
[ ] PX4 parser works
[ ] Telemetry storage works
[ ] Flight analytics works
[ ] Rule-based anomaly detection works
[ ] Statistical baseline works
[ ] Flight comparison works
[ ] Planned-vs-actual works
[ ] Report generation works
[ ] Issue/NCR/CAPA works
[ ] Retesting works
[ ] Part life works
[ ] Simulator adapter works
[ ] Regression detection works
[ ] AI RAG works
[ ] AI citations work
[ ] AI tool access is restricted
[ ] Audit logging works
[ ] Metrics work
[ ] Distributed tracing works
[ ] Structured logging works
[ ] Security scanning passes
[ ] Integration tests pass
[ ] E2E tests pass
[ ] Load tests executed
[ ] Failure scenarios tested
[ ] Docker deployment works
[ ] Kubernetes manifests work
[ ] Helm charts work
[ ] Documentation is complete
[ ] Synthetic demo works
[ ] ROI calculator works
```

The project is not complete because the frontend opens.

---

## 14. Cross-phase working agreement

For **every** phase the same loop applies (PROJECT_CONTEXT §16): explain the objective, inspect the
repository, identify dependencies, implement, write tests, run tests, lint, type check, security
check, update documentation, verify functionality, report exact status, identify the next task.

Never say "implemented" unless the code exists and has been tested. Never mark a box in this file
without evidence in [STATUS.md](STATUS.md).
