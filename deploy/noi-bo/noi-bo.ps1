# Bản CRM DÙNG THẬT trong mạng nội bộ: dữ liệu trống, mỗi người một mật khẩu, sao lưu mỗi đêm. Tách hẳn khỏi bản demo (lan.ps1).
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1                                          bật, hoặc cập nhật sau khi git pull
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 them -Ten "Lan, Hồng" -VaiTro telesale   tạo tài khoản
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 saoluu                                   sao lưu ngay
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 chuyen                                   chuyển mọi người từ bản dùng thử sang đây
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 dichvu                                   thêm dịch vụ của website massage vào bảng giá
#   powershell -ExecutionPolicy Bypass -File .\noi-bo.ps1 info | stop                              xem địa chỉ | tắt (dữ liệu vẫn giữ)
# Không có lệnh xóa dữ liệu.
param(
    [ValidateSet('start', 'them', 'saoluu', 'chuyen', 'dichvu', 'info', 'stop')][string]$Action = 'start',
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
        'NOI_BO_PORT=8020', 'WEB_PORT=8021', 'WEB_APEC_PORT=8022', 'WEB_MASSAGE_PORT=8017', "BACKUP_HOST_DIR=$($backup.Replace('\', '/'))")
    [IO.File]::WriteAllLines($EnvFile, [string[]]$settings, (New-Object Text.UTF8Encoding $false))
}
function Get-Port([string]$Name, [string]$Default) {   # máy cài trước khi có website thì chưa có dòng WEB_PORT
    $line = @((Get-Content $EnvFile) -match "^$Name=")
    if ($line.Count) { return $line[0].Split('=')[1] } else { return $Default }
}
$port = Get-Port 'NOI_BO_PORT' '8020'
$web = Get-Port 'WEB_PORT' '8021'
$apec = Get-Port 'WEB_APEC_PORT' '8022'
$massage = Get-Port 'WEB_MASSAGE_PORT' '8017'
$compose = @('compose', '-p', 'danama-that', '--env-file', $EnvFile, '-f', 'docker-compose.prod.yml', '-f', 'deploy/noi-bo/docker-compose.noi-bo.yml')

if ($Action -eq 'stop') { & docker @compose stop; exit $LASTEXITCODE }
if ($Action -eq 'saoluu') { & docker @compose exec -T backup python scripts/backup.py; exit $LASTEXITCODE }
if ($Action -eq 'dichvu') {
    & docker @compose exec -T api python scripts/massage_menu.py
    if ($LASTEXITCODE -ne 0) { exit 1 }
    if ((Read-Host 'Thêm các dịch vụ chưa có vào bảng giá, theo giá trên website? Dịch vụ đã có giữ nguyên. Gõ CO').Trim() -ne 'CO') { Write-Host 'Chưa thêm gì.'; exit 0 }
    & docker @compose exec -T api python scripts/massage_menu.py --add
    exit $LASTEXITCODE
}
if ($Action -in 'start', 'chuyen') {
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
if ($Action -eq 'chuyen') {
    $lanEnv = Join-Path $Root 'deploy\lan\.env'
    if (-not (Test-Path $lanEnv)) { Write-Host 'Máy này không có bản dùng thử (deploy\lan). Bản dùng thật vốn không có dữ liệu giả.'; exit 0 }
    $people = & docker @compose exec -T postgres psql -U spa -d spa -tAc 'select count(*) from users'
    if ([int]"$people".Trim() -lt 2) { Write-Host 'Bản dùng thật mới có tài khoản chủ. Tạo tài khoản cho mọi người trước (noi-bo.ps1 them), rồi chạy lại chuyen.'; exit 1 }
    Write-Host ''
    Write-Host 'Sắp làm: đóng CRM dùng thử (địa chỉ cũ tự dẫn sang bản dùng thật), cất toàn bộ dữ liệu giả vào một tệp,'
    Write-Host 'rồi hỏi lại trước khi chuyển khách mà mọi người đã nhập. Nhắc mọi người lưu việc đang làm.'
    if ((Read-Host 'Gõ CO để làm').Trim() -ne 'CO') { Write-Host 'Chưa làm gì.'; exit 1 }
    & docker @compose exec -T backup python scripts/backup.py
    if ($LASTEXITCODE -ne 0) { Write-Host 'Không sao lưu được bản dùng thật nên dừng lại, chưa đổi gì.'; exit 1 }

    [string[]]$lines = @((Get-Content $lanEnv) -notmatch '^LAN_MOVED_TO=') + "LAN_MOVED_TO=$port"
    [IO.File]::WriteAllLines($lanEnv, $lines, (New-Object Text.UTF8Encoding $false))
    & (Join-Path $Root 'deploy\lan\lan.ps1')
    $closed = $LASTEXITCODE
    Set-Location $Root
    if ($closed -ne 0) { Write-Host 'Không đóng được bản dùng thử. Mở lại: deploy\lan\lan.ps1 molai'; exit 1 }

    $lan = @('compose', '-p', 'danama-lan', '--env-file', $lanEnv, '-f', 'deploy/demo/docker-compose.yml', '-f', 'deploy/lan/docker-compose.lan.yml')
    $name = "du-lieu-gia-$(Get-Date -Format 'yyyyMMdd-HHmmss').tar.gz"
    $folder = ((Get-Content $EnvFile) -match '^BACKUP_HOST_DIR=')[0].Split('=')[1]
    $file = Join-Path $folder $name
    & docker @lan exec -T crm python scripts/from_demo.py pack /tmp/du-lieu-gia.tar.gz
    if ($LASTEXITCODE -eq 0) { & docker @lan cp crm:/tmp/du-lieu-gia.tar.gz $file }
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $file)) { Write-Host 'Không cất được dữ liệu giả. Dữ liệu vẫn còn nguyên. Mở lại bản dùng thử: deploy\lan\lan.ps1 molai'; exit 1 }
    Write-Host ''
    Write-Host "Dữ liệu giả đã cất vào: $file"
    & docker @compose exec -T api python scripts/from_demo.py list "/backups/$name"
    $listed = $LASTEXITCODE
    if ($listed -eq 0) {
        Write-Host 'Tệp trên có cả những khách này: đừng gửi tệp ra ngoài.'
        if ((Read-Host 'Chuyển các khách này sang bản dùng thật? Gõ CO').Trim() -eq 'CO') {
            & docker @compose exec -T api python scripts/from_demo.py move "/backups/$name"
        } else { Write-Host 'Chưa chuyển khách nào. Muốn chuyển sau thì chạy lại lệnh chuyen.' }
    } elseif ($listed -ne 3) { Write-Host 'Không đọc được danh sách khách. Dữ liệu vẫn còn nguyên trong tệp trên.'; exit 1 }
    Write-Host ''
}
$ip = (Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway } | Select-Object -First 1).IPv4Address.IPAddress
Write-Host "CRM dùng thật : http://${ip}:$port  (máy tính và điện thoại cùng Wi-Fi)"
Write-Host "Website Danama: http://${ip}:$web"
Write-Host "Website APEC  : http://${ip}:$apec"
Write-Host "Website massage: http://${ip}:$massage"
Write-Host "Sao lưu       : 02:00 mỗi đêm, vào $(((Get-Content $EnvFile) -match '^BACKUP_HOST_DIR=')[0].Split('=')[1])"
Write-Host "Khóa sao lưu  : dòng BACKUP_ENCRYPTION_KEY trong $EnvFile. Chép vào nơi an toàn khác máy này: mất khóa là không khôi phục được."
