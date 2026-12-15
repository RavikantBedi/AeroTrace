# AeroTrace — Architecture

> For the current pilot see [engineering workflows and contracts](ENGINEERING.md#runtime-and-data) and [verified results](STATUS.md). The foundation notes below document earlier scope.

> Purpose: define the target architecture, the Phase 0 container topology, the synchronous/asynchronous
> boundaries, data ownership, and the failure and scaling behaviour of the AeroTrace platform.
>
> Authoritative specification: [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) (§4 architecture, §6 services,
> §7 event architecture, §8 distributed systems, §9 data, §13 observability).
> Related: [DECISIONS.md](DECISIONS.md) · [DATA_MODEL.md](DATA_MODEL.md) · [EVENT_CATALOG.md](EVENT_CATALOG.md)
> · [API.md](API.md) · [SECURITY.md](SECURITY.md) · [DEPLOYMENT.md](DEPLOYMENT.md) · [STATUS.md](STATUS.md)

**Document scope:** this describes what Phase 0 builds (four deployable application units, one
frontend, infrastructure-only Compose) plus the extension points that later phases plug into. Items
that do not exist yet are labelled *planned* and carry the roadmap phase that introduces them.

---

## 1. Architectural principles

1. **Each service owns its logic and its data.** No cross-service SQL, no shared tables. Cross-service
   reads go through the public API or through events / read models (PROJECT_CONTEXT §9).
2. **Asynchronous by default across domains.** A business workflow that spans domains propagates
   through Redpanda, never through a chain of HTTP calls (PROJECT_CONTEXT §4, "distributed monolith"
   anti-pattern).
3. **Synchronous only where an immediate answer is genuinely required** — token validation,
   authorization checks, health probes, and single-resource read paths in a service's own data.
4. **The gateway carries no business logic.** Routing, authentication, authorization, rate limiting,
   correlation, security headers, size limits, telemetry only.
5. **Every state change that matters is an event.** State change and event publication commit in the
   same database transaction via the transactional outbox; consumers are idempotent.
6. **Everything is traceable and observable by default.** Every request carries request and
   correlation identifiers; every service emits JSON logs, Prometheus metrics and OTLP traces.
7. **No fabricated capability.** The documentation in this repository describes only code that
   exists (see [STATUS.md](STATUS.md)) or is explicitly marked *planned*.

---

## 2. System context

AeroTrace is an internal engineering platform. Actors are role-holding employees; external systems
are infrastructure dependencies and, in later phases, a local LLM runtime and a simulator.

```mermaid
flowchart LR
    subgraph actors["Actors"]
        ADMIN["Administrator"]
        ENG["Engineer / Test Engineer"]
        PILOT["Pilot / Operator"]
        QA["Quality"]
        MGR["Manager / Analyst"]
    end

    subgraph platform["AeroTrace platform"]
        WEB["Web control room"]
        API["API gateway"]
        SVC["Domain services"]
        BUS["Event backbone"]
        STORE["Postgres / Redis / MinIO"]
        OBS["Observability stack"]
    end

    subgraph external["External systems"]
        LLM["Local LLM runtime - Phase 9"]
        SIM["Simulator / SITL - Phase 8"]
    end

    ADMIN --> WEB
    ENG --> WEB
    PILOT --> WEB
    QA --> WEB
    MGR --> WEB
    WEB --> API
    API --> SVC
    SVC --> BUS
    SVC --> STORE
    SVC --> OBS
    API --> OBS
    SVC -. "planned" .-> LLM
    SVC -. "planned" .-> SIM
```

**Trust boundary:** the web app and every external client are untrusted; the gateway is the only
public entry point. Application services listen only on the developer host loopback in Phase 0 and
must not be published directly to client networks (see [SECURITY.md](SECURITY.md) §6).

---

## 3. Container diagram — Phase 0

Four Python/ASGI application containers (run as host processes in Phase 0), one static frontend, and
infrastructure containers from `docker-compose.yml`.

```mermaid
flowchart TB
    subgraph client["Client"]
        WEB["apps/web<br/>React + TypeScript + Vite<br/>localhost:5173"]
    end

    subgraph edge["Edge"]
        GW["apps/gateway<br/>FastAPI gateway<br/>localhost:8000"]
    end

    subgraph services["Domain services"]
        IDN["services/identity<br/>localhost:8001"]
        VEH["services/vehicle<br/>localhost:8002"]
        INV["services/inventory<br/>localhost:8004"]
        AUD["services/audit<br/>localhost:8003"]
    end

    subgraph shared["Shared workspaces"]
        SHP["packages/shared-python<br/>aerotrace_shared"]
        SHS["packages/event-schemas<br/>aerotrace_events"]
    end

    subgraph infra["Infrastructure containers"]
        PG["Postgres 16 + pgvector<br/>identity_db / vehicle_db / inventory_db / audit_db"]
        REDIS["Redis 7"]
        RP["Redpanda<br/>Kafka API on 19092"]
        MINIO["MinIO<br/>9000 / 9001"]
        PROM["Prometheus<br/>9090"]
        GRAF["Grafana<br/>3000"]
        JAEG["Jaeger<br/>16686"]
        OTEL["OTel Collector<br/>4317 / 4318"]
        LOKI["Loki 3100<br/>Promtail"]
    end

    WEB -->|"HTTPS /api/v1"| GW
    GW -->|"JWKS + OIDC discovery"| IDN
    GW -->|"proxy /api/v1/auth, users, roles"| IDN
    GW -->|"proxy /api/v1/vehicles, configurations"| VEH
    GW -->|"proxy /api/v1/parts, boms, suppliers, inventory"| INV
    GW -->|"proxy /api/v1/audit"| AUD
    GW -->|"rate limit counters"| REDIS
    GW -->|"health fan-out"| IDN
    GW -->|"health fan-out"| VEH
    GW -->|"health fan-out"| AUD

    IDN --> PG
    VEH --> PG
    INV --> PG
    AUD --> PG
    IDN -->|"publish identity events"| RP
    VEH -->|"publish vehicle events"| RP
    INV -->|"publish inventory events"| RP
    RP -->|"consume domain events"| AUD
    IDN --> REDIS
    VEH --> MINIO

    GW --> OTEL
    IDN --> OTEL
    VEH --> OTEL
    INV --> OTEL
    AUD --> OTEL
    OTEL --> JAEG
    PROM -->|"scrape host.docker.internal:8000-8003/metrics"| GW
    PROM -->|"scrape"| IDN
    PROM -->|"scrape"| VEH
    PROM -->|"scrape"| AUD
    GRAF --> PROM
    LOKI --> GRAF
    GW -->|"JSON logs to logs/*.jsonl"| LOKI
    IDN -->|"JSON logs"| LOKI
    VEH -->|"JSON logs"| LOKI
    AUD -->|"JSON logs"| LOKI

    SHP -.->|"imported by"| GW
    SHP -.->|"imported by"| IDN
    SHP -.->|"imported by"| VEH
    SHP -.->|"imported by"| INV
    SHP -.->|"imported by"| AUD
    SHS -.->|"imported by"| IDN
    SHS -.->|"imported by"| VEH
    SHS -.->|"imported by"| INV
    SHS -.->|"imported by"| AUD
```

**Notes on the Phase 0 topology**

* Compose runs infrastructure only — the four application units run as host processes via
  `uv run uvicorn`. Rationale and consequences: ADR-0002 in [DECISIONS.md](DECISIONS.md).
* Prometheus reaches host-run services through `host.docker.internal`; the OTel Collector also
  exports a Prometheus scrape target so service metrics survive a host/firewall change. See ADR-0010.
* Logs are written as JSON lines to `logs/<service>.jsonl` on the host and tailed by Promtail into
  Loki. Containers do not receive application logs in Phase 0.
* `packages/event-schemas` is a shared *contract* package (Pydantic models), not a service. It has no
  runtime coupling beyond validation.

---

## 4. Service responsibilities (Phase 0)

| Unit | Directory | Responsibility | Owns data | Publishes | Consumes |
|---|---|---|---|---|---|
| API gateway | `apps/gateway` | Public entry point. JWT validation against identity JWKS, per-route RBAC, Redis token-bucket rate limiting, correlation/request IDs, security headers, CORS, request-size limit, health fan-out, `/metrics` | None (Redis rate-limit counters only) | None | None |
| Identity service | `services/identity` | Users, roles, permissions, Argon2 password hashing, RS256 JWT issuance, opaque rotating refresh tokens, OAuth2 grants, JWKS, OIDC discovery, RBAC, service clients, transactional outbox | `identity_db` | `aerotrace.identity.events.v1` | None |
| Vehicle service | `services/vehicle` | Vehicle registry CRUD; **Phase 1:** configuration revisions and immutable hashed snapshots; transactional outbox | `vehicle_db` | `aerotrace.vehicle.events.v1` | None |
| Inventory service | `services/inventory` | **Phase 1:** suppliers, part numbers, lots, serialized parts, BOM revisions/lines + validation/release, part install/remove genealogy; transactional outbox | `inventory_db` | `aerotrace.inventory.events.v1` | None |
| Audit service | `services/audit` | Independent asynchronous consumer; append-only audit trail; idempotent processing; read API | `audit_db` | `aerotrace.audit.events.v1` *(planned — audit is a sink in Phase 0)* | `aerotrace.identity.events.v1`, `aerotrace.vehicle.events.v1` |
| Shared runtime | `packages/shared-python` | Settings, JSON logging with request correlation, async SQLAlchemy engine factory, retry/backoff, error envelope, Prometheus middleware, OTel setup, security dependencies, outbox helper | — | — | — |
| Event contracts | `packages/event-schemas` | Versioned event envelope, per-domain payload models, topic naming and consumer-group helpers | — | — | — |
| Web shell | `apps/web` | Login, dashboard from real APIs, vehicles, audit, admin, health | Browser session only | — | — |

Planned services (roadmap phases in brackets, not implemented): production (7),
test-management (2), flight (2), telemetry-ingestion (3), flight-analytics (4), issue (6), report (5),
simulator (8), ai (9), search (10), notification (10). See [ROADMAP.md](ROADMAP.md).

### 4.1 Why identity is a service and not an embedded library

Token issuance/validation, refresh-token rotation and permission resolution are stateful and
security-sensitive. Identity is the only writer of `identity_db`; every other service is a
*consumer* of the public keys and of `user.*` events. The gateway treats identity as a remote JWKS
provider configured by `GATEWAY_JWKS_URL`, which makes the provider replaceable (ADR-0003).

---

## 5. Synchronous vs asynchronous boundaries

| Interaction | Mode | Justification |
|---|---|---|
| Browser → gateway → service | Sync HTTP | A caller needs the answer in the response |
| Resource CRUD inside one service and its own database | Sync, local | Single-owner data |
| Gateway token validation | Sync, cached JWKS | Authorization must be immediate; keys cached with TTL and refreshed on unknown `kid` |
| Gateway health fan-out | Sync, short timeout, concurrent | A health endpoint must report the current state |
| Identity → vehicle / audit / web (role changed, user created) | Async event | No immediate caller; multiple independent consumers |
| Vehicle → audit (vehicle created/updated) | Async event | Audit must never block a write |
| Any future cross-domain workflow (flight → telemetry → analytics → issue → report) | Async event | Explicitly forbidden as an HTTP chain (§4) |

### 5.1 The "no distributed monolith" rule

A single user action must not traverse a synchronous chain of services. The following is a defect,
not a design choice:

```text
FORBIDDEN
  Flight → Vehicle → Inventory → Production → Telemetry → Analytics → Issue → Report
              (all synchronous HTTP calls inside one request)
```

The permitted shape is:

```text
REQUIRED
  Client → Gateway → Flight service (persist + outbox row) → 200
  Redpanda → independent consumers (audit, telemetry, notification, ...)
```

Review rule for every new endpoint: *if implementing it requires calling two or more other domain
services synchronously, it must be redesigned as an event or a read model.* The only sanctioned
exception is a reference lookup for a read path that must render immediately (e.g. resolving a
vehicle display name), and even then the call is cached and failure-tolerant.

---

## 6. Event backbone

Redpanda provides the Kafka API (`KAFKA_BOOTSTRAP_SERVERS=localhost:19092` in development).
`aiokafka` is the client. Justification and consequences: ADR-0004.

### 6.1 Topic convention

`aerotrace.<domain>.events.v<major>` with a matching `<topic>.dlq`; ADR-0008 targets 3 partitions per topic in
development. The local broker auto-created one partition per active topic (see STATUS.md).
Events are keyed by the aggregate id so per-entity ordering is preserved (ADR-0008).

| Topic | Producer | Consumers (Phases 0 and 1) | Target partitions | DLQ |
|---|---|---|---|---|
| `aerotrace.identity.events.v1` | identity | audit | 3 | `aerotrace.identity.events.v1.dlq` |
| `aerotrace.vehicle.events.v1` | vehicle | audit | 3 | `aerotrace.vehicle.events.v1.dlq` |
| `aerotrace.inventory.events.v1` | inventory | audit | 3 | `aerotrace.inventory.events.v1.dlq` |
| `aerotrace.audit.events.v1` | audit *(planned)* | — | 3 | `aerotrace.audit.events.v1.dlq` |

Planned domains follow the same convention: `aerotrace.flight.events.v1`,
`aerotrace.telemetry.events.v1`, `aerotrace.analytics.events.v1`, `aerotrace.report.events.v1`,
`aerotrace.issue.events.v1`, `aerotrace.production.events.v1`,
`aerotrace.test.events.v1`, `aerotrace.simulator.events.v1`, `aerotrace.ai.events.v1`.

### 6.2 Envelope

Every message on every topic uses the same envelope (also documented in
[EVENT_CATALOG.md](EVENT_CATALOG.md) §2):

```json
{
  "event_id": "9f1c2f38-6a5a-4a3f-9a3a-1e0f4b6d7c21",
  "event_type": "vehicle.created",
  "event_version": 1,
  "timestamp": "2026-12-14T09:15:00.123456Z",
  "producer": "vehicle-service",
  "correlation_id": "c0a8012e-1b2c-4d5e-8f90-112233445566",
  "causation_id": "e7a9d0a2-58c1-4a2b-b7d1-6f0e9a1c3b44",
  "payload": {}
}
```

* `event_id` is the idempotency key for consumers.
* `correlation_id` is propagated from the originating HTTP request.
* `causation_id` is the `event_id` of the event that caused this one (or the request id for
  request-initiated events).
* The envelope is stable; payloads evolve with `event_version`.

### 6.3 Delivery guarantees

* Producer: at-least-once. An event may be re-published by the outbox publisher after a crash between
  broker ack and the `published_at` commit.
* Consumer: at-least-once delivery, effectively-once *effect*, achieved by a processed-event table
  written in the same transaction as the business effect (ADR-0006).
* Ordering: per aggregate key, not global. Consumers must not assume cross-key ordering.

---

## 7. Transactional outbox and idempotent consumption

### 7.1 Write path

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant GW as Gateway
    participant S as Vehicle service
    participant DB as vehicle_db
    participant P as Outbox publisher
    participant RP as Redpanda

    C->>GW: POST /api/v1/vehicles + Bearer JWT
    GW->>GW: Verify JWT, check role, rate limit
    GW->>S: Forward with x-request-id, x-correlation-id
    S->>S: Validate payload, resolve actor
    S->>DB: BEGIN
    S->>DB: INSERT vehicles row
    S->>DB: INSERT outbox_events row, event_type=vehicle.created.v1
    S->>DB: COMMIT
    S-->>GW: 201 Created + body
    GW-->>C: 201 Created
    Note over P,RP: Independent polling loop, FOR UPDATE SKIP LOCKED
    P->>DB: SELECT unpublished outbox rows FOR UPDATE SKIP LOCKED
    P->>RP: produce key=vehicle_id, value=envelope
    RP-->>P: ack + offset
    P->>DB: UPDATE outbox_events SET published_at = now()
```

The HTTP response never waits for the broker. If the broker is down, the write still succeeds; the
outbox row remains unpublished and is retried by the publisher with exponential backoff.

### 7.2 Outbox → broker → audit consumer (full path)

```mermaid
sequenceDiagram
    autonumber
    participant DB as vehicle_db
    participant P as Outbox publisher
    participant RP as Redpanda
    participant A as Audit consumer
    participant ADB as audit_db

    loop Every OUTBOX_POLL_INTERVAL until empty or batch full
        P->>DB: SELECT ... FOR UPDATE SKIP LOCKED LIMIT n
        DB-->>P: batch of unpublished rows
        P->>RP: produce to aerotrace.vehicle.events.v1
        RP-->>P: ack
        P->>DB: UPDATE outbox_events SET published_at
    end

    RP->>A: poll batch from aerotrace.vehicle.events.v1
    A->>A: Validate envelope, check event_version
    A->>ADB: BEGIN
    A->>ADB: INSERT processed_events(event_id) ON CONFLICT DO NOTHING
    alt event_id already present
        ADB-->>A: conflict, no row
        A->>ADB: ROLLBACK
        A->>RP: commit offset only
    else new event
        A->>ADB: INSERT audit_events row from envelope
        A->>ADB: COMMIT
        A->>RP: commit offset
    end

    alt processing raised a transient error
        A->>A: retry with exponential backoff
    else retries exhausted
        A->>RP: produce to aerotrace.vehicle.events.v1.dlq
        A->>RP: commit offset
    end

    Note over A,ADB: Offset commit happens only after the DB transaction commits,<br/>so a crash produces redelivery, which the processed_events table absorbs.
```

**Invariants**

1. Business row and outbox row are always in the same transaction.
2. `published_at IS NULL` is the only definition of "not yet published".
3. A consumer commits its broker offset only after the effect transaction commits.
4. Deduplication and effect share one transaction; there is no window where a duplicate effect is
   possible.
5. Malformed payloads are a permanent failure: validate against `aerotrace_events` models, route to
   the DLQ, and never retry forever (PROJECT_CONTEXT §8).

---

## 8. Authentication and authorized-write sequence

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant GW as Gateway
    participant ID as Identity service
    participant DB as identity_db
    participant V as Vehicle service

    B->>GW: POST /api/v1/auth/login, email + password
    GW->>ID: POST /oauth2/token, grant_type=password
    ID->>DB: SELECT user by email
    ID->>ID: Verify Argon2 hash
    alt invalid credentials
        ID->>DB: INSERT outbox identity.user.login_failed.v1
        ID-->>GW: 401 invalid_grant
        GW-->>B: 401 error envelope
    else valid
        ID->>DB: BEGIN
        ID->>DB: INSERT refresh_tokens row, hashed, rotated on use
        ID->>DB: INSERT outbox identity.user.login_succeeded.v1
        ID->>DB: COMMIT
        ID-->>GW: 200 access_token RS256 + refresh_token
        GW-->>B: 200 tokens
    end

    B->>GW: POST /api/v1/vehicles, Authorization Bearer access_token
    GW->>GW: Parse JWT, check exp and aud
    GW->>ID: GET /.well-known/jwks.json, cached by kid
    ID-->>GW: JWKS
    GW->>GW: Verify RS256 signature, extract roles
    alt role not permitted for route
        GW-->>B: 403 error envelope
    else permitted
        GW->>GW: Redis token bucket, 120 req/min per identity
        alt limit exceeded
            GW-->>B: 429 + Retry-After
        else allowed
            GW->>V: POST /api/v1/vehicles with actor headers + correlation ids
            V->>V: Re-verify claims, persist vehicle + outbox row
            V-->>GW: 201 Created
            GW-->>B: 201 Created with x-request-id, x-correlation-id
        end
    end
```

The gateway performs a **first** authorization check (coarse, per route); the service performs the
**authoritative** check on its own resources (fine-grained, ownership-aware). Both use the same role
and permission vocabulary. See [SECURITY.md](SECURITY.md) §3–§4.

---

## 9. Data ownership map

| Store | Owner | Contents | Access rule |
|---|---|---|---|
| `identity_db` (Postgres) | identity service | users, roles, permissions, role/permission mappings, refresh tokens, service clients, outbox, processed events | Only identity may connect. Others read users over the identity API or project `user.*` events |
| `vehicle_db` (Postgres) | vehicle service | vehicles, configuration revisions/snapshots, outbox, processed events | Only vehicle may connect |
| `inventory_db` (Postgres) | inventory service | suppliers, part numbers, lots, parts, BOM revisions/lines, installations, outbox | Only inventory may connect |
| `audit_db` (Postgres) | audit service | audit events, processed events | Only audit may connect; append-only for normal users |
| Redis DB 0 | identity / vehicle | cache and short-lived state | Namespaced by service prefix |
| Redis DB 1 | gateway | rate-limit bucket counters | Never used for business data |
| MinIO `raw-telemetry` | telemetry-ingestion (Phase 3) | original uploaded logs | Not written in Phase 0 |
| MinIO `reports` | report service (Phase 5) | generated PDFs | Not written in Phase 0 |
| MinIO `documents` | ai / documents (Phase 9) | engineering documents for RAG | Not written in Phase 0 |

Rules:

* One logical database per service in a single Postgres cluster (ADR-0005). No shared tables, no
  cross-service foreign keys, no cross-service SQL.
* Cross-service data arrives by API call or by event, never by `JOIN`.
* A future read model (dashboard aggregates, search index) is derived from events and is rebuildable.

---

## 10. Deployment topology (development)

| Component | Where | Port | Restart policy |
|---|---|---|---|
| Postgres 16 + pgvector | Compose | 5432 | unless-stopped |
| Redis 7 | Compose | 6379 | unless-stopped |
| Redpanda | Compose | 19092 (Kafka API), 9644 (admin) | unless-stopped |
| Redpanda Console | Compose | 8080 | unless-stopped |
| MinIO | Compose | 9000 (API), 9001 (console) | unless-stopped |
| Prometheus | Compose | 9090 | unless-stopped |
| Grafana | Compose | 3000 | unless-stopped |
| Jaeger | Compose | 16686 (UI), 4317 (OTLP) | unless-stopped |
| OTel Collector | Compose | 4317 (gRPC), 4318 (HTTP) | unless-stopped |
| Loki | Compose | 3100 | unless-stopped |
| Promtail | Compose | — | unless-stopped |
| Gateway | Host, `uv run uvicorn` | 8000 | manual / `scripts/run-services.ps1` |
| Identity | Host | 8001 | manual |
| Vehicle | Host | 8002 | manual |
| Inventory | Host | 8004 | manual |
| Audit | Host | 8003 | manual |
| Web | Host, Vite dev server | 5173 | manual |

Startup order is enforced by health dependencies: Postgres → logical databases created by the
Postgres init script → service migrations → services → UI. See [DEPLOYMENT.md](DEPLOYMENT.md) for the
runbook. Containerised images and Helm charts are Phase 10 (ADR-0002).

```mermaid
flowchart LR
    subgraph host["Developer host"]
        direction TB
        HGW["gateway :8000"]
        HID["identity :8001"]
        HVH["vehicle :8002"]
        HINV["inventory :8004"]
        HAU["audit :8003"]
        HWEB["web :5173"]
        HLOGS["logs/*.jsonl"]
    end

    subgraph docker["Docker Compose network"]
        direction TB
        DPG["postgres :5432"]
        DRD["redis :6379"]
        DRP["redpanda :19092"]
        DMIN["minio :9000"]
        DPROM["prometheus :9090"]
        DGRAF["grafana :3000"]
        DJAE["jaeger :16686"]
        DOTEL["otel-collector :4317"]
        DLOKI["loki :3100"]
        DPROMT["promtail"]
    end

    HGW --> DPG
    HID --> DPG
    HVH --> DPG
    HINV --> DPG
    HAU --> DPG
    HID --> DRP
    HVH --> DRP
    DRP --> HAU
    HID --> DRD
    HGW --> DRD
    DPROM -->|"host.docker.internal"| HGW
    DPROM -->|"host.docker.internal"| HID
    DPROM -->|"host.docker.internal"| HVH
    DPROM -->|"host.docker.internal"| HAU
    HGW --> DOTEL
    HID --> DOTEL
    HVH --> DOTEL
    HAU --> DOTEL
    DOTEL --> DJAE
    DPROMT --> HLOGS
    DPROMT --> DLOKI
    DLOKI --> DGRAF
    DPROM --> DGRAF
```

---

## 11. Security boundaries

| Boundary | Control |
|---|---|
| Untrusted client → gateway | TLS-ready, CORS allow-list (`CORS_ORIGINS`), request-size cap (`REQUEST_MAX_BYTES`), security headers (HSTS, CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy), rate limiting |
| Gateway → service | Bearer JWT re-validated; trusted actor and correlation headers; services bind to loopback in development and are not exposed publicly |
| Service → service (future) | Zero-trust target: service identity, short-lived credentials, mTLS-ready; never assume the internal network is trusted (§10 of the spec) |
| Service → database | Per-service credential and database; least privilege; secrets only in `.env` / `secrets/` |
| Browser → app | Access token held in memory and attached as a bearer header; refresh token handling is a Phase 0 dev flow, hardened in Phase 10 |
| Upload → platform (Phase 3) | Untrusted: size, extension allow-list, MIME + magic bytes, SHA-256 checksum, quarantine, scanner interface, no execution |

The safety boundary is architectural and not negotiable: AeroTrace has no code path that controls an
aircraft, sends flight commands, modifies firmware, or makes airworthiness decisions
(PROJECT_CONTEXT §24; [SECURITY.md](SECURITY.md) §12).

---

## 12. Failure and degradation behaviour

| Dependency failure | Observable effect | Mitigation implemented in Phase 0 | Recovery |
|---|---|---|---|
| Redpanda down | Writes succeed; events queue in outbox tables; audit lags | Outbox decouples HTTP path from broker; publisher retries with backoff; readiness reports broker state | Publisher drains backlog automatically |
| Postgres down | Service returns 503 error envelope; gateway health fan-out reports unhealthy | Connection pool with pre-ping; fail-fast on startup; `/readyz` false | Restart/reconnect; pool recovers |
| Redis down | Rate limiter cannot read counters | Gateway fails **closed** for authenticated write traffic (503) rather than allowing unlimited traffic; health marks degraded | Restart Redis; counters rebuild |
| Identity service down | Gateway cannot refresh JWKS | Cached JWKS keeps already-issued access tokens valid until expiry; new logins fail | Restart identity |
| Audit consumer down | Audit trail lags; broker retains offsets | Consumer group offsets resume on restart; DLQ for poison messages | Restart audit; verify lag returns to zero |
| Malformed event | Consumer would loop forever | Validation before effect; permanent failures to `<topic>.dlq`; lag monitored | Inspect DLQ, fix producer, replay deliberately |
| Duplicate event | Duplicate business effect | `processed_events` insert in the effect transaction | None needed |
| Gateway restart | Brief 502/503 for clients | Stateless; no in-flight state lost beyond the request | Kubernetes/proxy retry in Phase 10 |
| Disk full on evidence volume | Uploads/outbox writes fail | Startup pre-checks and explicit error envelopes | Operator action; volumes documented in DEPLOYMENT.md |

**Graceful shutdown:** every service traps `SIGTERM`/`SIGINT`, stops accepting new requests, drains
in-flight work, flushes the OTel exporter, closes the SQLAlchemy engine and the Kafka producer or
consumer. The outbox publisher finishes its current batch under `SKIP LOCKED` before exiting.

**No infinite retries anywhere:** a bounded retry policy with exponential backoff and jitter, then a
terminal failure (DLQ for events, error envelope for HTTP).

---

## 13. Scaling strategy

Design-level, not measured. No throughput or latency claims are made without benchmark evidence
(PROJECT_CONTEXT §11, §17).

| Layer | Scaling approach | Constraint to watch |
|---|---|---|
| Gateway | Horizontal, stateless. JWT verification is CPU-only; JWKS cached per instance | Redis token-bucket becomes a shared hot key; per-instance local cache with TTL |
| Stateless domain services | Horizontal behind the gateway; no sticky sessions | Own DB connection pool limits per replica |
| Outbox publisher | At most one active publisher per service instance is safe thanks to `FOR UPDATE SKIP LOCKED`, but multiple publishers increase throughput | Batch size and poll interval tune publish latency; avoid locking an entire table |
| Consumers | Scale by adding partitions, not consumers beyond partition count. One audit service instance in Phase 0 | Consumer lag per partition; rebalancing pauses |
| Postgres | Per-service database isolates blast radius; read replicas for read-heavy projections in later phases | Writes are single-primary; connection pool sizing |
| Redis | Single instance in development; later sentinel/cluster | Rate-limit correctness depends on atomic counters |
| Object storage | MinIO scales with disk; S3-compatible interface keeps migration open | Large uploads need multipart + streaming (Phase 3) |
| Telemetry data (Phase 4+) | Partition `telemetry_samples` by time; start on plain Postgres | Must not require a redesign to adopt TimescaleDB |
| Brokers | 3 partitions per topic in development; raise per topic on measured throughput | Rebalancing churn, key skew |

**Backpressure:** bounded queues, bounded outbox batches, bounded consumer poll sizes, request-size
limits and rate limits at the edge. A service under sustained load degrades with 429/503 rather than
unbounded memory growth.

---

## 14. Cross-cutting concerns

| Concern | Phase 0 implementation |
|---|---|
| Configuration | `aerotrace_shared.settings` (pydantic-settings) reading `.env`; no secrets in code; every variable documented in `.env.example` |
| Structured logging | JSON lines via `aerotrace_shared` logging, one line per request, with `timestamp, service, level, message, request_id, trace_id, correlation_id, user_id, duration_ms, error_code`; never logs passwords, tokens or keys |
| Correlation | `x-request-id` (generated if absent) and `x-correlation-id` (propagated from the client or generated); same values flow into the event envelope |
| Tracing | OTel auto-instrumentation for FastAPI, SQLAlchemy and `aiokafka`, exported over OTLP to the collector, viewed in Jaeger |
| Metrics | Prometheus middleware in `aerotrace_shared` exposes `/metrics` per service; request count, latency histogram, in-flight gauge, error count |
| Errors | Single error envelope `{"error":{"code","message","request_id"}}` produced by a shared exception handler |
| Health | `/healthz` (liveness), `/readyz` (dependencies), gateway `/api/v1/system/health` aggregated fan-out |
| Migrations | Alembic per service, run by `scripts/migrate.ps1`; migrations are owned by the service that owns the database |
| Testing hooks | `integration` and `smoke` pytest markers ([TESTING.md](TESTING.md)) |

---

## 15. Extension points for later phases

| Extension point | How later phases plug in | Phase |
|---|---|---|
| New domain service | New workspace member, own database, own `aerotrace.<domain>.events.v1` topic, routes registered in the gateway | 1–9 |
| New event type | Add a versioned payload model to `aerotrace_events`, add to [EVENT_CATALOG.md](EVENT_CATALOG.md), publish through the shared outbox | 1+ |
| Read models / dashboards | Consume events into a projection owned by the consuming service; never query another service's DB | 4+ |
| File ingestion | Telemetry-ingestion service writes to MinIO, publishes `telemetry.log.uploaded.v1` | 3 |
| Analytics | Stateless workers consuming telemetry events, writing own store, publishing analytics events | 4 |
| Reports | Request endpoint returns a job id; worker generates PDF to MinIO and publishes completion | 5 |
| AI copilot | ai service on pgvector; tool layer over public APIs only, every call authorized and audited | 9 |
| Kubernetes | Compose file maps 1:1 to Deployments/Services; configuration already environment-driven | 10 |

**Known architectural debt (Phase 0, deliberate):** no service-to-service authentication beyond
gateway-issued JWTs, no mTLS, single Redis instance, no read replicas, no object-lock/WORM audit
storage, no Kubernetes manifests. Each is recorded with a target phase in
[DECISIONS.md](DECISIONS.md) and [STATUS.md](STATUS.md).
