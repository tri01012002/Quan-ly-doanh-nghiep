"""The clinic's monthly sheet, with the accountant's own example: crowns at 3,500,000, 2,500,000 paid, 1,000,000 owed."""

from __future__ import annotations

import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.main import create_app
from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import SalesEntry
from spa.services import bookings, catalog, customer_services, customers, employees, finance, sales_book
from tests.conftest import vn
from tests.test_api import API, auth, login

DEC, JAN = "2026-12", "2027-01"


@pytest.fixture
def clinic(world, clock):
    w = world
    clock.set(vn(9))
    w.crown = catalog.create_service(w.session, w.owner, code="SU", name="Bọc sứ Zirco", category="dental",
                                     duration_minutes=60, price_vnd=4_000_000, resource_types=[])
    for code, name, department in (("BS01", "Bác sĩ A", "doctor"), ("BS02", "Bác sĩ B", "doctor"),
                                   ("CTV001", "Cộng tác viên C", "collaborator")):
        w.employees[name] = employees.create_employee(w.session, w.owner, branch_id=w.branch_id, code=code, full_name=name,
                                                      department=department)
    return w


def _plan(w, customer=0, items=None, accept=True, **extra):
    plan = finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                               title="Bọc sứ", doctor_employee_id=w.employees["Bác sĩ A"].id,
                               items=items or [{"service_id": w.crown.id, "tooth": "12", "discount_vnd": 500_000}], **extra)
    return finance.accept_plan(w.session, w.owner, plan.id) if accept else plan


def _pay(w, amount, customer=0, method="bank_transfer", **extra):
    return finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                                  amount_vnd=amount, method=method, **extra)


def _book(w, month=DEC):
    return sales_book.report(w.session, w.owner, month=month, branch_id=w.branch_id)


def _items(w, plan):
    return [i["id"] for i in finance.get_plan(w.session, w.owner, plan.id)["items"]]


def test_sales_when_agreed_money_when_received(clinic, clock):
    """Answers 1A, 2A, 3A, 5B: sales after discount on the day agreed, deposits count, the rest is a row next month."""
    w = clinic
    plan = _plan(w, assistant_employee_id=w.employees["Bác sĩ B"].id)
    _pay(w, 2_500_000, plan_id=plan.id, purpose="deposit")
    (row,) = _book(w)["rows"]
    assert (row["sales_vnd"], row["collected_vnd"], row["debt_vnd"]) == (3_500_000, 2_500_000, 1_000_000)
    assert (row["method"], row["work"]) == ("bank_transfer", "Bọc sứ Zirco R12")
    assert (row["quantity"], row["unit_price_vnd"], row["discount_vnd"], row["deposit_vnd"]) == (1, 4_000_000, 500_000, 2_500_000)
    assert row["visit_type"] == "new"
    assert (row["doctors"], row["second_doctors"]) == (["Bác sĩ A"], ["Bác sĩ B"])
    assert row["consultants"] == ["Chủ spa"]

    clock.set(vn(10, day=20))
    clock.advance(days=20)  # 9/1/2027: the work is done, the rest is paid
    finance.complete_item(w.session, w.owner, _items(w, plan)[0])
    _pay(w, 1_000_000, method="cash", plan_id=plan.id)
    (row,) = _book(w, JAN)["rows"]
    assert (row["sales_vnd"], row["collected_vnd"], row["debt_vnd"], row["work"]) == (
        0, 1_000_000, 0, "Bọc sứ Zirco R12")
    assert row["visit_type"] == "returning" and "đã ghi doanh số" in row["note"]
    december = _book(w)["totals"]  # December stays as it was, its debt included
    assert (december["sales_vnd"], december["collected_vnd"], december["debt_vnd"]) == (3_500_000, 2_500_000, 1_000_000)


def test_long_treatments_are_booked_stage_by_stage(clinic, clock):
    """Answer 4B."""
    w = clinic
    plan = _plan(w, items=[{"service_id": w.crown.id, "description": f"Giai đoạn {n}"} for n in (1, 2, 3)], sales_by_stage=True)
    assert _book(w)["rows"] == []
    first, second, _ = _items(w, plan)
    customer_services.update(w.session, w.owner, first, started=True)
    assert _book(w)["totals"]["sales_vnd"] == 4_000_000
    finance.complete_item(w.session, w.owner, first)
    assert _book(w)["totals"]["sales_vnd"] == 4_000_000  # started, then done: once
    clock.advance(days=30)
    finance.complete_item(w.session, w.owner, second)
    assert (_book(w)["totals"]["sales_vnd"], _book(w, JAN)["totals"]["sales_vnd"]) == (4_000_000, 4_000_000)
    with pytest.raises(Conflict) as err:
        finance.update_plan(w.session, w.owner, plan.id, sales_by_stage=False)
    assert err.value.code == "sales_mode_locked"


def test_cancelling_and_refunds_are_new_rows_with_a_minus(clinic, clock):
    """Answer 6: taken off on the day it happens; the month it was sold in keeps its figures."""
    w = clinic
    plan = _plan(w)
    _pay(w, 1_000_000, plan_id=plan.id, purpose="deposit")
    clock.advance(days=30)
    finance.cancel_plan(w.session, w.owner, plan.id, "Khách đổi ý")
    finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id, amount_vnd=1_000_000,
                           method="cash", kind="refund", plan_id=plan.id)
    before, after = _book(w), _book(w, JAN)
    assert (before["totals"]["sales_vnd"], before["totals"]["collected_vnd"]) == (3_500_000, 1_000_000)
    (row,) = after["rows"]
    assert (row["sales_vnd"], row["collected_vnd"], row["method"], row["debt_vnd"]) == (-3_500_000, -1_000_000, "cash", 0)
    assert "Khách đổi ý" in row["note"] and after["totals"]["refund_vnd"] == 1_000_000


def test_changes_after_agreeing_and_quotes_never_agreed(clinic, clock):
    w = clinic
    quote = _plan(w, customer=1, accept=False)
    finance.cancel_plan(w.session, w.owner, quote.id, None)
    plan = _plan(w)
    item = _items(w, plan)[0]
    finance.update_item(w.session, w.owner, item, discount_vnd=1_000_000)
    finance.add_item(w.session, w.owner, plan.id, {"service_id": w.crown.id})
    assert _book(w)["totals"]["sales_vnd"] == 3_000_000 + 4_000_000
    finance.complete_item(w.session, w.owner, item)
    finance.undo_item(w.session, w.owner, item)
    assert _book(w)["totals"]["sales_vnd"] == 7_000_000
    written = w.session.execute(select(SalesEntry.amount_vnd).where(SalesEntry.item_id == item)).scalars().all()
    assert sorted(written) == [-500_000, 3_500_000]  # doing the work and undoing it writes nothing


def test_two_ways_of_paying_visits_and_who_brought_the_customer(clinic, clock):
    """Answers 10 and 12: one row per way of paying; totals by method, CSKH and CTV."""
    w = clinic
    customers.set_collaborator(w.session, w.owner, w.customers[0].id, "CTV001")
    customers.set_referrer(w.session, w.owner, w.customers[1].id, w.employees["Lan"].id)
    plan = _plan(w)
    _pay(w, 1_500_000, method="cash", plan_id=plan.id)
    _pay(w, 1_000_000, plan_id=plan.id)
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[1].id,
                                         service_id=w.facial.id, start_at=vn(10), employee_id=w.employees["Hoa"].id,
                                         idempotency_key=w.key())
    clock.set(vn(10))
    bookings.check_in(w.session, w.owner, booking.id)
    clock.set(vn(11))
    bookings.complete(w.session, w.owner, booking.id)
    _pay(w, 500_000, customer=1, method="cash")
    data = _book(w)
    assert [(r["sales_vnd"], r["collected_vnd"], r["method"], r["debt_vnd"]) for r in data["rows"]] == [
        (3_500_000, 1_500_000, "cash", None), (0, 1_000_000, "bank_transfer", 1_000_000), (500_000, 500_000, "cash", 0)]
    assert (data["by_method"]["cash"], data["by_method"]["bank_transfer"]) == (2_000_000, 1_000_000)
    ctv, staff = data["by_source"]["ctv"], data["by_source"]["staff"]
    assert (ctv["customers"], ctv["sales_vnd"], ctv["collected_vnd"]) == (1, 3_500_000, 2_500_000)
    assert (staff["rows"][0]["full_name"], staff["sales_vnd"], staff["collected_vnd"]) == ("Lan", 500_000, 500_000)
    assert sum(r["main_sales_vnd"] for r in data["by_doctor"]) == data["totals"]["sales_vnd"]
    assert sum(r["collected_vnd"] for r in data["by_consultant"]) == data["totals"]["collected_vnd"]


def _visit(w, clock, hour, customer, employee, service=None, finish=True):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                                         service_id=(service or w.facial).id, start_at=vn(hour),
                                         employee_id=w.employees[employee].id, idempotency_key=w.key())
    clock.set(vn(hour))
    bookings.check_in(w.session, w.owner, booking.id)
    if finish:
        clock.set(booking.end_at)
        bookings.complete(w.session, w.owner, booking.id)
    return booking


def test_customers_who_paid_nothing_are_rows_too(clinic, clock):
    """APEC's sheet: free cleanings and customers whose service was not done are listed at 0."""
    w = clinic
    free = catalog.create_service(w.session, w.owner, code="CVR", name="Cạo vôi miễn phí", category="spa", duration_minutes=30,
                                  price_vnd=0, resource_types=[])
    employees.set_skills(w.session, w.owner, w.employees["Hoa"].id, [(free.id, 1), (w.facial.id, 1), (w.laser.id, 1)])
    free.commission_group = "Nha tổng quát"
    w.session.commit()
    _visit(w, clock, 10, 0, "Hoa", free)
    _visit(w, clock, 12, 1, "Hoa", finish=False)
    data = _book(w)
    assert [(r["work"], r["sales_vnd"], r["collected_vnd"], r["visit_type"], r["service_group"]) for r in data["rows"]] == [
        ("Cạo vôi miễn phí", 0, 0, "new", "Nha tổng quát"), ("Chăm sóc da", 0, 0, "new", "Chưa xếp nhóm")]
    assert data["rows"][1]["note"] == "Chưa hoàn thành dịch vụ"
    t = data["totals"]
    assert (t["customers"], t["free_customers"], t["sales_vnd"], t["debt_vnd"]) == (2, 2, 0, 0)
    assert data["by_visit_type"]["new"]["customers"] == 2


def test_two_services_in_a_day_go_to_their_own_doctors(clinic, clock):
    w = clinic
    _visit(w, clock, 10, 0, "Hoa")
    _visit(w, clock, 13, 0, "Mai", w.laser)
    _pay(w, 1_700_000, method="cash")
    data = _book(w)
    assert [(r["work"], r["doctors"], r["sales_vnd"], r["collected_vnd"], r["debt_vnd"]) for r in data["rows"]] == [
        ("Chăm sóc da", ["Hoa"], 500_000, 1_700_000, None), ("Triệt lông laser", ["Mai"], 1_200_000, 0, 0)]
    assert {r["full_name"]: (r["main_sales_vnd"], r["main_collected_vnd"]) for r in data["by_doctor"]} == {
        "Mai": (1_200_000, 1_200_000), "Hoa": (500_000, 500_000)}


def test_a_sale_keeps_its_price_when_the_line_changes_later(clinic, clock):
    w = clinic
    plan = _plan(w)
    clock.advance(days=30)
    finance.update_item(w.session, w.owner, _items(w, plan)[0], discount_vnd=1_000_000)
    (sold,), (changed,) = _book(w)["rows"], _book(w, JAN)["rows"]
    assert (sold["unit_price_vnd"], sold["discount_vnd"], sold["sales_vnd"]) == (4_000_000, 500_000, 3_500_000)
    assert (changed["quantity"], changed["sales_vnd"], changed["note"]) == (None, -500_000, "Điều chỉnh giá")


def test_old_customer_codes_and_address(clinic):
    """Answer 11: codes of the old books are kept."""
    w = clinic
    c = customers.create_customer(w.session, w.owner, full_name="Khách cũ", phone="0911222333", code=" Sa674 ",
                                  address="12  Đường Số 1")
    assert (c.code, c.address) == ("Sa674", "12 Đường Số 1")
    assert [x.id for x in customers.search_customers(w.session, w.owner, q="sa674")] == [c.id]
    with pytest.raises(Conflict) as err:
        customers.update_customer(w.session, w.owner, w.customers[0].id, code="SA674")
    assert err.value.code == "customer_code_taken"
    with pytest.raises(InvalidRequest) as err:
        customers.update_customer(w.session, w.owner, w.customers[0].id, code="KH000999")
    assert err.value.code == "customer_code_reserved"
    before = w.customers[0].code
    assert customers.update_customer(w.session, w.owner, w.customers[0].id, code="", full_name="Khách 1").code == before
    assert customers.create_customer(w.session, w.owner, full_name="Khách mới", phone="0911222334").code.startswith("KH")


def test_excel_and_rights(clinic):
    w = clinic
    with TestClient(create_app()) as client:
        owner = auth(login(client, "owner@spa.test"))
        res = client.post(f"{API}/finance/plans", headers=owner, json={
            "branch_id": w.branch_id, "customer_id": w.customers[0].id, "title": "Bọc sứ", "sales_by_stage": False,
            "doctor_employee_id": w.employees["Bác sĩ A"].id, "assistant_employee_id": w.employees["Bác sĩ B"].id,
            "items": [{"service_id": w.crown.id, "tooth": "12", "discount_vnd": 500_000}]})
        assert res.status_code == 201 and res.json()["assistant_name"] == "Bác sĩ B"
        client.post(f"{API}/finance/plans/{res.json()['id']}/accept", headers=owner)
        data = client.get(f"{API}/reports/sales-book", headers=owner, params={"month": DEC}).json()
        assert data["totals"]["sales_vnd"] == 3_500_000
        url = f"{API}/reports/sales-book/export.xlsx?month={DEC}&branch_id={w.branch_id}"
        assert client.get(url, headers=owner).status_code == 422  # say what for
        res = client.get(url, headers={**owner, "X-Export-Reason": "Doi%20chieu%20so"})
    with zipfile.ZipFile(io.BytesIO(res.content)) as z:
        sheet = z.read("xl/worksheets/sheet1.xml").decode()
    assert "DOANH SỐ" in sheet and "<v>3500000</v>" in sheet and "TỔNG CỘNG" in sheet
    with pytest.raises(Forbidden):
        sales_book.report(w.session, w.ctx_for("technician", w.employees["Hoa"]), month=DEC)
    with pytest.raises(InvalidRequest):
        _book(w, "2026-13")
