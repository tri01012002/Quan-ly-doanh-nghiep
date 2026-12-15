"""Secrets in the database are encrypted at rest, readable in code, rotatable, and production demands a real key."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from spa import crypto
from spa.config import settings
from spa.services import calls, channels

TOKEN = "EAAB-page-access-token-123"


@pytest.fixture
def keys(monkeypatch):
    def use(*values: str) -> None:
        monkeypatch.setattr(settings, "DATA_ENCRYPTION_KEYS", ",".join(values))
    return use


def _raw(w, table, column, row_id):
    return w.session.execute(text(f"SELECT {column} FROM {table} WHERE id = :id"), {"id": row_id}).scalar_one()


def test_secrets_are_encrypted_at_rest_and_plain_in_code(world):
    w = world
    page = channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="messenger",
                                   display_name="Page", external_id="PAGE-1", access_token=TOKEN)
    hotline = calls.create_account(w.session, w.owner, branch_id=w.branch_id, provider="stringee", display_name="H",
                                   signing_secret="sign-me", api_key_sid="SK1", api_key_secret="api-secret")
    stored = _raw(w, "channel_accounts", "access_token", page.id)
    assert stored.startswith("enc1:") and TOKEN not in stored
    assert _raw(w, "call_accounts", "signing_secret", hotline.id).startswith("enc1:")
    assert _raw(w, "call_accounts", "api_key_sid", hotline.id) == "SK1"  # an id, not a secret
    w.session.expire_all()
    assert (page.access_token, hotline.signing_secret, hotline.api_key_secret) == (TOKEN, "sign-me", "api-secret")
    # Each save is encrypted afresh: two equal secrets don't look equal in the database.
    other = channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="zalo_oa",
                                    display_name="OA", external_id="OA-1", access_token=TOKEN)
    assert _raw(w, "channel_accounts", "access_token", other.id) != stored
    # A webhook signed with the real secret still verifies (against the decrypted value).
    import base64, hashlib, hmac
    signature = base64.b64encode(hmac.new(b"sign-me", b"{}", hashlib.sha1).digest()).decode()
    assert calls.verify_stringee(hotline, b"{}", signature) is True


def test_old_plain_values_are_read_then_encrypted(world):
    w = world
    page = channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="messenger",
                                   display_name="Page", external_id="PAGE-1", access_token=TOKEN)
    w.session.execute(text("UPDATE channel_accounts SET access_token = :t WHERE id = :id"), {"t": "plain-old", "id": page.id})
    w.session.commit()
    w.session.expire_all()
    assert page.access_token == "plain-old"  # saved before encryption: still works
    changed = crypto.reencrypt_all(w.session.connection(), rotate=False)
    w.session.commit()
    assert changed["channel_accounts.access_token"] == 1
    assert _raw(w, "channel_accounts", "access_token", page.id).startswith("enc1:")
    w.session.expire_all()
    assert page.access_token == "plain-old"


def test_key_rotation(world, keys):
    w = world
    old, new = crypto.generate_key(), crypto.generate_key()
    keys(old)
    page = channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="messenger",
                                   display_name="Page", external_id="PAGE-1", access_token=TOKEN)
    before = _raw(w, "channel_accounts", "access_token", page.id)

    keys(new)  # the old key dropped too early: a clear error, never a silently wrong token
    w.session.expire_all()
    with pytest.raises(crypto.SecretUnreadable):
        _ = page.access_token
    w.session.rollback()

    keys(new, old)  # new first, old kept: both readable, then re-encrypt everything with the new one
    w.session.expire_all()
    assert page.access_token == TOKEN
    assert crypto.reencrypt_all(w.session.connection())["channel_accounts.access_token"] == 1
    w.session.commit()
    assert _raw(w, "channel_accounts", "access_token", page.id) != before

    keys(new)  # old key gone: still readable
    w.session.expire_all()
    assert page.access_token == TOKEN


def test_keys_are_checked_at_startup(keys, monkeypatch):
    from spa.main import _check_production_settings

    keys("not-a-fernet-key")
    with pytest.raises(ValueError):
        _check_production_settings()
    keys()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "SECRET_KEY", "x" * 40)
    with pytest.raises(RuntimeError, match="DATA_ENCRYPTION_KEYS"):
        _check_production_settings()  # the development key is refused in production
    keys(crypto.generate_key())
    # The other production checks (web address, database) are covered in test_signin.py.
    monkeypatch.setattr(settings, "ALLOWED_ORIGINS", ["https://quanly.nhakhoa.vn"])
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+psycopg://spa@db/spa")
    _check_production_settings()
