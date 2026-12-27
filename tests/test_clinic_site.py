"""The clinic's own website: its form and bookings land in the CRM, and nothing else of the CRM answers there."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from spa.config import settings
from spa.models import Booking, Customer, StaffNotification, WebLead
from spa.services import catalog, clinic_site, employees, setup, shifts, web_leads
from spa.website import create_website
from tests.conftest import vn

SITE = "/api/v1/site"
FORM = {"full_name": "Trần Thử", "phone": "0903 777 888", "consent": True, "elapsed_seconds": 20, "service": "tong-quat",
        "interest": "Nha khoa tổng quát", "page": "/dich-vu/tong-quat"}


@pytest.fixture
def site(world, monkeypatch):
    w = world
    web_leads.limiter.reset()
    clinic_site.lookups.reset()
    monkeypatch.setattr(settings, "WEBSITE_BRANCH_ID", w.branch_id)
    w.scale = catalog.create_service(w.session, w.owner, code="SCALE", name="Lấy cao răng", category="dental",
                                     duration_minutes=30, price_vnd=300_000, resource_types=[])
    dentist = employees.create_employee(w.session, w.owner, branch_id=w.branch_id, code="BS9", full_name="BS. Thử",
                                        department="doctor")
    employees.set_skills(w.session, w.owner, dentist.id, [(w.scale.id, 3)])
    shifts.create_shifts(w.session, w.owner, [{"employee_id": dentist.id, "start_at": vn(9, day=15), "end_at": vn(11, day=15)}])
    setup.update_branch(w.session, w.owner, w.branch_id, phone="0236 111 222",
                        opening_hours={str(d): [["08:00", "20:00"]] for d in range(7)})
    with TestClient(create_website("danama")) as client:
        w.http = client
        yield w


def _count(w, model):
    w.session.expire_all()
    return w.session.execute(select(func.count()).select_from(model)).scalar_one()


def _slots(w, service="tong-quat", day="2026-12-15"):
    return w.http.get(f"{SITE}/slots", params={"service": service, "day": day}).json()["slots"]


def _send(w, key="site-key-0001", **over):
    return w.http.post(f"{SITE}/requests", json={**FORM, "submission_key": key, **over})


def test_details_follow_the_branch_and_only_priced_services_are_bookable(site):
    info = site.http.get(f"{SITE}/info").json()
    assert info["hours"] == "Thứ 2 - Chủ nhật: 08:00–20:00" and info["phone"].replace(" ", "") == "0236111222"
    assert info["bookable"] == ["tong-quat"] and "Nha khoa Danama" in info["policy"]["text"]


def test_a_free_time_is_booked_once_and_leaves_the_list(site):
    w = site
    free = _slots(w)
    assert [s["time"] for s in free] == ["09:00", "09:30", "10:00", "10:30"]
    first = _send(w, start_at=free[1]["start_at"])
    assert first.status_code == 201 and first.json()["booked"] is True
    assert _send(w, start_at=free[1]["start_at"]).json() == first.json()  # pressed twice
    booking = w.session.execute(select(Booking)).scalars().one()
    assert (booking.status, booking.channel, booking.service_id) == ("confirmed", "website", w.scale.id)
    customer = w.session.get(Customer, booking.customer_id)
    assert (customer.phone, customer.source, customer.branch_id) == ("0903777888", "website", w.branch_id)
    assert _count(w, StaffNotification) > 0 and [s["time"] for s in _slots(w)] == ["09:00", "10:00", "10:30"]


def test_a_lost_time_keeps_the_customer_and_another_time_works(site):
    w = site
    start = _slots(w)[0]["start_at"]
    assert _send(w, "site-key-000a", start_at=start).json()["booked"]
    lost = _send(w, "site-key-000b", phone="0903777999", start_at=start)
    assert (lost.status_code, lost.json()["error"]["code"]) == (409, "slot_taken")
    assert w.session.execute(select(Customer).where(Customer.phone == "0903777999")).scalars().one()
    assert _send(w, "site-key-000b", phone="0903777999", start_at=_slots(w)[0]["start_at"]).json()["booked"]
    assert _count(w, WebLead) == 2


def test_without_a_time_it_is_a_request(site):
    w = site
    r = _send(w, service="veneer", wish="Thứ 3, 15/12, Buổi sáng", message="Răng hơi thưa", branch_id="anything")
    assert r.json() == {"received": True, "booked": False} and _count(w, Booking) == 0
    lead = w.session.execute(select(WebLead)).scalars().one()
    assert lead.branch_id == w.branch_id and lead.message == "Muốn đến: Thứ 3, 15/12, Buổi sáng\nRăng hơi thưa"
    assert _send(w, "site-key-0002", service="veneer", start_at="2026-12-15T09:00:00+07:00").status_code == 422


def test_bots_and_hoarders_book_nothing_and_are_not_told(site):
    w = site
    free = _slots(w)
    assert _send(w, "site-key-bot1", website="x", start_at=free[0]["start_at"]).json() == {"received": True, "booked": False}
    assert _count(w, Booking) == 0
    for i in range(clinic_site.MAX_UPCOMING):
        assert _send(w, f"site-key-h{i:03d}", start_at=free[i]["start_at"]).json()["booked"]
    assert _send(w, "site-key-h999", start_at=free[3]["start_at"]).json() == {"received": True, "booked": False}
    assert _count(w, Booking) == clinic_site.MAX_UPCOMING


def test_form_problems_per_field_and_days_out_of_range(site):
    r = _send(site, phone="12", consent=False)
    assert r.status_code == 422 and r.json()["error"]["details"]["fields"] == {"phone": "invalid", "consent": "required"}
    assert _slots(site, day="2026-12-13") == [] and _slots(site, day="2027-06-01") == [] and _slots(site, "veneer") == []


def test_only_the_website_answers(site):
    http = site.http
    page = http.get("/dich-vu/implant")
    assert "<title>Trồng răng Implant | Nha khoa Danama</title>" in page.text and "data-live" in page.text
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"] and page.headers["x-robots-tag"] == "noindex"
    assert http.get("/khong-co").status_code == 404
    for path in ("/api/v1/customers", "/api/v1/auth/me", "/docs", "/openapi.json", "/app.html"):
        assert http.get(path).status_code == 404
    assert http.post("/api/v1/auth/login", json={}).status_code in (404, 405)
    for asset in ("/style.css", "/app.js", "/logo.png", "/shared/data.js", "/shared/posts.js", "/photos/implant.jpg"):
        assert http.get(asset).status_code == 200


def test_the_second_design_is_the_same_site_with_another_look(site):
    """websites/danama-v2 on its own port: same details, pages and form; a time taken on one is taken on the other."""
    w = site
    with TestClient(create_website("danama", "v2")) as second:
        page = second.get("/dich-vu/implant")
        assert page.status_code == 200 and "Trồng răng Implant | Nha khoa Danama" in page.text and "data-live" in page.text
        assert page.text != w.http.get("/dich-vu/implant").text
        for path in ("app.js", "style.css", "logo.png", "photos/implant.jpg", "shared/data.js", "noi-dung.js", "video/poster.jpg"):
            assert second.get(f"/{path}").status_code == 200, path
        part = second.get("/video/gioi-thieu.mp4", headers={"Range": "bytes=0-99"})  # Safari plays only what it can ask for in parts
        assert part.status_code == 206 and part.headers["content-type"] == "video/mp4" and len(part.content) == 100
        assert second.get("/api/v1/customers").status_code == 404 and second.get(f"{SITE}/info").json() == w.http.get(f"{SITE}/info").json()
        first = _slots(w)[0]
        sent = second.post(f"{SITE}/requests", json={**FORM, "submission_key": "site-key-v2-1", "start_at": first["start_at"]})
        assert sent.status_code == 201 and sent.json()["booked"]
        assert first["start_at"] not in [s["start_at"] for s in _slots(w)]
    with pytest.raises(RuntimeError):
        create_website("danama", "khong-co")
