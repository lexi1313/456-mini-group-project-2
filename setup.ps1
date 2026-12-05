# No-Docker setup for Windows PowerShell: creates a venv, installs deps, runs the
# app on http://localhost:8000. The database is created and seeded on first start.
# If scripts are blocked, run:  powershell -ExecutionPolicy Bypass -File .\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }

if (-not (Test-Path ".venv")) {
    & $py -m venv .venv
}
$venvPython = Join-Path ".venv" "Scripts\python.exe"
& $venvPython -m pip install --upgrade pip | Out-Null
& $venvPython -m pip install -r requirements.txt

Write-Host "Starting JABA Inventory Tracker on http://localhost:8000 (Ctrl+C to stop)"
& $venvPython run.py
