"""Customer 360 and leads: stages move with bookings, who sees what, service records under consent, sources report."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import text

from spa.config import get_settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.services import bookings, crm, finance
from tests.conftest import vn


@pytest.fixture(autouse=True)
def _drive_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "DRIVE_DIR", str(tmp_path / "drive"))


def _book(w, customer, employee=None, hour=10):
    booking, _ = bookings.create_booking(
        w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id, service_id=w.facial.id,
        start_at=vn(hour), idempotency_key=w.key(), employee_id=employee.id if employee else None)
    return booking


def test_lead_stages_follow_contacts_and_bookings(world, clock):
    s, owner = world.session, world.owner
    sale = world.ctx_for("telesale", world.employees["Tuấn"])
    lead = world.customers[0]
    with pytest.raises(NotFound):
        crm.profile(s, sale, lead.id)  # nobody's yet: a manager gives it to them
    crm.update_lead(s, world.ctx_for("manager"), lead.id, assigned_user_id=sale.user_id)
    assert crm.profile(s, sale, lead.id)["stage"] == "new"

    # A logged call moves a new lead to "contacted" and records when.
    out = crm.add_note(s, sale, lead.id, kind="call", body="Khách hỏi giá triệt lông, hẹn gọi lại",
                       follow_up_at=vn(9, day=15))
    assert out["stage"] == "contacted" and out["last_activity_at"] is not None
    assert crm.pipeline(s, sale)["stages"]["contacted"] == 1
    crm.update_lead(s, sale, lead.id, assigned_user_id=sale.user_id, interest="Triệt lông nách", stage="consulting")
    mine = crm.list_customers(s, sale, assigned="me")
    assert [r["id"] for r in mine["items"]] == [lead.id]

    # Due call-backs: not yet today, then on the day.
    assert crm.list_customers(s, sale, follow_up="due")["total"] == 0
    clock.advance(days=1)
    assert crm.list_customers(s, sale, follow_up="due")["items"][0]["follow_up_due"] is True

    # Lost needs a reason; a booking brings the lead back; finishing the visit makes them a customer.
    with pytest.raises(InvalidRequest):
        crm.update_lead(s, sale, lead.id, stage="lost")
    crm.update_lead(s, sale, lead.id, stage="lost", lost_reason="Giá cao")
    assert crm.profile(s, sale, lead.id)["lost_reason"] == "Giá cao"
    clock.set(vn(7))
    booking = _book(world, lead)
    assert crm.profile(s, sale, lead.id)["stage"] == "booked"
    assert crm.profile(s, sale, lead.id)["temperature"] == "hot"         # an upcoming booking
    bookings.check_in(s, owner, booking.id)
    bookings.complete(s, owner, booking.id)
    profile = crm.profile(s, sale, lead.id)
    assert profile["stage"] == "customer" and profile["visits"] == 1 and profile["temperature"] is None

    # The timeline tells the story, newest first, with who did what.
    kinds = [i["kind"] for i in crm.timeline(s, sale, lead.id)]
    assert "booking" in kinds and kinds.count("note") >= 4
    texts = [i["detail"] for i in crm.timeline(s, sale, lead.id) if i["kind"] == "note"]
    assert any("Không thành" in t and "Giá cao" in t for t in texts)

    # Only people who work leads can be given one.
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    with pytest.raises(InvalidRequest):
        crm.update_lead(s, sale, lead.id, assigned_user_id=hoa.user_id)


def test_temperature_explains_itself(world):
    s, owner = world.session, world.owner
    warm = world.customers[1]
    crm.update_lead(s, owner, warm.id, stage="consulting", interest="Niềng răng")
    row = crm.profile(s, owner, warm.id)
    assert row["temperature"] == "warm" and "Đang được tư vấn" in row["reasons"]
    cold = crm.profile(s, owner, world.customers[2].id)
    assert cold["temperature"] == "cold"
    assert crm.list_customers(s, owner, temperature="warm")["items"][0]["id"] == warm.id


def test_who_sees_customers(world):
    s, owner = world.session, world.owner
    customer = world.customers[0]
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    mai = world.ctx_for("technician", world.employees["Mai"])
    accountant = world.ctx_for("accountant")
    receptionist = world.ctx_for("receptionist", world.employees["Lan"])

    for ctx in (hoa, accountant):
        with pytest.raises(Forbidden):
            crm.list_customers(s, ctx)
    with pytest.raises(NotFound):
        crm.profile(s, hoa, customer.id)

    _book(world, customer, world.employees["Hoa"])
    seen = crm.profile(s, hoa, customer.id)                       # served them: a limited view
    assert seen["full_view"] is False and "****" in seen["phone"] and seen["notes"] is None
    assert all(i["kind"] in ("booking", "rating", "note", "record") for i in crm.timeline(s, hoa, customer.id))
    with pytest.raises(Forbidden):
        crm.update_lead(s, hoa, customer.id, stage="consulting")
    with pytest.raises(NotFound):
        crm.profile(s, mai, customer.id)
    with pytest.raises(NotFound):
        crm.profile(s, receptionist, customer.id)
    crm.update_lead(s, owner, customer.id, assigned_user_id=receptionist.user_id)
    assert crm.profile(s, receptionist, customer.id)["phone"] == customer.phone
    with pytest.raises(NotFound):
        crm.profile(s, owner, "missing")


def test_service_records_need_consent_and_clinical_staff(world, clock, engine):
    s, owner = world.session, world.owner
    customer = world.customers[0]
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    receptionist = world.ctx_for("receptionist", world.employees["Lan"])
    booking = _book(world, customer, world.employees["Hoa"])

    with pytest.raises(Conflict) as err:
        crm.create_record(s, hoa, customer.id, title="Chăm sóc da lần 1", booking_id=booking.id)
    assert err.value.code == "health_consent_required"
    telesale = world.ctx_for("telesale")
    crm.update_lead(s, owner, customer.id, assigned_user_id=telesale.user_id)
    with pytest.raises(Forbidden):
        crm.update_lead(s, telesale, customer.id, health_consent=True)
    crm.update_lead(s, owner, customer.id, assigned_user_id=receptionist.user_id)
    crm.update_lead(s, receptionist, customer.id, health_consent=True)

    record = crm.create_record(s, hoa, customer.id, title="Chăm sóc da lần 1", booking_id=booking.id,
                               findings="Da dầu, mụn ẩn vùng trán", treatment="Làm sạch sâu, đắp mặt nạ",
                               advice="Tránh nắng 3 ngày")
    assert record["category"] == "aesthetic" and record["employee_name"] == "Hoa" and record["editable"]
    # Health data is encrypted in the database.
    with engine.connect() as conn:
        raw = conn.execute(text("SELECT findings FROM service_records")).scalar()
    assert raw.startswith("enc1:") and "mụn" not in raw

    with pytest.raises(Forbidden):
        crm.list_records(s, receptionist, customer.id)
    assert crm.profile(s, receptionist, customer.id)["can_read_records"] is False
    assert crm.list_records(s, owner, customer.id)[0]["findings"] == "Da dầu, mụn ẩn vùng trán"
    with pytest.raises(Forbidden):
        crm.create_record(s, world.ctx_for("manager"), customer.id, title="Ghi thêm")

    # Photos and PDFs only; read back through the record's access check.
    f = crm.add_record_file(s, hoa, record["id"], name="truoc-khi-lam.jpg", data=b"\xff\xd8\xff fake jpeg")
    assert f["content_type"] == "image/jpeg"
    with pytest.raises(InvalidRequest):
        crm.add_record_file(s, hoa, record["id"], name="x.html", data=b"<script>")
    path, _ = crm.record_file(s, owner, f["id"])
    assert path.read_bytes().startswith(b"\xff\xd8")
    with pytest.raises(NotFound):
        crm.record_file(s, receptionist, f["id"])

    # Only the author, only for a day; then corrections are new records.
    with pytest.raises(Forbidden):
        crm.update_record(s, owner, record["id"], advice="Khác")
    crm.update_record(s, hoa, record["id"], advice="Tránh nắng 5 ngày")
    clock.advance(hours=25)
    with pytest.raises(Forbidden):
        crm.update_record(s, hoa, record["id"], advice="Sửa lại")
    with pytest.raises(Forbidden):
        crm.add_record_file(s, hoa, record["id"], name="sau.jpg", data=b"\xff\xd8\xff")
    assert any(i["kind"] == "record" for i in crm.timeline(s, owner, customer.id))


def test_sources_report(world, clock):
    s, owner = world.session, world.owner
    zalo = world.customers[0]
    zalo.source = "zalo"
    s.commit()
    booking = _book(world, zalo)
    bookings.check_in(s, owner, booking.id)
    bookings.complete(s, owner, booking.id)
    finance.record_payment(s, owner, branch_id=world.branch_id, customer_id=zalo.id, amount_vnd=500_000, method="cash")
    crm.update_lead(s, owner, world.customers[1].id, stage="lost", lost_reason="Ở xa")

    report = crm.source_report(s, owner, start_day=date(2026, 12, 1), end_day=date(2026, 12, 31))
    by = {r["source"]: r for r in report["sources"]}
    assert by["zalo"] == {**by["zalo"], "new": 1, "booked": 1, "came": 1, "revenue_vnd": 500_000, "came_pct": 100}
    assert by["facebook"]["new"] == 4 and by["facebook"]["lost"] == 1 and by["facebook"]["open"] == 3
    assert report["totals"]["new"] == 5 and report["lost_reasons"] == [{"reason": "Ở xa", "count": 1}]
    assert report["sources"][0]["source"] == "zalo"                    # most revenue first
    with pytest.raises(InvalidRequest):
        crm.source_report(s, owner, start_day=date(2026, 12, 31), end_day=date(2026, 12, 1))
    with pytest.raises(Forbidden):
        crm.source_report(s, world.ctx_for("accountant"), start_day=date(2026, 12, 1),
                          end_day=date(2026, 12, 1) + timedelta(days=5))
