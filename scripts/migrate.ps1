# AeroTrace: apply database migrations for each service.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

foreach ($service in @("identity", "vehicle", "inventory", "audit")) {
    Write-Host "Migrating $service..."
    uv run alembic -c "services/$service/alembic.ini" upgrade head
    if ($LASTEXITCODE -ne 0) { throw "Migration failed for $service" }
}

uv run python -m aerotrace_operations.migrate
if ($LASTEXITCODE -ne 0) { throw "Operations migration failed" }
Write-Host "Migrations complete."
