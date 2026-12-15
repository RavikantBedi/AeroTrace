# AeroTrace — Project Context (Authoritative Specification & Project Memory)

> **This file is the source of truth for the project.** It is the specification, the operating
> rules for AI coding agents, and the long-term memory of the repository. Update it only when the
> specification itself changes, and record *why* in `docs/DECISIONS.md`.
>
> **DATA BOUNDARY:** every byte of data in this repository is synthetic, generated, or public.
> Never add confidential, proprietary, classified, customer-sensitive, or operational data. Every
> user-facing surface that shows data must carry: **SYNTHETIC DATA — NOT FOR OPERATIONAL USE.**

**Project name:** AeroTrace — UAV Engineering, Test, Reliability & Production Digital Thread Platform
**Working directory / git root:** `D:\Vu_Dynamics`
**Document status:** Engineering pilot across Phases 0-10 (see `docs/STATUS.md`)

---

## 0. Roles this project is built by

Principal Software Architect · Senior Backend Engineer · Distributed Systems Engineer ·
DevSecOps Engineer · Data Engineer · AI Engineer · QA Engineer · Product Engineer.

The work is judged as a serious enterprise engineering platform, not as a demo script. It must be
suitable as a strong technical demonstration for an aerospace/UAV organization such as VU-Dynamics
— with synthetic data only.

### What this project is NOT

- not a chatbot project
- not a simple CRUD dashboard / college-level CRUD application
- not a toy AI project
- not a collection of disconnected modules

It is a **continuous engineering digital thread** where every step references the previous one.

---

## 1. Primary objective

Build a real, working, production-oriented, secure, scalable, distributed, microservices-based
platform that connects: UAV engineering, vehicle configuration, production, BOM and part
genealogy, flight testing, telemetry/log analysis, anomaly detection, test management, issue
management, NCR/CAPA, corrective actions, retesting, part-life tracking, simulator regression,
engineering reports and offline AI assistance — into one continuous engineering digital thread.

---

## 2. Business context and the central workflow

Target domain: aerospace/UAV engineering organization (production, configuration management, BOM,
part tracking, pre-flight checks, flight test, telemetry monitoring, log analysis, firmware and
configuration validation, test campaigns, anomaly detection, issue reproduction, corrective
actions, retesting, production quality, inventory traceability, part life, SITL/simulation, mission
validation, planned-vs-actual, engineering reporting).

The closed loop below is the primary differentiator:

```text
REQUIREMENT / TEST OBJECTIVE
  → VEHICLE CONFIGURATION
  → BOM / PART GENEALOGY
  → BUILD / QC
  → PRE-FLIGHT CHECK
  → TEST FLIGHT
  → TELEMETRY / LOG INGESTION
  → ANALYSIS
  → ANOMALY DETECTION
  → ISSUE / NCR
  → ROOT CAUSE
  → CORRECTIVE ACTION
  → RETEST
  → VERIFICATION
  → APPROVED CONFIGURATION
  → PRODUCTION
  → PART LIFE / MAINTENANCE
  → CONTINUOUS ENGINEERING FEEDBACK
```

---

## 3. Primary business value (targets, never fabricated claims)

Reduce manual flight-log analysis time · reduce test-report generation time · detect abnormal
flight behaviour earlier · reduce repeated test failures · improve root-cause investigation · track
exactly which configuration and parts were used on each flight · improve production traceability ·
reduce BOM/inventory mismatches · reduce rework · reduce avoidable physical test cycles · detect
software/configuration regressions through simulation · preserve engineering knowledge · provide
secure offline AI assistance · improve decisions using historical evidence · provide measurable ROI.

**Never claim a fixed profit/percentage improvement.** Ship an **ROI calculator** instead, with inputs:
engineer hourly cost, flights/month, manual analysis time, report generation time, retest cost,
rework cost, scrap cost, production delay cost, recurring failure count. It computes current cost,
estimated automated cost, potential savings (monthly/annual), and labels every result
**ESTIMATE — NOT ACTUAL COMPANY DATA**.

---

## 4. Mandatory architecture

Microservices, end to end:

- API gateway (public entry point, no business logic)
- independent backend services, each owning its business logic and its data
- event-driven, asynchronous backbone; message broker; distributed workers
- independent database/schema ownership; object storage
- centralized authentication (OAuth2/OIDC, JWT), RBAC, least privilege
- distributed tracing, centralized observability, metrics
- retries, exponential backoff, dead-letter queues, idempotent event processing
- health/readiness/liveness endpoints, graceful shutdown, horizontal scalability
- rate limiting, request-size limits, security controls, structured logging

**Anti-pattern (forbidden): a distributed monolith.** No synchronous chains such as
Flight → Vehicle → Inventory → Production → Telemetry → Analytics → Issue → Report for one
workflow. Cross-service propagation must go through the broker:

```text
Service → Event Broker → independent consumers
```

Synchronous REST/gRPC only when an immediate answer is genuinely required (e.g. authorization
check, health probe, reference lookup for a read path). Use gRPC only where justified.

---

## 5. Technology stack

| Layer | Choice |
|---|---|
| Frontend | React, TypeScript, Vite, React Router, TanStack Query, Tailwind CSS, shadcn/ui, React Hook Form, Zod, Plotly or Apache ECharts, MapLibre GL |
| Backend | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, httpx, asyncio |
| Data | PostgreSQL 16+ (pgvector; TimescaleDB where telemetry time-series justifies it), Redis |
| Messaging | Redpanda (Kafka-compatible) — topics, partitions, consumer groups, retries, DLQs, event versions, offsets |
| Object storage | MinIO / S3-compatible (flight logs, reports, documents, evidence, generated files) |
| Workers | dedicated event-driven workers per concern — never one giant worker |
| AI | offline-first: LM Studio / Ollama / vLLM; `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `EMBEDDING_BASE_URL`, `EMBEDDING_MODEL`; default dev endpoint `http://localhost:1234/v1` but **never hardcoded** |
| Observability | OpenTelemetry, Prometheus, Grafana, Loki, Jaeger or Tempo |
| Security | OIDC provider (Keycloak or standards-compliant), OAuth2/OIDC, JWT, RBAC, service identities, mTLS-ready |
| Containers | Docker, Docker Compose (dev), Kubernetes-ready, Helm |
| CI/CD | GitHub Actions, Ruff, mypy, pytest, Playwright, Bandit, pip-audit, npm audit, Trivy, k6 |

Telemetry layer must run on plain PostgreSQL first and support TimescaleDB later without redesign.

---

## 6. Services and responsibilities

### 6.1 API Gateway
Public entry point; routing; token validation; rate limiting; correlation IDs; request validation;
API versioning; CORS; security headers; request-size limits. **No business logic.**

### 6.2 Identity / Auth
Users, roles, permissions, authentication, sessions, OAuth2/OIDC, JWT issuance/validation, RBAC,
service identities. Roles: `ADMIN, ENGINEER, TEST_ENGINEER, PILOT, PRODUCTION, QUALITY, MANAGER,
ANALYST, VIEWER`. Least privilege.

### 6.3 Vehicle
UAV models, vehicle serial numbers, airframe revisions, configuration revisions, firmware versions,
autopilot configuration, payload configuration, configuration snapshots and hashes.
Must answer: *What exact configuration was this vehicle running during Flight F-1001?*

### 6.4 Inventory / Part Genealogy
Parts, part numbers, serials, lots, suppliers, inventory, BOM and BOM revisions, installed/removed
components, component life (cycles, operating hours), full traceability.
Must answer: *Which vehicles used PART-XYZ-001?* and *Which parts were installed on VEHICLE-001
during FLIGHT-1001?*

### 6.5 Production
Production orders, build stages, assembly, work orders, schedule, QC checkpoints, defects, rework,
scrap, readiness. `BOM PLANNED → BOM ISSUED → BOM INSTALLED`, with reconciliation of expected vs
issued vs installed parts and detection of missing / duplicate / unexpected / mismatched /
wrong-revision / serial-mismatch; generate reconciliation reports.

### 6.6 Test management
Campaigns, plans, cases, acceptance criteria, runs, evidence, pass/fail, waivers, approvals, history.

### 6.7 Flight
Flight sessions, metadata, pilot/operator, vehicle, mission, campaign, pre/post-flight checklists,
status. Every flight references vehicle, configuration snapshot, firmware, BOM/part snapshot,
campaign, operator, mission.

### 6.8 Telemetry ingestion (high-performance, distributed)
ArduPilot `.bin`, PX4 `.ulg`, CSV, JSON; pymavlink, pyulog, Polars, NumPy.
`UPLOAD → CHECKSUM → VALIDATION → OBJECT STORAGE → EVENT → PARSER WORKER → NORMALIZATION →
TIME-SERIES STORAGE → ANALYTICS EVENT`. Large-file support, chunking/streaming, memory limits,
async processing, duplicate detection, checksum validation, visible processing status. Never load
huge telemetry into RAM unnecessarily.

### 6.9 Flight analytics
Duration, max/avg altitude, max/avg speed, climb/descent rate, battery voltage/current/percentage,
GPS satellites/quality/HDOP/VDOP, vibration, roll/pitch/yaw, position error, waypoint deviation,
failsafe events, link events, motor/ESC metrics where available. **Dynamically detect available
fields**; never assume a log has every metric.

### 6.10 Anomaly detection engine (v1 rule-based; no ML first)
Configurable rules for battery (voltage sag, abnormal current, unexpected discharge), GPS
(satellite/HDOP degradation), vibration (sustained high), navigation (planned-vs-actual), attitude
(roll/pitch excursion), failsafe events, link degradation. Each anomaly carries: `id, flight_id,
vehicle_id, timestamp, type, severity, metric, observed_value, expected_range, confidence, evidence,
rule_version`. Severities `INFO|LOW|MEDIUM|HIGH|CRITICAL`. Never claim airworthiness/safety
certification.

### 6.11 Statistical baseline engine
After rules work: per vehicle/configuration mean, median, stddev, percentiles, moving averages;
detect deviation from historical performance (e.g. "battery sag X vs baseline Y, Z stddev"). Do not
call this AI.

### 6.12 Flight comparison
Flight A vs B across altitude, speed, battery, vibration, GPS, position, anomalies, mission
deviation, configuration. Also BEFORE FIX vs AFTER FIX to validate corrective actions.

### 6.13 Planned vs actual
Store planned mission and actual flight; compute waypoint/route/altitude/timing deviation and
mission completion percentage; visual comparison.

### 6.14 Report service (asynchronous)
`REQUEST REPORT → CREATE JOB → PUBLISH EVENT → REPORT WORKER → GENERATE PDF → STORE IN MINIO →
REPORT COMPLETED EVENT → NOTIFY USER`. No HTTP request waits for generation. Report content: flight
metadata, vehicle, configuration, firmware, campaign, mission, duration, key metrics, map, telemetry
charts, anomalies, severity, events, operator, linked issues, corrective actions, evidence,
conclusion.

### 6.15 Issue / NCR / CAPA
Issue, NCR, root cause, corrective action, preventive action, verification.
`ANOMALY → ISSUE → INVESTIGATION → ROOT CAUSE → CORRECTIVE ACTION → IMPLEMENTATION → RETEST →
VERIFICATION → CLOSED`. Statuses `OPEN, INVESTIGATING, ACTION_REQUIRED, RETEST_REQUIRED,
VERIFICATION, CLOSED, REJECTED`. Issues link to flight, anomaly, vehicle, configuration, part,
production order, test case, test run.

### 6.16 Part life management
Flight hours, cycles, installation/removal dates, maintenance, inspections, failure history.
Never automatically declare a part unsafe — flag for human review against configured limits.

### 6.17 Simulator regression
Scenarios, vehicle model, software/firmware version, mission, scenario version, runs, metrics,
expected vs actual results, run comparison and regression detection. `SimulatorAdapter` with
`MockSimulatorAdapter` (full E2E without a simulator) and `SITLAdapter`.

### 6.18 Offline AI engineering copilot
Offline-first; LM Studio/Ollama/vLLM; RAG over test reports, flight reports, issue reports, SOPs,
engineering documents, configuration documentation, approved manuals:
`DOCUMENT → CHUNK → EMBED → VECTOR STORE (pgvector) → RETRIEVE → RERANK → LLM → ANSWER WITH
CITATIONS`. Must cite evidence (anomaly, metric, timestamp, configuration, similar flights, issue,
corrective action). If evidence is insufficient it must say: *"I do not have enough evidence to
determine the cause."* It must never invent information and must never control aircraft, issue
flight commands, modify firmware or safety-critical parameters, auto-approve tests, or make
airworthiness decisions. Human approval always mandatory.

### 6.19 AI tool access
Controlled typed tools only: `get_flight, get_anomalies, get_vehicle_configuration,
get_part_genealogy, get_issue, get_test_run, search_documents, compare_flights, get_part_history,
generate_report`. No unrestricted SQL. Every tool call: schema, validation, authorization, audit,
timeout, safe failure.

### 6.20 Search
Centralized search over vehicles, flights, parts, issues, test cases, reports, documents.
PostgreSQL full-text search first; OpenSearch only on measured need.

### 6.21 Notification
In-app, email adapter, webhook adapter; e.g. high-severity anomaly, report ready, NCR assigned,
retest required, part inspection due, simulator regression.

### 6.22 Audit
Every important action creates an audit event: login/logout, file upload, configuration change,
part install/remove, flight creation, anomaly acknowledgement, issue create/update, report
generation, AI query, permission change, approval, deletion. Fields: `actor, action, resource,
resource_id, timestamp, IP, request_id, correlation_id, before_state, after_state`. Append-only for
normal users.

---

## 7. Event architecture

Versioned events, e.g. `flight.created, flight.log.uploaded, flight.log.validated,
flight.log.parsed, flight.analysis.completed, flight.anomaly.detected, report.requested,
report.generated, issue.created, issue.corrective_action.created, test.run.completed,
test.regression.detected, part.installed, part.removed, part.life.updated,
production.order.created, production.qc.failed, ai.analysis.requested`.

Envelope (every event): `event_id, event_type, event_version, timestamp, producer, correlation_id,
causation_id, payload`.

Implement event versioning, idempotency, retries, DLQs. Duplicate events must not duplicate
business effects. Topic convention in this repo: `aerotrace.<domain>.events.v<major>` with a
matching `<topic>.dlq`; SQL tables use `<domain>_events` naming in each service's own database.

**Transactional outbox** (mandatory, Phase 0 onwards): business row + event row are written in one
database transaction; an outbox publisher polls `FOR UPDATE SKIP LOCKED`, publishes, marks
published. Consumers deduplicate via a processed-event table in the same transaction as the effect.

---

## 8. Distributed-system requirements

Correlation IDs, request IDs, idempotency keys, retries with exponential backoff, DLQs, timeouts,
circuit breakers where appropriate, graceful degradation, health/readiness/liveness endpoints,
distributed tracing, metrics, structured logging, backpressure, consumer-lag monitoring,
horizontal scaling, stateless APIs, database connection pooling. Never infinite retry loops.

---

## 9. Data architecture

Each service owns its data. No random cross-service SQL. Cross-service access only through APIs,
events, replicated read models or controlled projections. Development may use one PostgreSQL
cluster with separate logical databases (`identity_db, vehicle_db, inventory_db, production_db,
test_db, flight_db, telemetry_db, issue_db, report_db, ai_db, audit_db`). Production must support
independent scaling.

Consistency: no distributed transactions. Eventually consistent, transactional outbox, idempotent
consumers, compensating actions.

Every table: `id (UUID), created_at, updated_at`; where applicable `created_by, updated_by,
version`. Intentional indexes. Foreign keys within service boundaries. No unbounded tables without a
scaling strategy; partition high-volume telemetry when necessary.

---

## 10. Security, zero trust, files

Security is first-class: OAuth2/OIDC, JWT, RBAC, least privilege, secure auth, refresh-token
rotation, CSRF protection where applicable, CORS restrictions, CSP, HSTS, secure cookies, input and
output validation, SQLi/XSS/SSRF protection, rate limiting, request-size limits, secrets outside
source code, encrypted transport, encryption-at-rest-ready design, audit logging, security event
logging. No secrets in Git: commit `.env.example`, never `.env`.

Zero-trust service communication: service identity, authenticated service requests, short-lived
credentials, mTLS-ready design. Never assume "internal network = trusted".

Uploaded files are untrusted: max size, extension allow-list, MIME + magic-byte validation,
checksum (SHA-256), quarantine, malware-scanning interface, parser isolation, processing timeout,
memory limits, decompression limits, path-traversal protection. Never execute uploads. Detect
duplicate uploads by checksum.

---

## 11. Performance and caching

Optimize large telemetry files, concurrent users, parallel flight processing, high event throughput,
low API latency. Use async I/O, pooling, caching, batch inserts/bulk operations, Polars, streaming,
partitioning, intentional indexes. Do not optimize blindly: create real benchmarks (100 MB, 500 MB,
1 GB synthetic logs; concurrent uploads/analysis; event throughput; API latency). Never fabricate
performance numbers.

Redis caches: vehicle metadata, configuration, dashboard aggregates, safe permission data,
expensive analytics. Every cache has a TTL and an invalidation strategy. Cache is never the source
of truth.

---

## 12. Frontend

Professional enterprise UI. Navigation: Dashboard, Vehicles, Flights, Flight Analysis, Test
Campaigns, Production, Inventory, Parts, Issues / NCR, Simulator, Reports, Documents, AI Copilot,
Audit, Administration.

Dashboard: flights, active vehicles, open issues, high-severity anomalies, pending retests,
production orders, inspections due, simulation regressions.
Flight page: metadata, map, telemetry, timeline, anomalies, configuration, parts, test case, issue
links, report.
Mandatory: loading, empty and error states; pagination, filtering, sorting, search. Functionality
beats flashiness.

---

## 13. Observability and logging

Every request carries `request_id, trace_id, span_id, correlation_id`. Prometheus metrics: API
latency, request count, error rate, Kafka consumer lag, event processing time, flight parsing
duration, analysis duration, report generation duration, queue depth, DB connections, cache hit
rate, AI latency and token usage where available. Grafana dashboards maintained as code.

JSON structured logs with: `timestamp, service, level, message, request_id, trace_id,
correlation_id, user_id, event_type, duration_ms, error_code`. Never log passwords, JWTs, API keys,
secrets, or sensitive uploaded content.

---

## 14. Repository structure

```text
aerotrace/          (= git root D:\Vu_Dynamics; decision ADR-0001)
├── apps/web                      React/TS control-room UI
├── apps/gateway                  public API gateway
├── services/{identity,vehicle,inventory,production,test-management,flight,
│             telemetry-ingestion,flight-analytics,issue,report,simulator,
│             ai,search,notification,audit}
├── packages/{event-schemas,shared-python,shared-typescript,observability}
├── infrastructure/{docker,kubernetes,helm,prometheus,grafana,loki,tracing}
├── data/{synthetic,fixtures,sample-logs}
├── docs/{PROJECT_CONTEXT,ARCHITECTURE,ROADMAP,STATUS,DECISIONS,DATA_MODEL,
│         EVENT_CATALOG,API,SECURITY,TESTING,DEPLOYMENT,DEMO,ROI}.md
├── tests/{integration,contract,e2e,load}
├── scripts/
├── .github/
├── docker-compose.yml
├── Makefile
├── README.md
└── .env.example
```

Deviations require a strong architectural reason and an entry in `docs/DECISIONS.md`.

---

## 15. Persistent project context (mandatory for every AI session)

The repository — not the conversation — is the source of truth. At the start of **every** coding
session: read `docs/PROJECT_CONTEXT.md`, `docs/STATUS.md`, `docs/ROADMAP.md`,
`docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, then inspect `git status` and the relevant code.
Determine what already exists. Never recreate completed work, never restart unnecessarily, never
overwrite working functionality without a reason.

After every meaningful task update `docs/STATUS.md` and `docs/ROADMAP.md`; architectural decisions go
to `docs/DECISIONS.md`; architecture → `ARCHITECTURE.md`; API → `API.md`; schema → `DATA_MODEL.md`;
security → `SECURITY.md`. Documentation must stay synchronized with code. If docs and code
conflict: inspect recent code, inspect decisions, resolve, update docs. Never ask the user to repeat
documented requirements.

---

## 16. Development rules

Never build the whole platform at once. For every phase: (1) explain objective, (2) inspect repo,
(3) identify dependencies, (4) implement, (5) write tests, (6) run tests, (7) lint, (8) type checks,
(9) security checks, (10) update documentation, (11) verify functionality, (12) report exact status,
(13) identify next task. Never say "implemented" unless the code exists and has been tested.

### Phase 0 — Foundation (current)
Monorepo, Docker infrastructure, API gateway, identity/auth, PostgreSQL, Redis, Redpanda, MinIO,
OpenTelemetry, Prometheus, Grafana, basic React frontend, CI.
Acceptance: all infrastructure starts; authentication works; one sample service works; one event
flows through the broker; tracing works; metrics work; health checks work.
Do not continue to Phase 1 until Phase 0 actually works.

### Phase 1 — Vehicle + Inventory
Vehicles, configurations, BOM, parts, serials, lots, genealogy, installation/removal.
Acceptance: create vehicle, configuration, BOM; install/remove parts; trace parts ↔ vehicles;
configuration snapshots work.

### Phase 2 — Test + Flight
Campaigns, plans, cases, acceptance criteria, flights, pre/post-flight checklists, mission metadata,
configuration snapshot.
Acceptance: campaign, test, flight created; configuration snapshot frozen; flight log uploaded.

### Phase 3 — Telemetry ingestion
Secure upload, checksum, object storage, async parsing, ArduPilot parser, PX4 parser, normalized
telemetry, event pipeline. Acceptance: synthetic `.bin` and `.ulg` work; telemetry stored;
processing status visible; invalid file rejected; duplicate detected.

### Phase 4 — Flight analytics
Metrics, timeline, map, telemetry charts, planned-vs-actual, anomaly engine, flight comparison.
Acceptance: synthetic flight produces meaningful analysis; anomalies appear automatically; comparison
works.

### Phase 5 — Reports
Async report jobs, PDF, charts, evidence, anomalies, configuration, parts, test info.
Acceptance: report generated from flight, stored in MinIO, accessible to authenticated users.

### Phase 6 — Issue / NCR / CAPA
Issue, NCR, RCA, corrective and preventive action, retest, verification.
Acceptance: anomaly → issue → corrective action → retest → verification → closed works end-to-end.

### Phase 7 — Part life + Production
Production orders, BOM reconciliation, QC, defects, rework, scrap, part life.
Acceptance: which part was installed in this flight; which flights used this part; which production
units contain this part lot; production mismatches visible.

### Phase 8 — Simulator regression
Scenarios, simulator adapter, mock simulator, regression comparison, pass/fail.
Acceptance: a firmware/configuration change can be compared; regression detected automatically.

### Phase 9 — Offline AI copilot
Document ingestion, chunking, embeddings, pgvector, retrieval, citations, controlled tools, local
LLM. Acceptance: "Why did Flight X fail?" answered from actual system evidence with citations and
no hallucinated facts.

### Phase 10 — Production hardening
Security review, dependency scanning, load testing, failure testing, backup/restore, disaster
recovery, Kubernetes, Helm, production configuration.

---

## 17. Testing, failure testing, load, security testing

Every service: unit tests, integration tests, API tests, contract tests where relevant. Critical
workflows: E2E. Minimum E2E: login → create vehicle → create configuration → add parts → create
campaign → create test → create flight → upload log → parse log → detect anomaly → generate report
→ create issue → create corrective action → retest → close issue → ask AI question.
**No fake tests that only assert HTTP 200.** Test actual behaviour.

Failure testing: Kafka down, DB down, Redis down, MinIO down, duplicate events, malformed events,
malformed telemetry, huge files, corrupted files, worker crashes, report-worker failure, AI
unavailable, network timeout. The system must recover gracefully.

Load testing with k6: 100 concurrent users, 500 concurrent requests, simultaneous uploads and
analyses, event throughput. Save real benchmark output; never fabricate results.

Security testing: Bandit, pip-audit, npm audit, Trivy, dependency scanning, API authorization tests,
IDOR tests, injection tests, file-upload security tests, rate-limit tests. Fix critical/high
findings before declaring production-ready.

---

## 18. Synthetic demo (primary demo)

Vehicle `DEMO-UAV-001`; parts `BATT-001`, `MOTOR-001`, `FC-001`; flight `FLIGHT-2026-001`.
Synthetic scenario: battery voltage sag, vibration spike, temporary GPS degradation, mission
deviation. Flow: ingest flight → analyze telemetry → detect anomalies → display → generate report →
create issue → link to configuration → trace affected part → identify similar flights → corrective
action → retest → compare before/after → show improved result → close issue.

---

## 19. Management and ROI dashboards

KPIs: average flight analysis time, average report generation time, open high-severity issues,
repeat failure rate, test pass rate, NCR closure time, production rework rate, inventory mismatch
count, part inspection due, simulation regression count. Synthetic data only, clearly labelled;
never fabricate real company data. ROI dashboard per section 3, always labelled **ESTIMATE — NOT
ACTUAL COMPANY DATA**.

---

## 20. API design

Versioned APIs: `/api/v1/vehicles, /configurations, /parts, /boms, /production, /test-campaigns,
/flights, /telemetry, /anomalies, /issues, /reports, /simulator, /documents, /ai, /audit`.
OpenAPI documented. Internal microservice APIs are not exposed directly to public clients — the
gateway exposes them under `/api/v1`. Error envelope:
`{"error":{"code","message","request_id"}}`.

---

## 21. Code quality

Backend: type hints, Pydantic models, clean service layer, repository/data access where useful,
dependency injection, structured logging, explicit exception handling.
Frontend: typed API clients, reusable components, form validation, loading/error/empty states.
Avoid 2000-line files, duplicated logic, hardcoded credentials, hardcoded production data.

---

## 22. No fake implementation

Forbidden: fake database results, fake API responses, hardcoded dashboard metrics, fake AI answers,
random telemetry presented as real, TODOs pretending to be complete, mock services in the production
path. Mocks are allowed only for tests, development, the synthetic demo and the simulator adapter,
and must be clearly marked.

---

## 23. Architectural complexity rule

Do not introduce technology just because it sounds enterprise-grade (Kubernetes, service mesh,
OpenSearch, Cassandra, Spark, distributed DB, complex workflow engines) without a real requirement.
The architecture must be capable of scaling while the implementation stays maintainable. Prefer
simple + correct + secure + observable + scalable over unnecessary complexity.

---

## 24. Defence / aerospace safety boundary

AeroTrace is an engineering analytics platform. It must NOT implement weapon targeting, autonomous
attack logic, weapon guidance, offensive military decision-making, aircraft control commands, or
autonomous lethal decisions. Focus: testing, reliability, manufacturing, quality, telemetry
analytics, simulation, maintenance, engineering documentation, engineering productivity.

---

## 25. Documentation requirements

README: purpose, architecture, service list, setup, environment variables, database, event
architecture, security, testing, deployment, demo, troubleshooting. Architecture docs use Mermaid
diagrams. Maintain all 13 files listed in section 14.

---

## 26. AI coding-agent behaviour

Before changing code: inspect, understand, plan, implement, test, verify, document. Before creating a
service/table/API/dependency, check whether it already exists. Avoid duplicate implementations, do
not rewrite working code unnecessarily, do not remove working functionality without justification.

### Reporting format

```text
DONE
IN PROGRESS
BLOCKED
NEXT
```

For every completed task: what changed, files changed, tests executed, test result, security checks,
known limitations, next step. No vague progress statements.

---

## 27. Final definition of done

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

## 28. Final engineering principle

The goal is not the largest possible system. The goal is a system where an aerospace engineering
organization can realistically say: *"This solves a real engineering workflow problem."*

Build as if it may eventually process thousands of vehicles, millions of telemetry records, large
engineering documents, concurrent users, distributed workloads and many flight logs — but implement
incrementally, measure real performance, test failure conditions, maintain security and
documentation. Never fabricate capabilities, business results, or production readiness.

**Inspect → Plan → Implement → Test → Verify → Document → Continue.**
