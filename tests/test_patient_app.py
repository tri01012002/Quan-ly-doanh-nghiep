"""The customers' treatment plans, and the APEC app's own server on made-up data."""

from __future__ import annotations

import shutil
import ssl
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa import timeutil
from spa.config import settings
from spa.errors import Forbidden
from spa.models import TreatmentPlan
from spa.core.llm.provider import LLMTimeoutError
from spa.services import app_chat, app_demo, customer_app, finance
from tests.test_customer_app import _open, _sign_in

API = "/api/v1/app"


def _plan(w, customer, title, **more):
    return finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id, title=title, note="Ghi chú nội bộ",
                               items=[{"service_id": w.facial.id, "tooth": "36"}, {"service_id": w.laser.id}], **more)


def test_customer_sees_only_their_own_plans_with_consent(world):
    w = world
    _open(w)
    mine, _ = _sign_in(w, w.customers[0].phone)
    with pytest.raises(Forbidden) as err:
        customer_app.my_treatments(w.session, mine)
    assert err.value.code == "health_consent_required"
    customer_app.update_profile(w.session, mine, health_consent=True)

    accepted, quote, draft = (_plan(w, w.customers[0], t) for t in ("Đang làm", "Báo giá", "Nháp"))
    _plan(w, w.customers[1], "Của người khác")
    finance.accept_plan(w.session, w.owner, accepted.id)
    finance.send_quote(w.session, w.owner, quote.id)
    finance.complete_item(w.session, w.owner, w.session.execute(select(finance.TreatmentPlanItem.id).where(
        finance.TreatmentPlanItem.plan_id == accepted.id).order_by(finance.TreatmentPlanItem.sort_order)).scalars().first())
    finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id, plan_id=accepted.id,
                           amount_vnd=300_000, method="cash")

    plans = {p["title"]: p for p in customer_app.my_treatments(w.session, mine)["plans"]}
    assert set(plans) == {"Đang làm", "Báo giá"}  # not the unsent draft, not another customer's
    assert [s["status"] for s in plans["Đang làm"]["steps"]] == ["done", "next"]
    assert plans["Đang làm"]["value_vnd"] == 1_700_000 and plans["Đang làm"]["remaining_vnd"] == 1_400_000
    assert plans["Báo giá"]["status"] == "quote" and draft.id not in str(plans)
    assert "Ghi chú nội bộ" not in str(plans)


@pytest.fixture
def client(session, clock):
    from spa.patient_app import app

    with TestClient(app) as client:
        yield client


def _join(client, phone):
    org = client.get(f"{API}/config").json()["organization_id"]
    code = client.post(f"{API}/spa/{org}/otp", json={"phone": phone}).json()["dev_code"]
    token = client.post(f"{API}/spa/{org}/otp/verify", json={"phone": phone, "code": code}).json()["signup_token"]
    made = client.post(f"{API}/signup", json={"full_name": "Khách thử", "consent": True, "health_consent": True},
                       headers={"Authorization": f"Bearer {token}"})
    assert made.status_code == 200, made.text
    return {"Authorization": f"Bearer {made.json()['token']}"}


def test_app_server_on_sample_data(client, session, clock):
    config = client.get(f"{API}/config").json()
    assert config["demo"] is True and len(config["services"]) == 10
    page = client.get("/")
    assert page.status_code == 200 and "script-src 'self'" in page.headers["content-security-policy"]
    for file in ("app.js", "bot.js", "art.js", "style.css", "manifest.webmanifest", "icon-512.png", "qr.svg", "shared/data.js"):
        assert client.get(f"/{file}").status_code == 200, file

    one, two = _join(client, "0900000001"), _join(client, "0900000002")
    plans = client.get(f"{API}/me/treatments", headers=one).json()["plans"]
    assert {p["status"] for p in plans} == {"accepted", "quote", "completed"}
    mine = client.get(f"{API}/me/bookings", headers=one).json()
    assert len(mine) == 1
    # Another customer can neither see nor cancel it.
    assert client.post(f"{API}/me/bookings/{mine[0]['id']}/cancel", json={}, headers=two).status_code == 404
    assert mine[0]["id"] not in client.get(f"{API}/me/bookings", headers=two).text

    # Only the customers' part of the API answers here.
    for path in ("/customers", "/customer-app/settings", "/bookings", "/auth/login", "/site/info"):
        assert client.get(f"/api/v1{path}").status_code == 404, path
    for path in ("/me", "/me/bookings", "/me/treatments"):
        assert client.get(f"{API}{path}").status_code == 401, path

    # Free times are added again as days pass.
    clock.advance(days=30)
    client.get(f"{API}/config")
    day = timeutil.local_today("Asia/Ho_Chi_Minh")
    service = config["services"][0]["id"]
    one = _join(client, "0900000003")
    free = client.get(f"{API}/me/availability", params={"branch_id": config["branch_id"], "service_id": service,
                                                        "day": day.replace(day=min(day.day + 5, 28)).isoformat()}, headers=one)
    assert free.status_code == 200 and free.json()


def test_sample_data_refuses_production(session, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    with pytest.raises(RuntimeError):
        app_demo.prepare(session)
    assert session.execute(select(TreatmentPlan.id)).first() is None


def test_the_assistant_may_listen_and_every_script_is_served(client):
    page = client.get("/")
    assert "microphone=(self)" in page.headers["permissions-policy"] and "camera=()" in page.headers["permissions-policy"]
    for name in ("bot-lang.js", "bot.js", "app.js", "talk.js"):
        assert f"{name}?v=" in page.text and client.get(f"/{name}").status_code == 200
    config = client.get(f"{API}/config").json()
    assert {"hours_en", "secure_port"} <= set(config)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_assistant_understands_five_languages():
    root = Path(__file__).parent.parent
    done = subprocess.run(["node", "tests/bot_lang.test.cjs"], cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr


def test_trial_certificate_covers_the_address_and_is_kept(tmp_path):
    from scripts.self_signed_cert import write

    file = tmp_path / "https.pem"
    assert write(file, ["192.168.1.10", "localhost"]) is True
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(file)
    assert write(file, ["192.168.1.10", "localhost"]) is False  # phones that accepted it are not asked again
    assert write(file, ["192.168.1.11", "localhost"]) is True


class _Claude:
    """Stands in for the provider: answers what the test says and keeps what it was sent."""

    def __init__(self, **answer):
        self.answer, self.sent = {"say": "", "lang": "en", "do": "none", **answer}, []

    def generate_structured(self, system, user, schema):
        self.sent.append((system, user))
        if "error" in self.answer:
            raise self.answer["error"]
        return schema(**self.answer)


@pytest.fixture
def claude(monkeypatch):
    app_chat.reset()
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")

    def use(**answer):
        fake = _Claude(**answer)
        monkeypatch.setattr(app_chat, "_llm", fake)
        return fake

    yield use
    app_chat.reset()


def _chat(client, headers, text="Hello", **more):
    return client.post(f"{API}/me/chat", json={"lang": "en", "turns": [{"who": "customer", "text": text}], **more}, headers=headers)


def test_free_conversation_goes_through_claude_without_personal_data(client, claude):
    assert client.get(f"{API}/config").json()["ai"] is True
    me = _join(client, "0900000011")
    fake = claude(say="**Sure**, <b>I can</b>.", lang="vi")
    answer = _chat(client, me, "Call me on 0912 345 678 or an@example.com")
    assert answer.status_code == 200, answer.text
    assert answer.json()["say"] == "Sure, bI can/b." and answer.json()["lang"] == "vi"  # no tags or markdown reach the page
    system, user = fake.sent[0]
    assert "APEC" in system and "{" not in system.replace("{}", "")
    for private in ("0912", "example.com", "0900000011", "Khách thử"):
        assert private not in system + user
    assert _chat(client, {}).status_code == 401 and len(fake.sent) == 1


def test_what_claude_may_not_say_is_checked(client, claude):
    me = _join(client, "0900000012")

    def ask(**answer):
        claude(**answer)
        return _chat(client, me)

    price = ask(say="An implant is about 20 triệu.").json()
    assert price["do"] == "price" and price["say"] == ""  # the app says who gives the price
    urgent = ask(say="Take a rest first.", do="urgent").json()
    assert urgent["do"] == "urgent" and urgent["say"] == ""  # the app's own fixed text
    booked = ask(say="Your visit is booked!", do="book", service="implant", day="2027-01-05", time="25:00").json()
    assert booked["say"] == "" and booked["day"] == "2027-01-05" and booked["time"] is None
    for bad in ({"say": "Your visit is booked!"}, {"say": "Mình là người thật."}, {"say": "Cam kết không đau."}, {"say": " "},
                {"error": LLMTimeoutError("slow")}):
        refused = ask(**bad)
        assert refused.status_code == 503 and refused.json()["error"]["code"] == "chat_unavailable", bad
    assert _chat(client, me, turns=[{"who": "assistant", "text": "Hi"}]).status_code == 503
    assert _chat(client, me, lang="fr").status_code == 422


def test_chat_limits_and_no_key(client, claude, monkeypatch):
    me, other = _join(client, "0900000013"), _join(client, "0900000014")
    fake = claude(say="Hi")
    monkeypatch.setattr(app_chat, "PER_HOUR", 2)
    assert [_chat(client, me).status_code for _ in range(3)] == [200, 200, 429]
    monkeypatch.setattr(app_chat, "PER_DAY", 3)
    assert [_chat(client, other).status_code for _ in range(2)] == [200, 429] and len(fake.sent) == 3
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "")
    assert client.get(f"{API}/config").json()["ai"] is False and _chat(client, other).status_code == 503


def test_the_request_claude_receives():
    """The real provider with a stand-in SDK client: model, effort, a schema the API accepts, and stop reasons."""
    from types import SimpleNamespace as N

    from spa.core.llm.anthropic_provider import AnthropicProvider

    sent = {}

    def create(**request):
        sent.update(request)
        text = '{"say":"Hi","lang":"en","do":"none","service":null,"day":null,"time":null,"part":null}'
        return N(stop_reason="end_turn", content=[N(type="text", text=text)], usage=None, model="m")

    provider = AnthropicProvider(model=app_chat.MODEL, effort="low", client=N(beta=N(messages=N(create=create))))
    assert provider.generate_structured("s", "u", app_chat.Answer).say == "Hi"
    schema = sent["output_config"]["format"]["schema"]
    assert sent["model"] == "claude-opus-5-6" and sent["output_config"]["effort"] == "low"
    assert set(schema["required"]) == set(app_chat.Answer.model_fields) and schema["additionalProperties"] is False
