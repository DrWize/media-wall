param([switch]$Live, [switch]$Preview)

if ($Live -and $Preview) { throw 'Choose either -Live or -Preview.' }
$activeDeployment = Join-Path $PSScriptRoot '.local/lifecycle/media-wall-platform-preview/active.json'
if (!(Test-Path -LiteralPath $activeDeployment)) { $activeDeployment = Join-Path $PSScriptRoot '.local/maintenance-host/compose.json' }
if (Test-Path -LiteralPath $activeDeployment) {
    if (Test-Path -LiteralPath (Join-Path (Split-Path $activeDeployment) 'operation.lock')) { throw 'A lifecycle operation is running; wait before starting.' }
    # Lifecycle upgrades pin an immutable image; never rebuild over that selection.
    if ($Live -or $Preview) {
        $deployment = Get-Content -LiteralPath $activeDeployment -Raw | ConvertFrom-Json
        $deployment.services.preview.command = @($deployment.services.preview.command | Where-Object { $_ -ne '--preview-only' })
        if ($Preview) { $deployment.services.preview.command += '--preview-only' }
        [System.IO.File]::WriteAllText($activeDeployment, ($deployment | ConvertTo-Json -Depth 100), [System.Text.UTF8Encoding]::new($false))
    }
    docker compose -p media-wall-platform-preview -f $activeDeployment up -d --no-build --pull never
    if ($LASTEXITCODE) { throw 'Starting the pinned deployment failed.' }
    return
}

if ($Live) {
    docker compose -f deploy/docker/compose.yaml -f deploy/docker/compose.live.yaml up -d --build
} else {
    docker compose -f deploy/docker/compose.yaml up -d --build
}
if ($LASTEXITCODE) { throw 'Starting Media Wall failed.' }
