"""Encryption of secrets stored in the database (channel tokens, call centre keys).

Columns typed ``EncryptedText`` hold ``enc1:<Fernet token>``; code reads and writes plain strings. The keys
come from ``DATA_ENCRYPTION_KEYS`` (comma-separated Fernet keys): the first encrypts, every one decrypts, so a
key is rotated by putting the new one first, running ``scripts/rotate_secrets.py``, then dropping the old one.
The key is separate from ``SECRET_KEY`` so changing the login-token key never makes stored secrets unreadable.

A value without the prefix is a secret saved before encryption existed: it is read as is and encrypted by
migration 0008 (or the next time it is saved).
"""

from __future__ import annotations

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from sqlalchemy import Text, bindparam, inspect, text
from sqlalchemy.engine import Connection
from sqlalchemy.types import TypeDecorator

from spa.config import settings

PREFIX = "enc1:"
# Development only, so a fresh checkout works with no setup; production refuses to start with it.
DEV_DATA_KEY = base64.urlsafe_b64encode(hashlib.sha256(b"spa-dev-only-data-encryption-key").digest()).decode()
# Every column typed EncryptedText: what the migration and the rotation script rewrite.
SECRET_COLUMNS = (
    ("channel_accounts", "access_token"),
    ("call_accounts", "signing_secret"),
    ("call_accounts", "api_key_secret"),
    ("invoice_settings", "certificate_p12"),
    ("invoice_settings", "certificate_password"),
    ("users", "mfa_secret"),
    ("service_records", "findings"),
    ("service_records", "treatment"),
    ("service_records", "advice"),
    ("service_records", "chart"),
)


class SecretUnreadable(RuntimeError):
    """A stored secret was encrypted with a key that is not in DATA_ENCRYPTION_KEYS."""


def generate_key() -> str:
    return Fernet.generate_key().decode()


def configured_keys(value: str | None = None) -> list[str]:
    raw = settings.DATA_ENCRYPTION_KEYS if value is None else value
    return [k.strip() for k in raw.split(",") if k.strip()] or [DEV_DATA_KEY]


@lru_cache(maxsize=4)
def _fernet(keys: tuple[str, ...]) -> MultiFernet:
    try:
        return MultiFernet([Fernet(k) for k in keys])
    except (ValueError, TypeError) as exc:
        raise ValueError("DATA_ENCRYPTION_KEYS must be Fernet keys (python scripts/rotate_secrets.py --new-key)") from exc


def _current() -> MultiFernet:
    return _fernet(tuple(configured_keys()))


def is_encrypted(stored: str | None) -> bool:
    return bool(stored) and stored.startswith(PREFIX)


def encrypt(plain: str) -> str:
    return PREFIX + _current().encrypt(plain.encode()).decode()


def decrypt(stored: str) -> str:
    if not is_encrypted(stored):
        return stored  # saved before encryption existed
    try:
        return _current().decrypt(stored[len(PREFIX):].encode()).decode()
    except InvalidToken as exc:
        raise SecretUnreadable(
            "A stored secret cannot be decrypted with DATA_ENCRYPTION_KEYS: the key it was encrypted with is "
            "missing. Put the previous key back (after the new one) and run scripts/rotate_secrets.py."
        ) from exc


def check_keys() -> None:
    """Fail at startup, not at the first webhook, if a configured key is malformed."""
    _current()


class EncryptedText(TypeDecorator):
    """A secret: plain string in Python, ``enc1:`` + Fernet token in the database."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect):
        if value is None:
            return None
        return encrypt(value)

    def process_result_value(self, value: str | None, dialect):
        return None if value is None else decrypt(value)


def _present(connection: Connection) -> list[tuple[str, str]]:
    """The secret columns that exist: an early migration (0008) runs before later tables and columns are created."""
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    columns = {table: {c["name"] for c in inspector.get_columns(table)} for table in {t for t, _ in SECRET_COLUMNS} & tables}
    return [(table, column) for table, column in SECRET_COLUMNS if column in columns.get(table, ())]


def reencrypt_all(connection: Connection, *, rotate: bool = True) -> dict[str, int]:
    """Encrypt plain values and (rotate=True) re-encrypt the rest with the first key. Returns rows changed."""
    fernet = _current()
    changed: dict[str, int] = {}
    for table, column in _present(connection):
        rows = connection.execute(text(f"SELECT id, {column} FROM {table} WHERE {column} IS NOT NULL")).all()
        update = text(f"UPDATE {table} SET {column} = :value WHERE id = :id").bindparams(
            bindparam("value"), bindparam("id"))
        count = 0
        for row_id, stored in rows:
            if not is_encrypted(stored):
                new = encrypt(stored)
            elif rotate:
                try:
                    new = PREFIX + fernet.rotate(stored[len(PREFIX):].encode()).decode()
                except InvalidToken as exc:
                    raise SecretUnreadable(f"{table}.{column} of {row_id}: encrypted with a key that is not configured") from exc
            else:
                continue
            connection.execute(update, {"value": new, "id": row_id})
            count += 1
        changed[f"{table}.{column}"] = count
    return changed


def decrypt_all(connection: Connection) -> dict[str, int]:
    """Back to plain text (migration downgrade only)."""
    changed: dict[str, int] = {}
    for table, column in _present(connection):
        rows = connection.execute(text(f"SELECT id, {column} FROM {table} WHERE {column} IS NOT NULL")).all()
        count = 0
        for row_id, stored in rows:
            if is_encrypted(stored):
                connection.execute(text(f"UPDATE {table} SET {column} = :value WHERE id = :id"),
                                   {"value": decrypt(stored), "id": row_id})
                count += 1
        changed[f"{table}.{column}"] = count
    return changed
