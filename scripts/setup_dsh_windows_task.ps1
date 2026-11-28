# 一键注册 Windows 静默定时任务：每 1 小时在后台完全静默运行小鱼 QQ 提醒（绝不弹出黑框窗口）

$ProjectDir = Split-Path -Parent $PSScriptRoot
$VbsPath = Join-Path $ProjectDir "scripts\run_dsh_poller_silent.vbs"

if (-not (Test-Path $VbsPath)) {
    Write-Host "[错误] 未找到静默启动脚本: $VbsPath" -ForegroundColor Red
    exit 1
}

$TaskName = "AniEvent-DSH-QQ-Poller"
$Action = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "//B `"$VbsPath`"" -WorkingDirectory $ProjectDir
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Hours 1)
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "[成功] 已更新静默定时任务：$TaskName（每小时后台无黑框运行）" -ForegroundColor Green
