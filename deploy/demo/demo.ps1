# Chạy demo website Danama và CRM 24/7 trên laptop Windows (cần Docker Desktop). Mở PowerShell tại thư mục deploy\demo:
#   powershell -ExecutionPolicy Bypass -File .\demo.ps1            cài hoặc bật
#   powershell -ExecutionPolicy Bypass -File .\demo.ps1 link       xem link, mật khẩu, trạng thái
#   powershell -ExecutionPolicy Bypass -File .\demo.ps1 reset      tạo lại dữ liệu demo
#   powershell -ExecutionPolicy Bypass -File .\demo.ps1 stop       tắt (dữ liệu vẫn giữ)
param([ValidateSet('start', 'link', 'reset', 'stop')][string]$Action = 'start')
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
Set-Location $PSScriptRoot
$EnvFile = Join-Path $PSScriptRoot '.env'

function Stop-With([string]$Text) { Write-Host $Text -ForegroundColor Red; exit 1 }

function New-Bytes([int]$Count) {
    $bytes = New-Object byte[] $Count
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes); $rng.Dispose()
    return , $bytes
}
# Khóa Fernet: 32 byte ngẫu nhiên, base64 dùng - và _
function New-Key { return [Convert]::ToBase64String((New-Bytes 32)).Replace('+', '-').Replace('/', '_') }
function New-Password {
    $letters = 'abcdefghjkmnpqrstuvwxyz23456789'
    $text = -join ((New-Bytes 12) | ForEach-Object { $letters[$_ % $letters.Length] })
    return 'Danama-' + $text.Substring(0, 4) + '-' + $text.Substring(4, 4) + '-' + $text.Substring(8, 4)
}
function Read-Settings {
    $map = @{}
    if (Test-Path $EnvFile) {
        foreach ($line in [IO.File]::ReadAllLines($EnvFile)) {
            if ($line -match '^([A-Z0-9_]+)=(.*)$') { $map[$Matches[1]] = $Matches[2] }
        }
    }
    return $map
}
function Test-Docker { & cmd /c "docker info >nul 2>&1"; return $LASTEXITCODE -eq 0 }

function Get-TempLink([string]$Service) {
    foreach ($i in 1..20) {
        $log = (& cmd /c "docker compose --profile temp logs --no-color $Service 2>&1") -join "`n"
        $found = [regex]::Matches($log, 'https://[a-z0-9-]+\.trycloudflare\.com')
        if ($found.Count) { return $found[$found.Count - 1].Value }
        Start-Sleep -Seconds 3
    }
}

function Show-Link {
    $s = Read-Settings
    if ($s.Count -eq 0) { Stop-With 'Chưa cài. Chạy demo.ps1 trước.' }
    & docker compose --profile domain --profile temp ps
    if ($s['TUNNEL_TOKEN']) { $link = $s['DEMO_LINK']; $web = $s['WEB_LINK']; $web2 = $s['WEB2_LINK'] }
    else { $link = Get-TempLink 'tunnel-temp'; $web = Get-TempLink 'tunnel-temp-web'; $web2 = Get-TempLink 'tunnel-temp-web2' }
    $webPort = if ($s['WEB_PORT']) { $s['WEB_PORT'] } else { '8001' }
    $web2Port = if ($s['WEB2_PORT']) { $s['WEB2_PORT'] } else { '8002' }
    Write-Host ''
    if ($web) { Write-Host "  Website Danama, bản 1  : $web" -ForegroundColor Green }
    if ($web2) { Write-Host "  Website Danama, bản 2  : $web2" -ForegroundColor Green }
    if ($link) { Write-Host "  CRM quản lý            : $link" -ForegroundColor Green }
    if (-not ($link -and $web)) { Write-Host '  Còn thiếu link. Đợi 1 phút rồi chạy: demo.ps1 link' -ForegroundColor Yellow }
    Write-Host "  Trên laptop này        : website http://localhost:$webPort (bản 1), http://localhost:$web2Port (bản 2), CRM http://localhost:$($s['DEMO_PORT'])"
    Write-Host '  Tài khoản chủ          : owner@spa.demo'
    Write-Host "  Mật khẩu (mọi vai trò) : $($s['DEMO_PASSWORD'])"
    Write-Host ''
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Stop-With 'Chưa có Docker Desktop. Cài tại https://www.docker.com/products/docker-desktop rồi chạy lại.'
}
if (-not (Test-Docker)) { Stop-With 'Docker Desktop chưa chạy. Mở Docker Desktop, đợi biểu tượng cá voi đứng yên rồi chạy lại.' }

if ($Action -eq 'link') { Show-Link; exit 0 }
if ($Action -eq 'stop') { & docker compose --profile domain --profile temp down; exit $LASTEXITCODE }
if ($Action -eq 'reset') {
    & docker compose exec crm rm -f /app/storage/demo/made-on
    if ($LASTEXITCODE -ne 0) { Stop-With 'Hệ thống chưa chạy. Chạy demo.ps1 trước.' }
    & docker compose restart crm
    Write-Host 'Đang tạo lại dữ liệu, khoảng 1 phút.'
    exit $LASTEXITCODE
}

if (-not (Test-Path $EnvFile)) {
    Write-Host 'Lần đầu cài đặt.'
    Write-Host 'Có tên miền trên Cloudflare thì dán mã tunnel (xem HUONG_DAN_WINDOWS.md). Chưa có thì nhấn Enter để dùng link tạm.'
    $token = (Read-Host 'Mã tunnel').Trim()
    $link = ''
    $web = ''
    if ($token) {
        $web = (Read-Host 'Địa chỉ website đã đặt, ví dụ https://tenmien.vn').Trim()
        $link = (Read-Host 'Địa chỉ CRM đã đặt, ví dụ https://crm.tenmien.vn').Trim()
    }
    $lines = @(
        "SECRET_KEY=$(New-Key)", "DATA_ENCRYPTION_KEYS=$(New-Key)", "BACKUP_ENCRYPTION_KEY=$(New-Key)",
        "DEMO_PASSWORD=$(New-Password)", 'DEMO_PORT=8000', 'DEMO_RESET_NIGHTLY=true', "TUNNEL_TOKEN=$token", "DEMO_LINK=$link", 'WEB_PORT=8001', "WEB_LINK=$web", 'WEB2_PORT=8002', 'WEB2_LINK=')
    # Không BOM: Docker đọc .env sẽ hiểu sai dòng đầu nếu có.
    [IO.File]::WriteAllLines($EnvFile, [string[]]$lines, (New-Object Text.UTF8Encoding $false))
}
$settings = Read-Settings
$tunnelProfile = if ($settings['TUNNEL_TOKEN']) { 'domain' } else { 'temp' }

$answer = Read-Host 'Tắt chế độ ngủ khi cắm sạc, kể cả khi gập máy? (c = có, Enter = bỏ qua)'
if ($answer -match '^[cCyY]') {
    & powercfg /change standby-timeout-ac 0
    & powercfg /change hibernate-timeout-ac 0
    & powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
    & powercfg /setactive SCHEME_CURRENT
}

Write-Host 'Đang cài và bật hệ thống. Lần đầu mất khoảng 5-10 phút...'
& docker compose --profile $tunnelProfile up -d --build
if ($LASTEXITCODE -ne 0) { Stop-With 'Không bật được. Chụp lại màn hình này để kiểm tra.' }
$ready = $false
foreach ($i in 1..60) {
    try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 4 "http://127.0.0.1:$($settings['DEMO_PORT'])/health" | Out-Null; $ready = $true; break }
    catch { Start-Sleep -Seconds 3 }
}
if (-not $ready) { & docker compose logs --tail 40 crm; Stop-With 'Hệ thống chưa sẵn sàng sau 3 phút. Xem lỗi ở trên.' }
Show-Link
