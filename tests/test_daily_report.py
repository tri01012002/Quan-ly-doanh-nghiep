"""Daily report: the figures, the AI comment's number check, linking Zalo, sending once a day."""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from spa.config import settings
from spa.errors import Conflict, Forbidden
from spa.models import Conversation, DailyReport, OutboundMessage, ReportRecipient
from spa.services import bookings, channels, daily_report, setup, shifts
from spa.services.daily_report import Comment
from spa.tenancy import resolve_context
from tests.conftest import vn

DAY = date(2026, 12, 14)


class FakeLLM:
    def __init__(self, text=None, error=None):
        self.text, self.error, self.prompts = text, error, []

    def generate_structured(self, system, user, schema):
        self.prompts.append(user)
        if self.error:
            raise self.error
        return schema.model_validate({"comment": self.text})


def _book(w, start, customer, employee="Hoa", **kwargs):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id,
                                         customer_id=w.customers[customer].id, service_id=w.facial.id,
                                         start_at=start, employee_id=w.employees[employee].id,
                                         idempotency_key=w.key(), **kwargs)
    return booking


def _day(w, clock):
    """Last Monday one facial; today two done (one at a discount), one no-show, one cancelled, one tomorrow."""
    clock.set(vn(7, day=7))
    shifts.create_shifts(w.session, w.owner, [{"employee_id": w.employees["Hoa"].id, "start_at": vn(9, day=7),
                                               "end_at": vn(17, day=7)}])
    last_week = _book(w, vn(9, day=7), 0)
    clock.set(vn(10, 30, day=7))
    bookings.check_in(w.session, w.owner, last_week.id)
    bookings.complete(w.session, w.owner, last_week.id)

    clock.set(vn(7))
    shifts.create_shifts(w.session, w.owner, [{"employee_id": w.employees["Hoa"].id, "start_at": vn(9, day=15),
                                               "end_at": vn(17, day=15)}])
    done = [_book(w, vn(9), 0), _book(w, vn(11), 1, employee="Mai")]
    missed = _book(w, vn(13), 2)
    cancelled = _book(w, vn(15), 3)
    _book(w, vn(10, day=15), 4)  # tomorrow
    clock.set(vn(16, 30))
    for b, paid in zip(done, (400_000, None)):
        bookings.check_in(w.session, w.owner, b.id)
        bookings.complete(w.session, w.owner, b.id, charged_vnd=paid)
    bookings.mark_no_show(w.session, w.owner, missed.id)
    bookings.cancel(w.session, w.owner, cancelled.id, reason=None)


def test_figures_and_text(world, clock):
    w = world
    _day(w, clock)
    facts = daily_report.build_facts(w.session, w.org_id, DAY)
    b = facts["branches"][0]
    assert (b["revenue_vnd"], b["completed"], b["revenue_same_day_last_week_vnd"]) == (900_000, 2, 500_000)
    assert b["revenue_change_pct"] == 80
    assert (b["no_show"], b["cancelled"], b["new_bookings"], b["tomorrow_bookings"]) == (1, 1, 5, 1)
    assert b["top_performer"] == {"name": "Mai", "revenue_vnd": 500_000}
    assert b["tomorrow_fill_pct"] == 16  # 75 of 480 minutes
    assert "16h–17h" not in b["tomorrow_quiet_hours"] and b["tomorrow_quiet_hours"] == ["11h–17h"]

    text = daily_report.figures_text(facts)
    assert text.startswith("Báo cáo Thứ Hai 14/12/2026 · Spa Test")
    assert "- Doanh thu: 900.000đ từ 2 lịch hoàn thành (cùng ngày tuần trước 500.000đ, +80%)" in text
    assert "- Không đến: 1 · Hủy: 1" in text
    assert "- Ngày mai: 1 lịch, lấp 16% giờ làm; còn trống nhiều 11h–17h" in text

    report = daily_report.make_report(w.session, w.org_id, DAY, None)
    assert report.comment_source == "template" and report.comment_note == "no_ai_configured"
    assert daily_report.make_report(w.session, w.org_id, DAY, FakeLLM("x")).id == report.id  # made once


@pytest.mark.parametrize(("comment", "ok"), [
    ("Doanh thu 900.000đ, tăng 80% so với tuần trước. Ngày mai còn trống 11h–17h, nên đẩy ưu đãi.", True),
    ("Hôm nay có 1 khách không đến, nên gọi lại. Mai mới lấp 16%.", True),
    ("Doanh thu đạt 1,2 triệu, rất tốt.", False),          # amount not in the figures
    ("Doanh thu tăng 35% so với tuần trước.", False),      # percentage not in the figures
    ("Có 7 khách mới hôm nay.", False),                    # count not in the figures
])
def test_ai_comment_must_use_the_days_numbers(world, clock, comment, ok):
    w = world
    _day(w, clock)
    facts = daily_report.build_facts(w.session, w.org_id, DAY)
    llm = FakeLLM(comment)
    text, note = daily_report.ai_comment(llm, facts)
    assert (text is not None) == ok, note
    assert '"revenue_vnd": 900000' in llm.prompts[0]


def test_ai_failure_falls_back_to_figures(world, clock):
    w = world
    text, note = daily_report.ai_comment(FakeLLM(error=RuntimeError("down")), daily_report.build_facts(
        w.session, w.org_id, DAY))
    assert text is None and note == "ai_error: RuntimeError"
    report = daily_report.make_report(w.session, w.org_id, DAY, FakeLLM("Hôm nay chưa có lịch nào hoàn thành."))
    assert report.comment_source == "ai" and report.text.endswith("Nhận xét (trợ lý AI): Hôm nay chưa có lịch nào hoàn thành.")
    assert Comment.model_json_schema()["required"] == ["comment"]


def _oa(w):
    return channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="zalo_oa",
                                   display_name="Zalo OA Spa", external_id="OA-1", access_token="t")


def _sent(w, kind):
    return w.session.execute(select(OutboundMessage).where(OutboundMessage.kind == kind)
                             .order_by(OutboundMessage.created_at)).scalars().all()


def test_link_zalo_and_send_once_at_report_time(world, clock):
    w = world
    with pytest.raises(Conflict) as err:
        daily_report.create_link_code(w.session, w.owner)
    assert err.value.code == "zalo_oa_missing"
    oa = _oa(w)
    code = daily_report.create_link_code(w.session, w.owner)
    assert code["send_text"] == f"BC {code['code']}" and code["oa_name"] == "Zalo OA Spa"

    assert daily_report.handle_zalo_command(w.session, oa, "ZU-owner", "Báo cáo " + code["code"], "m1")
    assert daily_report.handle_zalo_command(w.session, oa, "ZU-owner", f"bc {code['code']}", "m1")  # resent by Zalo
    recipient = w.session.execute(select(ReportRecipient)).scalar_one()
    assert (recipient.external_user_id, recipient.user_id) == ("ZU-owner", w.owner.user_id)
    replies = _sent(w, "report_link")
    assert len(replies) == 1 and "Đã liên kết báo cáo hằng ngày cho Chủ spa" in replies[0].payload_json

    # Someone else trying the used code, or a wrong one, gets nothing linked.
    assert daily_report.handle_zalo_command(w.session, oa, "ZU-stranger", f"BC {code['code']}", "m2")
    assert "Mã không đúng" in _sent(w, "report_link")[-1].payload_json
    assert w.session.execute(select(ReportRecipient)).scalars().all() == [recipient]
    # Ordinary messages are left to the inbox.
    assert not daily_report.handle_zalo_command(w.session, oa, "ZU-1", "Cho em hỏi giá chăm sóc da", "m3")

    clock.set(vn(20, 59))
    assert daily_report.run_due(w.session, FakeLLM("Hôm nay chưa có lịch nào hoàn thành.")) == 0
    clock.set(vn(21, 5))
    assert daily_report.run_due(w.session, FakeLLM("Hôm nay chưa có lịch nào hoàn thành.")) == 1
    assert daily_report.run_due(w.session, FakeLLM("x")) == 0
    sent = _sent(w, "daily_report")
    assert len(sent) == 1 and sent[0].recipient == "ZU-owner" and sent[0].channel == "zalo_oa"
    assert json.loads(sent[0].payload_json)["text"].startswith("Báo cáo Thứ Hai 14/12/2026")

    assert daily_report.handle_zalo_command(w.session, oa, "ZU-owner", "Hủy BC", "m4")
    clock.set(vn(21, 5) + timedelta(days=1))
    assert daily_report.run_due(w.session, FakeLLM("x")) == 1
    assert len(_sent(w, "daily_report")) == 1  # made and kept, but nobody to send to

    daily_report.update_settings(w.session, w.owner, enabled=False)
    clock.set(vn(21, 5) + timedelta(days=2))
    assert daily_report.run_due(w.session, FakeLLM("x")) == 0
    history = daily_report.list_reports(w.session, w.owner)
    assert [r["day"] for r in history] == [date(2026, 12, 15), DAY]
    assert history[1]["sends"] == {"pending": 1}


def test_who_may_set_it_up(world, clock):
    w = world
    _oa(w)
    second = setup.create_branch(w.session, w.owner, name="Quận 3", timezone="Asia/Ho_Chi_Minh", address=None,
                                 phone=None)
    user = setup.create_staff_account(w.session, w.owner, email="m3@spa.test", full_name="QL Q3",
                                      password="Spa-test-pass-26", role="manager", branch_id=second.id, employee_id=None)
    branch_manager = resolve_context(w.session, user.id, None)
    with pytest.raises(Forbidden) as err:
        daily_report.create_link_code(w.session, branch_manager)
    assert err.value.code == "report_all_branches_only"
    with pytest.raises(Forbidden):
        daily_report.create_link_code(w.session, w.ctx_for("receptionist"))
    assert daily_report.create_link_code(w.session, w.ctx_for("manager"))["code"]
    with pytest.raises(Conflict) as err:
        daily_report.send_test(w.session, w.owner)
    assert err.value.code == "no_report_recipients"


def test_link_over_the_zalo_webhook_and_settings_over_http(world, clock, monkeypatch):
    from fastapi.testclient import TestClient

    from spa.main import create_app
    from tests.test_api import API, auth, login

    monkeypatch.setattr(settings, "ZALO_APP_ID", "zalo-app")
    monkeypatch.setattr(settings, "ZALO_OA_SECRET_KEY", "zalo-secret")
    w = world
    _oa(w)
    with TestClient(create_app()) as client:
        owner = auth(login(client, "owner@spa.test"))
        res = client.patch(f"{API}/daily-report/settings", headers=owner, json={"time": "25:00"})
        assert res.status_code == 422
        res = client.patch(f"{API}/daily-report/settings", headers=owner, json={"time": "20:30"})
        assert res.json()["time"] == "20:30" and res.json()["can_link"]
        code = client.post(f"{API}/daily-report/link-code", headers=owner).json()["code"]

        body = {"app_id": "zalo-app", "event_name": "user_send_text", "timestamp": "1700000000000",
                "sender": {"id": "ZU-owner"}, "recipient": {"id": "OA-1"},
                "message": {"text": f"BC {code}", "msg_id": "z1"}}
        raw = json.dumps(body).encode()
        mac = hashlib.sha256(("zalo-app" + raw.decode() + "1700000000000" + "zalo-secret").encode()).hexdigest()
        assert client.post(f"{API}/webhooks/zalo", content=raw, headers={"X-ZEvent-Signature": f"mac={mac}"}).status_code == 200
        assert w.session.execute(select(Conversation)).scalars().all() == []  # never reached the inbox

        got = client.get(f"{API}/daily-report/settings", headers=owner).json()
        assert [(r["full_name"], r["is_me"]) for r in got["recipients"]] == [("Chủ spa", True)]
        preview = client.get(f"{API}/daily-report/preview", headers=owner, params={"day": "2026-12-14"}).json()
        assert preview["text"].startswith("Báo cáo Thứ Hai 14/12/2026")
        res = client.post(f"{API}/daily-report/send-test", headers=owner)
        assert res.status_code == 200 and res.json()["queued"] == 1
        assert res.json()["text"].startswith("(Bản gửi thử")
        rid = got["recipients"][0]["id"]
        assert client.delete(f"{API}/daily-report/recipients/{rid}", headers=owner).status_code == 204
    assert w.session.execute(select(DailyReport)).scalars().all() == []  # previews and tests are not kept
