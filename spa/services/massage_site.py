"""The massage website (websites/massage) and the CRM: prices, free times, bookings, enquiries, helpful articles.

* One guest and one treatment, on a day the CRM has a shift of somebody trained for it: the free times are the CRM's and
  sending books one, through the same engine as the front desk.
* Everything else (couples and groups, several treatments, a treatment or a day the CRM does not know yet) is a request:
  a customer with all the details, and the front desk calls back. The visitor is told which of the two happened.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import InvalidRequest
from spa.models import Branch, EmployeeSkill, Employee, Service, Shift, WebPostLike
from spa.ratelimit import MissCounter
from spa.services import business_models, clinic_site, hours, workplaces
from spa.services.massage_menu import OPTIONS

SITE = "massage"
OPEN = [["07:30", "19:30"]]  # printed on the website; used while the branch has no opening hours in the CRM
STEP = 30
MAX_GUESTS = 12
MAX_DAYS = 90
CONTACTS = {"call": "gọi điện", "zalo": "Zalo", "whatsapp": "WhatsApp", "kakao": "KakaoTalk", "line": "Line", "wechat": "WeChat"}
likes_limit = MissCounter("massage_site_likes", limit=60)


def _money(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + "đ"


def _services(session: Session, branch: Branch) -> dict[int, Service]:
    """Option on the website -> the service in the price list, for those it has."""
    rows = business_models.services_for_branch(list(session.execute(select(Service).where(
        Service.organization_id == branch.organization_id, Service.is_active.is_(True))).scalars()), branch)
    codes, names = {s.code: s for s in rows}, {s.name.casefold(): s for s in rows}
    found = {k: codes.get(o.code) or names.get(o.name.casefold()) for k, o in OPTIONS.items()}
    return {k: s for k, s in found.items() if s is not None}


def prices(session: Session) -> dict:
    """Only what the price list knows; the website keeps its own figure for the rest."""
    branch = clinic_site.branch_of(session, SITE)
    return {str(k): {"price": s.price_vnd, "durationMinutes": s.duration_minutes}
            for k, s in _services(session, branch).items() if s.price_vnd > 0}


def _spans(branch: Branch, day: date) -> list[list[str]]:
    known = hours.parse(branch)
    return OPEN if known is None else known.get(str(day.weekday()), [])


def _live(session: Session, branch: Branch, service: Service | None, day: date) -> bool:
    """The CRM can say who is free: somebody trained for this treatment has a shift that day."""
    today = timeutil.now().astimezone(timeutil.zone(branch.timezone)).date()
    if service is None or not today <= day <= today + timedelta(days=clinic_site.DAYS_AHEAD):
        return False
    start, end = timeutil.day_bounds(day, branch.timezone)
    return session.execute(select(Shift.id).join(Employee, Employee.id == Shift.employee_id)
                           .join(EmployeeSkill, EmployeeSkill.employee_id == Employee.id).where(
        Shift.branch_id == branch.id, Shift.status == "planned", Shift.start_at < end, Shift.end_at > start,
        Employee.is_active.is_(True), workplaces.works_at(branch.id), EmployeeSkill.service_id == service.id).limit(1)).first() is not None


def _check_options(options: list[int]) -> None:
    if not options or any(o not in OPTIONS for o in options):
        raise InvalidRequest("Unknown treatment", code="unknown_treatment")


def availability(session: Session, *, options: list[int], guests: int, day: date, ip: str | None) -> dict:
    """``live``: these times are free in the CRM. Otherwise the half hours the spa is open, to ask for."""
    _check_options(options)
    branch = clinic_site.branch_of(session, SITE)
    known = _services(session, branch)
    spans = _spans(branch, day)
    answer = {"open": spans}
    if len(options) == 1 and guests == 1 and _live(session, branch, known.get(options[0]), day):
        found = clinic_site.slots(session, SITE, str(options[0]), day, ip)
        return {**answer, "live": True, "times": [s["time"] for s in found]}
    clinic_site.lookups.check(ip)
    clinic_site.lookups.miss(ip)
    length = timedelta(minutes=max(known[o].duration_minutes if o in known else OPTIONS[o].minutes for o in options))
    zone, now, times = timeutil.zone(branch.timezone), timeutil.now(), []
    earliest = now + timedelta(minutes=settings.BOOKING_MIN_LEAD_MINUTES)
    if day <= now.astimezone(zone).date() + timedelta(days=MAX_DAYS):
        for minute in range(0, 24 * 60, STEP):
            start = datetime(day.year, day.month, day.day, minute // 60, minute % 60, tzinfo=zone)
            end = start + length
            last = "24:00" if end.date() > day and end.strftime("%H:%M") == "00:00" else end.strftime("%H:%M") if end.date() == day else None
            if start > earliest and last and any(a <= start.strftime("%H:%M") and last <= b for a, b in spans):
                times.append(start.strftime("%H:%M"))
    return {**answer, "live": False, "times": times}


def code_for(submission_key: str, at: datetime) -> str:
    """The same form always has the same code; it is also in the customer's notes, so the front desk can find it."""
    return f"DANAMA-{at:%y%m%d}-{hashlib.sha256(submission_key.encode()).hexdigest()[:6].upper()}"


def _contacts(**ids: str | None) -> str | None:
    return "; ".join(f"{name}: {value.strip()}" for name, value in ids.items() if value and value.strip()) or None


def book(session: Session, *, ip: str | None, items: list[tuple[int, int]], start_at: datetime, submission_key: str,
         note: str | None, whatsapp: str | None, line: str | None, wechat: str | None, **form) -> dict:
    """``items``: (option, guests)."""
    _check_options([o for o, _ in items])
    guests = sum(n for _, n in items)
    if guests > MAX_GUESTS:
        raise InvalidRequest("Groups this large are booked by phone", code="too_many_guests")
    branch = clinic_site.branch_of(session, SITE)
    zone, now, start_at = timeutil.zone(branch.timezone), timeutil.now(), timeutil.require_aware(start_at, "scheduledAt")
    local = start_at.astimezone(zone)
    if not now < start_at <= now + timedelta(days=MAX_DAYS + 1) or not any(
            a <= local.strftime("%H:%M") < b for a, b in _spans(branch, local.date())):
        raise InvalidRequest("The spa is not open then", code="bad_time")
    known = _services(session, branch)
    rows, total = [], 0
    for option, people in items:
        service, printed = known.get(option), OPTIONS[option]
        price = service.price_vnd if service is not None and service.price_vnd > 0 else printed.price_vnd
        rows.append(f"{printed.name}" + (f" × {people} khách" if people > 1 else ""))
        total += price * people
    single = items[0][0] if len(items) == 1 and guests == 1 else None
    live = single is not None and _live(session, branch, known.get(single), local.date())
    code = code_for(submission_key, now.astimezone(zone))
    message = "\n".join(p for p in (
        f"Mã đặt lịch: {code}", f"Dịch vụ: {'; '.join(rows)}", f"Số khách: {guests}" if guests > 1 else None,
        f"Tổng theo bảng giá: {_money(total)}", _contacts(WhatsApp=whatsapp, Line=line, WeChat=wechat),
        f"Lời nhắn: {note.strip()}" if note and note.strip() else None) if p)
    result = clinic_site.request(
        session, SITE, ip=ip, service=str(single) if live else None, start_at=start_at if live else None,
        wish=f"{local:%H:%M %d/%m/%Y}", submission_key=submission_key, message=message,
        interest=("Massage: " + "; ".join(rows))[:200], **form)
    return {"bookingCode": code, "receivedAt": now, "booked": result["booked"]}


def consult(session: Session, *, ip: str | None, submission_key: str, contact_method: str, note: str | None, **form) -> dict:
    now = timeutil.now()
    clinic_site.request(
        session, SITE, ip=ip, service=None, start_at=None, wish=None, submission_key=submission_key,
        interest="Tư vấn massage", message="\n".join(p for p in (
            f"Muốn được liên hệ qua: {CONTACTS[contact_method]}", f"Lời nhắn: {note.strip()}" if note and note.strip() else None) if p), **form)
    return {"leadId": code_for(submission_key, now).replace("DANAMA", "TUVAN")}


# --------------------------------------------------------------------------- helpful articles


def _visitor(token: str | None) -> str | None:
    return hashlib.sha256(token.encode()).hexdigest() if token else None


def likes(session: Session, slug: str, token: str | None) -> dict:
    org = clinic_site.branch_of(session, SITE).organization_id
    mine = (WebPostLike.organization_id == org, WebPostLike.slug == slug)
    return {"likes": session.execute(select(func.count()).select_from(WebPostLike).where(*mine)).scalar_one(),
            "liked": bool(token) and session.get(WebPostLike, (org, slug, _visitor(token))) is not None}


def like(session: Session, slug: str, token: str, liked: bool, ip: str | None) -> dict:
    likes_limit.check(ip)
    likes_limit.miss(ip)
    key = (clinic_site.branch_of(session, SITE).organization_id, slug, _visitor(token))
    row = session.get(WebPostLike, key)
    if liked and row is None:
        session.add(WebPostLike(organization_id=key[0], slug=slug, visitor=key[2]))
    elif not liked and row is not None:
        session.delete(row)
    try:
        session.commit()
    except IntegrityError:  # pressed twice at the same moment
        session.rollback()
    return likes(session, slug, token)
