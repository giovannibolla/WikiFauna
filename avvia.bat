@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Prima esegui prepara.bat
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m wikichat.server
if errorlevel 1 pause
