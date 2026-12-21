<#
.SYNOPSIS
OrderPilot 一键本地开发启动脚本（Windows PowerShell）。
自动初始化模拟数据库，并在两个独立窗口启动 FastAPI 后端（:8000）与 Next.js 前端（:3000）。
#>

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "[1/4] 创建 Python 虚拟环境并安装依赖..." -ForegroundColor Cyan
    python -m venv .venv
    & .\.venv\Scripts\pip.exe install -r requirements.txt
}

if (-not (Test-Path ".env")) {
    Write-Host "[2/4] 未检测到 .env，已基于 .env.example 生成默认本地配置（默认 auto/本地兜底模式，可自行填入 DeepSeek 或中转站密钥）" -ForegroundColor Yellow
    Copy-Item .env.example .env
}

Write-Host "[3/4] 初始化 SQLite 模拟电商数据（幂等）..." -ForegroundColor Cyan
& .\.venv\Scripts\python.exe scripts\seed_data.py

if (-not (Test-Path "frontend\node_modules")) {
    Write-Host "[3.5/4] 安装前端依赖..." -ForegroundColor Cyan
    Push-Location frontend
    npm install --no-audit --no-fund
    Pop-Location
}

Write-Host "[4/4] 启动后端 (http://127.0.0.1:8000) 与前端 (http://localhost:3000)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$ProjectRoot'; & '.\.venv\Scripts\uvicorn.exe' backend.app.main:app --host 127.0.0.1 --port 8000 --reload"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$ProjectRoot\frontend'; npm run dev"

Write-Host "OrderPilot 已启动！请访问 http://localhost:3000 体验智能协作工作台。" -ForegroundColor Green
