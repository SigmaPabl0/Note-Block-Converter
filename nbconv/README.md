# mp3 -> Minecraft note block converter

Normal use: run the installer `nbconv_Setup.exe` and start the program from its desktop shortcut.

Manual use:
1. `setup_windows.bat` - once (downloads PyTorch with CUDA, Demucs, Basic Pitch).
2. `start.bat` - opens the program window without a console (everything works offline, on this computer only). Closing the window ends the program. If something does not start: `start_debug.bat` shows a console; without a console, errors are written to `app.log`.
   The window component (WebView2) can occasionally crash on some PCs (white or black window). The program notices this within ~12 s and restarts itself; if a task is running, it continues in an Edge app window instead. `window_failed.flag` (created in that case) makes the next starts use Edge; delete it to use the normal window again. Options (environment variables): `MNB_WINDOW_KIND` = webview | edge | browser, `MNB_WV_VARIANT` (window rendering variants, see `test_window.bat`).
3. In the window: choose an mp3, a genre profile (or "detect automatically"), press "Recognize and build".
   Result: a `.litematic` schematic (for Litematica), a build map and an `.nbs` file for listening.

The command files remain for advanced users: `run.bat` (recognition), `build.bat` (schematic build), `calibrate.bat` (instrument ranges).
Check without models: `.venv\Scripts\python selftest.py`
