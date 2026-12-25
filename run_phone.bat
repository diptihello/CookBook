@echo off
rem Opens My CookBook to your phone through a free secure (HTTPS) tunnel.
rem Needs APP_ACCESS_CODE in .env, because anyone with the link can reach the app while this runs.
cd /d "%~dp0"
findstr /r /b /c:"APP_ACCESS_CODE=..*" .env >nul 2>nul
if errorlevel 1 (
  echo Please put a secret code in .env first, for example: APP_ACCESS_CODE=your-secret-code
  pause
  exit /b 1
)
start "My CookBook app" cmd /k ".venv\Scripts\python.exe -m uvicorn cookbook.app:app --host 127.0.0.1 --port 8000"
echo Waiting for the app to start...
timeout /t 10 /nobreak >nul
echo.
echo Look for the https:// address below, open it on your phone, and enter your access code.
echo Close this window to stop sharing.
echo.
ssh -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 -R 80:localhost:8000 nokey@localhost.run
pause
