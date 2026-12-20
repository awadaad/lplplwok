@echo off
setlocal
cd /d "%~dp0"
if not exist start_editor_bot.bat (
  echo Extract the entire ZIP into a folder before running setup.
  timeout /t 120 >nul 2>nul
  exit /b 1
)
call start_editor_bot.bat setup
if errorlevel 1 exit /b 1
echo Setup complete. Starting EditorAI now.
call start_editor_bot.bat
exit /b %errorlevel%
