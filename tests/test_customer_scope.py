"""Who sees which customers (yêu cầu 26/12/2026): the owner all of them, a manager those of their spa, staff only their own.
Checked at the server, on every screen that lists or opens a customer."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import update

from spa.errors import Forbidden, NotFound
from spa.models import CareTask, ChannelAccount, Conversation, Customer, DataScope, Membership, User
from spa.services import (
    bookings, calendar, conversations, crm, customer_lifecycle, customers, finance, permission_admin, permissions,
    records, setup,
)
from spa.tenancy import resolve_context
from tests.conftest import vn
from tests.test_api import auth, client, login  # noqa: F401

STAFF = ("receptionist", "telesale", "marketing", "technician", "doctor", "assistant", "cashier", "accountant",
         "chief_accountant")


def _names(w, ctx, **filters) -> set[str]:
    return {c.full_name for c in customers.search_customers(w.session, ctx, limit=500, **filters)}


def _account(w, role, branch_id=None, employee=None):
    w._seq += 1
    user = setup.create_staff_account(w.session, w.owner, email=f"scope{w._seq}@spa.test", full_name=f"{role} {w._seq}",
                                      password="Spa-test-pass-26", role=role, branch_id=branch_id or w.branch_id,
                                      employee_id=employee.id if employee else None)
    if branch_id is None:
        w.session.execute(update(Membership).where(Membership.user_id == user.id).values(org_scope="all", branch_id=None))
        w.session.commit()
    return resolve_context(w.session, user.id, None)


def _book(w, customer, *, by=None, branch_id=None, employee=None, hour=10, sales=None):
    booking, _ = bookings.create_booking(
        w.session, by or w.owner, branch_id=branch_id or w.branch_id, customer_id=customer.id, service_id=w.facial.id,
        start_at=vn(hour), idempotency_key=w.key(), employee_id=employee.id if employee else None, sales_employee_id=sales)
    return booking


@pytest.fixture
def two(world):
    """Khách 1, 2: branch 1. Khách 3: branch 2. Khách 4, 5: no branch has taken them yet. Nobody looks after anyone."""
    w = world
    permissions.reset(w.session, w.owner)  # the defaults of a new spa, with a front desk kept to its own customers
    permissions.set_matrix(w.session, w.owner, [{"permission": "customers.everyone", "role": "receptionist", "allowed": False}])
    w.branch2 = setup.create_branch(w.session, w.owner, name="Chi nhánh 2", timezone="Asia/Ho_Chi_Minh", address=None,
                                    phone=None).id
    for i, branch in ((0, w.branch_id), (1, w.branch_id), (2, w.branch2)):
        w.customers[i].branch_id = branch
    w.session.commit()
    return w


def test_owner_all_manager_their_spa_staff_nobody_until_given(two):
    w = two
    everyone = {f"Khách {i}" for i in range(1, 6)}
    assert _names(w, w.owner) == everyone
    assert customers.counts(w.session, w.owner)["scope"]["kind"] == "all"
    one, second = _account(w, "manager", w.branch_id), _account(w, "manager", w.branch2)
    assert _names(w, one) == {"Khách 1", "Khách 2", "Khách 4", "Khách 5"}
    assert _names(w, second) == {"Khách 3", "Khách 4", "Khách 5"}
    summary = customers.counts(w.session, one)
    assert summary["total"] == 4 and summary["scope"] == {"kind": "branch", "branch_name": "Chi nhánh 1"}
    # Neither by the whole phone number nor by the id.
    assert _names(w, one, q=w.customers[2].phone) == set()
    with pytest.raises(NotFound):
        customers.get_visible_customer(w.session, one, w.customers[2].id)
    with pytest.raises(NotFound):
        crm.profile(w.session, one, w.customers[2].id)
    # Someone new served at branch 1 is branch 1's: branch 2 stops seeing them. A visitor from branch 2 is in both.
    _book(w, w.customers[3], hour=10)
    _book(w, w.customers[2], hour=13)
    assert _names(w, one) == everyone
    assert _names(w, second) == {"Khách 3", "Khách 5"}
    # A manager without a branch runs the whole chain.
    assert _names(w, _account(w, "manager")) == everyone
    for role in STAFF:
        ctx = _account(w, role, w.branch_id)
        expected = {"Khách 3", "Khách 4"} if role in ("cashier", "accountant", "chief_accountant") else set()
        assert _names(w, ctx) == expected, role
        assert customers.counts(w.session, ctx)["total"] == len(expected), role
        with pytest.raises(NotFound):
            customers.get_visible_customer(w.session, ctx, w.customers[0].id)


def test_what_makes_a_customer_mine(two):
    w = two
    s = w.session
    lan = _account(w, "receptionist", w.branch_id, w.employees["Lan"])
    tuan = _account(w, "telesale", w.branch_id, w.employees["Tuấn"])
    hoa = _account(w, "technician", w.branch_id, w.employees["Hoa"])
    manager = _account(w, "manager", w.branch_id)
    c1, c2, c4, c5 = (w.customers[i] for i in (0, 1, 3, 4))

    # Given by the manager: theirs, and nobody else's.
    customers.update_customer(s, manager, c1.id, assigned_user_id=lan.user_id)
    assert _names(w, lan) == {"Khách 1"} and _names(w, tuan) == set()
    # Their colleague books a visit for Lan's customer and sells it: that does not open the record.
    _book(w, c1, by=tuan, employee=w.employees["Hoa"], sales=w.employees["Tuấn"].id)
    assert _names(w, tuan) == set()
    assert _names(w, hoa) == {"Khách 1"}  # does the service
    # Nobody's customer: whoever books the visit looks after them, until the manager gives them to somebody.
    booking = _book(w, c2, by=tuan, employee=w.employees["Mai"], hour=13)
    assert _names(w, tuan) == {"Khách 2"}
    customers.update_customer(s, manager, c2.id, assigned_user_id=lan.user_id)
    assert _names(w, tuan) == set() and _names(w, lan) == {"Khách 1", "Khách 2"}
    bookings.cancel(s, manager, booking.id, "Khách bận")
    # An open care task brings the customer for as long as it is open.
    task = CareTask(organization_id=w.org_id, customer_id=c4.id, assigned_user_id=tuan.user_id, kind="call_back",
                    title="Gọi lại", due_at=vn(15), status="open")
    s.add(task)
    s.commit()
    assert _names(w, tuan) == {"Khách 4"}
    task.status = "done"
    task.done_at = vn(16)
    s.commit()
    assert _names(w, tuan) == set()
    # A new customer belongs to who writes them down; a manager's or owner's stays free to give.
    new = customers.create_customer(s, tuan, full_name="Khách mới", phone="0911222333", source="phone")
    assert new.assigned_user_id == tuan.user_id and _names(w, tuan) == {"Khách mới"} and _names(w, lan) == {"Khách 1", "Khách 2"}
    assert customers.create_customer(s, manager, full_name="Khách QL", phone="0911222334", source="phone").assigned_user_id is None
    # Asked again: an unowned customer goes to who wrote the lead down, a colleague's stays the colleague's.
    customer_lifecycle.record_lead_api(s, tuan, c5.id, source="phone")
    customer_lifecycle.record_lead_api(s, tuan, c1.id, source="phone")
    assert _names(w, tuan) == {"Khách mới", "Khách 5"}
    assert s.get(Customer, c1.id).assigned_user_id == lan.user_id


def test_the_other_screens_follow(two):
    w = two
    s = w.session
    lan = _account(w, "receptionist", w.branch_id, w.employees["Lan"])
    tuan = _account(w, "telesale", w.branch_id, w.employees["Tuấn"])
    manager = _account(w, "manager", w.branch_id)
    c1 = w.customers[0]
    customers.update_customer(s, manager, c1.id, assigned_user_id=lan.user_id)

    # Customer 360, its pipeline.
    assert [r["full_name"] for r in crm.list_customers(s, lan)["items"]] == ["Khách 1"]
    assert crm.list_customers(s, tuan)["total"] == 0 and sum(crm.pipeline(s, tuan)["stages"].values()) == 0
    with pytest.raises(NotFound):
        crm.profile(s, tuan, c1.id)

    # Inbox: their own, and chats nobody has taken; not a colleague's.
    account = ChannelAccount(organization_id=w.org_id, branch_id=w.branch_id, channel="webchat", display_name="Web",
                             external_id="web-1")
    s.add(account)
    s.flush()
    chats = {}
    for key, fields in {"lan": {"customer_id": c1.id}, "free": {}, "taken": {"assigned_user_id": lan.user_id}}.items():
        chats[key] = Conversation(organization_id=w.org_id, branch_id=w.branch_id, channel_account_id=account.id, channel="webchat",
                                  external_user_id=key, last_message_at=vn(8), **fields)
        s.add(chats[key])
    s.commit()

    def inbox(ctx):
        rows = conversations.list_conversations(s, ctx)
        return {(r["id"] if isinstance(r, dict) else r.id) for r in rows}

    assert inbox(manager) == inbox(lan) == {c.id for c in chats.values()}
    assert inbox(tuan) == {chats["free"].id}
    with pytest.raises(NotFound):
        conversations.get_conversation(s, tuan, chats["lan"].id)
    # Linking a free chat to a colleague's customer would open that customer's record.
    conversations.get_conversation(s, tuan, chats["free"].id)
    with pytest.raises(NotFound):
        conversations.link_customer(s, tuan, chats["free"].id, c1.id)

    # Care records.
    record = records.create_record(s, lan, customer_id=c1.id, branch_id=w.branch_id, model="aesthetic", title="Trị nám")
    doctor = _account(w, "doctor", w.branch_id)
    assert records.list_records(s, doctor) == []
    for call in (lambda: records.get_record(s, doctor, record.id),
                 lambda: records.create_record(s, doctor, customer_id=c1.id, branch_id=w.branch_id, model="aesthetic", title="X")):
        with pytest.raises(NotFound):
            call()
    assert [r["id"] for r in records.list_records(s, manager)] == [record.id]

    # The calendar: the desk receives everybody, a telesale only sees that the hour is taken.
    _book(w, c1, employee=w.employees["Hoa"], hour=10)
    day = {ctx.role: calendar.day_view(s, ctx, branch_id=w.branch_id, day=date(2026, 12, 14))["bookings"][0]
           for ctx in (lan, tuan, manager, _account(w, "receptionist", w.branch_id))}
    assert (day["manager"]["customer_name"], day["manager"]["customer_phone"]) == ("Khách 1", c1.phone)
    assert (day["receptionist"]["customer_name"], day["receptionist"]["customer_phone"]) == ("Khách 1", None)
    assert (day["telesale"]["customer_name"], day["telesale"]["customer_phone"]) == (customers.HIDDEN_NAME, None)
    assert day["manager"]["customer_open"] and not day["telesale"]["customer_open"]


def test_handing_a_customer_over(two):
    w = two
    s = w.session
    lan, tuan = _account(w, "receptionist", w.branch_id), _account(w, "telesale", w.branch_id)
    c1, c2 = w.customers[0], w.customers[1]
    for c, ctx in ((c1, lan), (c2, tuan)):
        customers.update_customer(s, w.owner, c.id, assigned_user_id=ctx.user_id)
    # A telesale may not give customers away (customers.assign), in either screen; the front desk may.
    for call in (lambda: customers.update_customer(s, tuan, c2.id, assigned_user_id=lan.user_id),
                 lambda: crm.update_lead(s, tuan, c2.id, assigned_user_id=lan.user_id)):
        with pytest.raises(Forbidden):
            call()
        s.rollback()
    assert crm.update_lead(s, lan, c1.id, assigned_user_id=tuan.user_id)["handed_over"]
    assert _names(w, lan) == set() and _names(w, tuan) == {"Khách 1", "Khách 2"}


def test_plans_and_money(two):
    w = two
    s = w.session
    lan = _account(w, "receptionist", w.branch_id, w.employees["Lan"])
    other = _account(w, "receptionist", w.branch_id)
    cashier, accountant = _account(w, "cashier", w.branch_id), _account(w, "accountant")
    c1 = w.customers[0]
    customers.update_customer(s, w.owner, c1.id, assigned_user_id=lan.user_id)
    plan = finance.create_plan(s, lan, branch_id=w.branch_id, customer_id=c1.id, title="Trị nám",
                               items=[{"service_id": w.laser.id, "quantity": 2}])
    plan_id = plan["id"] if isinstance(plan, dict) else plan.id
    assert finance.customer_account(s, lan, c1.id)["customer"]["full_name"] == "Khách 1"
    for call in (lambda: finance.customer_account(s, other, c1.id), lambda: finance.get_plan(s, other, plan_id)):
        with pytest.raises(NotFound):
            call()
    assert finance.quotes(s, other, w.branch_id) == [] and len(finance.quotes(s, lan, w.branch_id)) == 1
    # Whoever takes the money: this customer has a plan here now, so they are in the list too.
    assert _names(w, cashier) == _names(w, accountant) == {"Khách 1"}
    # Somebody else standing at the desk: found by the whole phone number, masked, and their account opens.
    found = customers.search_customers(s, cashier, q=w.customers[2].phone, desk=True)
    out = customers.to_out(s, cashier, found)
    assert [(c["full_name"], c["contact_hidden"]) for c in out] == [("Khách 3", True)] and "****" in out[0]["phone"]
    assert finance.customer_account(s, cashier, w.customers[2].id)["customer"]["full_name"] == "Khách 3"
    # The desk lookup is for whoever books or takes money.
    assert customers.search_customers(s, _account(w, "technician", w.branch_id), q=w.customers[2].phone, desk=True) == []
    assert customers.search_customers(s, other, q=w.customers[2].phone[:-1], desk=True) == []


def test_the_owner_can_open_the_branch_to_a_role(two):
    """By default (spec 26/12/2026) the front desk has the customers of its branch."""
    w = two
    lan = _account(w, "receptionist", w.branch_id)
    assert _names(w, lan) == set()
    permissions.set_matrix(w.session, w.owner, [{"permission": "customers.everyone", "role": "receptionist", "allowed": True}])
    assert _names(w, lan) == {"Khách 1", "Khách 2", "Khách 4", "Khách 5"}  # still not branch 2's
    with pytest.raises(Forbidden):
        permissions.set_matrix(w.session, _account(w, "manager"), [])


def test_only_the_owner_and_the_accountants_see_widely(two):
    w = two
    save = lambda role, scope, **more: permission_admin.save(w.session, w.owner, scopes=[  # noqa: E731
        {"role": role, "resource": "customers", "scope": scope, **more}])
    for role in ("technician", "doctor", "assistant", "telesale", "marketing", "team_lead"):
        for scope in ("all", "company", "brand", "branch", "selected", "department"):
            with pytest.raises(Forbidden):
                save(role, scope, branch_ids=[w.branch_id])
    for role in ("manager_spa", "receptionist", "cashier"):
        with pytest.raises(Forbidden):
            save(role, "all")
    w.session.rollback()
    save("accountant", "brand")
    # A wide choice kept from before no longer counts for staff.
    hoa = _account(w, "technician", w.branch_id, w.employees["Hoa"])
    w.session.add(DataScope(organization_id=w.org_id, subject_type="role", subject_id="technician", resource="customers",
                            action="", scope="all"))
    w.session.commit()
    permissions.clear_cache(w.session)
    assert _names(w, hoa) == set()
    # Neither is the whole spa given to such an account.
    with pytest.raises(Forbidden):
        permission_admin.save_account(w.session, w.owner, hoa.user_id, reason="Thử", org_scope="all")
    w.session.rollback()
    with pytest.raises(Forbidden):
        setup.create_staff_account(w.session, w.owner, email="rong@spa.test", full_name="Rộng", password="Spa-test-pass-26",
                                   role="manager", branch_id=None, employee_id=None, all_branches=True)


def test_performed_shows_what_the_technician_does(two):
    w = two
    permission_admin.save(w.session, w.owner, scopes=[{"role": "technician", "resource": "customers", "scope": "performed"}])
    hoa = _account(w, "technician", w.branch_id, w.employees["Hoa"])
    tele = _account(w, "telesale", w.branch_id)
    c1, c2 = w.customers[0], w.customers[1]
    c1.assigned_user_id = tele.user_id  # sold by the telesale, done by Hoa
    c2.assigned_user_id = tele.user_id
    w.session.commit()
    _book(w, c1, employee=w.employees["Hoa"])
    assert _names(w, hoa) == {"Khách 1"} and _names(w, tele) == {"Khách 1", "Khách 2"}
    row = customers.to_out(w.session, hoa, [c1])[0]
    assert row["my_work"]["service"] == w.facial.name
    assert customers.to_out(w.session, w.owner, [c1])[0]["my_work"] is None
    assert customers.counts(w.session, hoa)["scope"] == {"kind": "served"}
    # The telesale sees the hour as taken, its own customers by name.
    assert [b["customer_name"] for b in calendar.day_view(w.session, tele, branch_id=w.branch_id, day=vn(10).date())["bookings"]] == ["Khách 1"]


# Where a name is shown on purpose: whoever receives people sees the day's visits; an invoice, a stock slip or a commission
# line keeps its row with the name hidden, so those are not here.
AT_THE_DESK = {"/calendar/day", "/bookings", "/work/queue", "/notifications"}


def test_no_list_gives_a_colleagues_customer_away(two, client):  # noqa: F811
    """Every list and report of the API, as each kind of staff: never the name or phone of somebody else's customer."""
    w = two
    s = w.session
    c1, c2 = w.customers[0], w.customers[1]
    c1.full_name, c2.full_name = "Trịnh Hoài Bí Mật", "Khách Của Mình"
    s.commit()
    booking = _book(w, c1, employee=w.employees["Hoa"], hour=9)
    booking.note = "Ghi chú riêng tư"
    s.commit()
    bookings.check_in(s, w.owner, booking.id)
    bookings.complete(s, w.owner, booking.id)
    _book(w, c1, employee=w.employees["Mai"], hour=13)
    finance.create_plan(s, w.owner, branch_id=w.branch_id, customer_id=c1.id, title="Báo giá",
                        items=[{"service_id": w.laser.id, "quantity": 1}])
    records.create_record(s, w.owner, customer_id=c1.id, branch_id=w.branch_id, model="aesthetic", title="Trị nám")
    twin = customers.create_customer(s, w.owner, full_name="Trịnh Hoài Bí Mật", phone="0900000009", source="phone", branch_id=w.branch_id)
    customer_lifecycle.request_merge(s, w.owner, keep_id=c1.id, merge_id=twin.id, reason="Trùng")

    paths = []
    values = {"branch_id": w.branch_id, "start_day": "2026-12-01", "end_day": "2026-12-31", "start": "2026-12-01", "end": "2026-12-31",
              "month": "2026-12", "year": "2026", "day": "2026-12-14", "q": "khach", "quarter": "4", "period": "2026-12"}
    for path, ops in client.get("/openapi.json").json()["paths"].items():
        params = [p for p in ops.get("get", {}).get("parameters", []) if p["in"] == "query"]
        if "get" in ops and path.startswith("/api/v1") and "{" not in path and all(p["name"] in values for p in params if p.get("required")):
            paths.append((path, {p["name"]: values[p["name"]] for p in params
                                 if p.get("required") or p["name"] in ("branch_id", "start_day", "end_day", "day")}))
    paths += [(f"/api/v1/dashboard/detail/{m}", {k: values[k] for k in ("branch_id", "start_day", "end_day")})
              for m in ("new_customers", "bookings", "revenue", "served_customers", "quotes_sent")]
    assert len(paths) > 100
    for role in ("receptionist", "telesale", "marketing", "doctor", "assistant"):
        ctx = _account(w, role, w.branch_id)
        c2.assigned_user_id = ctx.user_id
        s.commit()
        headers = auth(login(client, s.get(User, ctx.user_id).email))
        assert "Khách Của Mình" in client.get("/api/v1/customers", headers=headers).text, role
        for path, params in paths:
            if role == "receptionist" and path.removeprefix("/api/v1") in AT_THE_DESK:
                continue
            res = client.get(path, headers=headers, params=params)
            if res.status_code == 200:
                for secret in ("Bí Mật", c1.phone, twin.phone, "Ghi chú riêng tư"):
                    assert secret not in res.text, (role, path, secret)
        res = client.get(f"/api/v1/bookings/{booking.id}", headers=headers)
        if res.status_code == 200:  # the hour is taken; what was written about the customer only to who receives them
            assert res.json()["note"] == ("Ghi chú riêng tư" if role == "receptionist" else None), role
