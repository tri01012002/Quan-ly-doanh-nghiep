"""Contract 4.3, 5.1–5.5: new customers given to staff by rules, care tasks made by the system, late ones raised and
handed over, what a result does next, no marketing after a customer says stop, the spa's own lead score, call guides."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import CareTask, ConfigChange, CustomerActivity, StaffNotification
from spa.services import bookings, care, crm, customers, finance, guides, knowledge
from tests.conftest import vn

SWITCH_ON = {"auto_assign": True, "auto_tasks": True, "alerts": True}


def _lead(w, name, phone, **extra):
    return customers.create_customer(w.session, w.owner, full_name=name, phone=phone, **{"source": "facebook", **extra})


def _open(w, customer=None):
    q = w.session.query(CareTask).filter_by(status="open")
    return (q.filter_by(customer_id=customer.id) if customer else q).order_by(CareTask.due_at).all()


def _bell(w, ctx, kind):
    return w.session.query(StaffNotification).filter_by(user_id=ctx.user_id, kind=kind).count()


def test_nothing_happens_until_the_owner_switches_it_on(world):
    w = world
    _lead(w, "Khách mới", "0922222222")
    assert care.run(w.session) == {"assigned": 0, "tasks": 0, "alerted": 0, "escalated": 0}
    manager = w.ctx_for("manager")
    with pytest.raises(Forbidden):
        care.update_settings(w.session, manager, auto_assign=True)
    with pytest.raises(InvalidRequest):
        care.update_settings(w.session, w.owner, first_contact_minutes=0)
    out = care.update_settings(w.session, w.owner, **SWITCH_ON)
    assert out["auto_assign"] and out["started_at"] and not out["reassign"]
    # Customers from before are not flooded with tasks: the five of the fixture and this one were already here.
    w.session.expire_all()
    assert care.run(w.session)["assigned"] == 0


def test_new_customers_go_to_staff_by_rule(world, clock):
    w = world
    s = w.session
    a, b, dental = w.ctx_for("telesale"), w.ctx_for("telesale"), w.ctx_for("receptionist")
    clock.advance(minutes=1)  # the customers of the fixture were there before
    care.update_settings(s, w.owner, auto_assign=True)
    care.save_rule(s, w.owner, None, name="Răng", priority=1, interest_words="niềng, răng", user_ids=[dental.user_id])
    general = care.save_rule(s, w.owner, None, name="Còn lại", priority=5, user_ids=[a.user_id, b.user_id])
    clock.advance(minutes=1)
    leads = [_lead(w, "L1", "0930000001"), _lead(w, "L2", "0930000002", interest="Niềng răng trong suốt"),
             _lead(w, "L3", "0930000003"), _lead(w, "L4", "0930000004")]
    assert care.run(s)["assigned"] == 4
    assert [x.assigned_user_id for x in leads] == [a.user_id, dental.user_id, b.user_id, a.user_id]
    assert care.run(s)["assigned"] == 0  # again: nothing left to do
    assert _bell(w, a, "lead_assigned") == 2
    assert "quy tắc: Răng" in s.query(CustomerActivity).filter_by(customer_id=leads[1].id, kind="assign").one().body

    # Fewest open customers first; a rule cannot name someone who does not work leads.
    care.save_rule(s, w.owner, general["id"], method="least_loaded")
    fifth = _lead(w, "L5", "0930000005")
    care.run(s)
    assert fifth.assigned_user_id == b.user_id
    with pytest.raises(InvalidRequest):
        care.save_rule(s, w.owner, None, name="Sai", user_ids=[w.ctx_for("technician", w.employees["Hoa"]).user_id])
    with pytest.raises(InvalidRequest):
        care.save_rule(s, w.owner, None, name="Trống", user_ids=[])
    with pytest.raises(Forbidden):
        care.save_rule(s, w.ctx_for("manager"), None, name="X", user_ids=[a.user_id])
    changes = s.query(ConfigChange).filter_by(entity_type="assignment_rule")
    assert all("position" not in c.changes_json for c in changes)  # taking turns is no configuration change


def test_late_tasks_alert_then_go_to_the_manager_and_the_next_person(world, clock):
    w = world
    s = w.session
    manager = w.ctx_for("manager")
    a, b = w.ctx_for("telesale"), w.ctx_for("telesale")
    clock.advance(minutes=1)
    care.update_settings(s, w.owner, **SWITCH_ON, reassign=True, first_contact_minutes=30, escalate_after_minutes=60)
    care.save_rule(s, w.owner, None, name="Tất cả", user_ids=[a.user_id, b.user_id])
    clock.advance(minutes=1)
    lead = _lead(w, "Khách gấp", "0940000001", interest="Trị mụn")
    first = care.run(s)
    assert (first["assigned"], first["tasks"], first["alerted"]) == (1, 1, 0)
    task = _open(w, lead)[0]
    assert (task.kind, task.assigned_user_id) == ("first_contact", a.user_id)
    assert task.due_at == lead.created_at + timedelta(minutes=30)

    clock.advance(minutes=31)
    assert care.run(s)["alerted"] == 1 and _bell(w, a, "care_due") == 1
    assert care.run(s)["alerted"] == 0  # once
    clock.advance(minutes=60)
    assert care.run(s)["escalated"] == 1
    s.refresh(lead)
    assert lead.assigned_user_id == task.assigned_user_id == b.user_id
    assert _bell(w, manager, "care_escalated") == 1 and _bell(w, b, "lead_assigned") == 1
    assert care.run(s)["escalated"] == 0

    # Called from the customer page instead: the task closes by itself.
    customers.add_note(s, w.owner, lead.id, kind="call", body="Đã gọi")
    care.run(s)
    assert s.get(CareTask, task.id).status == "done" and not _open(w, lead)


def test_results_make_the_next_task(world, clock):
    w = world
    s = w.session
    tele = w.ctx_for("telesale")
    care.update_settings(s, w.owner, auto_tasks=True, max_attempts=2, retry_hours=3)
    clock.advance(minutes=1)
    lead = _lead(w, "Khách A", "0950000001", assigned_user_id=tele.user_id)
    care.run(s)
    first = _open(w, lead)[0]
    out = care.finish_task(s, tele, first.id, result="no_answer")
    assert out["next"]["attempt"] == 2 and out["next"]["due_at"] == timeutil.now() + timedelta(hours=3)
    assert lead.lead_status == "new"  # nobody has talked to them yet
    with pytest.raises(Conflict):
        care.finish_task(s, tele, first.id, result="reached")
    assert care.finish_task(s, tele, out["next"]["id"], result="no_answer")["next"] is None  # two tries were allowed
    care.run(s)
    assert not _open(w, lead)

    again = care.create_task(s, tele, customer_id=lead.id, kind="call_back", title="Gọi lần nữa", due_at=vn(15))
    with pytest.raises(InvalidRequest):
        care.finish_task(s, tele, again["id"], result="reached", next_at=vn(6))
    follow = care.finish_task(s, tele, again["id"], result="reached", note="Bận, gọi chiều mai", next_at=vn(15, day=15))
    assert follow["next"]["kind"] == "call_back" and lead.lead_status == "follow_up" and lead.last_contacted_at is not None
    before = len(_open(w, lead))
    care.run(s)
    assert len(_open(w, lead)) == before == 1  # the call-back day of the customer is the same task

    stranger = w.ctx_for("telesale")
    with pytest.raises(NotFound):
        care.finish_task(s, stranger, follow["next"]["id"], result="reached")
    assert care.tasks(s, stranger)["tasks"] == [] and care.tasks(s, tele)["own_only"]
    with pytest.raises(Forbidden):
        care.tasks(s, w.ctx_for("cashier"))


def test_stop_means_no_marketing_ever_again(world, clock):
    w = world
    s = w.session
    tele = w.ctx_for("telesale")
    care.update_settings(s, w.owner, **SWITCH_ON, at_risk_days=1)
    clock.advance(minutes=1)
    lead = _lead(w, "Khách B", "0960000001", assigned_user_id=tele.user_id, marketing_consent=True)
    care.run(s)
    care.create_task(s, tele, customer_id=lead.id, kind="consult", title="Tư vấn thêm", due_at=vn(16))
    care.finish_task(s, tele, _open(w, lead)[0].id, result="stop", note="Không gọi nữa")
    assert lead.do_not_contact and not lead.marketing_consent and lead.consent_updated_at
    assert not _open(w, lead)  # the other task went too
    with pytest.raises(Conflict) as e:
        care.create_task(s, tele, customer_id=lead.id, kind="call_back", title="Gọi", due_at=vn(17))
    assert e.value.code == "contact_not_allowed"
    clock.advance(days=5)
    care.run(s)
    assert not _open(w, lead)
    assert not customers.can_contact_for_marketing(lead)


def test_refused_customers_and_reasons(world, clock):
    w = world
    s = w.session
    task = care.create_task(s, w.owner, customer_id=w.customers[0].id, kind="consult", title="Tư vấn", due_at=vn(9))
    care.finish_task(s, w.owner, task["id"], result="refused", note="Đã làm nơi khác")
    c = w.customers[0]
    assert (c.lead_status, c.lead_stage, c.lost_reason) == ("declined", "lost", "Đã làm nơi khác")


def test_bookings_and_quotes_are_followed(world, clock):
    w = world
    s = w.session
    clock.set(vn(8))
    care.update_settings(s, w.owner, auto_tasks=True, no_reply_days=2, after_visit_days=3)
    booking, _ = bookings.create_booking(s, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id, service_id=w.facial.id,
                                         start_at=vn(9), employee_id=w.employees["Hoa"].id, idempotency_key=w.key())
    care.run(s)
    assert not [t for t in _open(w) if t.kind == "confirm_booking"]  # booked an hour ago: no need to confirm
    clock.set(vn(9))
    bookings.check_in(s, w.owner, booking.id)
    clock.set(booking.end_at)
    bookings.complete(s, w.owner, booking.id)
    plan = finance.create_plan(s, w.owner, branch_id=w.branch_id, customer_id=w.customers[1].id, title="Da 5 buổi",
                               items=[{"service_id": w.facial.id, "quantity": 5}])
    finance.send_quote(s, w.owner, plan.id)
    clock.advance(days=2, hours=1)
    care.run(s)
    assert [t.title for t in _open(w) if t.kind == "no_reply"] == ["Khách 2 chưa trả lời báo giá «Da 5 buổi»"]
    finance.accept_plan(s, w.owner, plan.id)
    clock.advance(days=1)
    care.run(s)
    assert not [t for t in _open(w) if t.kind == "no_reply"]  # answered: the reminder closes by itself
    after = [t for t in _open(w) if t.kind == "after_visit"]
    assert [t.customer_id for t in after] == [w.customers[0].id]
    count = len(_open(w))
    care.run(s)
    assert len(_open(w)) == count


def test_customers_nobody_calls_back_are_at_risk(world, clock):
    w = world
    s = w.session
    care.update_settings(s, w.owner, auto_tasks=True, at_risk_days=14)
    clock.advance(minutes=1)
    lead = _lead(w, "Khách C", "0970000001")
    customers.add_note(s, w.owner, lead.id, kind="call", body="Đã nói chuyện")
    clock.advance(days=13)
    care.run(s)
    assert not _open(w, lead)
    clock.advance(days=2)
    care.run(s)
    assert [t.kind for t in _open(w, lead)] == ["at_risk"]


def test_the_spa_sets_its_own_lead_score(world, clock):
    w = world
    s = w.session
    lead = _lead(w, "Khách D", "0980000001", source="referral", interest="Implant")
    assert crm.profile(s, w.owner, lead.id)["score"] == 20 and crm.profile(s, w.owner, lead.id)["temperature"] == "cold"
    out = care.update_settings(s, w.owner, scoring={"points": {"referral": 45, "has_interest": 10}, "levels": {"hot": 50, "warm": 20}})
    assert out["scoring"]["approved_by"] == "Chủ spa"
    assert (crm.profile(s, w.owner, lead.id)["score"], crm.profile(s, w.owner, lead.id)["temperature"]) == (55, "hot")
    assert crm.pipeline(s, w.owner)["hot"] == 1
    for bad in ({"points": {"unknown": 1}}, {"points": {"referral": 500}}, {"levels": {"hot": 10, "warm": 20}}):
        with pytest.raises(InvalidRequest):
            care.update_settings(s, w.owner, scoring=bad)


def test_call_guides_are_used_only_after_approval(world):
    w = world
    s = w.session
    manager, tele = w.ctx_for("manager"), w.ctx_for("telesale")
    drafts = guides.add_starters(s, manager)["guides"]
    assert {"opening", "discovery", "consulting", "closing", "follow_up"} <= {g["stage"] for g in drafts}
    assert guides.list_guides(s, tele)["guides"] == []
    assert len(guides.add_starters(s, manager)["guides"]) == len(drafts)  # not made twice
    price = guides.save(s, manager, None, kind="objection", title="Khách nói giá cao", language="vi",
                        body="Giá đã gồm khám, chụp phim và tái khám trong 6 tháng.")
    with pytest.raises(Forbidden):
        guides.approve(s, tele, price["id"])
    guides.approve(s, manager, price["id"])
    knowledge.create_article(s, w.owner, title="Thời gian niềng răng", body="Thường 18 đến 24 tháng.", tags="niềng")
    found = guides.suggest(s, tele, q="chị thấy giá cao quá em ơi")
    assert found[0]["body"].startswith("Giá đã gồm")
    assert guides.suggest(s, tele, q="niềng răng mất bao lâu")[0]["source"] == "Kho kiến thức"
    assert guides.suggest(s, tele, q="price is high", language="en") == []
    guides.save(s, manager, price["id"], body="Giá mới, chưa duyệt lại.")
    assert guides.list_guides(s, tele)["guides"] == []
    with pytest.raises(Forbidden):
        guides.list_guides(s, tele, manage=True)
    with pytest.raises(InvalidRequest):
        guides.save(s, manager, None, kind="stage", title="Thiếu giai đoạn", body="x")


def test_day_of_the_call_back_from_the_customer_page(world, clock):
    w = world
    s = w.session
    care.update_settings(s, w.owner, auto_tasks=True)
    customers.add_note(s, w.owner, w.customers[3].id, kind="call", body="Hẹn 16/12", next_follow_up_on=date(2026, 12, 16))
    care.run(s)
    task = _open(w, w.customers[3])[0]
    assert (task.kind, task.due_at) == ("call_back", vn(9, day=16))
