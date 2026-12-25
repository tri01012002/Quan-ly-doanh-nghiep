"""Encrypted backup of the database (README: Kế hoạch bảo mật hệ thống → sao lưu).

    python scripts/backup.py --new-key          # print a new BACKUP_ENCRYPTION_KEY (put it in .env + password manager)
    python scripts/backup.py                    # one backup now into BACKUP_DIR, prune older than BACKUP_KEEP_DAYS
    python scripts/backup.py --daily-at 02:00   # keep running, one backup a day (docker-compose.prod.yml)
    python scripts/backup.py --restore-drive storage/drive_restored   # documents back from BACKUP_DIR/drive
    python scripts/backup.py --restore-records storage/record_files_restored   # X-rays, photos, consents back

Then once a month: python scripts/restore_check.py
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spa import backup  # noqa: E402

log = logging.getLogger("spa.backup")


def _once(args) -> int:
    try:
        manifest = backup.make_backup(out_dir=args.out, keep_days=args.keep_days)
    except backup.BackupError as exc:
        log.error("Backup FAILED: %s", exc)
        return 1
    rows = ", ".join(f"{t} {n}" for t, n in manifest["row_counts"].items() if n)
    log.info("Backup ok: %s (%d bytes, migration %s; %s)", manifest["file"], manifest["size"],
             manifest["alembic_version"], rows)
    if manifest.get("copied_to"):
        log.info("Copied to %s", manifest["copied_to"])
    if manifest["pruned"]:
        log.info("Removed %d old file(s)", len(manifest["pruned"]))
    return 0


def _seconds_until(hhmm: str) -> float:
    hour, minute = (int(x) for x in hhmm.split(":"))
    now = datetime.now()
    nxt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if nxt <= now:
        nxt += timedelta(days=1)
    return (nxt - now).total_seconds()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--new-key", action="store_true", help="print a new BACKUP_ENCRYPTION_KEY and exit")
    parser.add_argument("--out", help="folder (default BACKUP_DIR)")
    parser.add_argument("--keep-days", type=int, help="default BACKUP_KEEP_DAYS")
    parser.add_argument("--restore-drive", metavar="FOLDER",
                        help="decrypt the backed-up documents into FOLDER, then point DRIVE_DIR at it")
    parser.add_argument("--restore-records", metavar="FOLDER",
                        help="decrypt the files of treatment records into FOLDER, then point RECORD_FILES_DIR at it")
    parser.add_argument("--daily-at", metavar="HH:MM", help="keep running and back up every day at this time")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.new_key:
        print(backup.new_key())
        return 0
    if args.restore_drive:
        count = backup.restore_drive(args.out or backup.settings.BACKUP_DIR, args.restore_drive)
        log.info("Restored %d document(s) into %s", count, args.restore_drive)
        return 0
    if args.restore_records:
        count = backup.restore_drive(args.out or backup.settings.BACKUP_DIR, args.restore_records, folder="records")
        log.info("Restored %d record file(s) into %s", count, args.restore_records)
        return 0
    if not args.daily_at:
        return _once(args)
    while True:
        wait = _seconds_until(args.daily_at)
        log.info("Next backup in %.1f hours", wait / 3600)
        time.sleep(wait)
        _once(args)  # a failure is logged; the next day tries again


if __name__ == "__main__":
    sys.exit(main())
