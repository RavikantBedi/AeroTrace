# AeroTrace bootstrap: create .env, secrets/ and development RSA keys.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example (git-ignored)."
} else {
    Write-Host ".env already exists; leaving it untouched."
}

New-Item -ItemType Directory -Force -Path "secrets", "logs" | Out-Null

Write-Host "Generating development RSA keys..."
uv run python scripts/gen_dev_keys.py

Write-Host "Bootstrap complete."
