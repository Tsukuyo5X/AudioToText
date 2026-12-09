# Create a local virtual environment and install AudioToText.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Resolve-Python {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
        if ($LASTEXITCODE -eq 0) {
            return @{ Exe = "py"; Args = @("-3") }
        }
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notmatch "WindowsApps") {
        & python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
        if ($LASTEXITCODE -eq 0) {
            return @{ Exe = "python"; Args = @() }
        }
    }
    throw "Python 3.10 or newer is required. Install it from https://www.python.org/downloads/ and enable Add python.exe to PATH. The Microsoft Store alias does not include a real Python runtime."
}

$Python = Resolve-Python
Write-Host "Using $($Python.Exe) $($Python.Args -join ' ')"
$Exe = $Python.Exe
$Prefix = $Python.Args
& $Exe @Prefix -m venv .venv
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $Root "requirements.txt")
& $VenvPython -m app --check
Write-Host ""
Write-Host "Setup complete. Start the app with:  .\scripts\run.ps1"
