"""Demo leave requests: one approved in the past, one approved ahead, two waiting for a decision.

    python scripts/seed_leave.py      # adds to an existing demo database (seed_demo.py calls it too)

Skipped if the spa already has leave requests. Requests go through the real service, so approval
cancels shifts on those days exactly as in the app.
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa.db import SessionLocal  # noqa: E402
from spa.models import Branch, Employee, LeaveRequest, Membership  # noqa: E402
from spa.services import leave  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402


def add_leave_demo(session, owner, today: date) -> bool:
    if session.execute(select(LeaveRequest.id).where(LeaveRequest.organization_id == owner.organization_id)).first():
        return False
    branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)
                             .order_by(Branch.created_at)).scalars().first()
    staff = {e.full_name: e for e in session.execute(
        select(Employee).where(Employee.organization_id == owner.organization_id, Employee.branch_id == branch.id)
    ).scalars()}
    # Seniority shows in the allowance: 7 full years -> 12 + 1 days.
    if "BS. Minh" in staff and staff["BS. Minh"].hired_on is None:
        staff["BS. Minh"].hired_on = date(today.year - 7, 3, 1)
        session.commit()

    def ask(name, kind, first, last, reason, approve=False):
        if name not in staff:
            return
        request = leave.create_request(session, owner, employee_id=staff[name].id, leave_type=kind,
                                       start_day=first, end_day=last, reason=reason)
        if approve:
            leave.approve(session, owner, request.id)

    ask("Hoa", "annual", today - timedelta(days=20), today - timedelta(days=19), "Về quê", approve=True)
    ask("Tuấn", "personal", today + timedelta(days=20), today + timedelta(days=22), "Đám cưới", approve=True)
    ask("Mai", "annual", today + timedelta(days=9), today + timedelta(days=10), "Đám giỗ ở quê")
    ask("Thảo", "unpaid", today + timedelta(days=5), today + timedelta(days=5), "Việc gia đình")
    return True


def main() -> None:
    session = SessionLocal()
    owner_membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if owner_membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, owner_membership.user_id, owner_membership.organization_id)
    added = add_leave_demo(session, owner, date.today())
    print("Demo leave requests added." if added else "Leave requests already exist; skipped.")


if __name__ == "__main__":
    main()
