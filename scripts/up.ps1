# AeroTrace: start the development infrastructure and wait for health.
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "Waiting for infrastructure to become healthy..."
docker compose up -d --wait
if ($LASTEXITCODE -ne 0) { throw "Infrastructure failed readiness" }
docker compose exec -T redpanda rpk cluster config set default_topic_partitions 3
if ($LASTEXITCODE -ne 0) { throw "Could not configure topic defaults" }
docker compose ps
