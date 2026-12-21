<#
.SYNOPSIS
在 Windows 桌面创建 OrderPilot 一键启动快捷方式（运行后桌面上会出现 OrderPilot 图标，双击即开桌面应用）。
#>

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DesktopDir = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $DesktopDir "OrderPilot.lnk"
$TargetVbs = Join-Path $ProjectRoot "OrderPilot.vbs"

$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($ShortcutPath)
$shortcut.TargetPath = "wscript.exe"
$shortcut.Arguments = "`"$TargetVbs`""
$shortcut.WorkingDirectory = $ProjectRoot
$shortcut.Description = "OrderPilot 智能订单工作台（桌面应用）"
$shortcut.Save()

Write-Host "已在桌面创建快捷方式：$ShortcutPath" -ForegroundColor Green
