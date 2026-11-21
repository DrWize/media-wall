@echo off
setlocal
where pwsh.exe >nul 2>nul
if errorlevel 1 (
  powershell.exe -NoProfile -File "%~dp0scripts\update-lxc.ps1" %*
) else (
  pwsh.exe -NoProfile -File "%~dp0scripts\update-lxc.ps1" %*
)
set "MW_EXITCODE=%ERRORLEVEL%"
echo.
pause
exit /b %MW_EXITCODE%
