# Switch this Windows environment from the NVIDIA/CPU speech engine to AMD ROCm.
# Covers Radeon RX 6000 and RX 7000 cards, including the RX 7900 XT.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "The virtual environment is missing. Run .\scripts\setup.ps1 first."
}

$Cache = Join-Path $env:LOCALAPPDATA "AudioToText\cache"
New-Item -ItemType Directory -Force -Path $Cache | Out-Null

$Zip = Join-Path $Cache "rocm-python-wheels-Windows.zip"
if (-not (Test-Path $Zip)) {
    Write-Host "Downloading the AMD build of the speech engine..."
    curl.exe -L --retry 3 -o $Zip "https://github.com/OpenNMT/CTranslate2/releases/download/v4.9.2/rocm-python-wheels-Windows.zip"
}
$Wheels = Join-Path $Cache "rocm-wheels"
if (-not (Test-Path $Wheels)) {
    Expand-Archive -Path $Zip -DestinationPath $Wheels -Force
}
$EngineWheel = Get-ChildItem $Wheels -Recurse -Filter "ctranslate2-*-cp312-cp312-win_amd64.whl" | Select-Object -First 1
if (-not $EngineWheel) {
    throw "The ROCm wheel for Python 3.12 was not in $Zip"
}

$Hip = Join-Path $Cache "rocm_sdk_libraries_custom-7.2.0.dev0-py3-none-win_amd64.whl"
if (-not (Test-Path $Hip)) {
    Write-Host "Downloading the AMD math libraries..."
    curl.exe -L --retry 3 -o $Hip "https://repo.radeon.com/rocm/windows/rocm-rel-7.2/rocm_sdk_libraries_custom-7.2.0.dev0-py3-none-win_amd64.whl"
}

& $Python -m pip install --force-reinstall --no-deps $EngineWheel.FullName
& $Python -m pip install --no-deps $Hip
& $Python -c "from app.stt.compute import detect_compute; info = detect_compute(); print(info.label); raise SystemExit(0 if info.kind == 'rocm' else 1)"
Write-Host "AMD GPU support is enabled. Rebuild the exe with .\scripts\package.ps1 if you use AudioToText.exe."
