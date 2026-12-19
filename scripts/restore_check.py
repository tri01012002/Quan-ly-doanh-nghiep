"""Check that a backup really restores (do this once a month, and after changing the backup setup).

    python scripts/restore_check.py                      # newest backup in BACKUP_DIR
    python scripts/restore_check.py backups/spa-....enc  # a given one
    python scripts/restore_check.py FILE --restore-to storage/restored.db   # SQLite: write it out as a database

SQLite backups are checked in a temporary file; PostgreSQL ones are restored into RESTORE_CHECK_DATABASE_URL (a
scratch database that gets wiped, never the live one). Exit code 0 only when everything matches.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spa import backup  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("backup", nargs="?", help="backup file (default: newest in BACKUP_DIR)")
    parser.add_argument("--restore-to", help="SQLite only: write the restored database to this file")
    parser.add_argument("--force", action="store_true", help="with --restore-to: overwrite (stop the API first)")
    args = parser.parse_args()
    try:
        path = Path(args.backup) if args.backup else backup.latest()
        result = backup.check_restore(path)
        print("\n".join(result.lines))
        if not result.ok:
            print("RESTORE CHECK FAILED")
            return 1
        print("Restore check passed")
        if args.restore_to:
            print(f"Written to {backup.restore_sqlite(path, args.restore_to, force=args.force)}")
    except backup.BackupError as exc:
        print(f"FAILED: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
