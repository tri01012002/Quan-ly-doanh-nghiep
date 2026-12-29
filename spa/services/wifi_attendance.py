"""Attendance by the company Wi-Fi.

A small program on the office computer (it must sit on the Wi-Fi network itself) reports when each registered phone was
first and last seen. A day whose times are clear enters the timesheet by itself the next morning. Anything else (late,
early, a long silence, another phone, half a day nobody planned) waits: the employee says what the right times are, and
a manager decides only on those. The phone's Wi-Fi address never leaves the scanner.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import date, datetime, time, timedelta

import jwt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound, Unauthorized
from spa.models import Attendance, Branch, Employee, Membership, Shift, User, WifiDay, WifiPhone, WifiSite
from spa.security import decode_token, issue_token
from spa.services import attendance, audit, leave, notifications, permissions
from spa.services.workdays import HOURS
from spa.tenancy import TenantContext, load_branch

LONG_GAP = 60        # minutes of silence in working hours that make the times doubtful
REPORT_DAYS = 14     # how far back a scanner that was offline may report
ASK_DAYS = 14        # how far back an employee may explain a day
TOKEN_MINUTES = 3
PURPOSES = ("link", "here")
WAITING = ("check", "sent")
SPLIT = time(12, 0), time(13, 30)


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_site(session: Session, ctx: TenantContext, *, branch_id: str, url: str) -> str:
    """Set up (or give a new key to) the scanner of a branch. The key is returned once and only its hash is kept."""
    ctx = permissions.require(session, ctx, "attendance.configure")
    load_branch(session, ctx, branch_id)
    key = secrets.token_urlsafe(32)
    site = session.get(WifiSite, branch_id)
    if site is None:
        site = WifiSite(branch_id=branch_id, organization_id=ctx.organization_id)
        session.add(site)
    site.key_hash, site.url, site.is_active = _hash(key), url.rstrip("/"), True
    session.commit()
    return key


def site_by_key(session: Session, key: str | None) -> WifiSite:
    site = session.execute(select(WifiSite).where(WifiSite.key_hash == _hash(key or ""))).scalar_one_or_none()
    if site is None or not site.is_active:
        raise Unauthorized("Unknown scanner")
    return site


# --------------------------------------------------------------------------- what a day means


def _expected(session: Session, employee: Employee, day: date, tz: str) -> tuple[datetime, datetime, bool]:
    """(start, end, planned shift?): the day's shifts, else the other half of a half day of leave, else 08:00-17:30."""
    start, end = timeutil.day_bounds(day, tz)
    shifts = session.execute(select(Shift.start_at, Shift.end_at).where(
        Shift.employee_id == employee.id, Shift.status == "planned", Shift.start_at >= start, Shift.start_at < end)).all()
    if shifts:
        return min(s for s, _ in shifts), max(e for _, e in shifts), True
    halves = [part for part, _ in leave.approved_halves(session, employee.branch_id, day, day).get(employee.id, {}).get(day, [])]
    hours = HOURS["pm" if halves == ["am"] else "am" if halves == ["pm"] else "full"]
    zone = timeutil.zone(tz)
    return datetime.combine(day, hours[0], zone), datetime.combine(day, hours[1], zone), False


def _half(came: datetime, went: datetime, tz: str) -> bool:
    zone = timeutil.zone(tz)
    return went.astimezone(zone).time() <= SPLIT[1] or came.astimezone(zone).time() >= SPLIT[0]


def _late_early(session: Session, employee: Employee, day: date, tz: str, came: datetime, went: datetime) -> tuple[int, int]:
    start, end, planned = _expected(session, employee, day, tz)
    if not planned and _half(came, went, tz):  # only one half worked: judged against that half
        hours = HOURS["am" if came.astimezone(timeutil.zone(tz)).time() < SPLIT[0] else "pm"]
        start, end = (datetime.combine(day, h, timeutil.zone(tz)) for h in hours)
    grace = settings.ATTENDANCE_GRACE_MINUTES
    return attendance.late_minutes(start, came, grace), attendance.early_leave_minutes(end, went, grace)


def issues(session: Session, row: WifiDay, employee: Employee, tz: str) -> list[dict]:
    """Why this day cannot enter by itself; empty: it is clear."""
    if row.first_seen_at is None:
        return [{"code": "unseen"}]
    found = []
    start, end, planned = _expected(session, employee, row.day, tz)
    if row.first_seen_at == row.last_seen_at:
        found.append({"code": "once"})
    elif not planned and (end - start) > timedelta(hours=5) and _half(row.first_seen_at, row.last_seen_at, tz):
        found.append({"code": "half"})
    else:
        late, early = _late_early(session, employee, row.day, tz, row.first_seen_at, row.last_seen_at)
        if late:
            found.append({"code": "late", "minutes": late})
        if early:
            found.append({"code": "early", "minutes": early})
    if row.gap_minutes > LONG_GAP:
        found.append({"code": "gap", "minutes": row.gap_minutes})
    if row.other_phone:
        found.append({"code": "other_phone"})
    return found


def _enter(session: Session, row: WifiDay, employee: Employee, tz: str, came: datetime, went: datetime, *,
           by: str | None) -> None:
    """Write the day in the attendance records, which the timesheet and payroll read. The caller commits."""
    if went <= came:
        raise InvalidRequest("Check-out must be after check-in", code="wifi_times")
    attendance.ensure_payroll_open(session, employee, came)
    start, end = timeutil.day_bounds(row.day, tz)
    if session.execute(select(Attendance.id).where(
            Attendance.employee_id == employee.id, Attendance.check_in_at >= start, Attendance.check_in_at < end)).first():
        raise Conflict("Ngày này đã có giờ chấm công", code="attendance_overlap")
    attendance._check_overlap(session, employee.id, came, went)
    shift = attendance.shift_for_check_in(session, employee.id, came)
    late, early = _late_early(session, employee, row.day, tz, came, went)
    record = Attendance(organization_id=row.organization_id, employee_id=employee.id, shift_id=shift.id if shift else None,
                        check_in_at=came, check_out_at=went, late_minutes=late, early_leave_minutes=early,
                        method="device" if (came, went) == (row.first_seen_at, row.last_seen_at) else "manual",
                        recorded_by_user_id=by, note="Chấm công Wi-Fi")
    session.add(record)
    session.flush()
    row.attendance_id = record.id
    row.half = not _expected(session, employee, row.day, tz)[2] and _half(came, went, tz)


def settle(session: Session, organization_id: str) -> dict:
    """Decide the days that are over: the clear ones enter the timesheet, the others are given to their employee."""
    counts = {"auto": 0, "check": 0}
    rows = session.execute(select(WifiDay, Employee, Branch.timezone).join(Employee, Employee.id == WifiDay.employee_id)
                           .join(Branch, Branch.id == WifiDay.branch_id)
                           .where(WifiDay.organization_id == organization_id, WifiDay.status == "open",
                                  WifiDay.day < timeutil.now().date() + timedelta(days=1))
                           .with_for_update(of=WifiDay, skip_locked=True)).all()
    for row, employee, tz in rows:
        if row.day >= timeutil.local_today(tz):
            continue
        row.status = "check"
        if not issues(session, row, employee, tz):
            try:
                _enter(session, row, employee, tz, row.first_seen_at, row.last_seen_at, by=None)
                row.status = "auto"
            except Conflict:  # already recorded another way, or the month's payroll is closed: a person looks at it
                pass
        counts[row.status] += 1
        if row.status == "check":
            notifications.send(session, organization_id, {employee.user_id}, "approval",
                               f"Xác nhận giờ làm ngày {row.day:%d/%m}", "Giờ Wi-Fi ghi được chưa rõ, hãy xác nhận giờ đúng.",
                               link="wifi-attendance")
    session.commit()
    return counts


# --------------------------------------------------------------------------- the scanner's calls


def _person(session: Session, site: WifiSite, token: str, purpose: str) -> Employee:
    """Whose account pressed the button in the CRM a moment ago, for this branch."""
    try:
        claims = decode_token(token)
    except jwt.PyJWTError as exc:
        raise Unauthorized("Expired", code="wifi_expired") from exc
    user = session.get(User, str(claims.get("sub", "")))
    if claims.get("purpose") != f"wifi_{purpose}:{site.branch_id}" or user is None or not user.is_active \
            or int(claims.get("ver", 0)) != (user.token_version or 0):
        raise Unauthorized("Expired", code="wifi_expired")
    employee = session.execute(select(Employee).where(Employee.organization_id == site.organization_id,
                                                      Employee.user_id == user.id)).scalar_one_or_none()
    if employee is None or not employee.is_active:
        raise Unauthorized("Expired", code="wifi_expired")
    return employee


def _known(session: Session, site: WifiSite, employee: Employee, phone_id: str | None) -> WifiPhone | None:
    """The registration of the phone in hand. One phone does not speak for two people."""
    phone = session.get(WifiPhone, phone_id) if phone_id else None
    if phone is None or phone.branch_id != site.branch_id:
        return None
    if phone.employee_id != employee.id:
        raise Conflict("This phone is registered to somebody else", code="wifi_phone_taken")
    return phone


def link(session: Session, site: WifiSite, *, token: str, phone_id: str | None) -> str:
    employee = _person(session, site, token, "link")
    _known(session, site, employee, phone_id)
    phone = session.execute(select(WifiPhone).where(WifiPhone.employee_id == employee.id,
                                                    WifiPhone.branch_id == site.branch_id)).scalar_one_or_none()
    if phone is None:
        phone = WifiPhone(organization_id=site.organization_id, branch_id=site.branch_id, employee_id=employee.id)
        session.add(phone)
    phone.consent_at = phone.last_seen_at = timeutil.now()
    session.flush()
    _saw(session, site, employee, phone.last_seen_at, phone.last_seen_at)
    session.commit()
    return phone.id


def here(session: Session, site: WifiSite, *, token: str, phone_id: str | None) -> None:
    """"Tôi đã đến / tôi về": the phone in hand is on the Wi-Fi right now, asleep or not a minute ago."""
    employee = _person(session, site, token, "here")
    phone = _known(session, site, employee, phone_id)
    now = timeutil.now()
    _saw(session, site, employee, now, now, other_phone=phone is None)
    session.commit()


def _saw(session: Session, site: WifiSite, employee: Employee, first: datetime, last: datetime, *, gap: int | None = None,
         other_phone: bool = False, day: date | None = None) -> None:
    tz = session.get(Branch, site.branch_id).timezone
    day = day or first.astimezone(timeutil.zone(tz)).date()
    query = select(WifiDay).where(WifiDay.employee_id == employee.id, WifiDay.day == day).with_for_update()
    row = session.execute(query).scalar_one_or_none()
    if row is None:
        try:
            with session.begin_nested():
                row = WifiDay(organization_id=site.organization_id, branch_id=site.branch_id, employee_id=employee.id,
                              day=day, status="open", gap_minutes=0, other_phone=False, half=False)
                session.add(row)
        except IntegrityError:  # the button and the scanner at the same moment
            row = session.execute(query).scalar_one()
    if row.status in ("auto", "approved", "rejected"):
        return  # decided: a late report changes nothing
    row.first_seen_at = min(row.first_seen_at or first, first)
    row.last_seen_at = max(row.last_seen_at or last, last)
    if gap is not None:
        row.gap_minutes = gap
    row.other_phone = row.other_phone or other_phone
    session.flush()


def report(session: Session, site: WifiSite, rows: list[dict]) -> dict:
    """Every minute: what was seen. Answers which phones are still registered, so the scanner forgets the others."""
    now = timeutil.now()
    tz = timeutil.zone(session.get(Branch, site.branch_id).timezone)
    phones = {p.id: (p, e) for p, e in session.execute(select(WifiPhone, Employee).join(
        Employee, Employee.id == WifiPhone.employee_id).where(WifiPhone.branch_id == site.branch_id,
                                                              Employee.is_active.is_(True))).all()}
    today = now.astimezone(tz).date()
    for item in rows:
        found = phones.get(item["phone_id"])
        first, last = item["first"].replace(tzinfo=tz), item["last"].replace(tzinfo=tz)
        if found is None or last < first or first.date() != item["day"] or last - first > timedelta(hours=24) \
                or last > now + timedelta(minutes=5) or not today - timedelta(days=REPORT_DAYS) <= item["day"] <= today:
            continue
        phone, employee = found
        phone.last_seen_at = max(phone.last_seen_at or last, last)
        _saw(session, site, employee, first, last, gap=item["gap"], day=item["day"])
    site.last_seen_at = now
    session.commit()
    settle(session, site.organization_id)
    return {"phones": sorted(phones)}


# --------------------------------------------------------------------------- the employee's own


def _me(session: Session, ctx: TenantContext) -> Employee:
    ctx = permissions.require(session, ctx, "attendance.self")
    employee = session.get(Employee, ctx.employee_id) if ctx.employee_id else None
    if employee is None or not employee.is_active:
        raise NotFound("Your account is not linked to an employee", code="no_employee")
    return employee


def _sites(session: Session, organization_id: str) -> list[dict]:
    quiet = timeutil.now() - timedelta(minutes=10)
    return [{"branch_id": s.branch_id, "branch_name": name, "last_seen_at": s.last_seen_at,
             "working": s.last_seen_at is not None and s.last_seen_at > quiet}
            for s, name in session.execute(select(WifiSite, Branch.name).join(Branch, Branch.id == WifiSite.branch_id).where(
                WifiSite.organization_id == organization_id, WifiSite.is_active.is_(True)).order_by(Branch.name)).all()]


def _out(session: Session, row: WifiDay, employee: Employee, branch: Branch) -> dict:
    record = session.get(Attendance, row.attendance_id) if row.attendance_id else None
    return {"id": row.id, "employee_id": employee.id, "full_name": employee.full_name, "day": row.day,
            "branch_name": branch.name, "status": row.status, "first_seen_at": row.first_seen_at,
            "last_seen_at": row.last_seen_at, "asked_in_at": row.asked_in_at, "asked_out_at": row.asked_out_at,
            "reason": row.reason, "decision_note": row.decision_note,
            "check_in_at": record.check_in_at if record else None, "check_out_at": record.check_out_at if record else None,
            "units": (0.5 if row.half else 1) if record else 0,
            "issues": issues(session, row, employee, branch.timezone) if row.status in WAITING else []}


def mine(session: Session, ctx: TenantContext) -> dict:
    employee = _me(session, ctx)
    tz = session.get(Branch, employee.branch_id).timezone
    today = timeutil.local_today(tz)
    rows = session.execute(select(WifiDay, Branch).join(Branch, Branch.id == WifiDay.branch_id).where(
        WifiDay.employee_id == employee.id, WifiDay.day >= today - timedelta(days=30)).order_by(WifiDay.day.desc())).all()
    phones = set(session.execute(select(WifiPhone.branch_id).where(WifiPhone.employee_id == employee.id)).scalars())
    return {"today": today, "ask_from": today - timedelta(days=ASK_DAYS),
            "sites": [{**s, "linked": s["branch_id"] in phones} for s in _sites(session, ctx.organization_id)],
            "days": [_out(session, r, employee, b) for r, b in rows]}


def start(session: Session, ctx: TenantContext, *, branch_id: str, purpose: str, consent: bool) -> dict:
    """The address of the scanner the phone opens next, with a token that says who for a few minutes."""
    employee = _me(session, ctx)
    site = session.get(WifiSite, branch_id)
    if purpose not in PURPOSES or site is None or site.organization_id != ctx.organization_id or not site.is_active:
        raise NotFound("This branch has no Wi-Fi attendance")
    linked = session.execute(select(WifiPhone.id).where(WifiPhone.employee_id == employee.id,
                                                        WifiPhone.branch_id == branch_id)).first()
    if purpose == "link" and not consent or purpose == "here" and not linked:
        raise InvalidRequest("Register the phone and agree first", code="wifi_consent")
    user = session.get(User, ctx.user_id)
    token = issue_token(user.id, version=user.token_version or 0, purpose=f"wifi_{purpose}:{branch_id}", minutes=TOKEN_MINUTES)
    return {"url": f"{site.url}/{'gan' if purpose == 'link' else 'co-mat'}?ma={token}"}


def unlink(session: Session, ctx: TenantContext, branch_id: str) -> None:
    """Stop: the scanner forgets the phone at its next call. Days already counted stay in the timesheet."""
    employee = _me(session, ctx)
    phone = session.execute(select(WifiPhone).where(WifiPhone.employee_id == employee.id,
                                                    WifiPhone.branch_id == branch_id)).scalar_one_or_none()
    if phone is not None:
        session.delete(phone)
        session.commit()


def _times(day: date, came: time, went: time, tz: str) -> tuple[datetime, datetime]:
    zone = timeutil.zone(tz)
    a, b = datetime.combine(day, came, zone), datetime.combine(day, went, zone)
    if b <= a or b > timeutil.now():
        raise InvalidRequest("Times out of order or ahead of now", code="wifi_times")
    return a, b


def explain(session: Session, ctx: TenantContext, *, day: date, check_in: time, check_out: time, reason: str) -> dict:
    """The employee says when they really came and left, and why the Wi-Fi did not show it."""
    employee = _me(session, ctx)
    branch = session.get(Branch, employee.branch_id)
    today = timeutil.local_today(branch.timezone)
    if not today - timedelta(days=ASK_DAYS) <= day < today:
        raise InvalidRequest("Only the last days can be explained", code="wifi_day_range")
    reason = " ".join(reason.split())
    if len(reason) < 3:
        raise InvalidRequest("Say why", code="reason_required")
    came, went = _times(day, check_in, check_out, branch.timezone)
    row = session.execute(select(WifiDay).where(WifiDay.employee_id == employee.id, WifiDay.day == day)
                          .with_for_update()).scalar_one_or_none()
    if row is None:
        row = WifiDay(organization_id=ctx.organization_id, branch_id=branch.id, employee_id=employee.id, day=day,
                      gap_minutes=0, other_phone=False, half=False)
        session.add(row)
    elif row.status not in WAITING:
        raise Conflict("This day is already decided", code="wifi_decided")
    first_time = row.status != "sent"
    row.status, row.asked_in_at, row.asked_out_at, row.reason = "sent", came, went, reason[:300]
    session.flush()
    if first_time:
        managers = permissions.users_with(session, ctx.organization_id, "attendance.manual", employee.branch_id)
        notifications.send(session, ctx.organization_id, managers, "approval", f"{employee.full_name} xác nhận giờ làm {day:%d/%m}",
                           reason[:200], link="wifi-attendance", skip=ctx.user_id)
    session.commit()
    return _out(session, row, employee, session.get(Branch, row.branch_id))


# --------------------------------------------------------------------------- the manager's


def _reach(session: Session, ctx: TenantContext):
    reach = permissions.people(session, ctx, "attendance")
    return reach.where(Employee.id)


def staff(session: Session, ctx: TenantContext, *, branch_id: str, day: date) -> dict:
    """What waits for a decision, one day of everybody, and who has no phone registered."""
    ctx = permissions.require(session, ctx, "attendance.view")
    branch = load_branch(session, ctx, branch_id)
    may = permissions.has(session, ctx, "attendance.manual")
    query = select(WifiDay, Employee, Branch).join(Employee, Employee.id == WifiDay.employee_id).join(
        Branch, Branch.id == WifiDay.branch_id).where(WifiDay.organization_id == ctx.organization_id,
                                                      Employee.branch_id == branch.id, _reach(session, ctx))
    waiting = session.execute(query.where(WifiDay.status.in_(WAITING)).order_by(WifiDay.day, Employee.full_name)).all()
    today = {r.employee_id: (r, b) for r, _, b in session.execute(query.where(WifiDay.day == day)).all()}
    people = session.execute(select(Employee).where(
        Employee.branch_id == branch.id, Employee.is_active.is_(True),
        Employee.user_id.in_(select(Membership.user_id).where(  # not the locked shared accounts
            Membership.organization_id == ctx.organization_id, Membership.status == "active")),
        Employee.department != "collaborator", _reach(session, ctx)).order_by(Employee.full_name)).scalars().all()
    phones = set(session.execute(select(WifiPhone.employee_id).where(WifiPhone.organization_id == ctx.organization_id)).scalars())
    return {
        "sites": _sites(session, ctx.organization_id), "can_decide": may,
        "waiting": [{**_out(session, r, e, b), "own": ctx.role != "owner" and e.id == ctx.employee_id} for r, e, b in waiting],
        "people": [{"employee_id": e.id, "full_name": e.full_name, "linked": e.id in phones,
                    "day": _out(session, today[e.id][0], e, today[e.id][1]) if e.id in today else None} for e in people],
    }


def _decidable(session: Session, ctx: TenantContext, day_id: str) -> tuple[WifiDay, Employee, Branch]:
    found = session.execute(select(WifiDay, Employee).join(Employee, Employee.id == WifiDay.employee_id).where(
        WifiDay.id == day_id, WifiDay.organization_id == ctx.organization_id, _reach(session, ctx))
        .with_for_update(of=WifiDay)).one_or_none()
    if found is None:
        raise NotFound("Day not found")
    row, employee = found
    ctx.check_branch(employee.branch_id)
    if ctx.role != "owner" and employee.id == ctx.employee_id:
        raise Forbidden("Nobody decides their own attendance", code="own_attendance")
    return row, employee, session.get(Branch, row.branch_id)


def _log(session: Session, row: WifiDay, employee: Employee, before: str, note: str | None) -> None:
    audit.note(session, row.organization_id, entity_type="timesheet", entity_id=employee.id, branch_id=employee.branch_id,
               label=f"Chấm công Wi-Fi {employee.full_name} ({employee.code}) ngày {row.day:%d/%m/%Y}",
               changes={"status": [before, row.status], "reason": [None, note]})


def _decide(session: Session, ctx: TenantContext, row: WifiDay, note: str | None) -> None:
    row.decided_by_user_id, row.decided_at, row.decision_note = ctx.user_id, timeutil.now(), (note or "")[:300] or None


def decide(session: Session, ctx: TenantContext, day_id: str, *, action: str, check_in: time | None = None,
           check_out: time | None = None, note: str | None = None, commit: bool = True) -> dict:
    """approve (with the given times, else the employee's, else the Wi-Fi's), reject, or reopen a day already decided."""
    ctx = permissions.require(session, ctx, "attendance.manual")
    row, employee, branch = _decidable(session, ctx, day_id)
    before, note = row.status, " ".join((note or "").split())
    if action == "reopen":
        if before not in ("auto", "approved", "rejected"):
            raise Conflict("This day is still open", code="wifi_decided")
        if len(note) < 3:
            raise InvalidRequest("Say why", code="reason_required")
        record = session.get(Attendance, row.attendance_id) if row.attendance_id else None
        if record is not None:
            attendance.ensure_payroll_open(session, employee, record.check_in_at)
            row.attendance_id = None
            session.flush()
            session.delete(record)
        row.status, row.half = "sent" if row.asked_in_at else "check", False
    elif before not in WAITING:
        raise Conflict("This day is already decided", code="wifi_decided")
    elif action == "reject":
        if len(note) < 3:
            raise InvalidRequest("Say why", code="reason_required")
        row.status = "rejected"
    elif action == "approve":
        if check_in and check_out:
            came, went = _times(row.day, check_in, check_out, branch.timezone)
        else:
            came, went = (row.asked_in_at, row.asked_out_at) if row.asked_in_at else (row.first_seen_at, row.last_seen_at)
        _enter(session, row, employee, branch.timezone, came, went, by=ctx.user_id)
        row.status = "approved"
    else:
        raise InvalidRequest("Unknown action")
    _decide(session, ctx, row, note)
    _log(session, row, employee, before, note or None)
    if action != "approve" or (check_in and check_out):
        title = {"reject": "không được tính", "reopen": "được mở lại", "approve": "đã được quản lý sửa giờ"}[action]
        notifications.send(session, ctx.organization_id, {employee.user_id}, "approval", f"Giờ làm ngày {row.day:%d/%m} {title}",
                           note or None, link="wifi-attendance", skip=ctx.user_id)
    session.flush()
    if commit:
        session.commit()
    return _out(session, row, employee, branch)


def approve_many(session: Session, ctx: TenantContext, ids: list[str]) -> dict:
    """The one-button approval, only for days the employee has confirmed. One that cannot be entered does not stop the rest."""
    done, failed = 0, []
    for day_id in ids:
        name = None
        try:
            with session.begin_nested():
                row, employee, _ = _decidable(session, permissions.require(session, ctx, "attendance.manual"), day_id)
                name = f"{employee.full_name} {row.day:%d/%m}"
                if row.status != "sent":
                    raise Conflict("Not confirmed by the employee yet", code="wifi_not_sent")
                decide(session, ctx, day_id, action="approve", commit=False)
            done += 1
        except (Conflict, InvalidRequest, NotFound, Forbidden) as exc:
            if name is None and isinstance(exc, Forbidden) and exc.code != "own_attendance":
                raise
            failed.append({"id": day_id, "name": name, "code": exc.code})
    session.commit()
    return {"approved": done, "failed": failed}
