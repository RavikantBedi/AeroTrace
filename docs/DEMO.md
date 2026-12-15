# AeroTrace — Demo

> For the current pilot see [engineering workflows and contracts](ENGINEERING.md#reproduce-the-demonstration) and [verified results](STATUS.md). The foundation notes below document earlier scope.

## Phase 0 demo

All data is synthetic. `SYNTHETIC DATA — NOT FOR OPERATIONAL USE.`

```powershell
pwsh ./scripts/bootstrap.ps1
pwsh ./scripts/up.ps1
pwsh ./scripts/migrate.ps1
pwsh ./scripts/run-services.ps1   # leave running
cd apps/web; npm install; npm run dev
```

1. Open http://localhost:5173 and sign in with `admin@aerotrace.local` / `ChangeMe-Admin-123!`.
2. Dashboard shows live platform health (identity/vehicle/audit) and counts.
3. **Vehicles** → register a vehicle (e.g. `DEMO-UAV-001`), change its status.
4. **Audit** → the `vehicle.created` / `vehicle.updated` and login events appear (event-driven trail).
5. **System health** → per-service status; **Administration** → users and the RBAC reference.

Command-line equivalent:

```powershell
$tok = Invoke-RestMethod -Method Post http://localhost:8000/oauth2/token `
  -ContentType 'application/x-www-form-urlencoded' `
  -Body 'grant_type=password&username=admin@aerotrace.local&password=ChangeMe-Admin-123!'
$h = @{ Authorization = "Bearer $($tok.access_token)" }
Invoke-RestMethod -Method Post http://localhost:8000/api/v1/vehicles -Headers $h `
  -ContentType 'application/json' -Body '{"serial_number":"DEMO-UAV-001","model":"AT-1","status":"ACTIVE"}'
Invoke-RestMethod http://localhost:8000/api/v1/audit/events -Headers $h
```

## Full digital-thread demo

Follow the [engineering demo](ENGINEERING.md#reproduce-the-demonstration) for telemetry, anomaly,
part trace, CAPA, independent review, retest comparison and PDF generation.
