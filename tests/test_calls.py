"""Call centre: call records in (Stringee, generic), matching, recordings → transcript → score, statistics."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import date, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.config import settings
from spa.errors import Forbidden, InvalidRequest, NotFound
from spa.models import Call
from spa.services import bookings, calls, customers, daily_report
from spa.services.calls import CallReview
from tests.conftest import vn

DAY = date(2026, 12, 14)
MP3 = b"ID3" + b"\x00" * 64
TRANSCRIPT = ("Dạ em chào chị, em là Tuấn bên Spa Test, cuộc gọi được ghi âm để nâng cao chất lượng dịch vụ ạ. "
              "Chị đang quan tâm vấn đề gì về da ạ? Da em bị mụn với thâm. Dạ bên em có gói chăm sóc da "
              "giá 500.000đ, làm khoảng 60 phút. Có đau không em? Dạ không đau đâu chị, chỉ hơi châm chích. "
              "Vậy chị đặt sáng thứ ba 10 giờ được không ạ? Ừ được em. Dạ em cảm ơn chị, hẹn gặp chị thứ ba.")


class FakeLLM:
    model = "fake-model"

    def __init__(self, review: dict | None = None, error: Exception | None = None):
        self.review, self.error, self.prompts = review, error, []

    def generate_structured(self, system, user, schema):
        self.prompts.append(user)
        if self.error:
            raise self.error
        return schema.model_validate(self.review)


class FakeSTT:
    name = "fake"

    def __init__(self, text: str = TRANSCRIPT):
        self.text, self.calls = text, 0

    def transcribe(self, path: Path) -> str:
        assert path.read_bytes() == MP3
        self.calls += 1
        return self.text


def review(**quotes) -> dict:
    found = {"greeting": "em là Tuấn bên Spa Test", "recording_notice": "cuộc gọi được ghi âm",
             "needs": "Chị đang quan tâm vấn đề gì về da", "advice": "gói chăm sóc da giá 500.000đ",
             "objection": "không đau đâu chị", "close": "đặt sáng thứ ba 10 giờ được không",
             "closing": "em cảm ơn chị, hẹn gặp chị thứ ba"}
    found.update(quotes)
    rows = [{"key": k, "result": "met" if v else "missed", "evidence": v, "comment": "ok"} for k, v in found.items()]
    rows.append({"key": "no_overpromise", "result": "met", "evidence": "chỉ hơi châm chích", "comment": "ok"})
    return {"criteria": rows, "customer_need": "Trị mụn, thâm", "call_result": "booked",
            "summary": "Tư vấn đủ, chốt được lịch.", "strengths": ["Hỏi nhu cầu trước"], "improvements": ["Nói rõ giá gói"]}


@pytest.fixture
def recordings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CALL_RECORDINGS_DIR", str(tmp_path / "rec"))
    return tmp_path / "rec"


def _account(w, provider="stringee", **kw):
    kw.setdefault("signing_secret", "sign-secret")
    if provider == "stringee":
        kw.setdefault("api_key_sid", "SK123")
        kw.setdefault("api_key_secret", "api-secret-0123456789abcdef0123456789")
    else:
        kw.setdefault("recording_url_prefix", "https://rec.example.vn/")
    return calls.create_account(w.session, w.owner, branch_id=w.branch_id, provider=provider,
                                display_name="Hotline", **kw)


def ended(call_id="call-vn-1", *, at=None, duration=125, talk=100, to="84900000001", cause="USER_END_CALL",
          reason="CLIENT_MAKE_CALL", user="tuan.ts"):
    at = at or vn(10, 5)
    ours = {"number": "842873000000", "alias": "842873000000", "is_online": False, "type": "internal"}
    theirs = {"number": to, "alias": to, "is_online": False, "type": "external"}
    inbound = reason == "EXTERNAL_CALL_IN"
    return {"call_status": "ended", "project_id": 25, "request_from_user_id": user, "type": "stringee_call",
            "timestamp_ms": int(at.timestamp() * 1000), "call_id": call_id, "callCreatedReason": reason,
            "endCallCause": cause, "endedBy": "EXTERNAL", "callType": "CALL", "duration": duration,
            "answerDuration": talk, "from": theirs if inbound else ours, "to": ours if inbound else theirs}


def _sign(raw: bytes) -> str:
    return base64.b64encode(hmac.new(b"sign-secret", raw, hashlib.sha1).digest()).decode()


def test_stringee_events_make_calls(world, clock):
    w = world
    account = _account(w)
    call = calls.record_call(w.session, account, calls.parse_stringee(ended()))
    assert (call.direction, call.customer_phone, call.hotline, call.outcome) == ("outbound", "0900000001", "02873000000", "answered")
    assert call.started_at == vn(10, 5) - timedelta(seconds=125) and call.talk_seconds == 100
    assert call.customer_id == w.customers[0].id and call.consent_warning == "no_consent"
    assert call.employee_id is None and call.agent_ref == "tuan.ts"
    assert calls.list_agents(w.session, w.owner, account.id)["unmapped"] == [{"agent_ref": "tuan.ts", "calls": 1}]

    calls.set_agent(w.session, w.owner, account.id, agent_ref="tuan.ts", employee_id=w.employees["Tuấn"].id)
    assert call.employee_id == w.employees["Tuấn"].id  # earlier calls are credited too
    again = calls.record_call(w.session, account, calls.parse_stringee(ended()))
    assert again.id == call.id and w.session.execute(select(Call)).scalars().all() == [call]

    busy = calls.parse_stringee(ended("c2", talk=0, cause="486 Busy Here"))
    assert busy.outcome == "busy" and busy.answered_at is None
    assert calls.parse_stringee(ended("c3", talk=0, cause="480 Temporarily Unavailable")).outcome == "no_answer"
    assert calls.parse_stringee(ended("c4", talk=0, cause="CAN_NOT_MAKE_CALL")).outcome == "failed"
    inbound = calls.parse_stringee(ended("c5", reason="EXTERNAL_CALL_IN", to="0912345678"))
    assert (inbound.direction, inbound.customer_number) == ("inbound", "0912345678")
    staff = ended("c6")
    staff["to"]["type"] = "internal"
    assert calls.parse_stringee(staff) is None
    assert calls.parse_stringee({**ended(), "call_status": "answered"}) is None

    customers.update_customer(w.session, w.owner, w.customers[1].id, marketing_consent=True)
    assert calls.record_call(w.session, account, calls.parse_stringee(ended("c7", to="84900000002"))).consent_warning is None
    customers.update_customer(w.session, w.owner, w.customers[2].id, do_not_contact=True)
    assert calls.record_call(w.session, account, calls.parse_stringee(ended("c8", to="84900000003"))).consent_warning == "do_not_contact"


def test_recording_callback_before_the_call_record(world, clock, recordings):
    w = world
    account = _account(w)
    url = "https://api.stringee.com/v1/call/recording/call-vn-9"
    assert calls.handle_stringee(w.session, account, {"type": "recording", "call_id": "call-vn-9", "recording_url": url,
                                                      "project_id": 25}) == "recording"
    stub = w.session.execute(select(Call)).scalar_one()
    assert stub.ended_at is None and stub.recording_status == "pending"
    assert calls.handle_stringee(w.session, account, ended("call-vn-9")) == "call"
    assert stub.ended_at is not None and stub.recording_status == "pending"

    calls.handle_stringee(w.session, account, {"type": "recording", "call_id": "x", "recording_url": "https://evil.test/a.mp3"})
    other = w.session.execute(select(Call).where(Call.provider_call_id == "x")).scalar_one()
    assert other.recording_status == "failed" and other.processing_note == "recording_url_not_allowed"

    token = calls.stringee_token(account)
    assert jwt.get_unverified_header(token)["cty"] == "stringee-api;v=1"
    # The token is dated by the test clock, not the wall clock: check its 10-minute expiry against that.
    claims = jwt.decode(token, "api-secret-0123456789abcdef0123456789", algorithms=["HS256"],
                        options={"verify_exp": False})
    assert claims["iss"] == "SK123" and claims["rest_api"] is True
    assert claims["exp"] == int(clock().timestamp()) + 600


def test_pipeline_fetch_transcribe_score(world, clock, recordings):
    w = world
    account = _account(w)
    calls.set_agent(w.session, w.owner, account.id, agent_ref="tuan.ts", employee_id=w.employees["Tuấn"].id)
    calls.record_call(w.session, account, calls.parse_stringee(ended("long")))
    calls.record_call(w.session, account, calls.parse_stringee(ended("short", talk=12, duration=20)))
    for cid in ("long", "short"):
        calls.record_recording(w.session, account, cid, f"https://api.stringee.com/v1/call/recording/{cid}")
    fetched = []

    def fetch(acc, url):
        fetched.append(url)
        return MP3

    # No speech-to-text yet: recordings are kept, the long call waits, the short one is skipped.
    out = calls.process_due(w.session, transcriber=None, fetch=fetch)
    assert out["recordings"] == 2
    long, short = (w.session.execute(select(Call).where(Call.provider_call_id == c)).scalar_one() for c in ("long", "short"))
    assert Path(long.recording_path).read_bytes() == MP3 and long.recording_path.endswith(".mp3")
    assert (long.transcript_status, long.processing_note) == ("pending", "no_stt_configured")
    assert (short.transcript_status, short.processing_note) == ("off", "too_short")

    stt = FakeSTT()
    calls.process_due(w.session, transcriber=stt, fetch=fetch)  # no AI yet
    assert long.transcript_status == "done" and long.score_status == "pending" and long.processing_note == "no_ai_configured"
    assert json.loads(long.flags_json) == {"recording_notice": True, "unlisted_prices": [], "promises": []}

    llm = FakeLLM(review())
    calls.process_due(w.session, llm=llm, transcriber=stt, fetch=fetch)
    assert long.score_status == "done" and long.score_pct == 100 and long.score_model == "fake-model"
    assert "giá 500.000đ" in llm.prompts[0] and "Chăm sóc da: 500.000đ" in llm.prompts[0]
    assert stt.calls == 1 and len(fetched) == 2

    # Quotes that are not in the transcript don't count.
    calls.rescore(w.session, w.owner, long.id)
    calls.process_due(w.session, llm=FakeLLM(review(close="chị đặt lịch luôn nhé", closing=None)), transcriber=stt, fetch=fetch)
    detail = calls.get_call(w.session, w.owner, long.id)
    results = {c["key"]: c["result"] for c in detail["review"]["criteria"]}
    assert results["close"] == "unverified" and results["closing"] == "missed"
    assert detail["score_pct"] == 90  # close (weight 2) left out: 9 of the other 10

    # Mostly invented quotes: the score is thrown away.
    calls.rescore(w.session, w.owner, long.id)
    bogus = review(**{k: "câu không có" for k in ("greeting", "recording_notice", "needs", "advice", "objection")})
    calls.process_due(w.session, llm=FakeLLM(bogus), transcriber=stt, fetch=fetch)
    assert long.score_status == "failed" and long.processing_note.startswith("ungrounded")
    calls.rescore(w.session, w.owner, long.id)
    calls.process_due(w.session, llm=FakeLLM(error=RuntimeError("down")), transcriber=stt, fetch=fetch)
    assert long.score_status == "failed" and long.processing_note == "ai_error: RuntimeError"

    # Audio is deleted after the retention period; transcript and score stay.
    calls.process_due(w.session, transcriber=stt, fetch=fetch, now=vn(11, day=14) + timedelta(days=91))
    assert long.recording_status == "deleted" and long.recording_path is None and long.transcript


def test_transcript_flags():
    flags = calls.transcript_flags("Gói này 450.000đ thôi, cam kết hết mụn luôn chị", {500_000})
    assert flags == {"recording_notice": False, "unlisted_prices": [450_000], "promises": ["cam ket"]}


def test_statistics_and_who_sees_what(world, clock):
    w = world
    account = _account(w)
    tuan, lan = w.employees["Tuấn"], w.employees["Lan"]
    calls.set_agent(w.session, w.owner, account.id, agent_ref="tuan.ts", employee_id=tuan.id)
    calls.set_agent(w.session, w.owner, account.id, agent_ref="lan.lt", employee_id=lan.id)
    calls.record_call(w.session, account, calls.parse_stringee(ended("a", at=vn(9, 10))))
    calls.record_call(w.session, account, calls.parse_stringee(ended("b", at=vn(9, 20), to="84900000002", talk=0,
                                                                    cause="480 Temporarily Unavailable")))
    calls.record_call(w.session, account, calls.parse_stringee(ended("c", at=vn(9, 30), user="lan.lt", to="0900000003",
                                                                    reason="EXTERNAL_CALL_IN", talk=60)))
    # Customer 1 books after Tuấn's call and comes; customer 2 books on their own two days later (not counted).
    clock.set(vn(9, 15))
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                         service_id=w.facial.id, start_at=vn(13), employee_id=w.employees["Hoa"].id,
                                         idempotency_key=w.key(), sales_employee_id=tuan.id, channel="phone")
    clock.set(vn(13, 5))
    bookings.check_in(w.session, w.owner, booking.id)

    got = calls.summary(w.session, w.owner, branch_id=w.branch_id, start_day=DAY, end_day=DAY)["employees"]
    by_name = {r["employee_name"]: r for r in got}
    t = by_name["Tuấn"]
    assert (t["outbound"], t["outbound_answered"], t["answer_rate_pct"], t["bookings"], t["showed_up"]) == (2, 1, 50, 1, 1)
    assert t["consent_warnings"] == 2 and t["avg_talk_seconds"] == 100
    assert (by_name["Lan"]["inbound"], by_name["Lan"]["inbound_answered"], by_name["Lan"]["bookings"]) == (1, 1, 0)

    rows = calls.list_calls(w.session, w.owner, branch_id=w.branch_id, start_day=DAY, end_day=DAY)
    assert [r["booking"] is not None for r in rows] == [False, False, True]  # newest first

    tuan_ctx, mai_ctx = w.ctx_for("telesale", tuan), w.ctx_for("telesale", w.employees["Mai"])
    mine = calls.list_calls(w.session, tuan_ctx, branch_id=w.branch_id, start_day=DAY, end_day=DAY)
    assert {r["employee_name"] for r in mine} == {"Tuấn"} and len(mine) == 2
    assert calls.list_calls(w.session, mai_ctx, branch_id=w.branch_id, start_day=DAY, end_day=DAY) == []
    with pytest.raises(NotFound):
        calls.get_call(w.session, mai_ctx, mine[0]["id"])
    with pytest.raises(Forbidden):
        calls.rescore(w.session, tuan_ctx, mine[0]["id"])
    with pytest.raises(Forbidden):
        calls.create_account(w.session, tuan_ctx, branch_id=w.branch_id, provider="generic", display_name="x")
    with pytest.raises(InvalidRequest):
        calls.update_script(w.session, w.owner, criteria=[{"key": "Bad Key", "label": "x", "description": "y",
                                                           "weight": 1}], min_talk_seconds=30)
    script = calls.update_script(w.session, w.owner, criteria=calls.DEFAULT_CRITERIA[:3], min_talk_seconds=45)
    assert len(script["criteria"]) == 3 and not script["is_default"]

    text = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, DAY))
    assert "- Tổng đài: gọi ra 2 (1 nghe máy); gọi đến 1; 1 lịch đặt từ cuộc gọi" in text
    assert "- 2 cuộc gọi ra tới khách chưa đồng ý nhận liên hệ" in text


def test_webhooks_and_recording_over_http(world, clock, recordings):
    from tests.test_api import API, auth, login

    w = world
    stringee = _account(w)
    generic = _account(w, provider="generic")
    calls.set_agent(w.session, w.owner, generic.id, agent_ref="ext-201", employee_id=w.employees["Tuấn"].id)
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        raw = json.dumps(ended()).encode()
        url = f"{API}/webhooks/calls/stringee/{stringee.webhook_key}"
        assert client.post(url, content=raw, headers={"X-STRINGEE-SIGNATURE": "bad"}).status_code == 403
        assert client.post(f"{API}/webhooks/calls/stringee/nope", content=raw).status_code == 404
        assert client.post(url, content=raw, headers={"X-STRINGEE-SIGNATURE": _sign(raw)}).json() == {"status": "call"}

        record = {"call_id": "g-1", "direction": "outbound", "customer_number": "0900000004", "agent": "ext-201",
                  "started_at": "2026-12-14T11:00:00+07:00", "answered_at": "2026-12-14T11:00:20+07:00",
                  "ended_at": "2026-12-14T11:03:00+07:00",
                  "recording_url": "https://rec.example.vn/g-1.mp3"}
        gurl = f"{API}/webhooks/calls/generic/{generic.webhook_key}"

        def post(body):
            raw = json.dumps(body).encode()
            sig = "sha256=" + hmac.new(b"sign-secret", raw, hashlib.sha256).hexdigest()
            return client.post(gurl, content=raw, headers={"X-Signature": sig})

        assert post(record).status_code == 200
        assert post({**record, "call_id": "g-2", "started_at": "2026-12-14T11:00:00"}).status_code == 422
        assert post({**record, "direction": "sideways"}).status_code == 422
        call = w.session.execute(select(Call).where(Call.provider_call_id == "g-1")).scalar_one()
        assert (call.talk_seconds, call.outcome, call.employee_id) == (160, "answered", w.employees["Tuấn"].id)

        calls.process_due(w.session, fetch=lambda acc, u: MP3, transcriber=None)
        owner = auth(login(client, "owner@spa.test"))
        res = client.get(f"{API}/calls/{call.id}/recording", headers=owner)
        assert res.status_code == 200 and res.content == MP3 and res.headers["content-type"] == "audio/mpeg"
        listed = client.get(f"{API}/calls", headers=owner,
                            params={"branch_id": w.branch_id, "start_day": DAY, "end_day": DAY}).json()
        assert {r["id"] for r in listed} >= {call.id} and listed[0]["status_note"] == "Chờ cấu hình chuyển giọng nói"
        accounts = client.get(f"{API}/call-accounts", headers=owner).json()
        assert accounts[0]["webhook_path"].endswith(stringee.webhook_key) and "signing_secret" not in accounts[0]
        assert client.get(f"{API}/calls/setup-status", headers=owner).json() == {"stt_provider": None,
                                                                                 "ai_configured": False}


def test_review_schema_is_strict_enough():
    schema = CallReview.model_json_schema()
    assert set(schema["required"]) >= {"criteria", "call_result", "summary"}


def test_summary_is_corrected_by_hand_and_says_by_whom(world):
    from spa.models import Call, CallAccount

    w = world
    account = CallAccount(organization_id=w.org_id, branch_id=w.branch_id, provider="generic", display_name="TĐ", webhook_key="k" * 40)
    w.session.add(account)
    w.session.flush()
    call = Call(organization_id=w.org_id, branch_id=w.branch_id, account_id=account.id, provider_call_id="s1",
                score_json='{"summary": "Khách hỏi giá"}', score_status="done")
    w.session.add(call)
    w.session.commit()
    before = calls.get_call(w.session, w.owner, call.id)
    assert (before["summary"], before["summary_source"]) == ("Khách hỏi giá", "ai")
    after = calls.save_summary(w.session, w.owner, call.id, "Khách hỏi giá niềng răng")
    assert (after["summary"], after["summary_source"], after["summary_by"]) == ("Khách hỏi giá niềng răng", "edited", "Chủ spa")


def test_summary_without_a_model_only_quotes_and_marks_doubt(world):
    """TC-005-05: typed transcript -> summary; nothing that was not said, doubtful parts marked, staff may correct."""
    from spa.models import Call, CallAccount
    from spa.services import call_notes

    w = world
    account = CallAccount(organization_id=w.org_id, branch_id=w.branch_id, provider="generic", display_name="TĐ", webhook_key="q" * 40)
    w.session.add(account)
    w.session.flush()
    call = Call(organization_id=w.org_id, branch_id=w.branch_id, account_id=account.id, provider_call_id="t1")
    w.session.add(call)
    w.session.commit()
    text = ("Dạ em chào chị, cuộc gọi được ghi âm ạ. Chị muốn hỏi chăm sóc da cho da khô. Dạ chăm sóc da bên em 500.000đ một buổi. "
            "Hình như bạn chị làm có 350.000đ thôi. Vậy em hẹn chị 3 giờ chiều mai nhé. Ừ chị đồng ý, số chị 0912 345 678.")
    out = calls.set_transcript(w.session, w.owner, call.id, text)
    assert out["summary_source"] == "quotes"
    quoted = __import__("re").findall(r"“(.+?)”", out["summary"])
    assert quoted and all(q in text for q in quoted)
    assert "Khách cần: “Chị muốn hỏi chăm sóc da cho da khô.”" in out["summary"]
    assert "0912345678" in out["summary"] and "350.000đ" in out["summary"].split("Cần kiểm tra lại:")[1]
    assert "băn khoăn" in out["summary"].split("Không nghe thấy:")[1]
    assert calls.save_summary(w.session, w.owner, call.id, "Đã sửa")["summary_source"] == "manual"
    assert call_notes.summarize("", set()) == ""
