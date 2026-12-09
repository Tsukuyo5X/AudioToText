# Start AudioToText from the project virtual environment.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    throw "The virtual environment is missing. Run .\scripts\setup.ps1 first."
}
Set-Location $Root
& $VenvPython -m app @args
