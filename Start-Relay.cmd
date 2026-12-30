@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv || goto fail
)
".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt -r ai-layer\requirements.txt || goto fail
".venv\Scripts\python.exe" run_relay.py || goto fail
exit /b 0
:fail
echo Setup or startup failed. Check the message above.
pause
exit /b 1
