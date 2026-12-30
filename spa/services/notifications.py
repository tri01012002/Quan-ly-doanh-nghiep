"""Staff notifications (the bell in the staff app) raised from booking events.

``on_booking_event`` is called by the booking engine for every event it records, in the same
transaction, so no way of making or changing a booking (front desk, AI chat, customers' app) can
forget to tell the people concerned:

* the performer, when a booking of theirs is made, moved, given to someone else or cancelled
  (not when they did it themself);
* the leads of the service's category (or, if the category has none, the branch's managers and
  front desk) when a customer booked "anyone" themself, and when a customer moved or cancelled a
  booking from the app.

Moving a booking (time or person) clears "Đã nhận việc", so the performer confirms again.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from spa import timeutil
from spa.models import Booking, Branch, CategoryLead, Customer, Employee, Membership, Service, StaffNotification
from spa.tenancy import TenantContext, works_in

RETENTION_DAYS = 60
CHANNEL_LABELS = {"app": "App khách", "ai_agent": "Trợ lý AI", "phone": "điện thoại", "walk_in": "khách đến trực tiếp",
                  "messenger": "Messenger", "zalo": "Zalo", "webchat": "chat website", "website": "website"}
# Who hears about a category that has no lead.
FALLBACK_ROLES = ("manager", "receptionist")


def _performer_user(session: Session, employee_id: str | None) -> str | None:
    if not employee_id:
        return None
    employee = session.get(Employee, employee_id)
    return employee.user_id if employee else None


def _active_users(session: Session, organization_id: str, user_ids: set[str]) -> set[str]:
    if not user_ids:
        return set()
    return set(session.execute(select(Membership.user_id).where(
        Membership.organization_id == organization_id, Membership.user_id.in_(user_ids),
        Membership.status == "active")).scalars())


def leads_for(session: Session, organization_id: str, category: str, branch_id: str, *, fallback: bool = True) -> set[str]:
    """User ids who lead ``category`` in this branch; without any, the branch's managers and front desk."""
    leads = set(session.execute(select(CategoryLead.user_id).where(
        CategoryLead.organization_id == organization_id, CategoryLead.category == category,
        or_(CategoryLead.branch_id.is_(None), CategoryLead.branch_id == branch_id))).scalars())
    leads = _active_users(session, organization_id, leads)
    if leads or not fallback:
        return leads
    for roles in (FALLBACK_ROLES, ("owner",)):
        users = set(session.execute(select(Membership.user_id).where(
            Membership.organization_id == organization_id, Membership.status == "active",
            Membership.role.in_(roles),
            works_in(branch_id))).scalars())
        if users:
            return users
    return set()


def _describe(session: Session, booking: Booking) -> tuple[str, str, Service]:
    """('Chăm sóc da · 09:00 16/12', 'Khách Linh · qua App khách · Ghi chú: ...', service)"""
    service = session.get(Service, booking.service_id)
    branch = session.get(Branch, booking.branch_id)
    customer = session.get(Customer, booking.customer_id)
    local = booking.start_at.astimezone(timeutil.zone(branch.timezone))
    what = f"{service.name} · {local:%H:%M %d/%m}"
    parts = [f"Khách {customer.full_name}" if customer else None]
    if booking.channel in CHANNEL_LABELS:
        parts.append(f"đặt qua {CHANNEL_LABELS[booking.channel]}")
    if booking.note:
        parts.append(f"Ghi chú: {booking.note}")
    return what, " · ".join(p for p in parts if p), service


def _send(session: Session, booking: Booking, users: set[str | None], kind: str, title: str, body: str | None,
          skip: str | None) -> None:
    for user_id in users:
        if user_id and user_id != skip:
            session.add(StaffNotification(organization_id=booking.organization_id, user_id=user_id,
                                          booking_id=booking.id, kind=kind, title=title[:200], body=body))


def on_booking_event(session: Session, booking: Booking, ctx: TenantContext | None, event_type: str,
                     details: dict) -> None:
    if event_type not in ("created", "confirmed", "rescheduled", "cancelled"):
        return
    actor = ctx.user_id if ctx else None
    by_customer = actor is None  # customers' app or the AI chat (no staff member behind it)
    what, body, service = _describe(session, booking)
    performer = _performer_user(session, booking.employee_id)
    from spa.services import booking_team  # noqa: PLC0415

    helpers = {_performer_user(session, e) for e in booking_team.ids_of(session, booking)} - {performer}

    if event_type == "created" and booking.status == "held":
        return  # a short hold while the customer decides; told on confirmation
    if event_type in ("created", "confirmed"):
        if booking.needs_assignment:
            leads = leads_for(session, booking.organization_id, service.category, booking.branch_id)
            _send(session, booking, leads, "to_assign", f"Cần phân việc: {what}",
                  f"{body} · Hệ thống tạm xếp cho {_employee_name(session, booking.employee_id)}", actor)
            body = f"{body} · Tạm xếp, trưởng hạng mục có thể đổi người"
        _send(session, booking, {performer}, "new_booking", f"Lịch mới: {what}", body, actor)
        _send(session, booking, helpers, "new_booking", f"Bạn cùng làm: {what}", body, actor)
        return

    if event_type == "rescheduled":
        old, new = details.get("old", {}), details.get("new", {})
        booking.accepted_at = None
        assigned = details.get("reason") == "assigned"
        if old.get("employee_id") != new.get("employee_id"):
            before = _performer_user(session, old.get("employee_id"))
            _send(session, booking, {before}, "taken_away", f"Đã chuyển cho người khác: {what}",
                  f"{body} · Nay do {_employee_name(session, booking.employee_id)} làm", actor)
            _send(session, booking, {performer}, "assigned" if assigned else "new_booking",
                  ("Bạn được giao: " if assigned else "Lịch mới: ") + what, body, actor)
        else:
            _send(session, booking, {performer}, "changed", f"Lịch đổi giờ: {what}", body, actor)
        if old.get("start_at") != new.get("start_at"):
            _send(session, booking, helpers, "changed", f"Lịch đổi giờ: {what}", body, actor)
        if by_customer:
            leads = leads_for(session, booking.organization_id, service.category, booking.branch_id)
            if old.get("employee_id") != new.get("employee_id"):
                booking.needs_assignment = True  # the system picked someone new: the lead checks again
            _send(session, booking, leads, "to_assign" if booking.needs_assignment else "customer_change",
                  f"Khách đổi lịch trên app: {what}", body, actor)
        return

    if event_type == "cancelled":
        booking.needs_assignment = False
        reason = details.get("reason")
        text = f"{body} · Lý do: {reason}" if reason else body
        _send(session, booking, {performer} | helpers, "cancelled", f"Lịch đã hủy: {what}", text, actor)
        if by_customer:
            leads = leads_for(session, booking.organization_id, service.category, booking.branch_id)
            _send(session, booking, leads, "customer_change", f"Khách hủy lịch trên app: {what}", text, actor)


def _employee_name(session: Session, employee_id: str | None) -> str:
    employee = session.get(Employee, employee_id) if employee_id else None
    return employee.full_name if employee else "?"


def notify(session: Session, booking: Booking, user_ids: set[str | None], kind: str, title_prefix: str,
           skip: str | None = None) -> None:
    what, body, _ = _describe(session, booking)
    _send(session, booking, user_ids, kind, f"{title_prefix}{what}", body, skip)


def notify_helpers(session: Session, booking: Booking, employee_ids: list[str], skip: str | None) -> None:
    """Tell the people just added to a visit."""
    notify(session, booking, {_performer_user(session, e) for e in employee_ids}, "new_booking", "Bạn cùng làm: ", skip)


def role_users(session: Session, organization_id: str, roles: tuple[str, ...], branch_id: str | None = None) -> set[str]:
    """Active accounts with one of these roles, for all branches or this one."""
    query = select(Membership.user_id).where(Membership.organization_id == organization_id,
                                             Membership.status == "active", Membership.role.in_(roles))
    if branch_id:
        query = query.where(works_in(branch_id))
    return set(session.execute(query).scalars())


def send(session: Session, organization_id: str, user_ids: set[str | None], kind: str, title: str, body: str | None = None,
         *, link: str | None = None, skip: str | None = None) -> int:
    """A notification that is not about a booking (care tasks, approvals, content, security). ``link`` is the
    screen a click opens. The caller commits."""
    count = 0
    for user_id in user_ids:
        if user_id and user_id != skip:
            session.add(StaffNotification(organization_id=organization_id, user_id=user_id, kind=kind,
                                          title=title[:200], body=body, link=link))
            count += 1
    return count


# --------------------------------------------------------------------------- the bell


def _out(n: StaffNotification, days: dict[str, str]) -> dict:
    return {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "booking_id": n.booking_id,
            "booking_day": days.get(n.booking_id), "link": n.link, "created_at": n.created_at, "read_at": n.read_at}


def list_mine(session: Session, ctx: TenantContext, *, limit: int = 30) -> dict:
    query = select(StaffNotification).where(StaffNotification.organization_id == ctx.organization_id,
                                            StaffNotification.user_id == ctx.user_id)
    items = session.execute(query.order_by(StaffNotification.created_at.desc()).limit(limit)).scalars().all()
    unread = session.execute(select(StaffNotification.id).where(
        StaffNotification.organization_id == ctx.organization_id, StaffNotification.user_id == ctx.user_id,
        StaffNotification.read_at.is_(None))).scalars().all()
    # The booking's local day, so the bell opens it on the calendar.
    days: dict[str, str] = {}
    booking_ids = {n.booking_id for n in items if n.booking_id}
    if booking_ids:
        for booking_id, start_at, tz in session.execute(
                select(Booking.id, Booking.start_at, Branch.timezone).join(Branch, Branch.id == Booking.branch_id)
                .where(Booking.id.in_(booking_ids))):
            days[booking_id] = start_at.astimezone(timeutil.zone(tz)).date().isoformat()
    return {"unread": len(unread), "items": [_out(n, days) for n in items]}


def mark_read(session: Session, ctx: TenantContext, ids: list[str] | None) -> int:
    query = update(StaffNotification).where(
        StaffNotification.organization_id == ctx.organization_id, StaffNotification.user_id == ctx.user_id,
        StaffNotification.read_at.is_(None))
    if ids is not None:
        if not ids:
            return 0
        query = query.where(StaffNotification.id.in_(ids))
    count = session.execute(query.values(read_at=timeutil.now())).rowcount
    session.commit()
    return count


def prune(session: Session) -> None:
    cutoff = timeutil.now() - timedelta(days=RETENTION_DAYS)
    session.execute(delete(StaffNotification).where(StaffNotification.created_at < cutoff))
    session.commit()
