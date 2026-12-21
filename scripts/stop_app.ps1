<#
.SYNOPSIS
一键关闭 OrderPilot 桌面应用后台服务（仅停止本启动器拉起的进程）。
#>

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $ProjectRoot ".orderpilot_app.pid.json"

if (-not (Test-Path $PidFile)) {
    Write-Host "未发现正在运行的 OrderPilot 桌面应用进程记录。" -ForegroundColor Yellow
    exit 0
}

$data = Get-Content $PidFile -Raw | ConvertFrom-Json
foreach ($k in @("backend", "frontend")) {
    $pidVal = $data.$k
    if ($pidVal) {
        try {
            Stop-Process -Id $pidVal -Force -ErrorAction SilentlyContinue
            Write-Host "已停止 $k 进程 (PID: $pidVal)" -ForegroundColor Green
        } catch {}
    }
}
Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
Write-Host "OrderPilot 后台服务已关闭。" -ForegroundColor Green
