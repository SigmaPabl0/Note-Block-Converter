@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
if "%~1"=="" goto usage
".venv\Scripts\python.exe" pipeline.py %*
echo.
pause
exit /b 0
:usage
echo Usage: run.bat track.mp3 [--no-separate] [--vocals] [--tps 10] [--stretch auto]
echo Or just drag an mp3 file onto run.bat
pause
exit /b 1
