# Bản CRM DÙNG THẬT trong mạng nội bộ: dữ liệu trống, mỗi người một mật khẩu, sao lưu mỗi đêm. Tách hẳn khỏi bản demo (lan.ps1).
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1                                          bật, hoặc cập nhật sau khi git pull
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 them -Ten "Lan, Hồng" -VaiTro telesale   tạo tài khoản
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 saoluu                                   sao lưu ngay
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 info | stop                              xem địa chỉ | tắt (dữ liệu vẫn giữ)
# Không có lệnh xóa dữ liệu.
param(
    [ValidateSet('start', 'them', 'saoluu', 'info', 'stop')][string]$Action = 'start',
    [string]$Ten = '',
    [ValidateSet('telesale', 'receptionist', 'technician', 'doctor', 'assistant', 'marketing')][string]$VaiTro = 'telesale',
    [string]$CoSo = 'Danama'
)
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $Root
$EnvFile = Join-Path $PSScriptRoot '.env'
$ListFile = Join-Path $PSScriptRoot 'tai-khoan.txt'
$Utf8 = New-Object Text.UTF8Encoding $true

function New-Key {
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes); $rng.Dispose()
    return [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_')
}
function Save-Accounts([string[]]$Rows) {
    $lines = @($Rows | Where-Object { $_ -match "`t" } | ForEach-Object { $p = $_ -split "`t"; "$($p[0])`r`n    Tên đăng nhập : $($p[1])`r`n    Mật khẩu      : $($p[2])`r`n" })
    if (-not $lines.Count) { return }
    [IO.File]::AppendAllText($ListFile, (($lines -join "`r`n") + "`r`n"), $Utf8)
    Write-Host ''
    $lines | ForEach-Object { Write-Host $_ }
    Write-Host "Đã ghi vào $ListFile. Gửi riêng từng người rồi xóa file này. Mỗi người đổi mật khẩu ở mục Tài khoản."
}

if (-not (Test-Path $EnvFile)) {
    if ($Action -ne 'start') { Write-Host 'Chưa cài. Chạy noi-bo.ps1 trước.'; exit 1 }
    $backup = Join-Path $env:USERPROFILE 'Danama-sao-luu'
    New-Item -ItemType Directory -Force $backup | Out-Null
    $settings = @("SECRET_KEY=$(New-Key)", "DATA_ENCRYPTION_KEYS=$(New-Key)", "BACKUP_ENCRYPTION_KEY=$(New-Key)",
        "POSTGRES_PASSWORD=$((New-Key).Replace('=', ''))", 'SPA_DOMAIN=noi-bo', 'ALLOWED_ORIGINS=[]', 'LLM_PROVIDER=none',
        'NOI_BO_PORT=8020', 'WEB_PORT=8021', "BACKUP_HOST_DIR=$($backup.Replace('\', '/'))")
    [IO.File]::WriteAllLines($EnvFile, [string[]]$settings, (New-Object Text.UTF8Encoding $false))
}
function Get-Port([string]$Name, [string]$Default) {   # máy cài trước khi có website thì chưa có dòng WEB_PORT
    $line = @((Get-Content $EnvFile) -match "^$Name=")
    if ($line.Count) { return $line[0].Split('=')[1] } else { return $Default }
}
$port = Get-Port 'NOI_BO_PORT' '8020'
$web = Get-Port 'WEB_PORT' '8021'
$compose = @('compose', '-p', 'danama-that', '--env-file', $EnvFile, '-f', 'docker-compose.prod.yml', '-f', 'deploy/noi-bo/docker-compose.noi-bo.yml')

if ($Action -eq 'stop') { & docker @compose stop; exit $LASTEXITCODE }
if ($Action -eq 'saoluu') { & docker @compose exec -T backup python scripts/backup.py; exit $LASTEXITCODE }
if ($Action -eq 'start') {
    & docker @compose up -d --build --wait --wait-timeout 300
    if ($LASTEXITCODE -ne 0) { & docker @compose logs --tail 40 api; Write-Host 'Không bật được, xem lỗi ở trên.'; exit 1 }
    $has = & docker @compose exec -T postgres psql -U spa -d spa -tAc 'select count(*) from organizations'
    if ("$has".Trim() -eq '0') {
        $owner = Read-Host 'Họ tên chủ spa'
        $rows = & docker @compose exec -T api python scripts/accounts.py init --owner-name $owner --branches 'Danama, APEC'
        if ($LASTEXITCODE -ne 0) { exit 1 }
        Save-Accounts $rows
    }
}
if ($Action -eq 'them') {
    if (-not $Ten.Trim()) { Write-Host 'Thiếu tên: -Ten "Lan, Hồng"'; exit 1 }
    $rows = & docker @compose exec -T api python scripts/accounts.py add --role $VaiTro --branch $CoSo --names $Ten
    if ($LASTEXITCODE -ne 0) { exit 1 }
    Save-Accounts $rows
}
$ip = (Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | Select-Object -First 1).IPv4Address.IPAddress
Write-Host "CRM dùng thật : http://${ip}:$port  (máy tính và điện thoại cùng Wi-Fi)"
Write-Host "Website       : http://${ip}:$web"
Write-Host "Sao lưu       : 02:00 mỗi đêm, vào $(((Get-Content $EnvFile) -match '^BACKUP_HOST_DIR=')[0].Split('=')[1])"
Write-Host "Khóa sao lưu  : dòng BACKUP_ENCRYPTION_KEY trong $EnvFile. Chép vào nơi an toàn khác máy này: mất khóa là không khôi phục được."
