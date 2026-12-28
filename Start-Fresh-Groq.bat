@echo off
setlocal
cd /d "%~dp0"
echo Starting Sentinel with built-in Python modules...
if not exist ".venv\Scripts\python.exe" goto launcher
".venv\Scripts\python.exe" -E -S -c "import sqlite3,http.server,sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if errorlevel 1 goto launcher
".venv\Scripts\python.exe" -E -S local.py --ask-key --fresh-groq --qdrant
goto done
:launcher
py -3 -E -S -c "import sqlite3,http.server,sys;sys.exit(sys.version_info < (3,9))" >nul 2>&1
if errorlevel 1 goto plain
py -3 -E -S local.py --ask-key --fresh-groq --qdrant
goto done
:plain
python -E -S local.py --ask-key --fresh-groq --qdrant
:done
if not errorlevel 1 exit /b
echo Please check the Python error above. This launcher requires Python 3.9+ with SQLite.
pause
