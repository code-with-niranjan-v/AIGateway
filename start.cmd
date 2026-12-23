@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=py -3.12"
py -3.12 -V >nul 2>&1 || set "PY=python"
%PY% -c "import sys; assert sys.version_info[:2] == (3,12) and sys.maxsize > 2**32" >nul 2>&1
if errorlevel 1 (
    echo Install Python 3.12 x64 for Windows with the Python launcher or add it to PATH.
    goto failed
)
node -e "process.exit(['24', '26'].includes(process.versions.node.split('.')[0]) ? 0 : 1)"
if errorlevel 1 (
    echo Install Node.js 24 or 26 for Windows with npm and reopen this terminal.
    goto failed
)
if not exist ".venv\Scripts\python.exe" (
    %PY% -m venv .venv || goto failed
)
".venv\Scripts\python.exe" bootstrap.py || goto failed
".venv\Scripts\python.exe" launch.py
if errorlevel 1 goto failed
exit /b 0

:failed
echo Gateway stopped. Check the error above and README.md.
pause
exit /b 1
