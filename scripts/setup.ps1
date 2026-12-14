# One-command local setup for Windows (PowerShell).
#   scripts\setup.ps1          install deps, create .env, start Postgres
#   scripts\setup.ps1 -Demo    also seed demo data and run the whole pipeline (no API keys needed)
# Use -SkipDocker to run against a Postgres you already have (DATABASE_URL in .env).
param([switch]$Demo, [switch]$SkipDocker)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

function Run([scriptblock]$cmd) { & $cmd; if ($LASTEXITCODE -ne 0) { throw "Command failed: $cmd" } }

# The pinned dependencies (MLflow 2.16.2, pyarrow) only build on Python 3.11/3.12.
$pyCmd = $null
foreach ($v in "3.11", "3.12") {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py "-$v" -c "import sys" 2>$null
        if ($LASTEXITCODE -eq 0) { $pyCmd = @("py", "-$v"); break }
    }
}
if (-not $pyCmd -and (Get-Command python -ErrorAction SilentlyContinue)) {
    & python -c "import sys; sys.exit(0 if (3, 11) <= sys.version_info[:2] <= (3, 12) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $pyCmd = @("python") }
}
if (-not $pyCmd) { throw "Python 3.11 or 3.12 is required (3.13+ cannot build the pinned dependencies)" }
if (-not $SkipDocker -and -not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker Desktop is required (or pass -SkipDocker to use your own Postgres)"
}

Write-Host "==> Python environment"
if (-not (Test-Path .venv)) { Run { & $pyCmd[0] $pyCmd[1..($pyCmd.Length - 1)] -m venv .venv } }
$py = ".\.venv\Scripts\python.exe"
Run { & $py -m pip install -q --upgrade pip }
Run { & $py -m pip install -q -r requirements.txt dbt-postgres }

Write-Host "==> Config"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
if (-not (Test-Path warehouse\dbt_project\profiles.yml)) {
    Copy-Item warehouse\dbt_project\profiles.yml.example warehouse\dbt_project\profiles.yml
}

if (-not $SkipDocker) {
    Write-Host "==> Postgres (Docker)"
    Run { docker compose up -d --wait postgres }
}

if ($Demo) {
    Write-Host "==> Demo pipeline"
    $env:PYTHONPATH = (Get-Location).Path
    Run { & $py -m scripts.seed_demo_data }
    Push-Location warehouse\dbt_project
    Run { & "..\..\.venv\Scripts\dbt.exe" run }
    Run { & "..\..\.venv\Scripts\dbt.exe" test }
    Pop-Location
    Run { & $py -m analytics.trend_features }
    Run { & $py -m analytics.forecast }
    Run { & $py -m monitoring.drift_check }
    Run { & $py -m rag.embed }
    Write-Host "`nDone. Start the dashboard with:  .\.venv\Scripts\streamlit run dashboard\app.py"
} else {
    Write-Host "`nDone. Next: add your keys to .env, activate with .venv\Scripts\activate, then run: python -m ingestion.flows"
    Write-Host "Or run scripts\setup.ps1 -Demo to try everything on demo data."
}
