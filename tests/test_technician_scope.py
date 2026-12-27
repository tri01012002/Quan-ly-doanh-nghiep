"""What a technician can reach by calling the API directly: only customers they serve, no hidden phone numbers,
no price below the free discount, no purchase costs (review of 26/12/2026)."""

from __future__ import annotations

from datetime import date

import pytest

from spa.errors import Forbidden, NotFound
from spa.models import Customer, CustomerNote, DriveFile, DriveFolder
from spa.services import (
    bookings, crm, customer_lifecycle, customers, expenses, finance, inventory, packages, permissions, records, workspace,
)
from tests.conftest import vn


@pytest.fixture
def spa(world):
    """Hoa serves customer 0 and Mai customer 1."""
    w = world
    for name, customer in (("Hoa", w.customers[0]), ("Mai", w.customers[1])):
        bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, service_id=w.facial.id,
                                customer_id=customer.id, start_at=vn(10), employee_id=w.employees[name].id,
                                channel="phone", idempotency_key=w.key())
    w.hoa = w.ctx_for("technician", w.employees["Hoa"])
    w.mine, w.other = w.customers[0], w.customers[1]
    return w


def _plan(w, ctx, customer, **item):
    return finance.create_plan(w.session, ctx, branch_id=w.branch_id, customer_id=customer.id, title="Liệu trình",
                               items=[{"service_id": w.facial.id, **item}])


def test_money_of_other_customers_is_out_of_reach(spa):
    w, s = spa, spa.session
    theirs, ours = _plan(w, w.owner, w.other), _plan(w, w.owner, w.mine)
    line = finance.get_plan(s, w.owner, theirs.id)["items"][0]["id"]
    for call in (
        lambda: finance.customer_account(s, w.hoa, w.other.id),
        lambda: finance.get_plan(s, w.hoa, theirs.id),
        lambda: finance.accept_plan(s, w.hoa, theirs.id),
        lambda: finance.update_item(s, w.hoa, line, discount_vnd=1000),
        lambda: finance.set_installments(s, w.hoa, theirs.id, []),
        lambda: packages.sessions_left(s, w.hoa, w.other.id),
        lambda: _plan(w, w.hoa, w.other),
    ):
        with pytest.raises((Forbidden, NotFound)):
            call()
        s.rollback()
    assert [q["id"] for q in finance.quotes(s, w.hoa, w.branch_id)] == [ours.id]
    assert {q["id"] for q in finance.quotes(s, w.owner, w.branch_id)} == {ours.id, theirs.id}
    finance.request_discount(s, w.owner, line, discount_vnd=200_000, reason="Khách quen")
    assert finance.discount_requests(s, w.hoa, w.branch_id) == []
    assert len(finance.discount_requests(s, w.owner, w.branch_id)) == 1
    assert finance.customer_account(s, w.hoa, w.mine.id)["customer"]["id"] == w.mine.id


def test_a_low_unit_price_counts_as_a_discount(spa):
    w, s = spa, spa.session
    with pytest.raises(Forbidden):  # by default a technician changes no price at all
        _plan(w, w.hoa, w.mine, unit_price_vnd=450_000)
    s.rollback()
    # Even when the owner lets them change prices, a low price does not go around the discount limit.
    permissions.set_matrix(s, w.owner, [{"permission": "customer_services.price", "role": "technician", "allowed": True}])
    for item in ({"unit_price_vnd": 0}, {"unit_price_vnd": 1_000}, {"unit_price_vnd": 460_000, "discount_vnd": 40_000}):
        with pytest.raises(Forbidden) as err:
            _plan(w, w.hoa, w.mine, **item)
        assert err.value.code == "discount_needs_manager"
        s.rollback()
    plan = _plan(w, w.hoa, w.mine, unit_price_vnd=450_000)  # 10%: within the free limit
    line = finance.get_plan(s, w.hoa, plan.id)["items"][0]["id"]
    with pytest.raises(Forbidden):
        finance.update_item(s, w.hoa, line, unit_price_vnd=100_000)
    s.rollback()
    # Whoever records revenue may; the technician can then still write the tooth or a note on that line.
    finance.update_item(s, w.ctx_for("receptionist"), line, unit_price_vnd=100_000)
    assert finance.update_item(s, w.hoa, line, description="Vùng má").description == "Vùng má"
    with pytest.raises(Forbidden):
        finance.update_item(s, w.hoa, line, quantity=3)


def test_service_records_of_other_customers(spa):
    w, s = spa, spa.session
    theirs = records.create_record(s, w.owner, customer_id=w.other.id, branch_id=w.branch_id, model="therapy",
                                   title="Cổ vai gáy", owner_employee_id=w.employees["Mai"].id)
    ours = records.create_record(s, w.owner, customer_id=w.mine.id, branch_id=w.branch_id, model="therapy", title="Lưng")
    due = [records.add_follow_up(s, w.owner, r.id, due_on=date(2026, 12, 16)) for r in (theirs, ours)]
    for call in (
        lambda: records.get_record(s, w.hoa, theirs.id),
        lambda: records.add_entry(s, w.hoa, theirs.id, kind="note", body="x"),
        # Taking the record over would have made its customer "theirs".
        lambda: records.update_record(s, w.hoa, theirs.id, owner_employee_id=w.employees["Hoa"].id, set_owner=True),
        lambda: records.update_follow_up(s, w.hoa, due[0].id, status="done"),
        lambda: records.create_record(s, w.hoa, customer_id=w.other.id, branch_id=w.branch_id, model="therapy", title="x"),
    ):
        with pytest.raises(NotFound):
            call()
    assert [r["id"] for r in records.list_records(s, w.hoa)] == [ours.id]
    assert [f["id"] for f in records.due_follow_ups(s, w.hoa, w.branch_id)] == [due[1].id]


def test_hidden_phone_number_cannot_be_found_by_searching(spa):
    w, s = spa, spa.session
    records.create_record(s, w.owner, customer_id=w.mine.id, branch_id=w.branch_id, model="therapy", title="Lưng")
    phone = w.mine.phone
    desk = w.ctx_for("receptionist")
    for q in (phone, phone[-9:], phone[-6:]):
        assert customers.search_customers(s, w.hoa, q=q) == []
        assert records.list_records(s, w.hoa, q=q) == []
        assert w.mine.id in [c.id for c in customers.search_customers(s, desk, q=q)]
    assert [c.id for c in customers.search_customers(s, w.hoa, q=w.mine.full_name)] == [w.mine.id]


def test_customer_page_hides_birthday_and_other_peoples_notes(spa):
    w, s = spa, spa.session
    s.get(Customer, w.mine.id).date_of_birth = date(1990, 5, 6)
    s.add(CustomerNote(organization_id=w.org_id, customer_id=w.mine.id, kind="call", body="Gọi số 0912345678",
                       author_user_id=w.owner.user_id))
    s.commit()
    crm.add_note(s, w.hoa, w.mine.id, kind="note", body="Khách thích lực vừa")
    assert crm.profile(s, w.hoa, w.mine.id)["date_of_birth"] is None
    assert crm.profile(s, w.owner, w.mine.id)["date_of_birth"] == date(1990, 5, 6)
    details = [i["detail"] for i in crm.timeline(s, w.hoa, w.mine.id) if i["kind"] == "note"]
    assert "Khách thích lực vừa" in details and not any("0912345678" in (d or "") for d in details)


def test_stock_and_lab_show_no_costs_or_strangers(spa):
    w, s = spa, spa.session
    supplier = expenses.create_supplier(s, w.owner, name="Đại lý", kind="material")
    lab = expenses.create_supplier(s, w.owner, name="Labo", kind="lab")
    oil = inventory.create_material(s, w.owner, code="DAU", name="Dầu", unit="chai", category="consumable", track_lots=True)
    inventory.receive_goods(s, w.owner, branch_id=w.branch_id, supplier_id=supplier.id, lines=[
        {"material_id": oil.id, "quantity": 5, "unit_cost_vnd": 100_000, "lot_no": "L1", "expiry_day": date(2027, 12, 1)}])
    inventory.set_norms(s, w.owner, w.facial.id, [{"material_id": oil.id, "quantity": 1}])
    norm = inventory.norms(s, w.hoa)[w.facial.id]
    assert norm["cost_vnd"] is None and norm["materials"][0]["cost_vnd"] is None and norm["materials"][0]["quantity"] == 1
    assert inventory.norms(s, w.owner)[w.facial.id]["cost_vnd"] == 100_000
    for customer in (w.mine, w.other):
        inventory.use_manually(s, w.owner, branch_id=w.branch_id, material_id=oil.id, quantity=1, customer_id=customer.id)
    lot = inventory.stock(s, w.owner, w.branch_id)["materials"][0]["lots"][0]["id"]
    used = [m for m in inventory.trace_lot(s, w.hoa, lot)["movements"] if m["kind"] == "use"]
    assert {m["customer_name"] for m in used} == {w.mine.full_name, customers.HIDDEN_NAME}
    assert all(m["cost_vnd"] is None for m in used)
    with pytest.raises(NotFound):
        inventory.customer_materials(s, w.hoa, w.other.id)

    def order(customer):
        return inventory.create_lab_order(s, w.owner, branch_id=w.branch_id, supplier_id=lab.id, customer_id=customer.id,
                                          description="Máng", due_day=date(2026, 12, 18), cost_vnd=500_000)

    ours, theirs = order(w.mine), order(w.other)
    assert [o["id"] for o in inventory.lab_orders(s, w.hoa, w.branch_id)] == [ours.id]
    with pytest.raises(NotFound):
        inventory.cancel_lab_order(s, w.hoa, theirs.id)
    with pytest.raises(Forbidden):  # what is owed to the lab is not theirs to change
        inventory.receive_lab_order(s, w.hoa, ours.id, cost_vnd=99_000_000)
    assert inventory.receive_lab_order(s, w.hoa, ours.id, cost_vnd=500_000).status == "received"


def test_restricted_drive_file_and_merge_request_names(spa):
    w, s = spa, spa.session
    folder = DriveFolder(organization_id=w.org_id, name="Kế toán", scope="shared", created_by_user_id=w.owner.user_id)
    s.add(folder)
    s.flush()
    file = DriveFile(organization_id=w.org_id, name="Chi phí.csv", content_type="text/csv", size_bytes=1, sha256="0" * 64, scope="shared",
                     folder_id=folder.id, uploaded_by_user_id=w.owner.user_id)
    s.add(file)
    s.commit()
    workspace.set_access(s, w.owner, folder.id, [{"kind": "role", "value": "accountant", "level": "view"}])
    with pytest.raises(NotFound):
        workspace.restore_file(s, w.hoa, file.id)
    customer_lifecycle.request_merge(s, w.owner, keep_id=w.mine.id, merge_id=w.other.id, reason="Nghi trùng")
    assert customer_lifecycle.merge_requests(s, w.hoa) == []
    assert len(customer_lifecycle.merge_requests(s, w.owner)) == 1
