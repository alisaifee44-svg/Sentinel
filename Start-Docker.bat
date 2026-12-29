@echo off
setlocal
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 (
 echo Start Docker Desktop first, then reopen this launcher.
 pause
 exit /b 1
)
set SENTINEL_WASITAI=1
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
echo Close this window after signing in. Monitoring continues while Docker runs.
start "" http://127.0.0.1:8080/
pause
