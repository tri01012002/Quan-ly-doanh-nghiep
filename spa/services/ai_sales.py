"""Help for whoever phones customers: whom to call first and why, what to say, and a typed note turned into a result.

Everything is worked out from the spa's own data with the caller's own rights. With the AI switched on for sales
(ai_config), the model only words the opening and the questions, from the need, the source and the service names; it
never gets a name or a number, and a text with a price, a promise or a figure it was not given is thrown away.
"""

from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from datetime import datetime, time, timedelta

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.ai import guardrails, rules
from spa.errors import DomainError, InvalidRequest, NotFound
from spa.models import Booking, Branch, Call, Customer, CustomerActivity, Organization, Service, TreatmentPlan, User
from spa.services import ai_config, bookings, care, crm, customers, guides, knowledge, permissions
from spa.services.textsearch import fold
from spa.tenancy import TenantContext

logger = logging.getLogger("spa.ai")
TZ = "Asia/Ho_Chi_Minh"
MISSED_DAYS, QUOTE_DAYS = 3, 3
WEIGHT = {"missed_call": 60, "first_contact": 50, "call_back": 45, "confirm_booking": 40, "consult": 35, "no_reply": 30, "quote": 30,
          "after_visit": 25, "at_risk": 20, "other": 15}
WHY = {"missed_call": "Khách gọi đến mà chưa ai nghe, chưa ai gọi lại", "quote": "Đã gửi báo giá, khách chưa trả lời"}


# --------------------------------------------------------------------------- whom to call first


def _missed(session: Session, ctx: TenantContext) -> dict[str, datetime]:
    """Customers whose last incoming call nobody answered, with no answered call since."""
    if not permissions.has(session, ctx, "calls.view"):
        return {}
    since = timeutil.now() - timedelta(days=MISSED_DAYS)
    last: dict[str, datetime] = {}
    for c in session.execute(select(Call).where(Call.organization_id == ctx.organization_id, Call.customer_id.is_not(None),
                                                Call.started_at >= since).order_by(Call.started_at)).scalars():
        if c.direction == "inbound" and c.outcome != "answered":
            last[c.customer_id] = c.started_at
        elif c.outcome == "answered":
            last.pop(c.customer_id, None)
    return last


def _best_hours(session: Session, organization_id: str, ids: list[str]) -> tuple[dict[str, str], str | None]:
    """When a customer picked up before, and the two hours in which most of the spa's calls are answered."""
    since = timeutil.now() - timedelta(days=90)
    zone = timeutil.zone(TZ)
    own: dict[str, list[int]] = defaultdict(list)
    made, heard = defaultdict(int), defaultdict(int)
    for cid, at, outcome in session.execute(select(Call.customer_id, Call.started_at, Call.outcome).where(
            Call.organization_id == organization_id, Call.direction == "outbound", Call.started_at >= since)).all():
        slot = at.astimezone(zone).hour // 2 * 2
        made[slot] += 1
        if outcome == "answered":
            heard[slot] += 1
            if cid in ids:
                own[cid].append(slot)
    best = {cid: f"{max(set(s), key=s.count)}h–{max(set(s), key=s.count) + 2}h" for cid, s in own.items()}
    rates = {s: heard[s] / n for s, n in made.items() if n >= 10}
    top = max(rates, key=rates.get) if rates else None
    return best, f"{top}h–{top + 2}h ({round(rates[top] * 100)}% nghe máy)" if top is not None else None


def queue(session: Session, ctx: TenantContext, *, limit: int = 40) -> dict:
    ctx = permissions.require(session, ctx, "ai.sales")
    ctx = permissions.require(session, ctx, "care.view")
    now = timeutil.now()
    tomorrow = datetime.combine(timeutil.local_today(TZ) + timedelta(days=1), time(), timeutil.zone(TZ))
    found: dict[str, dict] = {}

    def add(customer_id: str, kind: str, why: str, *, late: bool = False, task_id: str | None = None, due: datetime | None = None) -> None:
        points = WEIGHT.get(kind, 15) + (10 if late else 0)
        row = found.setdefault(customer_id, {"points": 0, "kind": kind, "why": [], "task_id": None, "due_at": None, "late": False})
        if points > row["points"]:
            row["points"], row["kind"] = points, kind
        if not any(w.startswith(why) for w in row["why"]):
            row["why"].append(why)
        row["late"] = row["late"] or late
        if task_id and row["task_id"] is None:
            row["task_id"], row["due_at"] = task_id, due

    for t in care.tasks(session, ctx, view="open")["tasks"]:
        if t["due_at"] < tomorrow and not t["do_not_contact"]:
            add(t["customer_id"], t["kind"], t["kind_label"] + (" (quá hạn)" if t["late"] else ""), late=t["late"], task_id=t["id"], due=t["due_at"])
    for cid in _missed(session, ctx):
        add(cid, "missed_call", WHY["missed_call"])
    for cid in session.execute(select(TreatmentPlan.customer_id).where(
            TreatmentPlan.organization_id == ctx.organization_id, TreatmentPlan.status == "draft",
            TreatmentPlan.package_id.is_(None),
            TreatmentPlan.sent_at.is_not(None), TreatmentPlan.sent_at < now - timedelta(days=QUOTE_DAYS))).scalars():
        add(cid, "quote", WHY["quote"])

    # Leads without a task (automatic tasks may be off): never contacted, or past the day they were promised a call.
    today = timeutil.local_today(TZ)
    seen = customers.visible_condition(session, ctx)
    for c in session.execute(select(Customer).where(
            Customer.organization_id == ctx.organization_id, Customer.deleted_at.is_(None), Customer.do_not_contact.is_(False), seen,
            Customer.lead_status.in_(care.OPEN_LEADS), or_(
                and_(Customer.lead_status == "new", Customer.last_contacted_at.is_(None), Customer.created_at > now - timedelta(days=30)),
                Customer.next_follow_up_on <= today, Customer.follow_up_at <= tomorrow))
            .order_by(Customer.created_at.desc()).limit(300)).scalars():
        if c.next_follow_up_on or c.follow_up_at:
            late = bool((c.next_follow_up_on and c.next_follow_up_on < today) or (c.follow_up_at and c.follow_up_at < now))
            add(c.id, "call_back", "Gọi lại" + (" (quá hạn)" if late else ""), late=late)
        else:
            add(c.id, "first_contact", "Khách mới, chưa ai liên hệ")

    people = {c.id: c for c in session.execute(select(Customer).where(
        Customer.id.in_(found), Customer.do_not_contact.is_(False), Customer.deleted_at.is_(None),
        customers.visible_condition(session, ctx))).scalars()} if found else {}
    heat = crm.temperatures(session, ctx, list(people.values()))
    best, general = _best_hours(session, ctx.organization_id, list(people))
    contact = permissions.has(session, ctx, "customers.contact")
    names = dict(session.execute(select(User.id, User.full_name).where(User.id.in_(
        {c.assigned_user_id for c in people.values() if c.assigned_user_id}))).all()) if people else {}
    rows = []
    for cid, c in people.items():
        f, h = found[cid], heat[cid]
        rows.append({
            "customer_id": cid, "code": c.code, "full_name": c.full_name,
            "phone": c.phone if contact else customers.mask_phone(c.phone), "interest": c.interest,
            "assigned_name": names.get(c.assigned_user_id), "kind": f["kind"], "task_id": f["task_id"], "due_at": f["due_at"],
            "late": f["late"], "level": h["level"], "score": f["points"] + max(h["score"], 0) // 2,
            "why": list(dict.fromkeys(f["why"] + h["why"][:2])), "best_time": best.get(cid),
        })
    rows.sort(key=lambda r: (-r["score"], r["due_at"] or now))
    return {"rows": rows[:limit], "total": len(rows), "best_time": general}


# --------------------------------------------------------------------------- what to say

QUESTIONS = {
    "dental": ["Anh/chị đang thấy khó chịu ở đâu, hay muốn làm đẹp răng ạ?", "Mình gặp tình trạng này lâu chưa, đã đi khám ở đâu chưa ạ?",
               "Anh/chị rảnh ngày nào trong tuần để bác sĩ khám và tư vấn trực tiếp ạ?"],
    "body": ["Anh/chị muốn thư giãn hay đang mỏi ở vùng nào ạ?", "Mình thích lực nhẹ, vừa hay mạnh ạ?",
             "Anh/chị thường rảnh buổi nào để em giữ chỗ ạ?"],
    "skin": ["Anh/chị đang quan tâm nhất vấn đề nào của da ạ?", "Mình đã từng chăm sóc ở đâu chưa, có hài lòng không ạ?",
             "Anh/chị rảnh buổi nào để chuyên viên soi da và tư vấn ạ?"],
    "other": ["Anh/chị đang cần bên em hỗ trợ điều gì nhất ạ?", "Mình mong muốn làm trong khoảng thời gian nào ạ?",
              "Anh/chị rảnh buổi nào để em sắp lịch ạ?"],
}
GROUP = {"dental": "dental", "medical": "dental", "massage": "body", "therapy": "body", "spa": "skin", "aesthetic": "skin"}


def _opening(kind: str, name: str, me: str, org: str, interest: str | None, visit: str | None) -> str:
    hello = f"Dạ em chào anh/chị {name}, em là {me} bên {org}."
    about = f" về {interest}" if interest else ""
    return f"{hello} " + {
        "missed_call": "Lúc trước anh/chị có gọi mà bên em chưa kịp nghe máy, em xin lỗi ạ. Anh/chị đang cần bên em hỗ trợ gì ạ?",
        "first_contact": f"Anh/chị vừa để lại thông tin quan tâm{about}, em gọi để hỏi thêm và tư vấn cho mình ạ.",
        "call_back": f"Em gọi lại như đã hẹn{about}. Giờ anh/chị nói chuyện vài phút được không ạ?",
        "quote": f"Bên em đã gửi báo giá{about}. Anh/chị xem qua có phần nào cần em giải thích thêm không ạ?",
        "confirm_booking": f"Em gọi để xác nhận lịch hẹn{f' {visit}' if visit else ''} của mình. Anh/chị vẫn qua được chứ ạ?",
        "after_visit": "Em gọi hỏi thăm sau lần anh/chị ghé bên em. Mình thấy thế nào, có điểm nào chưa hài lòng không ạ?",
    }.get(kind, f"Em gọi hỏi thăm{about}. Hiện anh/chị còn cần bên em hỗ trợ không ạ?")


class _Script(BaseModel):
    model_config = ConfigDict(extra="forbid")
    opening: str = Field(description="Hai câu mở đầu, xưng em, gọi khách là anh/chị, viết [TÊN] ở chỗ tên khách và [TÔI] ở chỗ tên người gọi")
    questions: list[str] = Field(description="Đúng ba câu hỏi ngắn để hiểu nhu cầu")
    close: str = Field(description="Một câu mời đặt lịch, không nêu giờ cụ thể")


SCRIPT_SYSTEM = """Bạn soạn lời thoại gọi điện cho nhân viên chăm sóc khách của nha khoa / spa tại Việt Nam.
Tiếng Việt tự nhiên, lịch sự, ngắn. Chỉ dùng thông tin được đưa. Không nêu giá, không hứa kết quả điều trị, không chẩn đoán,
không thúc ép, không bịa ưu đãi."""


def _worded(llm, facts: dict) -> _Script | None:
    text = json.dumps(facts, ensure_ascii=False)
    try:
        script = llm.generate_structured(SCRIPT_SYSTEM, text, _Script)
    except Exception as exc:  # noqa: BLE001 - the template is there already
        logger.warning("sales script failed: %s", type(exc).__name__)
        return None
    whole = " ".join([script.opening, *script.questions, script.close])
    if ai_config.grounded(whole, text, 4000) is None or any("human" not in p for p in guardrails.reply_problems(whole, set(), set())) or len(script.questions) != 3:
        return None
    return script


def _free_times(session: Session, ctx: TenantContext, branch_id: str | None, service: Service | None) -> list[dict]:
    """Two real free times on each of the next days, to offer by name."""
    if service is None or branch_id is None or not permissions.has(session, ctx, "bookings.view"):
        return []
    out, today = [], timeutil.local_today(TZ)
    for ahead in range(1, 5):
        try:
            slots = bookings.find_slots(session, ctx, branch_id=branch_id, service_id=service.id, day=today + timedelta(days=ahead))
        except DomainError:
            return out
        local = [s["start_at"].astimezone(timeutil.zone(TZ)) for s in slots]
        picked = [next((s for s in local if s.hour < 12), None), next((s for s in local if s.hour >= 14), None)]
        out += [{"start_at": s, "label": f"{s:%H:%M} {s:%d/%m}"} for s in picked if s]
        if len(out) >= 4:
            break
    return out[:4]


def _visible(session: Session, ctx: TenantContext, customer_id: str) -> Customer:
    customer = session.execute(select(Customer).where(Customer.id == customer_id, Customer.organization_id == ctx.organization_id,
                                                      Customer.deleted_at.is_(None), customers.visible_condition(session, ctx))).scalar_one_or_none()
    if customer is None:
        raise NotFound("Customer not found", code="customer_not_found")
    return customer


def brief(session: Session, ctx: TenantContext, customer_id: str, *, kind: str = "other") -> dict:
    """One card to read before dialling: the customer in five lines, what to say, what it costs, when there is room."""
    ctx = permissions.require(session, ctx, "ai.sales")
    c = _visible(session, ctx, customer_id)
    if kind not in WEIGHT:
        kind = "other"
    zone = timeutil.zone(TZ)
    h = crm.temperatures(session, ctx, [c])[c.id]
    last = session.execute(select(Booking.start_at, Service.name).join(Service, Service.id == Booking.service_id).where(
        Booking.customer_id == c.id, Booking.status == "completed").order_by(Booking.start_at.desc()).limit(1)).first()
    ahead = session.execute(select(Booking.start_at, Service.name).join(Service, Service.id == Booking.service_id).where(
        Booking.customer_id == c.id, Booking.status.in_(("held", "confirmed")), Booking.start_at > timeutil.now())
        .order_by(Booking.start_at).limit(1)).first()
    contact = permissions.has(session, ctx, "customers.contact")
    notes = [{"at": a.created_at, "body": a.body[:300], "who": a.actor_name} for a in session.execute(select(CustomerActivity).where(
        CustomerActivity.customer_id == c.id, CustomerActivity.kind.in_(("note", "call", "message", "visit")))
        .order_by(CustomerActivity.created_at.desc()).limit(3)).scalars()] if contact else []
    services = knowledge.search_services(session, ctx.organization_id, c.interest, 3) if c.interest else []
    group = GROUP.get(services[0].category if services else "", "other")

    facts = [f"Nguồn: {customers.SOURCE_LABELS.get(c.source, c.source)}", f"Nhu cầu: {c.interest or 'chưa rõ, cần hỏi'}",
             f"Trạng thái: {customers.STATUS_LABELS.get(c.lead_status, c.lead_status)}"]
    facts.append(f"Lần gần nhất: {last[1]}, {last[0].astimezone(zone):%d/%m/%Y}" if last else "Chưa dùng dịch vụ nào")
    if ahead:
        facts.append(f"Lịch sắp tới: {ahead[0].astimezone(zone):%H:%M %d/%m}, {ahead[1]}")
    stop = []
    if c.do_not_contact:
        stop.append("Khách đã yêu cầu không liên hệ: không gọi.")
    elif not c.marketing_consent and c.lead_status not in care.OPEN_LEADS:
        stop.append("Khách chưa đồng ý nhận tiếp thị: chỉ gọi về lịch hẹn hoặc hỏi thăm sau dịch vụ, không chào mời.")

    org = session.get(Organization, ctx.organization_id).name
    me = re.sub(r"\s*\(.*?\)", "", session.get(User, ctx.user_id).full_name) if ctx.user_id else "nhân viên"
    visit = f"lúc {ahead[0].astimezone(zone):%H:%M ngày %d/%m}" if ahead else None
    opening, questions = _opening(kind, c.full_name, me, org, c.interest, visit), QUESTIONS[group]
    close, used_ai = "Vậy em giữ cho anh/chị một chỗ nhé? Em có thể xếp vào một trong các giờ còn trống bên dưới ạ.", False
    llm = ai_config.llm_for(session, ctx.organization_id, "sales") if not stop else None
    if llm is not None:
        script = _worded(llm, {"ly_do_goi": care.KIND_LABELS.get(kind) or WHY.get(kind), "nhu_cau": ai_config.scrub(c.interest or ""),
                               "nguon": customers.SOURCE_LABELS.get(c.source, c.source), "co_so": org,
                               "dich_vu_lien_quan": [s.name for s in services], "da_tung_lam": last[1] if last else None,
                               "da_co_lich_hen": bool(ahead)})
        if script is not None:
            opening = script.opening.replace("[TÊN]", c.full_name).replace("[TÔI]", me)
            questions, close, used_ai = script.questions, script.close, True

    approved = guides.list_guides(session, ctx)["guides"] if permissions.has(session, ctx, "guides.view") else []
    notice = next((g["body"] for g in approved if g["kind"] == "notice" and g["language"] == "vi"), None)
    objections = [{"title": g["title"], "body": g["body"]} for g in approved if g["kind"] == "objection" and g["language"] == "vi"][:4]
    return {
        "customer_id": c.id, "full_name": c.full_name, "phone": c.phone if contact else customers.mask_phone(c.phone),
        "level": h["level"], "why": h["why"], "facts": facts, "stop": stop, "notes": notes, "notice": notice, "opening": opening,
        "questions": questions, "close": close, "objections": objections,
        "prices": [{"name": s.name, "price_vnd": s.price_vnd, "price_varies": s.price_varies, "minutes": s.duration_minutes} for s in services],
        "times": _free_times(session, ctx, c.branch_id or ctx.branch_id, services[0] if services else None) if not ahead else [],
        "times_for": services[0].name if services else None, "used_ai": used_ai,
    }


# --------------------------------------------------------------------------- a note into a result

_RESULTS: tuple[tuple[str, str], ...] = (
    ("stop", r"dung goi|khong goi nua|ngung goi|dung lien he|khong lien he|chan so|bao cao spam"),
    ("wrong_number", r"\b(sai so|nham so|khong phai (so|chi|anh))"),
    ("no_answer", r"khong (nghe|bat) may|khong nhac may|khong ai nghe|thue bao|may ban|tat may|khong lien lac duoc|do chuong"),
    ("booked", r"\b(da|vua) (dat|chot|hen) (lich|xong)|chot lich|dat lich (roi|luon|xong)|dong y (den|qua|lich)"),
    ("refused", r"khong (co )?(nhu cau|quan tam|lam nua|can)|tu choi|lam (o )?cho khac|da lam noi khac"),
)
_LATER = r"goi lai|lien he lai|hen lai|nhan lai|suy nghi|hoi (y kien )?(chong|vo|nha|gia dinh)|dang ban|ban hop|de xem"


def read_note(session: Session, ctx: TenantContext, text: str) -> dict:
    """What a typed (or dictated) note seems to say: a result and when to call again. Nothing is saved: the person
    checks it and confirms on the task."""
    ctx = permissions.require(session, ctx, "ai.sales")
    text = " ".join((text or "").split())
    if not 3 <= len(text) <= 1000:
        raise InvalidRequest("Write what was said (3 to 1000 characters)", code="ai_note")
    q = fold(text)
    result = next((key for key, pattern in _RESULTS if re.search(pattern, q)), None)
    today = timeutil.local_today(TZ)
    day = rules._read_day(text, q, today)
    clock, period = rules._read_time(q)
    later = bool(re.search(_LATER, q))
    span = re.search(r"\b(\d{1,2}|mot|hai|ba|vai) (ngay|tuan|thang) (nua|sau|toi)\b", q)
    if day is None and span:
        n = {"mot": 1, "hai": 2, "ba": 3, "vai": 3}.get(span[1]) or int(span[1])
        day = today + timedelta(days=n * {"ngay": 1, "tuan": 7, "thang": 30}[span[2]])
    elif day is None and re.search(r"\btuan (sau|toi)\b", q):
        day = today + timedelta(days=7 - today.weekday())
    next_at = None
    if result not in ("stop", "refused", "wrong_number", "booked") and (day or (later and (clock or period))):
        clock = clock or {"sang": "09:00", "trua": "11:30", "chieu": "15:00", "toi": "18:00"}.get(period, "09:00")
        hour, minute = (int(x) for x in clock.split(":"))
        next_at = datetime.combine(day or today, time(hour, minute), timeutil.zone(TZ))
        if next_at <= timeutil.now():
            next_at = next_at + timedelta(days=1) if day in (None, today) else None
    label = care.RESULT_LABELS[result or "reached"]
    when = f", gọi lại {next_at:%H:%M %d/%m}" if next_at else ""
    return {"result": result or "reached", "result_label": label, "next_at": next_at, "sure": result is not None or next_at is not None,
            "text": text, "summary": f"{label}{when}."}
