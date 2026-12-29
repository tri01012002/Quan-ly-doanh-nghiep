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


def _row(conn: sqlite3.Connection, table: str, **given) -> None:
    """One row with every required column filled in."""
    values = dict(given)
    for _, name, kind, required, default, _ in conn.execute(f"PRAGMA table_info({table})").fetchall():
        if name not in values and required and default is None:
            values[name] = 1 if any(k in kind for k in ("INT", "BOOL", "NUM")) else "2026-12-01 09:00:00"
    conn.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", list(values.values()))


def test_sales_book_arrives_on_a_database_already_in_use(tmp_path):
    """0041 on SQLite with plans in it: the table other rows point at must not be rebuilt."""
    db = tmp_path / "used.db"
    _alembic(db, "upgrade", "0040")
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA ignore_check_constraints=ON")
        _row(conn, "organizations", id="org")
        _row(conn, "branches", id="branch", organization_id="org")
        _row(conn, "treatment_plans", id="plan", organization_id="org", branch_id="branch", status="accepted",
             accepted_at="2026-12-01 09:00:00")
        _row(conn, "treatment_plan_items", id="item", plan_id="plan", status="planned",
             unit_price_vnd=500_000, quantity=2, discount_vnd=100_000)
    _alembic(db, "upgrade", "head")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT id, sales_by_stage FROM treatment_plans").fetchall() == [("plan", 0)]
        assert conn.execute("SELECT plan_id, item_id, kind, amount_vnd FROM sales_entries").fetchall() == [("plan", "item", "sale", 900_000)]
