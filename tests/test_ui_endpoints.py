"""Endpoints behind the management UI: day calendar and inbox summaries."""

from __future__ import annotations

from datetime import date

from spa.services import bookings, calendar, channels, conversations
from tests.chat_helpers import ScriptedLLM, act, reply, say
from tests.conftest import vn


def _book(world, start, employee="Hoa", customer=0, hold=False):
    booking, _ = bookings.create_booking(
        world.session, world.owner, branch_id=world.branch_id, customer_id=world.customers[customer].id,
        service_id=world.facial.id, start_at=start, employee_id=world.employees[employee].id, hold=hold,
        idempotency_key=world.key())
    return booking


def test_day_view_for_front_desk(world, clock):
    confirmed = _book(world, vn(9))
    _book(world, vn(11), employee="Mai", customer=1, hold=True)
    cancelled = _book(world, vn(13), customer=2)
    bookings.cancel(world.session, world.owner, cancelled.id, reason=None)
    clock.advance(minutes=30)  # the hold expires

    view = calendar.day_view(world.session, world.owner, branch_id=world.branch_id, day=date(2026, 12, 14))
    # Technicians are columns; reception and telesale are not, even with shifts.
    assert [e["full_name"] for e in view["employees"]] == ["Hoa", "Mai"]
    assert {s["employee_id"] for s in view["shifts"]} == {world.employees["Hoa"].id, world.employees["Mai"].id}
    rows = {b["id"]: b for b in view["bookings"]}
    assert set(rows) == {confirmed.id, cancelled.id}  # the expired hold is gone
    row = rows[confirmed.id]
    assert (row["customer_name"], row["customer_phone"], row["service_name"], row["status"]) == (
        "Khách 1", "0900000001", "Chăm sóc da", "confirmed")
    assert row["block_end_at"] > row["end_at"]  # cleanup buffer
    assert rows[cancelled.id]["status"] == "cancelled"
    # Who may take each booked service, for drag-and-drop moves.
    assert sorted(view["qualified"][world.facial.id]) == sorted([world.employees["Hoa"].id, world.employees["Mai"].id])


def test_day_view_for_a_technician_shows_only_their_column(world, clock):
    _book(world, vn(9))
    _book(world, vn(9), employee="Mai", customer=1)
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    view = calendar.day_view(world.session, hoa, branch_id=world.branch_id, day=date(2026, 12, 14))
    assert [e["full_name"] for e in view["employees"]] == ["Hoa"]
    assert len(view["bookings"]) == 1 and view["bookings"][0]["customer_phone"] is None
    assert view["qualified"] == {}  # technicians cannot move bookings


def test_inbox_rows_and_linked_bookings(world, clock):
    page = channels.create_account(world.session, world.owner, branch_id=world.branch_id, channel="messenger",
                                   display_name="Page", external_id="PAGE-1", access_token="t")
    llm = ScriptedLLM([
        act("save_contact", full_name="Linh", phone="0912345678"),
        act("hold_slot", service_id=world.facial.id, start="2026-12-14 15:00"),
        reply("Dạ em giữ 15:00 ạ."),
    ])
    conversation, _ = say(world.session, page, "Linh 0912345678 15h", llm)
    row = conversations.summaries(world.session, [conversation])[0]
    assert row["customer_name"] == "Linh"
    assert (row["last_message_sender"], row["last_message_text"]) == ("ai", "Dạ em là trợ lý ảo của Spa Test ạ. Dạ em giữ 15:00 ạ.")
    assert "web_token_hash" in row  # internal columns exist here but the API schema drops them
    linked = conversations.linked_bookings(world.session, conversation.id)
    assert [(b["service_name"], b["status"]) for b in linked] == [("Chăm sóc da", "held")]
    clock.advance(minutes=11)
    assert conversations.linked_bookings(world.session, conversation.id)[0]["status"] == "expired"


def test_free_times_for_moving_a_booking_ignore_its_own_time(world, clock):
    booking = _book(world, vn(10))
    hoa = world.employees["Hoa"].id
    kwargs = dict(branch_id=world.branch_id, service_id=world.facial.id, day=date(2026, 12, 14),
                  employee_id=hoa, customer_id=world.customers[0].id)
    starts = lambda slots: {s["start_at"] for s in slots}  # noqa: E731
    assert vn(10) not in starts(bookings.find_slots(world.session, world.owner, **kwargs))
    free = starts(bookings.find_slots(world.session, world.owner, exclude_booking_id=booking.id, **kwargs))
    assert {vn(10), vn(10, 15)} <= free  # its own time and overlapping times are free for the move
    moved = bookings.reschedule(world.session, world.owner, booking.id, expected_version=booking.version,
                                start_at=vn(10, 15))
    assert moved.start_at == vn(10, 15) and moved.version == 2
