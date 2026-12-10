@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
echo === Note block converter: setup ===

set PY=
for %%V in (3.11 3.12 3.10) do call :trypy %%V
if not defined PY python -c "import sys" >nul 2>&1 && set PY=python
if not defined PY goto nopython
echo Using: %PY%
%PY% --version

echo.
echo [1/4] Main environment .venv
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto fail

echo.
echo [2/4] PyTorch (CUDA 12.4; for RTX 50xx cards CUDA 12.8)
set CU=cu124
set TV=2.5.1
set CC=0
rem old drivers print an error text instead of the number: set /a turns any non-number into 0
for /f "tokens=1 delims=." %%A in ('nvidia-smi --query-gpu^=compute_cap --format^=csv^,noheader 2^>nul') do set /a CC=%%A >nul 2>&1
if %CC% GEQ 12 (set CU=cu128& set TV=2.7.1)
echo Using PyTorch %TV% (%CU%)
".venv\Scripts\python.exe" -m pip install torch==%TV% torchaudio==%TV% --index-url https://download.pytorch.org/whl/%CU%
if errorlevel 1 goto fail

echo [3/4] Demucs, librosa, mido, pynbs
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail

echo.
echo [4/4] Separate environment .venv-bp for Basic Pitch
if not exist ".venv-bp\Scripts\python.exe" %PY% -m venv .venv-bp
".venv-bp\Scripts\python.exe" -m pip install --upgrade pip
".venv-bp\Scripts\python.exe" -m pip install basic-pitch
if errorlevel 1 goto fail

echo.
echo === Check ===
".venv\Scripts\python.exe" check_env.py
echo.
echo Done. Close this window and start the program from its shortcut (or start.bat).
pause
exit /b 0

:trypy
if defined PY goto :eof
py -%1 -c "import sys" >nul 2>&1 && set PY=py -%1
goto :eof

:nopython
echo Python not found. Install Python 3.11 from python.org and run again.
pause
exit /b 1

:fail
echo.
echo SETUP ERROR. Copy the text above and send it to the chat.
pause
exit /b 1
