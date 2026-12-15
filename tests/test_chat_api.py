"""Chat over HTTP: Messenger/Zalo webhooks, public web chat, staff inbox, AI report."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from spa.ai import runner
from spa.config import settings
from spa.main import create_app
from tests.chat_helpers import ScriptedLLM, act, reply
from tests.test_api import API, auth, login


@pytest.fixture
def client(engine, clock, monkeypatch):
    monkeypatch.setattr(settings, "META_VERIFY_TOKEN", "verify-me")
    monkeypatch.setattr(settings, "META_APP_SECRET", "app-secret")
    monkeypatch.setattr(settings, "ZALO_APP_ID", "zalo-app")
    monkeypatch.setattr(settings, "ZALO_OA_SECRET_KEY", "zalo-secret")
    runner.set_llm(None)
    with TestClient(create_app()) as client:
        yield client
    runner.reset_llm()


@pytest.fixture
def spa(client):
    res = client.post(f"{API}/setup/bootstrap", json={
        "organization_name": "Spa Demo", "branch_name": "Quận 1", "owner_email": "owner@spa.test",
        "owner_name": "Chủ spa", "owner_password": "Spa-test-pass-26"})
    branch_id = res.json()["branch_id"]
    owner = auth(login(client, "owner@spa.test"))
    client.post(f"{API}/services", headers=owner, json={
        "code": "FACIAL", "name": "Chăm sóc da", "category": "spa", "duration_minutes": 60, "price_vnd": 500000})
    return {"owner": owner, "branch_id": branch_id}


def _channel(client, spa, channel, **extra) -> dict:
    res = client.post(f"{API}/channel-accounts", headers=spa["owner"], json={
        "branch_id": spa["branch_id"], "channel": channel, "display_name": channel, **extra})
    assert res.status_code == 201, res.text
    return res.json()


def _signed(body: dict) -> tuple[bytes, dict]:
    raw = json.dumps(body).encode()
    signature = hmac.new(b"app-secret", raw, hashlib.sha256).hexdigest()
    return raw, {"X-Hub-Signature-256": f"sha256={signature}", "Content-Type": "application/json"}


def _messenger_event(text: str, mid: str, psid: str = "PSID-9") -> dict:
    return {"object": "page", "entry": [{"id": "PAGE-1", "time": 1, "messaging": [
        {"sender": {"id": psid}, "recipient": {"id": "PAGE-1"}, "timestamp": 1, "message": {"mid": mid, "text": text}}
    ]}]}


def test_channel_account_token_is_write_only(client, spa):
    account = _channel(client, spa, "messenger", external_id="PAGE-1", access_token="secret-token")
    assert account["has_access_token"] is True and "access_token" not in account
    assert "secret-token" not in json.dumps(client.get(f"{API}/channel-accounts", headers=spa["owner"]).json())
    assert client.post(f"{API}/channel-accounts", headers=spa["owner"], json={
        "branch_id": spa["branch_id"], "channel": "messenger", "display_name": "x", "external_id": "PAGE-1",
    }).status_code == 422


def test_messenger_webhook(client, spa):
    _channel(client, spa, "messenger", external_id="PAGE-1", access_token="t")
    verify = client.get("/api/v1/webhooks/messenger",
                        params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"})
    assert verify.status_code == 200 and verify.text == "42"
    assert client.get("/api/v1/webhooks/messenger", params={
        "hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "42"}).status_code == 403

    raw, headers = _signed(_messenger_event("chăm sóc da giá bao nhiêu", "mid.1"))
    assert client.post(f"{API}/webhooks/messenger", content=raw,
                       headers={**headers, "X-Hub-Signature-256": "sha256=bad"}).status_code == 403
    runner.set_llm(ScriptedLLM([act("search_services", query="chăm sóc da"), reply("Dạ 500.000đ ạ.")]))
    assert client.post(f"{API}/webhooks/messenger", content=raw, headers=headers).status_code == 200
    assert client.post(f"{API}/webhooks/messenger", content=raw, headers=headers).status_code == 200  # retry

    inbox = client.get(f"{API}/conversations", headers=spa["owner"]).json()
    assert len(inbox) == 1 and inbox[0]["channel"] == "messenger"
    detail = client.get(f"{API}/conversations/{inbox[0]['id']}", headers=spa["owner"]).json()
    assert [(m["sender_type"], m["text"]) for m in detail["messages"]] == [
        ("customer", "chăm sóc da giá bao nhiêu"), ("ai", "Dạ em là trợ lý ảo của Spa Demo ạ. Dạ 500.000đ ạ.")]
    assert detail["messages"][1]["meta"]["trace"][0]["action"] == "search_services"


def test_staff_inbox_flow(client, spa):
    _channel(client, spa, "messenger", external_id="PAGE-1", access_token="t")
    raw, headers = _signed(_messenger_event("cho mình gặp nhân viên", "mid.1"))
    client.post(f"{API}/webhooks/messenger", content=raw, headers=headers)
    waiting = client.get(f"{API}/conversations", headers=spa["owner"], params={"needs_human": True}).json()
    assert waiting[0]["handoff_reason"] == "customer_requested_human"
    conversation_id = waiting[0]["id"]

    res = client.post(f"{API}/conversations/{conversation_id}/reply", headers=spa["owner"],
                      json={"text": "Dạ em Lan đây ạ"})
    assert res.status_code == 201 and res.json()["delivery_status"] == "pending"
    assert client.get(f"{API}/conversations", headers=spa["owner"], params={"needs_human": True}).json() == []
    res = client.post(f"{API}/conversations/{conversation_id}/hand-back", headers=spa["owner"])
    assert res.json()["mode"] == "ai"
    assert client.post(f"{API}/conversations/{conversation_id}/close", headers=spa["owner"]).json()["status"] == "closed"


def test_zalo_webhook_signature(client, spa):
    _channel(client, spa, "zalo_oa", external_id="OA-1", access_token="t")
    body = {"app_id": "zalo-app", "event_name": "user_send_text", "timestamp": "1700000000000",
            "sender": {"id": "ZU-1"}, "recipient": {"id": "OA-1"}, "message": {"text": "xin chào", "msg_id": "z1"}}
    raw = json.dumps(body).encode()
    mac = hashlib.sha256(("zalo-app" + raw.decode() + "1700000000000" + "zalo-secret").encode()).hexdigest()
    assert client.post(f"{API}/webhooks/zalo", content=raw, headers={"X-ZEvent-Signature": "mac=bad"}).status_code == 403
    assert client.post(f"{API}/webhooks/zalo", content=raw, headers={"X-ZEvent-Signature": f"mac={mac}"}).status_code == 200
    inbox = client.get(f"{API}/conversations", headers=spa["owner"]).json()
    assert inbox[0]["channel"] == "zalo_oa" and inbox[0]["handoff_reason"] == "ai_unavailable"


def test_public_web_chat(client, spa, monkeypatch):
    widget = _channel(client, spa, "webchat")["external_id"]
    assert widget.startswith("wc_")
    assert client.post(f"{API}/public/webchat/wrong/conversations", json={}).status_code == 404
    started = client.post(f"{API}/public/webchat/{widget}/conversations", json={"display_name": "Khách web"}).json()
    cid, token = started["conversation_id"], started["token"]
    url = f"{API}/public/webchat/conversations/{cid}/messages"

    assert client.post(url, json={"text": "hi", "client_message_id": "c-00000001"}).status_code == 401
    assert client.get(url, headers={"X-Chat-Token": "wrong"}).status_code == 401
    runner.set_llm(ScriptedLLM([reply("Dạ em chào chị ạ.")]))
    sent = client.post(url, headers={"X-Chat-Token": token}, json={"text": "hi", "client_message_id": "c-00000001"})
    assert sent.status_code == 201
    again = client.post(url, headers={"X-Chat-Token": token}, json={"text": "hi", "client_message_id": "c-00000001"})
    assert again.json()["id"] == sent.json()["id"]

    messages = client.get(url, headers={"X-Chat-Token": token}).json()
    assert [m["sender_type"] for m in messages] == ["customer", "ai"]
    assert messages[1]["text"] == "Dạ em là trợ lý ảo của Spa Demo ạ. Dạ em chào chị ạ."
    assert "meta" not in messages[1]  # no internal trace on the public API
    assert client.get(url, headers={"X-Chat-Token": token}, params={"after": messages[0]["id"]}).json() == messages[1:]

    monkeypatch.setattr(settings, "WEBCHAT_MAX_MESSAGES_PER_10_MIN", 1)
    assert client.post(url, headers={"X-Chat-Token": token},
                       json={"text": "again", "client_message_id": "c-00000002"}).status_code == 429


def test_ai_assistant_report(client, spa):
    _channel(client, spa, "messenger", external_id="PAGE-1", access_token="t")
    for i, text in enumerate(["xin chào", "cho gặp nhân viên"]):
        runner.set_llm(ScriptedLLM([reply("Dạ chào chị ạ.")]))
        raw, headers = _signed(_messenger_event(text, f"mid.{i}", psid=f"P{i}"))
        client.post(f"{API}/webhooks/messenger", content=raw, headers=headers)
    report = client.get(f"{API}/reports/ai-assistant", headers=spa["owner"], params={
        "branch_id": spa["branch_id"], "start_day": "2026-12-14", "end_day": "2026-12-14"}).json()
    assert report["conversations"] == 2 and report["ai_replies"] == 2
    assert report["handoffs_by_reason"] == {"customer_requested_human": 1}
    assert report["handoff_rate_pct"] == 50.0 and report["median_first_response_seconds"] == 0
