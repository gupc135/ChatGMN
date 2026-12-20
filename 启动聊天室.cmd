@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0ChatGMN.exe" (
  start "" "%~dp0ChatGMN.exe"
  exit /b
)
where pythonw >nul 2>nul
if not errorlevel 1 (
  start "" pythonw -B -X utf8 -m chatroom
) else (
  python -B -X utf8 -m chatroom
  if errorlevel 1 pause
)
