"""Every migration runs on an empty database (a fresh install, acceptance TC-012-06: another team can set the
system up from the handed-over code), ends with the tables and columns the code expects, and the newest one goes
down and up again."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from spa.db import Base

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


def test_migrations_build_the_full_schema_from_empty(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    found = inspect(engine)
    tables = set(found.get_table_names())
    for table in Base.metadata.sorted_tables:
        assert table.name in tables, table.name
        columns = {c["name"] for c in found.get_columns(table.name)}
        missing = {c.name for c in table.columns} - columns
        assert not missing, (table.name, missing)
    engine.dispose()
