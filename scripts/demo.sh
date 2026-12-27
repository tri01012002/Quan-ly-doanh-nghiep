#!/bin/sh
# Chạy demo trên macOS / Linux. Trong thư mục dự án:
#
#   sh scripts/demo.sh            # lần đầu: cài đặt, tạo dữ liệu demo theo ngày hôm nay, mở hệ thống
#   sh scripts/demo.sh --reset    # tạo lại dữ liệu demo từ đầu (sáng ngày demo)
#   sh scripts/demo.sh --phone    # cho điện thoại cùng Wi-Fi mở app khách và trang web
#
# Một địa chỉ duy nhất http://localhost:8000: API, trang quản lý (web/dist), app khách và trang web công khai.
# Không cần Node.js. Dữ liệu ở storage/demo_run.db, không đụng tới các tệp .db khác. Tắt: Ctrl+C.
set -eu
cd "$(dirname "$0")/.."
RESET=0; HOST=127.0.0.1; PORT="${PORT:-8000}"
for a in "$@"; do
  case "$a" in
    --reset) RESET=1 ;;
    --phone) HOST=0.0.0.0 ;;
    *) echo "Không hiểu tùy chọn $a"; exit 1 ;;
  esac
done

PY=.venv/bin/python
if [ ! -x "$PY" ]; then
  echo "1/3 Cài thư viện (lần đầu mất vài phút)..."
  if command -v uv >/dev/null 2>&1; then
    uv venv -q --python 3.12 .venv && uv pip install -q --python "$PY" -r requirements.txt
  else
    for c in python3.14 python3.13 python3.12 python3; do
      if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then SYS=$c; break; fi
    done
    [ -n "${SYS:-}" ] || { echo "Cần Python 3.12 trở lên: https://www.python.org"; exit 1; }
    "$SYS" -m venv .venv && "$PY" -m pip install -q --disable-pip-version-check -r requirements.txt
  fi
fi

export DATABASE_URL="sqlite:///./storage/demo_run.db" DRIVE_DIR=./storage/drive_demo CALL_RECORDINGS_DIR=./storage/demo_recordings PYTHONIOENCODING=utf-8
# Không có khóa AI: trợ lý chat chạy bằng quy tắc có sẵn. Đặt LLM_PROVIDER=anthropic và ANTHROPIC_API_KEY để dùng Claude.
export LLM_PROVIDER="${LLM_PROVIDER:-rules}"
# Demo: khóa sao lưu tạo riêng cho máy này để thử nút "Sao lưu ngay".
KEYFILE=storage/demo_run.key
[ -f "$KEYFILE" ] || (umask 077; "$PY" scripts/backup.py --new-key > "$KEYFILE")
BACKUP_ENCRYPTION_KEY="$(cat "$KEYFILE")"; export BACKUP_ENCRYPTION_KEY
export BACKUP_DIR=./storage/demo_backups
# Bản cũ được cất lại, không xóa: ai lỡ nhập gì vào đó vẫn tìm lại được.
if [ "$RESET" = 1 ] && [ -f storage/demo_run.db ]; then
  mkdir -p storage/demo_backups
  for f in storage/demo_run.db storage/demo_run.db-wal storage/demo_run.db-shm; do
    [ ! -f "$f" ] || mv "$f" "storage/demo_backups/$(date +%Y%m%d-%H%M%S)-$(basename "$f")"
  done
fi
echo "2/3 Chuẩn bị dữ liệu demo..."
"$PY" -m alembic upgrade head >/dev/null 2>&1 || { "$PY" -m alembic upgrade head; exit 1; }
"$PY" scripts/seed_demo.py
SPA=$("$PY" -c "from sqlalchemy import select; from spa.db import SessionLocal; from spa.models import Organization; print(SessionLocal().execute(select(Organization.id)).scalar())")

echo "3/3 Mở hệ thống"
SHOW=localhost
if [ "$HOST" = 0.0.0.0 ]; then SHOW=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}'); fi
echo ""
echo "  Trang quản lý : http://$SHOW:$PORT            (mật khẩu mọi tài khoản: Demo-spa-2026)"
echo "  App khách     : http://$SHOW:$PORT/app.html?spa=$SPA"
echo "  Trang web     : http://$SHOW:$PORT/site"
echo ""
# Tác vụ nền: nhắc lịch, tự chia khách, tự xuất hóa đơn, đồng bộ... chạy cùng máy chủ và tắt cùng máy chủ.
"$PY" -m spa.jobs --interval 20 >storage/demo_jobs.log 2>&1 &
JOBS=$!
# Dữ liệu demo tự phát sinh theo giờ: lịch hẹn, thu tiền, hóa đơn, kho, chấm công, nghỉ phép.
DEMO_LIVE=true "$PY" scripts/demo_live.py >storage/demo_live.log 2>&1 &
LIVE=$!
trap 'kill $JOBS $LIVE 2>/dev/null || true' EXIT INT TERM
"$PY" -m uvicorn spa.main:app --host "$HOST" --port "$PORT"
