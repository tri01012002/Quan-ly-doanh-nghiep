"""Customer data stays on the screen it belongs to: masked lists, one number at a time, downloads with a reason, and a
screen that locks. (The name over the page and the copying are the web app's: tried in a browser.)"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

import pytest

from spa.models import DataAccessLog, SecurityAlert, User
from spa.services import guard, permissions, security
from tests.conftest import vn
from tests.test_api import API, auth, client, login  # noqa: F401  (fixture)

STARS = re.compile(r"^\d{3}\*+\d{3}$")


@pytest.fixture
def desk(world, client):  # noqa: F811
    w = world
    w.front = w.ctx_for("receptionist")
    for c in w.customers:
        c.assigned_user_id = w.front.user_id
    w.session.commit()
    w.http, w.head = client, auth(login(client, w.session.get(User, w.front.user_id).email))
    w.owner_head = auth(login(client, "owner@spa.test"))
    return w


def _logs(w, action):
    w.session.expire_all()
    return w.session.query(DataAccessLog).filter_by(action=action).order_by(DataAccessLog.created_at).all()


def test_lists_are_masked_and_a_number_is_given_one_at_a_time(desk):
    w, c = desk, desk.customers[0]
    rows = w.http.get(f"{API}/customers", headers=w.head).json()
    assert len(rows) == 5 and all(STARS.match(r["phone"]) and r["notes"] is None for r in rows)
    assert w.http.get(f"{API}/customers", headers=w.head, params={"q": c.phone}).json()[0]["id"] == c.id  # still found by the number
    items = w.http.get(f"{API}/crm/customers", headers=w.owner_head).json()["items"]
    assert items and all(STARS.match(r["phone"]) for r in items)  # the owner's screen can be photographed too
    assert not _logs(w, "phone")
    got = w.http.post(f"{API}/customers/{c.id}/phone", headers=w.head)
    assert got.json() == {"phone": c.phone}
    w.http.post(f"{API}/customers/{c.id}/phone", headers=w.head, params={"use": "copy"})
    assert [(r.user_id, r.entity_id, r.label) for r in _logs(w, "phone")] == [(w.front.user_id, c.id, "Xem số"), (w.front.user_id, c.id, "Sao chép số")]
    assert w.http.get(f"{API}/customers/{c.id}", headers=w.head).json()["phone"] == c.phone  # their own page, logged as opened


def test_who_may_not_see_the_number_does_not_get_it(desk):
    w = desk
    tech = auth(login(w.http, w.session.get(User, w.ctx_for("technician").user_id).email))
    assert w.http.post(f"{API}/customers/{w.customers[0].id}/phone", headers=tech).status_code == 403
    w.customers[1].assigned_user_id = w.owner.user_id
    permissions.reset(w.session, w.owner)
    permissions.set_matrix(w.session, w.owner, [{"permission": "customers.everyone", "role": "receptionist", "allowed": False}])
    w.session.commit()
    assert w.http.post(f"{API}/customers/{w.customers[1].id}/phone", headers=w.head).status_code == 404
    assert w.http.post(f"{API}/customers/khong-co/phone", headers=w.head).status_code == 404
    assert not _logs(w, "phone")


def test_taking_many_numbers_alarms_the_owner_and_then_stops(desk, monkeypatch):
    w = desk
    monkeypatch.setitem(security.LIMITS, "max_customers_per_hour", (1, 5000))
    security.update_settings(w.session, w.owner, max_customers_per_hour=2)
    codes = [w.http.post(f"{API}/customers/{c.id}/phone", headers=w.head).status_code for c in w.customers]
    assert codes == [200, 200, 200, 200, 429]
    assert w.http.post(f"{API}/customers/{w.customers[0].id}/phone", headers=w.head).status_code == 200  # one already given
    w.session.expire_all()
    assert w.session.query(SecurityAlert).filter_by(kind="many_customers", user_id=w.front.user_id).count() == 1
    assert w.http.post(f"{API}/customers/{w.customers[4].id}/phone", headers=w.owner_head).status_code == 200


def test_the_owner_can_switch_the_masking_off(desk):
    w = desk
    assert w.http.patch(f"{API}/security/settings", headers=w.head, json={"hide_phones": False}).status_code == 403
    out = w.http.patch(f"{API}/security/settings", headers=w.owner_head, json={"hide_phones": False, "watermark": False, "lock_minutes": 0}).json()
    assert (out["settings"]["hide_phones"], out["settings"]["block_copy"], out["settings"]["lock_minutes"]) == (False, True, 0)
    assert {r["phone"] for r in w.http.get(f"{API}/customers", headers=w.head).json()} == {c.phone for c in w.customers}
    assert w.http.patch(f"{API}/security/settings", headers=w.owner_head, json={"lock_minutes": 999}).status_code == 422
    me = w.http.get(f"{API}/auth/me", headers=w.head).json()
    assert me["guard"] == {"watermark": False, "block_copy": True, "lock_minutes": 0} and me["full_name"]
    assert w.http.get(f"{API}/auth/me", headers=w.owner_head).json()["guard"]["block_copy"] is False


def test_only_rows_with_a_customer_are_masked(desk):
    rows = [{"id": "call", "customer_id": None, "customer_phone": "0901234567"}, {"id": "c", "phone": "0901234567", "email": "lan@x.vn"},
            {"branch": {"name": "Danama", "phone": "0236111222"}, "record": {"customer": {"id": "k", "phone": "+447911123456"}}}]
    guard.hide(desk.session, desk.front, rows)
    assert rows[0]["customer_phone"] == "0901234567"  # an unknown caller: nobody could ask for it later
    assert guard.hide(desk.session, desk.front, [dict(rows[0])], strangers=True)[0]["customer_phone"] == "090****567"
    assert (rows[1]["phone"], rows[1]["email"]) == ("090****567", "l***@x.vn")
    assert rows[2]["branch"]["phone"] == "0236111222" and "*" in rows[2]["record"]["customer"]["phone"]


def test_every_download_says_why_and_is_written_down(desk):
    w = desk
    url = f"{API}/customers/export"
    assert w.http.get(url).status_code == 401
    for head in ({}, {"X-Export-Reason": "ab"}, {"X-Export-Reason": quote("     ")}):
        refused = w.http.get(url, headers={**w.owner_head, **head})
        assert (refused.status_code, refused.json()["error"]["code"]) == (422, "export_reason_required")
    assert not _logs(w, "export")
    why = {"X-Export-Reason": quote("Báo cáo cho ban điều hành")}
    assert w.http.get(url, headers={**w.owner_head, **why}).status_code == 200
    assert w.http.post(f"{API}/security/exports", headers={**w.head, **why}, json={"label": "Bảng công 12/2026", "rows": 9}).status_code == 204
    assert w.http.post(f"{API}/security/exports", headers=w.head, json={"label": "Bảng công"}).status_code == 422
    assert [(r.label, r.rows) for r in _logs(w, "export")] == [
        ("Danh sách khách hàng. Lý do: Báo cáo cho ban điều hành", 5), ("Bảng công 12/2026. Lý do: Báo cáo cho ban điều hành", 9)]


def test_no_download_is_left_without_a_record():
    """A new route that sends a file has to log it: this list is what is allowed not to."""
    routes = Path(__file__).resolve().parent.parent / "spa" / "api" / "routes"
    silent = []
    for file in sorted(routes.glob("*.py")):
        for part in re.split(r"\n(?=@\w*router\.)", file.read_text("utf-8"))[1:]:
            if re.search(r"attachment; filename", part) and not re.search(r"log_export|security\.record|log_download", part):
                silent.append(f"{file.stem}.{re.search(r'def (\w+)', part)[1]}")
    assert silent == ["invoices.lookup_xml"]  # the customer's own invoice, by its lookup code


def test_the_locked_screen_opens_with_the_same_password_only(desk, clock):
    w = desk
    clock.set(vn(10, minute=30))
    url = f"{API}/auth/unlock"
    wrong = w.http.post(url, headers=w.head, json={"password": "khong-dung"})
    assert (wrong.status_code, wrong.json()["error"]["code"]) == (422, "wrong_password")
    assert w.http.post(url, headers=w.owner_head, json={"password": "Spa-test-pass-26"}).status_code == 204
    assert w.http.post(url, json={"password": "x"}).status_code == 401
    for _ in range(4):
        w.http.post(url, headers=w.head, json={"password": "khong-dung"})
    assert w.http.post(url, headers=w.head, json={"password": "khong-dung"}).status_code == 429  # as many tries as signing in
