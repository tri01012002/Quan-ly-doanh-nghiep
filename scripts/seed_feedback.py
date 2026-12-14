"""Demo customer feedback: scores for the visits completed in the last two weeks, one of them low.

    python scripts/seed_feedback.py      # adds to an existing demo database (seed_demo.py calls it too)

The demo has no ZNS connection, so the requests are written as if the messages had gone out and the
customers had answered; the scoring, summary and call-back list are the real code. Skipped if the
spa already has feedback.
"""

from __future__ import annotations

import secrets
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import Booking, BookingRating, Branch, FeedbackRequest, Membership  # noqa: E402
from spa.services import feedback  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

COMMENTS = {5: ["Bạn KTV rất nhẹ tay, sẽ quay lại", "Phòng sạch, thơm"], 4: ["Ổn, hơi lạnh phòng"],
            2: ["Chờ gần 20 phút mới được làm, hơi đau"]}


def add_feedback_demo(session, owner, today: date) -> bool:
    if session.execute(select(FeedbackRequest.id).where(FeedbackRequest.organization_id == owner.organization_id)).first():
        return False
    branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)
                             .order_by(Branch.created_at)).scalars().first()
    if not branch.google_review_url:
        branch.google_review_url = "https://g.page/r/demo-spa/review"
    tz = timeutil.zone(branch.timezone)
    start, end = timeutil.range_bounds(today - timedelta(days=14), today, branch.timezone)
    done = session.execute(select(Booking).where(Booking.branch_id == branch.id, Booking.status == "completed",
                                                 Booking.start_at >= start, Booking.start_at < end)
                           .order_by(Booking.start_at)).scalars().all()
    visits = defaultdict(list)
    for b in done:
        visits[(b.customer_id, b.start_at.astimezone(tz).date())].append(b)
    low_given = False
    for n, ((customer_id, day), items) in enumerate(sorted(visits.items(), key=lambda kv: kv[0][1])):
        sent_at = max(b.end_at for b in items) + timedelta(hours=2)
        request = FeedbackRequest(organization_id=branch.organization_id, branch_id=branch.id, customer_id=customer_id,
                                  visit_day=day, token=secrets.token_urlsafe(24), created_at=sent_at,
                                  expires_at=sent_at + timedelta(days=14))
        session.add(request)
        session.flush()
        answered = n % 4 != 3  # about three in four answer
        for b in items:
            score = None
            if answered:
                score = 2 if (not low_given and n >= 1) else (5 if n % 3 else 4)  # one unhappy customer
                low_given = low_given or score == 2
            session.add(BookingRating(
                organization_id=branch.organization_id, request_id=request.id, booking_id=b.id, branch_id=branch.id,
                employee_id=b.employee_id, service_id=b.service_id, rating=score,
                comment=(COMMENTS.get(score) or [None])[n % len(COMMENTS.get(score) or [None])] if score and (score <= 2 or n % 2 == 0) else None,
                rated_at=sent_at + timedelta(minutes=40) if score else None,
                needs_follow_up=bool(score and score <= feedback.LOW),
            ))
        if answered:
            request.opened_at = sent_at + timedelta(minutes=35)
            request.submitted_at = sent_at + timedelta(minutes=40)
    session.commit()
    return True


def main() -> None:
    session = SessionLocal()
    owner_membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if owner_membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, owner_membership.user_id, owner_membership.organization_id)
    added = add_feedback_demo(session, owner, date.today())
    print("Demo feedback added." if added else "Feedback already exists; skipped.")


if __name__ == "__main__":
    main()
