@echo off
cd /d "%~dp0"

echo Starting SQL Server...
docker compose up -d sqlserver
if errorlevel 1 goto error

echo Initializing database if needed...
docker compose run --rm init-db
if errorlevel 1 goto error

echo Waiting for SQL Server...

for /L %%i in (1,1,30) do (
    ".venv\Scripts\python.exe" -c "import sys; sys.path.insert(0,'src'); from database import get_connection; get_connection().close()" >nul 2>&1
    if not errorlevel 1 goto launch
    timeout /t 2 /nobreak >nul
)

goto error

:launch
echo Starting Telemetry Control...
".venv\Scripts\python.exe" src\gui.py
if errorlevel 1 goto error
exit /b 0

:error
echo Startup failed. Check Docker and project settings.
pause
exit /b 1
