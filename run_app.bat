@echo off
rem Starts My CookBook at http://127.0.0.1:8000 (uses python -m, not the uvicorn.exe launcher).
cd /d "%~dp0"
".venv\Scripts\python.exe" -m uvicorn cookbook.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers
pause
