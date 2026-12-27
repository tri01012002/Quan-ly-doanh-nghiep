"""CRM acceptance group 1 (test case sheet, Điều 2.2–2.3): duplicate branches, customer validation,
classification and hand-over with care history, role permissions (view / edit / assign / contact / export),
branch scope, locked accounts and moving an account to another branch."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from spa.main import create_app
from tests.conftest import vn

API = "/api/v1"


@pytest.fixture
def client(engine, clock):
    with TestClient(create_app()) as client:
        yield client


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login(client, email: str, password: str = "Spa-test-pass-26") -> dict:
    res = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return auth(res.json()["access_token"])


@pytest.fixture
def spa(client):
    res = client.post(f"{API}/setup/bootstrap", json={
        "organization_name": "Danama", "branch_name": "Hải Châu", "owner_email": "owner@spa.test",
        "owner_name": "Chủ spa", "owner_password": "Spa-test-pass-26"})
    branch1 = res.json()["branch_id"]
    owner = login(client, "owner@spa.test")
    client.patch(f"{API}/branches/{branch1}", headers=owner, json={"address": "274 đường 2 tháng 9, Đà Nẵng"})
    branch2 = client.post(f"{API}/branches", headers=owner, json={"name": "Sơn Trà", "address": "12 Ngô Quyền"}).json()["id"]

    def account(email, name, role, branch_id=None):
        res = client.post(f"{API}/staff-accounts", headers=owner, json={
            "email": email, "full_name": name, "password": "Spa-test-pass-26", "role": role, "branch_id": branch_id or branch1})
        assert res.status_code == 201, res.text
        if branch_id is None:  # works in both
            both = client.put(f"{API}/permissions/accounts/{res.json()['id']}", headers=owner, json={
                "reason": "Làm ở hai cơ sở", "org_scope": "branches", "branch_ids": [branch1, branch2]})
            assert both.status_code == 200, both.text
        return res.json()["id"], login(client, email)

    s = {"owner": owner, "b1": branch1, "b2": branch2}
    s["manager_id"], s["manager"] = account("ql@spa.test", "Quản lý Hà", "manager")
    s["reception_id"], s["reception"] = account("letan@spa.test", "Thảo", "receptionist", branch1)
    s["reception2_id"], s["reception2"] = account("letan2@spa.test", "Vy", "receptionist", branch2)
    s["telesale_id"], s["telesale"] = account("ts@spa.test", "Tuấn", "telesale")
    s["tech_id"], s["tech"] = account("ktv@spa.test", "Hoa", "technician", branch1)
    s["marketing_id"], s["marketing"] = account("mkt@spa.test", "Linh", "marketing")
    s["assistant_id"], s["assistant"] = account("phuta@spa.test", "Nam", "assistant", branch1)
    return s


def new_customer(client, headers, **fields):
    body = {"full_name": "Nguyễn Thị Ngọc", "phone": "0912345678", "source": "facebook", **fields}
    res = client.post(f"{API}/customers", headers=headers, json=body)
    assert res.status_code == 201, res.text
    return res.json()


# ---- TC-002-02 / TC-002-12: duplicate branch name or address
def test_duplicate_branch_name_or_address_is_refused(client, spa):
    owner = spa["owner"]
    for body, code in [({"name": "hai chau"}, "branch_name_exists"),
                       ({"name": "CN mới", "address": "274 Đường 2 Tháng 9 - Đà Nẵng"}, "branch_address_exists")]:
        res = client.post(f"{API}/branches", headers=owner, json=body)
        assert res.status_code == 409 and res.json()["error"]["code"] == code, res.text
        assert res.json()["error"]["details"]["name"] == "Hải Châu"
    res = client.patch(f"{API}/branches/{spa['b2']}", headers=owner, json={"name": "HẢI CHÂU"})
    assert res.json()["error"]["code"] == "branch_name_exists"
    # Saving a branch with its own name again is fine.
    assert client.patch(f"{API}/branches/{spa['b2']}", headers=owner, json={"name": "Sơn Trà"}).status_code == 200
    assert len(client.get(f"{API}/branches", headers=owner).json()) == 2


# ---- TC-002-16: format checks
@pytest.mark.parametrize("fields,code", [
    ({"phone": "09123"}, "invalid_phone"),
    ({"email": "ngoc@"}, "invalid_email"),
    ({"date_of_birth": "2999-01-01"}, "invalid_date_of_birth"),
    ({"full_name": "   "}, "name_required"),
    ({"lead_status": "hot"}, "invalid_lead_status"),
])
def test_customer_fields_are_validated(client, spa, fields, code):
    body = {"full_name": "Ngọc", "phone": "0912345678", **fields}
    res = client.post(f"{API}/customers", headers=spa["reception"], json=body)
    assert res.status_code == 422 and res.json()["error"]["code"] == code, res.text
    assert client.get(f"{API}/customers", headers=spa["owner"]).json() == []


# ---- TC-002-04: duplicate customer warning carries who it is
def test_duplicate_phone_reports_existing_customer(client, spa):
    first = new_customer(client, spa["reception"])
    res = client.post(f"{API}/customers", headers=spa["telesale"],
                      json={"full_name": "Ngọc", "phone": "+84 912 345 678"})
    error = res.json()["error"]
    assert res.status_code == 409 and error["code"] == "customer_exists"
    assert error["details"]["customer_id"] == first["id"]
    assert error["details"]["full_name"] == "Nguyễn Thị Ngọc"
    assert error["details"]["phone"] == "091****678"


# ---- TC-002-05 / TC-002-17: classification, hand-over, care history, edit history
def test_classify_assign_and_history(client, spa):
    customer = new_customer(client, spa["telesale"], interest="Massage cổ vai gáy", branch_id=spa["b1"], notes="Khách hỏi giá qua fanpage")
    assert customer["lead_status"] == "new" and customer["branch_id"] == spa["b1"]
    assert customer["assigned_name"] == "Tuấn"  # who brings a customer in looks after them
    cid = customer["id"]
    # Telesale calls: the status moves to "contacted" and a call-back date is set.
    res = client.post(f"{API}/customers/{cid}/activities", headers=spa["telesale"], json={
        "kind": "call", "body": "Khách hẹn cuối tuần gọi lại", "lead_status": "follow_up",
        "next_follow_up_on": "2026-12-14"})
    assert res.status_code == 201, res.text
    # Telesale cannot hand the customer to someone else (needs customers.assign)...
    res = client.patch(f"{API}/customers/{cid}", headers=spa["telesale"], json={"assigned_user_id": spa["reception_id"]})
    assert res.status_code == 403 and res.json()["error"]["code"] == "permission_denied"
    # ...the receptionist can, and can set a tier and branch.
    client.patch(f"{API}/customers/{cid}", headers=spa["manager"], json={"assigned_user_id": spa["reception_id"]})
    assert client.get(f"{API}/customers/{cid}", headers=spa["telesale"]).status_code == 404  # someone else's now
    res = client.patch(f"{API}/customers/{cid}", headers=spa["manager"], json={
        "assigned_user_id": spa["telesale_id"], "tier": "vip", "branch_id": spa["b1"], "phone": "0987654321"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["assigned_name"], body["tier"], body["branch_name"]) == ("Tuấn", "vip", "Hải Châu")

    history = client.get(f"{API}/customers/{cid}/activities", headers=spa["telesale"]).json()
    texts = [(h["kind"], h["body"], h["actor_name"]) for h in history]
    assert ("note", "Khách hỏi giá qua fanpage", "Tuấn") in texts  # the note typed at creation is shown
    assert ("call", "Khách hẹn cuối tuần gọi lại", "Tuấn") in texts
    assert ("status", "Trạng thái: Mới → Cần gọi lại", "Tuấn") in texts
    assert ("assign", "Người phụ trách: Thảo → Tuấn", "Quản lý Hà") in texts
    assert ("tier", "Phân loại: Thường → VIP", "Quản lý Hà") in texts

    changes = client.get(f"{API}/customers/{cid}/changes", headers=spa["manager"]).json()
    phone_change = next(f for c in changes for f in c["fields"] if f["field"] == "phone")
    assert (phone_change["before"], phone_change["after"]) == ("0912345678", "0987654321")
    assert changes[0]["actor_name"] == "Quản lý Hà"

    # Filters: by status, by owner, and "due a call back" (follow-up date is today).
    assert [c["id"] for c in client.get(f"{API}/customers", headers=spa["telesale"],
                                        params={"lead_status": "follow_up"}).json()] == [cid]
    assert [c["id"] for c in client.get(f"{API}/customers", headers=spa["telesale"],
                                        params={"assigned": "me"}).json()] == [cid]
    summary = client.get(f"{API}/customers/summary", headers=spa["telesale"]).json()
    assert summary["by_status"]["follow_up"] == 1 and summary["follow_up_due"] == 1


def test_booking_moves_the_customer_forward(client, spa, session):
    from spa.services import bookings, catalog, customers, employees, shifts
    from spa.tenancy import resolve_context
    from spa.models import User

    owner_user = session.query(User).filter_by(email="owner@spa.test").one()
    owner = resolve_context(session, owner_user.id, None)
    service = catalog.create_service(session, owner, code="MS", name="Massage", category="spa",
                                     duration_minutes=60, buffer_minutes=0, price_vnd=300_000, resource_types=[])
    emp = employees.create_employee(session, owner, branch_id=spa["b2"], code="K1", full_name="Mai",
                                    department="technician")
    employees.set_skills(session, owner, emp.id, [(service.id, 2)])
    shifts.create_shifts(session, owner, [{"employee_id": emp.id, "start_at": vn(9), "end_at": vn(17)}])
    customer = customers.create_customer(session, owner, full_name="Khách A", phone="0900000001")
    booking, _ = bookings.create_booking(session, owner, branch_id=spa["b2"], service_id=service.id,
                                         customer_id=customer.id, start_at=vn(10), idempotency_key="k-1")
    session.refresh(customer)
    assert (customer.lead_status, customer.branch_id) == ("booked", spa["b2"])
    bookings.check_in(session, owner, booking.id)
    bookings.complete(session, owner, booking.id)
    session.refresh(customer)
    assert customer.lead_status == "customer"


# ---- TC-002-18: search with or without accents, part of a name or phone
def test_search_ignores_accents(client, spa):
    new_customer(client, spa["reception"])
    new_customer(client, spa["reception"], full_name="Trần Văn Đức", phone="0911222333")
    for q, expected in [("ngoc", ["Nguyễn Thị Ngọc"]), ("Ngọc", ["Nguyễn Thị Ngọc"]), ("duc", ["Trần Văn Đức"]),
                        ("thi ng", ["Nguyễn Thị Ngọc"]), ("222", ["Trần Văn Đức"]), ("0912345678", ["Nguyễn Thị Ngọc"])]:
        names = [c["full_name"] for c in client.get(f"{API}/customers", headers=spa["owner"], params={"q": q}).json()]
        assert names == expected, q


# ---- TC-002-03 / TC-002-15 / TC-002-20: permissions and branch scope, enforced by the API
def test_roles_contact_masking_and_export(client, spa):
    cid = new_customer(client, spa["reception"], email="ngoc@example.com", notes="Dị ứng tinh dầu")["id"]
    # Technician: only customers they serve or were given (acceptance sheet, "Hướng dẫn"), nobody else.
    assert client.get(f"{API}/customers/{cid}", headers=spa["tech"]).status_code == 404
    assert client.get(f"{API}/customers", headers=spa["tech"]).json() == []
    client.patch(f"{API}/customers/{cid}", headers=spa["owner"], json={"assigned_user_id": spa["tech_id"]})
    # Then the record, but not contact details, and no editing.
    seen = client.get(f"{API}/customers/{cid}", headers=spa["tech"]).json()
    assert seen["phone"] == "091****678" and seen["email"] is None and seen["notes"] is None and seen["contact_hidden"]
    listed = client.get(f"{API}/customers", headers=spa["tech"]).json()
    assert listed[0]["phone"] == "091****678"
    notes = client.get(f"{API}/customers/{cid}/activities", headers=spa["tech"]).json()
    assert not any("Dị ứng" in n["body"] for n in notes)
    res = client.patch(f"{API}/customers/{cid}", headers=spa["tech"], json={"full_name": "x"})
    assert res.status_code == 403 and res.json()["error"]["code"] == "permission_denied"

    # Export: manager yes, marketing no, even calling the URL directly.
    res = client.get(f"{API}/customers/export", headers={**spa["manager"], "X-Export-Reason": "Kiem thu"})
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    assert "0912345678" in res.content.decode("utf-8-sig")
    assert client.get(f"{API}/customers/export", headers={**spa["marketing"], "X-Export-Reason": "Kiem thu"}).status_code == 403
    assert client.get(f"{API}/customers/export").status_code == 401

    # The owner withdraws export from managers and gives contact details to technicians.
    res = client.put(f"{API}/permissions", headers=spa["owner"], json=[
        {"permission": "customers.export", "role": "manager", "allowed": False},
        {"permission": "customers.contact", "role": "technician", "allowed": True}])
    assert res.status_code == 200, res.text
    assert client.get(f"{API}/customers/export", headers={**spa["manager"], "X-Export-Reason": "Kiem thu"}).status_code == 403
    assert client.get(f"{API}/customers/{cid}", headers=spa["tech"]).json()["phone"] == "0912345678"
    assert "customers.contact" in client.get(f"{API}/auth/me", headers=spa["tech"]).json()["permissions"]
    # Managers see the matrix but cannot change it; the owner's own permissions are fixed.
    assert client.get(f"{API}/permissions", headers=spa["manager"]).status_code == 200
    assert client.put(f"{API}/permissions", headers=spa["manager"], json=[]).status_code == 403
    res = client.put(f"{API}/permissions", headers=spa["owner"],
                     json=[{"permission": "customers.view", "role": "owner", "allowed": False}])
    assert res.json()["error"]["code"] == "owner_permissions_fixed"
    # Every change is in the change log.
    log = client.get(f"{API}/config-changes", headers=spa["owner"], params={"entity_type": "permission"}).json()
    assert len(log) == 2
    matrix = client.post(f"{API}/permissions/reset", headers=spa["owner"]).json()
    export = next(p for p in matrix["permissions"] if p["key"] == "customers.export")
    assert export["roles"]["manager"] is True


def test_branch_limited_accounts_do_not_see_other_branches(client, spa):
    mine = new_customer(client, spa["reception"])  # created by a branch-1 account: branch 1
    assert mine["branch_id"] == spa["b1"]
    other = new_customer(client, spa["reception2"], full_name="Lê Văn Bình", phone="0933444555")
    assert other["branch_id"] == spa["b2"]

    names = [c["full_name"] for c in client.get(f"{API}/customers", headers=spa["reception"]).json()]
    assert names == ["Nguyễn Thị Ngọc"]
    # Opening, editing or reading the history of the other branch's customer: not found, nothing leaks.
    for method, url, body in [("get", f"/customers/{other['id']}", None),
                              ("patch", f"/customers/{other['id']}", {"full_name": "x"}),
                              ("get", f"/customers/{other['id']}/activities", None)]:
        res = client.request(method, f"{API}{url}", headers=spa["reception"], json=body)
        assert res.status_code == 404, (url, res.text)
    # A returning customer of the other branch can still be found to book a visit, by the full phone number, masked.
    # Not in the customer list, nor by a part of the number or the name.
    assert client.get(f"{API}/customers", headers=spa["reception"], params={"q": "0933444555"}).json() == []
    for part in ("093344455", "Lê Văn Bình"):
        assert client.get(f"{API}/customers", headers=spa["reception"], params={"q": part, "desk": True}).json() == []
    found = client.get(f"{API}/customers", headers=spa["reception"], params={"q": "0933444555", "desk": True}).json()
    assert [(c["full_name"], c["phone"]) for c in found] == [("Lê Văn Bình", "093****555")]
    # Accounts not limited to a branch see both.
    assert len(client.get(f"{API}/customers", headers=spa["manager"]).json()) == 2


# ---- TC-002-13 / TC-002-14: moving an account, locking an account
def test_branch_move_and_lock_take_effect_immediately(client, spa):
    other = new_customer(client, spa["reception2"], full_name="Lê Văn Bình", phone="0933444555")
    token = spa["reception"]
    client.put(f"{API}/permissions", headers=spa["owner"], json=[  # a desk that looks after the whole branch
        {"permission": "customers.everyone", "role": "receptionist", "allowed": True}])
    assert client.get(f"{API}/customers/{other['id']}", headers=token).status_code == 404
    res = client.patch(f"{API}/staff-accounts/{spa['reception_id']}", headers=spa["owner"], json={"branch_id": spa["b2"]})
    assert res.status_code == 200, res.text
    # Same token, next request: the new branch applies and the old one is gone.
    assert client.get(f"{API}/customers/{other['id']}", headers=token).status_code == 200
    assert client.get(f"{API}/auth/me", headers=token).json()["branch_id"] == spa["b2"]

    client.patch(f"{API}/staff-accounts/{spa['reception_id']}", headers=spa["owner"], json={"active": False})
    assert client.get(f"{API}/customers", headers=token).status_code in (401, 403)  # open session stops working
    assert client.post(f"{API}/auth/login", json={"email": "letan@spa.test", "password": "Spa-test-pass-26"}).status_code \
        in (401, 403)
    # The account's history stays.
    assert client.get(f"{API}/customers/{other['id']}", headers=spa["owner"]).status_code == 200


def test_assistant_role_exists(client, spa):
    me = client.get(f"{API}/auth/me", headers=spa["assistant"]).json()
    assert me["role"] == "assistant" and "customers.view" in me["permissions"]
    assert "customers.edit" not in me["permissions"]
