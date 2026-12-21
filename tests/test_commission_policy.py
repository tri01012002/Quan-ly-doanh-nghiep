"""The dental commission policy (21/12/2026): commission on what the customer paid ("khách thanh toán bao nhiêu trích
bấy nhiêu"), tư vấn / điều trị on revenue less cost by group (Trụ, niềng / Nha tổng quát, sứ), dẫn khách on revenue
(probation 2.5%, official tiered by the month's total). See spa/services/commission_policy.py.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from spa.errors import Forbidden, InvalidRequest
from spa.main import create_app
from spa.models import Organization
from spa.services import (
    bookings,
    catalog,
    commission_policy,
    commissions,
    employees,
    expenses,
    finance,
    inventory,
    shifts,
)
from tests.conftest import vn
from tests.test_api import API, auth, login

DEC, JAN = "2026-12", "2027-01"


def _dental(w, code, name, price):
    if not hasattr(w, "clock"):
        raise AssertionError("set w.clock first")
    service = catalog.create_service(w.session, w.owner, code=code, name=name, category="dental",
                                     duration_minutes=30, price_vnd=price, resource_types=[])
    w.extra = [*getattr(w, "extra", []), service.id]
    for person in ("Hoa", "Mai"):  # set_skills replaces the whole list
        employees.set_skills(w.session, w.owner, w.employees[person].id,
                             [(w.facial.id, 2), (w.laser.id, 1)] + [(sid, 1) for sid in w.extra])
    return service


def _done(w, service, customer, hour, performer="Hoa", charged=None, staff=None):
    """A booking at ``hour`` on December 14, done; the clock is then just after its start."""
    w.clock.set(vn(hour) - timedelta(minutes=30))
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id,
                                         customer_id=w.customers[customer].id, service_id=service.id,
                                         start_at=vn(hour), employee_id=w.employees[performer].id,
                                         idempotency_key=w.key())
    w.clock.set(vn(hour, 5))
    bookings.check_in(w.session, w.owner, booking.id)
    booking = bookings.complete(w.session, w.owner, booking.id, charged_vnd=charged)
    if staff:
        commissions.set_booking_staff(w.session, w.owner, booking.id, staff)
    return booking


def _pay(w, customer, amount, **kwargs):
    return finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                                  amount_vnd=amount, method="cash", allow_duplicate=True, **kwargs)


def _lines(w, month):
    report = commissions.statement(w.session, w.owner, branch_id=w.branch_id, month=month)
    return report, {(l["booking_id"], l["role"], l["employee_name"]): l for l in report["lines"]}


def test_policy_rates_by_group_on_revenue_less_cost(world, clock):
    """Tư vấn 1.5% / 2.5%, phụ tá 7.5% / 2.5%, bác sĩ 15% / 5% of (revenue − materials − lab); massage: no rate."""
    w = world
    w.clock = clock
    clock.set(vn(8))
    implant = _dental(w, "IMP", "Cấy ghép Implant", 20_000_000)
    crown = _dental(w, "SU", "Bọc răng sứ", 4_000_000)
    done = commission_policy.apply_dental(w.session, w.owner)
    assert "Dịch vụ Cấy ghép Implant (IMP) → nhóm Trụ, niềng" in done
    assert "Dịch vụ Bọc răng sứ (SU) → nhóm Nha tổng quát, sứ" in done
    assert len([d for d in done if d.startswith("Mức")]) == 10
    assert commission_policy.apply_dental(w.session, w.owner) == []  # a second run changes nothing
    assert (w.session.get(type(implant), implant.id).commission_group, crown.commission_group) == (
        "Trụ, niềng", "Nha tổng quát, sứ")

    # The implant's cost: 2.000.000 of materials used for it (net of what was put back).
    dealer = expenses.create_supplier(w.session, w.owner, name="Đại lý")
    screw = inventory.create_material(w.session, w.owner, code="TRU", name="Trụ implant", unit="cái")
    inventory.receive_goods(w.session, w.owner, branch_id=w.branch_id, supplier_id=dealer.id,
                            lines=[{"material_id": screw.id, "quantity": 5, "unit_cost_vnd": 1_000_000}])
    inventory.set_norms(w.session, w.owner, implant.id, [{"material_id": screw.id, "quantity": 2}])

    staff = [{"role": "performer", "employee_id": w.employees["Hoa"].id},
             {"role": "assistant", "employee_id": w.employees["Mai"].id},
             {"role": "seller", "employee_id": w.employees["Lan"].id}]
    a = _done(w, implant, 0, 9, staff=staff)
    b = _done(w, crown, 1, 10, staff=staff)
    massage = _done(w, w.facial, 2, 11)
    _pay(w, 0, 20_000_000)
    _pay(w, 1, 4_000_000)
    _pay(w, 2, 500_000)

    report, lines = _lines(w, DEC)
    margin = 20_000_000 - 2_000_000
    implant_lines = {r: lines[(a.id, r, n)] for r, n in (("performer", "Hoa"), ("assistant", "Mai"), ("seller", "Lan"))}
    assert implant_lines["performer"]["cost_vnd"] == 2_000_000
    assert implant_lines["performer"]["basis"] == "margin" and implant_lines["performer"]["rule_scope"] == "group"
    assert [implant_lines[r]["commission_vnd"] for r in ("performer", "assistant", "seller")] == [
        margin * 15 // 100, margin * 75 // 1000, margin * 15 // 1000]  # 2.700.000 / 1.350.000 / 270.000
    assert [lines[(b.id, r, n)]["commission_vnd"] for r, n in (("performer", "Hoa"), ("assistant", "Mai"),
                                                                 ("seller", "Lan"))] == [200_000, 100_000, 100_000]
    facial = lines[(massage.id, "performer", "Hoa")]
    assert facial["rule_scope"] is None and facial["commission_vnd"] == 0  # massage / spa: no rate given yet
    hoa = next(e for e in report["employees"] if e["full_name"] == "Hoa")
    assert hoa["missing_rate"] == 1 and hoa["performer_vnd"] == 2_700_000 + 200_000

    # A rate for one service still beats its group.
    commissions.set_rule(w.session, w.owner, role="performer", kind="percent", percent=10, service_id=implant.id,
                         base="margin")
    _, lines = _lines(w, DEC)
    assert lines[(a.id, "performer", "Hoa")]["commission_vnd"] == 1_800_000
    assert lines[(a.id, "performer", "Hoa")]["rule_scope"] == "service"


def test_commission_follows_what_the_customer_pays(world, clock):
    """Trả bao nhiêu trích bấy nhiêu: a 4.000.000 crown paid 1.000.000 in December and the rest in January earns a
    quarter in December, three quarters in January; money given back makes a negative line in its month."""
    w = world
    w.clock = clock
    clock.set(vn(8))
    crown = _dental(w, "SU", "Bọc răng sứ", 4_000_000)
    commission_policy.apply_dental(w.session, w.owner)
    booking = _done(w, crown, 0, 9)  # Hoa did it; 5% of 4.000.000 (no cost) = 200.000 once paid in full
    report, lines = _lines(w, DEC)
    line = lines[(booking.id, "performer", "Hoa")]
    assert (line["paid_vnd"], line["base_vnd"], line["commission_vnd"]) == (0, 0, 0)  # nothing paid: nothing yet
    assert report["employees"][0]["services"] == 1 and report["basis"] == "paid"

    _pay(w, 0, 1_000_000)
    _, lines = _lines(w, DEC)
    line = lines[(booking.id, "performer", "Hoa")]
    assert (line["paid_vnd"], line["base_vnd"], line["commission_vnd"]) == (1_000_000, 1_000_000, 50_000)

    clock.set(vn(10) + timedelta(days=25))  # January 8
    _pay(w, 0, 3_000_000)
    january, lines = _lines(w, JAN)
    line = lines[(booking.id, "performer", "Hoa")]
    assert (line["paid_vnd"], line["commission_vnd"], line["earlier"]) == (3_000_000, 150_000, True)
    hoa = january["employees"][0]
    assert (hoa["adjustments_vnd"], hoa["services"], hoa["total_vnd"]) == (150_000, 0, 150_000)
    assert _lines(w, DEC)[0]["total_vnd"] == 50_000  # December keeps its quarter

    # January: 1.000.000 given back for the crown -> a negative line in January, December untouched.
    finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                           amount_vnd=1_000_000, method="cash", kind="refund", booking_id=booking.id)
    january, lines = _lines(w, JAN)
    assert lines[(booking.id, "performer", "Hoa")]["commission_vnd"] == 100_000  # 150.000 − 50.000
    assert _lines(w, DEC)[0]["total_vnd"] == 50_000

    # Closing December freezes it; payment figures are kept on the lines.
    clock.set(vn(10) + timedelta(days=26))
    closed = commissions.close_month(w.session, w.owner, branch_id=w.branch_id, month=DEC)
    assert closed["status"] == "closed" and closed["total_vnd"] == 50_000
    assert closed["lines"][0]["paid_vnd"] == 1_000_000 and closed["lines"][0]["basis"] == "margin"


def test_money_waits_for_the_work_and_goes_to_the_oldest_unpaid(world, clock):
    """A deposit for a booking earns nothing until the service is done; money not tied to anything pays the oldest
    work first; a payment for a booking goes to it."""
    w = world
    w.clock = clock
    clock.set(vn(8))
    crown = _dental(w, "SU", "Bọc răng sứ", 1_000_000)
    filling = _dental(w, "TRAM", "Trám răng", 500_000)
    commission_policy.apply_dental(w.session, w.owner)
    shift_day = vn(9) + timedelta(days=21)
    shifts.create_shifts(w.session, w.owner, [{"employee_id": w.employees["Mai"].id, "start_at": shift_day,
                                               "end_at": shift_day + timedelta(hours=8)}])
    later, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                       service_id=filling.id, start_at=vn(9) + timedelta(days=21),
                                       employee_id=w.employees["Mai"].id, idempotency_key=w.key())
    _pay(w, 0, 500_000, booking_id=later.id)  # deposit for January's filling
    first = _done(w, crown, 0, 9)                # Hoa, 1.000.000
    second = _done(w, filling, 0, 10, "Mai")     # Mai, 500.000
    _pay(w, 0, 1_200_000)                        # not tied: the crown (oldest) then 200.000 of the filling
    _, lines = _lines(w, DEC)
    assert lines[(first.id, "performer", "Hoa")]["paid_vnd"] == 1_000_000
    assert lines[(second.id, "performer", "Mai")]["paid_vnd"] == 200_000
    assert lines[(second.id, "performer", "Mai")]["commission_vnd"] == 10_000  # 5% of 200.000
    assert all(l["booking_id"] != later.id for l in commissions.statement(
        w.session, w.owner, branch_id=w.branch_id, month=DEC)["lines"])  # the deposit waits

    # January: the deposited filling is done; its deposit now counts, in January.
    clock.set(shift_day + timedelta(hours=1))
    bookings.check_in(w.session, w.owner, later.id)
    bookings.complete(w.session, w.owner, later.id)
    _, lines = _lines(w, JAN)
    assert lines[(later.id, "performer", "Mai")]["paid_vnd"] == 500_000
    assert lines[(later.id, "performer", "Mai")]["commission_vnd"] == 25_000


def test_referrer_probation_and_monthly_tiers(world, clock):
    """Dẫn khách: thử việc 2.5%; chính thức theo tổng doanh thu tháng: dưới 100 triệu 2.5%, từ 100 triệu 4% ...
    the reached tier's percent on the whole month, on revenue (not less cost)."""
    w = world
    w.clock = clock
    clock.set(vn(8))
    implant = _dental(w, "IMP", "Cấy ghép Implant", 60_000_000)
    commission_policy.apply_dental(w.session, w.owner)
    tuan, lan = w.employees["Tuấn"], w.employees["Lan"]
    employees.update_employee(w.session, w.owner, lan.id, probation_until=date(2026, 12, 31))  # on probation
    jobs = [_done(w, implant, c, 9 + 2 * c, staff=[{"role": "referrer", "employee_id": tuan.id}]) for c in (0, 1)]
    probation_job = _done(w, implant, 2, 13, "Mai", staff=[{"role": "referrer", "employee_id": lan.id}])
    for c in (0, 1, 2):
        _pay(w, c, 60_000_000)

    _, lines = _lines(w, DEC)
    # Tuấn (official) brought 120.000.000 this month: the 100–150 million tier, 4% of everything.
    assert [lines[(j.id, "referrer", "Tuấn")]["commission_vnd"] for j in jobs] == [2_400_000, 2_400_000]
    assert lines[(jobs[0].id, "referrer", "Tuấn")]["percent"] == 4
    assert lines[(jobs[0].id, "referrer", "Tuấn")]["kind"] == "tiered"
    assert lines[(jobs[0].id, "referrer", "Tuấn")]["basis"] == "revenue"
    # Lan (probation on the service day) 2.5% of 60.000.000.
    lan_line = lines[(probation_job.id, "referrer", "Lan")]
    assert (lan_line["commission_vnd"], lan_line["percent"], lan_line["kind"]) == (1_500_000, 2.5, "percent")

    # Under 100 million: 2.5%. Tier boundaries: 100 million exactly is the 4% tier, 500 million 8%.
    rate = commissions.Rate("group", "tiered", tiers=tuple((s, round(p * 100))
                                                           for s, p in commission_policy.REFERRER_TIERS))
    assert [rate.tier_bp(t) for t in (0, 99_999_999, 100_000_000, 150_000_000, 249_000_000, 499_999_999,
                                      500_000_000)] == [250, 250, 400, 500, 600, 600, 800]


def test_settings_validation_and_who_may_change_them(world, clock):
    w = world
    s = w.session
    reception = w.ctx_for("receptionist", w.employees["Lan"])
    with pytest.raises(Forbidden):
        commissions.set_basis(s, reception, "charged")
    with pytest.raises(Forbidden):
        commissions.set_service_group(s, reception, w.facial.id, "Massage")
    with pytest.raises(InvalidRequest) as err:
        commissions.set_rule(s, w.owner, role="seller", kind="percent", percent=2, service_id=w.facial.id,
                             service_group="Massage")
    assert err.value.code == "invalid_rate_scope"
    for tiers, code in (([], "invalid_tiers"), ([{"from_vnd": 10, "percent": 2}], "invalid_tiers"),
                        ([{"from_vnd": 0, "percent": 2}, {"from_vnd": 0, "percent": 3}], "invalid_tiers"),
                        ([{"from_vnd": 0, "percent": 2.345}], "invalid_percent")):
        with pytest.raises(InvalidRequest) as err:
            commissions.set_rule(s, w.owner, role="referrer", kind="tiered", tiers=tiers)
        assert err.value.code == code
    commissions.set_service_group(s, w.owner, w.facial.id, "  Chăm   sóc da ")
    assert w.session.get(type(w.facial), w.facial.id).commission_group == "Chăm sóc da"
    assert commissions.settings(s, w.owner)["groups"] == ["Chăm sóc da"]
    commissions.set_basis(s, w.owner, "charged")
    assert s.get(Organization, w.org_id).commission_basis == "charged"


def test_policy_over_http(world, clock):
    w = world
    w.clock = clock
    client = TestClient(create_app())
    token = login(client, "owner@spa.test", "Spa-test-pass-26")
    service = _dental(w, "NIENG", "Niềng răng mắc cài", 30_000_000)
    response = client.put(f"{API}/services/{service.id}/commission-group", headers=auth(token),
                          json={"commission_group": "Trụ, niềng"})
    assert response.status_code == 200, response.text
    response = client.put(f"{API}/commission-rules", headers=auth(token), json={
        "role": "referrer", "kind": "tiered", "service_group": "Trụ, niềng", "staff_status": "official",
        "tiers": [{"from_vnd": 0, "percent": 2.5}, {"from_vnd": 100_000_000, "percent": 4}]})
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["service_group"], body["staff_status"], body["base"]) == ("Trụ, niềng", "official", "revenue")
    assert body["tiers"] == [{"from_vnd": 0, "percent": 2.5}, {"from_vnd": 100_000_000, "percent": 4.0}]
    response = client.put(f"{API}/commission-rules", headers=auth(token), json={
        "role": "performer", "kind": "percent", "percent": 15, "service_group": "Trụ, niềng", "base": "margin"})
    assert response.status_code == 200 and response.json()["base"] == "margin"
    settings = client.get(f"{API}/commission-settings", headers=auth(token)).json()
    assert settings["basis"] == "paid" and settings["groups"] == ["Trụ, niềng"]
    assert client.put(f"{API}/commission-settings", headers=auth(token), json={"basis": "never"}).status_code == 422
    services = client.get(f"{API}/services", headers=auth(token)).json()
    assert next(x for x in services if x["id"] == service.id)["commission_group"] == "Trụ, niềng"
    response = client.patch(f"{API}/employees/{w.employees['Lan'].id}", headers=auth(token),
                            json={"probation_until": "2027-02-28"})
    assert response.status_code == 200 and response.json()["probation_until"] == "2027-02-28"
