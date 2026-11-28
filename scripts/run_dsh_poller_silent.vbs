' 静默后台启动 DSH QQ 定时提醒脚本（WindowStyle = 0，彻底无黑框弹窗）
Dim shell, fso, scriptDir, projectDir, pyExe, pyScript, cmd
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
projectDir = fso.GetParentFolderName(scriptDir)
pyScript = scriptDir & "\dsh_qq_poller.py"

pyExe = "D:\AI_tools\ComfyUI_windows_portable\python_embeded\python.exe"
If Not fso.FileExists(pyExe) Then
    pyExe = "python"
End If

shell.CurrentDirectory = projectDir
cmd = """" & pyExe & """ """ & pyScript & """"
' 0 = 隐藏窗口，False = 不阻塞等待
shell.Run cmd, 0, False
