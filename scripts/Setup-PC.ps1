$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $projectRoot
if (!(Test-Path '.venv\Scripts\python.exe')) {
    & py -3.12 -m venv .venv
    if ($LASTEXITCODE) { throw 'Python 3.12 environment creation failed' }
}
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Python dependency installation failed' }
if (!(Test-Path 'C:\msys64\mingw64\include\SDL2\SDL.h')) {
    & C:\msys64\usr\bin\pacman.exe -S --needed --noconfirm mingw-w64-x86_64-SDL2
    if ($LASTEXITCODE) { throw 'SDL2 installation failed' }
}
$revision='e896407c5ecc81299b90ab0e0e9ba0d41dddc1ba'
if (!(Test-Path '.local\openhasp\.git')) {
    & git clone --recursive https://github.com/HASwitchPlate/openHASP.git .local/openhasp
    if ($LASTEXITCODE) { throw 'openHASP clone failed' }
    & git -C .local/openhasp checkout $revision
    if ($LASTEXITCODE) { throw 'Pinned revision checkout failed' }
    & git -C .local/openhasp submodule update --init --recursive
    if ($LASTEXITCODE) { throw 'Submodule checkout failed' }
}
$actual = & git -C .local/openhasp rev-parse HEAD
if ($actual -ne $revision) { throw 'Existing checkout differs from the tested revision; inspect before rebuilding.' }
& $PSScriptRoot\Build-PC.ps1
