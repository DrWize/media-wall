param([Parameter(Mandatory=$true)][string]$Configuration)
$ErrorActionPreference = 'Stop'
$configurationPath = (Resolve-Path -LiteralPath $Configuration).Path
$runtime = Split-Path $configurationPath
$worker = Join-Path $runtime 'scripts/maintenance-worker.py'
if (!(Test-Path -LiteralPath $worker)) { throw 'Prepared maintenance runtime not found.' }
$python = (Get-Command pythonw.exe -ErrorAction Stop).Source
$taskName = 'Media Wall Maintenance'
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) { throw 'Maintenance task already exists; inspect it before replacing.' }
$arguments = '"' + $worker + '" --config "' + $configurationPath + '" run'
$action = New-ScheduledTaskAction -Execute $python -Argument $arguments -WorkingDirectory $runtime
$trigger = New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Description 'Host worker for Media Wall updates and complete recovery backups.' | Out-Null
Start-ScheduledTask -TaskName $taskName
