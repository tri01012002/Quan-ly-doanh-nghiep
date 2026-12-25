"""Automations: pause and resume (TC-004-12), one event once (TC-004-11), sharing out leads (TC-005-03), overdue
call-backs handed on (TC-005-06)."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import select

from spa import jobs
from spa.errors import Conflict, Forbidden
from spa.models import CustomerActivity, OutboundMessage, StaffNotification
from spa.services import automation, care, channels, customers, outbox, reminders
from tests.conftest import vn
from tests.test_outbox_reminders import ZNS_CONFIG, FakeChannel, _book


def _zns(w):
    channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="zns", display_name="ZNS",
                            external_id="OA", access_token="t", config=ZNS_CONFIG)


def _messages(w):
    return w.session.execute(select(OutboundMessage).order_by(OutboundMessage.created_at)).scalars().all()


def test_paused_reminders_send_nothing_then_catch_up_once(world, clock):
    w = world
    _zns(w)
    _book(w, vn(10))
    clock.set(vn(8, 30))
    automation.update_rule(w.session, w.owner, "booking_reminders", enabled=False, reason="Thử")
    assert reminders.enqueue_reminders(w.session)["queued"] == 0
    with pytest.raises(Conflict):
        automation.run_now(w.session, w.owner, "booking_reminders")
    automation.update_rule(w.session, w.owner, "booking_reminders", enabled=True)
    assert reminders.enqueue_reminders(w.session)["queued"] == 1
    # paused after it was queued: it waits, and goes out once when turned on again
    automation.update_rule(w.session, w.owner, "booking_reminders", enabled=False)
    fake = FakeChannel(httpx.Response(200, json={"error": 0, "data": {"msg_id": "1"}}))
    assert outbox.dispatch_due(w.session, fake.senders())["sent"] == 0
    automation.update_rule(w.session, w.owner, "booking_reminders", enabled=True)
    assert outbox.dispatch_due(w.session, fake.senders())["sent"] == 1
    assert outbox.dispatch_due(w.session, fake.senders())["sent"] == 0
    assert len(_messages(w)) == len(fake.requests) == 1


def test_failed_message_is_shown_and_sent_again_as_the_same_message(world, clock):
    w = world
    _zns(w)
    _book(w, vn(10))
    clock.set(vn(8, 30))
    reminders.enqueue_reminders(w.session)
    fake = FakeChannel(httpx.Response(400, json={"message": "bad"}), httpx.Response(200, json={"error": 0, "data": {}}))
    outbox.dispatch_due(w.session, fake.senders())
    [row] = automation.log(w.session, w.owner, key="booking_reminders", status="failed")
    automation.retry_message(w.session, w.owner, row["id"])
    outbox.dispatch_due(w.session, fake.senders())
    [message] = _messages(w)
    assert message.status == "sent"
    with pytest.raises(Conflict):
        automation.retry_message(w.session, w.owner, message.id)


def test_the_same_event_is_handled_once(world):
    w = world
    assert automation.once(w.session, w.org_id, "lead_assign", "webhook:1")
    assert not automation.once(w.session, w.org_id, "lead_assign", "webhook:1")
    w.session.commit()


def test_only_managers_with_the_permission(world):
    w = world
    automation.update_rule(w.session, w.ctx_for("manager"), "recalls", enabled=False)
    with pytest.raises(Forbidden):
        automation.update_rule(w.session, w.ctx_for("receptionist"), "recalls", enabled=True)


def test_many_leads_are_shared_evenly_and_only_once(world):
    w = world
    sellers = [w.ctx_for("telesale").user_id for _ in range(3)]
    for c in w.customers:
        customers.update_customer(w.session, w.owner, c.id, lead_status="declined")
    leads = [customers.create_customer(w.session, w.owner, full_name=f"Lead {i}", phone=f"09110000{i:02d}", source="facebook")
             for i in range(30)]
    assert automation.assign_new_leads(w.session, w.org_id) == 0  # off by default
    automation.update_rule(w.session, w.owner, "lead_assign", enabled=True)
    assert automation.assign_new_leads(w.session, w.org_id) == 30
    assert automation.assign_new_leads(w.session, w.org_id) == 0
    assert Counter(x.assigned_user_id for x in leads) == {s: 10 for s in sellers}


def test_language_speakers_get_foreign_customers(world):
    w = world
    w.ctx_for("telesale")
    english = w.ctx_for("receptionist").user_id
    automation.update_rule(w.session, w.owner, "lead_assign", enabled=True,
                           config={"roles": ["telesale"], "language_users": {"en": [english]}})
    lead = customers.create_customer(w.session, w.owner, full_name="John", phone="0911000001", source="website")
    lead.language = "en"
    w.session.commit()
    assert automation.assign_lead(w.session, lead) == english


def test_overdue_callback_is_reported_once_then_handed_on(world, clock):
    w = world
    first, second = w.ctx_for("telesale"), w.ctx_for("telesale")
    lead = w.customers[0]
    customers.update_customer(w.session, w.owner, lead.id, assigned_user_id=first.user_id, lead_status="follow_up",
                              next_follow_up_on=date(2026, 12, 14))
    assert automation.check_callbacks(w.session, w.org_id) == 0  # due today is not late
    automation.update_rule(w.session, w.owner, "callback_alert", config={"reassign_after_days": 3})
    clock.set(vn(9, day=15))
    assert automation.check_callbacks(w.session, w.org_id) == 1
    assert automation.check_callbacks(w.session, w.org_id) == 0
    assert w.session.execute(select(StaffNotification).where(StaffNotification.user_id == first.user_id)).first()
    clock.set(vn(9, day=17))
    automation.check_callbacks(w.session, w.org_id)
    w.session.refresh(lead)
    assert lead.assigned_user_id == second.user_id
    assert any("trễ hẹn" in a.body for a in w.session.execute(select(CustomerActivity).where(
        CustomerActivity.customer_id == lead.id)).scalars())


def test_jobs_pass_runs_everything(world):
    out = jobs.run_once(world.session, senders={})
    assert out["automation"] == {"leads_assigned": 0, "callbacks_late": 0} and out["invoices"]["issued"] == 0
    assert timedelta(0) is not None


def test_automatic_care_takes_over_sharing_leads_and_late_calls(world):
    """Two parts of the system can do this: only one of them does, so nobody is given or told the same thing twice."""
    w = world
    w.ctx_for("telesale")
    automation.update_rule(w.session, w.owner, "lead_assign", enabled=True)
    care.update_settings(w.session, w.owner, auto_assign=True, alerts=True)
    late = customers.create_customer(w.session, w.owner, full_name="Trễ hẹn", phone="0901234500", source="facebook", branch_id=w.branch_id,
                                     lead_status="follow_up", next_follow_up_on=date(2026, 12, 1))
    assert automation.assign_lead(w.session, late) is None
    assert automation.run_due(w.session) == {"leads_assigned": 0, "callbacks_late": 0}
    rules = {r["key"]: r["left_to_care"] for r in automation.overview(w.session, w.owner)["rules"]}
    assert rules["lead_assign"] and rules["callback_alert"] and not rules["booking_reminders"]
    with pytest.raises(Conflict) as exc:
        automation.run_now(w.session, w.owner, "lead_assign")
    assert exc.value.code == "automation_left_to_care"
    care.update_settings(w.session, w.owner, auto_assign=False, alerts=False)
    assert automation.run_due(w.session)["callbacks_late"] == 1
