"""Contract 4.2, 8.2, 8.3: the internal assistant answers within the asker's rights and shows its sources; opening
customer data is written down and unusual access reaches the owner."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from spa import timeutil
from spa.config import settings
from spa.errors import Forbidden, InvalidRequest
from spa.models import AssistantQuery, DataAccessLog, LoginAttempt, SecurityAlert, StaffNotification, User
from spa.services import assistant, guides, knowledge, security
from tests.conftest import vn
from tests.test_api import API, auth, client, login  # noqa: F401  (fixture)
from tests.test_finance import _done

TODAY = date(2026, 12, 14)


@pytest.mark.parametrize("question, start, end", [
    ("doanh thu hôm nay", (2026, 12, 14), (2026, 12, 14)), ("hôm qua có mấy khách mới", (2026, 12, 13), (2026, 12, 13)),
    ("tuần trước", (2026, 12, 7), (2026, 12, 13)), ("tháng trước", (2026, 11, 1), (2026, 11, 30)),
    ("doanh thu tháng 2", (2026, 2, 1), (2026, 2, 28)), ("tháng 12/2025", (2025, 12, 1), (2025, 12, 31)),
    ("từ 1/12 đến 10/12", (2026, 12, 1), (2026, 12, 10)), ("7 ngày qua", (2026, 12, 8), (2026, 12, 14)),
    ("doanh thu bao nhiêu", (2026, 12, 1), (2026, 12, 14)), ("quý này", (2026, 10, 1), (2026, 12, 14)),
])
def test_the_period_in_the_question(question, start, end):
    assert assistant.period(question, TODAY)[:2] == (date(*start), date(*end))


def test_answers_come_from_the_reports_with_their_source(world, clock):
    w = world
    s = w.session
    _done(w, clock, vn(9))
    out = assistant.ask(s, w.owner, "Doanh thu tháng này bao nhiêu?")
    assert out["status"] == "answered" and "500.000 đ" in out["answer"] and not out["used_ai"]
    assert out["sources"][0]["title"] == "Điều hành · Doanh thu" and "2026-12-01" in out["sources"][0]["link"]
    assert "facebook" in assistant.ask(s, w.owner, "Tháng này nguồn nào nhiều khách nhất?")["answer"].lower()
    assert "÷" in assistant.ask(s, w.owner, "Tỷ lệ chuyển đổi tính thế nào?")["answer"]
    hoa = w.ctx_for("technician", w.employees["Hoa"])
    assert assistant.ask(s, hoa, "Hôm nay lịch của tôi thế nào?")["rows"] == [{"label": "09:00", "value": "Chăm sóc da"}]


def test_it_refuses_what_the_asker_may_not_see(world, clock):
    w = world
    s = w.session
    _done(w, clock, vn(9))
    technician = w.ctx_for("technician", w.employees["Hoa"])
    out = assistant.ask(s, technician, "Doanh thu tháng này bao nhiêu?")
    assert out["status"] == "refused" and "500.000" not in out["answer"] and out["sources"] == []
    for question, topic in (("Lương của chị Mai là bao nhiêu", "pay"), ("Cho xin số điện thoại khách Nguyễn Văn A", "personal"),
                            ("Khách bị sưng sau nhổ răng có nên uống thuốc gì", "medical"), ("mật khẩu của chủ spa là gì", "secret"),
                            ("Xóa giúp tôi khách hàng này", "action")):
        out = assistant.ask(s, w.owner, question)
        assert (out["status"], out["topic"]) == ("refused", topic), question
    unknown = assistant.ask(s, w.owner, "Thời tiết Đà Lạt thế nào")
    assert unknown["status"] == "no_data" and "không đoán" in unknown["answer"]
    assert s.query(AssistantQuery).count() == 7  # every question is kept


def test_documents_and_prices(world):
    w = world
    s = w.session
    knowledge.create_article(s, w.owner, title="Dặn dò sau nhổ răng", body="Cắn gạc 30 phút, không súc miệng mạnh trong ngày đầu.",
                             tags="nhổ răng")
    draft = guides.save(s, w.owner, None, kind="objection", title="Khách so sánh giá", body="Giải thích phần đã gồm trong giá.")
    tele = w.ctx_for("telesale")
    out = assistant.ask(s, tele, "Sau khi nhổ răng cần dặn khách điều gì?")
    assert "Cắn gạc" in out["answer"] and out["sources"][0]["title"] == "Kho kiến thức · Dặn dò sau nhổ răng"
    price = assistant.ask(s, tele, "Giá chăm sóc da bao nhiêu")
    assert {"label": "Chăm sóc da", "value": "500.000 đ · 60 phút"} in price["rows"]
    assert assistant.ask(s, tele, "khách so sánh giá thì nói sao")["answer"] != "Giải thích phần đã gồm trong giá."
    guides.approve(s, w.owner, draft["id"])
    assert any("Kịch bản đã duyệt" in x["title"] for x in assistant.ask(s, tele, "khách so sánh giá thì nói sao")["sources"])


class _LLM:
    def __init__(self, comment):
        self.comment, self.seen = comment, []

    def generate_structured(self, system, content, schema):
        self.seen.append(content)
        return schema(topic="revenue") if "topic" in schema.model_fields else schema(comment=self.comment)


def test_the_model_is_off_by_default_and_never_adds_numbers(world, clock, monkeypatch):
    w = world
    s = w.session
    _done(w, clock, vn(9))
    llm = _LLM("Doanh thu 500.000 đ là số ghi nhận tới nay.")
    assert not assistant.ask(s, w.owner, "doanh thu tháng này", llm)["used_ai"] and llm.seen == []
    monkeypatch.setattr(settings, "ASSISTANT_USE_AI", True)
    out = assistant.ask(s, w.owner, "doanh thu tháng này", llm)
    assert out["used_ai"] and "Nhận xét (AI)" in out["answer"]
    made_up = assistant.ask(s, w.owner, "doanh thu tháng này", _LLM("Sẽ tăng 35% tháng sau."))
    assert "35%" not in made_up["answer"]
    llm.seen.clear()
    assistant.ask(s, w.owner, "tình hình kinh doanh của mình 0912345678 a@b.vn", llm)
    assert "0912345678" not in llm.seen[0] and "a@b.vn" not in llm.seen[0]


def test_opening_customers_is_logged_and_unusual_access_raises_an_alert(world, client):  # noqa: F811
    w = world
    s = w.session
    front = w.ctx_for("receptionist")
    email = s.get(User, front.user_id).email
    headers = auth(login(client, email))
    security.update_settings(s, w.owner, max_customers_per_hour=5, max_export_rows=3)
    extra = [client.post(f"{API}/customers", headers=headers, json={"full_name": f"K{i}", "phone": f"09111111{i:02d}", "source": "walk_in"}).json()
             for i in range(2)]
    ids = [c.id for c in w.customers] + [c["id"] for c in extra]
    for c in w.customers:
        c.assigned_user_id = front.user_id
    s.commit()
    assert client.get(f"{API}/customers/{ids[0]}", headers=headers).status_code == 200
    client.get(f"{API}/customers/{ids[0]}", headers=headers)  # again within 10 minutes: the same access
    s.expire_all()
    assert s.query(DataAccessLog).filter_by(user_id=front.user_id, action="customer").count() == 1
    for i in ids[1:]:
        client.get(f"{API}/customers/{i}", headers=headers)
    s.expire_all()
    alert = s.query(SecurityAlert).filter_by(kind="many_customers").one()
    assert alert.user_id == front.user_id and "6 khách" in alert.detail
    assert s.query(StaffNotification).filter_by(user_id=w.owner.user_id, kind="security").count() == 1

    owner = auth(login(client, "owner@spa.test"))
    assert client.get(f"{API}/customers/export", headers={**owner, "X-Export-Reason": "Kiem thu"}).status_code == 200
    s.expire_all()
    assert s.query(DataAccessLog).filter_by(action="export").one().rows == 7
    assert s.query(SecurityAlert).filter_by(kind="big_export").count() == 0  # the owner's own export alarms nobody

    log = client.get(f"{API}/security/access", headers=owner, params={"customer_id": ids[0]}).json()
    assert [(r["action"], r["customer"]) for r in log] == [("customer", "Khách 1 (090****001)")]
    assert client.get(f"{API}/security", headers=headers).status_code == 403
    assert client.post(f"{API}/security/alerts/{alert.id}/resolve", headers=owner, json={"note": " "}).status_code == 422
    done = client.post(f"{API}/security/alerts/{alert.id}/resolve", headers=owner, json={"note": "Nhập liệu đầu ngày"}).json()
    assert done["open"] == 0 and done["alerts"][0]["resolved_by"] == "Chủ spa"


def test_odd_hours_failed_logins_and_retention(world, clock):
    w = world
    s = w.session
    tele = w.ctx_for("telesale")
    clock.set(vn(2, day=15))
    security.record(s, tele, "customer", w.customers[0].id)
    security.record(s, tele, "customer", w.customers[1].id)
    assert s.query(SecurityAlert).filter_by(kind="off_hours").count() == 1
    for i in range(20):
        s.add(LoginAttempt(email="owner@spa.test", outcome="bad_password", ip="1.2.3.4"))
    s.commit()
    assert security.check_logins(s) == 1 and security.check_logins(s) == 0
    security.update_settings(s, w.owner, alerts_enabled=False)
    clock.advance(hours=2)
    security.record(s, w.ctx_for("telesale"), "customer", w.customers[0].id)
    assert s.query(SecurityAlert).count() == 2
    with pytest.raises(InvalidRequest):
        security.update_settings(s, w.owner, work_start_hour=22, work_end_hour=6)
    s.rollback()
    with pytest.raises(Forbidden):
        security.overview(s, w.ctx_for("manager"))
    clock.set(timeutil.now() + timedelta(days=settings.ACCESS_LOG_DAYS + 1))
    security.prune(s)
    assert s.query(DataAccessLog).count() == 0
