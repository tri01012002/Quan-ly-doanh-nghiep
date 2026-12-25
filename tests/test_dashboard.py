"""Contract 2.2, 2.5, 2.8, 2.9, 5.4: companies behind the branches, opening hours, large discounts with approval, the
management dashboard whose totals equal the rows behind them, telesales figures, KPI targets, and salary booked twice."""

from __future__ import annotations

from datetime import date

import pytest

from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import ConfigChange, StaffNotification
from spa.services import (audit, bookings, care, catalog, commissions, companies, customers, dashboard, employees, exports, expenses, finance, hours, kpi,
                          payroll, revenue_reports, setup, shifts)
from spa.tenancy import resolve_context
from tests.conftest import vn
from tests.test_finance import _done
from tests.test_payroll import _month

DAY = date(2026, 12, 14)
DEC = {"start_day": date(2026, 12, 1), "end_day": date(2026, 12, 31)}


def _second_branch(w):
    """APEC: another company, dental only, with its own dentist and customer."""
    branch = setup.create_branch(w.session, w.owner, name="APEC", timezone="Asia/Ho_Chi_Minh", address="1 Đường B", phone="0281234567")
    service = catalog.create_service(w.session, w.owner, code="SCALE", name="Cạo vôi răng", category="dental",
                                     duration_minutes=30, price_vnd=300_000, resource_types=[])
    doctor = employees.create_employee(w.session, w.owner, branch_id=branch.id, code="BS01", full_name="BS. Minh", department="doctor")
    employees.set_skills(w.session, w.owner, doctor.id, [(service.id, 3)])
    shifts.create_shifts(w.session, w.owner, [{"employee_id": doctor.id, "start_at": vn(8), "end_at": vn(18)}])
    customer = customers.create_customer(w.session, w.owner, full_name="Khách APEC", phone="0911111111", source="tiktok",
                                         branch_id=branch.id)
    return branch, service, doctor, customer


def _visit(w, clock, branch_id, customer_id, service, employee, start):
    b, _ = bookings.create_booking(w.session, w.owner, branch_id=branch_id, customer_id=customer_id, service_id=service.id,
                                   start_at=start, employee_id=employee.id, idempotency_key=w.key())
    clock.set(start)
    bookings.check_in(w.session, w.owner, b.id)
    clock.set(b.end_at)
    bookings.complete(w.session, w.owner, b.id)
    return b


def test_companies_brands_and_opening_hours(world):
    w = world
    branch = _second_branch(w)[0]
    danama = companies.create(w.session, w.owner, name="Công ty Danama", brand="Danama", tax_code="0312345678")
    apec = companies.create(w.session, w.owner, name="Công ty APEC", brand="APEC Dental")
    with pytest.raises(Conflict):
        companies.create(w.session, w.owner, name="Công ty APEC")
    with pytest.raises(InvalidRequest):
        companies.update(w.session, w.owner, apec["id"], tax_code="12")
    setup.update_branch(w.session, w.owner, branch.id, company_id=apec["id"], email="apec@example.com",
                        opening_hours={**{str(d): [["08:00", "12:00"], ["13:30", "20:00"]] for d in range(6)}, "6": []})
    setup.update_branch(w.session, w.owner, w.branch_id, company_id=danama["id"])
    assert hours.describe(branch) == "Thứ 2 - Thứ 7: 08:00–12:00, 13:30–20:00; Chủ nhật: nghỉ"
    for bad in ({"0": [["20:00", "08:00"]]}, {"0": [["08:00", "12:00"], ["11:00", "13:00"]]}, {"0": [["8h", "9h"]]}):
        with pytest.raises(InvalidRequest):
            setup.update_branch(w.session, w.owner, branch.id, opening_hours=bad)

    # Reports for one company hold its branches only; the whole system is their sum.
    listed = {c["brand"]: [b["name"] for b in c["branches"]] for c in companies.list_all(w.session, w.owner)}
    assert listed == {"Danama": ["Chi nhánh 1"], "APEC Dental": ["APEC"]}
    with pytest.raises(Conflict):
        companies.update(w.session, w.owner, apec["id"], is_active=False)  # it still has a branch
    with pytest.raises(Forbidden):
        companies.create(w.session, w.ctx_for("manager"), name="X")


def test_dashboard_totals_equal_the_rows_behind_them(world, clock):
    w = world
    s = w.session
    branch, scale, doctor, apec_customer = _second_branch(w)
    danama, apec = (companies.create(s, w.owner, name=n) for n in ("Danama", "APEC"))
    setup.update_branch(s, w.owner, w.branch_id, company_id=danama["id"])
    setup.update_branch(s, w.owner, branch.id, company_id=apec["id"])
    for c in w.customers:
        customers.update_customer(s, w.owner, c.id, branch_id=w.branch_id)
    _done(w, clock, vn(9))                                      # 500.000, Hoa
    _done(w, clock, vn(11), customer=1, employee="Mai", service=w.laser)  # 1.200.000, Mai
    _visit(w, clock, branch.id, apec_customer.id, scale, doctor, vn(14))  # 300.000, BS. Minh
    missed, _ = bookings.create_booking(s, w.owner, branch_id=w.branch_id, customer_id=w.customers[2].id, service_id=w.facial.id,
                                        start_at=vn(15), employee_id=w.employees["Hoa"].id, idempotency_key=w.key())
    clock.set(vn(16))
    bookings.mark_no_show(s, w.owner, missed.id)
    finance.record_payment(s, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id, amount_vnd=200_000, method="cash")

    whole = dashboard.overview(s, w.owner, **DEC)
    m = whole["metrics"]
    assert (m["revenue"], m["collected"], m["debt"]) == (2_000_000, 200_000, 1_800_000)
    assert (m["new_customers"], m["conversion_rate"], m["served_customers"]) == (6, 50.0, 3)
    assert (m["bookings"], m["show_up_rate"]) == (4, 75.0)

    # Company + company = system, branch tables add up, and the accounting report says the same.
    parts = [dashboard.overview(s, w.owner, company_id=c["id"], **DEC)["metrics"] for c in (danama, apec)]
    for key in ("revenue", "collected", "debt", "new_customers", "bookings", "served_customers"):
        assert sum(p[key] for p in parts) == m[key], key
    for table in ("by_branch", "by_source", "by_department", "by_employee", "by_service", "by_category"):
        assert sum(r["revenue_vnd"] for r in whole[table]) == 2_000_000, table
    assert {r["source"]: (r["new_customers"], r["converted"]) for r in whole["by_source"]} == {"facebook": (5, 2), "tiktok": (1, 1)}
    assert {r["department"]: r["revenue_vnd"] for r in whole["by_department"]}["doctor"] == 300_000
    books = revenue_reports.by_employee(s, w.owner, start_day=DEC["start_day"], end_day=DEC["end_day"], branch_id=w.branch_id)
    assert sum(r["performer_vnd"] for r in books["rows"]) == parts[0]["revenue"]

    # Every figure is what its rows add up to.
    for metric, (_label, unit, _formula, _source) in dashboard.METRICS.items():
        d = dashboard.detail(s, w.owner, metric, **DEC)
        assert d["value"] == m[metric], metric
        if unit == "vnd":
            assert sum(r["amount_vnd"] for r in d["rows"]) == (d["value"] or 0), metric
        elif unit == "count":
            assert d["total"] == d["value"], metric
        elif d["value"] is not None:
            assert dashboard.pct(d["counted"], d["total"]) == d["value"], metric

    # Filters: service group, person, source, day.
    assert dashboard.overview(s, w.owner, category="dental", **DEC)["metrics"]["revenue"] == 300_000
    hoa = dashboard.overview(s, w.owner, employee_id=w.employees["Hoa"].id, **DEC)["metrics"]
    assert (hoa["revenue"], hoa["collected"], hoa["show_up_rate"]) == (500_000, None, 50.0)
    assert dashboard.overview(s, w.owner, source="tiktok", **DEC)["metrics"]["revenue"] == 300_000
    assert dashboard.overview(s, w.owner, start_day=date(2026, 12, 15), end_day=date(2026, 12, 20))["metrics"]["revenue"] == 0
    weeks = dashboard.overview(s, w.owner, group="week", **DEC)["series"]["rows"]
    assert sum(r["revenue_vnd"] for r in weeks) == 2_000_000 and any(r["period"] == "2026-12-14" and r["revenue_vnd"] for r in weeks)

    # Someone limited to a branch never gets the other one's figures, whatever they ask for.
    user = setup.create_staff_account(s, w.owner, email="cn1@spa.test", full_name="QL 1", password="Spa-test-pass-26", role="manager",
                                      branch_id=w.branch_id, employee_id=None)
    limited = resolve_context(s, user.id, None)
    assert dashboard.overview(s, limited, **DEC)["metrics"]["revenue"] == 1_700_000
    assert dashboard.overview(s, limited, company_id=apec["id"], **DEC)["metrics"]["revenue"] == 0
    with pytest.raises((Forbidden, NotFound)):
        dashboard.overview(s, limited, branch_id=branch.id, **DEC)
    with pytest.raises(Forbidden):
        dashboard.overview(s, w.ctx_for("technician", w.employees["Mai"]), **DEC)


def test_uncared_and_returning_customers(world, clock):
    w = world
    s = w.session
    first = _done(w, clock, vn(9))
    clock.set(vn(9, day=15))
    care.create_task(s, w.owner, customer_id=w.customers[1].id, kind="first_contact", title="Gọi khách", due_at=vn(10, day=15))
    customers.add_note(s, w.owner, w.customers[2].id, kind="call", body="Đã gọi, khách hẹn lại", next_follow_up_on=date(2026, 12, 14))
    m = dashboard.overview(s, w.owner, **DEC)["metrics"]
    # Khách 1 came, Khách 3 was called; 2, 4 and 5 were never contacted (a task alone is no contact).
    assert (m["uncontacted"], m["overdue_follow_up"], m["returning_customers"]) == (3, 1, 0)
    shifts.create_shifts(s, w.owner, [{"employee_id": w.employees["Hoa"].id, "start_at": vn(9, day=15), "end_at": vn(17, day=15)}])
    b, _ = bookings.create_booking(s, w.owner, branch_id=w.branch_id, customer_id=first.customer_id, service_id=w.facial.id,
                                   start_at=vn(10, day=15), employee_id=w.employees["Hoa"].id, idempotency_key=w.key())
    clock.set(vn(10, day=15))
    bookings.check_in(s, w.owner, b.id)
    clock.set(vn(11, day=15))
    bookings.complete(s, w.owner, b.id)
    assert dashboard.overview(s, w.owner, **DEC)["metrics"]["returning_customers"] == 1


def test_formulas_need_the_owners_approval(world, monkeypatch):
    w = world
    s = w.session
    accountant = w.ctx_for("accountant")
    assert dashboard.definitions(s, accountant)["approved"] is False
    with pytest.raises(Forbidden):
        dashboard.approve_definitions(s, accountant)
    done = dashboard.approve_definitions(s, w.owner, "Theo hợp đồng")
    assert done["approved"] and [h["version"] for h in done["history"]] == [1]
    assert len(dashboard.approve_definitions(s, w.owner)["history"]) == 1  # nothing changed: no second approval
    label, unit, formula, source = dashboard.METRICS["revenue"]
    monkeypatch.setitem(dashboard.METRICS, "revenue", (label, unit, formula + " (đổi)", source))
    changed = dashboard.definitions(s, w.owner)
    assert not changed["approved"] and changed["changed_since_approval"]


def test_kpi_targets_count_only_once_approved(world, clock):
    w = world
    s = w.session
    _done(w, clock, vn(9))
    manager = w.ctx_for("manager")
    row = kpi.propose(s, manager, month="2026-12", metric="revenue", target_value=1_000_000, branch_id=w.branch_id)
    assert row.status == "pending"
    assert kpi.progress(s, manager, "2026-12")["targets"][0]["actual"] is None
    assert s.query(StaffNotification).filter_by(user_id=w.owner.user_id, kind="approval").count() == 1
    with pytest.raises(Forbidden):
        kpi.decide(s, manager, row.id, approve=True)
    with pytest.raises(InvalidRequest):
        kpi.decide(s, w.owner, row.id, approve=False)
    kpi.decide(s, w.owner, row.id, approve=True)
    target = kpi.progress(s, manager, "2026-12")["targets"][0]
    assert (target["actual"], target["achieved_pct"], target["in_force"]) == (500_000, 50.0, True)

    # A higher target replaces it only once approved; the old one stays in the list.
    second = kpi.propose(s, manager, month="2026-12", metric="revenue", target_value=2_000_000, branch_id=w.branch_id)
    assert [t["target_value"] for t in kpi.progress(s, manager, "2026-12")["targets"] if t["in_force"]] == [1_000_000]
    kpi.decide(s, w.owner, second.id, approve=True)
    after = kpi.progress(s, manager, "2026-12")["targets"]
    assert [t["target_value"] for t in after if t["in_force"]] == [2_000_000] and len(after) == 2
    for bad in ({"metric": "debt"}, {"metric": "collected", "department": "telesale"}, {"metric": "show_up_rate", "target_value": 120}):
        with pytest.raises(InvalidRequest):
            kpi.propose(s, manager, **{"month": "2026-12", "target_value": 1, **bad})
    with pytest.raises(Forbidden):
        kpi.propose(s, w.ctx_for("telesale"), month="2026-12", metric="revenue", target_value=1)


def test_large_discount_needs_a_manager(world):
    w = world
    s = w.session
    audit.set_actor(s, w.owner)
    front = w.ctx_for("receptionist")
    plan = finance.create_plan(s, front, branch_id=w.branch_id, customer_id=w.customers[0].id, title="Da 5 buổi",
                               items=[{"service_id": w.facial.id, "quantity": 5}])
    item = finance.get_plan(s, front, plan.id)["items"][0]["id"]
    with pytest.raises(Forbidden) as e:
        finance.update_item(s, front, item, discount_vnd=500_000)
    assert e.value.code == "discount_needs_manager"
    s.rollback()
    with pytest.raises(InvalidRequest):
        finance.request_discount(s, front, item, discount_vnd=500_000, reason=" ")
    asked = finance.request_discount(s, front, item, discount_vnd=500_000, reason="Khách cũ giới thiệu 3 người")
    assert asked["status"] == "pending" and asked["pct"] == 20.0
    assert finance.get_plan(s, front, plan.id)["value_vnd"] == 2_500_000  # nothing changes before the answer
    with pytest.raises(Conflict):
        finance.request_discount(s, front, item, discount_vnd=400_000, reason="Lần hai")
    with pytest.raises(Forbidden):
        finance.decide_discount(s, front, asked["id"], approve=True, note=None)

    manager = w.ctx_for("manager")
    done = finance.decide_discount(s, manager, asked["id"], approve=True, note="Đồng ý")
    assert done["status"] == "approved" and done["decided_by"]
    out = finance.get_plan(s, front, plan.id)
    assert out["value_vnd"] == 2_000_000 and out["items"][0]["discount_request"]["status"] == "approved"
    finance.update_item(s, front, item, description="Đã duyệt giảm")  # a note does not need the manager again
    with pytest.raises(Conflict):
        finance.decide_discount(s, manager, asked["id"], approve=False, note="x")

    # A manager's own large discount is written down as a decision too; a small one is nobody's business.
    finance.update_item(s, manager, item, discount_vnd=800_000)
    rows = finance.discount_requests(s, manager, w.branch_id)
    assert sorted((r["discount_vnd"], r["status"]) for r in rows) == [(500_000, "approved"), (800_000, "approved")]
    finance.update_item(s, front, item, discount_vnd=100_000)
    assert len(finance.discount_requests(s, manager, w.branch_id)) == 2
    assert s.query(ConfigChange).filter_by(entity_type="discount_request").count() >= 2

    refused = finance.request_discount(s, front, item, discount_vnd=1_000_000, reason="Khách xin")
    finance.decide_discount(s, manager, refused["id"], approve=False, note="Vượt chính sách")
    assert finance.get_plan(s, front, plan.id)["value_vnd"] == 2_400_000


def test_telesales_report_by_person_group_branch_and_source(world, clock):
    w = world
    s = w.session
    tele = w.ctx_for("telesale", w.employees["Tuấn"])
    for i in (0, 1, 2):
        customers.update_customer(s, w.owner, w.customers[i].id, assigned_user_id=tele.user_id, branch_id=w.branch_id)
    clock.set(vn(8))
    for i, result in ((0, "reached"), (1, "no_answer")):
        t = care.create_task(s, tele, customer_id=w.customers[i].id, kind="first_contact", title="Gọi", due_at=vn(8, 30))
        care.finish_task(s, tele, t["id"], result=result)
    clock.advance(minutes=5)
    customers.add_note(s, tele, w.customers[2].id, kind="call", body="Gọi ngoài nhiệm vụ")
    _done(w, clock, vn(9))
    report = dashboard.telesales(s, w.owner, **DEC)
    me = next(p for p in report["people"] if p["user_id"] == tele.user_id)
    assert (me["assigned"], me["contacted"], me["reached"]) == (3, 3, 2)  # Khách 2 did not pick up
    assert (me["calls"], me["calls_answered"], me["calls_noted"]) == (2, 1, 1)
    assert (me["booked"], me["showed_up"], me["converted"], me["revenue_vnd"]) == (1, 1, 1, 500_000)
    assert (me["answer_rate_pct"], me["booking_rate_pct"], me["conversion_rate_pct"]) == (50.0, 50.0, 33.3)
    assert report["totals"]["assigned"] == 5 and report["results"] == {"reached": 1, "no_answer": 1}
    assert next(d for d in report["departments"] if d["department"] == "telesale")["assigned"] == 3
    for table in ("people", "branches", "sources", "departments"):
        assert sum(r["assigned"] for r in report[table]) == 5, table

    own = dashboard.telesales(s, tele, **DEC)
    assert own["own_only"] and [p["user_id"] for p in own["people"]] == [tele.user_id]
    with pytest.raises(Forbidden):
        dashboard.telesales(s, w.ctx_for("technician", w.employees["Hoa"]), **DEC)


def test_export_needs_its_permission_and_has_no_formulas(world, clock):
    w = world
    s = w.session
    _done(w, clock, vn(9))
    text, rows, _name = exports.dashboard_csv(s, w.owner, "overview", dict(DEC))
    assert "Doanh thu (đ),500000" in text and rows > 10
    customers.update_customer(s, w.owner, w.customers[0].id, full_name="=HYPERLINK(1)")
    detail, _, _ = exports.dashboard_csv(s, w.owner, "detail:revenue", dict(DEC))
    assert "'=HYPERLINK(1)" in detail
    with pytest.raises(InvalidRequest):
        exports.dashboard_csv(s, w.owner, "nothing", dict(DEC))
    from spa.services import permissions
    marketing = w.ctx_for("marketing")
    if not permissions.has(s, marketing, "reports.export"):
        with pytest.raises(Forbidden):
            exports.dashboard_csv(s, marketing, "overview", dict(DEC))


def test_salary_is_not_booked_twice(world, clock):
    """A salary voucher typed by hand and the payroll's own expense for the same month would both count as a cost."""
    w = world
    s = w.session
    _month(w)
    clock.set(vn(9, day=28))
    accountant = w.ctx_for("accountant")
    voucher = expenses.record_expense(s, accountant, branch_id=w.branch_id, category="salary", description="Lương tháng 12",
                                      amount_vnd=10_000_000, method="bank_transfer", period="2026-12")
    clock.set(vn(9, day=31))
    clock.advance(days=1)
    commissions.close_month(s, w.owner, branch_id=w.branch_id, month="2026-12")
    commissions.approve_month(s, w.owner, branch_id=w.branch_id, month="2026-12")
    payroll.set_pay(s, accountant, w.employees["Lan"].id, pay_type="monthly", base_salary_vnd=8_000_000)
    payroll.close_month(s, accountant, branch_id=w.branch_id, month="2026-12")
    assert payroll.statement(s, accountant, branch_id=w.branch_id, month="2026-12")["manual_salary"][0]["voucher_no"] == voucher.voucher_no
    with pytest.raises(Conflict) as e:
        payroll.record_expense(s, accountant, branch_id=w.branch_id, month="2026-12")
    assert e.value.code == "salary_voucher_exists" and e.value.details["amount_vnd"] == 10_000_000
    payroll.record_expense(s, accountant, branch_id=w.branch_id, month="2026-12", confirm_duplicate=True)
    with pytest.raises(Conflict) as e:
        expenses.record_expense(s, accountant, branch_id=w.branch_id, category="salary", description="Lương tháng 12 lần hai",
                                amount_vnd=5_000_000, method="bank_transfer", period="2026-12")
    assert e.value.code == "salary_already_recorded"

