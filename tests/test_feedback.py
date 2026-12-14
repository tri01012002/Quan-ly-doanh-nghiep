from __future__ import annotations

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.config import settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import BookingRating, FeedbackRequest, OutboundMessage
from spa.services import bookings, channels, daily_report, feedback, reports, setup
from tests.conftest import vn

DAY = date(2026, 12, 14)
ZNS = {"templates": {"feedback": {"template_id": "333", "params": {
    "ten": "customer_name", "dich_vu": "service_name", "ktv": "employee_name", "link": "feedback_token"}}}}


@pytest.fixture
def public_url(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_BASE_URL", "https://spa.example.vn")


def _done(w, clock, start, customer=0, employee="Hoa", service=None):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[customer].id,
                                         service_id=(service or w.facial).id, start_at=start,
                                         employee_id=w.employees[employee].id, idempotency_key=w.key())
    clock.set(start)
    bookings.check_in(w.session, w.owner, booking.id)
    clock.set(booking.end_at)
    bookings.complete(w.session, w.owner, booking.id)
    return booking


def _zns(w):
    channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="zns", display_name="ZNS",
                            external_id="OA-ZNS", access_token="zns-token", config=ZNS)


def test_one_message_per_visit_after_the_last_service(world, clock, public_url):
    w = world
    _zns(w)
    facial = _done(w, clock, vn(9), employee="Hoa")
    laser = _done(w, clock, vn(10, 30), employee="Mai", service=w.laser)
    clock.set(vn(12, 30))  # laser finished at 11:00: less than two hours ago
    assert feedback.enqueue_requests(w.session) == {"queued": 0, "skipped": 0}
    clock.set(vn(13, 5))
    assert feedback.enqueue_requests(w.session) == {"queued": 1, "skipped": 0}
    assert feedback.enqueue_requests(w.session) == {"queued": 0, "skipped": 0}  # once per visit

    request = w.session.execute(select(FeedbackRequest)).scalar_one()
    out = w.session.execute(select(OutboundMessage).where(OutboundMessage.kind == "feedback")).scalar_one()
    assert out.recipient == "84900000001"
    assert json.loads(out.payload_json) == {"template_id": "333", "template_data": {
        "ten": "Khách 1", "dich_vu": "Chăm sóc da, Triệt lông laser", "ktv": "Hoa, Mai", "link": request.token}}
    assert feedback.link(request.token) == f"https://spa.example.vn/f/{request.token}"
    rated = {r.booking_id for r in w.session.execute(select(BookingRating)).scalars()}
    assert rated == {facial.id, laser.id}


def test_who_is_not_asked(world, clock, monkeypatch):
    w = world
    _done(w, clock, vn(9), customer=0)
    _done(w, clock, vn(11), customer=1, employee="Mai")
    w.customers[1].do_not_contact = True
    w.session.commit()
    clock.set(vn(15))
    # No public address yet: no link can be sent. Recorded once, never retried.
    assert feedback.enqueue_requests(w.session) == {"queued": 0, "skipped": 2}
    reasons = {r.customer_id: r.skip_reason for r in w.session.execute(select(FeedbackRequest)).scalars()}
    assert reasons == {w.customers[0].id: "public_url_not_set", w.customers[1].id: "do_not_contact"}
    assert w.session.execute(select(OutboundMessage)).first() is None

    # Visits from before the feature was turned on are left alone.
    monkeypatch.setattr(settings, "PUBLIC_BASE_URL", "https://spa.example.vn")
    _zns(w)
    clock.set(vn(14, day=16))
    assert feedback.enqueue_requests(w.session) == {"queued": 0, "skipped": 0}


def test_customer_rates_once_and_low_scores_wait_for_a_call(world, clock, public_url):
    w = world
    _zns(w)
    setup.update_branch(w.session, w.owner, w.branch_id, google_review_url="https://g.page/r/spa-test/review")
    with pytest.raises(InvalidRequest):
        setup.update_branch(w.session, w.owner, w.branch_id, google_review_url="javascript:alert(1)")
    _done(w, clock, vn(9), employee="Hoa")
    _done(w, clock, vn(10, 30), employee="Mai", service=w.laser)
    clock.set(vn(14))
    feedback.enqueue_requests(w.session)
    token = w.session.execute(select(FeedbackRequest.token)).scalar_one()

    page = feedback.public_view(w.session, token)
    assert page["customer_first_name"] == "1" and not page["answered"]
    assert page["google_review_url"] is None  # offered after answering, to everyone
    assert "phone" not in json.dumps(page, default=str)
    hoa, mai = page["items"]
    assert (hoa["employee"], mai["employee"]) == ("Hoa", "Mai")
    with pytest.raises(InvalidRequest):
        feedback.submit(w.session, token, [{"id": "someone-else", "rating": 5}])
    done = feedback.submit(w.session, token, [{"id": hoa["id"], "rating": 5, "comment": "Rất dễ chịu"},
                                              {"id": mai["id"], "rating": 2, "comment": "Đau, chờ lâu"}])
    assert done["answered"] and done["google_review_url"] == "https://g.page/r/spa-test/review"
    with pytest.raises(Conflict):
        feedback.submit(w.session, token, [{"id": hoa["id"], "rating": 1}])

    manager = w.ctx_for("manager")
    s = feedback.summary(w.session, manager, branch_id=w.branch_id, start_day=DAY, end_day=DAY)
    assert (s["sent"], s["answered"], s["response_rate_pct"], s["average"]) == (1, 1, 100.0, 3.5)
    assert s["distribution"] == {"1": 0, "2": 1, "3": 0, "4": 0, "5": 1}
    assert [(e["full_name"], e["average"]) for e in s["employees"]] == [("Hoa", 5.0), ("Mai", 2.0)]
    (low,) = s["follow_up"]
    assert (low["employee_name"], low["rating"], low["customer_phone"]) == ("Mai", 2, "0900000001")
    marketing = w.ctx_for("marketing")
    assert feedback.summary(w.session, marketing, branch_id=w.branch_id, start_day=DAY, end_day=DAY)[
        "follow_up"][0]["customer_phone"] is None
    with pytest.raises(Forbidden):
        feedback.summary(w.session, w.ctx_for("technician", w.employees["Hoa"]), branch_id=w.branch_id,
                         start_day=DAY, end_day=DAY)
    with pytest.raises(Forbidden):
        feedback.record_follow_up(w.session, marketing, low["id"], "Đã gọi")
    with pytest.raises(Conflict):
        feedback.record_follow_up(w.session, manager, hoa["id"], None)
    called = feedback.record_follow_up(w.session, manager, low["id"], "Đã gọi, tặng buổi chăm sóc lại")
    assert called["followed_up_by"] and called["follow_up_note"].startswith("Đã gọi")
    assert feedback.summary(w.session, manager, branch_id=w.branch_id, start_day=DAY, end_day=DAY)["follow_up"] == []

    kpi = {r["full_name"]: r for r in reports.kpi(w.session, w.owner, branch_id=w.branch_id, start_day=DAY,
                                                  end_day=DAY)["performers"]}
    assert (kpi["Hoa"]["ratings"], kpi["Hoa"]["rating_avg"], kpi["Mai"]["rating_avg"]) == (1, 5.0, 2.0)


def test_expired_and_unknown_links(world, clock, public_url):
    w = world
    _zns(w)
    _done(w, clock, vn(9))
    clock.set(vn(14))
    feedback.enqueue_requests(w.session)
    token = w.session.execute(select(FeedbackRequest.token)).scalar_one()
    with pytest.raises(NotFound):
        feedback.public_view(w.session, "not-a-token")
    clock.advance(days=settings.FEEDBACK_VALID_DAYS + 1)
    assert feedback.public_view(w.session, token)["expired"] is True
    item = feedback.public_view(w.session, token)["items"][0]
    with pytest.raises(Conflict):
        feedback.submit(w.session, token, [{"id": item["id"], "rating": 4}])


def test_daily_report_counts_scores_and_call_backs(world, clock, public_url):
    w = world
    _zns(w)
    _done(w, clock, vn(9))
    clock.set(vn(14))
    feedback.enqueue_requests(w.session)
    token = w.session.execute(select(FeedbackRequest.token)).scalar_one()
    item = feedback.public_view(w.session, token)["items"][0]
    feedback.submit(w.session, token, [{"id": item["id"], "rating": 3}])
    b = daily_report.build_facts(w.session, w.org_id, DAY)["branches"][0]
    assert (b["ratings_today"], b["rating_avg_today"], b["low_ratings_waiting"]) == (1, 3.0, 1)
    text = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, DAY))
    assert "Khách đánh giá: 1 lượt, trung bình 3.0/5" in text
    assert "1 khách chấm 3 sao trở xuống chưa được gọi lại" in text


def test_feedback_page_over_http(world, clock, public_url):
    from tests.test_api import API, auth, login

    w = world
    _zns(w)
    _done(w, clock, vn(9))
    clock.set(vn(14))
    feedback.enqueue_requests(w.session)
    token = w.session.execute(select(FeedbackRequest.token)).scalar_one()
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        page = client.get(f"/f/{token}")
        assert page.status_code == 200 and "Đánh giá dịch vụ" in page.text
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
        assert client.get("/f/assets/page.js").status_code == 200
        view = client.get(f"{API}/public/feedback/{token}").json()
        res = client.post(f"{API}/public/feedback/{token}", json={"ratings": [{"id": view["items"][0]["id"], "rating": 6}]})
        assert res.status_code == 422
        res = client.post(f"{API}/public/feedback/{token}", json={"ratings": [{"id": view["items"][0]["id"], "rating": 4}]})
        assert res.status_code == 200 and res.json()["answered"] is True
        assert client.get(f"{API}/public/feedback/nope").json()["error"]["code"] == "feedback_not_found"
        owner = auth(login(client, "owner@spa.test"))
        s = client.get(f"{API}/feedback/summary", headers=owner,
                       params={"branch_id": w.branch_id, "start_day": "2026-12-14", "end_day": "2026-12-14"}).json()
        assert s["average"] == 4.0
        assert client.get(f"{API}/feedback/summary", params={"branch_id": w.branch_id, "start_day": "2026-12-14",
                                                              "end_day": "2026-12-14"}).status_code == 401
