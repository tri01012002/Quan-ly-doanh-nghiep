"""Web Push: the encryption a browser can decrypt (RFC 8291), VAPID signing, who gets pushed, gone subscriptions."""

from __future__ import annotations

import base64
import json

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select

from spa.config import get_settings
from spa.errors import InvalidRequest
from spa.main import create_app
from spa.models import PushSubscription
from spa.services import push, workspace


@pytest.fixture(autouse=True)
def _keys(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "VAPID_KEY_FILE", str(tmp_path / "vapid.pem"))
    monkeypatch.setattr(get_settings(), "VAPID_PRIVATE_KEY", "")
    monkeypatch.setattr(get_settings(), "DRIVE_DIR", str(tmp_path / "drive"))
    push._key_cache.clear()


class Browser:
    """What a browser holds for one subscription, and how it decrypts (the receiving side of RFC 8291)."""

    def __init__(self, endpoint: str):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.auth = b"0123456789abcdef"
        self.endpoint = endpoint

    @property
    def p256dh(self) -> str:
        return push.b64u(self.key.public_key().public_bytes(serialization.Encoding.X962,
                                                            serialization.PublicFormat.UncompressedPoint))

    def decrypt(self, body: bytes) -> dict:
        salt, rs, idlen = body[:16], int.from_bytes(body[16:20], "big"), body[20]
        as_public = body[21:21 + idlen]
        assert rs == 4096 and idlen == 65
        ua_public = push.unb64u(self.p256dh)
        shared = self.key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public))
        ikm = push._hmac(push._hmac(self.auth, shared), b"WebPush: info\x00" + ua_public + as_public + b"\x01")
        prk = push._hmac(salt, ikm)
        cek = push._hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
        nonce = push._hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        plain = AESGCM(cek).decrypt(nonce, body[21 + idlen:], None)
        assert plain.endswith(b"\x02")
        return json.loads(plain[:-1])


def test_rfc8291_vector():
    """The worked example in RFC 8291 section 5: same keys and salt give the same bytes."""
    ua_private = push.unb64u("q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94")
    sender = ec.derive_private_key(int.from_bytes(push.unb64u("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big"),
                                   ec.SECP256R1())
    assert ua_private  # receiver key is only needed to decrypt; the expected output pins the sender side
    body = push.encrypt(b"When I grow up, I want to be a watermelon",
                        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
                        "BTBZMqHH6r4Tts7J_aSIgg", salt=push.unb64u("DGv6ra1nlYgDCS1FRnbzlw"), sender_key=sender)
    assert push.b64u(body) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_y"
        "l95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN")


def test_vapid_and_encryption_roundtrip():
    browser = Browser("https://fcm.googleapis.com/fcm/send/abc")
    body = push.encrypt(json.dumps({"title": "Hà", "body": "Chào em"}).encode(), browser.p256dh, push.b64u(browser.auth))
    assert browser.decrypt(body) == {"title": "Hà", "body": "Chào em"}

    header = push._vapid_header(browser.endpoint)
    token, key = header.removeprefix("vapid t=").split(", k=")
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), push.unb64u(key))
    claims = jwt.decode(token, public, algorithms=["ES256"], audience="https://fcm.googleapis.com")
    assert claims["sub"] and claims["exp"] > 0
    assert push.public_key() == key                                  # same key from the file next time
    push._key_cache.clear()
    assert push.public_key() == key


def test_subscriptions_and_chat_push(world):
    s = world.session
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    mai = world.ctx_for("technician", world.employees["Mai"])
    with pytest.raises(InvalidRequest):
        push.subscribe(s, hoa, endpoint="http://169.254.169.254/latest", p256dh="x", auth="y")
    with pytest.raises(InvalidRequest):
        push.subscribe(s, hoa, endpoint="https://evil.example.com/fcm.googleapis.com", p256dh="x", auth="y")
    phone = Browser("https://fcm.googleapis.com/fcm/send/hoa-phone")
    laptop = Browser("https://updates.push.services.mozilla.com/wpush/v2/hoa-laptop")
    for b in (phone, laptop):
        push.subscribe(s, hoa, endpoint=b.endpoint, p256dh=b.p256dh, auth=push.b64u(b.auth))
    mine = Browser("https://fcm.googleapis.com/fcm/send/mai")
    push.subscribe(s, mai, endpoint=mine.endpoint, p256dh=mine.p256dh, auth=push.b64u(mine.auth))
    assert push.status(s, hoa, phone.endpoint) == {"public_key": push.public_key(), "devices": 2, "this_device": True}

    room = workspace.open_direct(s, mai, hoa.user_id)
    msg = workspace.send(s, mai, room["id"], body="Mai đây, chiều nay đổi ca nhé")
    items = workspace.push_for_message(s, mai, room["id"], msg)
    assert {i.endpoint for i in items} == {phone.endpoint, laptop.endpoint}   # not the sender's own phone
    note = phone.decrypt(next(i for i in items if i.endpoint == phone.endpoint).body)
    assert note["title"] == "User 2" and note["body"].startswith("Mai đây") and note["url"].endswith(room["id"])

    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(410 if "laptop" in str(request.url) else 201)

    result = push.deliver(items, client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert result == {"sent": 1, "gone": 1, "failed": 0}
    assert calls[0].headers["content-encoding"] == "aes128gcm" and calls[0].headers["authorization"].startswith("vapid t=")
    s.expire_all()
    left = s.execute(select(PushSubscription.endpoint).where(PushSubscription.user_id == hoa.user_id)).scalars().all()
    assert left == [phone.endpoint]

    # The same browser, now logged in as Mai, belongs to Mai.
    push.subscribe(s, mai, endpoint=phone.endpoint, p256dh=phone.p256dh, auth=push.b64u(phone.auth))
    assert push.status(s, hoa)["devices"] == 0
    push.unsubscribe(s, mai, phone.endpoint)
    assert push.status(s, mai)["devices"] == 1


def test_routes_exist():
    paths = create_app().openapi()["paths"]
    for path in ("/api/v1/push", "/api/v1/push/subscriptions", "/api/v1/push/unsubscribe", "/api/v1/push/test"):
        assert path in paths, path


def test_b64_helpers():
    assert push.unb64u(push.b64u(b"\x00\xff")) == b"\x00\xff"
    assert base64.urlsafe_b64encode(b"a")  # sanity
