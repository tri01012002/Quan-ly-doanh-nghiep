"""Signing in safely: lockout after repeated failures, password rules, sessions, two-step login (TOTP).

* **Lockout.** Every try is stored in ``login_attempts``. ``LOGIN_MAX_FAILURES_PER_EMAIL`` wrong passwords or
  2FA codes for one email (since its last successful sign-in) within ``LOGIN_LOCK_MINUTES`` lock that email for
  the rest of the window; ``LOGIN_MAX_FAILURES_PER_IP`` failures from one address lock the address (one machine
  trying many emails). While locked the password is not even checked, so guessing stops working.
* **Sessions.** A token carries the user's ``token_version``; raising it ends every session (password change,
  "log out everywhere", the owner locking the account or resetting 2FA).
* **Two-step login.** RFC 6238 codes (30 s, 6 digits, one step of clock drift either way) from any
  authenticator app; each code works once. Eight one-time backup codes for a lost phone. Roles in
  ``MFA_REQUIRED_ROLES`` must set it up before they can use the system, when enforcement is on.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import secrets
import struct
import time
from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, Forbidden, InvalidRequest, TooManyRequests, Unauthorized
from spa.models import Membership, Organization, User
from spa.models.security import FAILURES, LoginAttempt, MfaBackupCode
from spa.security import hash_password, issue_token, verify_password

TOTP_STEP_SECONDS = 30
TOTP_DIGITS = 6
BACKUP_CODE_COUNT = 8
MFA_TOKEN_MINUTES = 5
MIN_PASSWORD_LENGTH = 10
# A hash to check against when the email is unknown, so a wrong email takes as long as a wrong password.
_DUMMY_HASH = hash_password(secrets.token_hex(16))

# Passwords people pick first: blocked even when long enough. Compared without case, spaces and punctuation.
COMMON_PASSWORDS = {
    "password", "password1", "password12", "password123", "password1234", "passw0rd", "matkhau", "matkhau123",
    "matkhau1234", "123456789", "1234567890", "12345678910", "0123456789", "987654321", "9876543210",
    "1111111111", "0000000000", "1234512345", "qwertyuiop", "qwerty123", "qwerty1234", "qwertyuiop123",
    "asdfghjkl", "asdfghjkl123", "zxcvbnm123", "1q2w3e4r5t", "1qaz2wsx3edc", "abc123456", "abcd123456",
    "abcdefghij", "iloveyou123", "admin12345", "admin123456", "administrator", "welcome123", "welcome1234",
    "letmein123", "trustno1234", "sunshine123", "football123", "baseball123", "dragon1234", "monkey12345",
    "princess123", "superman123", "batman12345", "starwars123", "whatever123", "changeme123", "spa123456",
    "spa1234567", "nhakhoa123", "nhakhoa1234", "anhyeuem", "anhyeuem123", "emyeuanh123", "yeuemnhieu",
    "vietnam123", "vietnam1234", "hanoi12345", "saigon12345", "abc@123456", "demo123456", "test123456",
    "123123123", "1231231234", "111222333", "112233445566", "123456abc", "123456abcd", "123qweasd",
    "qweasdzxc", "qweasdzxc123", "aa123456789", "a123456789", "zaq12wsx", "zaq1xsw2cde3",
}


# --------------------------------------------------------------------------- passwords

def _folded(value: str) -> str:
    return "".join(ch for ch in value.lower() if ch.isalnum())


def check_password_strength(password: str, *, email: str | None = None, name: str | None = None) -> None:
    """Raise ``weak_password`` (422) with the reason in Vietnamese-friendly details."""
    def weak(reason: str, message: str):
        raise InvalidRequest(message, code="weak_password", details={"reason": reason})

    if len(password) < MIN_PASSWORD_LENGTH:
        weak("too_short", f"Password must have at least {MIN_PASSWORD_LENGTH} characters")
    if len(password) > 200:
        weak("too_long", "Password is too long (max 200 characters)")
    folded = _folded(password)
    if folded in COMMON_PASSWORDS or password.lower() in COMMON_PASSWORDS:
        weak("common", "This password is too common")
    if len(set(folded)) <= 2:
        weak("repetitive", "The password repeats the same characters")
    if folded.isdigit() and (folded in "01234567890123456789" or folded in "98765432109876543210"):
        weak("sequence", "The password is a simple sequence")
    for own in (email.split("@")[0] if email else None, name):
        own = _folded(own or "")
        if len(own) >= 4 and own in folded and len(folded) - len(own) < 6:
            weak("personal", "The password is too close to your name or email")


# --------------------------------------------------------------------------- lockout

def _window_start():
    return timeutil.now() - timedelta(minutes=settings.LOGIN_LOCK_MINUTES)


def _failures_for_email(session: Session, email: str) -> int:
    since = _window_start()
    last_ok = session.execute(select(func.max(LoginAttempt.created_at)).where(
        LoginAttempt.email == email, LoginAttempt.outcome == "ok")).scalar_one()
    if last_ok is not None and last_ok > since:
        since = last_ok
    return session.execute(select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.email == email, LoginAttempt.outcome.in_(FAILURES),
        LoginAttempt.created_at > since)).scalar_one()


def _failures_for_ip(session: Session, ip: str | None) -> int:
    if not ip:
        return 0
    return session.execute(select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.ip == ip, LoginAttempt.outcome.in_(FAILURES),
        LoginAttempt.created_at > _window_start())).scalar_one()


def _record(session: Session, email: str, outcome: str, *, ip: str | None, user_agent: str | None,
            user_id: str | None = None) -> None:
    session.add(LoginAttempt(email=email[:254], ip=(ip or None) and ip[:64], user_agent=(user_agent or None) and user_agent[:300],
                             user_id=user_id, outcome=outcome))
    session.commit()


def _check_not_locked(session: Session, email: str, ip: str | None, user_agent: str | None,
                      user_id: str | None = None) -> None:
    if (_failures_for_email(session, email) >= settings.LOGIN_MAX_FAILURES_PER_EMAIL
            or _failures_for_ip(session, ip) >= settings.LOGIN_MAX_FAILURES_PER_IP):
        _record(session, email, "locked", ip=ip, user_agent=user_agent, user_id=user_id)
        raise TooManyRequests(
            f"Too many failed sign-ins. Try again in {settings.LOGIN_LOCK_MINUTES} minutes",
            code="too_many_attempts", details={"minutes": settings.LOGIN_LOCK_MINUTES})


# --------------------------------------------------------------------------- 2FA policy and TOTP

def mfa_enforced() -> bool:
    if settings.MFA_ENFORCE is not None:
        return settings.MFA_ENFORCE
    return settings.ENVIRONMENT == "production"


def mfa_required_for(session: Session, user: User) -> bool:
    """Whether this user must use two-step login: enforcement is on and one of their roles requires it."""
    if not mfa_enforced():
        return False
    roles = session.execute(select(Membership.role).join(Organization, Organization.id == Membership.organization_id)
                            .where(Membership.user_id == user.id, Membership.status == "active")).scalars().all()
    return any(role in settings.MFA_REQUIRED_ROLES for role in roles)


def _hotp(secret_b32: str, counter: int) -> str:
    key = base64.b32decode(secret_b32 + "=" * (-len(secret_b32) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10 ** TOTP_DIGITS).zfill(TOTP_DIGITS)


def totp_now(secret_b32: str, at: float | None = None) -> str:
    """The current code (tests and the setup screen's self-check)."""
    return _hotp(secret_b32, int((time.time() if at is None else at) // TOTP_STEP_SECONDS))


def _match_totp(user: User, code: str, at: float | None = None) -> int | None:
    """The time step the code belongs to (now, or one step either side), if it is valid and not used before."""
    code = "".join(ch for ch in code if ch.isdigit())
    if len(code) != TOTP_DIGITS or not user.mfa_secret:
        return None
    step = int((time.time() if at is None else at) // TOTP_STEP_SECONDS)
    for candidate in (step, step - 1, step + 1):
        if hmac.compare_digest(_hotp(user.mfa_secret, candidate), code):
            if user.mfa_last_step is not None and candidate <= user.mfa_last_step:
                return None  # already used: a code seen over someone's shoulder cannot be replayed
            return candidate
    return None


def _code_hash(code: str) -> str:
    return hashlib.sha256(("spa-backup:" + _folded(code)).encode()).hexdigest()


def _use_backup_code(session: Session, user: User, code: str) -> bool:
    folded = _folded(code)
    if len(folded) != 8:
        return False
    row = session.execute(select(MfaBackupCode).where(
        MfaBackupCode.user_id == user.id, MfaBackupCode.code_hash == _code_hash(folded),
        MfaBackupCode.used_at.is_(None))).scalar_one_or_none()
    if row is None:
        return False
    row.used_at = timeutil.now()
    return True


def _check_code(session: Session, user: User, code: str) -> bool:
    """A TOTP code (marked used) or an unused backup code. Does not commit."""
    step = _match_totp(user, code)
    if step is not None:
        user.mfa_last_step = step
        return True
    return _use_backup_code(session, user, code)


def _new_backup_codes(session: Session, user: User) -> list[str]:
    session.execute(delete(MfaBackupCode).where(MfaBackupCode.user_id == user.id))
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i to misread
    codes = []
    for _ in range(BACKUP_CODE_COUNT):
        raw = "".join(secrets.choice(alphabet) for _ in range(8))
        codes.append(f"{raw[:4]}-{raw[4:]}")
        session.add(MfaBackupCode(user_id=user.id, code_hash=_code_hash(raw)))
    return codes


def backup_codes_left(session: Session, user_id: str) -> int:
    return session.execute(select(func.count()).select_from(MfaBackupCode).where(
        MfaBackupCode.user_id == user_id, MfaBackupCode.used_at.is_(None))).scalar_one()


# --------------------------------------------------------------------------- tokens

def _access(user: User, *, purpose: str = "access") -> str:
    return issue_token(user.id, version=user.token_version, purpose=purpose)


def end_all_sessions(user: User) -> None:
    """Every token issued so far stops working (does not commit)."""
    user.token_version = (user.token_version or 0) + 1


def _signed_in(session: Session, user: User, email: str, ip, user_agent) -> dict:
    _record(session, email, "ok", ip=ip, user_agent=user_agent, user_id=user.id)
    if user.mfa_enabled_at is None and mfa_required_for(session, user):
        # Signed in, but only allowed to set up two-step login until it is done.
        return {"access_token": _access(user, purpose="mfa_setup"), "mfa_setup_required": True}
    return {"access_token": _access(user)}


# --------------------------------------------------------------------------- sign-in

def login(session: Session, email: str, password: str, *, ip: str | None = None,
          user_agent: str | None = None) -> dict:
    """Step one: email and password. Returns an access token, or a short-lived ``mfa_token`` for step two."""
    email = email.strip().lower()[:254]
    user = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
    _check_not_locked(session, email, ip, user_agent, user.id if user else None)
    if user is None:
        verify_password(password, _DUMMY_HASH)
        _record(session, email, "bad_password", ip=ip, user_agent=user_agent)
        raise Unauthorized("Invalid email or password")
    if not verify_password(password, user.password_hash):
        _record(session, email, "bad_password", ip=ip, user_agent=user_agent, user_id=user.id)
        raise Unauthorized("Invalid email or password")
    # A locked account (every membership disabled) gets the same answer as a wrong password: no token, and no hint
    # that the address exists.
    active = session.execute(select(Membership.id).where(
        Membership.user_id == user.id, Membership.status == "active").limit(1)).first()
    if not user.is_active or active is None:
        _record(session, email, "inactive", ip=ip, user_agent=user_agent, user_id=user.id)
        raise Unauthorized("Invalid email or password")
    if user.mfa_enabled_at is not None:
        _record(session, email, "password_ok", ip=ip, user_agent=user_agent, user_id=user.id)
        return {"mfa_required": True, "mfa_token": issue_token(
            user.id, version=user.token_version, purpose="mfa", minutes=MFA_TOKEN_MINUTES)}
    return _signed_in(session, user, email, ip, user_agent)


def login_with_code(session: Session, user: User, code: str, *, ip: str | None = None,
                    user_agent: str | None = None) -> dict:
    """Step two: the 6-digit code from the app, or a backup code. ``user`` comes from a valid mfa token."""
    _check_not_locked(session, user.email, ip, user_agent, user.id)
    if not user.is_active or user.mfa_enabled_at is None or not _check_code(session, user, code):
        session.rollback()
        _record(session, user.email, "bad_code", ip=ip, user_agent=user_agent, user_id=user.id)
        raise Unauthorized("Invalid code", code="invalid_mfa_code")
    return _signed_in(session, user, user.email, ip, user_agent)


# --------------------------------------------------------------------------- own account

def check_password(session: Session, user: User, password: str, *, ip: str | None = None, user_agent: str | None = None) -> None:
    """The password of somebody already signed in, with the same limits as signing in."""
    _check_not_locked(session, user.email, ip, user_agent, user.id)
    if not verify_password(password, user.password_hash):
        _record(session, user.email, "bad_password", ip=ip, user_agent=user_agent, user_id=user.id)
        raise InvalidRequest("The current password is wrong", code="wrong_password")


def change_password(session: Session, user: User, current_password: str, new_password: str, *,
                    ip: str | None = None, user_agent: str | None = None) -> dict:
    """Change one's own password. Every other session ends; this one gets a fresh token."""
    check_password(session, user, current_password, ip=ip, user_agent=user_agent)
    if current_password == new_password:
        raise InvalidRequest("The new password must differ from the current one", code="same_password")
    check_password_strength(new_password, email=user.email, name=user.full_name)
    set_password(user, new_password)
    session.commit()
    return {"access_token": _access(user)}


def set_password(user: User, password: str) -> None:
    """Store a new password and end every session (does not commit, does not check strength)."""
    user.password_hash = hash_password(password)
    user.password_changed_at = timeutil.now()
    end_all_sessions(user)


def logout_everywhere(session: Session, user: User) -> None:
    end_all_sessions(user)
    session.commit()


def _issuer(session: Session, user: User) -> str:
    name = session.execute(select(Organization.name).join(Membership, Membership.organization_id == Organization.id)
                           .where(Membership.user_id == user.id)).scalars().first()
    return name or settings.APP_NAME


def qr_svg(uri: str) -> str:
    import qrcode
    import qrcode.image.svg

    image = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue().decode()


def start_mfa_setup(session: Session, user: User, *, restart: bool = False) -> dict:
    """The secret to scan. It only takes effect once confirmed with a code (``enable_mfa``).

    A setup not yet confirmed keeps its secret (opening the screen twice, or two requests racing, must not
    leave the phone with a different secret than the server); ``restart`` makes a new one."""
    if user.mfa_enabled_at is not None:
        raise Conflict("Two-step login is already on", code="mfa_already_enabled")
    if not user.mfa_secret or restart:
        user.mfa_secret = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
        user.mfa_last_step = None
        session.commit()
    issuer = _issuer(session, user)
    uri = (f"otpauth://totp/{quote(issuer)}:{quote(user.email)}?secret={user.mfa_secret}"
           f"&issuer={quote(issuer)}&digits={TOTP_DIGITS}&period={TOTP_STEP_SECONDS}")
    return {"secret": user.mfa_secret, "otpauth_uri": uri, "qr_svg": qr_svg(uri)}


def enable_mfa(session: Session, user: User, code: str) -> dict:
    """Confirm the app works with one code; returns the backup codes (shown once) and a full token."""
    if user.mfa_enabled_at is not None:
        raise Conflict("Two-step login is already on", code="mfa_already_enabled")
    if not user.mfa_secret:
        raise InvalidRequest("Start the setup first", code="mfa_not_started")
    step = _match_totp(user, code)
    if step is None:
        raise InvalidRequest("The code does not match. Check the phone's clock and try the next code",
                             code="invalid_mfa_code")
    user.mfa_last_step = step
    user.mfa_enabled_at = timeutil.now()
    codes = _new_backup_codes(session, user)
    session.commit()
    return {"backup_codes": codes, "access_token": _access(user)}


def disable_mfa(session: Session, user: User, password: str, code: str) -> None:
    if user.mfa_enabled_at is None:
        raise Conflict("Two-step login is not on", code="mfa_not_enabled")
    if mfa_required_for(session, user):
        raise Forbidden("Your role must use two-step login", code="mfa_required")
    if not verify_password(password, user.password_hash):
        raise InvalidRequest("The current password is wrong", code="wrong_password")
    if not _check_code(session, user, code):
        session.rollback()
        raise InvalidRequest("Invalid code", code="invalid_mfa_code")
    clear_mfa(session, user)
    session.commit()


def clear_mfa(session: Session, user: User) -> None:
    """Turn two-step login off (owner reset, or the user themself); does not commit."""
    user.mfa_secret = None
    user.mfa_enabled_at = None
    user.mfa_last_step = None
    session.execute(delete(MfaBackupCode).where(MfaBackupCode.user_id == user.id))


def regenerate_backup_codes(session: Session, user: User, code: str) -> dict:
    if user.mfa_enabled_at is None:
        raise Conflict("Two-step login is not on", code="mfa_not_enabled")
    step = _match_totp(user, code)
    if step is None:
        raise InvalidRequest("Invalid code", code="invalid_mfa_code")
    user.mfa_last_step = step
    codes = _new_backup_codes(session, user)
    session.commit()
    return {"backup_codes": codes}


def account_status(session: Session, user: User) -> dict:
    return {
        "email": user.email,
        "full_name": user.full_name,
        "mfa_enabled": user.mfa_enabled_at is not None,
        "mfa_required": mfa_required_for(session, user),
        "backup_codes_left": backup_codes_left(session, user.id) if user.mfa_enabled_at else 0,
        "password_changed_at": user.password_changed_at,
    }


# --------------------------------------------------------------------------- owner's view

def recent_attempts(session: Session, organization_id: str, *, days: int = 7, failures_only: bool = False,
                    limit: int = 200) -> dict:
    """Sign-ins to this organization's accounts, newest first, plus who is locked right now."""
    since = timeutil.now() - timedelta(days=days)
    members = select(Membership.user_id).where(Membership.organization_id == organization_id)
    query = (select(LoginAttempt, User.full_name).join(User, User.id == LoginAttempt.user_id)
             .where(LoginAttempt.user_id.in_(members), LoginAttempt.created_at >= since)
             .order_by(LoginAttempt.created_at.desc()).limit(limit))
    if failures_only:
        query = query.where(LoginAttempt.outcome.in_((*FAILURES, "locked", "inactive")))
    rows = session.execute(query).all()
    users = session.execute(select(User).where(User.id.in_(members))).scalars().all()
    locked = [{"user_id": u.id, "full_name": u.full_name, "email": u.email}
              for u in users if _failures_for_email(session, u.email) >= settings.LOGIN_MAX_FAILURES_PER_EMAIL]
    failed = session.execute(select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.user_id.in_(members), LoginAttempt.created_at >= since,
        LoginAttempt.outcome.in_(FAILURES))).scalar_one()
    return {
        "days": days,
        "failed": failed,
        "locked_now": locked,
        "attempts": [{"id": a.id, "email": a.email, "full_name": name, "ip": a.ip, "user_agent": a.user_agent,
                      "outcome": a.outcome, "created_at": a.created_at} for a, name in rows],
    }


def unlock(session: Session, organization_id: str, user_id: str) -> None:
    """Owner: lift a lockout early (the person called in and was checked). Logged as a successful reset."""
    user = session.get(User, user_id)
    member = session.execute(select(Membership).where(Membership.organization_id == organization_id,
                                                      Membership.user_id == user_id)).scalar_one_or_none()
    if user is None or member is None:
        from spa.errors import NotFound
        raise NotFound("Account not found")
    session.add(LoginAttempt(email=user.email, user_id=user.id, outcome="ok", user_agent="owner unlock"))
    session.commit()


def report_facts(session: Session, organization_id: str, start, end) -> dict:
    """Failed sign-ins in [start, end) and the accounts that hit the lockout, for the evening report."""
    members = select(Membership.user_id).where(Membership.organization_id == organization_id)
    rows = session.execute(select(LoginAttempt.email, func.count()).where(
        LoginAttempt.user_id.in_(members), LoginAttempt.created_at >= start, LoginAttempt.created_at < end,
        LoginAttempt.outcome.in_(FAILURES)).group_by(LoginAttempt.email)).all()
    locked = session.execute(select(LoginAttempt.email).distinct().where(
        LoginAttempt.user_id.in_(members), LoginAttempt.created_at >= start, LoginAttempt.created_at < end,
        LoginAttempt.outcome == "locked")).scalars().all()
    return {"failed_logins": sum(n for _, n in rows), "locked_accounts": sorted(locked)}


def prune(session: Session, keep_days: int | None = None) -> int:
    """Delete sign-in records older than LOGIN_ATTEMPT_RETENTION_DAYS (personal data: keep only as needed)."""
    days = keep_days if keep_days is not None else settings.LOGIN_ATTEMPT_RETENTION_DAYS
    result = session.execute(delete(LoginAttempt).where(
        LoginAttempt.created_at < timeutil.now() - timedelta(days=days)))
    session.commit()
    return result.rowcount or 0
