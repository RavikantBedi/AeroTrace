# AeroTrace engineering pilot

SYNTHETIC DATA — NOT FOR OPERATIONAL USE.

## Reproduce the demonstration

Follow the root [quick start](../README.md#quick-start-development) in PowerShell. Run the following from the repository root while all six processes are up.

```powershell
uv run pytest tests/smoke/test_engineering.py -v
```

Check for a pass. A skip means the gateway was unreachable. Each run creates a new synthetic dataset and a development Quality reviewer. The smoke client reads BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD from the shell if the development defaults were changed. Use a disposable development environment.

1. Open Flight review. Select a FLIGHT ending in -0. Under Flight comparison select its -1 partner with the same middle identifier. The solid battery trace drops to 9 V at 60 seconds. The dashed repeat stays above the example threshold.
2. Follow the linked serial number and open Issues & CAPA. Inspect the voltage investigation, corrective action, retest evidence and approval. The two analyses have four and zero excursions. Only the voltage issue was reviewed. Closing one issue does not resolve every other signal.
3. From Flight review, open Flight reports for -0. Select Generate PDF to create an evidence pack, then Download when its status is Ready. Generate again after adding evidence. Earlier PDFs remain available in Generation history. The document lists the flight, analysis, log and configuration identifiers used to assemble it.
4. In Evidence search ask “Why did the flight fail?” for each flight. The first has a recorded cause. The second lacks supporting evidence. A citation is a pointer to a record, never a certification.
5. In Production inspect the order and its lot history. Two cycles trigger the synthetic inspection limit. Open Simulator for recorded regression results and Overview for the editable savings estimate.

## Runtime and data

The gateway routes authenticated requests to the operations host on port 8005. Identity, vehicle, inventory and audit remain separate. Nine additional databases hold test, flight, telemetry, analytics, report, issue, production, simulator and ai data. Each uses engineering_records with a UUID string, kind, optional parent and natural key, state, revision, actor, timestamps and a JSON payload. Dedicated tables store samples and evidence chunks. Operations migrations are versioned separately from the four Alembic services. Development derives missing URLs from VEHICLE_DATABASE_URL. Production requires explicit URLs for each domain.

Operations defaults to two pooled connections plus one overflow connection per domain database, up to 27 connections per replica. Tune `OPERATIONS_DB_POOL_SIZE` and `OPERATIONS_DB_MAX_OVERFLOW` against the PostgreSQL connection budget for all replicas, other services and administration. Stop superseded local preview processes so their pools release connections. Database connection failures and pool timeouts return a retryable 503.

A write and its outbox event share a transaction. For event names see ENGINEERING_EVENTS in [the registry](../packages/event-schemas/src/aerotrace_events/registry.py). Topics follow aerotrace.<domain>.events.v1. Payloads carry resource_id, kind, updated_by, revision and a limited projection. Keep source records for full evidence. A telemetry.log.parsed event triggers analytics. Report and telemetry jobs use database row locks with SKIP LOCKED. Worker loops run inside operations. A crash releases outstanding locks. Transient jobs get up to three attempts. Invalid telemetry can fail immediately.

## API reference

Use /api/v1 via the gateway with a bearer token. For detailed request schemas see [operations OpenAPI](http://127.0.0.1:8005/docs). Group GET requests accept kind, parent, limit (1–100) and offset. Selectors show recent records. Use API pagination for older data.

| Group | Actions |
|---|---|
| test-campaigns | POST campaign, /plans, /cases, /runs and /runs/{id}/approve |
| flights | POST frozen snapshot reference and mission, then /{id}/checklist for PRE or POST |
| telemetry | POST raw bytes with flight_id and filename query parameters. GET /{id}/samples |
| analytics | GET /compare?before=...&after=... with analysis IDs or /{id}/baseline?by_snapshot=true |
| reports | POST analysis_id, poll the group by flight parent, GET /{id}/pdf when READY |
| issues | POST anomaly_id and name. Send revision and evidence to /{id}/advance or /{id}/approve |
| production | POST order, /{id}/check or /inspections. GET /lots/{id} or /parts/{id} |
| simulator | POST MOCK for a synthetic regression check or SITL_IMPORT for archived error measurements |
| ai | POST /documents with flight_id to index text for a flight, or /ask with flight_id and question |

The PRE checklist records an as-tested manifest hash. The POST checklist checks its installation IDs again, and telemetry uploads retain the manifest hash. If installed parts change, create a new flight for the current installation.

For a CAPA retest, create a test case with telemetry criteria and enter the retest log ID as the run evidence. For the synthetic voltage fixture, enter segment 0 through 120 seconds, 121 samples, a maximum gap of 1 second and required channel `battery`. Enter `battery,10.5,13` in the measurement limits field (volts, inclusive). Enter one line per required channel and leave one bound blank for a one-sided limit. The reviewer can approve a PASS only if every required channel has complete coverage and all samples in the segment meet the supplied limits. The system records observed minima, maxima, sample counts and violations. A waiver remains a waiver and cannot close CAPA. Closure checks the original excursion time, rule version and absence of a repeated excursion. The closure reviewer must be independent of the issue contributors and retest submitter.

Older closed issues without measured verification show **Evidence review required**. Evidence Search uses measured-verified closures for causal answers. In Flight Reports, select **Download frozen inputs** for a ready report with archived render inputs. The JSON includes the exact analysis, flight, issue and run records supplied to the PDF renderer. Its SHA-256 is stored as `inputs_sha256` on the report record and returned in the download response.

Use CSV headers or JSON objects in an array. Include increasing seconds and finite measurements. Example CSV follows.

```csv
seconds,battery,gps
0,12.3,9
1,12.1,9
2,12.0,8
```

DataFlash and ULog support selected messages only. Test new formats on synthetic fixtures. The request limit is 8 MiB and normalization accepts up to 50,000 samples. Each parse runs in a separate process with a private temporary directory and a limited environment. A 20-second wall-clock deadline terminates the child on either supported host. Linux also caps the child at 768 MiB of address space and 12 CPU seconds. Windows has no equivalent per-process memory cap in this runner. This process boundary does not implement filesystem or network sandboxing. Validate representative logs and enforce a deployment sandbox before accepting untrusted uploads. SHA-256 identifies evidence in raw-telemetry and reports. Development writes under data/generated/evidence. Production needs shared TLS storage with STORAGE_BACKEND=minio.

Reads and evidence questions require engineering:read. Other writes require domain:manage or engineering:approve for approval routes. Use synthetic data in a single trusted organization. Separate tenants and independent approvers would require additional controls. Local word hashing and pgvector search work offline. Optional EMBEDDING_BASE_URL and EMBEDDING_MODEL replace local embeddings. LLM_BASE_URL, LLM_MODEL and LLM_API_KEY enable citation ranking. Configure only trusted endpoints as they may receive evidence. The answer uses recorded evidence. There is no general model tool executor.

## Deployment and recovery

Build both Docker targets from the repository root. Use unique immutable tags and scan the actual release images before publishing.

```powershell
docker build --target backend -t aerotrace-backend:review .
docker build --target web -t aerotrace-web:review .
helm lint infra/helm
helm template review infra/helm
```

infra/helm/local.yaml deploys only web and gateway against host services on Docker Desktop. For full deployment provide managed infrastructure, migrated databases, network access, secrets aerotrace-<service> and aerotrace-signing with private.pem, mesh injection, a metrics provider and trusted ingress. Disable development bootstrap. Verify certificate enforcement and blocked plaintext, readiness, access controls, rollback and storage before serving users.

For local recovery run `uv run python scripts/recovery.py`. It creates temporary databases, restores PostgreSQL dumps, compares stable table counts, tests a Redis key and checks local file digests. This rehearsal does not produce a retained backup.

For a real recovery stop writes and workers, preserve source volumes, restore all databases to a common checkpoint in isolation and recover matching object versions. Restore the broker and consumer offsets consistently with outbox and deduplication records. Restore Redis from its own backup or invalidate sessions. Verify schema versions, object digests, audit continuity and queue lag. Run the smoke flow on an isolated copy. Reopen writes only after reconciliation. Keep the previous environment intact until validation succeeds. Record elapsed downtime and data loss. Full recovery targets remain unmeasured.
