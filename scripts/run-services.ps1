# AeroTrace: start the backend services on the host (one process per service).
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$services = @(
    @{ Name = "gateway";  Module = "aerotrace_gateway.main:app";  Port = 8000 },
    @{ Name = "identity"; Module = "aerotrace_identity.main:app"; Port = 8001 },
    @{ Name = "vehicle";   Module = "aerotrace_vehicle.main:app";   Port = 8002 },
    @{ Name = "audit";     Module = "aerotrace_audit.main:app";     Port = 8003 },
    @{ Name = "operations"; Module = "aerotrace_operations.main:app"; Port = 8005 },
    @{ Name = "inventory"; Module = "aerotrace_inventory.main:app"; Port = 8004 }
)

$processes = @()
foreach ($service in $services) {
    Write-Host "Starting $($service.Name) on port $($service.Port)..."
    $processes += Start-Process -PassThru -NoNewWindow -FilePath "uv" -ArgumentList @(
        "run", "uvicorn", $service.Module, "--host", "127.0.0.1", "--port", "$($service.Port)"
    )
}

Write-Host "Started $($processes.Count) services. Press Ctrl+C to stop."
try {
    $processes | Wait-Process
} finally {
    $processes | Where-Object { -not $_.HasExited } | Stop-Process -Force
}
