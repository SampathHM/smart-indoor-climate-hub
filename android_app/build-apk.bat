@echo off
setlocal
cd /d "%~dp0"
title Climate Hub V10 - Android APK Builder
if not exist "build-apk.ps1" (
  echo ERROR: build-apk.ps1 is missing. Extract the entire Android folder.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build-apk.ps1"
set "BUILD_RC=%ERRORLEVEL%"
if not "%BUILD_RC%"=="0" (
  echo.
  echo Build failed with exit code %BUILD_RC%. Check the error above.
  pause
  exit /b %BUILD_RC%
)
if not exist "app\build\outputs\apk\debug\app-debug.apk" (
  echo ERROR: Expected APK was not found.
  pause
  exit /b 1
)
echo.
echo APK build completed successfully.
explorer.exe "%~dp0app\build\outputs\apk\debug"
pause
exit /b 0
