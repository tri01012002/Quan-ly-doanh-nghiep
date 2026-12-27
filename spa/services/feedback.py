"""Customer feedback after a visit.

A few hours after the last service of the day is marked done, the customer gets one Zalo ZNS message
with a link (``/f/<token>``): a page where they score each service and the person who did it, 1 to 5,
with an optional comment. One request per customer per visit day, so three services are one message.

Asking how a service went is customer care about something the customer bought, not advertising, so
it needs no marketing consent; customers marked "do not contact" get nothing. The message carries no
offer. After answering, everyone (not only happy customers) is offered the branch's Google review page:
showing it only to high scores ("review gating") breaks Google's rules.

Scores of 3 or less ask a manager to call the customer back, and stay on the list until someone
records that they did.
"""

from __future__ import annotations

import json
import secrets
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (
    Booking,
    BookingEvent,
    BookingRating,
    Branch,
    Customer,
    Employee,
    FeedbackRequest,
    Organization,
    OutboundMessage,
    Service,
    User,
)
from spa.services import customers, permissions
from spa.services.channels import account_config
from spa.services.reminders import _zns_account, zns_phone
from spa.tenancy import TenantContext, load_branch

LOW = 3  # this score or below: call the customer back
# Only visits finished recently: turning the feature on must not message last month's customers.
LOOKBACK = timedelta(hours=24)
REPORT_ROLES = ("owner", "manager", "marketing", "accountant")


def link(token: str) -> str:
    return f"{settings.PUBLIC_BASE_URL.rstrip('/')}/f/{token}"


# --------------------------------------------------------------------------- asking

def _completed_since(session: Session, since: datetime, until: datetime) -> list[tuple[Booking, datetime]]:
    rows = session.execute(
        select(Booking, BookingEvent.created_at)
        .join(BookingEvent, BookingEvent.booking_id == Booking.id)
        .where(Booking.status == "completed", BookingEvent.event_type == "completed",
               BookingEvent.created_at >= since, BookingEvent.created_at <= until)
    ).all()
    latest: dict[str, tuple[Booking, datetime]] = {}
    for booking, done_at in rows:  # a booking completed, reopened and completed again: the last time counts
        if booking.id not in latest or done_at > latest[booking.id][1]:
            latest[booking.id] = (booking, done_at)
    return list(latest.values())


def enqueue_requests(session: Session, now: datetime | None = None, organization_id: str | None = None) -> dict[str, int]:
    """Queue one feedback message per customer visit whose last service finished FEEDBACK_DELAY_HOURS ago."""
    from spa.services import automation  # noqa: PLC0415

    now = now or timeutil.now()
    delay = timedelta(hours=settings.FEEDBACK_DELAY_HOURS)
    counts = {"queued": 0, "skipped": 0}
    # Group by visit: customer, branch, local day. Wait until the whole visit is done.
    visits: dict[tuple[str, str, date], list[tuple[Booking, datetime]]] = defaultdict(list)
    zones: dict[str, str] = {}
    for booking, done_at in _completed_since(session, now - delay - LOOKBACK, now):
        if organization_id not in (None, booking.organization_id) or \
                not automation.enabled(session, booking.organization_id, "feedback"):
            continue
        if booking.branch_id not in zones:
            zones[booking.branch_id] = session.get(Branch, booking.branch_id).timezone
        day = booking.start_at.astimezone(timeutil.zone(zones[booking.branch_id])).date()
        visits[(booking.customer_id, booking.branch_id, day)].append((booking, done_at))

    for (customer_id, branch_id, day), items in visits.items():
        if max(done for _, done in items) > now - delay:
            continue
        if session.execute(select(FeedbackRequest.id).where(
                FeedbackRequest.customer_id == customer_id, FeedbackRequest.branch_id == branch_id,
                FeedbackRequest.visit_day == day)).first():
            continue
        # More services still to come that day (booked or under way): ask once the whole visit is done.
        bounds = timeutil.range_bounds(day, day, zones[branch_id])
        if session.execute(select(Booking.id).where(
                Booking.customer_id == customer_id, Booking.branch_id == branch_id,
                Booking.status.in_(("confirmed", "checked_in")), Booking.start_at >= bounds[0],
                Booking.start_at < bounds[1])).first():
            continue
        bookings_ = sorted((b for b, _ in items), key=lambda b: b.start_at)
        customer = session.get(Customer, customer_id)
        branch = session.get(Branch, branch_id)
        account = _zns_account(session, customer.organization_id, branch_id)
        template = (account_config(account).get("templates", {}).get("feedback") if account else None) or {}
        skip = None
        if customer.do_not_contact:
            skip = "do_not_contact"
        elif not settings.PUBLIC_BASE_URL.startswith("https://"):
            skip = "public_url_not_set"
        elif account is None or not template.get("template_id"):
            skip = "zns_not_configured"
        request = FeedbackRequest(
            organization_id=customer.organization_id, branch_id=branch_id, customer_id=customer_id, visit_day=day,
            token=secrets.token_urlsafe(24), skip_reason=skip,
            expires_at=now + timedelta(days=settings.FEEDBACK_VALID_DAYS),
        )
        session.add(request)
        session.flush()
        for b in bookings_:
            session.add(BookingRating(organization_id=b.organization_id, request_id=request.id, booking_id=b.id,
                                      branch_id=branch_id, employee_id=b.employee_id, service_id=b.service_id))
        if skip is None:
            services = [session.get(Service, b.service_id).name for b in bookings_]
            people = list(dict.fromkeys(session.get(Employee, b.employee_id).full_name for b in bookings_))
            fields = {
                "customer_name": customer.full_name, "service_name": ", ".join(services),
                "employee_name": ", ".join(people), "visit_date": day.strftime("%d/%m/%Y"),
                "branch_name": branch.name, "feedback_link": link(request.token), "feedback_token": request.token,
            }
            payload = {"template_id": str(template["template_id"]),
                       "template_data": {param: fields.get(source, "") for param, source in
                                         (template.get("params") or {}).items()}}
            session.add(OutboundMessage(
                organization_id=customer.organization_id, channel_account_id=account.id, channel="zns",
                recipient=zns_phone(customer.phone), kind="feedback", payload_json=json.dumps(payload, ensure_ascii=False),
                booking_id=bookings_[-1].id, idempotency_key=f"feedback:{request.id}", next_attempt_at=now,
            ))
        session.commit()
        counts["skipped" if skip else "queued"] += 1
    return counts


# --------------------------------------------------------------------------- the customer's page

def _by_token(session: Session, token: str) -> FeedbackRequest:
    request = session.execute(select(FeedbackRequest).where(FeedbackRequest.token == token)).scalar_one_or_none()
    if request is None:
        raise NotFound("This feedback link does not exist", code="feedback_not_found")
    return request


def public_view(session: Session, token: str) -> dict:
    """What the customer's page shows. No phone number, no prices."""
    request = _by_token(session, token)
    now = timeutil.now()
    if request.opened_at is None:
        request.opened_at = now
        session.commit()
    branch = session.get(Branch, request.branch_id)
    org = session.get(Organization, request.organization_id)
    customer = session.get(Customer, request.customer_id)
    items = session.execute(select(BookingRating).where(BookingRating.request_id == request.id)).scalars().all()
    answered = request.submitted_at is not None
    return {
        "spa": org.name,
        "branch": branch.name,
        "customer_first_name": customer.full_name.split()[-1] if customer.full_name else "",
        "visit_day": request.visit_day,
        "expired": request.expires_at <= now and not answered,
        "answered": answered,
        "items": [{
            "id": r.id,
            "service": session.get(Service, r.service_id).name,
            "employee": session.get(Employee, r.employee_id).full_name,
            "rating": r.rating,
            "comment": r.comment,
        } for r in items],
        # Offered to everyone once they have answered, whatever the score (no review gating).
        "google_review_url": branch.google_review_url if answered else None,
    }


def submit(session: Session, token: str, ratings: list[dict]) -> dict:
    request = _by_token(session, token)
    now = timeutil.now()
    if request.submitted_at is not None:
        raise Conflict("This visit has already been rated, thank you", code="feedback_already_answered")
    if request.expires_at <= now:
        raise Conflict("This feedback link has expired", code="feedback_expired")
    items = {r.id: r for r in session.execute(
        select(BookingRating).where(BookingRating.request_id == request.id)).scalars()}
    given = {r["id"]: r for r in ratings}
    if not given or not set(given) <= set(items):
        raise InvalidRequest("Rate the services of this visit", code="feedback_items")
    for rating_id, answer in given.items():
        item = items[rating_id]
        item.rating = int(answer["rating"])
        item.comment = (answer.get("comment") or "").strip()[:1000] or None
        item.rated_at = now
        item.needs_follow_up = item.rating <= LOW
    request.submitted_at = now
    session.commit()
    return public_view(session, token)


# --------------------------------------------------------------------------- managers

def summary(session: Session, ctx: TenantContext, *, branch_id: str, start_day: date, end_day: date) -> dict:
    """Scores for visits in the period, per employee, plus the low scores waiting for a call back
    (those regardless of the period, until someone calls)."""
    ctx = permissions.require(session, ctx, "feedback.view")
    load_branch(session, ctx, branch_id)
    requests = session.execute(select(FeedbackRequest).where(
        FeedbackRequest.branch_id == branch_id, FeedbackRequest.visit_day >= start_day,
        FeedbackRequest.visit_day <= end_day)).scalars().all()
    sent = [r for r in requests if r.skip_reason is None]
    skipped: dict[str, int] = defaultdict(int)
    for r in requests:
        if r.skip_reason:
            skipped[r.skip_reason] += 1
    ids = [r.id for r in requests]
    rated = session.execute(select(BookingRating).where(
        BookingRating.request_id.in_(ids), BookingRating.rating.is_not(None))).scalars().all() if ids else []

    distribution = {str(n): 0 for n in range(1, 6)}
    per_employee: dict[str, list[int]] = defaultdict(list)
    for r in rated:
        distribution[str(r.rating)] += 1
        per_employee[r.employee_id].append(r.rating)
    employees = []
    for employee_id, scores in per_employee.items():
        e = session.get(Employee, employee_id)
        employees.append({"employee_id": employee_id, "full_name": e.full_name if e else "?",
                          "department": e.department if e else None, "ratings": len(scores),
                          "average": round(sum(scores) / len(scores), 2), "low": sum(1 for s in scores if s <= LOW)})
    employees.sort(key=lambda r: (-r["average"], -r["ratings"]))

    comments = sorted((r for r in rated if r.comment), key=lambda r: r.rated_at, reverse=True)[:20]
    waiting = session.execute(select(BookingRating).where(
        BookingRating.branch_id == branch_id, BookingRating.needs_follow_up.is_(True),
        BookingRating.followed_up_at.is_(None)).order_by(BookingRating.rated_at)).scalars().all()
    scores = [r.rating for r in rated]
    return {
        "branch_id": branch_id, "start_day": start_day, "end_day": end_day,
        "visits": len(requests), "sent": len(sent), "skipped": dict(skipped),
        "answered": sum(1 for r in sent if r.submitted_at), "ratings": len(scores),
        "response_rate_pct": round(100 * sum(1 for r in sent if r.submitted_at) / len(sent), 1) if sent else None,
        "average": round(sum(scores) / len(scores), 2) if scores else None,
        "distribution": distribution,
        "employees": employees,
        "comments": [rating_out(session, ctx, r) for r in comments],
        "follow_up": [rating_out(session, ctx, r) for r in waiting],
    }


def rating_out(session: Session, ctx: TenantContext, r: BookingRating) -> dict:
    request = session.get(FeedbackRequest, r.request_id)
    customer = session.get(Customer, request.customer_id)
    by = session.get(User, r.followed_up_by_user_id) if r.followed_up_by_user_id else None
    return {
        "id": r.id, "booking_id": r.booking_id, "customer_id": request.customer_id, "visit_day": request.visit_day, "rating": r.rating,
        "comment": r.comment, "rated_at": r.rated_at,
        "customer_name": customers.names(session, ctx, [customer.id])[customer.id],
        # Managers call unhappy customers back; marketing and accounting see scores, not phone numbers.
        "customer_phone": customer.phone if permissions.has(session, ctx, "feedback.handle") else None,
        "employee_name": session.get(Employee, r.employee_id).full_name,
        "service_name": session.get(Service, r.service_id).name,
        "needs_follow_up": r.needs_follow_up, "followed_up_at": r.followed_up_at,
        "followed_up_by": by.full_name if by else None, "follow_up_note": r.follow_up_note,
    }


def record_follow_up(session: Session, ctx: TenantContext, rating_id: str, note: str | None) -> dict:
    ctx = permissions.require(session, ctx, "feedback.handle")
    r = session.get(BookingRating, rating_id)
    if r is None or r.organization_id != ctx.organization_id:
        raise NotFound("Rating not found")
    ctx.check_branch(r.branch_id)
    if not r.needs_follow_up:
        raise Conflict("This score does not need a call back", code="no_follow_up_needed")
    if r.followed_up_at is not None:
        raise Conflict("Someone already called this customer back", code="already_followed_up")
    r.followed_up_at = timeutil.now()
    r.followed_up_by_user_id = ctx.user_id
    r.follow_up_note = (note or "").strip() or None
    session.commit()
    return rating_out(session, ctx, r)


def employee_scores(session: Session, branch_id: str, start: datetime, end: datetime) -> dict[str, tuple[int, float]]:
    """employee_id -> (number of ratings, average) for ratings given in [start, end)."""
    scores: dict[str, list[int]] = defaultdict(list)
    for employee_id, rating in session.execute(select(BookingRating.employee_id, BookingRating.rating).where(
            BookingRating.branch_id == branch_id, BookingRating.rating.is_not(None),
            BookingRating.rated_at >= start, BookingRating.rated_at < end)).all():
        scores[employee_id].append(rating)
    return {k: (len(v), round(sum(v) / len(v), 2)) for k, v in scores.items()}
