"""Chat assistant: grounding guardrails, handoffs, booking through chat, human takeover, leases."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from spa.ai import guardrails, runner
from spa.core.llm.provider import LLMProviderError
from spa.models import Booking, Conversation, Customer, Message, OutboundMessage
from spa.services import channels, conversations, knowledge
from tests.chat_helpers import ScriptedLLM, act, reply, say


@pytest.fixture
def page(world):
    return channels.create_account(world.session, world.owner, branch_id=world.branch_id, channel="messenger",
                                   display_name="Spa Page", external_id="PAGE-1", access_token="page-token")


def last_ai(replies):
    return [m for m in replies if m.sender_type == "ai"][-1]


# --------------------------------------------------------------------------- guardrails


def test_money_parsing_and_reply_checks():
    assert guardrails.money_amounts("Giá 500k, combo 1,2 triệu hoặc 1tr2, gói 2.500.000đ, phí 300000 VND") == [
        1_200_000, 1_200_000, 500_000, 2_500_000, 300_000]
    assert guardrails.money_amounts("Lịch 14.12.2026 lúc 14:00, 60 phút, sđt 0901234567") == []
    assert guardrails.reply_problems("Giá 500.000đ ạ", {500_000}, set()) == []
    assert guardrails.reply_problems("Giá 450k ạ", {500_000}, set())
    assert guardrails.reply_problems("Đang giảm 30% ạ", set(), set())
    assert guardrails.reply_problems("Dạ bên em cam kết hết mụn vĩnh viễn", set(), set())
    assert guardrails.reply_problems("Em là người thật nha chị", set(), set())
    assert guardrails.inbound_handoff_reason("cho em gặp nhân viên tư vấn") == "customer_requested_human"
    assert guardrails.inbound_handoff_reason("em đang mang thai làm được không") == "medical_question"
    assert guardrails.inbound_handoff_reason("Spa làm ăn lừa đảo") == "complaint"
    assert guardrails.inbound_handoff_reason("ý kiến của em là sung sướng lắm") is None


# --------------------------------------------------------------------------- answering


def test_price_answer_is_grounded_and_queued_for_delivery(world, page):
    llm = ScriptedLLM([act("search_services", query="triệt lông giá bao nhiêu"),
                       reply("Dạ triệt lông laser bên em 1.200.000đ một buổi, 30 phút ạ.")])
    conversation, replies = say(world.session, page, "Triệt lông giá sao em", llm)
    message = last_ai(replies)
    # First reply says it is a virtual assistant.
    assert message.text.startswith("Dạ em là trợ lý ảo của Spa Test ạ.")
    assert "1.200.000đ" in message.text
    assert '"price": "1.200.000đ"' in llm.prompts[1]  # the tool result was shown to the model
    outbound = world.session.execute(select(OutboundMessage)).scalar_one()
    assert outbound.channel == "messenger" and outbound.recipient == "PSID-1" and outbound.status == "pending"
    assert json.loads(outbound.payload_json) == {"text": message.text}
    inbound = world.session.execute(select(Message).where(Message.direction == "in")).scalar_one()
    assert inbound.processed_at is not None
    assert world.session.get(Conversation, conversation.id).mode == "ai"

    # Second reply: no repeated disclosure.
    llm.add(reply("Dạ vâng ạ."))
    _, replies = say(world.session, page, "ok em", llm)
    assert last_ai(replies).text == "Dạ vâng ạ."


def test_invented_price_is_rewritten_or_handed_off(world, page):
    llm = ScriptedLLM([act("search_services", query="chăm sóc da"),
                       reply("Dạ chăm sóc da 450k ạ."),
                       reply("Dạ chăm sóc da 500.000đ ạ.")])
    _, replies = say(world.session, page, "chăm sóc da bao nhiêu", llm)
    assert "500.000đ" in last_ai(replies).text
    assert "not in any tool result" in llm.prompts[2]

    llm = ScriptedLLM([reply("Dạ đang giảm 50% chỉ còn 250k ạ."), reply("Dạ giảm 40% ạ.")])
    conversation, replies = say(world.session, page, "có giảm giá không", llm, user="PSID-2")
    assert last_ai(replies).text.endswith(guardrails.HANDOFF_REPLIES["default"])
    conversation = world.session.get(Conversation, conversation.id)
    assert (conversation.mode, conversation.needs_human, conversation.handoff_reason) == (
        "human", True, "guardrail_blocked")


def test_discount_from_knowledge_base_is_allowed(world, page):
    knowledge.create_article(world.session, world.owner, title="Ưu đãi tháng 12",
                             body="Giảm 20% dịch vụ chăm sóc da cho khách mới đến hết 31/12.", tags="khuyến mãi")
    llm = ScriptedLLM([act("search_knowledge", query="ưu đãi khuyến mãi"),
                       reply("Dạ tháng 12 bên em giảm 20% chăm sóc da cho khách mới ạ.")])
    _, replies = say(world.session, page, "có khuyến mãi gì không em", llm)
    assert "20%" in last_ai(replies).text


def test_inbound_rules_hand_off_without_calling_the_model(world, page):
    llm = ScriptedLLM([])  # any call would fail the test
    conversation, replies = say(world.session, page, "Cho mình gặp nhân viên tư vấn", llm)
    assert guardrails.HANDOFF_REPLIES["customer_requested_human"] in last_ai(replies).text
    conversation = world.session.get(Conversation, conversation.id)
    assert conversation.handoff_reason == "customer_requested_human" and conversation.needs_human
    assert llm.prompts == []


def test_model_failure_and_missing_model_hand_off(world, page):
    llm = ScriptedLLM([LLMProviderError("boom")])
    conversation, _ = say(world.session, page, "xin chào", llm)
    assert world.session.get(Conversation, conversation.id).handoff_reason == "ai_error"

    conversation, replies = say(world.session, page, "xin chào", None, user="PSID-2")
    assert world.session.get(Conversation, conversation.id).handoff_reason == "ai_unavailable"
    assert "nhân viên sẽ trả lời" in last_ai(replies).text


# --------------------------------------------------------------------------- booking through chat


def test_booking_through_chat_hold_then_confirm(world, page):
    facial = world.facial.id
    llm = ScriptedLLM([
        act("search_services", query="chăm sóc da"),
        act("find_slots", service_id=facial, date="2026-12-14"),
        reply("Dạ hôm nay còn 9:00, 9:15, 10:00 ạ. Anh/chị cho em xin tên và số điện thoại nhé."),
    ])
    conversation, _ = say(world.session, page, "Mình muốn chăm sóc da hôm nay", llm)
    assert '"time": "09:00"' in llm.prompts[2]

    llm.add(
        act("hold_slot", service_id=facial, start="2026-12-14 09:00"),  # refused: no contact yet
        act("save_contact", full_name="Linh", phone="+84 912 345 678"),
        act("hold_slot", service_id=facial, start="2026-12-14 09:00"),
        act("confirm_booking"),  # refused: the customer has not answered since the hold
        reply("Dạ em giữ chỗ 9:00 hôm nay, chăm sóc da 500.000đ. Chị xác nhận giúp em nhé?"),
    )
    say(world.session, page, "Linh, 0912345678, lấy 9h nhé", llm)
    assert "contact_required" in llm.prompts[4]
    assert "customer_not_asked" in llm.prompts[7]
    booking = world.session.execute(select(Booking)).scalar_one()
    assert (booking.status, booking.channel, booking.conversation_id) == ("held", "messenger", conversation.id)
    customer = world.session.get(Customer, booking.customer_id)
    assert (customer.full_name, customer.phone, customer.source) == ("Linh", "0912345678", "facebook")

    llm.add(act("confirm_booking"), reply("Dạ em đã xác nhận lịch 9:00 hôm nay cho chị ạ."))
    say(world.session, page, "ok chốt em", llm)
    world.session.refresh(booking)
    assert booking.status == "confirmed"
    state = json.loads(world.session.get(Conversation, conversation.id).state_json)
    assert state["confirmed_bookings"] == [booking.id] and "hold" not in state


def test_existing_customer_is_linked_without_changing_their_profile(world, page):
    existing = world.customers[0]
    llm = ScriptedLLM([act("save_contact", full_name="Tên Khác", phone=existing.phone), reply("Dạ em lưu rồi ạ.")])
    conversation, _ = say(world.session, page, "sdt mình là ...", llm)
    assert world.session.get(Conversation, conversation.id).customer_id == existing.id
    world.session.refresh(existing)
    assert existing.full_name == "Khách 1"
    # The tool result does not reveal the stored profile.
    assert "Khách 1" not in llm.prompts[1]


def test_changing_the_chosen_time_releases_the_previous_hold(world, page, clock):
    facial = world.facial.id
    llm = ScriptedLLM([
        act("save_contact", full_name="Linh", phone="0912345678"),
        act("hold_slot", service_id=facial, start="2026-12-14 09:00"),
        reply("Dạ em giữ 9:00 ạ."),
    ])
    say(world.session, page, "Linh 0912345678 9h", llm)
    llm.add(act("hold_slot", service_id=facial, start="2026-12-14 11:00"), reply("Dạ em đổi sang 11:00 ạ."))
    say(world.session, page, "à đổi 11h nha", llm)
    statuses = sorted(b.status for b in world.session.execute(select(Booking)).scalars())
    assert statuses == ["cancelled", "held"]


# --------------------------------------------------------------------------- humans and workers


def test_staff_takeover_silences_the_assistant_until_handed_back(world, page):
    receptionist = world.ctx_for("receptionist", world.employees["Lan"])
    conversation, _ = say(world.session, page, "xin chào", ScriptedLLM([reply("Dạ chào chị ạ.")]))
    conversations.take_over(world.session, receptionist, conversation.id)

    _, replies = say(world.session, page, "còn lịch chiều không", ScriptedLLM([]))
    assert [m.sender_type for m in replies] == ["ai"]  # nothing new from the assistant
    conversation = world.session.get(Conversation, conversation.id)
    assert conversation.needs_human  # a person should answer
    conversations.staff_reply(world.session, receptionist, conversation.id, "Dạ chiều còn 15:00 chị nhé")
    assert world.session.get(Conversation, conversation.id).needs_human is False

    conversations.hand_back_to_ai(world.session, receptionist, conversation.id)
    _, replies = say(world.session, page, "ok cảm ơn", ScriptedLLM([reply("Dạ không có gì ạ.")]))
    assert [m.sender_type for m in replies] == ["ai", "staff", "ai"]


def test_a_conversation_is_answered_by_one_worker_at_a_time(world, page, clock):
    intake = channels.receive_customer_message(world.session, page, external_user_id="PSID-1", text="hi",
                                               external_message_id="m1")
    token = runner._claim(world.session, intake.conversation.id)
    assert token is not None
    assert runner.process_conversation(world.session, intake.conversation.id, ScriptedLLM([])) is False
    # A crashed worker's lease runs out and the fallback job picks the message up.
    clock.advance(minutes=10)
    assert runner.process_pending(world.session, ScriptedLLM([reply("Dạ em chào chị ạ.")])) == 1
    assert world.session.execute(select(Message).where(Message.direction == "out")).scalar_one()


def test_duplicate_webhook_delivery_is_stored_once(world, page):
    first = channels.receive_customer_message(world.session, page, external_user_id="PSID-1", text="hi",
                                              external_message_id="mid.1")
    again = channels.receive_customer_message(world.session, page, external_user_id="PSID-1", text="hi",
                                              external_message_id="mid.1")
    assert first.should_process and not again.should_process
    assert len(world.session.execute(select(Message)).scalars().all()) == 1
