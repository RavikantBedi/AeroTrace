# AeroTrace — Decision Records

> Purpose: the architecture decision log (ADRs). Every deviation from the specification, and every
> load-bearing technology choice, is recorded here with its context and consequences.
>
> Authoritative specification: [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) §4, §5, §7, §9, §14.
> Related: [ARCHITECTURE.md](ARCHITECTURE.md) · [STATUS.md](STATUS.md) · [SECURITY.md](SECURITY.md)
> · [DATA_MODEL.md](DATA_MODEL.md) · [EVENT_CATALOG.md](EVENT_CATALOG.md)

**Conventions**

* ADRs are numbered `ADR-0001`, `ADR-0002`, … and are append-only. Superseded decisions keep their
  record and gain a `Superseded by` note; they are never deleted or rewritten to look right.
* `Status` is one of `Accepted`, `Proposed`, `Superseded`, `Deprecated`.
* Dates are ISO `YYYY-MM-DD`. All ADRs in this file carry the Phase 0 date **2026-12-14**.
* Requirement: any new deviation from `docs/PROJECT_CONTEXT.md` gets an ADR in the same change.

---

## Index

| ADR | Title | Status | Date |
|---|---|---|---|
| [ADR-0001](#adr-0001--monorepo-at-the-repository-root-instead-of-an-aerotrace-subdirectory) | Monorepo at the repository root instead of an `aerotrace/` subdirectory | Accepted | 2026-12-14 |
| [ADR-0002](#adr-0002--docker-compose-is-infrastructure-only-in-phases-09) | Docker Compose is infrastructure-only in Phases 0–9 | Accepted | 2026-12-14 |
| [ADR-0003](#adr-0003--identity-service-is-the-oidc-provider-in-phase-0-not-keycloak) | Identity service is the OIDC provider in Phase 0, not Keycloak | Accepted | 2026-12-14 |
| [ADR-0004](#adr-0004--redpanda-as-the-kafka-compatible-broker-with-the-aiokafka-client) | Redpanda as the Kafka-compatible broker with the `aiokafka` client | Accepted | 2026-12-14 |
| [ADR-0005](#adr-0005--one-postgres-cluster-with-one-logical-database-per-service) | One Postgres cluster with one logical database per service | Accepted | 2026-12-14 |
| [ADR-0006](#adr-0006--transactional-outbox-and-per-consumer-deduplication) | Transactional outbox and per-consumer deduplication | Accepted | 2026-12-14 |
| [ADR-0007](#adr-0007--python-312-pinned-through-uv) | Python 3.12 pinned through `uv` | Accepted | 2026-12-14 |
| [ADR-0008](#adr-0008--event-topic-naming-and-dlq-convention) | Event topic naming and DLQ convention | Accepted | 2026-12-14 |
| [ADR-0009](#adr-0009--token-strategy-rs256-access-jwt-plus-opaque-rotating-refresh-token) | Token strategy: RS256 access JWT plus opaque rotating refresh token | Accepted | 2026-12-14 |
| [ADR-0010](#adr-0010--observability-topology) | Observability topology | Accepted | 2026-12-14 |
| [ADR-0011](#adr-0011--pgvectorpgvectorpg16-image-from-the-start) | `pgvector/pgvector:pg16` image from the start | Accepted | 2026-12-14 |
| [ADR-0012](#adr-0012--audit-is-an-asynchronous-consumer-not-a-synchronous-write-through) | Audit is an asynchronous consumer, not a synchronous write-through | Accepted | 2026-12-14 |

---

## ADR-0001 — Monorepo at the repository root instead of an `aerotrace/` subdirectory

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Principal Architect, Backend Lead
* **Related:** [ARCHITECTURE.md](ARCHITECTURE.md) §3

### Context

`PROJECT_CONTEXT.md` §14 shows the repository structure rooted at `aerotrace/`, i.e.
`D:\Vu_Dynamics\aerotrace\...`. The working directory and git root are already `D:\Vu_Dynamics`, and
every path in the specification, the README, the scripts and the CI configuration is expressed
relative to the git root. Introducing an extra nesting level would place the uv workspace, Compose
file and scripts one level below the repository root for no functional reason, and would make every
documented path ambiguous (`docs/…` vs `aerotrace/docs/…`).

### Decision

Use the git root `D:\Vu_Dynamics` as the monorepo root. Layout: `apps/`, `services/`, `packages/`,
`infrastructure/`, `data/`, `docs/`, `tests/`, `scripts/`, `.github/`, plus `docker-compose.yml`,
`pyproject.toml`, `README.md`, `.env.example`. The `aerotrace/` directory in §14 is treated as
notation for "the repository root", not as a literal path component.

### Consequences

* Positive: all documented paths resolve from the repository root; `uv`, Compose and CI need no
  nesting configuration; `git` and IDE tooling operate on one tree.
* Positive: `uv.lock`, `.venv` and virtualenv resolution behave predictably at the workspace root.
* Negative: the documented structure in §14 differs by one level from the tree on disk; this ADR is
  the resolution, and [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) §14 carries the same annotation.
* Neutral: no runtime impact whatsoever.

---

## ADR-0002 — Docker Compose is infrastructure-only in Phases 0–9

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Principal Architect, DevSecOps
* **Related:** [ARCHITECTURE.md](ARCHITECTURE.md) §10, [DEPLOYMENT.md](DEPLOYMENT.md) §1–§9

### Context

Phase 0 needs a reproducible local environment for Postgres, Redis, Redpanda, MinIO and the
observability stack. Containerising the Python services at the same time would double the Phase 0
surface: Dockerfiles, multi-stage builds, image tagging, volume mounts for hot reload, log routing
from containers, host-networking decisions for `host.docker.internal`, and an image registry. The
specification requires containers and Kubernetes, but as a production-hardening concern
(Phase 10) and as a capability, not as a Phase 0 gate.

### Decision

In Phases 0–9, `docker-compose.yml` starts **infrastructure only**. Application services (gateway,
identity, vehicle, audit and every later service) run as host processes via
`uv run uvicorn <module>:app --port <port>`; the web app runs via `npm run dev`. Logs are written as
JSON lines to `logs/<service>.jsonl` on the host and scraped by Promtail. Container images, Helm
charts and Kubernetes manifests are delivered in Phase 10.

### Consequences

* Positive: fastest possible inner loop — `uvicorn --reload` and Vite HMR work without image rebuilds;
  one toolchain per concern; debugging is native.
* Positive: Compose stays small and understandable; infrastructure can be reset independently of code.
* Negative: "it works on my machine" is a real risk until container images exist; the host must have
  `uv`, Python 3.12 through `uv`, Node 20+, and Docker Desktop.
* Negative: the host/container boundary is visible in configuration —
  `host.docker.internal` for Prometheus scraping, Promtail reading a host path, OTLP to
  `localhost:4317` from host processes.
* Negative until Phase 10: no resource limits, no restart policy for services, no image scanning gate
  on application code (Trivy runs against infrastructure images only).
* Reversal: the Compose service definitions map 1:1 onto Deployments, and configuration is already
  environment-driven, so Phase 10 is additive rather than a rewrite.

---

## ADR-0003 — Identity service is the OIDC provider in Phase 0, not Keycloak

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Principal Architect, Security Lead
* **Related:** [SECURITY.md](SECURITY.md) §3, [API.md](API.md) §3, [ARCHITECTURE.md](ARCHITECTURE.md) §4.1

### Context

The specification allows "an OIDC provider (Keycloak **or** standards-compliant)" (§5) and names
identity/authentication as a first-class service (§6.2): users, roles, permissions, sessions, JWT,
RBAC, service identities. Running Keycloak would add an external identity product with its own
database, realm provisioning, admin console and upgrade path in Phase 0 — and would leave the
"identity service" as a thin wrapper, which conflicts with §6.2. The platform needs a real,
inspectable RBAC model with project-specific permissions and service clients, and it needs the
learning/demonstration value of implementing the token lifecycle.

### Decision

`services/identity` is the standards-compliant OIDC/OAuth2 provider for Phase 0 and the foreseeable
phases:

* RS256-signed access JWTs (15 min) with `sub`, `roles`, `permissions`, `jti`, `iss`, `aud`, `kid`;
* `/.well-known/jwks.json` and `/.well-known/openid-configuration`;
* `/oauth2/token` with `password`, `refresh_token` and `client_credentials` grants;
* users, roles, permissions, service clients and role/permission mappings in `identity_db`;
* Argon2 password hashing and opaque rotating refresh tokens.

The gateway validates tokens through the configured `GATEWAY_JWKS_URL` and derives issuers/audience
from environment, so the **provider is replaceable** (Keycloak, Entra ID, Auth0, an in-cluster
provider) without changing gateway logic — only configuration and a claims mapping.

### Consequences

* Positive: one implementation, fully understood and testable end to end; RBAC vocabulary matches the
  domain exactly; no external product to operate in development.
* Positive: replaceability is proven by the configuration boundary; swapping providers is a Phase 10+
  deployment decision, not a code rewrite.
* Negative: the provider is narrower than Keycloak in Phase 0 — no MFA, no social/enterprise
  federation, no admin console, no user self-service portal, no per-session management UI.
* Negative: token issuance and key management are now our code and therefore our security bugs;
  mitigated by standard-library JOSE usage, strict `cryptography` dependency, tests for algorithm
  confusion and claim validation, and rotation via `kid`.
* Risk accepted: an audited commercial OIDC provider is the recommended choice for a real regulated
  deployment; that decision is explicit in [SECURITY.md](SECURITY.md) §3.4.

---

## ADR-0004 — Redpanda as the Kafka-compatible broker with the `aiokafka` client

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Distributed Systems Lead, Principal Architect
* **Related:** [ARCHITECTURE.md](ARCHITECTURE.md) §6, [EVENT_CATALOG.md](EVENT_CATALOG.md)

### Context

The platform requires a durable, partitioned, replayable event backbone with consumer groups,
offsets, retries and dead-letter topics (§4, §7, §8). Kafka is the reference protocol for that shape.
Running Kafka itself means ZooKeeper/KRaft plus JVM tuning for a developer laptop; the specification
explicitly names Redpanda as the Kafka-compatible choice (§5).

### Decision

* Broker: **Redpanda** in Docker Compose, exposing the Kafka API on host port `19092` (plus the admin
  API internally) and Redpanda Console on `8080` for inspection.
* Client: **`aiokafka`** in all Python services — native `asyncio`, matching FastAPI and SQLAlchemy
  async usage; producer/consumer are created per process and closed on shutdown.
* Everything is written against the Kafka API only (topics, partitions, consumer groups, offsets,
  produce/consume). No Redpanda-specific API is used by application code, so a Kafka cluster is a
  configuration change, not a port.

### Consequences

* Positive: single binary, no JVM, fast startup, low laptop footprint; Kafka-compatible tooling works
  (Console, kcat, k6 Kafka output, Kafka client libraries).
* Positive: no vendor lock-in at the code level.
* Negative: Redpanda is not the operator's production experience necessarily; behaviour differences
  (e.g. exact rebalance timing, admin API) must be validated before a production cutover.
* Negative: `aiokafka` has a smaller ecosystem than `confluent-kafka`; acceptable because operations
  needed here are simple produce/consume/commit, and the async model matters more.
* Dev-only simplification: 3 partitions per topic and replication factor 1; production sizing is a
  Phase 10 concern.

---

## ADR-0005 — One Postgres cluster with one logical database per service

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Principal Architect, Data Engineer
* **Related:** [DATA_MODEL.md](DATA_MODEL.md) §1, [ARCHITECTURE.md](ARCHITECTURE.md) §9

### Context

The specification requires independent data ownership per service (§9) and explicitly allows one
development Postgres cluster with separate logical databases (`identity_db, vehicle_db, audit_db, …`)
while requiring production to support independent scaling. A database-per-service deployment with one
container per database is expensive on a developer machine and hides the ownership rules that matter
more than physical separation.

### Decision

One Postgres cluster (`pgvector/pgvector:pg16`) holds **one logical database per service**:
`identity_db`, `vehicle_db`, `audit_db` in Phase 0, and `inventory_db`, `production_db`, `test_db`,
`flight_db`, `telemetry_db`, `issue_db`, `report_db`, `ai_db` as later phases land. Hard rules:

* one credential and one connection string per service (`IDENTITY_DATABASE_URL`,
  `VEHICLE_DATABASE_URL`, `AUDIT_DATABASE_URL`, …);
* each service owns exactly one database and runs its own Alembic migration chain;
* **no shared tables, no cross-service foreign keys, no cross-service SQL** — ever;
* cross-service data flows only through APIs, events, or a read model owned by the consumer;
* production can split the cluster per service without a code change because every service is already
  connection-string isolated.

### Consequences

* Positive: one container to run and back up in development; clear ownership boundaries enforced by
  convention and review; migrations remain service-local.
* Positive: physical split later is a deployment change; the isolation discipline is already enforced
  at the code level.
* Negative: a single Postgres instance is a development single point of failure; a runaway query in
  one database can affect the others; resource limits are shared.
* Negative: isolation is a review rule, not a technical guarantee — nothing prevents a developer from
  connecting to another service's database. CI review and connection-string hygiene mitigate it.
* Negative: `pg_stat_activity`, connection pool sizing and backups must be reasoned about per database
  even though the cluster is shared.

---

## ADR-0006 — Transactional outbox and per-consumer deduplication

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Distributed Systems Lead, Backend Lead
* **Related:** [ARCHITECTURE.md](ARCHITECTURE.md) §7, [DATA_MODEL.md](DATA_MODEL.md) §7,
  [EVENT_CATALOG.md](EVENT_CATALOG.md) §7

### Context

Dual writes (database commit + broker publish) are not atomic. Publishing inside the HTTP request and
then committing the database loses events on partial failure; publishing after commit can publish a
state that never became durable. The specification mandates the transactional outbox from Phase 0
(§7) and forbids duplicate business effects (§7, §8). Consumers are at-least-once by construction.

### Decision

* **Outbox table per producing service** (`outbox_events`) with
  `id, aggregate_type, aggregate_id, event_type, event_version, payload, headers, created_at,
  published_at, attempts, last_error`.
* Business row and outbox row are written in **one** transaction. The HTTP response never waits for
  the broker.
* A **polling publisher** in each producing service: `SELECT … WHERE published_at IS NULL ORDER BY
  created_at FOR UPDATE SKIP LOCKED LIMIT n`, publish with the aggregate id as the message key,
  then set `published_at` and clear `attempts` on success. Bounded exponential backoff with jitter on
  failure; a record exceeding the retry budget is flagged with `last_error` for operator attention.
* **Consumer deduplication**: every consumer owns a `processed_events` table
  (`event_id UUID PRIMARY KEY, event_type, consumer, processed_at`). It inserts the row with
  `ON CONFLICT DO NOTHING` **in the same transaction as the business effect**, then commits the broker
  offset only afterwards. A duplicate delivery finds the row present, performs no effect, and commits
  the offset.
* Idempotency key is the envelope's immutable `event_id`.
* Permanent failures (schema validation, unknown `event_type`, unknown `event_version`) go to
  `<topic>.dlq`, not to infinite retry.

### Consequences

* Positive: no lost events on process crash; no duplicate business effects; no distributed
  transaction; effect ordering per aggregate is preserved because the key is the aggregate id.
* Positive: the publisher is stateless and restarts safely; `SKIP LOCKED` allows more than one
  publisher instance without double-sending most rows (and duplicates are harmless anyway).
* Negative: at-least-once publish means duplicate messages on the wire; every consumer **must**
  implement deduplication — this is a hard requirement, tested.
* Negative: polling introduces latency between commit and publication (bounded by
  `OUTBOX_POLL_INTERVAL`), and polling has a cost; acceptable at Phase 0 volume. Change-data-capture
  (Debezium) is the future optimization if measured latency requires it — explicitly not now (§23).
* Negative: the outbox table grows and must be pruned (retention of published rows) in Phase 10.
* Negative: `processed_events` grows without bound; retention policy is a Phase 10 item.

---

## ADR-0007 — Python 3.12 pinned through `uv`

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Backend Lead, DevSecOps
* **Related:** [DEPLOYMENT.md](DEPLOYMENT.md) §2, [TESTING.md](TESTING.md) §2

### Context

The host default Python interpreter does not have wheels for the required C-extension packages —
`asyncpg`, `argon2-cffi`/`cryptography`, `pydantic-core`, and later the telemetry stack
(`polars`, `numpy`, `pymavlink`, `pyulog`). Installing from source on the host is slow and fragile on
Windows. The specification targets Python 3.12+ (§5) and the code uses modern typing and
`asyncio` features.

### Decision

Pin **Python 3.12** and manage it through **`uv`**:

* `pyproject.toml` declares `requires-python = ">=3.12"`;
* `uv` provisions the interpreter (`uv python install 3.12`, `.python-version` at the root);
* `uv sync` creates the workspace virtualenv and installs all members from `uv.lock`;
* every documented command runs through `uv run …` (`uv run uvicorn`, `uv run pytest`, `uv run mypy`);
* CI uses the same `uv`-managed 3.12 interpreter as the developer machine.

### Consequences

* Positive: binary wheels are available for every dependency — fast, reproducible installs on Windows
  and Linux; one interpreter for development, CI and (later) images.
* Positive: `uv.lock` makes the workspace deterministic; no global site-packages contamination.
* Negative: contributors must use `uv run` rather than a personally activated virtualenv for documented
  commands; documented explicitly in [DEPLOYMENT.md](DEPLOYMENT.md).
* Negative: 3.13/3.14-specific syntax is unavailable; irrelevant for this codebase.
* Ongoing obligation: when the host default Python gains the required wheels, the pin is still kept
  deliberately for reproducibility — the pin is about determinism, not merely about wheels.

---

## ADR-0008 — Event topic naming and DLQ convention

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Distributed Systems Lead, Principal Architect
* **Related:** [EVENT_CATALOG.md](EVENT_CATALOG.md) §1, §4

### Context

The specification fixes the topic convention as `aerotrace.<domain>.events.v<major>` with a matching
`<topic>.dlq`, and names SQL tables `<domain>_events` (§7). Events need stable, self-describing names
that let consumers filter by domain without parsing payloads, and a version that can evolve without
breaking consumers.

### Decision

* Topic: `aerotrace.<domain>.events.v<major>` — example `aerotrace.vehicle.events.v1`.
* DLQ: exactly `<topic>.dlq` — example `aerotrace.vehicle.events.v1.dlq`.
* `event_type` is `"<aggregate>.<verb>"` or `"<aggregate>.<noun>.<verb>"`, always paired with
  `event_version` in the envelope: `vehicle.created` + `1`, `identity.user.login_failed` + `1`.
* Topic major version bumps only for a **breaking** envelope or payload change; additive optional
  fields do not bump it. A breaking change publishes both majors during a migration window and
  consumers migrate topic-by-topic.
* Message key = aggregate id (vehicle id, user id, …) so per-entity ordering is preserved by
  partition.
* Consumer groups: `aerotrace.<service>.<domain>.v<major>` — example `aerotrace.audit.vehicle.v1`.
* 3 partitions per topic in development; replication factor 1 (development only).
* Domain names: `identity, vehicle, inventory, production, test, flight, telemetry, analytics,
  report, issue, simulator, ai, audit`.
* SQL: outbox table `outbox_events` in each producer, `<domain>_events` target tables in each
  consumer (e.g. `audit_events`).

### Consequences

* Positive: domain routing without payload inspection; AKHQ/Redpanda Console browsing is legible;
  consumer groups are per-service and horizontally scalable by partition count.
* Positive: DLQ naming is mechanical, so runbooks and replay tooling can be generic.
* Negative: a major-version bump duplicates topics and requires dual-publish; avoided unless the
  change is genuinely breaking (documented in [EVENT_CATALOG.md](EVENT_CATALOG.md) §3).
* Negative: keyspace skew is possible if one aggregate is far hotter than others; monitor per-partition
  lag.
* Enforced by `aerotrace_events` naming helpers, so an ad-hoc topic string is a review defect.

---

## ADR-0009 — Token strategy: RS256 access JWT plus opaque rotating refresh token

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Security Lead, Backend Lead
* **Related:** [SECURITY.md](SECURITY.md) §4–§5, [API.md](API.md) §3

### Context

The gateway must verify tokens without a synchronous call to the identity service on every request
(that would make identity a single point of failure and add latency to every call). Roles and
permissions are needed at both the gateway (route-level) and the service (resource-level). Long-lived
bearer tokens in a browser are an unacceptable exposure, and stateless refresh is a known weakness.

### Decision

* **Access token:** JWT signed **RS256** by the identity service, TTL `ACCESS_TOKEN_TTL_SECONDS=900`
  (15 min). Claims include `sub`, `iss`, `aud`, `iat`, `exp`, `jti`, `roles`, `permissions`.
  Verified by the gateway against the JWKS at `GATEWAY_JWKS_URL`, cached by `kid`.
* **Refresh token:** **opaque**, random, high-entropy; only a hash is stored in `refresh_tokens`
  (`token_hash`, `user_id`, `issued_at`, `expires_at`, `rotated_from`, `revoked_at`, `user_agent`,
  `ip`). TTL `REFRESH_TOKEN_TTL_SECONDS=604800` (7 days). Every use rotates: the presented token is
  revoked and a new one issued. Presentation of an already-rotated token revokes the affected family
  and is audited as a security event.
* **Service-to-service:** OAuth2 **`client_credentials`** with `client_id`/`client_secret` from
  environment (`BOOTSTRAP_SERVICE_CLIENT_ID=svc-internal`), short TTL, `roles` scoped to the calling
  service's needs.
* **Key management:** development keys generated by `scripts/gen_dev_keys.py` into git-ignored
  `secrets/dev/`; `JWT_KEY_ID=aerotrace-dev-1`; rotation is additive (publish new `kid`, then retire
  the old one after the access-token TTL).
* **Claims are not the only check:** the gateway does a coarse route check; the owning service
  performs the authoritative fine-grained authorization.

### Consequences

* Positive: no per-request identity call; identity outage does not invalidate already-issued tokens
  until they expire; refresh tokens can be revoked server-side; rotation detects replay.
* Positive: a provider swap (ADR-0003) changes key material and claims mapping only.
* Negative: 15-minute access tokens cannot be revoked before expiry without a denylist; a `jti`
  denylist in Redis is a Phase 10 option if the threat model requires it.
* Negative: refresh rotation requires client cooperation — a lost response can log the user out;
  acceptable for an internal engineering tool, documented for the web client.
* Negative: development key files are a real secret-management debt until KMS/secret manager lands
  (Phase 10); keys are never committed (`.gitignore` covers `secrets/`, `*.pem`, `*.key`).
* Prohibited: signing with `alg: none` or HS256 shared secrets; the verifier enforces the RS256
  algorithm allow-list and `aud`/`iss` checks.

---

## ADR-0010 — Observability topology

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** DevSecOps, Principal Architect
* **Related:** [ARCHITECTURE.md](ARCHITECTURE.md) §14, [DEPLOYMENT.md](DEPLOYMENT.md) §5

### Context

Every service must emit traces, metrics and structured logs (§13), with `request_id`, `trace_id`,
`span_id` and `correlation_id` on every request. In Phase 0 the services run on the host while the
observability stack runs in Compose, so scrape and export paths cross the container boundary. The
choice of topology affects local firewall behaviour, log collection and what survives a restart.

### Decision

* **Traces:** OpenTelemetry SDK in every service (`aerotrace_shared` setup), OTLP export to the
  collector at `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317`; the collector fans out to
  **Jaeger** (`16686`). Sampling is `parentbased_traceidratio` with
  `OTEL_TRACES_SAMPLER_ARG=1.0` in development.
* **Metrics:** each service exposes `/metrics` (Prometheus format) via the shared middleware and
  registry. **Prometheus** scrapes the host-run services through `host.docker.internal:8000-8003`,
  and the collector also exposes a Prometheus scrape endpoint as a second path so metrics survive a
  host-address change. Grafana (`3000`) is provisioned from code, not clicked together.
* **Logs:** services write JSON lines to `logs/<service>.jsonl` on the host; **Promtail** tails those
  files and ships to **Loki** (`3100`); Grafana reads Loki. Application logs are never scraped from
  stdout in Phase 0 because the services are not containers.
* **Correlation:** gateway generates/propagates `x-request-id` and `x-correlation-id`; the logging
  middleware and the OTel span carry the same values; event envelopes carry `correlation_id`.
* **Honest instrumentation:** no dashboards or alerts claim a metric that is not exported.

### Consequences

* Positive: one trace view (Jaeger) across gateway → service → DB and later across consumers;
  logs and traces join on `trace_id`.
* Positive: Prometheus can scrape host-run processes without the services joining the Compose network;
  the collector dual path removes a single point of configuration failure.
* Negative: `host.docker.internal` resolution is Docker-Desktop-specific (works on Windows and macOS,
  requires `extra_hosts` on Linux); documented in [DEPLOYMENT.md](DEPLOYMENT.md).
* Negative: host-file log collection requires the Promtail container to mount the host logs directory;
  if the path changes, logs silently stop and only a target-health check catches it.
* Negative: trace sampling at 1.0 is a development setting; production sampling and collector
  buffering are Phase 10 items.
* Negative: Loki + Promtail is heavier than log-to-stdout for a developer machine; accepted because
  the specification explicitly names Loki in the observability stack.

---

## ADR-0011 — `pgvector/pgvector:pg16` image from the start

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Principal Architect, AI Engineer
* **Related:** [DATA_MODEL.md](DATA_MODEL.md) §9, [DEPLOYMENT.md](DEPLOYMENT.md) §3

### Context

Phase 9 requires `pgvector` for retrieval over chunked engineering documents. Changing the Postgres
image later means stopping the cluster, migrating data and recreating volumes — a disruptive step in
the middle of the project. The `pgvector/pgvector:pg16` image is a drop-in Postgres 16 with the
extension available; the extension is only *created* in the `ai_db` when Phase 9 arrives.

### Decision

Run **`pgvector/pgvector:pg16`** from Phase 0. The `vector` extension is installed/available but not
enabled in Phase 0 databases. Phase 9 enables it in `ai_db` and adds the embedding tables; no image
change, no data migration, no volume recreation.

### Consequences

* Positive: the AI phase needs no infrastructure migration of the database image or extension.
* Positive: one Postgres flavour for all phases; extension availability is verifiable early
  (`SELECT * FROM pg_available_extensions WHERE name = 'vector';`).
* Positive: avoids a late, risky cluster change right before the demo.
* Negative: a slightly larger image than plain Postgres; negligible in development.
* Negative: enabling the extension in a database requires superuser or an allow-listed extension; the
  init/role configuration must support it when Phase 9 lands (tracked).
* Constraint reaffirmed: telemetry time-series starts on plain Postgres with a partitioning plan and
  must be adoptable to TimescaleDB later without redesign (§5); `pgvector` is unrelated to that.

---

## ADR-0012 — Audit is an asynchronous consumer, not a synchronous write-through

* **Status:** Accepted
* **Date:** 2026-12-14
* **Deciders:** Principal Architect, QA Lead
* **Related:** [ARCHITECTURE.md](ARCHITECTURE.md) §7.2, [API.md](API.md) §4.5,
  [SECURITY.md](SECURITY.md) §8

### Context

Every important action must create an audit event with `actor, action, resource, resource_id,
timestamp, IP, request_id, correlation_id, before_state, after_state` (§6.22), and the audit table is
append-only for normal users. Two shapes are possible: (a) every service calls the audit service
synchronously inside its request, or (b) every service publishes domain events and the audit service
consumes them into its own append-only store. Shape (a) makes audit a synchronous dependency of every
write: if audit is down, writes fail, and audit becomes a distributed monolith hub. Shape (a) also
makes the audit service a *writer* invoked by others, which is a coupling the platform actively
avoids.

### Decision

The audit service is an **independent asynchronous consumer**:

* It subscribes to `aerotrace.identity.events.v1` and `aerotrace.vehicle.events.v1` (and later every
  domain topic) under its own consumer group.
* It writes `audit_events` in `audit_db` — append-only, no update/delete API for normal users.
* It deduplicates with `processed_events` in the same transaction as the audit insert (ADR-0006).
* It exposes a read API `/api/v1/audit/events` for authorized readers.
* Producers do **not** call the audit service. A producer's only obligation is to publish a
  well-formed domain event through its outbox.
* Latency is accepted: an audit entry appears shortly after the action, and the UI labels audit data
  as eventually consistent.

### Consequences

* Positive: audit can never block a business write; an audit outage degrades the trail (lag), not the
  platform.
* Positive: audit is a genuine independent service — the textbook event-driven consumer, with
  idempotency, DLQ and lag to demonstrate and monitor.
* Positive: adding a new audited domain costs one subscription plus one mapping, not a write-path
  change in another service.
* Negative: the audit trail is eventually consistent; a compliance-style "read immediately after
  write" check can transiently miss the entry. Documented in the API and UI.
* Negative: audit completeness now depends on event completeness — any action that does not emit an
  event is not audited. Mitigation: the audit-relevant actions are enumerated in
  [SECURITY.md](SECURITY.md) §8 and covered by tests.
* Negative: sensitive fields must be filtered in the producer or the consumer mapping; `before_state`/
  `after_state` must not contain secrets or tokens.
* Constraint: if a future requirement demands a synchronous, tamper-evident audit chain (hash chain,
  WORM storage), that is an additive Phase 10+ decision and would get a new ADR.

---

## ADR-0013 — One settings system (`config.py`); the duplicate `settings.py` is removed

**Status:** Accepted. **Context:** two competing settings modules existed (`config.py:ServiceSettings`
and `settings.py:Settings`, the latter with required DB URLs and an import-time side effect that broke
`retry.py`). **Decision:** `config.py:ServiceSettings` is the single source; each service subclasses it
with a `validation_alias` binding its own `*_DATABASE_URL`. `settings.py` and `otel_middleware.py` are
deleted. **Consequence:** one configuration model, no import-time failure, per-service DB URL binding.

## ADR-0014 — Metrics are an explicit route, not a mount; single OTel path

**Status:** Accepted. **Context:** the gateway's public catch-all route shadowed a mounted `/metrics`,
so Prometheus scraped 401 from the gateway; a second, buggy `otel_middleware.py` duplicated
`observability.py`. **Decision:** `install_metrics` registers `/metrics` as an explicit route
returning `generate_latest()` (200, no redirect); `observability.py` is the only instrumentation path.
**Consequence:** all four services scrape cleanly; no double instrumentation.

## ADR-0015 — Internal event email fields are plain strings, not `EmailStr`

**Status:** Accepted. **Context:** synthetic accounts use reserved addresses (`admin@aerotrace.local`);
`EmailStr` rejected `.local`, causing the audit consumer to dead-letter login events. **Decision:**
event *payload projections* type emails as length-bounded `str`; edge/API input keeps its own
validation. **Consequence:** reserved/synthetic domains are auditable; no deliverability semantics
leak into the event contract.

## ADR-0016 — Permissions are derived from roles in Phase 0

**Status:** Accepted. **Context:** a full `permissions`/`role_permissions` schema is not yet justified.
**Decision:** roles are persisted (`roles`, `user_roles`); permissions are a documented static map
(`aerotrace_shared.security.ROLE_PERMISSIONS`) expanded into the token `permissions` claim.
**Consequence:** the gateway and services enforce permissions uniformly; a permissions table can be
introduced later without changing the token shape.

## ADR-0017 — MinIO runs under an optional Compose profile

**Status:** Accepted. **Context:** object storage is not touched by any Phase 0 acceptance criterion,
and the build environment denied the `minio/*` image pulls. **Decision:** `minio` and `minio-init`
carry `profiles: ["object-storage"]`; enable with `docker compose --profile object-storage up -d`.
**Consequence:** the Phase 0 stack starts without object storage; Phase 3+ enables the profile.

## ADR-0018 — Ruff line length is 120

**Status:** Accepted. **Context:** the shared runtime modules were authored with 120-column lines while
the config enforced 100. **Decision:** standardise on 120. **Consequence:** consistent, lint-clean code.

## ADR-0019 — `AUTO_CREATE_SCHEMA` development convenience alongside Alembic

**Status:** Accepted. **Context:** fastest local loop vs. production-grade migrations. **Decision:**
Alembic migrations are the schema authority (`scripts/migrate.ps1`); `AUTO_CREATE_SCHEMA=true` in the
development `.env` additionally creates tables at startup so a fresh checkout runs immediately.
**Consequence:** production disables the flag and relies solely on migrations.

## ADR-0020 — Inventory publishes on `aerotrace.inventory.events.v1`; `vehicle_id` is an opaque reference

**Status:** Accepted. **Context:** Phase 1 introduces parts, BOM and genealogy. ROADMAP previously said
`aerotrace.part.events.v1`, but the `Domain` enum already has `INVENTORY` and the service is named
`inventory`. **Decision:** the inventory service owns `inventory_db` and publishes on
`aerotrace.inventory.events.v1` with event-type namespaces `part.*`, `bom.*`, `supplier.*`. Installation
rows carry `vehicle_id` as an opaque UUID reference; there is no cross-service foreign key and no
cross-database join. **Consequence:** clean bounded context; genealogy is joined in the consumer/read
model; the ROADMAP topic note is superseded (recorded there).

## ADR-0021 — Configuration revisions vs immutable hashed snapshots; BOM referenced, not validated synchronously

**Status:** Accepted. **Context:** flights (Phase 2) must reference an exact, frozen configuration;
Phase 1 must also avoid a distributed-monolith synchronous validation chain. **Decision:** the vehicle
service stores editable `configuration_revisions` (DRAFT) and append-only `configuration_snapshots`
(frozen) whose `snapshot_hash` is SHA-256 over a canonical JSON of vehicle id, revision number,
firmware, autopilot/payload config and `bom_revision_id`. A snapshot stores `bom_revision_id` as a
reference; the BOM is validated (structurally) inside the inventory service and composed at read time.
**Consequence:** snapshots are hash-addressable and immutable without cross-service transactions;
configuration→BOM traceability is a read-side composition; a future change to validate BOM
synchronously at freeze would be a separate ADR.

## ADR-0022 — Installation is append-only with one active install per part

**Status:** Accepted. **Context:** full genealogy needs every install/remove, not just the current state.
**Decision:** `part_installations` is append-only (`installed_at`, `removed_at`); a partial unique index
enforces at most one row with `removed_at IS NULL` per part (Postgres and SQLite predicate). `parts.status`
is a denormalized convenience (`IN_STOCK`/`INSTALLED`). **Consequence:** two-way traceability and complete
history are derived from the same rows; concurrent double-install is rejected at the database.

## ADR-0023 — RBAC permissions extended for inventory and configurations

**Status:** Accepted. **Context:** Phase 1 adds new resources. **Decision:** add `part:read/write`,
`bom:read/write`, `supplier:read/write` to the role→permission map; the gateway maps route + HTTP method
to read/write permissions (configurations reuse `vehicle:*`). **Consequence:** least-privilege is preserved
(`VIEWER`/`PILOT`/`QUALITY`/`MANAGER`/`ANALYST` read-only; `ENGINEER`/`PRODUCTION` write; `ADMIN` all).

## ADR-0024 - Co-host engineering domains for the local pilot

**Proposed, used by the current pilot.** To reduce local process and memory costs, nine domain repositories use independent databases and outboxes within one operations process. Cross-domain queries compose repository reads. Parsing and PDF tasks run in this process. These domains share a failure boundary and cannot scale independently yet. Separate the workers and validate resource limits before accepting external uploads. The specification remains the target. Only its status pointer was refreshed.

## Change process

1. A new architectural decision starts as a `Proposed` ADR in this file.
2. It is `Accepted` when the code that depends on it is merged, or when the lead explicitly accepts it.
3. Superseding an accepted ADR: add a new ADR that names the superseded one, mark the old one
   `Superseded by ADR-NNNN`, keep the original text.
4. If an implementation and an ADR disagree, inspect the code, inspect the decision, resolve the
   contradiction, and update the documentation — never leave both standing
   ([PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) §15).
