@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Run setup_windows.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import webview" >nul 2>&1 || (
  echo First start: installing the window component, please wait...
  ".venv\Scripts\python.exe" -m pip install pywebview
)
wscript "%~dp0start.vbs"
