@echo off
setlocal
cd /d "%~dp0"
if not exist windows_prerequisites.py goto missing
where winget >nul 2>&1
if errorlevel 1 goto nowinget
py -3.12 -I -c "import sys,struct; sys.exit(sys.version_info[:2] != (3,12) or struct.calcsize('P') != 8)" >nul 2>&1
if not errorlevel 1 goto runpy
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" goto runlocal
echo Installing Python 3.12 64-bit using Windows Package Manager...
winget install --id Python.Python.3.12 --exact --source winget --architecture x64 --silent --disable-interactivity --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto pythonfail
py -3.12 -I -c "import sys,struct; sys.exit(sys.version_info[:2] != (3,12) or struct.calcsize('P') != 8)" >nul 2>&1
if not errorlevel 1 goto runpy
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" goto runlocal
goto pythonfail
:runpy
py -3.12 -I windows_prerequisites.py --install
goto result
:runlocal
"%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -I windows_prerequisites.py --install
goto result
:result
if errorlevel 1 goto failed
echo Prerequisites checked. Run setup_editor_bot.bat for the managed build and Telegram pairing.
pause
exit /b 0
:missing
echo Extract all project files before running this installer.
goto failed
:nowinget
echo Windows Package Manager is unavailable. Install or repair Microsoft App Installer, then retry.
goto failed
:pythonfail
echo Python 3.12 64-bit could not be located. Check WinGet output and retry after opening a new terminal.
:failed
pause
exit /b 1
