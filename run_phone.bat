@echo off
rem Opens My CookBook to your phone through a free secure (HTTPS) tunnel.
rem The app refuses to start without a strong APP_ACCESS_CODE in .env, and this script only opens
rem the tunnel after checking the running app really demands the code.
setlocal enabledelayedexpansion
cd /d "%~dp0"
set REQUIRE_ACCESS_CODE=1
start "My CookBook app" cmd /k ".venv\Scripts\python.exe -m uvicorn cookbook.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers"
echo Waiting for the app to start...
set STATUS=
for /l %%i in (1,1,30) do (
  if not "!STATUS!"=="401" (
    timeout /t 2 /nobreak >nul
    for /f %%s in ('curl -s -o nul -w "%%{http_code}" http://127.0.0.1:8000/capabilities') do set STATUS=%%s
  )
)
if not "!STATUS!"=="401" (
  echo The app did not start asking for the access code. NOT opening the tunnel.
  echo Check that .env has APP_ACCESS_CODE with at least 10 characters.
  taskkill /FI "WINDOWTITLE eq My CookBook app*" /T /F >nul 2>nul
  pause
  exit /b 1
)
echo.
echo The app is asking for the access code. Opening the tunnel.
echo Look for the https:// address below, open it on your phone, and enter your access code.
echo Close this window to stop sharing.
echo.
ssh -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -R 80:localhost:8000 nokey@localhost.run
taskkill /FI "WINDOWTITLE eq My CookBook app*" /T /F >nul 2>nul
pause
