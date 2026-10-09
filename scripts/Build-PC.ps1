$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$source = Join-Path $projectRoot '.local\openhasp'
$env:PATH = "$projectRoot\.venv\Scripts;C:\msys64\mingw64\bin;$env:PATH"
& $python (Join-Path $PSScriptRoot 'prepare-build.py')
if ($LASTEXITCODE) { throw 'Build preparation failed' }
Push-Location $source
try {
    & $python -m platformio run -e windows_sdl_64bits *> build-portrait.log
    if ($LASTEXITCODE) { Get-Content build-portrait.log -Tail 35; throw 'openHASP build failed' }
    Get-Content build-portrait.log -Tail 5
} finally { Pop-Location }
