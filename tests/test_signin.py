"""Sign-in security: lockout, password rules, ending sessions, two-step login, the owner's view."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.config import settings
from spa.errors import InvalidRequest
from spa.main import create_app
from spa.models import LoginAttempt, User
from spa.services import daily_report, signin
from tests.conftest import vn

API = "/api/v1"
PASSWORD = "Spa-test-pass-26"


@pytest.fixture
def client(world):
    with TestClient(create_app()) as client:
        yield client


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login(client, email: str, password: str = PASSWORD):
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


def token(client, email: str, password: str = PASSWORD) -> str:
    res = login(client, email, password)
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def staff(world, role: str = "receptionist") -> str:
    ctx = world.ctx_for(role)
    return world.session.get(User, ctx.user_id).email


def test_password_rules():
    for bad, reason in [("short-1", "too_short"), ("Password123", "common"), ("aaaaaaaaaaaa", "repetitive"),
                        ("0987654321", "sequence"), ("nguyenvanlan1", "personal")]:
        with pytest.raises(InvalidRequest) as err:
            signin.check_password_strength(bad, email="nguyenvanlan@spa.test", name="Nguyễn Văn Lan")
        assert err.value.code == "weak_password" and err.value.details["reason"] == reason, bad
    signin.check_password_strength("Hoa-sen-tren-ho-7", email="lan@spa.test", name="Lan")


def test_five_wrong_passwords_lock_the_email_even_for_the_right_password(client, world, clock):
    email = staff(world)
    for _ in range(settings.LOGIN_MAX_FAILURES_PER_EMAIL):
        assert login(client, email, "Wrong-pass-123").status_code == 401
    res = login(client, email)
    assert res.status_code == 429 and res.json()["error"]["code"] == "too_many_attempts"
    # Another account from the same address still works (the per-address limit is higher).
    assert login(client, "owner@spa.test").status_code == 200
    clock.advance(minutes=settings.LOGIN_LOCK_MINUTES + 1)
    assert login(client, email).status_code == 200
    outcomes = world.session.execute(select(LoginAttempt.outcome).where(LoginAttempt.email == email)
                                     .order_by(LoginAttempt.created_at)).scalars().all()
    assert outcomes == ["bad_password"] * 5 + ["locked", "ok"]


def test_a_success_clears_earlier_failures(client, world, clock):
    email = staff(world)
    for _ in range(settings.LOGIN_MAX_FAILURES_PER_EMAIL - 1):
        login(client, email, "Wrong-pass-123")
    assert login(client, email).status_code == 200
    clock.advance(seconds=1)
    for _ in range(settings.LOGIN_MAX_FAILURES_PER_EMAIL - 1):
        login(client, email, "Wrong-pass-123")
    assert login(client, email).status_code == 200


def test_one_address_guessing_many_emails_is_locked(client, world):
    for i in range(settings.LOGIN_MAX_FAILURES_PER_IP):
        assert login(client, f"nobody{i}@spa.test", "Wrong-pass-123").status_code == 401
    assert login(client, "owner@spa.test").status_code == 429


def test_change_own_password_ends_other_sessions(client, world):
    email = staff(world)
    phone, laptop = token(client, email), token(client, email)
    res = client.post(f"{API}/auth/password", headers=auth(laptop),
                      json={"current_password": "nope", "new_password": "Hoa-sen-tren-ho-7"})
    assert res.status_code == 422 and res.json()["error"]["code"] == "wrong_password"
    res = client.post(f"{API}/auth/password", headers=auth(laptop),
                      json={"current_password": PASSWORD, "new_password": "password1234"})
    assert res.status_code == 422 and res.json()["error"]["details"]["reason"] == "common"
    res = client.post(f"{API}/auth/password", headers=auth(laptop),
                      json={"current_password": PASSWORD, "new_password": "Hoa-sen-tren-ho-7"})
    assert res.status_code == 200
    fresh = res.json()["access_token"]
    assert client.get(f"{API}/auth/me", headers=auth(fresh)).status_code == 200
    for old in (phone, laptop):
        res = client.get(f"{API}/auth/me", headers=auth(old))
        assert res.status_code == 401 and res.json()["error"]["code"] == "session_ended"
    assert login(client, email).status_code == 401
    assert login(client, email, "Hoa-sen-tren-ho-7").status_code == 200


def test_logout_everywhere_and_owner_actions_end_sessions(client, world):
    email = staff(world)
    user_id = world.session.execute(select(User.id).where(User.email == email)).scalar_one()
    owner = auth(token(client, "owner@spa.test"))
    first = token(client, email)
    assert client.post(f"{API}/auth/logout-all", headers=auth(first)).status_code == 204
    assert client.get(f"{API}/auth/me", headers=auth(first)).status_code == 401

    second = token(client, email)
    res = client.patch(f"{API}/staff-accounts/{user_id}", headers=owner, json={"password": "Hoa-sen-tren-ho-7"})
    assert res.status_code == 200, res.text
    assert client.get(f"{API}/auth/me", headers=auth(second)).status_code == 401

    third = token(client, email, "Hoa-sen-tren-ho-7")
    assert client.patch(f"{API}/staff-accounts/{user_id}", headers=owner, json={"active": False}).status_code == 200
    assert client.get(f"{API}/auth/me", headers=auth(third)).status_code == 401
    assert client.patch(f"{API}/staff-accounts/{user_id}", headers=owner,
                        json={"password": "12345678"}).json()["error"]["code"] == "weak_password"


def _turn_on_mfa(client, headers) -> tuple[str, list[str], str]:
    setup_ = client.post(f"{API}/auth/mfa/setup", headers=headers)
    assert setup_.status_code == 200, setup_.text
    body = setup_.json()
    assert body["otpauth_uri"].startswith("otpauth://totp/") and body["qr_svg"].startswith("<?xml")
    secret = body["secret"]
    # Opening the setup again (a second tab, a double request) shows the same secret until it is confirmed.
    assert client.post(f"{API}/auth/mfa/setup", headers=headers).json()["secret"] == secret
    assert client.post(f"{API}/auth/mfa/enable", headers=headers, json={"code": "000000"}).status_code == 422
    res = client.post(f"{API}/auth/mfa/enable", headers=headers, json={"code": signin.totp_now(secret)})
    assert res.status_code == 200, res.text
    return secret, res.json()["backup_codes"], res.json()["access_token"]


def test_two_step_login(client, world, clock):
    email = staff(world)
    headers = auth(token(client, email))
    secret, backup, _ = _turn_on_mfa(client, headers)
    assert len(backup) == 8
    assert client.get(f"{API}/auth/security", headers=headers).json()["backup_codes_left"] == 8

    step1 = login(client, email).json()
    assert step1["mfa_required"] and step1["access_token"] is None
    # The step-one token is not a session.
    assert client.get(f"{API}/auth/me", headers=auth(step1["mfa_token"])).status_code == 401
    bad = client.post(f"{API}/auth/login/code", headers=auth(step1["mfa_token"]), json={"code": "123456"})
    assert bad.status_code == 401 and bad.json()["error"]["code"] == "invalid_mfa_code"
    # The code used to turn it on cannot be used again (replay).
    code = signin.totp_now(secret)
    assert client.post(f"{API}/auth/login/code", headers=auth(step1["mfa_token"]),
                       json={"code": code}).status_code == 401
    # A backup code works once.
    ok = client.post(f"{API}/auth/login/code", headers=auth(step1["mfa_token"]), json={"code": backup[0].upper()})
    assert ok.status_code == 200 and client.get(f"{API}/auth/me", headers=auth(ok.json()["access_token"])).status_code == 200
    clock.advance(seconds=1)
    again = login(client, email).json()["mfa_token"]
    assert client.post(f"{API}/auth/login/code", headers=auth(again), json={"code": backup[0]}).status_code == 401
    # Wrong codes count towards the lockout like wrong passwords.
    for _ in range(settings.LOGIN_MAX_FAILURES_PER_EMAIL - 1):
        client.post(f"{API}/auth/login/code", headers=auth(again), json={"code": "999999"})
    assert client.post(f"{API}/auth/login/code", headers=auth(again),
                       json={"code": backup[1]}).status_code == 429


def test_required_roles_must_set_up_two_step_login(client, world, monkeypatch):
    monkeypatch.setattr(settings, "MFA_ENFORCE", True)
    email = staff(world, "manager")
    res = login(client, email).json()
    assert res["mfa_setup_required"]
    limited = auth(res["access_token"])
    blocked = client.get(f"{API}/branches", headers=limited)
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "mfa_setup_required"
    assert client.get(f"{API}/auth/me", headers=limited).json()["mfa_setup_required"] is True
    secret, _, full = _turn_on_mfa(client, limited)
    assert client.get(f"{API}/branches", headers=auth(full)).status_code == 200
    # The role needs it, so it cannot be switched off.
    res = client.post(f"{API}/auth/mfa/disable", headers=auth(full), json={"password": PASSWORD, "code": "123456"})
    assert res.status_code == 403 and res.json()["error"]["code"] == "mfa_required"
    # A receptionist is not required to.
    assert login(client, staff(world)).json()["mfa_setup_required"] is False

    # Lost phone: the owner turns it off, every session ends, the next sign-in must set it up again.
    user_id = world.session.execute(select(User.id).where(User.email == email)).scalar_one()
    monkeypatch.setattr(settings, "MFA_ENFORCE", False)
    owner = auth(token(client, "owner@spa.test"))
    res = client.patch(f"{API}/staff-accounts/{user_id}", headers=owner, json={"reset_mfa": True})
    assert res.status_code == 200 and res.json()["mfa_enabled"] is False
    assert client.get(f"{API}/auth/me", headers=auth(full)).status_code == 401
    log = client.get(f"{API}/config-changes", headers=owner, params={"entity_type": "account"})
    assert log.status_code == 200, log.text
    assert "mfa_secret" in str(log.json()) and secret not in str(log.json())


def test_owner_sees_sign_ins_and_can_unlock(client, world, clock):
    email = staff(world)
    for _ in range(settings.LOGIN_MAX_FAILURES_PER_EMAIL):
        login(client, email, "Wrong-pass-123")
    owner = auth(token(client, "owner@spa.test"))
    view = client.get(f"{API}/security/logins", headers=owner, params={"failures_only": True}).json()
    assert view["failed"] == 5 and [x["email"] for x in view["locked_now"]] == [email]
    assert {a["outcome"] for a in view["attempts"]} == {"bad_password"}
    receptionist = auth(token(client, staff(world)))
    assert client.get(f"{API}/security/logins", headers=receptionist).status_code == 403
    user_id = view["locked_now"][0]["user_id"]
    assert client.post(f"{API}/security/logins/{user_id}/unlock", headers=owner).status_code == 204
    assert login(client, email).status_code == 200

    facts = daily_report.build_facts(world.session, world.org_id, vn(9).date())
    assert facts["security"]["failed_logins"] == 5
    clock.advance(minutes=1)
    for _ in range(settings.LOGIN_MAX_FAILURES_PER_EMAIL + 1):
        login(client, email, "Wrong-pass-123")
    text = daily_report.figures_text(daily_report.build_facts(world.session, world.org_id, vn(9).date()))
    assert f"khóa tạm vì nhập sai nhiều lần: {email}" in text


def test_public_lookup_pages_limit_wrong_codes(client, monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_LOOKUP_MAX_MISSES_PER_10_MIN", 3)
    for _ in range(3):
        assert client.get("/tra-cuu/KHONGCO").status_code == 404
    assert client.get("/tra-cuu/KHONGCO").status_code == 429
    for _ in range(3):
        assert client.get(f"{API}/public/feedback/khong-co").status_code == 404
    assert client.get(f"{API}/public/feedback/khong-co").status_code == 429


def test_security_headers_and_production_settings(client, monkeypatch):
    res = client.get(f"{API}/auth/me")
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["content-security-policy"].startswith("default-src 'none'")
    assert res.headers["x-frame-options"] == "DENY" and res.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in res.headers
    page = client.get("/f/abc")  # a page with its own policy keeps it, without X-Frame-Options
    assert "script-src 'self'" in page.headers["content-security-policy"] and "x-frame-options" not in page.headers
    assert client.get("/docs").status_code == 200  # development

    from spa import crypto
    from spa.main import create_app as make

    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "SECRET_KEY", "x" * 48)
    monkeypatch.setattr(settings, "DATA_ENCRYPTION_KEYS", crypto.generate_key())
    with pytest.raises(RuntimeError) as err:
        make()
    assert "ALLOWED_ORIGINS" in str(err.value) and "SQLite" in str(err.value)
    monkeypatch.setattr(settings, "ALLOWED_ORIGINS", ["https://quanly.nhakhoa.vn"])
    monkeypatch.setattr(settings, "DATABASE_URL", "postgresql+psycopg://spa@db/spa")
    with TestClient(make()) as prod:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert prod.get(path).status_code == 404
        res = prod.get("/health")
        assert res.headers["strict-transport-security"].startswith("max-age=31536000")


def test_logs_never_show_phone_numbers_or_tokens(caplog):
    import logging

    from spa.middleware import install_log_redaction

    install_log_redaction()
    with caplog.at_level(logging.INFO):
        logging.getLogger("spa.test").info("khach %s goi, header Bearer %s", "0901234567", "abcdefghijklmnop")
    assert "0901234567" not in caplog.text and "abcdefghijklmnop" not in caplog.text
    assert "090****67" in caplog.text and "Bearer [token]" in caplog.text
