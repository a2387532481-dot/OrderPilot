<#
.SYNOPSIS
OrderPilot 电脑端一键桌面应用启动器（独立窗口，无浏览器地址栏与标签页）。
自动在后台启动 FastAPI 后端与生产构建版 Next.js 前端，并用 Chrome/Edge 独立 App 窗口打开。
#>

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$BackendPort = 8010
$FrontendPort = 3010
$PidFile = Join-Path $ProjectRoot ".orderpilot_app.pid.json"

function Test-PortListening([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect("127.0.0.1", $Port, $null, $null)
        $wait = $async.AsyncWaitHandle.WaitOne(300, $false)
        if ($wait -and $client.Connected) {
            $client.EndConnect($async)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

function Find-AppBrowser {
    $candidates = @(
        "C:\Program Files\Google\Chrome\Application\chrome.exe",
        "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "C:\Program Files\Microsoft\Edge\Application\msedge.exe"
    )
    foreach ($p in $candidates) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

# 1. 确保环境与数据已初始化
if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
}
if (-not (Test-Path "data\orderpilot.db")) {
    & .\.venv\Scripts\python.exe scripts\seed_data.py | Out-Null
}

$pids = @{ backend = $null; frontend = $null; backend_port = $BackendPort; frontend_port = $FrontendPort }

# 2. 静默启动后端（如未在监听）
if (-not (Test-PortListening $BackendPort)) {
    $env:CORS_ORIGINS = "http://localhost:$FrontendPort,http://127.0.0.1:$FrontendPort,http://localhost:3000,http://127.0.0.1:3000"
    $backendProc = Start-Process -FilePath (Join-Path $ProjectRoot ".venv\Scripts\uvicorn.exe") `
        -ArgumentList "backend.app.main:app", "--host", "127.0.0.1", "--port", "$BackendPort" `
        -WorkingDirectory $ProjectRoot `
        -WindowStyle Hidden `
        -PassThru
    $pids.backend = $backendProc.Id
}

# 3. 静默启动前端（优先使用已构建的 next start，启动快且无开发角标）
if (-not (Test-PortListening $FrontendPort)) {
    $frontendDir = Join-Path $ProjectRoot "frontend"
    $env:NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:$BackendPort"
    $nextCmd = if (Test-Path (Join-Path $frontendDir ".next\BUILD_ID")) {
        "npx next start -H 127.0.0.1 -p $FrontendPort"
    } else {
        "npx next dev -H 127.0.0.1 -p $FrontendPort"
    }
    $frontendProc = Start-Process -FilePath "cmd.exe" `
        -ArgumentList "/c", $nextCmd `
        -WorkingDirectory $frontendDir `
        -WindowStyle Hidden `
        -PassThru
    $pids.frontend = $frontendProc.Id
}

$pids | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

# 4. 等待前后端就绪（最多 25 秒）
$ready = $false
for ($i = 0; $i -lt 50; $i++) {
    if ((Test-PortListening $BackendPort) -and (Test-PortListening $FrontendPort)) {
        $ready = $true
        break
    }
    Start-Sleep -Milliseconds 500
}

$appUrl = "http://127.0.0.1:$FrontendPort"
$browserExe = Find-AppBrowser

if ($browserExe) {
    $profileDir = Join-Path $env:LOCALAPPDATA "OrderPilotDesktopProfile"
    Start-Process -FilePath $browserExe -ArgumentList @(
        "--app=$appUrl",
        "--window-size=1360,860",
        "--user-data-dir=$profileDir"
    )
} else {
    Start-Process $appUrl
}
