param([string]$ExpectedVersion)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$projectFile = Join-Path $projectRoot 'desktop\MediaWallDisplay\MediaWallDisplay.csproj'
$publishDirectory = Join-Path $projectRoot 'desktop\artifacts\win-x64'
& dotnet publish $projectFile -c Release -r win-x64 --self-contained false `
    -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:DebugType=None `
    -o $publishDirectory --nologo
if ($LASTEXITCODE -ne 0) { throw 'Desktop publish failed.' }
$executable = Join-Path $publishDirectory 'MediaWallDisplay.exe'
$check = Start-Process -FilePath $executable -ArgumentList '--self-test' -WindowStyle Hidden -PassThru -Wait
if ($check.ExitCode -ne 0) { throw 'Desktop security and window-preference checks failed.' }
$downloadDirectory = Join-Path $projectRoot 'service\downloads'
New-Item -ItemType Directory -Path $downloadDirectory -Force | Out-Null
$setup = Join-Path $downloadDirectory 'MediaWallDisplay-Setup.exe'
$productVersion = (Get-Item -LiteralPath $executable).VersionInfo.ProductVersion -split '\+', 2
if ($ExpectedVersion -and $productVersion[0] -ne $ExpectedVersion) {
    throw "Viewer version $($productVersion[0]) does not match release version $ExpectedVersion."
}
$version = $productVersion[0]
$versionParts = ($version -split '\.') -join ','
$iconPath = (Join-Path $projectRoot 'service/app_icons/favicon.ico').Replace('\', '/')
$source = Join-Path $projectRoot 'desktop/Setup/Setup.cpp'
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$toolchain = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$toolchain -or $LASTEXITCODE -ne 0) { throw 'MSVC x64 build tools are required for Windows setup.' }
$vcvars = Join-Path $toolchain 'VC/Auxiliary/Build/vcvars64.bat'
$resource = @"
#include <windows.h>
1 ICON "$iconPath"
101 RCDATA "MediaWallDisplay.exe"
1 VERSIONINFO
FILEVERSION $versionParts,0
PRODUCTVERSION $versionParts,0
FILEOS VOS_NT_WINDOWS32
FILETYPE VFT_APP
BEGIN
  BLOCK "StringFileInfo"
  BEGIN
    BLOCK "040904B0"
    BEGIN
      VALUE "FileDescription", "Media Wall Display Setup"
      VALUE "ProductName", "Media Wall Display"
      VALUE "FileVersion", "$version"
      VALUE "ProductVersion", "$version"
    END
  END
  BLOCK "VarFileInfo"
  BEGIN
    VALUE "Translation", 0x0409, 1200
  END
END
"@
$build = @"
@echo off
call "$vcvars" >nul || exit /b 1
rc.exe /nologo setup.rc || exit /b 1
cl.exe /nologo /std:c++17 /EHsc /O2 /MT /DUNICODE /D_UNICODE "$source" setup.res /Fe:MediaWallDisplay-Setup.exe /link /SUBSYSTEM:WINDOWS Advapi32.lib Shell32.lib User32.lib
"@
Push-Location $publishDirectory
try {
    Set-Content -LiteralPath setup.rc -Value $resource -Encoding ascii
    Set-Content -LiteralPath build-setup.cmd -Value $build -Encoding ascii
    & cmd.exe /d /c build-setup.cmd
    if ($LASTEXITCODE -ne 0) { throw 'Native setup build failed.' }
    $bootstrap = Join-Path $publishDirectory 'MediaWallDisplay-Setup.exe'
    $check = Start-Process -FilePath $bootstrap -ArgumentList '--self-test' -WindowStyle Hidden -PassThru -Wait
    if ($check.ExitCode -ne 0) { throw "Setup bootstrap self-test failed ($($check.ExitCode))." }
    Copy-Item -LiteralPath $bootstrap -Destination $setup -Force
} finally {
    Pop-Location
}
$hash = (Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath "$setup.sha256" -Encoding ascii -Value "$hash  MediaWallDisplay-Setup.exe"
Get-FileHash -LiteralPath $setup -Algorithm SHA256 | Select-Object Path, Hash
