"""Where staff work: their own branch, and the others they take turns at.

The own branch (``employees.branch_id``) keeps the file: payroll, timesheet, leave, who manages them. At the others
(``employee_branches``) they can be put on a shift and booked. A shift belongs to one branch, so on a given hour a person
can only be booked where that shift is.
"""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict
from spa.models import Branch, Employee, EmployeeBranch, Shift
from spa.services import audit
from spa.tenancy import TenantContext, load_branch


def works_at(branch_id: str):
    """Condition on ``Employee``: this is their own branch or one of the others."""
    return or_(Employee.branch_id == branch_id,
               Employee.id.in_(select(EmployeeBranch.employee_id).where(EmployeeBranch.branch_id == branch_id)))


def others(session: Session, employee_ids: list[str]) -> dict[str, list[str]]:
    """employee id -> the branches beside their own."""
    out: dict[str, list[str]] = defaultdict(list)
    for employee_id, branch_id in session.execute(
            select(EmployeeBranch.employee_id, EmployeeBranch.branch_id).join(Branch, Branch.id == EmployeeBranch.branch_id)
            .where(EmployeeBranch.employee_id.in_(employee_ids)).order_by(Branch.name)):
        out[employee_id].append(branch_id)
    return out


def all_of(session: Session, employee: Employee) -> list[str]:
    return [employee.branch_id, *others(session, [employee.id]).get(employee.id, [])]


def set_others(session: Session, ctx: TenantContext, employee: Employee, branch_ids: list[str]) -> None:
    """Replace the branches beside the own one. The caller has checked the permission and commits."""
    before = set(others(session, [employee.id]).get(employee.id, []))
    after = set(branch_ids) - {employee.branch_id}
    for branch_id in before ^ after:
        load_branch(session, ctx, branch_id)
    gone = before - after - {employee.branch_id}
    if gone and session.execute(select(Shift.id).where(
            Shift.employee_id == employee.id, Shift.branch_id.in_(gone), Shift.status == "planned",
            Shift.end_at > timeutil.now()).limit(1)).first():
        raise Conflict("This person still has shifts to come at that branch; cancel them first", code="branch_has_shifts")
    names = dict(session.execute(select(Branch.id, Branch.name).where(Branch.id.in_(before | after))).all())
    audit.note(session, ctx.organization_id, entity_type="employee", entity_id=employee.id, label=employee.full_name,
               branch_id=employee.branch_id,
               changes={"other_branches": [sorted(names[b] for b in before), sorted(names[b] for b in after)]})
    session.execute(delete(EmployeeBranch).where(EmployeeBranch.employee_id == employee.id))
    session.add_all(EmployeeBranch(employee_id=employee.id, branch_id=b) for b in sorted(after))
    session.flush()
