$projectRoot = Split-Path $PSScriptRoot -Parent
$file = Join-Path $projectRoot '.local\runtime\processes.json'
if (Test-Path $file) {
    foreach ($entry in (Get-Content $file -Raw | ConvertFrom-Json)) {
        $process = Get-Process -Id $entry.id -ErrorAction SilentlyContinue
        if ($process -and $process.StartTime.ToUniversalTime() -eq ([datetime]$entry.started).ToUniversalTime() -and $process.Path -eq $entry.path) {
            # Include the bridge's Node child, and only processes recorded by this launcher.
            & taskkill.exe /PID $entry.id /T /F | Out-Null
        }
    }
    Remove-Item -LiteralPath $file
}
Write-Output 'Prototype stopped.'
