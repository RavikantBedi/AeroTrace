# AeroTrace — Phase 0 (Foundation) Completion Plan

> Status of this document: **execution plan**, produced after a full read-only inspection of the
> working tree on 2026-12-14. It supersedes the "built" claims in [STATUS.md](STATUS.md) where the
> code does not actually run; those claims are reconciled in **WP-0**.
>
> Scope: **Phase 0 only.** Phases 1–10 are explicitly out of scope (see §9).

---

## 1. Objective

Get Phase 0 to a state where its acceptance criteria ([ROADMAP.md](ROADMAP.md) §2.1) are **actually
met and evidenced**: monorepo builds, infrastructure starts healthy, authentication works, one sample
domain service works, one event flows through the broker, and tracing/metrics/health work.

The repository is **not** in a deliverable state today. It contains a good design and several clean
shared components, but the runnable code is inconsistent, duplicated, and does not import. Phase 0 is
a **repair + completion** effort, not a green-field build.

---

## 2. Inspection findings (ground truth)

### 2.1 What actually exists and is usable

| Artefact | Verdict | Evidence |
|---|---|---|
| `packages/event-schemas` (`aerotrace_events`) | **Good** | `envelope.py`, `registry.py`, `topics.py`, `payloads/*` are clean and consistent |
| `packages/shared-python`: `db.py`, `config.py`, `logging.py`, `observability.py`, `kafka.py`, `outbox.py`, `idempotency.py`, `errors.py` | **Good** | Coherent, typed, well-documented |
| `docs/PROJECT_CONTEXT.md`, `ARCHITECTURE.md`, `DECISIONS.md` | **Good** | Authoritative spec + ADRs |
| `infra/postgres/init/01-schemas.sql`, `infra/prometheus/prometheus.yml`, `infra/loki`, `infra/promtail`, `infra/otel-collector-config.yaml` | **Partial** | Files exist but are inconsistent with Compose (see 2.2) |
| `apps/web/src/lib/**` (api client, query, auth) | **Partial** | Present and reasonable; no UI layer |

### 2.2 What is broken, missing, or contradicts the docs

**A. Docker Compose is broken (`docker-compose.yml`)**
- Four Postgres services (`postgres`, `identity_db`, `vehicle_db`, `audit_db`, lines 9–84) **all mount
  the same `postgres_data` volume** → volume corruption; contradicts `01-schemas.sql` (one cluster, one
  logical DB per service) and ADR-0002.
- `prometheus` service (lines 145–148) is declared with **no image, ports, volumes, or config**; the
  file is effectively truncated.
- **Missing entirely** (claimed in STATUS/README): Grafana, Jaeger, OTel Collector, Loki, Promtail,
  Redpanda Console, MinIO bucket-init. `otel-collector-config.yaml` is not referenced by any service.
- Redpanda command flags are wrong (`--kafka-api-enable` is not a flag; needs `--kafka-addr` /
  `--advertise-kafka-addr`), and Console is a separate image, not a port on Redpanda.
- `volumes:` declares `prometheus_data`/`grafana_data` but no service uses them.

**B. `apps/gateway` and `services/audit` have no source**
- Each contains only `pyproject.toml`. `[tool.hatch.build.targets.wheel] packages = ["src/aerotrace_gateway"]`
  / `["src/aerotrace_audit"]` point at directories that **do not exist** → `uv sync` / build fails.
- STATUS.md §"API gateway" and §"Audit service" describe full implementations that are absent.

**C. Identity service does not import (`services/identity`)**
- `main.py:16` imports `create_app` from `aerotrace_identity.app`; `app.py` defines **no `create_app`**.
- `main.py` uses `status`, `HTTPException`, `UserCreate`, `AsyncSession`, `create_user`, `new_event`,
  `get_event_spec`, `UnknownEventTypeError` **without importing them** (lines 110–172).
- `app.py` uses `uuid.uuid4()` with **no `import uuid`** (lines 113/181 → `NameError`); `User` is a plain
  class, **not a SQLAlchemy declarative model** (no `Base`, no table) yet is used with `select()`/`session.add()`.
- `from jose import ...` (app.py:13, main.py:91) — **`python-jose` is not a dependency anywhere**.
- `service_settings.jwt_private_key_path.read_text()` (main.py:95) — `config.py` types it as `Path`, ok, but
  `settings.py` types it `str`; the two settings classes disagree.
- `argon2-cffi` and `email-validator` are not declared on the identity package (they arrive only
  transitively).
- `services/identity/__init__.py` **duplicates** the user models/token logic of `app.py`, partly differently.

**D. Vehicle service does not import (`services/vehicle`)**
- `main.py:15` imports `create_app` from `aerotrace_vehicle.app`; **no `app.py` exists**.
- `routes.py` imports `from aerotrace_shared.otot_middleware import ...` — **typo** (`otot`), line 22.
- `routes.py:10` `from fastapi.security import OAuth2Bearer` — **no such name** (`OAuth2PasswordBearer`).
- `routes.py:16-20` imports `VehicleResponse` from `aerotrace_vehicle.__init__`, but `__init__.py`
  defines only `VehicleCreatedPayload`/`VehicleUpdatedPayload` → `ImportError`.
- `routes.py:58` contains a literal `# ... (truncated for brevity)` and `raise HTTPException(501)`.
- No `app.py`, no DB models, no real outbox wiring.

**E. Shared packages have duplicates and latent bugs**
- `aerotrace_shared/config.py` (`ServiceSettings`) and `aerotrace_shared/settings.py` (`Settings`) are
  **two competing settings systems**. Services use `config.py`; `retry.py` imports `settings.py`.
- `settings.py` declares `identity_database_url`/`vehicle_database_url`/`audit_database_url` as
  **required** fields (no default) → importing `settings.py` (via `retry.py:15`) **raises** without a
  populated `.env`.
- `retry.py:16` runs `settings = get_settings()` at **module import time** (import-time side effect).
- `retry.py:126-132` `generate_idempotency_key()` uses `uuid.uuid4()` with **no `import uuid`**.
- `otel_middleware.py:20` imports `AIOKafkaInstrumentor` but `:96` calls `AioKafkaInstrumentor()`
  (name mismatch) → `NameError`; **`opentelemetry-instrumentation-aiokafka` is not a dependency**.
- `otel_middleware.py` duplicates `observability.setup_tracing`; the two register instrumentation
  differently (double-instrumentation risk).

**F. Frontend does not build**
- `apps/web/src/main.tsx:4` imports `./App`, but **`apps/web/src/App.tsx` does not exist**.
- No pages/routes/components (login, dashboard, vehicles, audit, admin) exist, contrary to STATUS.md.

**G. Missing project scaffolding the docs assume**
- No `scripts/` (bootstrap, up, migrate, run-services, test, gen_dev_keys) — README/STATUS reference them.
- No Alembic migrations / `alembic.ini` anywhere.
- No `tests/` (unit, integration, contract, e2e, load).
- No `.github/` CI workflow.
- No `data/` synthetic fixtures.
- No Grafana provisioning-as-code directory referenced by STATUS.md.
- Docs `DATA_MODEL.md, EVENT_CATALOG.md, API.md, SECURITY.md, TESTING.md, DEPLOYMENT.md, DEMO.md, ROI.md`
  are **referenced by README but do not exist**.
- `compose_vars.txt` is empty; `secrets/` and `logs/` are empty.

### 2.3 Documentation drift (must be corrected, not hidden)

`docs/STATUS.md` marks nearly everything "Yes ✅" and `README.md` §Status says Phase 0 "is implemented".
This is **false for any runnable sense of the word**. WP-0 rewrites those claims to match the code, per
the project rule "existence is not verification" and "never say implemented unless the code exists and
has been tested."

---

## 3. Phase 0 acceptance criteria (the bar to clear)

From [ROADMAP.md](ROADMAP.md) §2.1, restated as *verifiable* facts:

1. `docker compose up -d` reaches **healthy** for every infrastructure container.
2. `uv sync` resolves the whole workspace and `import aerotrace_shared, aerotrace_events` succeeds.
3. `POST /oauth2/token` (password grant) returns an **RS256** token with `iss`, `aud=aerotrace`, roles,
   `exp≈900s`; a protected gateway route accepts it; an invalid token is rejected `401`.
4. RBAC: a token lacking the required role gets `403` (not `401`).
5. Vehicle create → **one** `vehicle.created` event on `aerotrace.vehicle.events.v1` → **exactly one**
   audit row; a forced duplicate produces **still one** row (idempotency).
6. Jaeger shows **one trace** spanning gateway → service → Postgres with a shared `trace_id`.
7. Prometheus shows `up==1` for all four services; request counters increment after traffic.
8. `/api/v1/system/health` reports a deliberately stopped service as `degraded`.
9. `ruff`, `mypy` (strict), `bandit`, `pip-audit`, `npm audit`, and the pytest suite run with recorded
   output (no hidden high/critical findings).

---

## 4. Work packages

Ordering is dependency-driven. Each WP ends with tests + doc update before the next begins.

### WP-0 — Reconcile contradiction between docs and code
- Rewrite `docs/STATUS.md` to state the real state (broken/missing), replacing ✅ with honest markers.
- Correct `README.md` §Status.
- Add `docs/DECISIONS.md` entries for: single logical-DB Postgres topology, the chosen OTel path
  (`observability.py`, deleting `otel_middleware.py`), and the settings consolidation.
- *Deliverable:* docs that describe the repository as it actually is.

### WP-1 — Repair Docker Compose (infrastructure only)
- Replace the four-Postgres mistake with **one** `postgres` (pgvector/pg16) on `5432`, init script
  creating `identity_db`, `vehicle_db`, `audit_db`; mount `infra/postgres/init` read-only; keep
  `postgres_data` on that single service.
- Fix Redpanda command/flags; add `redpandadata/console` as its own service on `8080`.
- Add Grafana (`infra/grafana/provisioning/**`), Jaeger, OTel Collector (wired to
  `otel-collector-config.yaml`), Loki, Promtail (wired to their configs).
- Add MinIO + a bucket-init step creating `raw-telemetry`, `reports`, `documents`.
- Give every service a healthcheck; remove unused volumes or wire them.
- *Deliverable:* `docker compose config` validates; `docker compose up -d` → all healthy.

### WP-2 — Consolidate & complete `packages/shared-python`
- Delete `settings.py`; make `config.py:ServiceSettings` the single settings source; update `retry.py`.
- Delete `otel_middleware.py`; route all instrumentation through `observability.setup_tracing` /
  `install_metrics` (add a `correlation middleware` helper that binds the logging ContextVars).
- Fix `retry.py` (`import uuid`, remove import-time settings instantiation).
- Add a `security.py` with token-claims model, JWKS fetch/cache, and role-guard dependencies (used by
  gateway and services).
- Declare missing deps in `packages/shared-python/pyproject.toml`
  (`opentelemetry-instrumentation-aiokafka` only if used — otherwise drop it entirely; keep it out).
- Add `__all__`/exports and unit tests for envelope validation, topic naming, error envelope, outbox,
  idempotency.
- *Deliverable:* `uv sync` + `uv run python -c "import aerotrace_shared, aerotrace_events"` succeed;
  `pytest packages` green.

### WP-3 — Identity service (`services/identity`, :8001)
- Single source of truth: remove duplicate models from `__init__.py`; build real SQLAlchemy models on
  `aerotrace_shared.db.Base` (`users`, `roles`, `permissions`, mappings, `refresh_tokens`, `outbox_events`).
- Implement `create_app()`; wire `register_exception_handlers`, logging, metrics, tracing, health.
- Endpoints: `/oauth2/token` (`password`, `refresh_token`, `client_credentials`), `/.well-known/jwks.json`,
  `/.well-known/openid-configuration`, `/api/v1/auth/{login,logout,refresh,me,change-password}`, admin
  user/role routes. RS256 via local dev keys (`scripts/gen_dev_keys.py`).
- Rotating opaque refresh tokens (hashed), reuse detection; bootstrap admin + `svc-internal` client.
- Transactional outbox for `identity.user.*`; publisher loop.
- Add deps: `python-jose[cryptography]` **or** switch to `pyjwt` (already in shared) — pick **pyjwt** to
  avoid a second JWT lib; add `argon2-cffi`, `email-validator`.
- Alembic env + initial migration for `identity_db`.
- *Deliverable:* unit tests for hashing, token issuance/validation, refresh rotation, role guard;
  integration test for password grant + JWKS.

### WP-4 — API gateway (`apps/gateway`, :8000)
- Create `src/aerotrace_gateway/` package (none exists today).
- Routing `/api/v1/*` → identity/vehicle/audit; **no business logic, no DB**.
- RS256 JWT validation against `GATEWAY_JWKS_URL` with `kid`-keyed cache; per-route RBAC; anonymous
  allow-list (login, JWKS, discovery, health).
- Redis token-bucket rate limit (per identity), `429` + `Retry-After`; security headers; CORS allow-list;
  request-size limit; `x-request-id`/`x-correlation-id` propagation.
- `/api/v1/system/health` fan-out; `/healthz`, `/readyz`, `/metrics`, `/api/v1/openapi.json`.
- *Deliverable:* tests for 401 (no token), 403 (wrong role), 429 (limit), header propagation, health.

### WP-5 — Vehicle service (`services/vehicle`, :8002)
- Create `app.py`; real `vehicles` model on `Base`; `GET/POST/GET{id}/PATCH/DELETE` with RBAC,
  pagination (`clamp_pagination`), error envelope.
- Transactional outbox publishing `vehicle.created` / `vehicle.updated`; wire `OutboxPublisher` +
  `KafkaProducer` into lifespan startup/shutdown (replace the broken `on_event` handlers and the
  `# truncated` route, and remove the `routes.py` typo import + `OAuth2Bearer`).
- Alembic env + initial migration for `vehicle_db`.
- *Deliverable:* CRUD integration test; outbox row present after write, `published_at` set after publish.

### WP-6 — Audit service (`services/audit`, :8003)
- Create `src/aerotrace_audit/` package; `audit_events` (append-only) + own `processed_events` usage.
- Independent consumer group over `aerotrace.identity.events.v1` and `aerotrace.vehicle.events.v1`
  using `EventConsumer`; effect + `record_processed` in one transaction (idempotency).
- Read API `/api/v1/audit/events` with RBAC + pagination.
- Alembic env + initial migration for `audit_db`.
- *Deliverable:* duplicate-delivery test → exactly one audit row.

### WP-7 — Frontend shell (`apps/web`, :5173)
- Add `src/App.tsx` + router and pages: login, dashboard, vehicles, audit, admin, health.
- Typed API client already present; dashboard reads **real** gateway APIs (no hardcoded metrics);
  loading / empty / error states; `SYNTHETIC DATA — NOT FOR OPERATIONAL USE` label on data surfaces.
- *Deliverable:* `npm run build` + `npm run typecheck` pass; login → create vehicle → audit row visible.

### WP-8 — Scripts, migrations, CI, quality gates
- Add `scripts/gen_dev_keys.py`, `bootstrap.ps1`, `up.ps1`, `migrate.ps1`, `run-services.ps1`, `test.ps1`.
- Add `.github/workflows/ci.yml` running the same gates as WP-8's local commands.
- Ensure `ruff`/`mypy`/`bandit`/`pip-audit`/`npm audit` are configured and clean or triaged.

### WP-9 — Tests
- `tests/unit/**` (packages), `tests/integration/**` (DB + broker, marker `integration`),
  `tests/smoke/**` (Phase 0 end-to-end, marker `smoke`).
- Cover: auth, RBAC, vehicle CRUD, outbox publish, audit idempotency, gateway rate limit, error envelope.

---

## 5. Implementation order

```
WP-0 (docs truth)  ──►  WP-1 (compose)  ──►  WP-2 (shared pkgs)
                                                │
                                                ▼
                              WP-3 (identity) ──► WP-4 (gateway)
                                                │
                                                ▼
                              WP-5 (vehicle) ──► WP-6 (audit)
                                                │
                                                ▼
                              WP-7 (web)  ──►  WP-8 (scripts/CI) ──► WP-9 (tests)
```

Gate rule: **do not start a WP until the previous WP's tests pass.** Do not start Phase 1 until the
Phase 0 exit gate (§6) is green.

---

## 6. Verification plan (run and record actual output)

Execute in order; paste real output into `docs/STATUS.md`.

| ID | Command | Pass condition |
|---|---|---|
| V-1 | `uv sync` then `uv run python -c "import aerotrace_shared, aerotrace_events"` | resolves + imports |
| V-2 | `pwsh ./scripts/bootstrap.ps1; pwsh ./scripts/up.ps1; docker compose ps` | all healthy |
| V-3 | `docker compose exec postgres psql -U aerotrace -c "\l"` | 3 logical DBs |
| V-4 | `pwsh ./scripts/migrate.ps1` | alembic upgrades clean for all 3 |
| V-5 | start services; `GET /healthz`,`/readyz`,`/api/v1/system/health` | 200; fan-out `ok` |
| V-6 | password grant `POST /oauth2/token` | RS256 token, correct claims |
| V-7 | unauthenticated + wrong-role | `401` then `403`, error envelope |
| V-8 | vehicle create + list with token | `201` + list contains vehicle |
| V-9 | inspect `aerotrace.vehicle.events.v1` + `GET /api/v1/audit/events` | 1 event, 1 audit row |
| V-10 | redeliver same `event_id` | still 1 audit row |
| V-11 | Jaeger for `gateway`/`vehicle` | 1 multi-service trace |
| V-12 | `/metrics` + Prometheus targets | counters increment; all `UP` |
| V-13 | `logs/<svc>.jsonl` + Loki | JSON with req/corr/trace ids |
| V-14 | 130 requests | mostly 200 then `429`+`Retry-After` |
| V-15 | ruff, mypy, bandit, pip-audit, npm audit, `test.ps1` | recorded, no hidden highs |
| V-16 | `npm install; npm run build` | builds clean |

---

## 7. Documentation updates (after each WP)

- `STATUS.md`: replace claims with evidence; keep `PENDING VERIFICATION` until a command is run.
- `ROADMAP.md`: tick §2.1/§2.2 boxes only with evidence.
- `DECISIONS.md`: record the four decisions in WP-0.
- Create the missing docs referenced by README **only when their phase needs them**; for Phase 0 add
  `API.md`, `EVENT_CATALOG.md`, `DATA_MODEL.md`, `SECURITY.md`, `TESTING.md`, `DEPLOYMENT.md` with the
  real Phase 0 content, and stub `DEMO.md`/`ROI.md` as "Phase N" (clearly marked, not fabricated).

---

## 8. Risks, assumptions, rollback

- **Assumption:** Docker Desktop and `uv` are available on the host. If not, WP-1/V-2 cannot be
  executed and verification halts honestly (no fabricated results).
- **Rollback:** each WP is a small number of files; changes are additive/per-file so `git checkout`
  reverts cleanly. No destructive data operations; Postgres volume is recreated only via documented
  `docker compose down -v`.
- **Security:** no secrets committed; `secrets/` and `.env` stay git-ignored; dev keys generated locally.
- **Honesty rule:** any check that is not run stays `PENDING VERIFICATION`.

---

## 9. Explicitly out of scope

Phases 1–10 (config/BOM/genealogy, test+flight, telemetry ingestion, analytics, reports, issue/NCR/CAPA,
part life/production, simulator, AI copilot, hardening). No AI, no simulators, no Kubernetes, no
telemetry parsing in this plan. No new technology beyond ADR-approved Phase 0 stack.

---

## 10. Definition of done for this plan

Phase 0 is done when **all** of §3's criteria are evidenced in `STATUS.md`, the acceptance boxes in
`ROADMAP.md` §2.1 are ticked with evidence, `README.md` matches reality, and no fabricated capability
or number remains in the docs. Then — and only then — Phase 1 may begin.
