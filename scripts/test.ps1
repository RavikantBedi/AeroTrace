# AeroTrace: run the test suite plus quality gates.
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== pytest =="
uv run pytest

Write-Host "== ruff =="
uv run ruff check .

Write-Host "== mypy =="
uv run mypy .

Write-Host "== bandit =="
uv run bandit -c pyproject.toml -r packages services apps -q

Write-Host "All gates executed."
