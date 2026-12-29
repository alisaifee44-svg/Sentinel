@echo off
setlocal
cd /d "%~dp0"
where docker >nul 2>&1
if errorlevel 1 (
 echo Install Docker Desktop for Windows first, then reopen Start-Sentinel.bat.
 pause
 exit /b 1
)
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
set "SENTINEL_WASITAI=1"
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
echo Use Connections in Services to set up optional Groq and Qdrant access.
echo Close this window after signing in. Monitoring continues while Docker runs.
start "" http://127.0.0.1:8080/
pause
