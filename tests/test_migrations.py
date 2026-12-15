"""Every migration runs on an empty database (a fresh install), and the newest one goes down and up again."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def _alembic(db: Path, *args: str) -> None:
    result = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, capture_output=True, text=True,
                            env={**__import__("os").environ, "DATABASE_URL": f"sqlite:///{db}", "PYTHONIOENCODING": "utf-8"})
    assert result.returncode == 0, result.stderr[-2000:]


def test_fresh_install_and_latest_down_up(tmp_path):
    db = tmp_path / "fresh.db"
    _alembic(db, "upgrade", "head")
    _alembic(db, "downgrade", "-1")
    _alembic(db, "upgrade", "head")
    with sqlite3.connect(db) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        assert not conn.execute("SELECT name FROM sqlite_master WHERE name LIKE '%tmp%'").fetchall()
        columns = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
    assert {"token_version", "mfa_secret", "mfa_enabled_at"} <= columns
