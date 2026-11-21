<#
.SYNOPSIS
Updates Media Wall on the configured native guest using a verified source release.
.DESCRIPTION
Shows available release packages and matching recovery backups when Package is omitted.
ValidateOnly checks the local archive without SSH or deployment changes.
SetAddress saves a new IP address or hostname for future runs.
#>
[CmdletBinding()]
param(
    [string]$Package,
    [string]$RestoreBackup,
    [string]$SetAddress,
    [switch]$ListVersions,
    [switch]$ValidateOnly
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $pythonPath)) {
    $pythonPath = (Get-Command python -ErrorAction Stop).Source
}
$arguments = @((Join-Path $PSScriptRoot 'update-lxc.py'))
if ($Package) { $arguments += @('--package', $Package) }
if ($RestoreBackup) { $arguments += @('--restore', $RestoreBackup) }
if ($PSBoundParameters.ContainsKey('SetAddress')) { $arguments += "--set-address=$SetAddress" }
if ($ListVersions) { $arguments += '--list' }
if ($ValidateOnly) { $arguments += '--validate-only' }
& $pythonPath @arguments
exit $LASTEXITCODE
