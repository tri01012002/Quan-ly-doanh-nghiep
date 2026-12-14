"""Demo call centre: a hotline, agent ids, a week of calls, and three sample scored calls.

    python scripts/seed_calls.py      # adds to an existing demo database (seed_demo.py calls it too)

Skipped if the spa already has a call centre. Calls go in through the same code as the webhook
(calls.record_call), so matching to staff, customers and bookings is the real logic. The three
scored calls have hand-written transcripts and reviews marked "mẫu demo" (no AI was called) and a
few seconds of silence as their recording, to show the screens.
"""

from __future__ import annotations

import io
import json
import random
import sys
import wave
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import Booking, Branch, CallAccount, Customer, Employee, Membership, Service  # noqa: E402
from spa.services import calls  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

VN = ZoneInfo("Asia/Ho_Chi_Minh")
DEMO_MODEL = "mẫu demo (không phải AI)"

GOOD = ("Dạ em chào chị, em là Tuấn bên Spa Hoa Mộc, cuộc gọi được ghi âm để nâng cao chất lượng dịch vụ ạ. "
        "Hôm trước chị có nhắn hỏi về chăm sóc da, chị đang gặp vấn đề gì ạ? Da chị dạo này khô với sạm lắm em. "
        "Dạ với da khô sạm bên em có gói chăm sóc da chuyên sâu giá 550.000đ, làm khoảng 75 phút, có cấp ẩm và "
        "làm sáng. Có đau không em? Dạ không đau chị ạ, chủ yếu là làm sạch, đắp mặt nạ và massage. Chị muốn làm "
        "sáng thứ bảy lúc 9 giờ hay chiều 3 giờ ạ? Thôi 9 giờ sáng thứ bảy đi em. Dạ em đặt cho chị 9 giờ sáng thứ "
        "bảy, chăm sóc da chuyên sâu, em sẽ nhắn Zalo nhắc lịch trước một ngày. Em cảm ơn chị, chúc chị buổi tối vui ạ.")
GOOD_REVIEW = {
    "greeting": ("met", "em là Tuấn bên Spa Hoa Mộc", "Chào và giới thiệu đầy đủ."),
    "recording_notice": ("met", "cuộc gọi được ghi âm để nâng cao chất lượng dịch vụ", "Báo ghi âm ngay đầu."),
    "needs": ("met", "chị đang gặp vấn đề gì ạ", "Hỏi vấn đề trước khi giới thiệu."),
    "advice": ("met", "gói chăm sóc da chuyên sâu giá 550.000đ, làm khoảng 75 phút", "Đúng dịch vụ, đúng giá, có thời gian."),
    "objection": ("met", "không đau chị ạ, chủ yếu là làm sạch", "Trả lời rõ, không ép."),
    "close": ("met", "Chị muốn làm sáng thứ bảy lúc 9 giờ hay chiều 3 giờ ạ", "Đưa hai lựa chọn giờ cụ thể."),
    "no_overpromise": ("met", "có cấp ẩm và làm sáng", "Mô tả công dụng, không hứa kết quả."),
    "closing": ("met", "em sẽ nhắn Zalo nhắc lịch trước một ngày. Em cảm ơn chị", "Tóm lại lịch và cảm ơn."),
}
WEAK = ("Alo chị ơi, bên em là spa ạ. Bên em đang có chương trình triệt lông nách chỉ 900.000đ thôi chị, cam kết "
        "hết vĩnh viễn luôn. Chị có muốn làm không ạ? Chị chưa có nhu cầu em ơi. Dạ chị cứ thử đi chị, giá này hết "
        "tuần là không còn đâu. Thôi để chị suy nghĩ đã. Dạ vâng ạ.")
WEAK_REVIEW = {
    "greeting": ("partly", "bên em là spa ạ", "Không nói tên mình và tên spa."),
    "recording_notice": ("missed", None, "Không báo cuộc gọi được ghi âm."),
    "needs": ("missed", None, "Giới thiệu ưu đãi ngay, không hỏi nhu cầu."),
    "advice": ("missed", None, "Báo giá 900.000đ không có trong bảng giá (1.200.000đ)."),
    "objection": ("missed", "chị cứ thử đi chị, giá này hết tuần là không còn đâu", "Ép khách khi khách nói chưa có nhu cầu."),
    "close": ("not_applicable", None, "Khách từ chối, không có cơ hội chốt."),
    "no_overpromise": ("missed", None, "Hứa 'hết vĩnh viễn'."),
    "closing": ("partly", "Dạ vâng ạ", "Kết thúc cụt, không hẹn gọi lại."),
}
MID = ("Dạ em chào anh, em là Tuấn bên Spa Hoa Mộc ạ. Anh quan tâm massage đúng không ạ? Đúng rồi em, vai gáy anh hay "
       "mỏi. Dạ massage body thảo dược bên em 650.000đ, 90 phút anh nhé. Hơi đắt em. Dạ giá này đã gồm xông thảo dược "
       "rồi anh. Anh xem lịch rồi báo em nhé. Dạ em cảm ơn anh ạ.")
MID_REVIEW = {
    "greeting": ("met", "em là Tuấn bên Spa Hoa Mộc ạ", "Chào và giới thiệu."),
    "recording_notice": ("missed", None, "Không báo ghi âm."),
    "needs": ("partly", "Anh quan tâm massage đúng không ạ", "Có hỏi, nhưng chưa hỏi sâu về vấn đề vai gáy."),
    "advice": ("met", "massage body thảo dược bên em 650.000đ, 90 phút", "Đúng giá, có thời gian."),
    "objection": ("partly", "giá này đã gồm xông thảo dược", "Có giải thích, chưa nêu lợi ích cho vai gáy."),
    "close": ("missed", None, "Không đề nghị giờ cụ thể, để khách tự báo."),
    "no_overpromise": ("met", "giá này đã gồm xông thảo dược", "Không hứa kết quả."),
    "closing": ("met", "Dạ em cảm ơn anh ạ", "Cảm ơn lịch sự."),
}
SAMPLES = [
    (GOOD, GOOD_REVIEW, "Da khô, sạm", "booked", "Tư vấn đủ bước, báo đúng giá và chốt được lịch sáng thứ bảy.",
     ["Hỏi vấn đề trước khi giới thiệu", "Đưa hai khung giờ cụ thể để khách chọn"], ["Có thể hỏi thêm khách đã từng làm dịch vụ da ở đâu chưa"]),
    (WEAK, WEAK_REVIEW, "Chưa rõ", "not_interested", "Giới thiệu ưu đãi khi chưa hỏi nhu cầu, báo giá ngoài bảng giá và hứa 'vĩnh viễn'.",
     [], ["Nói tên mình, tên spa và báo ghi âm ngay đầu cuộc gọi", "Chỉ báo giá theo bảng giá hiện hành",
          "Khi khách chưa có nhu cầu, xin phép gửi thông tin qua Zalo thay vì ép"]),
    (MID, MID_REVIEW, "Mỏi vai gáy", "callback", "Báo giá đúng nhưng không chốt giờ, khách hẹn tự báo lại.",
     ["Báo giá và thời gian rõ"], ["Hỏi thêm về cơn mỏi để tư vấn đúng", "Đề nghị một giờ cụ thể trong tuần"]),
]


def _silence(seconds: int = 3) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 8000 * seconds)
    return buf.getvalue()


def _review(rows: dict, criteria: list[dict], need, result, summary, strengths, improvements) -> tuple[dict, int]:
    out, total, weights = [], 0.0, 0
    for c in criteria:
        verdict, evidence, comment = rows[c["key"]]
        out.append({"key": c["key"], "label": c["label"], "weight": c["weight"], "result": verdict,
                    "evidence": evidence, "comment": comment})
        if verdict in calls.RESULT_VALUE:
            total += calls.RESULT_VALUE[verdict] * c["weight"]
            weights += c["weight"]
    return ({"criteria": out, "customer_need": need, "call_result": result, "summary": summary,
             "strengths": strengths, "improvements": improvements}, round(100 * total / weights))


def add_call_demo(session, owner, today: date) -> bool:
    if session.execute(select(CallAccount.id).where(CallAccount.organization_id == owner.organization_id)).first():
        return False
    rng = random.Random(7)
    branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)
                             .order_by(Branch.created_at)).scalars().first()
    staff = {e.code: e for e in session.execute(select(Employee).where(Employee.branch_id == branch.id)).scalars()}
    account = calls.create_account(session, owner, branch_id=branch.id, provider="generic",
                                   display_name="Hotline demo 1900 0000", signing_secret="demo-only-secret",
                                   recording_url_prefix="https://rec.example.vn/")
    calls.set_agent(session, owner, account.id, agent_ref="201", employee_id=staff["TS01"].id)
    calls.set_agent(session, owner, account.id, agent_ref="202", employee_id=staff["LT01"].id)
    customers = list(session.execute(select(Customer).where(Customer.organization_id == owner.organization_id)).scalars())
    now = timeutil.now()
    start = datetime.combine(today - timedelta(days=6), datetime.min.time(), VN)
    seq = 0

    def add(at: datetime, direction: str, number: str, agent: str, outcome: str, talk: int, ring: int = 15):
        nonlocal seq
        seq += 1
        answered = at + timedelta(seconds=ring) if outcome == "answered" else None
        ended = (answered + timedelta(seconds=talk)) if answered else at + timedelta(seconds=ring + 15)
        record = calls.CallRecord(provider_call_id=f"demo-{seq:04d}", direction=direction, customer_number=number,
                                  hotline="19000000", agent_refs=[agent], started_at=at, answered_at=answered,
                                  ended_at=ended, outcome=outcome, end_cause=None)
        return calls.record_call(session, account, record)

    # Phone bookings made this week (by Tuấn or with no seller): Tuấn's call a few minutes before each.
    sold = session.execute(select(Booking).where(
        Booking.branch_id == branch.id, Booking.channel == "phone", Booking.created_at >= start, Booking.created_at <= now,
        (Booking.sales_employee_id == staff["TS01"].id) | Booking.sales_employee_id.is_(None))).scalars().all()
    phones = {c.id: c.phone for c in customers}
    def before(made: datetime) -> datetime:
        local = made.astimezone(VN)
        if 9 <= local.hour < 21:
            return made - timedelta(minutes=rng.randint(4, 15))
        evening = (local - timedelta(days=1)) if local.hour < 9 else local  # booked overnight: called the evening before
        return evening.replace(hour=19, minute=rng.randint(0, 50))

    booked_calls = [add(before(b.created_at), "outbound", phones[b.customer_id], "201", "answered", rng.randint(120, 300))
                    for b in sold]
    # Everyday calling: leads not yet in the CRM and existing customers; Thảo answers the hotline.
    for d in range(7):
        day = today - timedelta(days=6 - d)
        for _ in range(rng.randint(5, 9)):
            at = datetime.combine(day, datetime.min.time(), VN) + timedelta(hours=rng.randint(9, 19), minutes=rng.randint(0, 59))
            if at > now:
                continue
            number = rng.choice([c.phone for c in customers]) if rng.random() < 0.3 else f"09{rng.randint(10_000_000, 99_999_999)}"
            outcome = rng.choices(["answered", "no_answer", "busy"], [50, 35, 15])[0]
            add(at, "outbound", number, "201", outcome, rng.randint(20, 200))
        for _ in range(rng.randint(1, 3)):
            at = datetime.combine(day, datetime.min.time(), VN) + timedelta(hours=rng.randint(8, 20), minutes=rng.randint(0, 59))
            if at > now:
                continue
            add(at, "inbound", f"09{rng.randint(10_000_000, 99_999_999)}", "202",
                "answered" if rng.random() < 0.8 else "no_answer", rng.randint(40, 240))

    # Three sample scored calls with a short silent recording.
    criteria, _ = calls._script_for(session, owner.organization_id)
    prices = {s.price_vnd for s in session.execute(select(Service).where(Service.organization_id == owner.organization_id)).scalars()}
    folder = calls.recordings_dir() / owner.organization_id
    folder.mkdir(parents=True, exist_ok=True)
    targets = booked_calls[-1:] + [c for c in session.execute(select(calls.Call).where(
        calls.Call.account_id == account.id, calls.Call.outcome == "answered", calls.Call.customer_id.is_(None),
        calls.Call.direction == "outbound")).scalars()][-2:]
    for call, (text, rows, need, result, summary, strengths, improvements) in zip(targets, SAMPLES):
        review, pct = _review(rows, criteria, need, result, summary, strengths, improvements)
        path = folder / f"{call.id}.wav"
        path.write_bytes(_silence())
        call.recording_url, call.recording_status, call.recording_path = f"https://rec.example.vn/{call.provider_call_id}.wav", "stored", str(path)
        call.talk_seconds = max(call.talk_seconds, 60)
        call.transcript, call.transcript_status = text, "done"
        call.flags_json = json.dumps(calls.transcript_flags(text, prices))
        call.score_json, call.score_pct, call.score_status = json.dumps(review, ensure_ascii=False), pct, "done"
        call.score_model, call.scored_at = DEMO_MODEL, (call.ended_at or now) + timedelta(minutes=3)
    session.commit()
    return True


def main() -> None:
    session = SessionLocal()
    owner_membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if owner_membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, owner_membership.user_id, owner_membership.organization_id)
    today = datetime.now(VN).date()
    if add_call_demo(session, owner, today):
        print("Demo call centre and a week of calls added.")
    else:
        print("A call centre already exists; skipped.")


if __name__ == "__main__":
    main()
