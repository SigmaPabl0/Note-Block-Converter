@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set MNB_WINDOW_KIND=webview
set MNB_WINDOW=1
echo SCROLL TEST. Variants A G H M N E. For each one a program window opens.
echo AS SOON AS THE WINDOW APPEARS, roll the mouse wheel up and down for 3-4 seconds (as when it broke before).
echo Then wait about 10 seconds. If the page went white/black/frozen - the variant is bad. Close the window and answer.
echo Results are saved to test_scroll_results.txt
echo.
for %%V in (A G H M N E) do call :run %%V
echo.
echo Done. Please send test_scroll_results.txt and app.log.
pause
exit /b

:run
set MNB_WV_VARIANT=%1
echo ---- Variant %1 ----
".venv\Scripts\python.exe" app.py >> app.log 2>&1
choice /c YN /m "Variant %1: did the window survive the scrolling (Y = yes, N = went white/black/broke)"
if errorlevel 2 (echo %1: BAD>> test_scroll_results.txt) else (echo %1: OK>> test_scroll_results.txt)
timeout /t 2 >nul
exit /b
