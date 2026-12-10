; Installer for "Note Block Converter" (NSIS 3, no administrator rights needed).
; Build:  makensis -DSRC=..\ installer.nsi    (SRC = the nbconv folder)
Unicode true
!ifndef SRC
  !define SRC ".."
!endif
!define APPNAME "Note Block Converter"
!define APPDIR "NoteBlockConverter"
!define APPVER "32"
!define VIVER "32.0.0.0"
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\NoteBlockConverter"

Name "${APPNAME}"
OutFile "nbconv_Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\${APPDIR}"
InstallDirRegKey HKCU "Software\${APPDIR}" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "${APPNAME} ${APPVER}"

VIProductVersion "${VIVER}"
VIAddVersionKey /LANG=1033 "ProductName" "${APPNAME}"
VIAddVersionKey /LANG=1033 "FileDescription" "Installer: ${APPNAME}"
VIAddVersionKey /LANG=1033 "FileVersion" "${APPVER}"
VIAddVersionKey /LANG=1033 "CompanyName" "SigmaPabl0"

!include "MUI2.nsh"
!define MUI_ICON "${SRC}\app.ico"
!define MUI_UNICON "${SRC}\app.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TEXT "The program turns an mp3 into a .litematic schematic for Minecraft (note blocks and redstone).$\r$\n$\r$\nInstallation does not need administrator rights. On the first start (or at the end of the installation) the program downloads the required components once: PyTorch, Demucs and others. You need Python 3.11, an internet connection and about 3-4 GB of free space."
!define MUI_FINISHPAGE_RUN ""
!define MUI_FINISHPAGE_RUN_TEXT "Run the program"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function LaunchApp
  SetOutPath "$INSTDIR"
  Exec '"$WINDIR\System32\wscript.exe" "$INSTDIR\start.vbs"'
FunctionEnd

Section "Program" SecMain
  SetOutPath "$INSTDIR"
  ; Program files. The user's out and inputs folders, the environments and settings.json are not touched.
  File /r /x out /x inputs /x __pycache__ /x .venv /x .venv-bp /x installer /x settings.json /x *.log /x webview_data /x edge_profile /x window_failed.flag /x test_window_results.txt /x test_scroll_results.txt "${SRC}\*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateDirectory "$INSTDIR\out"
  CreateDirectory "$INSTDIR\inputs"

  ; leftovers of older versions: a stale "window crashed" mark would keep the program out of its own window
  Delete "$INSTDIR\window_failed.flag"
  RMDir /r "$INSTDIR\webview_data"
  RMDir /r "$INSTDIR\edge_profile"

  ; one desktop shortcut with the program icon
  Delete "$DESKTOP\${APPNAME}.lnk"
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$WINDIR\System32\wscript.exe" '"$INSTDIR\start.vbs"' "$INSTDIR\app.ico" 0 SW_SHOWNORMAL "" "${APPNAME}"

  WriteRegStr HKCU "Software\${APPDIR}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "${APPVER}"
  WriteRegStr HKCU "${REGKEY}" "Publisher" "SigmaPabl0"
  WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\app.ico"
  WriteRegStr HKCU "${REGKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1

  ; components (PyTorch etc.): on the first installation offer to install them right away
  IfFileExists "$INSTDIR\.venv\Scripts\python.exe" done 0
  nsExec::Exec '"$SYSDIR\cmd.exe" /c ""$INSTDIR\check_python.bat""'
  Pop $0
  StrCmp $0 "0" havepy 0
    MessageBox MB_YESNO|MB_ICONEXCLAMATION "Python 3.11 was not found. The program needs it.$\r$\n$\r$\nOpen the download page? When installing Python, tick $\"Add python.exe to PATH$\". Then just start the program shortcut: it will offer to install the components." IDNO done
    ExecShell "open" "https://www.python.org/downloads/release/python-3119/"
    Goto done
  havepy:
    MessageBox MB_YESNO|MB_ICONQUESTION "Install the program components now?$\r$\n$\r$\nThis needs internet, about 3-4 GB and 10-30 minutes. An installation window will open; wait until it finishes.$\r$\n(If you choose No, the shortcut will offer it on the first start.)" IDNO done
    SetOutPath "$INSTDIR"
    ExecWait '"$SYSDIR\cmd.exe" /c ""$INSTDIR\setup_windows.bat""'
  done:
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\${APPNAME}.lnk"
  RMDir /r "$INSTDIR\.venv"
  RMDir /r "$INSTDIR\.venv-bp"
  RMDir /r "$INSTDIR\mnb"
  RMDir /r "$INSTDIR\ui"
  RMDir /r "$INSTDIR\__pycache__"
  Delete "$INSTDIR\*.py"
  Delete "$INSTDIR\*.bat"
  Delete "$INSTDIR\*.vbs"
  Delete "$INSTDIR\*.txt"
  Delete "$INSTDIR\*.md"
  Delete "$INSTDIR\*.ico"
  Delete "$INSTDIR\*.log"
  Delete "$INSTDIR\*.flag"
  RMDir /r "$INSTDIR\webview_data"
  RMDir /r "$INSTDIR\edge_profile"
  Delete "$INSTDIR\uninstall.exe"
  DeleteRegKey HKCU "${REGKEY}"
  DeleteRegKey HKCU "Software\${APPDIR}"
  RMDir "$INSTDIR\inputs"
  RMDir "$INSTDIR\out"
  RMDir "$INSTDIR"
  IfFileExists "$INSTDIR\out" 0 +2
    MessageBox MB_OK|MB_ICONINFORMATION "The out and inputs folders (your schematics and tracks) were kept in $INSTDIR. Delete them manually if you do not need them."
SectionEnd
