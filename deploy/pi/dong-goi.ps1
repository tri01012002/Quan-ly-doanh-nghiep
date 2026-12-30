# Đóng gói trên máy Windows đang chạy CRM để đưa sang Raspberry Pi.
#   powershell -ExecutionPolicy Bypass -File deploy\pi\dong-goi.ps1               gói mã: mã đã lưu trong git, website và giao diện đang chạy (không có dữ liệu)
#   powershell -ExecutionPolicy Bypass -File deploy\pi\dong-goi.ps1 dulieu        gói dữ liệu và khóa, CRM vẫn chạy (để tập dượt)
#   powershell -ExecutionPolicy Bypass -File deploy\pi\dong-goi.ps1 chuyenhan     dừng CRM và website trên máy này rồi gói dữ liệu (ngày chuyển)
param([ValidateSet('ma', 'dulieu', 'chuyenhan')][string]$Viec = 'ma', [string]$Ra = (Join-Path $env:USERPROFILE 'Danama-len-pi'),
      [string]$BoDo = '', [string]$Python = 'C:\Python314\python.exe')
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path; Set-Location $Root
if (-not $BoDo) { $BoDo = Join-Path (Split-Path $Root) 'Thu-cham-cong-wifi' }
$P = 'danama-that'; $Luc = Get-Date -Format 'yyyyMMdd-HHmm'
function Test-Last([string]$Viec) { if ($LASTEXITCODE -ne 0) { throw "Không làm được: $Viec" } }
New-Item -ItemType Directory -Force $Ra | Out-Null

if ($Viec -eq 'ma') {
    $dir = Join-Path $Ra 'danama'
    if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
    New-Item -ItemType Directory -Force "$dir\websites", "$dir\web", "$dir\deploy", "$dir\bo-do" | Out-Null
    # Mã đã lưu trong git, website và giao diện từ bản đang chạy: việc đang làm dở trong thư mục dự án không lẫn vào.
    git archive HEAD spa scripts alembic alembic.ini pyproject.toml requirements.txt Dockerfile .dockerignore docker-compose.prod.yml deploy/pi websites/apec-app websites/massage -o "$Ra\x.tar"; Test-Last 'lấy mã từ git'
    tar -xf "$Ra\x.tar" -C $dir; Test-Last 'mở mã'; Remove-Item "$Ra\x.tar"
    foreach ($x in 'danama', 'danama-v2', 'shared') { docker cp -q "$P-website-1:/app/websites/$x" "$dir\websites\$x"; Test-Last "chép website $x" }
    docker cp -q "$P-website-apec-1:/app/websites/apec-v2" "$dir\websites\apec-v2"; Test-Last 'chép website APEC'
    docker cp -q "$P-caddy-1:/srv/web" "$dir\web\dist"; Test-Last 'chép giao diện CRM'
    foreach ($x in 'cham_cong_wifi.py', 'noi_crm.py', 'quan_ly.py') { Copy-Item (Join-Path $BoDo $x) "$dir\bo-do\" }
    Get-ChildItem -Recurse -Force $dir -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
    # Linux cần dấu xuống dòng kiểu LF
    Get-ChildItem -Recurse -File $dir -Include '*.sh', 'Dockerfile', '*.Dockerfile', '*.dockerignore', 'Caddyfile', '*.yml', '*.py', '*.ini', '*.txt', '*.toml', '*.mako' | ForEach-Object {
        $t = [IO.File]::ReadAllText($_.FullName); if ($t.Contains("`r`n")) { [IO.File]::WriteAllText($_.FullName, $t.Replace("`r`n", "`n"), (New-Object Text.UTF8Encoding $false)) } }
    $bad = @(Get-ChildItem -Recurse -Force -File $dir | Where-Object { $_.Name -match '^\.env(?!\.example$)|tai-khoan|crm\.json|\.sqlite|\.db$|\.enc$' })
    if ($bad.Count) { throw "Gói mã có tệp không được có: $($bad.Name -join ', ')" }
    $file = Join-Path $Ra "danama-ma-$Luc.tar.gz"; tar -czf $file -C $Ra danama; Test-Last 'nén'
    Remove-Item -Recurse -Force $dir
    Write-Host "Gói mã: $file ($([math]::Round((Get-Item $file).Length / 1MB)) MB)"
    exit 0
}

if ($Viec -eq 'chuyenhan') {
    Write-Host 'CRM và các website trên máy này sẽ DỪNG để không ai nhập thêm. Dữ liệu ở đây vẫn giữ nguyên.'
    if ((Read-Host 'Gõ CHUYEN để làm').Trim() -ne 'CHUYEN') { Write-Host 'Chưa làm gì.'; exit 1 }
    docker exec "$P-backup-1" python scripts/backup.py; Test-Last 'sao lưu, nên chưa dừng gì'
    if (Get-ScheduledTask -TaskName 'Danama cham cong Wi-Fi' -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName 'Danama cham cong Wi-Fi'; Disable-ScheduledTask -TaskName 'Danama cham cong Wi-Fi' | Out-Null }
    # Cả website massage: để nó chạy thì khách vẫn đặt lịch vào CRM cũ. Máy chưa có website massage thì bỏ qua.
    $co = @(docker ps --format '{{.Names}}')
    $dung = @('caddy', 'website', 'website-apec', 'massage', 'massage-crm', 'jobs', 'api' | ForEach-Object { "$P-$_-1" } | Where-Object { $co -contains $_ })
    if ($dung.Count) { docker stop $dung | Out-Null; Test-Last 'dừng CRM' }
}
$name = "du-lieu-$Luc"; $dir = Join-Path $Ra $name
New-Item -ItemType Directory -Force $dir | Out-Null
icacls $dir /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F" | Out-Null; Test-Last 'khóa thư mục'
# Đếm và chép trong cùng một ảnh chụp dữ liệu, nên hai bên phải khớp từng dòng kể cả khi CRM đang chạy.
docker cp -q "$PSScriptRoot\chep.sh" "$P-postgres-1:/tmp/chep.sh"; Test-Last 'chép lệnh'
docker exec "$P-postgres-1" bash /tmp/chep.sh; Test-Last 'chép dữ liệu'
foreach ($x in 'spa.dump', 'dem.txt') { docker cp -q "$P-postgres-1:/tmp/$x" "$dir\$x"; Test-Last $x }
docker exec "$P-postgres-1" rm -f /tmp/spa.dump /tmp/dem.txt /tmp/chep.sh
docker cp -q "$P-backup-1:/app/storage" "$dir\tep"; Test-Last 'chép tệp hồ sơ'
$keys = @(Get-Content 'deploy\noi-bo\.env' | Where-Object { $_ -match '^(SECRET_KEY|DATA_ENCRYPTION_KEYS|BACKUP_ENCRYPTION_KEY|LLM_PROVIDER)=' })
[IO.File]::WriteAllText("$dir\bi-mat.env", (($keys -join "`n") + "`n"), (New-Object Text.UTF8Encoding $false))
$db = Join-Path $BoDo 'du-lieu\cham-cong.sqlite'
if (Test-Path $db) { & $Python -c "import sqlite3,sys; a=sqlite3.connect(sys.argv[1]); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.execute('pragma journal_mode=delete'); b.close()" $db "$dir\cham-cong.sqlite"; Test-Last 'chép dữ liệu bộ dò' }
Write-Host "Gói dữ liệu: $dir"
Write-Host 'CÓ dữ liệu khách và khóa: chỉ chép thẳng sang Pi, không gửi qua mạng khác. Xóa sau khi Pi chạy ổn.'
