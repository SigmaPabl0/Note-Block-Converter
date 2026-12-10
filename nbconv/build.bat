@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
if "%~1"=="" goto usage
".venv\Scripts\python.exe" build.py %*
echo.
pause
exit /b 0
:usage
echo Drag out\TRACK\score.json onto build.bat
pause
