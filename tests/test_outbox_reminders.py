"""Outbox delivery (Messenger, ZNS), retries, the Messenger reply window, and booking reminders."""

from __future__ import annotations

import json

import httpx
import pytest
from sqlalchemy import select

from spa.errors import Conflict
from spa.models import Conversation, Message, OutboundMessage
from spa.services import bookings, channels, conversations, outbox, reminders, shifts
from tests.chat_helpers import ScriptedLLM, reply, say
from tests.conftest import vn


class FakeChannel:
    """httpx transport that records requests and answers from a queue."""

    def __init__(self, *responses: httpx.Response) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responses.pop(0)

    def senders(self):
        return outbox.default_senders(httpx.Client(transport=httpx.MockTransport(self)))


@pytest.fixture
def page(world):
    return channels.create_account(world.session, world.owner, branch_id=world.branch_id, channel="messenger",
                                   display_name="Spa Page", external_id="PAGE-1", access_token="page-token")


def test_messenger_delivery(world, page):
    say(world.session, page, "xin chào", ScriptedLLM([reply("Dạ chào chị ạ.")]))
    fake = FakeChannel(httpx.Response(200, json={"recipient_id": "PSID-1", "message_id": "mid.out.1"}))
    assert outbox.dispatch_due(world.session, fake.senders()) == {"sent": 1, "failed": 0, "retry": 0}
    request = fake.requests[0]
    assert request.url.path.endswith("/me/messages") and request.url.params["access_token"] == "page-token"
    body = json.loads(request.content)
    assert body["recipient"] == {"id": "PSID-1"} and body["messaging_type"] == "RESPONSE"
    assert body["message"]["text"].endswith("Dạ chào chị ạ.")
    message = world.session.execute(select(Message).where(Message.direction == "out")).scalar_one()
    assert (message.delivery_status, message.external_id) == ("sent", "mid.out.1")

    # Meta echoes our own message back: it must not look like a staff takeover.
    channels.record_page_echo(world.session, page, external_user_id="PSID-1", text="x", external_message_id="mid.out.1")
    conversation = world.session.execute(select(Conversation)).scalar_one()
    assert conversation.mode == "ai"
    # A reply typed in Meta Business Suite is a takeover.
    channels.record_page_echo(world.session, page, external_user_id="PSID-1", text="Dạ em Lan đây ạ",
                              external_message_id="mid.staff.1")
    world.session.refresh(conversation)
    assert conversation.mode == "human"


def test_transient_errors_retry_then_flag_the_conversation(world, page, clock, monkeypatch):
    monkeypatch.setattr(outbox.settings, "OUTBOX_MAX_ATTEMPTS", 2)
    say(world.session, page, "xin chào", ScriptedLLM([reply("Dạ chào chị ạ.")]))
    fake = FakeChannel(httpx.Response(503, json={}), httpx.Response(503, json={}))
    assert outbox.dispatch_due(world.session, fake.senders())["retry"] == 1
    assert outbox.dispatch_due(world.session, fake.senders()) == {"sent": 0, "failed": 0, "retry": 0}  # backing off
    clock.advance(minutes=1)
    assert outbox.dispatch_due(world.session, fake.senders())["failed"] == 1
    conversation = world.session.execute(select(Conversation)).scalar_one()
    assert conversation.needs_human and conversation.handoff_reason == "delivery_failed"


def test_permanent_error_fails_at_once(world, page):
    say(world.session, page, "xin chào", ScriptedLLM([reply("Dạ chào chị ạ.")]))
    fake = FakeChannel(httpx.Response(400, json={"error": {"message": "outside allowed window"}}))
    assert outbox.dispatch_due(world.session, fake.senders())["failed"] == 1
    assert world.session.execute(select(OutboundMessage)).scalar_one().attempts == 1


def test_staff_cannot_reply_on_messenger_after_24_hours(world, page, clock):
    conversation, _ = say(world.session, page, "xin chào", ScriptedLLM([reply("Dạ chào chị ạ.")]))
    receptionist = world.ctx_for("receptionist", world.employees["Lan"])
    clock.advance(hours=25)
    with pytest.raises(Conflict) as err:
        conversations.staff_reply(world.session, receptionist, conversation.id, "Chị ơi")
    assert err.value.code == "messaging_window_closed"


ZNS_CONFIG = {"templates": {
    "day_before": {"template_id": "111", "params": {"ten": "customer_name", "gio": "booking_time"}},
    "two_hours": {"template_id": "222", "params": {"ten": "customer_name", "dich_vu": "service_name",
                                                   "ma": "booking_code"}},
}}


def _book(world, start, customer=0):
    booking, _ = bookings.create_booking(world.session, world.owner, branch_id=world.branch_id,
                                         customer_id=world.customers[customer].id, service_id=world.facial.id,
                                         start_at=start, idempotency_key=world.key())
    return booking


def test_reminders_two_hours_before(world, clock):
    booking = _book(world, vn(14))
    other = _book(world, vn(14), customer=1)
    world.customers[1].do_not_contact = True
    world.session.commit()
    clock.set(vn(12, 30))
    # No ZNS sender connected: nothing to record against.
    assert reminders.enqueue_reminders(world.session) == {"queued": 0, "skipped": 2}

    channels.create_account(world.session, world.owner, branch_id=world.branch_id, channel="zns",
                            display_name="ZNS", external_id="OA-ZNS", access_token="zns-token", config=ZNS_CONFIG)
    assert reminders.enqueue_reminders(world.session) == {"queued": 1, "skipped": 1}
    assert reminders.enqueue_reminders(world.session) == {"queued": 0, "skipped": 0}  # idempotent
    rows = {r.booking_id: r for r in world.session.execute(select(OutboundMessage)).scalars()}
    assert rows[other.id].status == "skipped" and rows[other.id].last_error == "do_not_contact"
    queued = rows[booking.id]
    assert (queued.kind, queued.recipient) == ("reminder_two_hours", "84900000001")
    assert json.loads(queued.payload_json) == {"template_id": "222", "template_data": {
        "ten": "Khách 1", "dich_vu": "Chăm sóc da", "ma": booking.id[:8].upper()}}

    fake = FakeChannel(httpx.Response(200, json={"error": 0, "data": {"msg_id": "zns-1"}}))
    assert outbox.dispatch_due(world.session, fake.senders())["sent"] == 1
    sent = json.loads(fake.requests[0].content)
    assert sent["phone"] == "84900000001" and sent["template_id"] == "222"
    assert fake.requests[0].headers["access_token"] == "zns-token"


def test_day_before_reminder_and_cancelled_bookings(world, clock):
    channels.create_account(world.session, world.owner, branch_id=world.branch_id, channel="zns",
                            display_name="ZNS", external_id="OA-ZNS", access_token="zns-token", config=ZNS_CONFIG)
    shifts.create_shifts(world.session, world.owner, [
        {"employee_id": world.employees["Hoa"].id, "start_at": vn(9, day=15), "end_at": vn(17, day=15)}])
    tomorrow = _book(world, vn(10, day=15))
    cancelled = _book(world, vn(11, 30, day=15), customer=1)
    bookings.cancel(world.session, world.owner, cancelled.id, reason="test")
    # Made only 3 hours before: no day-before reminder for it.
    clock.set(vn(10, 30))
    assert reminders.enqueue_reminders(world.session) == {"queued": 1, "skipped": 0}
    row = world.session.execute(select(OutboundMessage)).scalar_one()
    assert (row.booking_id, row.kind) == (tomorrow.id, "reminder_day_before")
    assert json.loads(row.payload_json)["template_data"] == {"ten": "Khách 1", "gio": "10:00 15/12/2026"}

    fake = FakeChannel(httpx.Response(200, json={"error": -124, "message": "invalid template"}))
    assert outbox.dispatch_due(world.session, fake.senders())["failed"] == 1


def test_moved_or_cancelled_bookings_get_the_right_reminders(world, clock):
    """A reminder already sent for the old time does not stop one for the new time; a queued
    reminder whose booking moved or was cancelled is not sent with the old time."""
    channels.create_account(world.session, world.owner, branch_id=world.branch_id, channel="zns",
                            display_name="ZNS", external_id="OA-ZNS", access_token="zns-token", config=ZNS_CONFIG)
    shifts.create_shifts(world.session, world.owner, [
        {"employee_id": world.employees[name].id, "start_at": vn(9, day=d), "end_at": vn(17, day=d)}
        for d in (15, 16) for name in ("Hoa", "Mai")])
    moved = _book(world, vn(10, day=15))
    clock.set(vn(10, 30))
    assert reminders.enqueue_reminders(world.session)["queued"] == 1
    fake = FakeChannel(httpx.Response(200, json={"error": 0, "data": {"msg_id": "zns-1"}}),
                       httpx.Response(200, json={"error": 0, "data": {"msg_id": "zns-2"}}))
    assert outbox.dispatch_due(world.session, fake.senders())["sent"] == 1

    # Moved to the next day after the reminder went out: a new one is due a day before the new time.
    bookings.reschedule(world.session, world.owner, moved.id, expected_version=moved.version, start_at=vn(15, day=16))
    assert reminders.enqueue_reminders(world.session)["queued"] == 0
    clock.set(vn(15, 30, day=15))
    assert reminders.enqueue_reminders(world.session)["queued"] == 1
    assert outbox.dispatch_due(world.session, fake.senders())["sent"] == 1
    assert json.loads(fake.requests[1].content)["template_data"]["gio"] == "15:00 16/12/2026"

    # Queued, then moved before the send: skipped, not sent with the old time.
    late = _book(world, vn(16, day=16), customer=1)
    clock.set(vn(16, 30, day=15))
    assert reminders.enqueue_reminders(world.session)["queued"] == 1
    bookings.reschedule(world.session, world.owner, late.id, expected_version=late.version, start_at=vn(9, day=16))
    assert outbox.dispatch_due(world.session, fake.senders()) == {"sent": 0, "failed": 0, "retry": 0, "skipped": 1}
    row = world.session.execute(select(OutboundMessage).where(OutboundMessage.booking_id == late.id)).scalar_one()
    assert (row.status, row.last_error) == ("skipped", "booking_changed")
    assert len(fake.requests) == 2

    # Cancelled after its reminder was queued: skipped too.
    clock.set(vn(13, day=16))
    assert reminders.enqueue_reminders(world.session)["queued"] == 1  # two hours before 15:00
    bookings.cancel(world.session, world.owner, moved.id, reason="khách bận")
    assert outbox.dispatch_due(world.session, fake.senders())["skipped"] == 1
    assert len(fake.requests) == 2
