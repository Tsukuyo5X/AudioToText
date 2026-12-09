# Build the Windows application exe and the MSI installer.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "The virtual environment is missing. Run .\scripts\setup.ps1 first."
}

& $Python -m pip install --upgrade pyinstaller
& $Python (Join-Path $Root "packaging\windows\make_icon.py")
& $Python -m PyInstaller (Join-Path $Root "packaging\audiototext.spec") --noconfirm --clean

$Built = Join-Path $Root "dist\AudioToText.exe"
if (-not (Test-Path $Built)) {
    throw "PyInstaller did not write $Built"
}

$Release = Join-Path $Root "release\windows"
New-Item -ItemType Directory -Force -Path $Release | Out-Null
Copy-Item $Built (Join-Path $Release "AudioToText.exe") -Force
& $Python (Join-Path $Root "packaging\windows\build_msi.py")

Write-Host ""
Write-Host "Windows packages:"
Write-Host "  $Release\AudioToText.exe"
Write-Host "  $Release\AudioToText.msi"
