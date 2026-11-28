# 一键注册 Windows 定时任务：每 1 小时自动运行一次 DSH QQ 活动拉取推送脚本
# 右键「使用 PowerShell 运行」即可

$ProjectDir = Split-Path -Parent $PSScriptRoot
$ScriptPath = Join-Path $ProjectDir "scripts\dsh_qq_poller.py"

# 自动探测本机 Python 路径（优先 PATH，其次 ComfyUI 便携版 Python）
$PythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $PythonExe) {
    $FallbackPy = "D:\AI_tools\ComfyUI_windows_portable\python_embeded\python.exe"
    if (Test-Path $FallbackPy) {
        $PythonExe = $FallbackPy
    }
}

if (-not $PythonExe) {
    Write-Host "[错误] 未找到 Python，请先安装 Python 3.10+ 或手动指定 python.exe 路径。" -ForegroundColor Red
    exit 1
}

$TaskName = "AniEvent-DSH-QQ-Poller"
$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`"" -WorkingDirectory $ProjectDir
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Hours 1)
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "[成功] 已创建 Windows 定时任务：$TaskName（每小时自动拉取并推送）" -ForegroundColor Green
