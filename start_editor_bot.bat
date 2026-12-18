@echo off
setlocal
cd /d "%~dp0"
set "EDITOR_BAT_V=9.27-dev"
set "PYTHONUTF8=1"
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%LOCALAPPDATA%\Programs\Ollama;%PATH%"
py -3.12 -I updater.py %*
if errorlevel 1 (
  echo EditorAI did not start. Check UPDATES.md and the message above.
  if "%~1"=="" pause
  exit /b 1
)
