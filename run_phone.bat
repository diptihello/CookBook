@echo off
rem Opens My CookBook to your phone through a free secure (HTTPS) tunnel.
rem Safety checks before anything is shared:
rem   1. Port 8000 must be free, so we know the app we talk to is the one started here.
rem   2. The app refuses to start without a strong APP_ACCESS_CODE in .env.
rem   3. The tunnel opens only after this new app answers 401 (code required) AND proves it is this
rem      run, by sending back the random LAUNCH_ID given to it.
setlocal enabledelayedexpansion
cd /d "%~dp0"

netstat -ano | findstr /r /c:":8000 .*LISTENING" >nul
if not errorlevel 1 (
  echo Port 8000 is already in use. Close the other copy of the app first, then run this again.
  pause
  exit /b 1
)

set REQUIRE_ACCESS_CODE=1
set LAUNCH_ID=%RANDOM%%RANDOM%%RANDOM%%RANDOM%
set HEADFILE=%TEMP%\cookbook_probe_%LAUNCH_ID%.txt
start "My CookBook app" cmd /k ".venv\Scripts\python.exe -m uvicorn cookbook.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers"
echo Waiting for the app to start...

set READY=
for /l %%i in (1,1,30) do (
  if not "!READY!"=="1" (
    ping -n 3 127.0.0.1 >nul
    del "!HEADFILE!" >nul 2>nul
    curl -s -m 3 -D "!HEADFILE!" -o nul http://127.0.0.1:8000/capabilities
    if exist "!HEADFILE!" (
      findstr /b /c:"HTTP/" "!HEADFILE!" | findstr /c:" 401" >nul && findstr /i /c:"X-Launch-Id: !LAUNCH_ID!" "!HEADFILE!" >nul && set READY=1
    )
  )
)
del "!HEADFILE!" >nul 2>nul

if not "!READY!"=="1" (
  echo The app did not start the way it should: it must ask for the access code and be this run.
  echo NOT opening the tunnel. Check that .env has APP_ACCESS_CODE with a random code of 12 or more characters.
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
