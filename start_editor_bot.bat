@echo off
setlocal
cd /d "%~dp0" || goto missing
set "EDITOR_BAT_V=9.33-dev"
set "PYTHONUTF8=1"
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%LOCALAPPDATA%\Programs\Ollama;%PATH%"
if not exist "updater.py" goto missing
if not exist "engine_bridge.py" goto missing
py -3.12 -I -c "import sys; sys.exit(sys.version_info[:2] != (3,12))" >nul 2>&1
if errorlevel 1 goto fallback
py -3.12 -I updater.py %*
goto result
:fallback
python -I -c "import sys; sys.exit(sys.version_info[:2] != (3,12))" >nul 2>&1
if errorlevel 1 goto nopython
python -I updater.py %*
:result
if "%errorlevel%"=="0" exit /b 0
goto failed
:missing
echo Extract the entire EditorAI ZIP first. Keep both batch files alongside updater.py and engine_bridge.py.
goto failed
:nopython
echo Install 64-bit Python 3.12 from python.org with the Windows py launcher.
:failed
echo EditorAI stopped. See the error above. This window stays open for two minutes.
timeout /t 120 >nul 2>nul
exit /b 1
