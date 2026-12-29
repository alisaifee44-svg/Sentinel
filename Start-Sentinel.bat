@echo off
setlocal
cd /d "%~dp0"
if /i "%SENTINEL_RUNTIME%"=="python" goto native
if exist ".venv\sentinel-ready.txt" if /i not "%SENTINEL_RUNTIME%"=="docker" goto native
where docker >nul 2>&1
if errorlevel 1 goto native
docker info >nul 2>&1
if not errorlevel 1 goto ready
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
echo Waiting for Docker Desktop to start...
for /l %%i in (1,1,40) do (
 timeout /t 3 /nobreak >nul
 docker info >nul 2>&1 && goto ready
)
echo Docker is still unavailable. Check Docker Desktop and WSL, then try again.
pause
exit /b 1
:ready
docker compose version >nul 2>&1
if errorlevel 1 (
 echo Docker Compose v2 is required. Update Docker Desktop, then try again.
 pause
 exit /b 1
)
echo Starting Sentinel AI - Services and Testing Lab...
docker compose up -d --build --wait --wait-timeout 120
if errorlevel 1 (
 echo Could not start. Check Docker Desktop, port 8080 and the output above.
 pause
 exit /b 1
)
echo User: owner
echo Private password below. Do not share or screenshot it.
docker compose exec -T sentinel cat /app/data/owner.key
echo.
echo Start with Add service. No API keys required.
echo Close this window after signing in. Monitoring continues while Docker runs.
start "" http://127.0.0.1:8080/
pause
exit /b 0

:native
echo Starting Sentinel with Python. Leave this window open while monitoring.
if exist ".venv\Scripts\python.exe" goto dependencies
py -3.12 -m venv .venv 2>nul && goto dependencies
py -3.13 -m venv .venv 2>nul && goto dependencies
python -m venv .venv || goto failed
:dependencies
if exist ".venv\sentinel-ready.txt" (
 fc /b requirements.txt .venv\sentinel-ready.txt >nul && goto launch
)
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt || goto failed
copy /y requirements.txt .venv\sentinel-ready.txt >nul
:launch
.venv\Scripts\python.exe desktop.py
if not errorlevel 1 exit /b 0
:failed
echo Check Python 3.12 or 3.13, internet during setup, and port 8080.
if not "%SENTINEL_SMOKE%"=="1" pause
exit /b 1
