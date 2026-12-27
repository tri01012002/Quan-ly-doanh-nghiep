"""Acceptance Điều 2, the rest: customer codes, duplicates merged with approval (TC-002-04), a lead for someone on file
(TC-002-26), hiding and restoring records (TC-002-19), moving a booking to another branch or person (TC-002-22),
closed accounting periods (TC-002-31)."""

from __future__ import annotations

import json
from datetime import date

import pytest
from sqlalchemy import select

from spa.errors import DomainError
from spa.models import Booking, BookingEvent, Customer
from spa.services import bookings, catalog, customer_lifecycle, employees, expenses, finance, periods, setup, shifts
from tests.conftest import vn
from tests.test_crm_classification import API, client, login, new_customer, spa  # noqa: F401  (fixtures)


def _code(fn):
    with pytest.raises(DomainError) as err:
        fn()
    return err.value.code


def _activities(client, headers, customer_id):
    return [a["body"] for a in client.get(f"{API}/customers/{customer_id}/activities", headers=headers).json()]


# ---- TC-002-04: unique code, duplicates, merge with approval and a trail
def test_duplicates_are_merged_only_with_approval(client, spa):
    desk, manager = spa["reception"], spa["manager"]
    a = new_customer(client, desk, full_name="Trần Văn Bình", phone="0911111111", email="binh@mail.vn")
    b = new_customer(client, desk, full_name="Tran van binh", phone="0911111112", source="zalo",
                     date_of_birth="1990-05-01", interest="Niềng răng")
    assert a["code"].startswith("KH") and a["code"] != b["code"]
    found = client.get(f"{API}/customers", headers=desk, params={"q": b["code"].lower()}).json()
    assert [c["id"] for c in found] == [b["id"]]
    dupes = client.get(f"{API}/customers/{b['id']}/duplicates", headers=desk).json()
    assert [d["id"] for d in dupes] == [a["id"]] and "một chữ số" in dupes[0]["reasons"][0]
    pairs = client.get(f"{API}/customers/duplicates", headers=manager).json()
    assert len(pairs) == 1 and not pairs[0]["pending"]
    assert client.get(f"{API}/customers/duplicates", headers=desk).status_code == 403
    client.post(f"{API}/customers/{b['id']}/activities", headers=desk, json={"body": "Hỏi giá niềng"})

    res = client.post(f"{API}/customers/merge-requests", headers=desk,
                      json={"keep_id": a["id"], "merge_id": b["id"], "reason": "Cùng một người, đổi số"})
    assert res.status_code == 201, res.text
    request_id = res.json()["id"]
    again = client.post(f"{API}/customers/merge-requests", headers=desk,
                        json={"keep_id": a["id"], "merge_id": b["id"], "reason": "lần nữa"})
    assert again.json()["error"]["code"] == "merge_pending"
    # The front desk asks; it cannot approve. Nothing has moved yet.
    assert client.post(f"{API}/customers/merge-requests/{request_id}/approve", headers=desk, json={}).status_code == 403
    assert client.get(f"{API}/customers/{b['id']}", headers=desk).status_code == 200
    pending = client.get(f"{API}/customers/merge-requests", headers=manager).json()
    assert pending[0]["can_approve"] and pending[0]["merge_history"] == {}

    res = client.post(f"{API}/customers/merge-requests/{request_id}/approve", headers=manager, json={"note": "Đã gọi xác nhận"})
    assert res.status_code == 200, res.text
    kept = client.get(f"{API}/customers/{a['id']}", headers=desk).json()
    # Empty details filled from the duplicate, history moved, the duplicate hidden (not deleted) with a link.
    assert kept["date_of_birth"] == "1990-05-01" and kept["interest"] == "Niềng răng" and kept["email"] == "binh@mail.vn"
    history = _activities(client, desk, a["id"])
    assert any("Hỏi giá niềng" in h for h in history) and any(h.startswith("Đã gộp hồ sơ") for h in history)
    assert client.get(f"{API}/customers/{b['id']}", headers=desk).status_code == 404
    assert b["id"] not in [c["id"] for c in client.get(f"{API}/customers", headers=desk).json()]
    hidden = client.get(f"{API}/customers/hidden", headers=manager).json()
    assert hidden[0]["id"] == b["id"] and hidden[0]["merged_into_code"] == a["code"]
    # The old phone number now finds the record kept.
    res = client.post(f"{API}/customers", headers=desk, json={"full_name": "Bình", "phone": "0911111112", "source": "phone"})
    assert res.json()["error"]["details"]["customer_id"] == a["id"]
    done = client.get(f"{API}/customers/merge-requests", headers=manager, params={"status": "approved"}).json()
    assert done[0]["decided_by"] == "Quản lý Hà" and done[0]["moved"]["customer_activities"] >= 1
    assert client.post(f"{API}/customers/{b['id']}/restore", headers=manager).json()["error"]["code"] == "customer_merged"
    # A manager cannot approve their own request (the owner can).
    c = new_customer(client, desk, full_name="Lê Hoa", phone="0922222222", email="hoa@mail.vn")
    d = new_customer(client, desk, full_name="Lê Thị Hoa", phone="0933333333", email="HOA@mail.vn")
    own = client.post(f"{API}/customers/merge-requests", headers=manager,
                      json={"keep_id": c["id"], "merge_id": d["id"], "reason": "Trùng email"}).json()["id"]
    res = client.post(f"{API}/customers/merge-requests/{own}/approve", headers=manager, json={})
    assert res.json()["error"]["code"] == "merge_self_approval"
    res = client.post(f"{API}/customers/merge-requests/{own}/reject", headers=spa["owner"], json={"note": "Hai chị em"})
    assert res.json()["status"] == "rejected"
    changes = client.get(f"{API}/config-changes", headers=spa["owner"], params={"entity_type": "customer_merge"}).json()
    assert {c["action"] for c in changes} >= {"create", "update"}


# ---- TC-002-26: a lead whose phone is on file goes to that customer, no second record
def test_lead_for_existing_customer_is_kept_on_that_record(client, spa):
    desk = spa["reception"]
    old = new_customer(client, desk, full_name="Phạm Thu", phone="0944444444", source="walk_in")
    res = client.post(f"{API}/customers", headers=desk,
                      json={"full_name": "Chị Thu", "phone": "0944 444 444", "source": "facebook"})
    details = res.json()["error"]["details"]
    assert res.status_code == 409 and details["customer_id"] == old["id"] and details["code"] == old["code"]
    res = client.post(f"{API}/customers/{old['id']}/lead", headers=desk,
                      json={"full_name": "Chị Thu", "source": "facebook", "interest": "Tẩy trắng răng"})
    assert res.status_code == 200, res.text
    assert res.json()["source"] == "walk_in"  # where they first came from is kept
    assert res.json()["interest"] == "Tẩy trắng răng"
    assert len(client.get(f"{API}/customers", headers=desk, params={"q": "0944444444"}).json()) == 1
    assert any("Lead mới từ Facebook" in h and "Chị Thu" in h for h in _activities(client, desk, old["id"]))
    # A hidden record comes back with the new lead instead of a refusal on the phone number.
    client.post(f"{API}/customers/{old['id']}/delete", headers=spa["owner"], json={"reason": "Khách nhập nhầm"})
    res = client.post(f"{API}/customers", headers=desk, json={"full_name": "Thu", "phone": "0944444444", "source": "zalo"})
    assert res.json()["error"]["details"]["hidden"] is True
    client.post(f"{API}/customers/{old['id']}/lead", headers=desk, json={"source": "zalo"})
    assert client.get(f"{API}/customers/{old['id']}", headers=desk).json()["hidden"] is False


# ---- TC-002-19: hide and restore; never a hard delete
def test_customer_records_are_hidden_and_restored(world, clock):
    w = world
    clock.set(vn(8))
    manager, desk = w.ctx_for("manager"), w.ctx_for("receptionist")
    blank, regular = w.customers[0], w.customers[1]
    assert _code(lambda: customer_lifecycle.hide(w.session, desk, blank.id, "Nhập nhầm")) == "permission_denied"
    assert _code(lambda: customer_lifecycle.hide(w.session, w.ctx_for("manager"), blank.id, "Nhập nhầm")) == "permission_denied"
    assert _code(lambda: customer_lifecycle.hide(w.session, w.owner, blank.id, "")) == "delete_reason_required"
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=regular.id,
                                         service_id=w.facial.id, start_at=vn(10), idempotency_key=w.key())
    assert _code(lambda: customer_lifecycle.hide(w.session, w.owner, regular.id, "Khách xin xóa")) == "customer_has_bookings"
    customer_lifecycle.hide(w.session, w.owner, blank.id, "Nhập nhầm")
    assert blank.id not in [c.id for c in customer_lifecycle.customers.search_customers(w.session, manager)]
    assert _code(lambda: bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=blank.id,
                                                 service_id=w.facial.id, start_at=vn(11), idempotency_key=w.key())) == "not_found"
    # With history: the visit, its money and the record all stay; only hidden.
    bookings.check_in(w.session, w.owner, booking.id)
    bookings.complete(w.session, w.owner, booking.id)
    assert _code(lambda: customer_lifecycle.hide(w.session, w.owner, regular.id, "Khách xin ngừng")) == "customer_has_balance"
    finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=regular.id, amount_vnd=500_000,
                           method="cash")
    customer_lifecycle.hide(w.session, w.owner, regular.id, "Khách xin ngừng chăm sóc")
    assert w.session.get(Booking, booking.id).customer_id == regular.id
    listed = {c["id"]: c for c in customer_lifecycle.hidden(w.session, manager)}
    assert listed[regular.id]["history"]["bookings"] == 1 and listed[blank.id]["history"] == {}
    customer_lifecycle.restore(w.session, manager, regular.id)
    assert w.session.get(Customer, regular.id).deleted_at is None
    assert _code(lambda: customer_lifecycle.restore(w.session, manager, regular.id)) == "customer_not_hidden"


# ---- TC-002-22: move a booking to another branch or person
def test_booking_moves_to_another_branch_with_checks_and_history(world, clock):
    w = world
    clock.set(vn(8))
    b2 = setup.create_branch(w.session, w.owner, name="Sơn Trà", timezone="Asia/Ho_Chi_Minh", address="12 Ngô Quyền",
                             phone="0236111111")
    catalog.create_resource(w.session, w.owner, branch_id=b2.id, name="Phòng A", resource_type="room")
    lan = employees.create_employee(w.session, w.owner, branch_id=b2.id, code="KTV09", full_name="Lan Anh",
                                    department="technician")
    employees.set_skills(w.session, w.owner, lan.id, [(w.facial.id, 2)])
    shifts.create_shifts(w.session, w.owner, [{"employee_id": lan.id, "start_at": vn(9), "end_at": vn(17)}])
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                         service_id=w.facial.id, start_at=vn(10), idempotency_key=w.key())
    # The other branch's only room is taken at 11:00: refused, the booking stays where it was.
    bookings.create_booking(w.session, w.owner, branch_id=b2.id, customer_id=w.customers[1].id,
                            service_id=w.facial.id, start_at=vn(11), idempotency_key=w.key())
    code = _code(lambda: bookings.reschedule(w.session, w.owner, booking.id, expected_version=booking.version,
                                             start_at=vn(11), branch_id=b2.id))
    assert code == "resource_unavailable"
    assert w.session.get(Booking, booking.id).branch_id == w.branch_id
    # Someone not trained for the service: refused.
    assert _code(lambda: bookings.reschedule(w.session, w.owner, booking.id, expected_version=booking.version,
                                             start_at=vn(14), branch_id=b2.id,
                                             employee_id=w.employees["Hoa"].id)) == "employee_not_qualified"
    moved = bookings.reschedule(w.session, w.owner, booking.id, expected_version=booking.version, start_at=vn(14),
                                branch_id=b2.id, employee_id=lan.id, reason="Khách ở gần Sơn Trà")
    assert (moved.branch_id, moved.employee_id) == (b2.id, lan.id)
    event = w.session.execute(select(BookingEvent).where(BookingEvent.booking_id == booking.id,
                                                         BookingEvent.event_type == "moved_branch")).scalar_one()
    details = json.loads(event.details_json)
    assert details["old"]["branch_id"] == w.branch_id and details["new"]["branch_id"] == b2.id
    assert details["reason"] == "Khách ở gần Sơn Trà"
    # Back to the first branch, another technician the same day.
    again = bookings.reschedule(w.session, w.owner, booking.id, expected_version=moved.version, start_at=vn(15),
                                branch_id=w.branch_id, employee_id=w.employees["Mai"].id)
    assert again.branch_id == w.branch_id and again.employee_id == w.employees["Mai"].id
    # A branch without the service's model is refused.
    apec = setup.create_branch(w.session, w.owner, name="APEC", timezone="Asia/Ho_Chi_Minh", address="APEC Mandala",
                               phone="0236222222", business_models=["dental"])
    assert _code(lambda: bookings.reschedule(w.session, w.owner, booking.id, expected_version=again.version,
                                             start_at=vn(15), branch_id=apec.id)) == "service_not_offered_at_branch"


# ---- TC-002-31: closed periods
def test_closed_period_blocks_changes_for_everyone(world, clock):
    w = world
    clock.set(vn(10))
    manager = w.ctx_for("manager")
    customer = w.customers[0]
    payment = finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id,
                                     amount_vnd=500_000, method="bank_transfer")
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id,
                                         service_id=w.facial.id, start_at=vn(11), idempotency_key=w.key())
    clock.set(vn(11, 10))
    bookings.check_in(w.session, w.owner, booking.id)
    bookings.complete(w.session, w.owner, booking.id)
    clock.set(vn(9, day=16))
    # Excel: closing the books is the chief accountant's (and the owner's), never a manager's.
    assert _code(lambda: periods.set_lock(w.session, manager, date(2026, 12, 14), None)) == "permission_denied"
    assert _code(lambda: periods.set_lock(w.session, w.owner, date(2026, 12, 16), None)) == "period_lock_future"
    periods.set_lock(w.session, w.owner, date(2026, 12, 14), "Khóa sổ ngày 14")
    for ctx in (manager, w.owner):
        assert _code(lambda ctx=ctx: finance.void_payment(w.session, ctx, payment.id, "Nhầm")) == "period_locked"
        assert _code(lambda ctx=ctx: bookings.set_charged(w.session, ctx, booking.id, 400_000)) == "period_locked"
    assert _code(lambda: expenses.record_expense(
        w.session, w.owner, branch_id=w.branch_id, category="other", description="Điện tháng trước",
        amount_vnd=100_000, method="bank_transfer", paid_on=date(2026, 12, 14))) == "period_locked"
    # Today is open; the approved path (refund request → approval) still works, dated today.
    request = finance.request_refund(w.session, w.ctx_for("accountant"), branch_id=w.branch_id, customer_id=customer.id,
                                     amount_vnd=100_000, method="bank_transfer", reason="Khách đổi ý")
    refund = finance.approve_refund(w.session, w.ctx_for("chief_accountant"), request.id)
    assert refund.kind == "refund"
    # Reopening needs a reason, is kept, then the change is possible.
    assert _code(lambda: periods.set_lock(w.session, w.owner, None, "")) == "period_unlock_reason_required"
    state = periods.set_lock(w.session, w.owner, date(2026, 12, 13), "Sửa giá lượt ngày 14 theo biên bản")
    assert [e["action"] for e in state["events"]] == ["unlock", "lock"]
    bookings.set_charged(w.session, manager, booking.id, 400_000)
