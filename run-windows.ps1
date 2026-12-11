$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "Create .venv using the Windows setup steps in README.md."
}
& $python start.py
exit $LASTEXITCODE
