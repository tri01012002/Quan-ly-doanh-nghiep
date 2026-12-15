"""The customers' app: SMS sign-in, consent, catalogue, own packages and bookings, the 3-hour rule."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound, TooManyRequests, Unauthorized
from spa.main import create_app
from spa.models import Booking, CustomerAppAccount, CustomerOtp
from spa.security import decode_token
from spa.services import customer_app, packages
from tests.conftest import vn

API = "/api/v1"


def _open(w, **fields):
    customer_app.update_settings(w.session, w.owner, enabled=True, **fields)


def _sign_in(w, phone, name="Khách App", health=False):
    sent = customer_app.request_code(w.session, w.org_id, phone, "1.2.3.4")
    result = customer_app.verify_code(w.session, w.org_id, phone, sent["dev_code"])
    if "token" not in result:
        result = customer_app.sign_up(w.session, decode_token(result["signup_token"]), full_name=name, consent=True,
                                      health_consent=health)
    return customer_app.from_claims(w.session, decode_token(result["token"])), result["token"]


def test_closed_until_the_owner_opens_it(world):
    w = world
    with pytest.raises(Forbidden) as err:
        customer_app.public_info(w.session, w.org_id)
    assert err.value.code == "app_disabled"
    with pytest.raises(Forbidden):
        customer_app.update_settings(w.session, w.ctx_for("manager"), enabled=True)
    _open(w)
    info = customer_app.public_info(w.session, w.org_id)
    assert info["cancel_cutoff_hours"] == 3 and info["branches"][0]["id"] == w.branch_id
    catalog = customer_app.catalog(w.session, w.org_id)
    assert {s["name"] for s in catalog["services"]} == {"Chăm sóc da", "Triệt lông laser"}


def test_sign_in_by_sms_code_and_consent(world, clock):
    w = world
    clock.set(vn(8))
    _open(w)
    # A new phone number: code, then name and consent create the customer.
    sent = customer_app.request_code(w.session, w.org_id, "+84 912 345 678", None)
    assert sent["phone"] == "0912345678" and len(sent["dev_code"]) == 6
    stored = w.session.execute(select(CustomerOtp)).scalar_one()
    assert sent["dev_code"] not in stored.code_hash  # only a hash is kept
    with pytest.raises(Unauthorized) as err:
        customer_app.verify_code(w.session, w.org_id, "0912345678", "000000" if sent["dev_code"] != "000000" else "111111")
    assert err.value.code == "otp_wrong" and err.value.details["attempts_left"] == 4
    result = customer_app.verify_code(w.session, w.org_id, "0912345678", sent["dev_code"])
    assert "token" not in result and result["full_name"] is None
    with pytest.raises(Unauthorized):  # a code works once
        customer_app.verify_code(w.session, w.org_id, "0912345678", sent["dev_code"])
    claims = decode_token(result["signup_token"])
    with pytest.raises(InvalidRequest):
        customer_app.sign_up(w.session, claims, full_name="Lan", consent=False, health_consent=False)
    token = customer_app.sign_up(w.session, claims, full_name="Lan", consent=True, health_consent=False)["token"]
    me = customer_app.from_claims(w.session, decode_token(token))
    assert me.customer.full_name == "Lan" and me.customer.phone == "0912345678"

    # An existing customer of the spa: linked by phone, sees their name; next time straight in.
    me2, _ = _sign_in(w, w.customers[0].phone, name="Khách 1")
    assert me2.customer.id == w.customers[0].id
    again = customer_app.verify_code(w.session, w.org_id, w.customers[0].phone,
                                     customer_app.request_code(w.session, w.org_id, w.customers[0].phone, None)["dev_code"])
    assert "token" in again

    # Sign out everywhere / close: old tokens stop working; a staff token is never a customer one.
    customer_app.sign_out_everywhere(w.session, me)
    with pytest.raises(Unauthorized):
        customer_app.from_claims(w.session, decode_token(token))
    me, token = _sign_in(w, "0912345678")
    customer_app.close_account(w.session, me)
    with pytest.raises(Unauthorized):
        customer_app.from_claims(w.session, decode_token(token))
    assert w.session.execute(select(CustomerAppAccount).where(
        CustomerAppAccount.customer_id == me.customer.id)).scalar_one().closed_at is not None


def test_code_limits(world, clock):
    w = world
    clock.set(vn(8))
    _open(w)
    for _ in range(3):
        customer_app.request_code(w.session, w.org_id, "0911111111", "5.5.5.5")
    with pytest.raises(TooManyRequests):
        customer_app.request_code(w.session, w.org_id, "0911111111", "5.5.5.5")
    clock.advance(minutes=16)
    code = customer_app.request_code(w.session, w.org_id, "0911111111", "5.5.5.5")["dev_code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        with pytest.raises(Unauthorized):
            customer_app.verify_code(w.session, w.org_id, "0911111111", wrong)
    with pytest.raises(Unauthorized) as err:  # locked after five wrong tries, even with the right code
        customer_app.verify_code(w.session, w.org_id, "0911111111", code)
    assert err.value.code == "otp_expired"
    clock.advance(minutes=6)
    code = customer_app.request_code(w.session, w.org_id, "0911111111", "5.5.5.5")["dev_code"]
    clock.advance(minutes=6)  # expired after five minutes
    with pytest.raises(Unauthorized):
        customer_app.verify_code(w.session, w.org_id, "0911111111", code)


def test_book_cancel_and_the_three_hour_rule(world, clock):
    w = world
    clock.set(vn(7))
    _open(w, max_upcoming_bookings=2)
    me, _ = _sign_in(w, w.customers[0].phone)
    slots = customer_app.availability(w.session, me, branch_id=w.branch_id, service_id=w.facial.id, day=vn(7).date())
    assert slots and slots[0]["staff"]
    first = customer_app.book(w.session, me, branch_id=w.branch_id, service_id=w.facial.id, start_at=vn(9),
                              employee_id=None, note=None, idempotency_key="key-00001")
    assert first.channel == "app" and first.status == "confirmed"
    again = customer_app.book(w.session, me, branch_id=w.branch_id, service_id=w.facial.id, start_at=vn(9),
                              employee_id=None, note=None, idempotency_key="key-00001")
    assert again.id == first.id  # a retried request does not book twice
    second = customer_app.book(w.session, me, branch_id=w.branch_id, service_id=w.laser.id, start_at=vn(15),
                               employee_id=None, note="Da nhạy cảm", idempotency_key="key-00002")
    with pytest.raises(Conflict) as err:
        customer_app.book(w.session, me, branch_id=w.branch_id, service_id=w.facial.id, start_at=vn(13),
                          employee_id=None, note=None, idempotency_key="key-00003")
    assert err.value.code == "too_many_upcoming"

    # 9:00 is less than 3 hours away at 7:00: call the spa. 15:00 can still be moved and cancelled.
    with pytest.raises(Conflict) as err:
        customer_app.cancel(w.session, me, first.id, None)
    assert err.value.code == "too_late_to_change"
    rows = {b["id"]: b for b in customer_app.my_bookings(w.session, me)}
    assert rows[first.id]["can_change"] is False and rows[second.id]["can_change"] is True
    moved = customer_app.reschedule(w.session, me, second.id, start_at=vn(16), employee_id=None)
    assert moved.start_at == vn(16)
    cancelled = customer_app.cancel(w.session, me, second.id, "Bận việc")
    assert cancelled.status == "cancelled" and cancelled.cancel_reason == "Khách hủy trên app: Bận việc"

    # Another customer's booking does not exist for this one.
    other, _ = _sign_in(w, w.customers[1].phone)
    with pytest.raises(NotFound):
        customer_app.cancel(w.session, other, first.id, None)
    assert [b["id"] for b in customer_app.my_bookings(w.session, other)] == []


def test_packages_shown_to_the_customer(world, clock):
    w = world
    clock.set(vn(8))
    _open(w)
    pkg = packages.create_package(w.session, w.owner, code="G5", name="Gói 5 buổi da", price_vnd=2_000_000,
                                  valid_days=90, items=[{"service_id": w.facial.id, "sessions": 5}])
    assert customer_app.catalog(w.session, w.org_id)["packages"][0]["sessions"] == 5
    packages.sell(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id, package_id=pkg.id)
    me, _ = _sign_in(w, w.customers[0].phone)
    [row] = customer_app.my_packages(w.session, me)
    assert (row["title"], row["left"], row["total"], row["expired"]) == ("Gói 5 buổi da", 5, 5, False)
    other, _ = _sign_in(w, w.customers[1].phone)
    assert customer_app.my_packages(w.session, other) == []


def test_api_keeps_customers_and_staff_apart(world, clock):
    w = world
    _open(w)
    client = TestClient(create_app())
    res = client.post(f"{API}/app/spa/{w.org_id}/otp", json={"phone": "0933333333"})
    assert res.status_code == 200, res.text
    res = client.post(f"{API}/app/spa/{w.org_id}/otp/verify", json={"phone": "0933333333", "code": res.json()["dev_code"]})
    signup = res.json()["signup_token"]
    res = client.post(f"{API}/app/signup", json={"full_name": "Hà", "consent": True},
                      headers={"Authorization": f"Bearer {signup}"})
    customer = {"Authorization": f"Bearer {res.json()['token']}"}
    assert client.get(f"{API}/app/me", headers=customer).json()["full_name"] == "Hà"
    # The customer's token opens nothing on the staff side, and a staff token nothing on the app side.
    assert client.get(f"{API}/bookings", headers=customer, params={"branch_id": w.branch_id}).status_code == 401
    staff = client.post(f"{API}/auth/login", json={"email": "owner@spa.test", "password": "Spa-test-pass-26"}).json()
    assert client.get(f"{API}/app/me", headers={"Authorization": f"Bearer {staff['access_token']}"}).status_code == 401
    assert client.get(f"{API}/app/me", headers={"Authorization": f"Bearer {signup}"}).status_code == 401
    settings = client.get(f"{API}/customer-app/settings", headers={"Authorization": f"Bearer {staff['access_token']}"})
    assert settings.json()["enabled"] is True and settings.json()["accounts"] == 1
