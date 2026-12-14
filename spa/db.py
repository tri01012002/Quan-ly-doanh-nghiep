"""Database engine, session factory and shared column types."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from spa.config import settings


def new_id() -> str:
    return str(uuid.uuid4())


class UTCDateTime(TypeDecorator):
    """Timezone-aware datetime stored as UTC.

    SQLite drops tzinfo, PostgreSQL keeps it. Values are always returned as
    aware UTC datetimes so comparisons never mix naive and aware values.
    Naive input is rejected: callers must say which timezone they mean.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("naive datetime is not allowed; pass an aware datetime")
        value = value.astimezone(UTC)
        if dialect.name == "sqlite":
            return value.replace(tzinfo=None)
        return value

    def process_result_value(self, value: datetime | None, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class Base(DeclarativeBase):
    pass


def _resolve_url(url: str) -> str:
    if url.startswith("sqlite:///./"):
        relative = url.removeprefix("sqlite:///./")
        path = Path(__file__).resolve().parent.parent / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{path}"
    return url


def make_engine(url: str | None = None) -> Engine:
    resolved = _resolve_url(url or settings.DATABASE_URL)
    if resolved.startswith("sqlite"):
        engine = create_engine(
            resolved,
            echo=settings.SQLALCHEMY_ECHO,
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - driver hook
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine
    return create_engine(resolved, echo=settings.SQLALCHEMY_ECHO, pool_pre_ping=True)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def configure_engine(new_engine: Engine) -> None:
    """Point the session factory at another engine (tests, scripts)."""
    global engine
    engine = new_engine
    SessionLocal.configure(bind=new_engine)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
