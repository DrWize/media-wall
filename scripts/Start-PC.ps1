$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$runtime = Join-Path $projectRoot '.local\runtime'
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$exe = Join-Path $projectRoot '.local\openhasp\.pio\build\windows_sdl_64bits\program.exe'
if (!(Test-Path $exe)) { throw 'Run scripts\Build-PC.ps1 first.' }
$pidFile = Join-Path $runtime 'processes.json'
if (Test-Path $pidFile) {
    $saved = Get-Content $pidFile -Raw | ConvertFrom-Json
    foreach ($entry in $saved) {
        $running = Get-Process -Id $entry.id -ErrorAction SilentlyContinue
        if ($running -and $running.StartTime.ToUniversalTime() -eq ([datetime]$entry.started).ToUniversalTime()) {
            throw 'The prototype is already running. Use scripts\Stop-PC.ps1 first.'
        }
    }
}
& $python (Join-Path $PSScriptRoot 'bridge.py') --prepare
if ($LASTEXITCODE) { throw 'Configuration preparation failed' }
# Local MQTT credentials are untracked and readable only by the current user and SYSTEM.
& icacls.exe $runtime /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(OI)(CI)F" 'SYSTEM:(OI)(CI)F' | Out-Null
$cfg = Get-Content (Join-Path $projectRoot 'config\prototype.json') -Raw | ConvertFrom-Json
$bridge = Start-Process -FilePath $python -ArgumentList @('-u', ('"' + (Join-Path $PSScriptRoot 'bridge.py') + '"')) -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $runtime 'bridge.log') -RedirectStandardError (Join-Path $runtime 'bridge-error.log') -PassThru
# This is the interactive display the user requested; it must be visible.
$display = Start-Process -FilePath $exe -ArgumentList @('--quiet','--width',$cfg.width,'--height',$cfg.height,'--config',('"'+$runtime+'"')) -WorkingDirectory $runtime -PassThru
@($bridge,$display) | ForEach-Object { @{id=$_.Id; started=$_.StartTime.ToUniversalTime().ToString('o'); path=$_.Path} } | ConvertTo-Json | Set-Content $pidFile
Write-Output "Portrait prototype started at $($cfg.width)x$($cfg.height)."
