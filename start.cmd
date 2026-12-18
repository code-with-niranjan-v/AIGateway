@echo off
setlocal
where wsl.exe >nul 2>&1
if errorlevel 1 (
    echo Install WSL 2 with Ubuntu first. See README.md.
    pause
    exit /b 1
)
wsl.exe --cd "%~dp0." --exec bash -lc "exec bash ./start"
set "result=%errorlevel%"
if not "%result%"=="0" (
    echo Startup stopped. Check the error above and the Windows instructions in README.md.
    pause
)
exit /b %result%
