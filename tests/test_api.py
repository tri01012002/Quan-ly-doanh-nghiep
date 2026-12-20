"""End-to-end through HTTP: setup, catalog, staff, shifts, availability, booking, reports."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from spa.main import create_app
from spa.models import Branch, Membership, Organization, ScheduleLock, User
from spa.security import hash_password
from tests.conftest import vn

API = "/api/v1"


@pytest.fixture
def client(engine, clock):
    with TestClient(create_app()) as client:
        yield client


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def login(client, email: str, password: str = "Spa-test-pass-26") -> str:
    res = client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_full_front_desk_flow(client):
    res = client.post(f"{API}/setup/bootstrap", json={
        "organization_name": "Spa Demo", "branch_name": "Quận 1", "owner_email": "owner@spa.test",
        "owner_name": "Chủ spa", "owner_password": "Spa-test-pass-26"})
    assert res.status_code == 201, res.text
    branch_id = res.json()["branch_id"]
    assert client.post(f"{API}/setup/bootstrap", json={
        "organization_name": "x", "branch_name": "x", "owner_email": "x@x.vn", "owner_name": "x",
        "owner_password": "Spa-test-pass-26"}).status_code == 409
    owner = auth(login(client, "owner@spa.test"))
    assert client.get(f"{API}/auth/me").status_code == 401

    service = client.post(f"{API}/services", headers=owner, json={
        "code": "NIENG", "name": "Tư vấn niềng răng", "category": "dental", "duration_minutes": 45,
        "buffer_minutes": 15, "price_vnd": 300000, "resource_types": ["dental_chair"]}).json()
    assert service["resource_types"] == ["dental_chair"]
    client.post(f"{API}/resources", headers=owner,
                json={"branch_id": branch_id, "name": "Ghế 1", "resource_type": "dental_chair"})
    doctor = client.post(f"{API}/employees", headers=owner, json={
        "branch_id": branch_id, "code": "BS01", "full_name": "BS. Minh", "department": "doctor"}).json()
    telesale_emp = client.post(f"{API}/employees", headers=owner, json={
        "branch_id": branch_id, "code": "TS01", "full_name": "Tuấn", "department": "telesale"}).json()
    client.put(f"{API}/employees/{doctor['id']}/skills", headers=owner, json=[{"service_id": service["id"], "level": 3}])
    res = client.post(f"{API}/shifts", headers=owner, json={"shifts": [
        {"employee_id": doctor["id"], "start_at": vn(8).isoformat(), "end_at": vn(12).isoformat()}]})
    assert res.status_code == 201, res.text
    client.post(f"{API}/staff-accounts", headers=owner, json={
        "email": "tuan@spa.test", "full_name": "Tuấn", "password": "Spa-test-pass-26", "role": "telesale",
        "employee_id": telesale_emp["id"]})
    telesale = auth(login(client, "tuan@spa.test"))

    # Telesale cannot change the price list.
    res = client.post(f"{API}/services", headers=telesale, json={
        "code": "X", "name": "X", "duration_minutes": 30})
    assert res.status_code == 403 and res.json()["error"]["code"] == "settings_owner_only"

    customer = client.post(f"{API}/customers", headers=telesale, json={
        "full_name": "Chị Ngọc", "phone": "+84 912 345 678", "source": "tiktok", "marketing_consent": True}).json()
    assert customer["phone"] == "0912345678"
    dup = client.post(f"{API}/customers", headers=telesale, json={"full_name": "Ngọc", "phone": "0912345678"})
    assert dup.status_code == 409 and dup.json()["error"]["details"]["customer_id"] == customer["id"]

    slots = client.get(f"{API}/availability", headers=telesale, params={
        "branch_id": branch_id, "service_id": service["id"], "day": "2026-12-14"}).json()
    assert slots[0]["start_at"].startswith("2026-12-14T01:00:00")  # 08:00 in Vietnam
    assert slots[-1]["employees"][0]["full_name"] == "BS. Minh"

    body = {"branch_id": branch_id, "customer_id": customer["id"], "service_id": service["id"],
            "start_at": slots[0]["start_at"], "hold": True, "channel": "phone", "idempotency_key": "call-0001"}
    created = client.post(f"{API}/bookings", headers=telesale, json=body)
    assert created.status_code == 201, created.text
    replay = client.post(f"{API}/bookings", headers=telesale, json=body)
    assert replay.status_code == 200 and replay.json()["id"] == created.json()["id"]
    booking = created.json()
    assert booking["status"] == "held" and booking["sales_employee_id"] == telesale_emp["id"]

    confirmed = client.post(f"{API}/bookings/{booking['id']}/confirm", headers=telesale, json={"expected_version": 1})
    assert confirmed.json()["status"] == "confirmed"
    clash = client.post(f"{API}/bookings", headers=owner, json={**body, "idempotency_key": "call-0002"})
    assert clash.status_code == 409 and clash.json()["error"]["code"] == "customer_busy"

    report = client.get(f"{API}/reports/utilization", headers=owner,
                        params={"branch_id": branch_id, "start_day": "2026-12-14", "end_day": "2026-12-14"}).json()
    assert report["employees"][0]["booked_minutes"] == 60
    assert client.get(f"{API}/reports/kpi", headers=telesale,
                      params={"branch_id": branch_id, "start_day": "2026-12-14", "end_day": "2026-12-14"}).status_code == 403


def test_other_organization_cannot_see_data(client, session):
    client.post(f"{API}/setup/bootstrap", json={
        "organization_name": "Spa A", "branch_name": "A1", "owner_email": "a@spa.test",
        "owner_name": "A", "owner_password": "Spa-test-pass-26"})
    owner_a = auth(login(client, "a@spa.test"))
    customer = client.post(f"{API}/customers", headers=owner_a,
                           json={"full_name": "Khách A", "phone": "0987654321"}).json()

    org_b = Organization(name="Spa B")
    session.add(org_b)
    session.flush()
    branch_b = Branch(organization_id=org_b.id, name="B1")
    user_b = User(email="b@spa.test", full_name="B", password_hash=hash_password("Spa-test-pass-26"))
    session.add_all([branch_b, user_b])
    session.flush()
    session.add_all([ScheduleLock(branch_id=branch_b.id), Membership(organization_id=org_b.id, user_id=user_b.id, role="owner")])
    session.commit()

    owner_b = auth(login(client, "b@spa.test"))
    assert client.get(f"{API}/customers/{customer['id']}", headers=owner_b).status_code == 404
    assert client.get(f"{API}/customers", headers=owner_b).json() == []
    assert client.get(f"{API}/branches", headers=owner_b).json()[0]["name"] == "B1"


def test_spa_and_branch_settings_over_http(client):
    res = client.post(f"{API}/setup/bootstrap", json={
        "organization_name": "Spa Demo", "branch_name": "Quận 1", "owner_email": "owner@spa.test",
        "owner_name": "Chủ spa", "owner_password": "Spa-test-pass-26"})
    branch_id = res.json()["branch_id"]
    owner = auth(login(client, "owner@spa.test"))
    res = client.patch(f"{API}/organization", headers=owner, json={"name": "Spa Hoa Mộc"})
    assert res.status_code == 200 and client.get(f"{API}/organization", headers=owner).json()["name"] == "Spa Hoa Mộc"
    # Only the fields sent change.
    res = client.patch(f"{API}/branches/{branch_id}", headers=owner, json={"phone": "1900 1234"})
    assert res.status_code == 200, res.text
    assert (res.json()["name"], res.json()["phone"]) == ("Quận 1", "1900 1234")
    assert client.patch(f"{API}/branches/{branch_id}", headers=owner, json={"phone": "abc"}).json()["error"]["code"] \
        == "invalid_phone"
    second = client.post(f"{API}/branches", headers=owner, json={"name": "Quận 3"}).json()
    assert client.patch(f"{API}/branches/{second['id']}", headers=owner, json={"is_active": False}).status_code == 200
    assert [b["name"] for b in client.get(f"{API}/branches", headers=owner).json()] == ["Quận 1"]
    assert len(client.get(f"{API}/branches", headers=owner, params={"include_inactive": True}).json()) == 2


def test_config_changes_are_attributed_to_the_signed_in_user(client):
    res = client.post(f"{API}/setup/bootstrap", json={
        "organization_name": "Spa Demo", "branch_name": "Quận 1", "owner_email": "owner@spa.test",
        "owner_name": "Chủ spa", "owner_password": "Spa-test-pass-26"})
    owner = auth(login(client, "owner@spa.test"))
    service = client.post(f"{API}/services", headers=owner, json={
        "code": "FACIAL", "name": "Chăm sóc da", "category": "spa", "duration_minutes": 60,
        "price_vnd": 500000, "resource_types": []}).json()
    client.post(f"{API}/staff-accounts", headers=owner, json={
        "email": "ql@spa.test", "full_name": "Quản lý Hà", "password": "Spa-test-pass-26", "role": "manager"})
    manager = auth(login(client, "ql@spa.test"))
    res = client.patch(f"{API}/services/{service['id']}", headers=manager, json={"price_vnd": 1})
    assert res.status_code == 403 and res.json()["error"]["code"] == "settings_owner_only"  # settings: owner only
    assert client.patch(f"{API}/services/{service['id']}", headers=owner, json={"price_vnd": 450000}).status_code == 200

    # Excel: the change log is the owner's and the chief accountant's; a manager only if granted.
    assert client.get(f"{API}/config-changes", headers=manager).status_code == 403
    rows = client.get(f"{API}/config-changes", headers=owner, params={"entity_type": "service"}).json()
    assert [(r["action"], r["actor_name"]) for r in rows] == [("update", "Chủ spa"), ("create", "Chủ spa")]
    assert rows[0]["changes"] == {"price_vnd": [500000, 450000]}
    page = client.get(f"{API}/config-changes", headers=owner, params={"entity_type": "service", "before_id": rows[0]["id"], "limit": 1}).json()
    assert [r["id"] for r in page] == [rows[1]["id"]]
    setup_rows = client.get(f"{API}/config-changes", headers=owner, params={"entity_type": "organization"}).json()
    assert setup_rows[0]["actor_name"] is None  # first-run setup: logged as the system
