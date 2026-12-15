# AeroTrace — Status

## Engineering pilot | 14 December 2026

[Run the demonstration](ENGINEERING.md) or inspect the [remaining criteria](ROADMAP.md).
The earlier Phase 0 and 1 records below are historical. This section supersedes their status and next steps.

### Verification (evidence)

| Scope | Observed result |
|---|---|
| 0 and 1 | All six processes running. Gateway reported five healthy dependencies. Reapplied all migrations. Vehicle, inventory, snapshot, trace and audit tests passed. |
| 2 | Created campaign, plan, case, two frozen flights with checklists and test runs through the gateway. |
| 3 and 4 | JSON uploads reached analytics. DataFlash and ULog fragments and CSV were tested in process. The browser showed the battery overlay, track and excursions. |
| 5 and 6 | Downloaded a PDF through Chrome. The smoke test compared four excursions to zero, submitted approval, rejected a late transition and checked audit IDs. A simulated storage outage ended after three attempts. |
| 7 and 8 | Verified balanced BOM, QC to READY, lot linkage, part review after two cycles, and a regression from two archived simulation inputs. |
| 9 | Local index and citation flow passed. Missing cause returned the prescribed response. A supplied tool field was rejected. External model endpoints were not exercised. |
| 10 | Both Docker targets built. Helm web and gateway pods were ready in a fresh Docker Desktop namespace and proxied health successfully. Removed the test release and namespace afterward. |

- `uv run pytest --tb=short` passed 70 tests with one Starlette TestClient deprecation warning and no skips in 52.14 seconds.
- Ruff lint, mypy (99 files), Bandit, npm lint, npm audit and the production web build passed. Vite warned about the lazy MapLibre bundle. Repository-wide Ruff format check reported 55 files requiring formatting. Broad unrelated formatting was left alone.
- Trivy reported zero HIGH or CRITICAL findings for the rebuilt review images. The scan applies to those builds only. Rebuild and rescan release artifacts from the final source before distribution.
- Chrome visited flight review, quality, campaigns, flights, production, simulator, evidence and overview. Local captures are in artifacts/flight-review.png, quality.png and flight-evidence.pdf. Browser navigation does not exercise every form.
- k6 in Linux passed 500 gateway health checks from 100 virtual users and five concurrent uploads of 500 samples. Five analyses completed. HTTP p95 was about 2.42 s. Windows loopback failed 272 of 505 requests and Docker Desktop host forwarding failed 249 of 505. See artifacts/load.json, windows-burst.json and docker-desktop-loopback.json. This does not measure sustained business traffic.
- Local recovery took 89.42 seconds for 13 database restores, a synthetic Redis key and six local object checksum checks. See artifacts/recovery.json. Hosted CI was not run.

### Release gates still open

MinIO image acquisition failed on this host. Local evidence storage was exercised. Validate shared TLS storage, full restore including Redis and MinIO, real model integration, isolation of parsers, and the complete failure matrix. Resolve host burst failures and test sustained event throughput. Exercise the full production chart with secrets and enforced mTLS. Existing single-partition topics need a planned migration if higher concurrency is required. Verify the complete roadmap before a production release.

## Historical foundation notes

## Phase 0 status

**Overall: BUILT AND VERIFIED** on 2026-12-14 on the development host (Windows, Docker Desktop,
`uv`, Node). The full local stack starts, authentication and RBAC work, a vehicle write flows through
Redpanda into the append-only audit trail, a single trace spans gateway → vehicle → Postgres, all four
services are scraped by Prometheus, and the quality gates pass.

One environment-specific caveat: the build environment denied the `minio/*` image pull, so MinIO runs
only under the optional `object-storage` Compose profile (ADR-0017). Object storage is not required by
any Phase 0 acceptance criterion.

| Area | Built | Verified |
|---|---|---|
| Monorepo + uv workspace (Python 3.12) | Yes | Yes — `uv sync`, imports OK |
| Infrastructure Compose (Postgres, Redis, Redpanda+Console, Prometheus, Grafana, Jaeger, OTel, Loki, Promtail) | Yes | Yes — all healthy/up |
| MinIO object storage | Yes (profile) | Blocked here — images denied by registry; not required for Phase 0 |
| Shared packages (`aerotrace_shared`, `aerotrace_events`) | Yes | Yes — unit tests, mypy, ruff |
| Identity service (OAuth2/JWT/RBAC/JWKS/OIDC, outbox) | Yes | Yes — token, `/me`, bootstrap, refresh rotation |
| API gateway (routing, authN, RBAC, rate limit, health) | Yes | Yes — 200/401/403/429, fan-out |
| Vehicle service (CRUD + transactional outbox) | Yes | Yes — create/list, event published |
| Audit service (consumer + idempotency + read API) | Yes | Yes — events recorded; duplicate handled (test) |
| Web shell (login, dashboard, vehicles, audit, admin, health) | Yes | Yes — `npm run build` clean |
| Observability (OTel→Jaeger, Prometheus, Loki, Grafana) | Yes | Yes — multi-span trace; all targets up |
| Alembic migrations (all three DBs) | Yes | Yes — initial revisions applied |
| Scripts (bootstrap, up, migrate, run, test, dev keys) | Yes | Yes — used during verification |
| CI workflow | Yes | `PENDING VERIFICATION` (not executed here) |

---

## Phase 1 status — Vehicle + Inventory

**Local workflow passed on 2026-12-14.** The review found a
development broker configuration discrepancy and two development dependency findings.
Hosted CI remains unverified. The following results are for the local Windows environment.

| Component | Built | Verified |
|---|---|---|
| Inventory service (`services/inventory`, `inventory_db`, :8004) | Yes | Yes — healthy, scraped by Prometheus, traced in Jaeger |
| Part catalog: suppliers, part numbers, lots, serialized parts | Yes | Yes — API + integration tests |
| BOM revisions + lines, validation, release (immutable) | Yes | Yes — integration tests |
| Installation / removal with timestamped genealogy | Yes | Yes — integration tests + E2E |
| Vehicle→parts and part→vehicles traceability | Yes | Yes — E2E (both directions) |
| Configuration revisions + immutable, hashed snapshots | Yes | Yes — integration tests + E2E |
| Configuration→BOM traceability | Yes | Yes — E2E (snapshot → BOM lines) |
| Versioned events + transactional outbox for all Phase 1 writes | Yes | Yes — audit trail confirms |
| Audit consumer on `aerotrace.inventory.events.v1` | Yes | Yes — E2E asserts the events |
| RBAC (`part:*`, `bom:*`, `supplier:*`) via gateway | Yes | Yes — gateway policy + service checks |
| Web pages: Parts, BOMs, Configurations | Yes | Yes — production build passes |

### Phase 1 — evidence

- `docker compose up -d --wait` brought up ten containers without the object-storage profile.
  `pwsh -NoProfile -File scripts/migrate.ps1` migrated all four databases. Separate empty PostgreSQL
  databases passed Alembic `upgrade head` and `check` for each service, including Inventory
  `10d8a3c26a4c` and Vehicle `9f2c1a7b6d10`. Live checks used `AUTO_CREATE_SCHEMA=false`.
- **LOCALLY VERIFIED** on Windows with Node 26.13.0. `uv sync --all-packages`, `uv run ruff check .`,
  `uv run mypy .` (81 files), `uv run bandit -c pyproject.toml -r packages services apps -q`
  and `uv run pytest --tb=short` passed. 60 tests passed with one Starlette TestClient deprecation
  warning. `uv run pip-audit` found no known issues in published dependencies and skipped the seven
  local packages. In `apps/web`, `npm install` and `npm run build` passed.
- **CI ENVIRONMENT PENDING**. No Git remote is configured. GitHub Actions targets Ubuntu and Node 20.
- The gateway smoke test checks 13 event types against the current synthetic resource IDs, including
  draft edits, BOM release, install, snapshot and removal. It checks both trace directions and reads
  the same snapshot after removal. An independent database check matched five recent events per
  producer (Inventory, Vehicle) to Audit by event ID and correlation ID and recomputed one SHA-256.
- Eight synthetic roles passed gateway and direct Inventory checks using isolated identity data.
  Refresh rotation allowed one of two simultaneous requests. Audit readiness checks the consumer.
- All six Prometheus targets were up. Jaeger showed gateway traces spanning Vehicle and Inventory
  separately with SQL spans. Audit exposed consumption counters. DLQ failure handling was exercised
  with a simulated producer outage.
- Headless Chrome against Vite exercised login and reload, vehicles, parts, BOM validation and
  release, installation, trace views, configuration freeze, snapshot BOM lookup and removal.

### Phase 1 — known limitations

1. **BOM validation is structural** (has lines, unique positions, quantities 1-10000, no direct self-reference), not engineering rules.
2. **Flight-scoped "as-of flight" trace** is Phase 2; Phase 1 traces current + full install history.
3. **Configuration→BOM is a reference + read composition**; the vehicle service does not synchronously
   call inventory to validate a `bom_revision_id` (no distributed monolith — ADR-0021).
4. **Suppliers and lots** are exposed by API and events; no dedicated UI yet.
5. `npm audit --omit=dev` found zero runtime vulnerabilities. Full `npm audit` reported one high
   and one moderate development finding on the Vite/esbuild path. npm proposes Vite 8.4.3,
   a major upgrade from 5.4.21. This review did not establish that version 8 is the only fix.
6. `docker compose exec -T redpanda rpk topic list` showed one partition and one replica per
   active topic. ADR-0008 calls for three partitions. Existing topics require a planned transition
   to preserve per-key ordering across the change.
7. Writes use domain uniqueness and conflicts. Generic HTTP idempotency keys are absent.
   Services use separate databases with a shared local PostgreSQL role. Immutability is enforced
   by application paths. Causation IDs are optional and absent on direct HTTP commands.

---

## Verification evidence

Recorded from the verification run on 2026-12-14.

### V-1 Workspace
```
uv sync --all-packages        -> resolved and installed
uv run python -c "import aerotrace_shared, aerotrace_events, aerotrace_identity,
  aerotrace_vehicle, aerotrace_audit, aerotrace_gateway"  -> imports OK
```

### V-2 Infrastructure
```
docker compose up -d --wait
```
`postgres` (healthy), `redis` (healthy), `redpanda` (healthy), `grafana`, `jaeger`, `loki`,
`otel-collector`, `prometheus`, `promtail`, `redpanda-console` (up).
MinIO (`minio`, `minio-init`) is in the `object-storage` profile and was not started here (registry
denied the pull in this environment).

### V-3 Databases and migrations
```
docker compose exec postgres psql -U aerotrace -d identity_db -c "SELECT datname ... '%_db'"
  -> identity_db, vehicle_db, audit_db
uv run alembic -c services/identity/alembic.ini upgrade head   -> ok (5c31160e35ae)
uv run alembic -c services/vehicle/alembic.ini  upgrade head   -> ok (d0802bbf571e)
uv run alembic -c services/audit/alembic.ini    upgrade head   -> ok (c557d3d6eb66)
```
`identity_db` tables: `alembic_version, outbox_events, refresh_tokens, roles, service_clients,
user_roles, users`.

### V-4 Services and health
```
GET http://127.0.0.1:8000/healthz            -> {status: ok, service: gateway}
GET http://127.0.0.1:8000/api/v1/system/health -> {status: ok, services:{identity:ok, vehicle:ok, audit:ok}}
```

### V-5 Authentication
```
POST http://127.0.0.1:8000/oauth2/token (grant_type=password, admin@aerotrace.local)
  -> access_token (RS256 JWT, 766 chars), scope="*"
GET  /api/v1/auth/me
  -> {user_id, email: admin@aerotrace.local, roles:[ADMIN], permissions:["*"]}
```

### V-6 Authorization and rate limiting
```
GET /api/v1/vehicles (no token)                 -> 401
130 requests as ADMIN in one minute             -> 118 x 200, 12 x 429 (limit 120/min)
```

### V-7 Sample domain + event flow
```
POST /api/v1/vehicles {DEMO-UAV-001..003}       -> 201
GET  /api/v1/vehicles?limit=5                   -> vehicle present
GET  /api/v1/audit/events?limit=20              -> 5 rows:
     vehicle.created / vehicle.create (x3), identity.user.login_succeeded / identity.user.login
```
The chain proven here is: gateway → vehicle service → transactional outbox → Redpanda
(`aerotrace.vehicle.events.v1`) → audit consumer → `audit_db`.

### V-8 Distributed tracing (Jaeger, http://localhost:16686)
Services present: `gateway, identity, vehicle, audit`.
One trace (`53d13abba3882879784989caeaffacc8`) has 13 spans across processes:
`GET /{full_path:path}` (gateway) → `GET /api/v1/vehicles` (vehicle) → `SELECT` + `connect` (Postgres).

### V-9 Metrics (Prometheus, http://localhost:9090)
All active targets `up`: `aerotrace-gateway, aerotrace-identity, aerotrace-vehicle, aerotrace-audit,
aerotrace-otel-collector`. `sum(aerotrace_http_requests_total)` increments with traffic.

### V-10 Idempotency
Covered by `tests/integration/test_audit_idempotency.py`: redelivering the same `event_id` yields
exactly one `audit_events` row and one `processed_events` row. `PASS`.

### V-11 Quality gates
```
uv run ruff check .                 -> All checks passed
uv run mypy .                       -> Success: no issues found in 64 source files
uv run pytest                       -> 43 passed (unit + integration + smoke)
uv run bandit -c pyproject.toml -r packages services apps -q  -> 0 issues (reviewed Low skips in pyproject)
uv run pip-audit                    -> No known vulnerabilities found
cd apps/web && npm run build        -> tsc -b + vite build OK (253 KB JS)
```

---

## What changed since the previous (non-running) tree

The prior working tree contained scaffolding that did not import. It was repaired, not rewritten blindly:

- Docker Compose replaced (one Postgres with three logical DBs; Redpanda + Console; Grafana, Jaeger,
  OTel collector, Loki, Promtail wired; MinIO under a profile).
- Duplicate/incompatible shared modules removed (`settings.py`, `otel_middleware.py`); `retry.py` fixed
  (no import-time settings load, `uuid` imported).
- Added `aerotrace_shared.security` (RS256 JWT, JWKS resolution, RBAC dependencies) and `health`.
- Identity service rebuilt as real modules (models, settings, repository, service, api, app) with a
  working token endpoint, JWKS, OIDC discovery, refresh rotation, bootstrap, and outbox publishing.
- Vehicle service rebuilt (`app.py`, models, repository, service, api) with real CRUD + outbox.
- Audit service created (consumer with idempotency + read API).
- API gateway created (routing, JWT/JWKS, RBAC policy, Redis rate limit, health fan-out, metrics).
- Web shell completed (`App.tsx`, auth provider, pages) and the `@shared` contract reconciled with the
  real API; production build passes.
- Alembic migrations authored/autogenerated for all three databases.
- Test suite added (unit + integration against SQLite + infra smoke).

---

## Known limitations (Phase 0 scope)

1. **MinIO not exercised here.** Optional profile (ADR-0017); no Phase 0 criterion needs it.
2. **`identity_db` is the OIDC provider.** Standards-compliant (RS256 + JWKS + discovery) but narrower
   than Keycloak (no MFA, federation, session UI). Replaceable via `GATEWAY_JWKS_URL` (ADR-0003).
3. **Development RSA keys are local files** in git-ignored `secrets/dev/`; no KMS/HSM or rotation.
4. **Rate limiter fails open** if Redis is unavailable (logs a warning), documented deviation from
   "fail closed"; per-IP limiting is a later hardening item.
5. **Audit is a sink, not a publisher** in Phase 0; no DLQ replay tooling.
6. **Permissions are role-derived** (ADR-0016), not a permission table.
7. **`AUTO_CREATE_SCHEMA`** is a development convenience; production uses Alembic only (ADR-0019).
8. **Application services run on the host** in Phase 0 (ADR-0002); no app container images/Helm yet.
9. **CI is not executed here**; the workflow mirrors the local gates but stays `PENDING VERIFICATION`.
10. **Smoke tests require the running stack**; they skip (not fail) when the gateway is unreachable.
11. **Synthetic data only.** No airworthiness claim is made or implied.

---

