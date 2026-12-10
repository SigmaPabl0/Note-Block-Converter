Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
folder = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = folder
py = folder & "\.venv\Scripts\python.exe"
If Not fso.FileExists(py) Then
  r = MsgBox("First start: the program components (PyTorch, Demucs and others) must be installed once." & vbCrLf & "This needs internet, about 3-4 GB and 10-30 minutes." & vbCrLf & vbCrLf & "Start the installation?", vbYesNo + vbQuestion, "Note Block Converter")
  If r <> vbYes Then WScript.Quit
  sh.Run "cmd /c """"" & folder & "\setup_windows.bat""""", 1, True
  If Not fso.FileExists(py) Then WScript.Quit
End If
sh.Environment("Process")("PYTHONUTF8") = "1"
q = Chr(34)
' python.exe in a hidden console (like start_debug.bat) with the output going to app.log; pythonw.exe left the window component without valid console handles
sh.Run "cmd /c " & q & q & py & q & " app.py >> app.log 2>&1" & q, 0, False
