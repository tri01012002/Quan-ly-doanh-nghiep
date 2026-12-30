#!/usr/bin/env bash
# Hệ thống Danama trên Raspberry Pi 5. Hướng dẫn: deploy/pi/HUONG_DAN.md
#   sudo bash danama.sh cai-dat                    cài lần đầu, hoặc cập nhật bằng gói mã mới (dữ liệu giữ nguyên)
#   sudo danama nap-du-lieu <thư mục du-lieu-...>  đưa dữ liệu từ máy cũ sang
#   sudo danama ten-mien                           ghi hoặc đổi các tên miền
#   sudo danama bo-do                              nối bộ dò chấm công Wi-Fi
#   sudo danama doi-mat-khau                       ai còn dùng mật khẩu mặc định thì nhận mật khẩu riêng
#   sudo danama mo-internet | dong-internet        mở, đóng đường ra Internet
#   sudo danama trang-thai | sao-luu | thu-khoi-phuc
set -euo pipefail
GOC=${DANAMA_GOC:-/srv/danama}; TEN=${DANAMA_TEN:-danama}
APP=$GOC/app; ENVF=$GOC/.env; BODO=$GOC/bo-do; BODO_DL=$GOC/bo-do-du-lieu; SAOLUU=$GOC/sao-luu; NGOAI=danama-ngoai
CHUA_CO=crm.invalid   # giữ chỗ khi chưa có tên miền
noi() { printf '\n== %s\n' "$*"; }
loi() { printf '\nLỖI: %s\n' "$*" >&2; exit 1; }
lay() { sed -n "s/^$1=//p" "$ENVF" 2>/dev/null | tail -1; }
dat() {   # ghi một dòng vào .env, không in giá trị
  local tam; tam=$(mktemp "$GOC/.env.XXXXXX"); chmod 600 "$tam"
  grep -v "^$1=" "$ENVF" > "$tam" 2>/dev/null || true
  printf '%s=%s\n' "$1" "$2" >> "$tam"; mv "$tam" "$ENVF"
}
dc() { (cd "$APP" && docker compose -p "$TEN" --env-file "$ENVF" -f docker-compose.prod.yml -f deploy/pi/docker-compose.pi.yml "$@"); }
sql() { dc exec -T postgres psql -U spa -d "${2:-spa}" -v ON_ERROR_STOP=1 -qtAc "$1" < /dev/null; }
khoa() { head -c 32 /dev/urandom | base64 | tr '+/' '-_' | tr -d '\n'; }
ten_mien() { [[ $1 =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$ ]]; }
mang() { ip -4 route get 1.1.1.1 | sed -n 's/.* dev \([^ ]*\).* src \([^ ]*\).*/\1 \2/p'; }
dem() {   # số dòng từng bảng, để so trước và sau khi chuyển
  sql "select format('select %L || '' '' || count(*) from %I;', tablename, tablename) from pg_tables where schemaname='public' order by tablename" \
    | dc exec -T postgres psql -U spa -d spa -qtA
}
cho_khoe() {
  local i; for i in $(seq 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$TEN-api-1" 2>/dev/null)" = healthy ] && return 0; sleep 3; done
  dc logs --tail 30 api; loi "CRM chưa chạy được, xem dòng lỗi ở trên."
}

kiem_may() {
  noi "Kiểm tra máy"
  [ "$(uname -m)" = aarch64 ] || loi "Cần Raspberry Pi OS bản 64-bit, máy này là $(uname -m)."
  case $(findmnt -no SOURCE /) in *mmcblk*) loi "Hệ điều hành đang chạy từ thẻ nhớ. Hãy cài lên SSD rồi khởi động từ SSD (mục 2 trong hướng dẫn).";; esac
  [ "$(df --output=avail -BG / | tail -1 | tr -dc 0-9)" -ge 20 ] || loi "Ổ còn dưới 20GB trống."
  docker compose version >/dev/null 2>&1 || loi "Chưa có Docker. Làm mục 3 trong hướng dẫn trước."
  local ban; ban=$(docker compose version --short | tr -d v)
  [ "$(printf '2.24.4\n%s\n' "$ban" | sort -V | head -1)" = 2.24.4 ] || loi "Docker Compose $ban cũ quá, cần từ 2.24.4."
}
hoi_cau_hinh() {
  if [ ! -f "$ENVF" ]; then
    (umask 077; : > "$ENVF")
    dat POSTGRES_PASSWORD "$(khoa | tr -d '=')"; dat LLM_PROVIDER none
    dat SECRET_KEY "$(khoa)"; dat DATA_ENCRYPTION_KEYS "$(khoa)"; dat BACKUP_ENCRYPTION_KEY "$(khoa)"
    dat BACKUP_HOST_DIR "$SAOLUU"
  fi
  local ten hoi gia
  for ten in "SPA_DOMAIN|Tên miền CRM cho nhân viên, vd crm.tenmien.vn (Enter nếu chưa có)" "WEBSITE_DOMAIN|Tên miền website Danama (Enter nếu chưa có)" "APEC_DOMAIN|Tên miền website APEC (Enter nếu chưa có)" "MASSAGE_DOMAIN|Tên miền website massage (Enter nếu chưa có)"; do
    hoi=${ten#*|}; ten=${ten%%|*}
    [ -z "$(lay "$ten")" ] || continue
    while :; do
      read -rp "$hoi: " gia; gia=${gia,,}
      if [ -z "$gia" ]; then [ "$ten" != SPA_DOMAIN ] || dat SPA_DOMAIN "$CHUA_CO"; break; fi
      if ten_mien "$gia"; then dat "$ten" "$gia"; break; fi
      echo "Chỉ ghi tên miền, không có https:// hay dấu /."
    done
  done
  dat ALLOWED_ORIGINS "[\"https://$(lay SPA_DOMAIN)\"]"; dat PUBLIC_BASE_URL "https://$(lay SPA_DOMAIN)"
}
doi_ten_mien() {
  [ -f "$ENVF" ] || loi "Chưa cài. Làm mục 4 trong hướng dẫn trước."
  local ten cu; for ten in SPA_DOMAIN WEBSITE_DOMAIN APEC_DOMAIN MASSAGE_DOMAIN; do
    cu=$(lay "$ten"); if [ -n "$cu" ] && [ "$cu" != "$CHUA_CO" ]; then
      read -rp "Đang dùng $cu. Enter để giữ, gõ d để đổi: " REPLY; [ "$REPLY" = d ] || continue; fi
    dat "$ten" ""; done
  hoi_cau_hinh
  if [ -f "$BODO_DL/crm.json" ]; then
    sed -i "s#\"web\":\"[^\"]*\"#\"web\":\"https://$(lay SPA_DOMAIN)\"#" "$BODO_DL/crm.json"; systemctl restart danama-bo-do 2>/dev/null || true; fi
  dung_len; noi "Đã ghi tên miền. CRM: $(lay SPA_DOMAIN)"
}
cai_he_thong() {
  noi "Cài phần cần thiết của hệ điều hành"
  apt-get update -q; DEBIAN_FRONTEND=noninteractive apt-get install -yq rclone ufw unattended-upgrades python3 >/dev/null
  timedatectl set-timezone Asia/Ho_Chi_Minh; systemctl enable -q --now docker
  dpkg-reconfigure -f noninteractive unattended-upgrades
  local card diachi lan; read -r card diachi <<< "$(mang)"; lan=$(ip -4 route show dev "$card" proto kernel scope link | awk '{print $1; exit}')
  # Từ mạng phòng khám chỉ vào được SSH và trang của bộ dò. CRM và website chỉ ra ngoài qua Tunnel.
  ufw default deny incoming >/dev/null; ufw allow from "$lan" to any port 22 proto tcp >/dev/null
  ufw allow from "$lan" to any port 8015 proto tcp >/dev/null; ufw --force enable >/dev/null
  cat > /etc/systemd/system/danama-sao-luu-ngoai.service <<UNIT
[Unit]
Description=Danama: chép bản sao lưu (đã mã hóa) ra nơi khác
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/bin/rclone copy $SAOLUU $NGOAI:Danama-sao-luu
ExecStartPost=/bin/sh -c 'date "+%%H:%%M %%d/%%m/%%Y" > $GOC/chep-ra-ngoai.txt'
UNIT
  cat > /etc/systemd/system/danama-sao-luu-ngoai.timer <<UNIT
[Unit]
Description=Danama: chép bản sao lưu ra nơi khác lúc 02:30
[Timer]
OnCalendar=*-*-* 02:30:00
Persistent=true
[Install]
WantedBy=timers.target
UNIT
  systemctl daemon-reload
}
cai_ma() {
  local nguon; nguon=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
  [ -f "$nguon/web/dist/index.html" ] && [ -f "$nguon/docker-compose.prod.yml" ] || loi "Hãy chạy danama.sh ở trong gói mã vừa giải nén."
  mkdir -p "$GOC" "$BODO" "$BODO_DL" "$SAOLUU"; chmod 755 "$GOC"
  [ "$nguon" != "$APP" ] || return 0
  if [ -d "$APP" ]; then
    noi "Sao lưu trước khi cập nhật"
    dc exec -T backup python scripts/backup.py < /dev/null || loi "Không sao lưu được nên chưa cập nhật gì."
    rm -rf "$GOC/app.truoc"; mv "$APP" "$GOC/app.truoc"
  fi
  cp -r "$nguon" "$APP"; ln -sfn "$ENVF" "$APP/.env"; cp "$APP"/bo-do/*.py "$BODO/"
}
cai_dat() {
  kiem_may; cai_he_thong; cai_ma; hoi_cau_hinh
  chown 10001 "$SAOLUU"; chmod 700 "$SAOLUU"
  ln -sfn "$APP/deploy/pi/danama.sh" /usr/local/bin/danama; chmod +x "$APP/deploy/pi/danama.sh"
  dung_len
  if systemctl cat danama-bo-do >/dev/null 2>&1; then systemctl restart danama-bo-do; fi
  noi "Đã cài xong. CRM chưa mở ra Internet."
  [ "$(sql 'select count(*) from organizations')" != 0 ] || echo "Bước sau: sudo danama nap-du-lieu <thư mục du-lieu-...>"
}
dung_len() { noi "Dựng và bật hệ thống (lần đầu khoảng vài phút)"; dc build -q; dc up -d; cho_khoe; }

nap_du_lieu() {
  local tu=${1:-}; [ -f "$tu/spa.dump" ] && [ -f "$tu/bi-mat.env" ] && [ -f "$tu/dem.txt" ] || loi "Dùng: sudo danama nap-du-lieu <thư mục có spa.dump>"
  tu=$(cd "$tu" && pwd)
  dc up -d postgres; local i; for i in $(seq 30); do sql 'select 1' >/dev/null 2>&1 && break; sleep 1; done
  local co; co=$(sql "select to_regclass('public.organizations') is not null")
  if [ "$co" = t ] && [ "$(sql 'select count(*) from organizations')" != 0 ]; then
    echo "Máy này ĐÃ CÓ dữ liệu. Nạp vào sẽ THAY TOÀN BỘ dữ liệu đang có trên Pi (có sao lưu trước)."
    read -rp "Gõ THAY để làm: " i; [ "$i" = THAY ] || loi "Chưa làm gì."
    dc run --rm -T backup python scripts/backup.py < /dev/null || loi "Không sao lưu được nên dừng lại."
    cp -p "$ENVF" "$ENVF.truoc-$(date +%Y%m%d-%H%M%S)"   # bản sao lưu trên cần đúng khóa cũ
  fi
  noi "Nạp dữ liệu"
  dc --profile internet stop api jobs backup website website-apec massage massage-crm cloudflared caddy >/dev/null 2>&1 || true
  sql "set client_min_messages=warning; drop schema public cascade; create schema public"
  dc exec -T postgres pg_restore -U spa -d spa --no-owner --no-acl --exit-on-error --single-transaction < "$tu/spa.dump"
  dem | tr -d '\r' > "$GOC/dem-moi.txt"
  tr -d '\r' < "$tu/dem.txt" | diff - "$GOC/dem-moi.txt" || loi "Số dòng không khớp với máy cũ, chưa bật hệ thống."
  echo "Khớp $(wc -l < "$GOC/dem-moi.txt") bảng với máy cũ."; rm -f "$GOC/dem-moi.txt"
  local ten; for ten in SECRET_KEY DATA_ENCRYPTION_KEYS BACKUP_ENCRYPTION_KEY LLM_PROVIDER; do   # cùng khóa thì mới đọc được dữ liệu cũ
    local gia; gia=$(sed -n "s/^$ten=//p" "$tu/bi-mat.env" | tr -d '\r' | tail -1); [ -z "$gia" ] || dat "$ten" "$gia"; done
  dc create api >/dev/null 2>&1 || true
  docker run --rm --network none -v "${TEN}_spa_storage:/s" -v "$tu:/tu:ro" postgres:16 sh -c 'if [ -d /tu/tep ]; then cp -a /tu/tep/. /s/; fi; chown -R 10001:10001 /s'
  if [ -f "$tu/cham-cong.sqlite" ]; then
    systemctl stop danama-bo-do 2>/dev/null || true
    rm -f "$BODO_DL"/cham-cong.sqlite*; cp "$tu/cham-cong.sqlite" "$BODO_DL/"
  fi
  dc up -d; cho_khoe
  noi "Đã nạp xong. Kiểm tra ổn rồi thì xóa thư mục $tu (có dữ liệu khách và khóa)."
}

bo_do() {
  local co card diachi lan; read -r card diachi <<< "$(mang)"; lan=$(ip -4 route show dev "$card" proto kernel scope link | awk '{print $1; exit}')
  read -rp "Pi đang đặt ở chi nhánh nào [Danama]: " co; co=${co:-Danama}
  noi "Nối bộ dò Wi-Fi $co, địa chỉ http://$diachi:8015"
  id bodo >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin bodo
  local k; k=$(dc exec -T api python scripts/wifi_site.py --branch "$co" --url "http://$diachi:8015" < /dev/null | tail -1 | tr -d '\r')
  [ ${#k} -gt 40 ] || loi "CRM chưa cấp khóa cho bộ dò."
  (umask 077; printf '{"api":"http://127.0.0.1:%s/api/v1","web":"https://%s","key":"%s"}' "$(lay PI_PORT | grep . || echo 8010)" "$(lay SPA_DOMAIN)" "$k" > "$BODO_DL/crm.json")
  chown -R bodo: "$BODO_DL"; chmod 700 "$BODO_DL"
  cat > /etc/systemd/system/danama-bo-do.service <<UNIT
[Unit]
Description=Danama: bộ dò chấm công Wi-Fi
After=network-online.target time-sync.target docker.service
Wants=network-online.target
[Service]
User=bodo
Environment=TZ=Asia/Ho_Chi_Minh PYTHONUTF8=1 CCW_DATA=$BODO_DL CCW_NET=$lan
ExecStart=/usr/bin/python3 -B $BODO/cham_cong_wifi.py --man-hinh
Restart=always
RestartSec=10
AmbientCapabilities=CAP_NET_RAW
CapabilityBoundingSet=CAP_NET_RAW
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=$BODO_DL
[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload; systemctl enable -q danama-bo-do; systemctl restart danama-bo-do; sleep 5
  systemctl is-active -q danama-bo-do || { journalctl -u danama-bo-do -n 20 --no-pager; loi "Bộ dò chưa chạy được."; }
  echo "Bộ dò đang chạy. Đặt cố định địa chỉ $diachi cho Pi trong modem."
}

mat_khau_chung() {   # ai còn dùng mật khẩu mặc định; mật khẩu đi qua stdin, không ghi lại
  dc exec -T api python -c '
import sys
from sqlalchemy import select
from spa.db import SessionLocal
from spa.models import Membership, User
from spa.security import verify_password
mk = sys.stdin.readline().rstrip("\r\n")
with SessionLocal() as s:
    dung = select(Membership.user_id).where(Membership.status == "active")
    for u in s.execute(select(User).where(User.is_active.is_(True), User.id.in_(dung)).order_by(User.email)).scalars():
        if verify_password(mk, u.password_hash): print(u.email)'
}
doi_mat_khau() {   # danh sách mật khẩu mới chỉ ghi vào một tệp của người chạy lệnh, không hiện ra màn hình
  cho_khoe
  local mk nguoi=${SUDO_USER:-root} tep; read -rsp "Gõ mật khẩu mặc định đã phát cho nhân viên: " mk; echo; [ -n "$mk" ] || loi "Chưa gõ mật khẩu."
  tep=$(getent passwd "$nguoi" | cut -d: -f6)/mat-khau-moi-$(date +%Y%m%d-%H%M).csv
  (umask 077; printf '%s\n' "$mk" | dc exec -T api python -c '
import sys
from sqlalchemy import select
from scripts.accounts import password
from spa.db import SessionLocal
from spa.models import Membership, User
from spa.security import verify_password
from spa.services.signin import set_password
mk = sys.stdin.readline().rstrip("\r\n")
dong = ["Họ tên,Tài khoản,Mật khẩu mới"]
with SessionLocal() as s:
    dung = select(Membership.user_id).where(Membership.status == "active")
    for u in s.execute(select(User).where(User.is_active.is_(True), User.id.in_(dung)).order_by(User.email)).scalars():
        if verify_password(mk, u.password_hash):
            moi = password(); set_password(u, moi); dong.append(f"\"{u.full_name}\",{u.email},{moi}")
    print("\ufeff" + "\n".join(dong), flush=True)
    s.commit()' > "$tep") || { rm -f "$tep"; loi "Chưa đổi được mật khẩu nào."; }
  mk=; chown "$nguoi:" "$tep"
  echo "Đã đổi $(($(wc -l < "$tep") - 1)) tài khoản. Danh sách: $tep. Phát riêng cho từng người rồi xóa tệp này."
}
mo_internet() {
  noi "Kiểm tra trước khi mở ra Internet"
  local crm mk con; crm=$(lay SPA_DOMAIN); [ "$crm" != "$CHUA_CO" ] || crm=
  local web="$(lay WEBSITE_DOMAIN) $(lay APEC_DOMAIN) $(lay MASSAGE_DOMAIN)"
  [ -n "${crm}${web// /}" ] || loi "Chưa có tên miền nào. Chạy trước: sudo danama ten-mien"
  cho_khoe
  if [ -z "$crm" ]; then echo "Chưa có tên miền CRM: chỉ mở website, CRM vẫn đóng."; else
  read -rsp "Gõ mật khẩu mặc định đã phát cho nhân viên (để kiểm tra, không lưu lại): " mk; echo
  [ -n "$mk" ] || loi "Chưa gõ mật khẩu."
  con=$(printf '%s\n' "$mk" | mat_khau_chung); mk=
  [ -z "$con" ] || loi "Các tài khoản sau vẫn dùng mật khẩu mặc định, ai ở ngoài cũng thử được. Đổi hoặc khóa trước:
$con"
  fi
  if [ -z "$(lay TUNNEL_TOKEN)" ]; then
    local t; read -rsp "Dán mã Cloudflare Tunnel (không hiện ra màn hình): " t; echo
    [[ $t =~ (eyJ[A-Za-z0-9_=-]{60,}) ]] || loi "Mã không đúng dạng: phải có chuỗi dài bắt đầu bằng eyJ."; t=${BASH_REMATCH[1]}   # dán cả dòng lệnh cũng được
    dat TUNNEL_TOKEN "$t"
  fi
  if rclone listremotes 2>/dev/null | grep -qx "$NGOAI:"; then
    systemctl start danama-sao-luu-ngoai.service || loi "Chưa chép được bản sao lưu ra ngoài."
    systemctl enable -q --now danama-sao-luu-ngoai.timer
  elif [ -n "$crm" ]; then loi "Chưa có nơi chép bản sao lưu ra ngoài (mục 7 trong hướng dẫn)."
  else echo "CẢNH BÁO: bản sao lưu mới chỉ nằm trên Pi, chưa chép ra ngoài (mục 7 trong hướng dẫn)."; fi
  dat COMPOSE_PROFILES internet; dc up -d
  local ten i; for ten in $crm $web; do
    local thu=health; [ "$ten" != "$(lay MASSAGE_DOMAIN)" ] || thu=api/health
    for i in $(seq 20); do if curl -fsS -m 10 "https://$ten/$thu" >/dev/null 2>&1; then echo "Mở được https://$ten"; continue 2; fi; sleep 3; done
    echo "CHƯA mở được https://$ten: xem lại tên miền trong Cloudflare (mục 6)."
  done
}
dong_internet() { dat COMPOSE_PROFILES ""; dc --profile internet rm -sf cloudflared; echo "Đã đóng. Hệ thống vẫn chạy trong Pi."; }

thu_khoi_phuc() {
  ls "$SAOLUU"/spa-*.enc >/dev/null 2>&1 || loi "Chưa có bản sao lưu nào. Chạy trước: sudo danama sao-luu"
  sql "drop database if exists spa_check with (force)" 2>/dev/null; sql "create database spa_check"
  dc exec -T -e RESTORE_CHECK_DATABASE_URL="postgresql+psycopg://spa:$(lay POSTGRES_PASSWORD)@postgres:5432/spa_check" backup python scripts/restore_check.py < /dev/null && local ok=1 || local ok=0
  sql "drop database if exists spa_check with (force)"; [ $ok = 1 ]
}
trang_thai() {
  dc ps --format 'table {{.Service}}\t{{.Status}}'
  printf 'Bộ dò Wi-Fi: '; systemctl is-active danama-bo-do 2>/dev/null || true
  local moi; moi=$(ls -t "$SAOLUU"/spa-*.enc 2>/dev/null | head -1 || true); echo "Sao lưu mới nhất: $(basename "${moi:-CHƯA có, chạy: sudo danama sao-luu}")"
  if systemctl is-failed -q danama-sao-luu-ngoai.service; then echo "CẢNH BÁO: lần chép bản sao lưu ra ngoài gần nhất bị LỖI. Xem: journalctl -u danama-sao-luu-ngoai -n 20"; fi
  echo "Chép ra ngoài lần cuối: $(cat "$GOC/chep-ra-ngoai.txt" 2>/dev/null || echo 'CHƯA chép lần nào')"
  df -h / | awk 'NR==2{print "Ổ còn trống: "$4" / "$2}'; free -h | awk 'NR==2{print "Bộ nhớ còn: "$7" / "$2}'
  if command -v vcgencmd >/dev/null; then vcgencmd measure_temp; [ "$(vcgencmd get_throttled)" = throttled=0x0 ] || echo "CẢNH BÁO: nguồn yếu hoặc quá nóng ($(vcgencmd get_throttled))"; fi
}

[ "${DANAMA_THU:-}" = 1 ] || [ "$(id -u)" = 0 ] || loi "Chạy với sudo."
case ${1:-} in
  cai-dat) cai_dat;; nap-du-lieu) nap_du_lieu "${2:-}";; ten-mien) doi_ten_mien;; bo-do) bo_do;; doi-mat-khau) doi_mat_khau;; mo-internet) mo_internet;; dong-internet) dong_internet;;
  sao-luu) dc exec -T backup python scripts/backup.py < /dev/null;; thu-khoi-phuc) thu_khoi_phuc;; trang-thai) trang_thai;;
  _dung-len) dung_len;; _mat-khau) mat_khau_chung;;   # cho bài thử
  *) sed -n '2,10p' "$(readlink -f "$0")"; exit 1;;
esac
