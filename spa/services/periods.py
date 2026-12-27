"""Closed accounting periods (TC-002-31).

The owner closes the books through a day ("khóa sổ đến hết 30/11"). From then on nothing dated on or before
that day can be entered, changed, cancelled or reversed, by anyone, the owner included: receipts, payment
vouchers, goods receipts, the price charged for a visit, a plan line marked done. Corrections go through the
approved paths, which are dated today: a refund request approved by a manager, an invoice adjustment, a stock
count difference. Reopening needs the owner and a reason; every close and reopen is kept.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import Branch, Organization, PeriodLockEvent, User
from spa.tenancy import TenantContext


def locked_through(session: Session, organization_id: str) -> date | None:
    org = session.get(Organization, organization_id)
    return org.books_locked_through if org else None


def day_of(moment: datetime | date, timezone: str) -> date:
    if isinstance(moment, datetime):
        return moment.astimezone(timeutil.zone(timezone)).date()
    return moment


def ensure_open(session: Session, organization_id: str, moment: datetime | date | None, timezone: str = "Asia/Ho_Chi_Minh",
                what: str = "transaction") -> None:
    """Refuse a change to anything dated in a closed period."""
    if moment is None:
        return
    through = locked_through(session, organization_id)
    if through is None:
        return
    day = day_of(moment, timezone)
    if day <= through:
        raise Conflict("The books are closed for this date: correct it with an approved adjustment dated today",
                       code="period_locked", details={"locked_through": through.isoformat(), "day": day.isoformat(),
                                                      "what": what})


def ensure_open_at(session: Session, branch_id: str, moment: datetime | date | None, what: str) -> None:
    """Same, with the day taken in that branch's time zone."""
    branch = session.get(Branch, branch_id)
    ensure_open(session, branch.organization_id, moment, branch.timezone, what)


def set_lock(session: Session, ctx: TenantContext, locked_through_day: date | None, reason: str | None) -> dict:
    """Close the books up to a day, or reopen (with a reason). Permission "books.lock" (Excel: the chief
    accountant and the owner by default)."""
    from spa.services import permissions  # noqa: PLC0415

    permissions.require(session, ctx, "books.lock", "books.unlock")
    if ctx.branch_ids is not None:  # one set of books for every branch
        raise Forbidden("The books are the whole company's", code="branch_forbidden")
    org = session.get(Organization, ctx.organization_id)
    before = org.books_locked_through
    reason = (reason or "").strip()[:500] or None
    today = timeutil.local_today("Asia/Ho_Chi_Minh")
    if locked_through_day is not None and locked_through_day >= today:
        raise InvalidRequest("Close the books up to yesterday at the latest", code="period_lock_future")
    if locked_through_day == before:
        return status(session, ctx)
    reopening = before is not None and (locked_through_day is None or locked_through_day < before)
    permissions.require(session, ctx, "books.unlock" if reopening else "books.lock")
    if reopening and (reason is None or len(reason) < 5):
        raise InvalidRequest("Say why the closed period is reopened", code="period_unlock_reason_required")
    org.books_locked_through = locked_through_day
    session.add(PeriodLockEvent(organization_id=ctx.organization_id, action="unlock" if reopening else "lock",
                                locked_through_before=before, locked_through_after=locked_through_day,
                                reason=reason, user_id=ctx.user_id))
    session.commit()
    return status(session, ctx)


def status(session: Session, ctx: TenantContext) -> dict:
    from spa.services import permissions  # noqa: PLC0415

    ctx = permissions.require(session, ctx, "books.view")
    rows = list(session.execute(select(PeriodLockEvent).where(PeriodLockEvent.organization_id == ctx.organization_id)
                                .order_by(PeriodLockEvent.created_at.desc()).limit(50)).scalars())
    names = dict(session.execute(select(User.id, User.full_name).where(
        User.id.in_({r.user_id for r in rows if r.user_id}))).all()) if rows else {}
    return {
        "locked_through": locked_through(session, ctx.organization_id),
        "can_edit": ctx.branch_ids is None and permissions.has(session, ctx, "books.lock"),
        "events": [{"id": r.id, "action": r.action, "before": r.locked_through_before, "after": r.locked_through_after,
                    "reason": r.reason, "user": names.get(r.user_id), "at": r.created_at} for r in rows],
    }
