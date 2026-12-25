$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
$ruff = Join-Path (Get-Location) '.venv\Scripts\ruff.exe'
if (-not (Test-Path $python) -or -not (Test-Path $ruff)) {
    throw 'Python virtual environment or Ruff is missing.'
}
& $ruff check agent_core tests
if ($LASTEXITCODE -ne 0) { throw 'Ruff check failed.' }
& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'Pytest failed.' }
Write-Host 'PASS agent checks'
