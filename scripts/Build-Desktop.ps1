$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$projectFile = Join-Path $projectRoot 'desktop\MediaWallDisplay\MediaWallDisplay.csproj'
$publishDirectory = Join-Path $projectRoot 'desktop\artifacts\win-x64'
& dotnet publish $projectFile -c Release -r win-x64 --self-contained true `
    -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:EnableCompressionInSingleFile=true -p:DebugType=None `
    -o $publishDirectory --nologo
if ($LASTEXITCODE -ne 0) { throw 'Desktop publish failed.' }
$executable = Join-Path $publishDirectory 'MediaWallDisplay.exe'
$check = Start-Process -FilePath $executable -ArgumentList '--self-test' -WindowStyle Hidden -PassThru -Wait
if ($check.ExitCode -ne 0) { throw 'Desktop security and window-preference checks failed.' }
$downloadDirectory = Join-Path $projectRoot 'service\downloads'
New-Item -ItemType Directory -Path $downloadDirectory -Force | Out-Null
$setup = Join-Path $downloadDirectory 'MediaWallDisplay-Setup.exe'
Copy-Item -LiteralPath $executable -Destination $setup -Force
Get-FileHash -LiteralPath $setup -Algorithm SHA256 | Select-Object Path, Hash
