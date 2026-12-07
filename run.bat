@echo off
rem Start FinPulse in one step: database -> migrations -> server -> client.
rem   run.bat            web client
rem   run.bat desktop    client in a Flet window
rem   run.bat server     database + server only
cd /d "%~dp0"

if not exist "server\.venv\Scripts\python.exe" (
    echo Creating server virtual environment...
    python -m venv server\.venv || goto :error
)
echo Checking server dependencies...
"server\.venv\Scripts\python.exe" -m pip install -q -r server\requirements.txt || goto :error

"server\.venv\Scripts\python.exe" scripts\dev.py %*
goto :eof

:error
echo.
echo Something went wrong. Check that Python is installed and you are online.
pause
