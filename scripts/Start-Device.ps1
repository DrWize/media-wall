$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$config = Join-Path $projectRoot 'config\device.json'
if (!(Test-Path $config)) {
    Copy-Item (Join-Path $projectRoot 'config\device.example.json') $config
    throw 'Created config\device.json. Confirm the hostname and run this script again.'
}
& $python (Join-Path $PSScriptRoot 'bridge.py') --device
