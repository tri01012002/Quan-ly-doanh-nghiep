"""Website form, public page, content approval, tickets, internal assistant, system status, branch deletion, opening
hours, delegated staff management and customer visibility (acceptance sheet, Điều 2 and 4 to 17)."""

from __future__ import annotations

import json
import zipfile
from datetime import date
from io import BytesIO

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from spa import backup, timeutil
from spa.config import settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound, TooManyRequests
from spa.main import create_app
from spa.models import AutomationRun, BackupRun, Conversation, Customer, OutboundMessage, StaffNotification, WebLead
from spa.services import (
    automation, bookings, channels, content, crm, customers, employees, internal_assistant, inventory, knowledge,
    marketing, outbox, permissions, reminders, setup, site, system_status, tickets, web_leads, workspace,
)
from tests.conftest import vn
from tests.test_outbox_reminders import ZNS_CONFIG, FakeChannel, _book


@pytest.fixture(autouse=True)
def _files(tmp_path, monkeypatch):
    web_leads.limiter.reset()
    monkeypatch.setattr(settings, "DRIVE_DIR", str(tmp_path / "drive"))
    yield


def _count(w, model):
    return w.session.execute(select(func.count()).select_from(model)).scalar_one()


# --------------------------------------------------------------------------- website form


FORM = {"full_name": "Trần An", "phone": "0988 777 666", "consent": True, "elapsed_seconds": 20, "interest": "Chăm sóc da",
        "utm_source": "fb", "utm_campaign": "tet-2027"}


def _submit(w, key="form-key-0001", ip="1.1.1.1", **over):
    return web_leads.submit(w.session, w.org_id, ip=ip, submission_key=key, **{**FORM, **over})


def test_form_makes_one_customer_however_often_it_is_sent(world):
    w = world
    before = _count(w, Customer)
    lead = _submit(w)
    assert _submit(w).id == lead.id
    customer = w.session.get(Customer, lead.customer_id)
    assert (customer.phone, customer.source, customer.campaign, customer.interest) == ("0988777666", "facebook", "tet-2027", "Chăm sóc da")
    assert (_count(w, Customer), _count(w, WebLead)) == (before + 1, 1)


def test_form_with_a_known_number_goes_to_that_record(world):
    w = world
    before = _count(w, Customer)
    lead = _submit(w, phone=w.customers[0].phone)
    assert (lead.status, lead.customer_id, _count(w, Customer)) == ("existing", w.customers[0].id, before)


def test_form_problems_come_back_per_field(world):
    w = world
    with pytest.raises(InvalidRequest) as exc:
        _submit(w, full_name="", phone="123", email="x", consent=False)
    assert exc.value.details["fields"] == {"full_name": "required", "phone": "invalid", "email": "invalid", "consent": "required"}
    assert _count(w, WebLead) == 0


@pytest.mark.parametrize("over", [{"website": "x"}, {"elapsed_seconds": 0},
                                  {"message": "http://a.example http://b.example <a href=x>"}])
def test_bots_never_reach_the_customer_list(world, over):
    w = world
    before = _count(w, Customer)
    lead = _submit(w, **over)
    assert lead.status == "spam" and _count(w, Customer) == before
    web_leads.not_spam(w.session, w.owner, lead.id)  # unless a person says it is real
    assert _count(w, Customer) == before + 1


def test_form_is_limited_per_address(world):
    w = world
    for i in range(web_leads.MAX_PER_10_MIN):
        _submit(w, key=f"key-number-{i}", phone=f"09887776{i:02d}")
    with pytest.raises(TooManyRequests):
        _submit(w, key="key-number-x", phone="0988777699")
    assert _submit(w, key="other-address", ip="2.2.2.2", phone="0988777698").status == "accepted"


@pytest.mark.parametrize("raw,country,stored", [
    ("+1 (650) 253-0000", None, "+16502530000"), ("650 253 0000", "US", "+16502530000"), ("010-1234-5678", "KR", "+821012345678"),
    ("0082 10 1234 5678", None, "+821012345678"), ("+84 912 345 678", None, "0912345678"), ("84912345678", "VN", "0912345678")])
def test_phone_numbers_keep_their_country(raw, country, stored):
    assert customers.normalize_phone(raw, country) == stored


def test_public_page_in_each_language_escapes_and_submits(world):
    w = world
    w.facial.name = "Da <script>alert(1)</script>"
    w.session.commit()
    with TestClient(create_app()) as client:
        for lang, title in [("vi", "Đăng ký tư vấn"), ("en", "Request a consultation"), ("ko", "상담 신청")]:
            page = client.get(f"/site/{w.org_id}?lang={lang}")
            assert page.status_code == 200 and title in page.text and "<script>alert" not in page.text
        assert "script-src 'self'" in page.headers["content-security-policy"]
        assert client.get("/site/nobody").status_code == 404
        assert "widget.js" not in page.text
        account = channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="webchat", display_name="Web")
        assert f'data-widget="{account.external_id}"' in client.get(f"/site/{w.org_id}").text
        r = client.post(f"/api/v1/public/leads/{w.org_id}", json={**FORM, "submission_key": "http-key-1", "language": "ko", "country": "KR",
                                                                  "phone": "010-1234-5678"})
        assert (r.status_code, r.json()) == (201, {"received": True})
    c = w.session.execute(select(Customer).where(Customer.phone == "+821012345678")).scalar_one()
    assert (c.country, c.language, c.timezone) == ("KR", "ko", "Asia/Seoul")
    report = marketing.report(w.session, w.owner, "2026-12")
    assert {"key": "KR", "leads": 1, "booked": 0, "came": 0, "declined": 0, "revenue_vnd": 0} in report["countries"]


def test_marketing_cost_per_lead(world):
    w = world
    marketing.save_metric(w.session, w.ctx_for("marketing"), month="2026-12", source="facebook", reach=1000, visits=100, cost_vnd=1_000_000)
    row = marketing.report(w.session, w.owner, "2026-12")["sources"][0]
    assert (row["key"], row["leads"], row["cost_per_lead_vnd"]) == ("facebook", 5, 200_000)
    with pytest.raises(Forbidden):
        marketing.save_metric(w.session, w.ctx_for("receptionist"), month="2026-12", source="facebook", reach=1, visits=1, cost_vnd=1)


# --------------------------------------------------------------------------- customers in other time zones


def test_reminder_names_the_customers_own_time(world):
    w = world
    booking = _book(w, vn(10))
    c = w.customers[0]
    args = (booking, c, w.facial, setup.list_branches(w.session, w.owner)[0])
    assert reminders.booking_fields(*args)["customer_time"] == "10:00 14/12/2026"
    c.timezone = "Asia/Seoul"
    assert reminders.booking_fields(*args)["customer_time"] == "12:00 14/12/2026 (Seoul)"
    c.timezone = "America/Los_Angeles"
    assert reminders.booking_fields(*args)["customer_time"] == "19:00 13/12/2026 (Los Angeles)"


# --------------------------------------------------------------------------- content


def _content(w, author, **over):
    item = content.create(w.session, author, title="Chăm sóc răng", brief="Giới thiệu", deadline=date(2026, 12, 20), body="Bản 1",
                          show_on_site=True, **over)
    for step in ("plan", "produce", "submit"):
        item = content.act(w.session, author, item["id"], step)
    return item


def test_content_needs_two_people_then_a_doctor_then_publishes(world):
    w = world
    author, first, doctor = w.ctx_for("marketing"), w.ctx_for("manager"), w.ctx_for("doctor")
    item = _content(w, author, is_medical=True)
    assert item["code"] == "ND2026-0001"
    with pytest.raises(Forbidden):
        content.act(w.session, author, item["id"], "approve")
    content.act(w.session, first, item["id"], "approve")
    with pytest.raises(Conflict) as exc:
        content.act(w.session, first, item["id"], "approve")
    assert exc.value.code == "content_same_approver"
    with pytest.raises(Conflict):
        content.act(w.session, first, item["id"], "publish")
    content.act(w.session, w.owner, item["id"], "approve")
    with pytest.raises(Conflict) as exc:
        content.act(w.session, w.owner, item["id"], "publish")
    assert exc.value.code == "content_medical_missing"
    with pytest.raises(Forbidden):
        content.act(w.session, w.owner, item["id"], "approve_medical")
    content.act(w.session, doctor, item["id"], "approve_medical")
    out = content.act(w.session, w.owner, item["id"], "publish")
    assert out["stage"] == "published" and "Bản 1" in site.render(w.session, w.org_id, "vi", "/api/v1")
    assert [e["action"] for e in out["events"]][:2] == ["publish", "approve_medical"]


def test_changing_published_content_needs_approval_again(world):
    w = world
    author, first = w.ctx_for("marketing"), w.ctx_for("manager")
    item = _content(w, author)
    for who in (first, w.owner):
        content.act(w.session, who, item["id"], "approve")
    content.act(w.session, w.owner, item["id"], "publish")
    changed = content.update(w.session, author, item["id"], body="Bản 2")
    assert (changed["stage"], changed["version"], changed["approved_version"]) == ("producing", 2, 1)
    page = site.render(w.session, w.org_id, "vi", "/api/v1")
    assert "Bản 1" in page and "Bản 2" not in page
    with pytest.raises(Conflict):
        content.act(w.session, w.owner, item["id"], "publish")


def test_translation_is_marked_when_the_original_changes(world):
    w = world
    author, first = w.ctx_for("marketing"), w.ctx_for("manager")
    item = _content(w, author)
    for who in (first, w.owner):
        content.act(w.session, who, item["id"], "approve")
    t = content.translate(w.session, author, item["id"], "en")
    content.update(w.session, author, t["id"], title="Dental care", body="Version 1")
    content.act(w.session, author, t["id"], "submit")
    for who in (first, w.owner):
        content.act(w.session, who, t["id"], "approve")
    content.update(w.session, author, item["id"], body="Bản 2")
    assert content.out(w.session, author, t["id"])["outdated"]
    with pytest.raises(Conflict) as exc:
        content.act(w.session, w.owner, t["id"], "publish")
    assert exc.value.code == "content_translation_outdated"
    content.act(w.session, author, item["id"], "submit")
    for who in (first, w.owner):
        content.act(w.session, who, item["id"], "approve")
    fixed = content.act(w.session, author, t["id"], "reviewed_source")
    assert not fixed["outdated"] and fixed["stage"] == "producing"


def test_ai_content_needs_its_licences(world):
    w = world
    author = w.ctx_for("marketing")
    item = content.create(w.session, author, title="Video", brief="x", deadline=date(2026, 12, 20), body="x", uses_ai=True)
    content.act(w.session, author, item["id"], "plan")
    content.act(w.session, author, item["id"], "produce")
    with pytest.raises(Conflict) as exc:
        content.act(w.session, author, item["id"], "submit")
    assert exc.value.code == "content_license"


# --------------------------------------------------------------------------- tickets


def test_bug_closes_only_after_a_retest_and_can_come_back(world):
    w = world
    bug = tickets.create(w.session, w.owner, kind="bug", title="Lỗi in", severity="major")
    with pytest.raises(Conflict):
        tickets.move(w.session, w.owner, bug["id"], "closed", "xong")
    tickets.move(w.session, w.owner, bug["id"], "fixing")
    tickets.move(w.session, w.owner, bug["id"], "retest")
    with pytest.raises(InvalidRequest):
        tickets.move(w.session, w.owner, bug["id"], "closed")
    tickets.move(w.session, w.owner, bug["id"], "closed", "Đã kiểm tra lại, đạt")
    out = tickets.move(w.session, w.owner, bug["id"], "fixing", "Gặp lại")
    assert (out["reopened"], len(out["events"])) == (1, 5)


def test_change_request_cannot_start_unapproved(world):
    w = world
    manager = w.ctx_for("manager")
    cr = tickets.create(w.session, manager, kind="change", title="Thêm báo cáo")
    with pytest.raises(InvalidRequest):
        tickets.move(w.session, manager, cr["id"], "pending")
    tickets.update(w.session, manager, cr["id"], details={"reason": "a", "impact": "b", "schedule": "3 ngày", "cost_vnd": 0})
    tickets.move(w.session, manager, cr["id"], "pending")
    with pytest.raises(Conflict):
        tickets.move(w.session, manager, cr["id"], "doing")
    with pytest.raises(Forbidden):
        tickets.move(w.session, manager, cr["id"], "approved")
    out = tickets.move(w.session, w.owner, cr["id"], "approved")
    assert out["approved_by"] == "Chủ spa"
    with pytest.raises(Conflict):  # what was approved stays as approved
        tickets.update(w.session, manager, cr["id"], details={"reason": "khác"})
    assert tickets.move(w.session, manager, cr["id"], "doing")["status"] == "doing"


def test_acceptance_needs_evidence(world):
    w = world
    t = tickets.create(w.session, w.owner, kind="acceptance", title="CRM")
    with pytest.raises(InvalidRequest):
        tickets.move(w.session, w.owner, t["id"], "passed")
    tickets.update(w.session, w.owner, t["id"], details={"evidence": "Biên bản 1"})
    assert tickets.move(w.session, w.owner, t["id"], "passed")["status"] == "passed"


# --------------------------------------------------------------------------- internal assistant


def _docx(text: str) -> bytes:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("word/document.xml", "".join(f"<w:p><w:t>{t}</w:t></w:p>" for t in text.split("\n")))
    return buffer.getvalue()


def test_assistant_uses_only_documents_the_person_may_open(world):
    w = world
    folder = workspace.create_folder(w.session, w.owner, space="shared", name="Ban giám đốc")
    workspace.upload(w.session, w.owner, space="shared", folder_id=folder["id"], name="thuong.docx",
                     data=_docx("Thưởng tết quản lý là 20.000.000đ mỗi người"))
    tech = w.ctx_for("technician")
    assert "20.000.000" in internal_assistant.ask(w.session, w.owner, "thưởng tết quản lý bao nhiêu")["answer"]
    level = workspace.get_access(w.session, w.owner, folder["id"])
    denied = internal_assistant.ask(w.session, tech, "thưởng tết quản lý bao nhiêu")
    if workspace._visible_shared_roots(w.session, tech):  # the folder opens to everyone by default: close it
        workspace.set_access(w.session, w.owner, folder["id"], [{"kind": "role", "value": "accountant", "level": "view"}])
        denied = internal_assistant.ask(w.session, tech, "thưởng tết quản lý bao nhiêu")
    assert level is not None and not denied["found"] and "20.000.000" not in json.dumps(denied, ensure_ascii=False, default=str)
    assert internal_assistant.history(w.session, tech)[0]["sources"] == []


def test_assistant_prefers_what_is_in_force_and_cites_it(world):
    w = world
    knowledge.create_article(w.session, w.owner, title="Quy định đổi ca", body="Báo trước 1 ngày.", audience="internal",
                             effective_to=date(2026, 11, 30))
    new = knowledge.create_article(w.session, w.owner, title="Quy định đổi ca", body="Báo trước 3 ngày.", audience="internal",
                                   effective_from=date(2026, 12, 1))
    out = internal_assistant.ask(w.session, w.ctx_for("technician"), "quy định đổi ca báo trước mấy ngày")
    assert "3 ngày" in out["answer"] and "1 ngày" not in out["answer"]
    assert (out["sources"][0]["id"], out["sources"][0]["version"]) == (new.id, 1)
    assert knowledge.search_articles(w.session, w.org_id, "đổi ca") == []  # internal: never to customers
    assert not internal_assistant.ask(w.session, w.owner, "giá vàng thế giới tuần này")["found"]


def test_assistant_limits_articles_and_figures_by_role(world):
    w = world
    knowledge.create_article(w.session, w.owner, title="Chiết khấu nhà cung cấp", body="Chiết khấu 15%", audience="internal", roles="accountant")
    assert internal_assistant.ask(w.session, w.ctx_for("chief_accountant"), "chiết khấu nhà cung cấp")["found"]
    tech = w.ctx_for("technician")
    assert not internal_assistant.ask(w.session, tech, "chiết khấu nhà cung cấp")["found"]
    assert "Tiền thu" in internal_assistant.ask(w.session, w.owner, "báo cáo doanh thu hôm nay")["answer"]
    assert "Tiền thu" not in internal_assistant.ask(w.session, tech, "báo cáo doanh thu hôm nay")["answer"]


class _Model:
    def __init__(self, **answer):
        self.answer = answer

    def generate_structured(self, _system, _prompt, schema):
        return schema(**self.answer)


def test_assistant_throws_out_figures_the_model_made_up(world):
    w = world
    knowledge.create_article(w.session, w.owner, title="Phụ cấp gửi xe", body="Phụ cấp gửi xe 200.000đ mỗi tháng.", audience="internal")
    good = internal_assistant.ask(w.session, w.owner, "phụ cấp gửi xe", _Model(found=True, answer="Là 200.000đ mỗi tháng.", sources=[1]))
    assert good["answer"] == "Là 200.000đ mỗi tháng."
    bad = internal_assistant.ask(w.session, w.owner, "phụ cấp gửi xe", _Model(found=True, answer="Là 900.000đ.", sources=[1]))
    assert "900.000" not in bad["answer"] and "200.000" in bad["answer"]


# --------------------------------------------------------------------------- system


def test_backup_failure_is_recorded_and_told(world, monkeypatch, tmp_path):
    w = world
    monkeypatch.setattr(backup, "make_backup", lambda **_: (_ for _ in ()).throw(OSError("No space left on device")))
    run = system_status.run_backup(w.session)
    assert not run.ok and "No space left" in run.message
    out = system_status.status(w.session, w.owner)
    assert any("bị lỗi" in p for p in out["problems"]) and out["last_good_backup_at"] is None
    assert w.session.execute(select(StaffNotification).where(StaffNotification.title == "Sao lưu dữ liệu bị lỗi")).first()
    monkeypatch.undo()
    good = system_status.run_backup(w.session, url=str(w.session.get_bind().url), out_dir=tmp_path / "b", key=backup.new_key(), copy_dir="")
    assert good.ok and (tmp_path / "b" / good.file).is_file()
    assert _count(w, BackupRun) == 2
    with pytest.raises(Forbidden):
        system_status.status(w.session, w.ctx_for("technician"))


def test_expired_token_keeps_messages_until_it_is_replaced(world, clock):
    w = world
    account = channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="zns", display_name="ZNS",
                                      external_id="OA", access_token="old", config=ZNS_CONFIG)
    _book(w, vn(10))
    clock.set(vn(8, 30))
    reminders.enqueue_reminders(w.session)
    fake = FakeChannel(httpx.Response(200, json={"error": -124, "message": "Access token invalid"}),
                       httpx.Response(200, json={"error": 0, "data": {"msg_id": "1"}}))
    outbox.dispatch_due(w.session, fake.senders())
    message = w.session.execute(select(OutboundMessage)).scalar_one()
    assert (message.status, message.attempts) == ("pending", 0)
    assert system_status.status(w.session, w.owner)["channels"][0]["token_expired"]
    assert w.session.execute(select(AutomationRun).where(AutomationRun.key == "channel_token")).first()
    channels.update_account(w.session, w.owner, account.id, access_token="new")
    assert outbox.dispatch_due(w.session, fake.senders())["sent"] == 1


def test_facebook_comment_goes_to_a_person_once(world):
    w = world
    account = channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="messenger", display_name="Page",
                                      external_id="PAGE", access_token="t")
    value = {"item": "comment", "verb": "add", "comment_id": "c1", "message": "Giá bao nhiêu?", "from": {"id": "7", "name": "Lan"}}
    channels.receive_comment(w.session, account, value)
    channels.receive_comment(w.session, account, value)
    [conversation] = w.session.execute(select(Conversation)).scalars().all()
    assert (conversation.mode, conversation.needs_human, conversation.message_seq) == ("human", True, 1)


# --------------------------------------------------------------------------- branches, staff, visibility, stock


def test_branch_is_deleted_only_when_nothing_depends_on_it_and_comes_back(world):
    w = world
    new = setup.create_branch(w.session, w.owner, name="Cơ sở 2", timezone="Asia/Ho_Chi_Minh", address="1 A", phone=None, brand="APEC")
    helper = employees.create_employee(w.session, w.owner, branch_id=new.id, code="X1", full_name="X", department="technician")
    with pytest.raises(InvalidRequest):
        setup.delete_branch(w.session, w.owner, new.id, confirm_name="sai", reason=None)
    with pytest.raises(Conflict) as exc:
        setup.delete_branch(w.session, w.owner, new.id, confirm_name="Cơ sở 2", reason=None)
    assert exc.value.code == "branch_has_staff"
    employees.update_employee(w.session, w.owner, helper.id, branch_id=w.branch_id)
    with pytest.raises(Forbidden):
        setup.delete_branch(w.session, w.ctx_for("manager"), new.id, confirm_name="Cơ sở 2", reason=None)
    setup.delete_branch(w.session, w.owner, new.id, confirm_name="cơ sở 2", reason="Đóng cửa")
    assert new.id not in {b.id for b in setup.list_branches(w.session, w.owner, include_inactive=True)}
    setup.create_branch(w.session, w.owner, name="Cơ sở 2", timezone="Asia/Ho_Chi_Minh", address=None, phone=None)  # name is free
    with pytest.raises(Conflict):
        setup.restore_branch(w.session, w.owner, new.id)
    with pytest.raises(Conflict):
        setup.delete_branch(w.session, w.owner, w.branch_id, confirm_name="Chi nhánh 1", reason=None)


def test_opening_hours_limit_bookings(world):
    w = world
    hours = {str(d): ["10:00", "15:00"] for d in range(6)}
    setup.update_branch(w.session, w.owner, w.branch_id, opening_hours=hours)
    with pytest.raises(Conflict) as exc:
        _book(w, vn(9))
    assert exc.value.code == "outside_opening_hours"
    with pytest.raises(Conflict):
        _book(w, vn(14, 30))  # would end after closing
    _book(w, vn(10))
    slots = bookings.find_slots(w.session, w.owner, branch_id=w.branch_id, service_id=w.facial.id, day=date(2026, 12, 14))
    local = [s["start_at"].astimezone(timeutil.zone("Asia/Ho_Chi_Minh")).strftime("%H:%M") for s in slots]
    assert min(local) >= "10:00" and max(local) == "14:00"
    with pytest.raises(InvalidRequest):
        setup.update_branch(w.session, w.owner, w.branch_id, opening_hours={"0": ["15:00", "10:00"]})


def test_manager_adds_staff_below_them_only_when_the_owner_allows_it(world):
    w = world
    manager = w.ctx_for("manager")
    person = dict(email="new@spa.test", full_name="New", password="Spa-test-pass-26", branch_id=None, employee_id=None)
    with pytest.raises(Forbidden):
        setup.create_staff_account(w.session, manager, role="technician", **person)
    permissions.set_matrix(w.session, w.owner, [{"permission": "staff.manage", "role": "manager", "allowed": True}])
    for role in ("manager", "accountant", "chief_accountant"):
        with pytest.raises(Forbidden):
            setup.create_staff_account(w.session, manager, role=role, **person)
    user = setup.create_staff_account(w.session, manager, role="technician", **person)
    with pytest.raises(Forbidden):  # nor raise somebody afterwards
        setup.update_staff_account(w.session, manager, user.id, role="manager")
    with pytest.raises(Forbidden):
        setup.update_staff_account(w.session, manager, w.ctx_for("accountant").user_id, password="Another-pass-26")
    with pytest.raises(Forbidden):  # prices and the rest stay the owner's
        setup.update_branch(w.session, manager, w.branch_id, name="x")


def test_performers_see_their_own_customers_only(world):
    w = world
    hoa, mai = (w.ctx_for("technician", w.employees[n]) for n in ("Hoa", "Mai"))
    assert customers.search_customers(w.session, hoa) == customers.search_customers(w.session, mai) == []
    booking = _book(w, vn(10))
    tech, other = (hoa, mai) if booking.employee_id == hoa.employee_id else (mai, hoa)
    assert customers.search_customers(w.session, other) == []
    [mine] = customers.search_customers(w.session, tech)
    assert mine.id == w.customers[0].id
    with pytest.raises(NotFound):
        customers.get_visible_customer(w.session, tech, w.customers[1].id)
    doctor = w.ctx_for("doctor")
    with pytest.raises(NotFound):
        crm.profile(w.session, doctor, w.customers[0].id)
    assert crm.list_customers(w.session, doctor)["total"] == 0
    assert crm.list_customers(w.session, w.owner)["total"] == 5


def test_customer_360_keeps_to_the_branch_and_hides_deleted(world):
    w = world
    other = setup.create_branch(w.session, w.owner, name="Cơ sở 2", timezone="Asia/Ho_Chi_Minh", address=None, phone=None)
    setup.create_staff_account(w.session, w.owner, email="b2@spa.test", full_name="B2", password="Spa-test-pass-26", role="receptionist",
                               branch_id=other.id, employee_id=None)
    from spa.models import User
    from spa.tenancy import resolve_context

    desk = resolve_context(w.session, w.session.execute(select(User.id).where(User.email == "b2@spa.test")).scalar_one(), None)
    for c in w.customers:
        c.branch_id = w.branch_id
    w.customers[4].deleted_at = timeutil.now()
    w.session.commit()
    assert crm.list_customers(w.session, desk)["total"] == 0 and crm.pipeline(w.session, desk)["stages"]["new"] == 0
    with pytest.raises(NotFound):
        crm.profile(w.session, desk, w.customers[0].id)
    assert crm.list_customers(w.session, w.owner)["total"] == 4


def test_stock_value_is_not_for_everyone(world):
    w = world
    assert inventory.stock(w.session, w.owner, w.branch_id)["value_vnd"] == 0
    assert inventory.stock(w.session, w.ctx_for("technician"), w.branch_id)["value_vnd"] is None


def test_chat_out_of_hours_says_when_the_spa_opens(world, clock):
    from spa.ai import runner

    w = world
    setup.update_branch(w.session, w.owner, w.branch_id, opening_hours={str(d): ["08:00", "20:00"] for d in range(6)})
    account = channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="webchat", display_name="Web")
    clock.set(vn(22))
    intake = channels.receive_customer_message(w.session, account, external_user_id="u", text="Có ai không?", external_message_id="1")
    runner.process_conversation(w.session, intake.conversation.id, use_configured_llm=False)
    from spa.models import Message

    reply = w.session.execute(select(Message).where(Message.direction == "out")).scalar_one()
    assert "08:00-20:00" in reply.text and "ít phút" not in reply.text


def test_automation_endpoints_need_the_permission(world):
    w = world
    assert automation.overview(w.session, w.ctx_for("manager"))["rules"]
    with pytest.raises(Forbidden):
        automation.overview(w.session, w.ctx_for("technician"))


def test_booking_report_combines_filters_and_exports_the_same_rows(world, clock):
    from spa.services import booking_report
    from tests.test_invoices import _facial

    w = world
    w.customers[0].full_name = "=HYPERLINK(1)"
    _facial(w, clock, w.customers[0], 9, charged=400_000)
    cancelled = _book(w, vn(13), customer=1)
    bookings.cancel(w.session, w.owner, cancelled.id, reason="x")
    days = dict(start_day=date(2026, 12, 14), end_day=date(2026, 12, 14))
    every = booking_report.report(w.session, w.owner, **days)
    assert (every["count"], every["amount_vnd"], every["by_status"]["cancelled"]) == (2, 400_000, 1)
    one = booking_report.report(w.session, w.owner, **days, branch_id=w.branch_id, service_id=w.facial.id,
                                employee_id=w.employees["Hoa"].id, status="completed")
    assert (one["count"], one["amount_vnd"]) == (1, 400_000)
    assert booking_report.report(w.session, w.owner, **days, service_id=w.laser.id)["count"] == 0
    text = booking_report.export_csv(w.session, w.owner, **days, status="completed")
    assert "'=HYPERLINK(1)" in text and "1 lịch" in text and "Đã hủy" not in text
    with pytest.raises(Forbidden):
        booking_report.export_csv(w.session, w.ctx_for("receptionist"), **days)


def test_shared_file_downloads_and_deletions_are_logged(world):
    """TC-011-03."""
    from spa.services import audit

    w = world
    folder = workspace.create_folder(w.session, w.owner, space="shared", name="Thương hiệu")
    f = workspace.upload(w.session, w.owner, space="shared", folder_id=folder["id"], name="logo.png", data=b"x")
    workspace.set_access(w.session, w.owner, folder["id"], [{"kind": "role", "value": "technician", "level": "view"}])
    tech = w.ctx_for("technician")
    audit.set_actor(w.session, tech)
    for _ in range(3):
        _, row = workspace.download(w.session, tech, f["id"])
        workspace.log_download(w.session, tech, row)
    audit.set_actor(w.session, w.owner)
    workspace.delete_file(w.session, w.owner, f["id"])
    log = audit.list_changes(w.session, w.owner, entity_type="drive_file")
    assert [(r.user_id, list(json.loads(r.changes_json))) for r in log] == [(w.owner.user_id, ["deleted"]), (tech.user_id, ["downloaded"])]


def test_policy_page_shows_the_approved_text(world):
    w = world
    with TestClient(create_app()) as client:
        assert "chưa thay thế chính sách chính thức" in client.get(f"/site/{w.org_id}/policy").text
        assert "/policy?lang=en" in client.get(f"/site/{w.org_id}?lang=en").text
    author, first = w.ctx_for("marketing"), w.ctx_for("manager")
    item = content.create(w.session, author, title="Chính sách bảo mật", body="Điều 1.", brief="x", deadline=date(2026, 12, 20), channel="Chính sách", show_on_site=True)
    for who, action in ((author, "plan"), (author, "produce"), (author, "submit"), (first, "approve"), (w.owner, "approve"), (w.owner, "publish")):
        content.act(w.session, who, item["id"], action)
    assert "Điều 1." in site.render_policy(w.session, w.org_id, "vi")
    assert "Điều 1." not in site.render(w.session, w.org_id, "vi", "/api/v1")
