"""AI helpers for staff: they respect each person's rights, never act by themselves, and keep to the rules on calls."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import date, timedelta

import httpx
import pytest

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, DomainError, Forbidden, InvalidRequest
from spa.models import (AiCall, AiCampaign, AiSettings, AssistantQuery, CareTask, ConfigChange, Customer, CustomerActivity, Payment, StaffNotification)
from spa.ai import runner
from spa.services import (ai_accounting, ai_calls, ai_config, ai_owner, ai_sales, assistant, bookings, calls, customers, expenses, finance,
                          permissions)
from tests.conftest import vn
from tests.test_api import API, auth, client, login  # noqa: F401  (fixture)

KEY = "sk-ant-api03-" + "x" * 40


class FakeLlm:
    """Answers each schema with what the test wants and remembers what it was sent."""

    model = "fake"

    def __init__(self, **answers):
        self.answers, self.sent = answers, []

    def generate(self, system, user):
        self.sent.append(user)
        return "được"

    def generate_structured(self, system, user, schema):
        self.sent.append(user)
        answer = self.answers[next(k for k in self.answers if k in schema.model_fields)]
        return schema(**answer) if isinstance(answer, dict) else schema(**{next(iter(schema.model_fields)): answer})


@pytest.fixture
def llm(request):
    def use(**answers):
        fake = FakeLlm(**answers)
        runner.set_llm(fake)
        return fake
    yield use
    runner.reset_llm()


def switch_on(w, *uses):
    return ai_config.update(w.session, w.owner, uses=list(uses))


# --------------------------------------------------------------------------- settings


def test_only_the_owner_sets_the_key_and_it_never_comes_back(world, client):  # noqa: F811
    w = world
    out = ai_config.update(w.session, w.owner, api_key=KEY, uses=["owner", "sales"])
    assert out["has_key"] and KEY not in json.dumps(out, default=str)
    stored = w.session.connection().exec_driver_sql("SELECT api_key FROM ai_settings").scalar_one()
    assert KEY not in stored  # encrypted at rest
    log = " ".join(c.changes_json for c in w.session.query(ConfigChange).filter_by(entity_type="ai_settings"))
    assert log and KEY not in log
    for role in ("manager", "accountant", "chief_accountant", "telesale"):
        ctx = w.ctx_for(role)
        with pytest.raises(Forbidden):
            ai_config.out(w.session, ctx)
    with pytest.raises(Forbidden):  # nor can it be handed out
        permissions.set_matrix(w.session, w.owner, [{"permission": "ai.settings", "role": "manager", "allowed": True}])
    w.session.rollback()
    with pytest.raises(InvalidRequest):
        ai_config.update(w.session, w.owner, api_key="mat-khau-nao-do")
    owner = auth(login(client, "owner@spa.test"))
    assert KEY not in client.get(f"{API}/ai/settings", headers=owner).text
    assert ai_config.update(w.session, w.owner, api_key="")["has_key"] is False


def test_each_use_is_its_own_switch_and_the_day_has_a_limit(world, llm):
    w = world
    ai_config.update(w.session, w.owner, api_key=KEY)
    assert not [u for u in ai_config.out(w.session, w.owner)["uses"] if u["on"]]  # a key alone sends nothing anywhere
    fake = llm()
    assert ai_config.llm_for(w.session, w.org_id, "sales") is None  # new helpers send nothing until switched on
    switch_on(w, "sales")
    assert ai_config.llm_for(w.session, w.org_id, "sales") is fake
    assert ai_config.llm_for(w.session, w.org_id, "owner") is None and ai_config.llm_for(w.session, w.org_id, "calls") is None
    ai_config.update(w.session, w.owner, daily_limit=2)
    assert ai_config.llm_for(w.session, w.org_id, "sales") is fake  # the second of today
    assert ai_config.llm_for(w.session, w.org_id, "sales") is None
    w.session.get(AiSettings, w.org_id).used_on -= timedelta(days=1)
    assert ai_config.llm_for(w.session, w.org_id, "sales") is fake


# --------------------------------------------------------------------------- telesales


def test_the_queue_is_own_customers_only_and_leaves_out_who_said_stop(world, clock):
    w = world
    clock.set(vn(9))
    tele = w.ctx_for("telesale", w.employees["Tuấn"])
    mine, other, stopped = w.customers[:3]
    mine.assigned_user_id = stopped.assigned_user_id = tele.user_id
    stopped.do_not_contact = True
    w.session.commit()
    rows = ai_sales.queue(w.session, tele)["rows"]
    assert [r["customer_id"] for r in rows] == [mine.id] and rows[0]["why"][0] == "Khách mới, chưa ai liên hệ"
    everyone = {r["customer_id"] for r in ai_sales.queue(w.session, w.owner)["rows"]}
    assert other.id in everyone and stopped.id not in everyone
    with pytest.raises(DomainError):
        ai_sales.brief(w.session, tele, other.id)
    for role in ("technician", "accountant", "cashier"):
        with pytest.raises(Forbidden):
            ai_sales.queue(w.session, w.ctx_for(role))


def test_the_model_gets_no_name_and_cannot_invent_a_price(world, clock, llm):
    w = world
    clock.set(vn(9))
    c = w.customers[0]
    c.full_name, c.interest = "Trần Bí Mật", "Triệt lông, gọi số 0912 345 678"
    w.session.commit()
    switch_on(w, "sales")
    fake = llm(opening={"opening": "Dạ em chào anh/chị [TÊN], em là [TÔI].", "questions": ["a?", "b?", "c?"], "close": "Mời anh/chị ghé ạ."})
    card = ai_sales.brief(w.session, w.owner, c.id, kind="first_contact")
    assert card["used_ai"] and "Trần Bí Mật" in card["opening"] and "[TÊN]" not in card["opening"]
    assert "Bí Mật" not in fake.sent[0] and "345" not in fake.sent[0]
    for bad in ("Hôm nay chỉ còn 199.000đ thôi ạ.", "Bên em cam kết hết hẳn 100%."):
        llm(opening={"opening": bad, "questions": ["a?", "b?", "c?"], "close": "Mời ạ."})
        assert ai_sales.brief(w.session, w.owner, c.id)["used_ai"] is False
    c.do_not_contact = True
    w.session.commit()
    fake = llm(opening={})
    assert ai_sales.brief(w.session, w.owner, c.id)["stop"] and not fake.sent


@pytest.mark.parametrize(("text", "result", "when"), [
    ("Chị bận họp, hẹn gọi lại 3h chiều mai", "reached", (1, 15)), ("không nghe máy", "no_answer", None),
    ("khách bảo đừng gọi nữa", "stop", None), ("nhầm số rồi", "wrong_number", None), ("đã đặt lịch thứ 7", "booked", None),
    ("2 tuần nữa gọi lại", "reached", (14, 9)), ("khách không có nhu cầu", "refused", None),
])
def test_a_note_becomes_a_suggestion(world, clock, text, result, when):
    clock.set(vn(10))
    out = ai_sales.read_note(world.session, world.owner, text)
    assert out["result"] == result
    local = out["next_at"] and out["next_at"].astimezone(timeutil.zone("Asia/Ho_Chi_Minh"))
    assert (local and ((local.date() - timeutil.local_today("Asia/Ho_Chi_Minh")).days, local.hour)) == when
    assert world.session.query(CustomerActivity).count() == 0  # nothing saved


# --------------------------------------------------------------------------- calls made by the system


@pytest.fixture
def line(world, monkeypatch):
    """A call centre that is fully set up, and a client that records what would have been dialled."""
    w = world
    account = calls.create_account(w.session, w.owner, branch_id=w.branch_id, provider="stringee", display_name="Stringee",
                                   signing_secret="s", api_key_sid="SK1", api_key_secret="bi-mat")
    monkeypatch.setattr(settings, "PUBLIC_BASE_URL", "https://crm.example.vn")
    ai_config.update(w.session, w.owner, call_account_id=account.id, caller_number="02363999999", staff_number="0905111222")
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"r": 0, "call_id": f"c{len(sent)}"})
    return account, httpx.Client(transport=httpx.MockTransport(handler)), sent


def round_of(w, purpose, **more):
    return ai_calls.save(w.session, w.owner, None, branch_id=w.branch_id, name="Đợt thử", purpose=purpose,
                         message=ai_calls.DEFAULT_MESSAGE[purpose], **more)["id"]


def booked(w, clock, customer, hour=10):
    return bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id, service_id=w.facial.id, start_at=vn(hour),
                                   idempotency_key=w.key())[0]


def answer(w, call, key):
    return ai_calls.key_pressed(w.session, call.token, {"dtmf": key, "call_id": call.provider_call_id})


def test_nothing_is_dialled_before_a_manager_starts_a_line_that_works(world, clock):
    w = world
    clock.set(vn(9) - timedelta(days=1))
    booked(w, clock, w.customers[0])
    cid = round_of(w, "confirm_booking")
    assert ai_calls.preview(w.session, w.owner, cid)["people"] == 1
    assert ai_calls.run_due(w.session) == 0 and w.session.query(AiCall).count() == 0  # a draft calls nobody
    with pytest.raises(Conflict) as problem:
        ai_calls.set_status(w.session, w.owner, cid, "running")
    assert problem.value.code == "ai_calls_not_ready" and len(problem.value.details["missing"]) == 3
    tele = w.ctx_for("telesale")
    for action in (lambda: ai_calls.set_status(w.session, tele, cid, "running"), lambda: ai_calls.preview(w.session, tele, cid)):
        with pytest.raises(Forbidden):
            action()


def test_confirming_appointments_by_key(world, clock, line):
    w, (_, http, sent) = world, line
    clock.set(vn(9) - timedelta(days=1))
    people = w.customers[:4]
    people[3].do_not_contact = True
    for c, hour in zip(people, (9, 11, 13, 15), strict=True):
        booked(w, clock, c, hour)
    cid = round_of(w, "confirm_booking")
    ai_calls.set_status(w.session, w.owner, cid, "running")
    assert ai_calls.run_due(w.session, http) == 3
    assert [b["to"][0]["number"] for b in sent] == ["84900000001", "84900000002", "84900000003"]
    said = sent[0]["actions"][0]["text"]
    assert "trợ lý tự động" in said and "phím 9" in said and "9 giờ" in said
    assert "Chăm sóc da" not in json.dumps(sent, ensure_ascii=False)  # whoever picks up learns no treatment
    assert ai_calls.run_due(w.session, http) == 0  # nobody twice
    assert ai_calls.preview(w.session, w.owner, cid)["people"] == 0

    first, second, third = w.session.query(AiCall).filter_by(status="dialing").order_by(AiCall.dialed_at, AiCall.created_at).all()
    assert answer(w, first, "1")[0]["text"].startswith("Cảm ơn")
    answer(w, second, "2")
    task = w.session.query(CareTask).filter_by(customer_id=second.customer_id).one()
    assert task.kind == "confirm_booking" and task.due_at == timeutil.now() + timedelta(minutes=30)
    transfer = answer(w, third, "0")
    assert transfer[-1]["action"] == "connect" and transfer[-1]["to"]["number"] == "84905111222"
    assert len(answer(w, second, "9")) == 1 and w.session.get(Customer, second.customer_id).do_not_contact is False  # a repeated report changes nothing
    assert {a.body.split(": ")[-1] for a in w.session.query(CustomerActivity)} >= {"Xác nhận sẽ đến", "Muốn đổi giờ", "Gặp nhân viên"}
    with pytest.raises(DomainError):
        ai_calls.key_pressed(w.session, "doan-bua", {"dtmf": "9"})


def test_advertising_needs_consent_office_hours_and_a_day_between(world, clock, line):
    w, (_, http, sent) = world, line
    yes, no = w.customers[:2]
    for c in w.customers:
        c.branch_id = w.branch_id
    yes.marketing_consent = True
    w.session.commit()
    clock.set(vn(10))
    with pytest.raises(InvalidRequest):
        round_of(w, "new_lead", end_hour=20)
    cid = round_of(w, "new_lead", daily=True)
    ai_calls.set_status(w.session, w.owner, cid, "running")
    clock.set(vn(18))
    assert ai_calls.run_due(w.session, http) == 0
    clock.set(vn(10))
    assert ai_calls.run_due(w.session, http) == 1 and sent[0]["to"][0]["number"] == "84900000001"
    assert w.session.query(AiCall).filter_by(customer_id=no.id).one().reason == "Chưa đồng ý nhận cuộc gọi quảng cáo"
    call = w.session.query(AiCall).filter_by(customer_id=yes.id).one()
    clock.set(vn(10) + timedelta(minutes=20))  # no word from the call centre: not answered
    assert ai_calls.run_due(w.session, http) == 0
    assert call.status == "queued" and call.next_try_at >= vn(10) + timedelta(hours=24)
    again = round_of(w, "new_lead")
    assert {s["reason"] for s in ai_calls.preview(w.session, w.owner, again)["skipped"]} >= {"Đã gọi trong 24 giờ qua"}
    clock.set(vn(11) + timedelta(days=1))
    assert ai_calls.run_due(w.session, http) == 1
    answer(w, call, "9")
    assert yes.do_not_contact and not yes.marketing_consent
    assert not w.session.query(CareTask).filter_by(customer_id=yes.id).count()


def test_the_call_record_tells_no_answer_from_no_key(world, clock, line):
    w, (account, http, _) = world, line
    clock.set(vn(9) - timedelta(days=1))
    for c, hour in zip(w.customers[:2], (9, 11), strict=True):
        booked(w, clock, c, hour)
    cid = round_of(w, "confirm_booking", max_attempts=1)
    ai_calls.set_status(w.session, w.owner, cid, "running")
    ai_calls.run_due(w.session, http)

    def ended(call_id, to, talk):
        calls.handle_stringee(w.session, account, {
            "call_status": "ended", "call_id": call_id, "timestamp_ms": int(timeutil.now().timestamp() * 1000), "duration": 20, "answerDuration": talk,
            "from": {"type": "external", "number": "842363999999"}, "to": {"type": "external", "number": to}, "endCallCause": "", "callCreatedReason": "x"})
    ended("c1", "84900000001", 12)
    ended("c2", "84900000002", 0)
    assert {(c.status, c.result) for c in w.session.query(AiCall)} == {("answered", "no_key"), ("no_answer", None)}
    ai_calls.run_due(w.session, http)
    assert w.session.get(AiCampaign, cid).status == "done"


@pytest.mark.parametrize(("message", "code"), [
    ("Giảm 50% hôm nay. Bấm phím 1 để đặt, bấm phím 2 để thôi.", "ai_call_claims"), ("Bấm phím 1 để đặt lịch với chúng tôi nhé.", "ai_call_keys"),
    ("Chào {so_dien_thoai}. Bấm phím 1 để đặt, phím 2 để thôi.", "ai_call_field"), ("phím 1 phím 2", "ai_call_message")])
def test_what_an_automatic_call_may_not_say(world, message, code):
    with pytest.raises(InvalidRequest) as problem:
        ai_calls.rehearse(world.session, world.owner, purpose="recall", message=message, branch_id=world.branch_id)
    assert problem.value.code == code


# --------------------------------------------------------------------------- accounting


def pay(w, customer, amount, method="bank_transfer"):
    return finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id, amount_vnd=amount, method=method)


def spend(w, text, amount, **more):
    return expenses.record_expense(w.session, w.owner, branch_id=w.branch_id, category=more.pop("category", "other"), description=text, amount_vnd=amount,
                                   method=more.pop("method", "bank_transfer"), **more)


def test_the_review_finds_what_it_should(world, clock):
    w = world
    clock.set(vn(10))
    pay(w, w.customers[0], 700_000)
    clock.set(vn(10) + timedelta(minutes=5))
    pay(w, w.customers[0], 700_000)
    spend(w, "Tiền điện tháng này", 3_000_000)
    spend(w, "Tiền điện tháng này", 3_000_000)
    spend(w, "Sửa máy lạnh", 6_000_000, method="cash", vat_vnd=500_000, category="maintenance", reference="HD 12")
    clock.set(vn(10) + timedelta(days=3))
    month = f"{vn(10):%Y-%m}"
    found = {f["key"]: f for f in ai_accounting.checks(w.session, w.owner, month)}
    assert {"double_receipt", "unconfirmed", "double_expense", "no_reference", "vat_cash", "category"} <= set(found)
    assert found["double_receipt"]["amount_vnd"] == 700_000 and found["unconfirmed"]["count"] == 2 and found["vat_cash"]["amount_vnd"] == 500_000
    assert "Điện, nước, mạng" in found["category"]["rows"][0]["value"]
    for role in ("telesale", "receptionist", "manager", "technician"):
        with pytest.raises(Forbidden):
            ai_accounting.review(w.session, w.ctx_for(role))


def test_the_comment_on_the_books_carries_no_names_and_no_new_number(world, clock, llm):
    w = world
    clock.set(vn(10))
    w.customers[0].full_name = "Lê Kín Tiếng"
    pay(w, w.customers[0], 700_000)
    clock.set(vn(10) + timedelta(days=3))
    switch_on(w, "accounting")
    fake = llm(comment="Xử lý khoản 700.000 đ trước.")
    out = ai_accounting.review(w.session, w.owner, f"{vn(10):%Y-%m}")
    assert out["comment"] == "Xử lý khoản 700.000 đ trước." and "Kín Tiếng" not in fake.sent[0]
    llm(comment="Đang thất thoát 9.999.999 đ.")
    assert ai_accounting.review(w.session, w.owner, f"{vn(10):%Y-%m}")["comment"] is None


def xlsx(rows):
    def cell(ref, v):
        return f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>' if isinstance(v, str) else f'<c r="{ref}"><v>{v}</v></c>'
    body = "".join(f'<row r="{i}">' + "".join(cell(f"{'ABCDE'[j]}{i}", v) for j, v in enumerate(r)) + "</row>" for i, r in enumerate(rows, 1))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>')
    return out.getvalue()


def test_a_statement_is_matched_and_only_a_person_confirms(world, clock):
    w = world
    clock.set(vn(10))
    for c, name in zip(w.customers, ("Trần Thị Hồng", "Lê Văn Nam", "Phạm An", "Đỗ Bình", "Vũ Cúc"), strict=True):
        c.full_name = name
    w.session.commit()
    a, b, twin1, twin2, lost = (pay(w, c, n) for c, n in zip(w.customers, (500_000, 800_000, 300_000, 300_000, 950_000), strict=True))
    clock.set(vn(10) + timedelta(days=3))
    day = f"{vn(10):%d/%m/%Y}"
    rows = [["Ngân hàng ABC", "", "", ""], ["Ngày giao dịch", "Diễn giải", "Ghi nợ", "Ghi có"],
            [day, "TRAN THI HONG chuyen tien", "", "500.000"], [day, f"ck {b.receipt_no}", "", "800,000.00"], [day, "chuyen khoan", "", 300000],
            [day, "PHI DICH VU", "11.000", ""], [f"{vn(10) + timedelta(days=2):%d/%m/%Y}", "nguoi la", "", "123.000"]]
    text = "\n".join(";".join(str(c) for c in r) for r in rows).encode("utf-8-sig")
    for content in (xlsx(rows), text):
        out = ai_accounting.match_statement(w.session, w.owner, content, "")
        assert out["counts"] == {"sure": 2, "likely": 0, "choose": 1, "unknown": 1}
        assert {r["matches"][0]["payment_id"] for r in out["rows"] if r["state"] == "sure"} == {a.id, b.id}
        assert {m["payment_id"] for m in next(r for r in out["rows"] if r["state"] == "choose")["matches"]} == {twin1.id, twin2.id}
        assert lost.id in {m["payment_id"] for m in out["missing"]}
    assert not w.session.query(Payment).filter(Payment.confirmed_at.is_not(None)).count()
    assert ai_accounting.confirm_matches(w.session, w.owner, [a.id, a.id, b.id]) == {"confirmed": 2}
    with pytest.raises(Forbidden):
        ai_accounting.confirm_matches(w.session, w.ctx_for("telesale"), [lost.id])
    for bad in (b"PK\x03\x04hong", b"chi co chu", b""):
        with pytest.raises(InvalidRequest):
            ai_accounting.match_statement(w.session, w.owner, bad, "")


BILL = """<?xml version="1.0" encoding="UTF-8"?><HDon><DLHDon><TTChung><KHMSHDon>1</KHMSHDon><KHHDon>C26TAA</KHHDon><SHDon>123</SHDon><NLap>2026-01-05</NLap></TTChung>
<NDHDon><NBan><Ten>Công ty Điện lực</Ten><MST>0400101394</MST></NBan><NMua><MST>{buyer}</MST></NMua><DSHHDVu><HHDVu><THHDVu>Tiền điện kỳ 12</THHDVu><ThTien>1000000</ThTien></HHDVu></DSHHDVu>
<TToan><TgTCThue>1000000</TgTCThue><TgTThue>80000</TgTThue><TgTTTBSo>{total}</TgTTTBSo></TToan></NDHDon></DLHDon></HDon>"""


def test_a_supplier_invoice_fills_the_expense_and_is_checked(world, clock):
    w = world
    clock.set(vn(10))
    supplier = expenses.create_supplier(w.session, w.owner, name="Điện lực", kind="other", tax_code="0400101394")
    good = ai_accounting.read_einvoice(w.session, w.owner, BILL.format(buyer="0401234567", total=1080000).encode())
    assert (good["total_vnd"], good["vat_vnd"], good["category"], good["supplier_id"], good["reference"]) == (1_080_000, 80_000, "utilities", supplier.id, "1C26TAA 123")
    spend(w, "Tiền điện", 1_080_000, category="utilities", supplier_id=supplier.id, reference="1C26TAA 0000123")
    bad = ai_accounting.read_einvoice(w.session, w.owner, BILL.format(buyer="", total=1999999).encode())
    assert len(bad["problems"]) == 3  # no buyer tax code, does not add up, already recorded
    bomb = b'<!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><HDon><DLHDon>&b;</DLHDon></HDon>'
    for junk in (bomb, b"%PDF-1.7", b"<a/>", BILL.format(buyer="1", total=5).encode("utf-16")):
        with pytest.raises(InvalidRequest):
            ai_accounting.read_einvoice(w.session, w.owner, junk)


# --------------------------------------------------------------------------- the owner's brief


def test_the_forecast_can_be_checked_by_hand():
    today = date(2026, 6, 15)  # a Monday
    daily = {today - timedelta(days=n): (0 if (today - timedelta(days=n)).weekday() == 6 else 1_000_000) for n in range(1, 57)}
    f = ai_owner.forecast(daily, today)
    # 1-14 June: 12 working days; 15-30 June: 14 more. No spread, so no margin.
    assert (f["so_far_vnd"], f["expected_vnd"], f["low_vnd"], f["high_vnd"], f["days_left"]) == (12_000_000, 26_000_000, 26_000_000, 26_000_000, 15)
    assert ai_owner.forecast({today - timedelta(days=3): 5}, today) is None


def test_the_brief_and_handing_out_work(world, clock, llm):
    w = world
    clock.set(vn(10))
    w.customers[0].full_name = "Người Bí Ẩn"
    w.session.commit()
    switch_on(w, "owner")
    fake = llm(comment="Có 5 khách mới, nên gọi ngay.")
    out = ai_owner.brief(w.session, w.owner)
    waiting = next(f for f in out["watch"] if "chưa ai liên hệ" in f["title"])
    assert waiting["severity"] == "high" and out["forecast"] is None and out["comment"]
    assert "Bí Ẩn" not in fake.sent[0]
    tele, reception = w.ctx_for("telesale"), w.ctx_for("receptionist")
    for ctx in (tele, reception, w.ctx_for("accountant")):
        with pytest.raises(Forbidden):
            ai_owner.brief(w.session, ctx)
    due = timeutil.local_today("Asia/Ho_Chi_Minh")
    task = ai_owner.assign(w.session, w.owner, title="Gọi khách mới", assigned_user_id=tele.user_id, due_on=due, link="care")
    assert w.session.query(StaffNotification).filter_by(user_id=tele.user_id, kind="approval").count() == 1
    assert [t["id"] for t in ai_owner.tasks(w.session, tele)["mine"]] == [task["id"]]
    assert ai_owner.tasks(w.session, reception)["mine"] == [] == ai_owner.tasks(w.session, reception)["given"]
    with pytest.raises(DomainError):
        ai_owner.finish(w.session, reception, task["id"])
    with pytest.raises(Forbidden):
        ai_owner.assign(w.session, tele, title="Việc", assigned_user_id=reception.user_id, due_on=due)
    with pytest.raises(InvalidRequest):
        ai_owner.assign(w.session, w.owner, title="Bấm vào đây", assigned_user_id=tele.user_id, due_on=due, link="https://xau.example")
    done = ai_owner.finish(w.session, tele, task["id"], "Đã gọi đủ 5 khách")
    assert done["done_note"] and ai_owner.tasks(w.session, w.owner)["given"][0]["done_at"]


def test_asking_on_about_another_month(world, clock):
    w = world
    clock.set(vn(10))
    first = assistant.ask(w.session, w.owner, "Tháng này đã chi bao nhiêu?")
    then = assistant.ask(w.session, w.owner, "còn tháng trước thì sao?")
    assert first["topic"] == then["topic"] == "spending" and first["answer"] != then["answer"]
    assert assistant.ask(w.session, w.ctx_for("telesale"), "sổ sách tháng này có gì bất thường?")["status"] == "refused"
    assert w.session.query(AssistantQuery).count() == 3


def test_every_address_needs_its_permission(client, world):  # noqa: F811
    world.ctx_for("technician")
    tech = auth(login(client, f"user{world._seq}@spa.test"))
    for path in ("/ai/settings", "/ai/sales/queue", "/ai/calls", "/ai/accounting/review", "/ai/brief", "/ai/tasks/people"):
        assert client.get(f"{API}{path}", headers=tech).status_code == 403, path
        assert client.get(f"{API}{path}").status_code == 401, path
    assert client.post(f"{API}/ai/accounting/statement", headers=tech, content=b"a").status_code == 403
    assert client.post(f"{API}/ai/accounting/statement", headers=auth(login(client, "owner@spa.test")), content=b"x" * (5 * 1024 * 1024 + 1)).status_code == 422
    assert client.post(f"{API}/webhooks/ai-calls/khong-co", json={"dtmf": "1"}).status_code == 404
