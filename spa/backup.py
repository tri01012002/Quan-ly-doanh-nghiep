"""Encrypted backups and restore checks (scripts/backup.py, scripts/restore_check.py).

A backup is two files in BACKUP_DIR:

* ``spa-<time>.<sqlite|pgdump>.enc``: a consistent copy of the database (SQLite backup API, or ``pg_dump -Fc``),
  encrypted with Fernet (AES-128 + HMAC: a changed byte is detected, not silently restored) under
  BACKUP_ENCRYPTION_KEY, a key kept apart from the backups and from DATA_ENCRYPTION_KEYS;
* ``spa-<time>.json``: what was in it (migration version, row counts, SHA-256 of the encrypted file), so a
  restore can be checked against it. It holds no customer data;
* ``drive/<organization>/<file id>.enc``: staff documents and chat files (DRIVE_DIR), each encrypted once with the
  same key. Files never change after upload, so each backup only adds the new ones (``restore_drive`` puts them back);
* ``records/<organization>/<file id>.enc``: X-rays, photos and signed consents of the treatment records
  (RECORD_FILES_DIR), kept the same way (``restore_drive(..., folder="records")``).

Call recordings are left out on purpose: they are deleted after each call centre's retention period, and a copy here
would outlive it.

A restore check decrypts into a temporary place, never over the live database, and compares.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from spa.config import settings

# Tables counted in the manifest and compared after a restore (the ones losing rows would hurt most).
KEY_TABLES = ("organizations", "branches", "users", "customers", "employees", "services", "bookings", "payments",
              "treatment_plans", "invoices", "expenses", "stock_movements", "config_changes")
PREFIX = "spa-"


class BackupError(RuntimeError):
    pass


@dataclass
class CheckResult:
    ok: bool
    lines: list[str]


def new_key() -> str:
    return Fernet.generate_key().decode()


def _fernet(key: str | None = None) -> Fernet:
    key = key if key is not None else settings.BACKUP_ENCRYPTION_KEY
    if not key:
        raise BackupError("BACKUP_ENCRYPTION_KEY is empty: create one with  python scripts/backup.py --new-key  "
                          "and keep a copy in the owner's password manager, not next to the backups")
    try:
        return Fernet(key.encode())
    except ValueError as exc:
        raise BackupError("BACKUP_ENCRYPTION_KEY is not a valid key") from exc


def _sqlite_path(url: str) -> Path:
    database = make_url(url).database
    if not database:
        raise BackupError("SQLite DATABASE_URL has no file")
    return Path(database)


def _pg_url(url: str) -> str:
    """postgresql+psycopg://... -> postgresql://... for pg_dump / pg_restore."""
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


def _counts(url: str) -> dict:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            tables = set(inspect(conn).get_table_names())
            counts = {t: conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar_one() for t in KEY_TABLES if t in tables}
            version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none() \
                if "alembic_version" in tables else None
    finally:
        engine.dispose()
    return {"alembic_version": version, "row_counts": counts}


def _dump(url: str, target: Path) -> str:
    """A consistent copy of the live database into ``target``; returns the kind (sqlite / pgdump)."""
    if url.startswith("sqlite"):
        source = _sqlite_path(url)
        if not source.exists():
            raise BackupError(f"Database file not found: {source}")
        with closing(sqlite3.connect(source)) as live, closing(sqlite3.connect(target)) as copy:
            live.backup(copy)  # safe while the API is writing
        return "sqlite"
    if url.startswith("postgresql"):
        result = subprocess.run(["pg_dump", "--format=custom", "--no-owner", f"--file={target}", f"--dbname={_pg_url(url)}"],
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise BackupError("pg_dump failed: " + result.stderr.strip()[-500:])
        return "pgdump"
    raise BackupError(f"Unsupported database: {make_url(url).drivername}")


def _write_private(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    try:
        os.chmod(tmp, 0o600)  # only the owner of the process reads backups
    except OSError:
        pass
    os.replace(tmp, path)


def make_backup(*, url: str | None = None, out_dir: str | Path | None = None, key: str | None = None,
                copy_dir: str | Path | None = None, keep_days: int | None = None, now: datetime | None = None) -> dict:
    """Back up, encrypt, write the manifest, copy to the second place, prune old backups. Returns the manifest."""
    url = url or settings.DATABASE_URL
    out = Path(out_dir or settings.BACKUP_DIR)
    out.mkdir(parents=True, exist_ok=True)
    fernet = _fernet(key)
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%d-%H%M%S")
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "dump"
        kind = _dump(url, raw)
        contents = _counts(f"sqlite:///{raw}") if kind == "sqlite" else _counts(url)
        encrypted = fernet.encrypt(raw.read_bytes())
    name = f"{PREFIX}{stamp}.{kind}.enc"
    _write_private(out / name, encrypted)
    manifest = {"file": name, "kind": kind, "created_at": (now or datetime.now(UTC)).isoformat(),
                "sha256": hashlib.sha256(encrypted).hexdigest(), "size": len(encrypted), **contents}
    _write_private(out / f"{PREFIX}{stamp}.json", json.dumps(manifest, indent=2).encode())
    second = copy_dir if copy_dir is not None else settings.BACKUP_COPY_DIR
    manifest["drive_files_added"] = backup_drive(out, fernet, second)
    manifest["record_files_added"] = backup_drive(out, fernet, second, settings.RECORD_FILES_DIR, folder="records")
    if second:
        Path(second).mkdir(parents=True, exist_ok=True)
        for f in (name, f"{PREFIX}{stamp}.json"):
            shutil.copy2(out / f, Path(second) / f)
        manifest["copied_to"] = str(second)
    manifest["pruned"] = prune(out, keep_days, now=now)
    return manifest


def backup_drive(out: Path, fernet: Fernet, second: str | Path | None = None,
                 drive_dir: str | Path | None = None, *, folder: str = "drive") -> int:
    """Encrypt each document not yet backed up into ``out/<folder>`` (and the second place). Returns how many."""
    source = Path(drive_dir or settings.DRIVE_DIR)
    if not source.is_dir():
        return 0
    added = 0
    for path in source.glob("*/*"):
        if not path.is_file() or path.suffix == ".part":
            continue
        rel = Path(folder) / path.parent.name / f"{path.name}.enc"
        if (out / rel).exists():
            continue
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        _write_private(out / rel, fernet.encrypt(path.read_bytes()))
        if second:
            (Path(second) / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out / rel, Path(second) / rel)
        added += 1
    return added


def restore_drive(backup_dir: str | Path, target: str | Path, *, key: str | None = None, folder: str = "drive") -> int:
    """Decrypt the backed-up documents into ``target`` (an empty or missing folder, then point DRIVE_DIR at it;
    ``folder="records"``: the files of treatment records, then RECORD_FILES_DIR)."""
    fernet, target = _fernet(key), Path(target)
    restored = 0
    for path in (Path(backup_dir) / folder).glob("*/*.enc"):
        dest = target / path.parent.name / path.name[:-4]
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            dest.write_bytes(fernet.decrypt(path.read_bytes()))
        except InvalidToken as exc:
            raise BackupError(f"Cannot decrypt {path.name}: wrong key or a damaged file") from exc
        restored += 1
    return restored


def prune(out_dir: str | Path, keep_days: int | None = None, *, now: datetime | None = None) -> list[str]:
    """Delete this tool's backups older than keep_days (by the time in their name); never other files."""
    days = keep_days if keep_days is not None else settings.BACKUP_KEEP_DAYS
    limit = (now or datetime.now(UTC)) - timedelta(days=days)
    removed = []
    for path in Path(out_dir).glob(f"{PREFIX}*"):
        try:
            when = datetime.strptime(path.name[len(PREFIX):len(PREFIX) + 15], "%Y%m%d-%H%M%S").replace(tzinfo=UTC)
        except ValueError:
            continue
        if when < limit:
            path.unlink()
            removed.append(path.name)
    return sorted(removed)


def latest(out_dir: str | Path | None = None) -> Path:
    files = sorted(Path(out_dir or settings.BACKUP_DIR).glob(f"{PREFIX}*.enc"))
    if not files:
        raise BackupError(f"No backup found in {out_dir or settings.BACKUP_DIR}")
    return files[-1]


def _manifest_for(backup: Path) -> dict | None:
    stem = backup.name.split(".")[0]
    path = backup.with_name(f"{stem}.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def decrypt_to(backup: Path, target: Path, key: str | None = None) -> str:
    """Decrypt a backup into ``target``; returns its kind. Raises BackupError on a wrong key or a damaged file."""
    data = backup.read_bytes()
    manifest = _manifest_for(backup)
    if manifest and hashlib.sha256(data).hexdigest() != manifest["sha256"]:
        raise BackupError("The backup file does not match its manifest (damaged or replaced)")
    try:
        plain = _fernet(key).decrypt(data)
    except InvalidToken as exc:
        raise BackupError("Cannot decrypt: wrong BACKUP_ENCRYPTION_KEY or a damaged file") from exc
    target.write_bytes(plain)
    return "pgdump" if backup.name.endswith(".pgdump.enc") else "sqlite"


def _only_newer_setting(stderr: str) -> bool:
    """pg_dump 17 (this image) writes SET transaction_timeout, which a PostgreSQL 16 server does not know. It changes
    nothing in the data, and the row counts are compared afterwards; any other error still fails the check."""
    return stderr.count("ERROR:") == 1 and 'unrecognized configuration parameter "transaction_timeout"' in stderr


def check_restore(backup: str | Path | None = None, *, key: str | None = None, scratch_url: str | None = None) -> CheckResult:
    """Restore into a temporary place and check it: integrity, migration version, row counts vs the manifest."""
    path = Path(backup) if backup else latest()
    lines = [f"Backup: {path.name}"]
    manifest = _manifest_for(path)
    if manifest is None:
        lines.append("! No manifest next to the file: cannot compare row counts")
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "restored"
        try:
            kind = decrypt_to(path, raw, key)
        except BackupError as exc:
            return CheckResult(False, [*lines, f"FAIL {exc}"])
        lines.append("ok   decrypted, checksum matches" if manifest else "ok   decrypted")
        if kind == "sqlite":
            with closing(sqlite3.connect(raw)) as conn:
                integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
                fk = conn.execute("PRAGMA foreign_key_check").fetchall()
            ok &= integrity == "ok"
            lines.append(f"{'ok  ' if integrity == 'ok' else 'FAIL'} integrity_check: {integrity}")
            ok &= not fk
            lines.append(f"{'ok  ' if not fk else 'FAIL'} foreign keys: {len(fk)} broken")
            restored = _counts(f"sqlite:///{raw}")
        else:
            target = scratch_url or settings.RESTORE_CHECK_DATABASE_URL
            if not target:
                return CheckResult(False, [*lines, "FAIL set RESTORE_CHECK_DATABASE_URL to a scratch PostgreSQL database"])
            if target == settings.DATABASE_URL:
                return CheckResult(False, [*lines, "FAIL RESTORE_CHECK_DATABASE_URL must not be the live database"])
            result = subprocess.run(["pg_restore", "--clean", "--if-exists", "--no-owner", f"--dbname={_pg_url(target)}", str(raw)],
                                    capture_output=True, text=True)
            if result.returncode != 0 and not _only_newer_setting(result.stderr):
                return CheckResult(False, [*lines, "FAIL pg_restore: " + result.stderr.strip()[-500:]])
            lines.append("ok   pg_restore into the scratch database")
            restored = _counts(target)
    if manifest:
        same_version = restored["alembic_version"] == manifest["alembic_version"]
        ok &= same_version
        lines.append(f"{'ok  ' if same_version else 'FAIL'} migration version {restored['alembic_version']}")
        for table, expected in manifest["row_counts"].items():
            got = restored["row_counts"].get(table)
            ok &= got == expected
            lines.append(f"{'ok  ' if got == expected else 'FAIL'} {table}: {got} rows (backup said {expected})")
    return CheckResult(ok, lines)


def restore_sqlite(backup: str | Path, target: str | Path, *, key: str | None = None, force: bool = False) -> Path:
    """Write a SQLite backup out as a database file (to start from after a loss). Never overwrites unless forced."""
    target = Path(target)
    if target.exists() and not force:
        raise BackupError(f"{target} exists: choose another file, or stop the API and pass --force")
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "restored"
        if decrypt_to(Path(backup), raw, key) != "sqlite":
            raise BackupError("This is a PostgreSQL backup: restore it with pg_restore (see README)")
        shutil.copyfile(raw, target)
    return target
