@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Climate Hub - Setup
if not exist "%~dp0setup.ps1" (
    echo ERROR: setup.ps1 is missing. Extract the entire ZIP before running setup.bat.
    pause
    exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" -Fresh -DoubleClick
set "SETUP_RESULT=%ERRORLEVEL%"
if not "%SETUP_RESULT%"=="0" (
    echo Setup did not complete successfully. See the error in the setup window.
    echo Fix the problem and run setup.bat again.
    pause
)
exit /b %SETUP_RESULT%
