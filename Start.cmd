@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0runtime\recorder.key" goto check_python
echo Run Install.cmd first.
pause
exit /b 1

:check_python
where py.exe >nul 2>nul
if not errorlevel 1 goto use_py
where python.exe >nul 2>nul
if not errorlevel 1 goto use_python
echo Python 3 was not found. See README.md for setup instructions.
pause
exit /b 1

:use_py
py.exe -3 "%~dp0recorder_bridge.py" "%~dp0runtime\recorder.key"
exit /b %errorlevel%

:use_python
python.exe "%~dp0recorder_bridge.py" "%~dp0runtime\recorder.key"
exit /b %errorlevel%
