@echo off
setlocal
cd /d "%~dp0" || goto failed
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%LOCALAPPDATA%\Programs\Ollama;%LOCALAPPDATA%\Programs\Python\Python312;%PATH%"
if not exist pilot.py goto failed
if not exist SHA256SUMS goto failed
py -3.12 -I -c "import struct,sys; sys.exit(struct.calcsize('P') != 8)" >nul 2>&1
if errorlevel 1 goto fallback
py -3.12 -I -B pilot.py
goto result
:fallback
python -I -B pilot.py
:result
if not errorlevel 1 exit /b 0
:failed
echo Check the error above. Extract the full ZIP, run install_prerequisites.bat and stop any existing bot.
pause
exit /b 1
