$activeDeployment = Join-Path $PSScriptRoot '.local/lifecycle/media-wall-platform-preview/active.json'
if (!(Test-Path -LiteralPath $activeDeployment)) { $activeDeployment = Join-Path $PSScriptRoot '.local/maintenance-host/compose.json' }
if (Test-Path -LiteralPath $activeDeployment) {
    if (Test-Path -LiteralPath (Join-Path (Split-Path $activeDeployment) 'operation.lock')) { throw 'A lifecycle operation is running; wait before stopping.' }
    docker compose -p media-wall-platform-preview -f $activeDeployment stop preview
} else {
    docker compose -f deploy/docker/compose.yaml stop preview
}
if ($LASTEXITCODE) { throw 'Stopping Media Wall failed.' }
