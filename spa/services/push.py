"""Web Push: notifications that reach a staff member's computer or phone even when the management page is closed.

Standard Web Push, no third-party account: the browser gives us a subscription (an endpoint at its own push service,
Google / Mozilla / Microsoft / Apple, and two keys); we encrypt the message for that browser (RFC 8291, aes128gcm)
and sign the request with this server's VAPID key (RFC 8292). The push service only carries ciphertext.

* Endpoints must be https on a known push service, so the server never POSTs to an address a user made up.
* A subscription belongs to one account; logging in as someone else in the same browser moves it to them.
* An endpoint the push service reports gone (404 / 410) is deleted.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives import hashes, hmac, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from spa import db, timeutil
from spa.config import get_settings
from spa.errors import InvalidRequest
from spa.models import PushSubscription
from spa.tenancy import TenantContext

log = logging.getLogger("spa.push")

PUSH_HOSTS = ("fcm.googleapis.com", "android.googleapis.com", "updates.push.services.mozilla.com",
              "push.services.mozilla.com", "notify.windows.com", "push.apple.com")
MAX_PER_USER = 10
TTL_SECONDS = 24 * 3600
RECORD_SIZE = 4096


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64u(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# --------------------------------------------------------------------------- the server's key


_key_cache: dict[str, ec.EllipticCurvePrivateKey] = {}


def _private_key() -> ec.EllipticCurvePrivateKey:
    s = get_settings()
    marker = s.VAPID_PRIVATE_KEY or s.VAPID_KEY_FILE
    if marker in _key_cache:
        return _key_cache[marker]
    if s.VAPID_PRIVATE_KEY:
        raw = s.VAPID_PRIVATE_KEY.strip()
        key = serialization.load_pem_private_key(raw.encode(), None) if raw.startswith("-----") else \
            ec.derive_private_key(int.from_bytes(unb64u(raw), "big"), ec.SECP256R1())
    else:
        path = Path(s.VAPID_KEY_FILE)
        if path.exists():
            key = serialization.load_pem_private_key(path.read_bytes(), None)
        else:
            key = ec.generate_private_key(ec.SECP256R1())
            path.parent.mkdir(parents=True, exist_ok=True)
            pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption())
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(pem)
            log.info("Made a new Web Push (VAPID) key in %s", path)
    _key_cache[marker] = key
    return key


def _public_raw(key) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def public_key() -> str:
    """What the browser needs to subscribe (applicationServerKey)."""
    return b64u(_public_raw(_private_key()))


def _vapid_header(endpoint: str) -> str:
    s = get_settings()
    parts = urlsplit(endpoint)
    subject = s.VAPID_SUBJECT or s.PUBLIC_BASE_URL or "mailto:admin@example.com"
    token = jwt.encode({"aud": f"{parts.scheme}://{parts.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": subject},
                       _private_key(), algorithm="ES256")
    return f"vapid t={token}, k={public_key()}"


# --------------------------------------------------------------------------- encryption (RFC 8291)


def _hmac(key: bytes, data: bytes) -> bytes:
    h = hmac.HMAC(key, hashes.SHA256())
    h.update(data)
    return h.finalize()


def encrypt(payload: bytes, p256dh: str, auth: str, *, salt: bytes | None = None,
            sender_key: ec.EllipticCurvePrivateKey | None = None) -> bytes:
    """The aes128gcm body for one browser: header (salt, record size, our public key) + one encrypted record."""
    ua_public = unb64u(p256dh)
    auth_secret = unb64u(auth)
    sender_key = sender_key or ec.generate_private_key(ec.SECP256R1())
    as_public = _public_raw(sender_key)
    shared = sender_key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public))
    ikm = _hmac(_hmac(auth_secret, shared), b"WebPush: info\x00" + ua_public + as_public + b"\x01")
    salt = salt or os.urandom(16)
    prk = _hmac(salt, ikm)
    cek = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    record = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    return salt + RECORD_SIZE.to_bytes(4, "big") + bytes([len(as_public)]) + as_public + record


# --------------------------------------------------------------------------- subscriptions


def _check_endpoint(endpoint: str) -> None:
    parts = urlsplit(endpoint or "")
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not any(host == h or host.endswith("." + h) for h in PUSH_HOSTS):
        raise InvalidRequest("Not a known browser push service", code="push_endpoint")


def subscribe(session: Session, ctx: TenantContext, *, endpoint: str, p256dh: str, auth: str,
              user_agent: str | None = None) -> dict:
    _check_endpoint(endpoint)
    try:
        if len(unb64u(p256dh)) != 65 or len(unb64u(auth)) != 16:
            raise ValueError
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64u(p256dh))
    except (ValueError, TypeError) as exc:
        raise InvalidRequest("Bad subscription keys", code="push_keys") from exc
    sub = session.execute(select(PushSubscription).where(PushSubscription.endpoint == endpoint)).scalar_one_or_none()
    if sub is None:
        sub = PushSubscription(endpoint=endpoint)
        session.add(sub)
    sub.organization_id, sub.user_id = ctx.organization_id, ctx.user_id
    sub.p256dh, sub.auth, sub.user_agent = p256dh, auth, (user_agent or "")[:300] or None
    session.flush()
    # A person rarely has more than a few devices: keep the newest.
    mine = list(session.execute(select(PushSubscription).where(PushSubscription.user_id == ctx.user_id)
                                .order_by(PushSubscription.created_at.desc())).scalars())
    for old in mine[MAX_PER_USER:]:
        session.delete(old)
    session.commit()
    return {"subscribed": True, "devices": min(len(mine), MAX_PER_USER)}


def unsubscribe(session: Session, ctx: TenantContext, endpoint: str) -> None:
    session.execute(delete(PushSubscription).where(PushSubscription.endpoint == endpoint,
                                                   PushSubscription.user_id == ctx.user_id))
    session.commit()


def status(session: Session, ctx: TenantContext, endpoint: str | None = None) -> dict:
    devices = session.execute(select(PushSubscription.endpoint).where(PushSubscription.user_id == ctx.user_id)).scalars().all()
    return {"public_key": public_key(), "devices": len(devices), "this_device": bool(endpoint and endpoint in devices)}


# --------------------------------------------------------------------------- sending


@dataclass(frozen=True)
class Outgoing:
    subscription_id: str
    endpoint: str
    body: bytes
    topic: str | None = None


def prepare(session: Session, user_ids, message: dict) -> list[Outgoing]:
    """Encrypt ``message`` (title, body, url, tag) for every device of these users. Done inside the request."""
    ids = list(set(user_ids))
    if not ids:
        return []
    payload = json.dumps(message, ensure_ascii=False).encode()[:3000]
    topic = "".join(c for c in (message.get("tag") or "") if c.isalnum())[:32] or None
    return [Outgoing(sub.id, sub.endpoint, encrypt(payload, sub.p256dh, sub.auth), topic)
            for sub in session.execute(select(PushSubscription).where(PushSubscription.user_id.in_(ids))).scalars()]


def deliver(items: list[Outgoing], client: httpx.Client | None = None) -> dict:
    """Send after the response (FastAPI BackgroundTasks). Drops subscriptions the push service no longer knows."""
    if not items:
        return {"sent": 0, "gone": 0, "failed": 0}
    own = client is None
    client = client or httpx.Client(timeout=10)
    sent, gone, failed = [], [], 0
    try:
        for item in items:
            headers = {"TTL": str(TTL_SECONDS), "Content-Encoding": "aes128gcm", "Urgency": "high",
                       "Content-Type": "application/octet-stream", "Authorization": _vapid_header(item.endpoint)}
            if item.topic:
                headers["Topic"] = item.topic
            try:
                res = client.post(item.endpoint, content=item.body, headers=headers)
            except httpx.HTTPError as exc:
                log.warning("Push failed: %s", exc)
                failed += 1
                continue
            if res.status_code in (404, 410):
                gone.append(item.subscription_id)
            elif res.status_code >= 400:
                log.warning("Push refused (%s): %s", res.status_code, res.text[:200])
                failed += 1
            else:
                sent.append(item.subscription_id)
    finally:
        if own:
            client.close()
    if sent or gone:
        with db.SessionLocal() as session:
            if gone:
                session.execute(delete(PushSubscription).where(PushSubscription.id.in_(gone)))
            for sub in session.execute(select(PushSubscription).where(PushSubscription.id.in_(sent))).scalars():
                sub.last_sent_at = timeutil.now()
            session.commit()
    return {"sent": len(sent), "gone": len(gone), "failed": failed}
