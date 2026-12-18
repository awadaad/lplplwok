@echo off
setlocal
cd /d "%~dp0"
set "EDITOR_BAT_V=9.28-dev"
set "PYTHONUTF8=1"
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%LOCALAPPDATA%\Programs\Ollama;%PATH%"
py -3.12 -I -c "import sys; sys.exit(sys.version_info[:2] != (3,12))" >nul 2>&1
if errorlevel 1 (
  echo Install Python 3.12 with the Windows py launcher and reopen this file.
  if "%~1"=="" pause
  exit /b 1
)
py -3.12 -I updater.py %*
if errorlevel 1 (
  echo EditorAI did not start. Check UPDATES.md and the message above.
  if "%~1"=="" pause
  exit /b 1
)
