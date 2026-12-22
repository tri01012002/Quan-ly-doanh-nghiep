"""Commission: which rate applies, the amount it is calculated on, who sees what, closing a month."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import BookingEvent, ConfigChange
from spa.services import bookings, commissions, setup
from spa.tenancy import resolve_context
from tests.conftest import vn

MONTH = "2026-12"


@pytest.fixture(autouse=True)
def _when_done(world):
    """These tests are about rates on the amount charged: commission when the service is done (the other basis,
    on payment, is in tests/test_commission_policy.py)."""
    commissions.set_basis(world.session, world.owner, "charged")


def _book(w, start, customer, service=None, **kwargs):
    booking, _ = bookings.create_booking(w.session, kwargs.pop("ctx", w.owner), branch_id=w.branch_id,
                                         customer_id=w.customers[customer].id,
                                         service_id=(service or w.facial).id, start_at=start,
                                         idempotency_key=w.key(), **kwargs)
    return booking


def _done(w, ctx, booking, charged=None):
    bookings.check_in(w.session, w.owner, booking.id)
    return bookings.complete(w.session, ctx, booking.id, charged_vnd=charged)


def _rates(w):
    s, o = w.session, w.owner
    commissions.set_rule(s, o, role="performer", kind="percent", percent=10)
    commissions.set_rule(s, o, role="seller", kind="fixed", amount_vnd=20_000)
    commissions.set_rule(s, o, role="performer", kind="percent", percent=15, service_id=w.facial.id)
    commissions.set_rule(s, o, role="performer", kind="percent", percent=20, service_id=w.laser.id,
                         employee_id=w.employees["Mai"].id)


def test_most_specific_rate_wins_on_the_amount_charged(world, clock):
    w = world
    _rates(w)
    hoa, mai = w.employees["Hoa"], w.employees["Mai"]
    telesale = w.ctx_for("telesale", w.employees["Tuấn"])
    reception = w.ctx_for("receptionist", w.employees["Lan"])
    facial = _book(w, vn(9), 0, employee_id=hoa.id, ctx=telesale)        # sold by Tuấn
    laser_mai = _book(w, vn(11), 1, service=w.laser, employee_id=mai.id)
    laser_hoa = _book(w, vn(13), 2, service=w.laser, employee_id=hoa.id)
    cancelled = _book(w, vn(15), 3, employee_id=mai.id)
    _book(w, vn(16), 4, employee_id=hoa.id)                                 # still confirmed
    clock.set(vn(15, 30))
    _done(w, reception, facial, charged=400_000)                           # 20% new-customer discount
    _done(w, reception, laser_mai)
    _done(w, reception, laser_hoa)
    bookings.cancel(w.session, w.owner, cancelled.id, reason=None)

    report = commissions.statement(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    lines = {(l["booking_id"], l["role"]): l for l in report["lines"]}
    assert len(lines) == 4
    assert lines[(facial.id, "performer")]["commission_vnd"] == 60_000      # facial rate 15% of 400.000
    assert lines[(facial.id, "performer")]["rule_scope"] == "service"
    assert lines[(facial.id, "performer")]["base_vnd"] == 400_000
    assert lines[(facial.id, "seller")]["commission_vnd"] == 20_000         # default fixed
    assert lines[(laser_mai.id, "performer")]["commission_vnd"] == 240_000  # Mai's own laser rate 20%
    assert lines[(laser_mai.id, "performer")]["rule_scope"] == "employee_service"
    assert lines[(laser_hoa.id, "performer")]["commission_vnd"] == 120_000  # default 10%
    people = {e["full_name"]: e for e in report["employees"]}
    assert people["Hoa"]["total_vnd"] == 180_000 and people["Hoa"]["services"] == 2
    assert people["Tuấn"]["seller_vnd"] == 20_000 and people["Tuấn"]["sold"] == 1
    assert report["total_vnd"] == 440_000
    assert report["status"] == "open" and report["unresolved_bookings"] == 1 and not report["month_over"]

    # Staff see only their own lines, whatever they ask for.
    mine = commissions.statement(w.session, telesale, branch_id=w.branch_id, month=MONTH,
                                 employee_id=hoa.id)
    assert [(l["employee_name"], l["role"]) for l in mine["lines"]] == [("Tuấn", "seller")]
    assert mine["total_vnd"] == 20_000


def test_no_rate_earns_nothing_but_is_shown(world, clock):
    w = world
    booking = _book(w, vn(9), 0, employee_id=w.employees["Hoa"].id)
    clock.set(vn(11))
    _done(w, w.owner, booking)
    report = commissions.statement(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    assert report["employees"][0]["missing_rate"] == 1 and report["total_vnd"] == 0


def test_amount_charged_is_entered_by_the_front_desk(world, clock):
    w = world
    commissions.set_rule(w.session, w.owner, role="performer", kind="percent", percent=10)
    hoa = w.employees["Hoa"]
    tech = w.ctx_for("technician", hoa)
    reception = w.ctx_for("receptionist", w.employees["Lan"])
    booking = _book(w, vn(9), 0, employee_id=hoa.id)
    other = _book(w, vn(11), 1, employee_id=hoa.id)
    clock.set(vn(10, 30))
    bookings.check_in(w.session, w.owner, booking.id)
    with pytest.raises(Forbidden) as err:
        bookings.complete(w.session, tech, booking.id, charged_vnd=900_000)  # their commission depends on it
    assert err.value.code == "charged_by_front_desk"
    bookings.complete(w.session, tech, booking.id)
    with pytest.raises(Forbidden):
        bookings.set_charged(w.session, tech, booking.id, 900_000)
    with pytest.raises(Conflict) as err:
        bookings.set_charged(w.session, reception, other.id, 400_000)
    assert err.value.code == "not_completed"
    with pytest.raises(InvalidRequest):
        bookings.set_charged(w.session, reception, booking.id, -1)

    bookings.set_charged(w.session, reception, booking.id, 450_000)
    assert booking.charged_vnd == 450_000
    event = w.session.execute(select(BookingEvent).where(BookingEvent.booking_id == booking.id,
                                                         BookingEvent.event_type == "charged")).scalar_one()
    assert '"previous": 500000' in event.details_json
    report = commissions.statement(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    assert report["total_vnd"] == 45_000


def test_closing_a_month_freezes_it(world, clock):
    w = world
    commissions.set_rule(w.session, w.owner, role="performer", kind="percent", percent=10)
    done = _book(w, vn(9), 0, employee_id=w.employees["Hoa"].id)
    forgotten = _book(w, vn(11), 1, employee_id=w.employees["Mai"].id)
    clock.set(vn(10, 30))
    _done(w, w.owner, done)
    with pytest.raises(Conflict) as err:
        commissions.close_month(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    assert err.value.code == "month_not_over"

    clock.set(vn(9, day=2).replace(year=2027, month=1))
    with pytest.raises(Conflict) as err:
        commissions.close_month(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    assert (err.value.code, err.value.details) == ("month_has_open_bookings", {"count": 1})
    bookings.mark_no_show(w.session, w.owner, forgotten.id)
    accountant = w.ctx_for("accountant")
    closed = commissions.close_month(w.session, accountant, branch_id=w.branch_id, month=MONTH)
    assert closed["status"] == "closed" and closed["total_vnd"] == 50_000 and closed["closed_by"]

    # Later changes no longer move a closed month.
    commissions.set_rule(w.session, w.owner, role="performer", kind="percent", percent=30)
    assert commissions.statement(w.session, w.owner, branch_id=w.branch_id, month=MONTH)["total_vnd"] == 50_000
    with pytest.raises(Conflict) as err:
        bookings.set_charged(w.session, w.owner, done.id, 100_000)
    assert err.value.code == "commission_month_closed"
    with pytest.raises(Conflict):
        commissions.close_month(w.session, w.owner, branch_id=w.branch_id, month=MONTH)

    manager = w.ctx_for("manager")
    with pytest.raises(Forbidden):
        commissions.reopen_month(w.session, manager, branch_id=w.branch_id, month=MONTH, reason="Sai tỷ lệ")
    with pytest.raises(InvalidRequest) as err:  # a closed month is not reopened without saying why
        commissions.reopen_month(w.session, w.owner, branch_id=w.branch_id, month=MONTH)
    assert err.value.code == "reopen_reason_required"
    reopened = commissions.reopen_month(w.session, w.owner, branch_id=w.branch_id, month=MONTH, reason="Sai tỷ lệ")
    assert reopened["status"] == "open" and reopened["total_vnd"] == 150_000  # now follows the new 30%

    log = [(c.entity_type, c.action) for c in w.session.execute(
        select(ConfigChange).where(ConfigChange.entity_type.like("commission%")).order_by(ConfigChange.id)).scalars()]
    assert log == [("commission_rule", "create"), ("commission_month", "create"),
                   ("commission_rule", "update"), ("commission_month", "update"), ("commission_month", "delete")]


def test_rate_validation_and_who_may_change_rates(world):
    w = world
    with pytest.raises(InvalidRequest) as err:
        commissions.set_rule(w.session, w.owner, role="performer", kind="percent", percent=10.555)
    assert err.value.code == "invalid_percent"
    with pytest.raises(InvalidRequest):
        commissions.set_rule(w.session, w.owner, role="seller", kind="fixed")
    with pytest.raises(InvalidRequest):
        commissions.parse_month("2026-13")

    # Setting the same scope again replaces the rate instead of adding a second one.
    commissions.set_rule(w.session, w.owner, role="seller", kind="percent", percent=5)
    commissions.set_rule(w.session, w.owner, role="seller", kind="fixed", amount_vnd=30_000)
    rules = commissions.list_rules(w.session, w.owner)
    assert [(r["kind"], r["percent"], r["amount_vnd"]) for r in rules] == [("fixed", None, 30_000)]

    # A manager limited to one branch: their own staff's rates only, not the shared ones.
    second = setup.create_branch(w.session, w.owner, name="Quận 3", timezone="Asia/Ho_Chi_Minh", address=None,
                                 phone=None)
    user = setup.create_staff_account(w.session, w.owner, email="m3@spa.test", full_name="QL Q3",
                                      password="Spa-test-pass-26", role="manager", branch_id=second.id,
                                      employee_id=None)
    branch_manager = resolve_context(w.session, user.id, None)
    with pytest.raises(Forbidden):
        commissions.set_rule(w.session, branch_manager, role="performer", kind="percent", percent=50)
    with pytest.raises(Forbidden):
        commissions.set_rule(w.session, branch_manager, role="performer", kind="percent", percent=50,
                             employee_id=w.employees["Hoa"].id)  # Hoa works at Quận 1
    with pytest.raises(Forbidden):
        commissions.list_rules(w.session, w.ctx_for("technician", w.employees["Hoa"]))


def test_commission_over_http(world, clock):
    from fastapi.testclient import TestClient

    from spa.main import create_app
    from tests.test_api import API, auth, login

    w = world
    booking = _book(w, vn(9), 0, employee_id=w.employees["Hoa"].id)
    clock.set(vn(10, 30))
    bookings.check_in(w.session, w.owner, booking.id)
    with TestClient(create_app()) as client:
        owner = auth(login(client, "owner@spa.test"))
        res = client.put(f"{API}/commission-rules", headers=owner,
                         json={"role": "performer", "kind": "percent", "percent": 12.5})
        assert res.status_code == 200 and res.json()["percent"] == 12.5, res.text
        assert client.put(f"{API}/commission-rules", headers=owner,
                          json={"role": "boss", "kind": "percent", "percent": 1}).status_code == 422
        res = client.post(f"{API}/bookings/{booking.id}/complete", headers=owner, json={"charged_vnd": 400_000})
        assert res.status_code == 200 and res.json()["charged_vnd"] == 400_000, res.text
        res = client.post(f"{API}/bookings/{booking.id}/charged", headers=owner, json={"charged_vnd": 480_000})
        assert res.status_code == 200 and res.json()["charged_vnd"] == 480_000
        report = client.get(f"{API}/commissions", headers=owner, params={"branch_id": w.branch_id, "month": MONTH})
        assert report.json()["total_vnd"] == 60_000 and report.json()["lines"][0]["service_name"] == "Chăm sóc da"
        res = client.post(f"{API}/commissions/close", headers=owner, json={"branch_id": w.branch_id, "month": MONTH})
        assert res.status_code == 409 and res.json()["error"]["code"] == "month_not_over"
        rule_id = client.get(f"{API}/commission-rules", headers=owner).json()[0]["id"]
        assert client.delete(f"{API}/commission-rules/{rule_id}", headers=owner).status_code == 204
        # Completing without a body still works (list price).
        other = _book(w, vn(11), 1, employee_id=w.employees["Mai"].id)
        clock.set(vn(12, 30))
        bookings.check_in(w.session, w.owner, other.id)
        res = client.post(f"{API}/bookings/{other.id}/complete", headers=owner)
        assert res.status_code == 200 and res.json()["charged_vnd"] is None
        # Assistant and customer care / collaborator credited on the booking.
        mai, tuan = w.employees["Mai"].id, w.employees["Tuấn"].id
        res = client.post(f"{API}/bookings/{booking.id}/people", headers=owner,
                          json={"assistant_employee_id": tuan, "sales_employee_id": tuan})
        assert res.status_code == 200 and res.json()["assistant_employee_id"] == tuan, res.text
        res = client.post(f"{API}/bookings/{booking.id}/people", headers=owner, json={"assistant_employee_id": None})
        assert res.json()["assistant_employee_id"] is None and res.json()["sales_employee_id"] == tuan  # left out: kept
        res = client.post(f"{API}/bookings/{other.id}/people", headers=owner, json={"assistant_employee_id": mai})
        assert res.status_code == 422 and res.json()["error"]["code"] == "assistant_is_performer"


def test_assistant_and_customer_care_earn_and_come_off_the_service_profit(world, clock):
    from spa.services import profit

    w = world
    s, o = w.session, w.owner
    commissions.set_rule(s, o, role="performer", kind="percent", percent=10)
    commissions.set_rule(s, o, role="assistant", kind="percent", percent=3)
    commissions.set_rule(s, o, role="seller", kind="fixed", amount_vnd=20_000)
    hoa, mai, lan, tuan = (w.employees[n] for n in ("Hoa", "Mai", "Lan", "Tuấn"))
    tech = w.ctx_for("technician", hoa)
    reception = w.ctx_for("receptionist", lan)
    first = _book(w, vn(9), 0, employee_id=hoa.id)
    second = _book(w, vn(11), 1, employee_id=hoa.id)
    clock.set(vn(12, 30))
    bookings.check_in(s, o, first.id)
    bookings.check_in(s, o, second.id)
    with pytest.raises(InvalidRequest) as err:
        bookings.complete(s, reception, first.id, assistant_employee_id=hoa.id)  # the performer is not their own assistant
    assert err.value.code == "assistant_is_performer"
    s.rollback()
    bookings.complete(s, reception, first.id, charged_vnd=400_000, assistant_employee_id=mai.id,
                      sales_employee_id=tuan.id)
    # The performer completing their own booking cannot credit others: the front desk records it afterwards.
    bookings.complete(s, tech, second.id, assistant_employee_id=mai.id)
    assert second.assistant_employee_id is None
    bookings.set_people(s, reception, second.id, assistant_employee_id=mai.id)
    with pytest.raises(Forbidden):
        bookings.set_people(s, tech, second.id, sales_employee_id=tuan.id)
    events = [e.event_type for e in s.execute(select(BookingEvent).where(BookingEvent.booking_id == second.id)).scalars()]
    assert "people" in events

    report = commissions.statement(s, o, branch_id=w.branch_id, month=MONTH)
    people = {e["full_name"]: e for e in report["employees"]}
    assert people["Mai"]["assistant_vnd"] == 12_000 + 15_000 and people["Mai"]["assisted"] == 2  # 3% of 400k and 500k
    assert people["Tuấn"]["seller_vnd"] == 20_000
    assert people["Hoa"]["performer_vnd"] == 40_000 + 50_000
    assert report["total_vnd"] == 90_000 + 27_000 + 20_000

    # Real profit of the service = price − materials − lab − doctor/technician − assistant − customer care.
    result = profit.report(s, o, w.branch_id, vn(9).date(), vn(9).date())
    facial = next(r for r in result["services"] if r["service_id"] == w.facial.id)
    assert (facial["commission_performer_vnd"], facial["commission_assistant_vnd"],
            facial["commission_seller_vnd"]) == (90_000, 27_000, 20_000)
    assert facial["gross_profit_vnd"] == (facial["revenue_vnd"] - facial["materials_vnd"] - facial["lab_vnd"]
                                          - 90_000 - 27_000 - 20_000)
    assert (result["commission_performer_vnd"], result["commission_assistant_vnd"],
            result["commission_seller_vnd"]) == (90_000, 27_000, 20_000)
