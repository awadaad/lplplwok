@echo off
setlocal
cd /d "%~dp0"
set "EDITOR_BAT_V=9.24-dev"
set "PYTHONUTF8=1"
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%LOCALAPPDATA%\Programs\Ollama;%PATH%"
if exist ".venv\Scripts\python.exe" goto dependencies
py -3.12 -m venv .venv && goto dependencies
winget install -e --id Python.Python.3.12 --scope user || goto error
"%LOCALAPPDATA%\Programs\Python\Python312\python.exe" -m venv .venv || goto error
:dependencies
where ffmpeg >nul 2>nul || winget install -e --id Gyan.FFmpeg || goto error
where deno >nul 2>nul || winget install -e --id DenoLand.Deno || goto error
where ollama >nul 2>nul || winget install -e --id Ollama.Ollama || goto error
if exist ".venv\ready-924" goto start
.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124 || goto error
.venv\Scripts\python.exe -m pip install -r windows.txt || goto error
.venv\Scripts\python.exe -m pip check || goto error
echo installed>.venv\ready-924
:start
.venv\Scripts\python.exe launch.py
if errorlevel 42 exit /b
if errorlevel 3 goto start
if errorlevel 1 goto error
exit /b
:error
echo Startup failed. Check output above. Reopen after new tools enter PATH.
pause
exit /b 1
