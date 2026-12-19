"""A new installation runs every migration from an empty database (acceptance TC-012-06: another team can
set the system up from the handed-over code), and ends with the tables and columns the code expects."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from spa.db import Base

ROOT = Path(__file__).resolve().parent.parent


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
