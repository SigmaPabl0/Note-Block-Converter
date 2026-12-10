@echo off
for %%V in (3.11 3.12 3.10) do py -%%V -c "import sys" >nul 2>&1 && exit /b 0
python -c "import sys" >nul 2>&1 && exit /b 0
exit /b 1
