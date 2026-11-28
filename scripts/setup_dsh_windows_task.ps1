# 一键注册 Windows 定时任务：每 1 小时自动运行一次 DSH QQ 小鱼活动拉取推送脚本
# 注意：自动跳过 WindowsApps 下的 Microsoft Store 假 python.exe 占位符（避免退出码 9009）

$ProjectDir = Split-Path -Parent $PSScriptRoot
$ScriptPath = Join-Path $ProjectDir "scripts\dsh_qq_poller.py"

$Candidates = @(
    "D:\AI_tools\ComfyUI_windows_portable\python_embeded\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
)

$CmdPy = (Get-Command python -ErrorAction SilentlyContinue).Source
if ($CmdPy -and ($CmdPy -notmatch "WindowsApps")) {
    $Candidates = @($CmdPy) + $Candidates
}

$PythonExe = $null
foreach ($c in $Candidates) {
    if ($c -and (Test-Path $c)) {
        try {
            $ver = & $c --version 2>&1
            if ($LASTEXITCODE -eq 0) {
                $PythonExe = $c
                break
            }
        } catch {}
    }
}

if (-not $PythonExe) {
    Write-Host "[错误] 未找到可用的真实 Python 环境。" -ForegroundColor Red
    exit 1
}

Write-Host "[检测] 绑定真实 Python 解释器: $PythonExe" -ForegroundColor Cyan

$TaskName = "AniEvent-DSH-QQ-Poller"
$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$ScriptPath`"" -WorkingDirectory $ProjectDir
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "[成功] 已更新 Windows 定时任务：$TaskName（每小时自动拉取并推送）" -ForegroundColor Green
