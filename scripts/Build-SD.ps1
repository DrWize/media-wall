$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$pio = Join-Path $projectRoot '.venv\Scripts\pio.exe'
Push-Location $projectRoot
try {
    & $python scripts/prepare-sd-build.py
    if ($LASTEXITCODE -ne 0) { throw 'Preparing the SD firmware failed' }
    & $pio run -d .local/openhasp -e waveshare-esp32-s3-touch-lcd-7
    if ($LASTEXITCODE -ne 0) { throw 'SD firmware build failed' }
} finally { Pop-Location }
