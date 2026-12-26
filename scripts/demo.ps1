<#
Chạy demo trên một máy mới (Windows). Mở PowerShell trong thư mục dự án rồi chạy:

    powershell -ExecutionPolicy Bypass -File .\scripts\demo.ps1          # lần đầu: cài đặt + tạo dữ liệu demo
    powershell -ExecutionPolicy Bypass -File .\scripts\demo.ps1 -Reset   # tạo lại dữ liệu demo theo ngày hôm nay
    powershell -ExecutionPolicy Bypass -File .\scripts\demo.ps1 -Phone   # cho điện thoại cùng Wi-Fi mở app khách

Dữ liệu demo nằm ở storage\demo_live.db (không đụng tới storage\demo.db hay storage\spa.db).
Xem docs\HUONG_DAN_DEMO.md.
#>
param([switch]$Reset, [switch]$Phone)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Stop-Demo($message) { Write-Host $message -ForegroundColor Red; exit 1 }

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Stop-Demo 'Chưa có Python. Cài Python 3.12 trở lên từ https://www.python.org (đánh dấu "Add python.exe to PATH"), mở lại PowerShell.'
}
$version = (python -c "import sys; print('%d.%d' % sys.version_info[:2])")
if ([version]$version -lt [version]'3.12') { Stop-Demo "Python $version quá cũ: cần 3.12 trở lên." }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Stop-Demo 'Chưa có Node.js. Cài bản LTS từ https://nodejs.org, mở lại PowerShell.'
}

Write-Host '1/4 Cài thư viện Python (lần đầu mất vài phút)...' -ForegroundColor Cyan
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --disable-pip-version-check -q -r requirements.txt
if ($LASTEXITCODE) { Stop-Demo 'Cài thư viện Python không được: xem lỗi ở trên.' }

Write-Host '2/4 Cài thư viện giao diện...' -ForegroundColor Cyan
if (-not (Test-Path web\node_modules)) {
    Push-Location web; npm install --no-audit --no-fund; $code = $LASTEXITCODE; Pop-Location
    if ($code) { Stop-Demo 'npm install không được: xem lỗi ở trên.' }
}

Write-Host '3/4 Chuẩn bị dữ liệu demo...' -ForegroundColor Cyan
$env:DATABASE_URL = 'sqlite:///./storage/demo_live.db'
$env:PYTHONIOENCODING = 'utf-8'
if (-not $env:LLM_PROVIDER) { $env:LLM_PROVIDER = 'rules' }  # trợ lý chat không cần khóa AI
if ($Reset) { Remove-Item storage\demo_live.db* -ErrorAction SilentlyContinue }
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python scripts\seed_demo.py
if ($LASTEXITCODE) { Stop-Demo 'Tạo dữ liệu demo không được: xem lỗi ở trên.' }
$spa = (.\.venv\Scripts\python -c "from sqlalchemy import select; from spa.db import SessionLocal; from spa.models import Organization; print(SessionLocal().execute(select(Organization.id)).scalar())")

Write-Host '4/4 Mở máy chủ (3 cửa sổ mới, giữ nguyên trong lúc demo)...' -ForegroundColor Cyan
$api = "`$env:DATABASE_URL='sqlite:///./storage/demo_live.db'; `$env:PYTHONIOENCODING='utf-8'; `$env:LLM_PROVIDER='$env:LLM_PROVIDER'; .\.venv\Scripts\python -m uvicorn spa.main:app --port 8000"
Start-Process powershell -WorkingDirectory $root -ArgumentList '-NoExit', '-Command', $api
# Tác vụ nền (nhắc lịch, tự xuất hóa đơn...) và dữ liệu demo tự phát sinh theo giờ (lịch hẹn, thu tiền, kho, chấm công...).
$jobs = "`$env:DATABASE_URL='sqlite:///./storage/demo_live.db'; `$env:PYTHONIOENCODING='utf-8'; `$env:LLM_PROVIDER='$env:LLM_PROVIDER'; `$env:DEMO_LIVE='true'; Start-Process -NoNewWindow .\.venv\Scripts\python 'scripts\demo_live.py'; .\.venv\Scripts\python -m spa.jobs --interval 20"
Start-Process powershell -WorkingDirectory $root -ArgumentList '-NoExit', '-Command', $jobs
$web = if ($Phone) { 'npm run dev -- --host' } else { 'npm run dev' }
Start-Process powershell -WorkingDirectory (Join-Path $root 'web') -ArgumentList '-NoExit', '-Command', $web
Start-Sleep -Seconds 6
Start-Process 'http://localhost:5173'

Write-Host ''
Write-Host 'Xong. Trang quản lý: http://localhost:5173  (mật khẩu mọi tài khoản: Demo-spa-2026)' -ForegroundColor Green
Write-Host "App khách hàng:  http://localhost:5173/app.html?spa=$spa" -ForegroundColor Green
if ($Phone) {
    $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } | Select-Object -First 1).IPAddress
    Write-Host "Trên điện thoại (cùng Wi-Fi): http://${ip}:5173/app.html?spa=$spa" -ForegroundColor Green
    Write-Host 'Nếu điện thoại không mở được: cho phép Node.js qua Windows Firewall (mạng Private).'
}
Write-Host 'Tắt demo: đóng 3 cửa sổ PowerShell vừa mở.'
