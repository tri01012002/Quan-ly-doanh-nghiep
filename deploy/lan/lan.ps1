# Chạy CRM và website Danama dùng thử cho mọi người trong mạng nội bộ (không mở ra Internet). Dữ liệu được giữ lại, không xóa mỗi đêm.
#   powershell -ExecutionPolicy Bypass -File .\lan.ps1          bật, hoặc cập nhật sau khi git pull
#   powershell -ExecutionPolicy Bypass -File .\lan.ps1 info     xem địa chỉ, trạng thái
#   powershell -ExecutionPolicy Bypass -File .\lan.ps1 stop     tắt (dữ liệu vẫn giữ)
#   powershell -ExecutionPolicy Bypass -File .\lan.ps1 molai    mở lại CRM dùng thử sau khi đã chuyển sang bản dùng thật
#   powershell -ExecutionPolicy Bypass -File .\lan.ps1 nap -Tep "C:\...\du-lieu-gia-....tar.gz"   xem lại một tệp dữ liệu giả đã cất
# Không có lệnh xóa dữ liệu.
param([ValidateSet('start', 'info', 'stop', 'molai', 'nap')][string]$Action = 'start', [string]$Tep = '')
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
Set-Location $PSScriptRoot
$EnvFile = Join-Path $PSScriptRoot '.env'

function New-Bytes([int]$Count) {
    $bytes = New-Object byte[] $Count
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes); $rng.Dispose()
    return , $bytes
}
function New-Key { return [Convert]::ToBase64String((New-Bytes 32)).Replace('+', '-').Replace('/', '_') }
function New-Password {
    $letters = 'abcdefghjkmnpqrstuvwxyz23456789'
    $t = -join ((New-Bytes 12) | ForEach-Object { $letters[$_ % $letters.Length] })
    return 'Danama-' + $t.Substring(0, 4) + '-' + $t.Substring(4, 4) + '-' + $t.Substring(8, 4)
}

if (-not (Test-Path $EnvFile)) {
    $lines = @("SECRET_KEY=$(New-Key)", "DATA_ENCRYPTION_KEYS=$(New-Key)", "BACKUP_ENCRYPTION_KEY=$(New-Key)",
        "DEMO_PASSWORD=$(New-Password)", 'DEMO_PORT=8010', 'WEB_PORT=8011', 'WEB2_PORT=8012', 'DEMO_RESET_NIGHTLY=false')
    [IO.File]::WriteAllLines($EnvFile, [string[]]$lines, (New-Object Text.UTF8Encoding $false))
}
if ($Action -eq 'nap' -and -not ($Tep -and (Test-Path $Tep -PathType Leaf))) { Write-Host 'Không thấy tệp: -Tep "đường dẫn tới tệp .tar.gz"'; exit 1 }
if ($Action -in 'molai', 'nap') {
    [string[]]$keep = @((Get-Content $EnvFile) -notmatch '^LAN_MOVED_TO=')
    [IO.File]::WriteAllLines($EnvFile, $keep, (New-Object Text.UTF8Encoding $false))
}
$port = ((Get-Content $EnvFile) -match '^DEMO_PORT=')[0].Split('=')[1]
$webPort = ((Get-Content $EnvFile) -match '^WEB_PORT=')[0].Split('=')[1]
$web2Line = @((Get-Content $EnvFile) -match '^WEB2_PORT=')   # máy cài trước khi có bản 2 thì chưa có dòng này
$web2Port = if ($web2Line.Count) { $web2Line[0].Split('=')[1] } else { '8012' }
$compose = @('compose', '-p', 'danama-lan', '--env-file', $EnvFile,
    '-f', '..\demo\docker-compose.yml', '-f', 'docker-compose.lan.yml')

if ($Action -eq 'stop') { & docker @compose down; exit $LASTEXITCODE }
if ($Action -in 'start', 'molai', 'nap') {
    & docker @compose up -d --build --wait --wait-timeout 300 crm
    if ($LASTEXITCODE -ne 0) { & docker @compose logs --tail 40 crm; Write-Host 'Không bật được, xem lỗi ở trên.'; exit 1 }
}
if ($Action -eq 'nap') {
    & docker @compose cp $Tep crm:/tmp/nap.tar.gz
    if ($LASTEXITCODE -ne 0) { exit 1 }
    & docker @compose exec -T crm python scripts/from_demo.py unpack /tmp/nap.tar.gz
    if ($LASTEXITCODE -ne 0) { Write-Host 'Không nạp được, dữ liệu demo đang có vẫn giữ nguyên.'; exit 1 }
    & docker @compose restart crm
}
& docker @compose ps
$ip = (Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | Select-Object -First 1).IPv4Address.IPAddress
$moved = @((Get-Content $EnvFile) -match '^LAN_MOVED_TO=')
if ($moved.Count) { Write-Host "CRM dùng thử đã đóng : mở http://${ip}:$port sẽ sang bản dùng thật, cổng $($moved[0].Split('=')[1]). Mở lại: lan.ps1 molai" }
else {
    Write-Host "CRM cho nhân viên    : http://${ip}:$port"
    Write-Host "  Trên điện thoại    : vào cùng Wi-Fi rồi mở địa chỉ CRM ở trên, hoặc mở CRM trên máy tính, vào Tài khoản, quét mã QR"
}
Write-Host "Website Danama bản 1 : http://${ip}:$webPort"
Write-Host "Website Danama bản 2 : http://${ip}:$web2Port"
Write-Host "Mật khẩu             : dòng DEMO_PASSWORD trong $EnvFile"
Write-Host "Đây là bản DEMO: đừng nhập khách thật. Bản dùng thật: deploy\noi-bo\HUONG_DAN.md"
