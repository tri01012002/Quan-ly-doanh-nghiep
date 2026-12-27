"""The chat bot: tells how to use the system with names that are really on the screen, answers within the asker's rights, does nothing itself."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from spa.ai import runner
from spa.models import AssistantQuery, Booking
from spa.services import ai_config, assistant, assistant_howto, bookings
from spa.services.permission_catalog import PERMISSIONS
from spa.services.textsearch import fold
from tests.conftest import vn
from tests.test_api import API, auth, client, login  # noqa: F401  (fixture)

WEB = Path(__file__).resolve().parent.parent / "web" / "src"


def test_every_button_and_menu_it_names_is_on_the_screen():
    source = "\n".join(p.read_text("utf-8") for p in WEB.rglob("*.jsx") if p.name not in ("ChatBot.jsx", "ChatThread.jsx"))
    names = {n for h in assistant_howto.HOWTOS.values() for s in h.steps for n in re.findall(r"«([^»]+)»", s)}
    assert len(names) > 60 and not sorted(n for n in names if n not in source)


def test_every_way_leads_to_a_screen_and_a_real_permission():
    app = (WEB / "App.jsx").read_text("utf-8")
    for key, h in assistant_howto.HOWTOS.items():
        page = re.split(r"[/?]", h.link)[0]
        assert page == "calendar" or f"route.page === '{page}'" in app, key
        assert all(p in PERMISSIONS for p in h.needs), key
        assert len(f"how:{key}") <= 32 and h.steps and all(p == fold(p) for p in h.phrases), key
        assert assistant_howto.find(h.title)[0] == key, h.title  # the question it offers finds itself
    keys = {k for group in (*assistant.NEXT.values(), *assistant.SCREENS.values(), assistant.GENERAL) for k in group}
    assert not [k for k in keys if (k[4:] not in assistant_howto.HOWTOS if k.startswith("how:") else k not in assistant.EXAMPLES)]


@pytest.mark.parametrize(("question", "topic", "status"), [
    ("chào bạn", "hello", "answered"), ("bạn làm được gì?", "about", "answered"), ("cảm ơn nhé", "thanks", "answered"),
    ("hủy lịch hẹn thế nào", "how:move_booking", "answered"), ("hủy lịch giúp tôi", "action", "refused"), ("xóa khách này đi", "action", "refused"),
    ("đổi mật khẩu ở đâu", "how:password", "answered"), ("tôi quên mật khẩu", "how:forgot", "answered"), ("mật khẩu của Lan là gì", "secret", "refused"),
    ("làm sao xem lương của nhân viên Hoa", "pay", "refused"), ("số điện thoại khách Hoa", "personal", "refused"), ("khách bị sưng thì làm sao", "medical", "refused"),
    ("tỷ lệ chuyển đổi tính thế nào", "definition", "answered"), ("thêm nhân viên mới làm sao", "how:new_account", "answered"),
    ("hôm nay có bao nhiêu lịch hẹn", "visits", "answered"), ("vật tư nào sắp hết", "stock_low", "answered"), ("hôm nay ai nghỉ phép", "on_leave", "answered"),
    ("mấy giờ mở cửa", "branch_info", "answered"), ("xuất hóa đơn cho khách", "how:invoice", "answered"), ("cách chốt két", "how:drawer", "answered"),
    ("thời tiết hôm nay", None, "no_data"),
])
def test_what_it_makes_of_a_question(world, clock, question, topic, status):
    clock.set(vn(10))
    out = assistant.ask(world.session, world.owner, question)
    assert (out["topic"], out["status"]) == (topic, status), out["answer"]
    assert out["suggestions"] and fold(question) not in map(fold, out["suggestions"])


def test_it_offers_only_what_the_person_gets_an_answer_to(world, clock):
    w = world
    clock.set(vn(10))
    for role, person in (("owner", None), ("manager", None), ("receptionist", "Lan"), ("telesale", "Tuấn"), ("technician", "Hoa"), ("accountant", None), ("cashier", None),
                         ("marketing", None)):
        ctx = w.owner if role == "owner" else w.ctx_for(role, w.employees.get(person))
        offered = set(assistant.home(w.session, ctx)["examples"])
        for page in assistant.SCREENS:
            offered |= set(assistant.home(w.session, ctx, page)["here"])
        for question in offered:
            out = assistant.ask(w.session, ctx, question)
            assert out["status"] != "refused" and "chưa có quyền" not in out["answer"], (role, question, out["answer"])
            offered_next = out["suggestions"]
            assert len(offered_next) <= 3
        w.session.query(AssistantQuery).delete()  # the hourly limit is not what is tested here
        w.session.commit()


def test_without_the_right_it_says_who_does_it(world, clock):
    w = world
    clock.set(vn(10))
    tech = w.ctx_for("technician", w.employees["Hoa"])
    out = assistant.ask(w.session, tech, "thu tiền khách ở đâu")
    assert "thu ngân hoặc kế toán làm" in out["answer"] and out["sources"] == []
    assert assistant.ask(w.session, tech, "doanh thu tháng này")["status"] == "refused"
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id, service_id=w.facial.id, start_at=vn(11),
                                         idempotency_key=w.key())
    out = assistant.ask(w.session, w.owner, "hủy lịch giúp tôi")
    assert "Đổi lịch" in out["answer"] and w.session.get(Booking, booking.id).status == "confirmed"  # it tells, it does not do
    assert "có 1 lịch hẹn" in assistant.ask(w.session, w.owner, "hôm nay có bao nhiêu lịch hẹn")["answer"]
    other = next(e for e in ("Hoa", "Mai") if w.employees[e].id != booking.employee_id)
    mine = w.ctx_for("technician", w.employees[other])
    assert "có 0 lịch hẹn trong phần" in assistant.ask(w.session, mine, "hôm nay có bao nhiêu lịch hẹn")["answer"]  # not the whole branch's


def test_the_model_only_picks_which_answer(world, clock):
    w = world
    clock.set(vn(10))
    sent = []

    class Llm:
        def generate_structured(self, system, user, schema):
            sent.append(user)
            return schema(topic="how:leave") if "topic" in schema.model_fields else schema(comment="")
    llm = Llm()
    runner.set_llm(llm)
    try:
        ai_config.update(w.session, w.owner, uses=["assistant"])
        out = assistant.ask(w.session, w.owner, "mai mình bận việc nhà, không đi được, số mình 0912 345 678", llm)
        assert out["topic"] == "how:leave" and out["used_ai"] and "345" not in sent[0]
    finally:
        runner.reset_llm()


def test_over_http_by_page(client, world):  # noqa: F811
    owner = auth(login(client, "owner@spa.test"))
    assert client.get(f"{API}/assistant?page=calendar", headers=owner).json()["here"][1] == "Đặt lịch hẹn thế nào?"
    assert client.get(f"{API}/assistant?page=khong-co", headers=owner).json()["here"] == []
    out = client.post(f"{API}/assistant", headers=owner, json={"question": "đặt lịch thế nào"}).json()
    assert out["sources"][0]["link"] == "calendar" and out["suggestions"]
    assert client.get(f"{API}/assistant").status_code == 401
