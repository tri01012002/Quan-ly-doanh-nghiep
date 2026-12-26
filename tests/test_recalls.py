from __future__ import annotations

import json
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import ConfigChange, OutboundMessage, RecallContact
from spa.services import bookings, channels, customers, daily_report, recalls, shifts
from tests.conftest import VN, vn

ZNS = {"templates": {"recall": {"template_id": "777", "params": {
    "ten": "customer_name", "lan_truoc": "last_visit_date", "den_han": "due_date", "dich_vu": "suggest_service"}}}}


def _done(w, clock, start, customer):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id,
                                         service_id=w.facial.id, start_at=start, employee_id=w.employees["Hoa"].id,
                                         idempotency_key=w.key())
    clock.set(start)
    bookings.check_in(w.session, w.owner, booking.id)
    clock.set(booking.end_at)
    bookings.complete(w.session, w.owner, booking.id)
    return booking


def _consent(w, customer, **fields):
    customers.update_customer(w.session, w.owner, customer.id, **({"marketing_consent": True} | fields))


def _world(w, clock):
    """Customers 0-4 had a facial today (14/12); the rule makes them due a week later (21/12).
    0: no consent · 1: consent · 2: consent and booked again · 3: do not contact · 4: consent."""
    for i, hour in enumerate((9, 10, 11, 12, 13)):
        _done(w, clock, vn(hour), w.customers[i])
    for i in (1, 2, 4):
        _consent(w, w.customers[i])
    _consent(w, w.customers[3], do_not_contact=True)
    clock.set(vn(15))
    later = datetime(2027, 2, 1, 10, 0, tzinfo=VN)
    shifts.create_shifts(w.session, w.owner, [{"employee_id": w.employees["Mai"].id, "start_at": later,
                                               "end_at": later.replace(hour=17)}])
    bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[2].id,
                            service_id=w.facial.id, start_at=later, employee_id=w.employees["Mai"].id,
                            idempotency_key=w.key())
    return recalls.create_rule(w.session, w.owner, name="Chăm sóc da định kỳ", interval_days=7,
                               service_ids=[w.facial.id], suggest_service_id=w.facial.id)


def test_rules_are_settings(world, clock):
    w = world
    clock.set(vn(8))
    with pytest.raises(Forbidden):
        recalls.create_rule(w.session, w.ctx_for("manager"), name="X", service_ids=[w.facial.id])
    with pytest.raises(InvalidRequest) as err:
        recalls.create_rule(w.session, w.owner, name="X", service_ids=[])
    assert err.value.code == "recall_services_required"
    rule = recalls.create_rule(w.session, w.owner, name="Khám định kỳ", service_ids=[w.facial.id, w.laser.id])
    assert rule["interval_days"] == 180 and rule["auto_send"] is False and len(rule["service_ids"]) == 2
    with pytest.raises(Conflict):
        recalls.create_rule(w.session, w.owner, name="Khám định kỳ", service_ids=[w.facial.id])
    out = recalls.update_rule(w.session, w.owner, rule["id"], interval_days=365, service_ids=[w.laser.id])
    assert out["interval_days"] == 365 and out["service_ids"] == [w.laser.id]
    assert w.session.execute(select(ConfigChange).where(ConfigChange.entity_type == "recall_rule")).scalars().first()
    assert len(recalls.list_rules(w.session, w.ctx_for("telesale"))) == 1


def test_who_is_due_and_contacting_them(world, clock):
    w = world
    rule = _world(w, clock)
    desk = w.ctx_for("receptionist")
    # Nobody's customers: whoever is kept to their own customers does not see them.
    assert recalls.recall_list(w.session, w.ctx_for("telesale"), w.branch_id)["rows"] == []
    for c in w.customers:
        c.assigned_user_id = desk.user_id
    w.session.commit()
    clock.set(vn(16, 30))
    out = recalls.recall_list(w.session, desk, w.branch_id)
    assert out["counts"] == {"todo": 2, "scheduled": 1, "no_consent": 1, "stopped": 1}
    assert [r["full_name"] for r in out["rows"]] == ["Khách 2", "Khách 5"]
    row = out["rows"][0]
    assert row["due_day"] == date(2026, 12, 21) and row["days_overdue"] == -7 and row["state"] == "due"
    assert out["zns_ready"] is False
    with pytest.raises(Forbidden):
        recalls.recall_list(w.session, w.ctx_for("technician"), w.branch_id)

    target = {"customer_id": w.customers[1].id, "rule_id": rule["id"]}
    with pytest.raises(Conflict) as err:
        recalls.send_message(w.session, desk, **target)
    assert err.value.code == "recall_zns_not_configured"
    channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="zns", display_name="ZNS",
                            external_id="OA-ZNS", access_token="zns-token", config=ZNS)
    recalls.send_message(w.session, desk, **target)
    message = w.session.execute(select(OutboundMessage).where(OutboundMessage.kind == "recall")).scalar_one()
    assert message.recipient == "84900000002" and message.status == "pending"
    assert json.loads(message.payload_json)["template_data"] == {
        "ten": "Khách 2", "lan_truoc": "14/12/2026", "den_han": "21/12/2026", "dich_vu": "Chăm sóc da"}
    for customer, code in ((w.customers[1], "recall_sent_today"), (w.customers[0], "recall_no_consent"),
                           (w.customers[2], "recall_scheduled"), (w.customers[3], "recall_stopped")):
        with pytest.raises(Conflict) as err:
            recalls.send_message(w.session, desk, customer_id=customer.id, rule_id=rule["id"])
        assert err.value.code == code
    clock.set(vn(21, 30))  # 21:30: no marketing messages or calls at night
    with pytest.raises(Conflict) as err:
        recalls.send_message(w.session, desk, customer_id=w.customers[4].id, rule_id=rule["id"])
    assert err.value.code == "recall_outside_hours"

    clock.set(datetime(2026, 12, 21, 10, 0, tzinfo=VN))
    with pytest.raises(Conflict) as err:  # no consent: no call either
        recalls.record_contact(w.session, desk, customer_id=w.customers[0].id, rule_id=rule["id"], method="call",
                               result="no_answer")
    assert err.value.code == "recall_no_consent"
    recalls.record_contact(w.session, desk, customer_id=w.customers[0].id, rule_id=rule["id"], method="desk", result="told")
    with pytest.raises(InvalidRequest):
        recalls.record_contact(w.session, desk, customer_id=w.customers[1].id, rule_id=rule["id"], method="call",
                               result="call_back")
    recalls.record_contact(w.session, desk, customer_id=w.customers[1].id, rule_id=rule["id"], method="call",
                           result="call_back", call_back_day=date(2026, 12, 23), note="Đang đi công tác")
    recalls.record_contact(w.session, desk, customer_id=w.customers[4].id, rule_id=rule["id"], method="call",
                           result="opted_out")
    assert w.customers[4].do_not_contact and not w.customers[4].marketing_consent
    out = recalls.recall_list(w.session, desk, w.branch_id)
    row = out["rows"][0]
    assert row["full_name"] == "Khách 2" and row["state"] == "contacted" and row["messages"] == 1
    assert row["last_contact"]["result_text"] == "Hẹn gọi lại" and row["last_contact"]["note"] == "Đang đi công tác"
    assert out["counts"]["stopped"] == 2
    facts = daily_report.build_facts(w.session, w.org_id, date(2026, 12, 21))["branches"][0]["recalls"]
    assert facts == {"to_contact": 0, "waiting_after_contact": 1, "no_consent": 1}

    # Khách 2 books after the call: the results count them; once they come, they are no longer due.
    clock.set(datetime(2026, 12, 22, 9, 0, tzinfo=VN))
    shifts.create_shifts(w.session, w.owner, [{"employee_id": w.employees["Hoa"].id, "start_at": vn(9, day=22),
                                               "end_at": vn(17, day=22)}])
    _done(w, clock, datetime(2026, 12, 22, 10, 0, tzinfo=VN), w.customers[1])
    res = recalls.results(w.session, w.owner, w.branch_id, date(2026, 12, 1), date(2026, 12, 31))
    assert res["reached"] == 3 and res["booked"] == 1 and res["came"] == 1 and res["revenue_vnd"] == 500_000
    assert res["booked_pct"] == 33.3
    assert {m["method"]: m["reached"] for m in res["by_method"]} == {"call": 2, "desk": 1}
    row = next(r for r in recalls.recall_list(w.session, desk, w.branch_id)["rows"] if r["full_name"] == "Khách 2")
    assert row["due_day"] == date(2026, 12, 29) and row["state"] == "due"


def test_background_messages_and_follow_up(world, clock):
    w = world
    rule = _world(w, clock)
    channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="zns", display_name="ZNS",
                            external_id="OA-ZNS", access_token="zns-token", config=ZNS)
    clock.set(vn(16, 30))
    assert recalls.enqueue_due(w.session)["queued"] == 0  # auto_send is off
    recalls.update_rule(w.session, w.owner, rule["id"], auto_send=True, days_before=3, follow_up_days=7)
    assert recalls.enqueue_due(w.session)["queued"] == 0  # due 21/12, first message from 18/12
    clock.set(datetime(2026, 12, 18, 7, 0, tzinfo=VN))
    assert recalls.enqueue_due(w.session) == {"queued": 0, "waiting": 2}  # before 8:00
    clock.set(datetime(2026, 12, 18, 9, 0, tzinfo=VN))
    assert recalls.enqueue_due(w.session)["queued"] == 2  # Khách 2 and Khách 5; not the others
    assert recalls.enqueue_due(w.session)["queued"] == 0
    clock.set(datetime(2026, 12, 27, 9, 0, tzinfo=VN))
    assert recalls.enqueue_due(w.session)["queued"] == 0  # follow-up from 28/12
    clock.set(datetime(2026, 12, 28, 9, 0, tzinfo=VN))
    assert recalls.enqueue_due(w.session)["queued"] == 2
    clock.set(datetime(2027, 1, 20, 9, 0, tzinfo=VN))
    assert recalls.enqueue_due(w.session)["queued"] == 0  # two messages are the most it sends by itself
    contacts = w.session.execute(select(RecallContact)).scalars().all()
    assert len(contacts) == 4 and all(c.user_id is None and c.method == "zns" for c in contacts)


def test_recalls_over_http(world, clock):
    from tests.test_api import API, auth, login

    w = world
    rule = _world(w, clock)
    clock.set(vn(16, 30))
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        owner = auth(login(client, "owner@spa.test"))
        res = client.get(f"{API}/recalls", headers=owner, params={"branch_id": w.branch_id, "view": "no_consent"})
        assert res.status_code == 200 and [r["full_name"] for r in res.json()["rows"]] == ["Khách 1"]
        res = client.post(f"{API}/recalls/contacts", headers=owner, json={
            "customer_id": w.customers[1].id, "rule_id": rule["id"], "method": "call", "result": "booked"})
        assert res.status_code == 201
        res = client.post(f"{API}/recalls/message", headers=owner, json={
            "customer_id": w.customers[4].id, "rule_id": rule["id"]})
        assert res.status_code == 409 and res.json()["error"]["code"] == "recall_zns_not_configured"
        res = client.get(f"{API}/recalls/results", headers=owner,
                         params={"branch_id": w.branch_id, "start": "2026-12-01", "end": "2026-12-31"})
        assert res.json()["reached"] == 1
        res = client.patch(f"{API}/recall-rules/{rule['id']}", headers=owner, json={"is_active": False})
        assert res.json()["is_active"] is False
        assert client.get(f"{API}/recalls", headers=owner, params={"branch_id": w.branch_id}).json()["rows"] == []
