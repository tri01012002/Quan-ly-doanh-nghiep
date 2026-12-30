"""The massage website: what its visitors send lands in the CRM, and nobody is told "booked" when nothing was."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from scripts import massage_menu as menu_script
from spa.config import settings
from spa.massage_website import app
from spa.models import Booking, Customer, Service, StaffNotification, WebLead, WebPostLike
from spa.services import catalog, clinic_site, employees, massage_site, setup, shifts, web_leads
from spa.services.massage_menu import OPTIONS
from tests.conftest import vn

BODY60, BODY90, FEET60 = 2011, 2012, 3022
GUEST = {"fullName": "Kim Min Ji", "phone": "+82 10 1234 5678", "langCode": "ko", "consent": True, "elapsedSeconds": 30}


@pytest.fixture
def site(world, monkeypatch):
    w = world
    for limiter in (web_leads.limiter, clinic_site.lookups, massage_site.likes_limit):
        limiter.reset()
    monkeypatch.setattr(settings, "WEBSITE_BRANCH_ID", w.branch_id)
    setup.update_branch(w.session, w.owner, w.branch_id, opening_hours={str(d): [["08:00", "20:00"]] for d in range(7)})
    w.aroma = catalog.create_service(w.session, w.owner, code="DM-BODY-60", name="Aroma", category="massage",
                                     duration_minutes=60, price_vnd=580_000, resource_types=[])
    w.therapist = employees.create_employee(w.session, w.owner, branch_id=w.branch_id, code="KT9", full_name="Thử",
                                            department="technician")
    employees.set_skills(w.session, w.owner, w.therapist.id, [(w.aroma.id, 3)])
    shifts.create_shifts(w.session, w.owner, [{"employee_id": w.therapist.id, "start_at": vn(9, day=15), "end_at": vn(12, day=15)}])
    with TestClient(app) as client:
        w.http = client
        yield w


def _book(w, wanted, at="2026-12-15T09:00:00+07:00", key="massage-key-1", **over):
    return w.http.post("/public/bookings", headers={"Idempotency-Key": key},
                       json={**GUEST, "scheduledAt": at, "items": [{"priceOptionId": o, "guests": n} for o, n in wanted], **over})


def _times(w, *options, day="2026-12-15", guests=1):
    return w.http.get("/public/availability", params={"option": options, "day": day, "guests": guests}).json()["data"]


def _all(w, model):
    w.session.expire_all()
    return w.session.execute(select(model)).scalars().all()


def test_the_menu_here_is_the_menu_on_the_website():
    text = Path("websites/massage/src/data/services.ts").read_text("utf-8")
    printed = {}
    for block in re.split(r"\n  \{\n", text[text.index("SERVICE_CATALOG"):text.index("export function getServicesByLang")])[1:]:
        name = re.search(r'vi: "([^"]+)"', block)[1]
        for option, price, minutes in re.findall(r"\{ id: (\d+), code: \"[^\"]+\", price: (\d+), durationMinutes: (\d+) \}", block):
            printed[int(option)] = (f"{name} {minutes} phút", int(price), int(minutes))
    assert printed == {k: (o.name, o.price_vnd, o.minutes) for k, o in OPTIONS.items()}
    assert len({o.code for o in OPTIONS.values()}) == len(OPTIONS)


def test_prices_come_from_the_price_list_when_it_has_the_treatment(site):
    assert site.http.get("/public/prices").json()["data"] == {str(BODY60): {"price": 580_000, "durationMinutes": 60}}


def test_one_guest_books_a_free_time(site):
    free = _times(site, BODY60)
    assert free["live"] and free["times"][0] == "09:00" and free["times"][-1] == "11:00"
    before = len(_all(site, Booking))
    answer = _book(site, [(BODY60, 1)], note="Lực nhẹ", wechatId="minji")
    assert answer.status_code == 201 and answer.json()["data"]["booked"] is True
    booking = next(b for b in _all(site, Booking) if b.service_id == site.aroma.id)
    assert (booking.status, booking.channel, booking.start_at, booking.employee_id) == (
        "confirmed", "website", vn(9, day=15), site.therapist.id)
    customer = site.session.get(Customer, booking.customer_id)
    assert (customer.phone, customer.country, customer.language) == ("+821012345678", "KR", "ko")
    lead = _all(site, WebLead)[-1]
    for part in (answer.json()["data"]["bookingCode"], "WeChat: minji", "Lực nhẹ", "580.000đ", "tiếng Hàn"):
        assert part in lead.message
    assert _all(site, StaffNotification)
    again = _book(site, [(BODY60, 1)], note="Lực nhẹ")  # pressed twice
    assert again.json()["data"]["bookingCode"] == answer.json()["data"]["bookingCode"]
    assert len(_all(site, Booking)) == before + 1
    assert "09:00" not in _times(site, BODY60)["times"]


def test_a_time_taken_meanwhile_is_said_so(site):
    assert _book(site, [(BODY60, 1)]).json()["data"]["booked"]
    late = _book(site, [(BODY60, 1)], key="massage-key-2", phone="0903 111 222", langCode="vi")
    assert late.status_code == 409 and late.json()["code"] == "slot_taken" and late.json()["success"] is False


@pytest.mark.parametrize("items, at", [
    ([(BODY60, 2)], "2026-12-15T09:00:00+07:00"),                 # a couple
    ([(BODY60, 1), (FEET60, 1)], "2026-12-15T09:00:00+07:00"),    # two treatments
    ([(FEET60, 1)], "2026-12-15T09:00:00+07:00"),                  # not in the price list
    ([(BODY60, 1)], "2026-12-16T09:00:00+07:00"),                 # nobody's shift entered that day
    ([(BODY60, 1)], "2027-02-10T09:00:00+07:00"),                 # too far ahead for the shifts
])
def test_the_rest_is_a_request_for_the_front_desk(site, items, at):
    before = len(_all(site, Booking))
    answer = _book(site, items, at)
    assert answer.status_code == 201 and answer.json()["data"]["booked"] is False
    assert len(_all(site, Booking)) == before
    lead = _all(site, WebLead)[-1]
    assert lead.customer_id and "Muốn đến: 09:00" in lead.message
    assert all(OPTIONS[o].name in lead.message for o, _ in items)


def test_times_to_ask_for_follow_the_opening_hours(site):
    ask = _times(site, FEET60)
    assert not ask["live"] and ask["times"][0] == "08:00" and ask["times"][-1] == "19:00"
    assert _times(site, BODY60, guests=2)["live"] is False
    assert _times(site, FEET60, day="2026-12-01")["times"] == []
    setup.update_branch(site.session, site.owner, site.branch_id, opening_hours={"0": [["08:00", "20:00"]]})
    assert _times(site, FEET60)["times"] == []  # closed on Tuesday
    assert _book(site, [(FEET60, 1)]).json()["code"] == "bad_time"


@pytest.mark.parametrize("change, code", [
    ({"consent": False}, "form_invalid"), ({"phone": "12"}, "form_invalid"), ({"fullName": " "}, "form_invalid"),
    ({"scheduledAt": "2026-12-15T23:00:00+07:00"}, "bad_time"), ({"scheduledAt": "2026-12-01T09:00:00+07:00"}, "bad_time"),
    ({"scheduledAt": "2026-12-15T09:00:00"}, "form_invalid"), ({"items": []}, "form_invalid"),
    ({"items": [{"priceOptionId": 1}]}, "unknown_treatment"),
    ({"items": [{"priceOptionId": BODY60, "guests": 7}, {"priceOptionId": FEET60, "guests": 7}]}, "too_many_guests"),
])
def test_a_bad_form_is_refused_and_nothing_is_kept(site, change, code):
    answer = _book(site, [(BODY60, 1)], **change)
    assert answer.status_code in (400, 422) and answer.json()["code"] == code, answer.text
    assert not _all(site, WebLead)


def test_bots_are_kept_out_without_being_told(site):
    before = len(_all(site, Booking))
    assert _book(site, [(BODY60, 1)], website="http://spam").json()["data"]["booked"] is False
    assert _all(site, WebLead)[-1].status == "spam" and len(_all(site, Booking)) == before


def test_a_consultation_becomes_a_customer(site):
    sent = site.http.post("/public/leads/consultation", headers={"Idempotency-Key": "tuvan-0001"},
                          json={**GUEST, "contactMethod": "kakao", "note": "Hai người, 20 giờ"})
    assert sent.status_code == 201 and sent.json()["data"]["leadId"].startswith("TUVAN-")
    lead = _all(site, WebLead)[-1]
    assert lead.customer_id and "KakaoTalk" in lead.message and "Hai người" in lead.message


def test_helpful_counts_real_people_once(site):
    url, me = "/public/posts/bai-viet/engagement", {"X-Visitor": "a" * 32}
    assert site.http.get(url).json()["data"] == {"likes": 0, "liked": False}
    for _ in range(2):
        assert site.http.put(f"{url}/like", json={"liked": True}, headers=me).json()["data"] == {"likes": 1, "liked": True}
    assert site.http.get(url, headers={"X-Visitor": "b" * 32}).json()["data"] == {"likes": 1, "liked": False}
    assert site.http.put(f"{url}/like", json={"liked": False}, headers=me).json()["data"] == {"likes": 0, "liked": False}
    assert not _all(site, WebPostLike)


def test_nothing_else_of_the_crm_answers(site):
    for path in ("/api/v1/auth/login", "/api/v1/customers", "/docs", "/openapi.json"):
        assert site.http.get(path).status_code == 404


def test_the_menu_script_adds_only_what_is_missing(site):
    site.session.commit()
    count = site.session.execute(select(func.count()).select_from(Service)).scalar_one
    before = count()
    assert len(menu_script.missing(site.session)) == len(OPTIONS) - 1
    assert len(menu_script.add(site.session)) == len(OPTIONS) - 1 and menu_script.add(site.session) == []
    assert len(_all(site, Service)) == before + len(OPTIONS) - 1
    assert site.session.get(Service, site.aroma.id).price_vnd == 580_000
    assert len(site.http.get("/public/prices").json()["data"]) == len(OPTIONS)


def test_the_old_menu_is_switched_off_once(site):
    old = catalog.create_service(site.session, site.owner, code="MS-THAI-60", name="Thái cũ", category="massage",
                                 duration_minutes=60, price_vnd=600_000, resource_types=[])
    assert [s.id for s in menu_script.retire(site.session)] == [old.id] and menu_script.retire(site.session) == []
    site.session.expire_all()
    assert site.session.get(Service, old.id).is_active is False and site.session.get(Service, site.aroma.id).is_active
