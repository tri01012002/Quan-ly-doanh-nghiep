"""KPI targets per month (contract 2.9): proposed by a manager, valid once the owner approves, compared with the
dashboard's own figures. A changed target is a new row; the approved one stays until the new one is approved."""

from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Branch, Employee, KpiTarget, User
from spa.models.hr import DEPARTMENT_LABELS, DEPARTMENTS
from spa.services import dashboard, notifications, permissions
from spa.tenancy import TenantContext, load_branch

_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _month(month: str) -> tuple[date, date]:
    if not _MONTH.match(month or ""):
        raise InvalidRequest("Month is YYYY-MM", code="invalid_month")
    first = date(int(month[:4]), int(month[5:]), 1)
    return first, (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)


def _key(t: KpiTarget) -> tuple:
    return t.metric, t.branch_id, t.department, t.employee_id


def propose(session: Session, ctx: TenantContext, *, month: str, metric: str, target_value: int, branch_id: str | None = None,
            department: str | None = None, employee_id: str | None = None, note: str | None = None) -> KpiTarget:
    ctx = permissions.require(session, ctx, "kpi.propose")
    _month(month)
    if metric not in dashboard.TARGET_METRICS:
        raise InvalidRequest("No target can be set for this metric", code="unknown_metric")
    unit = dashboard.METRICS[metric][1]
    if target_value < 0 or (unit == "pct" and target_value > 100):
        raise InvalidRequest("The target is out of range", code="invalid_target")
    if metric in dashboard.WHOLE_BRANCH_ONLY and (department or employee_id):
        raise InvalidRequest("This metric is only for a branch or the whole system", code="target_scope")
    if department and employee_id:
        raise InvalidRequest("Pick a department or a person", code="target_scope")
    if department and department not in DEPARTMENTS:
        raise InvalidRequest("Unknown department", code="invalid_department")
    branch_id = branch_id or ctx.branch_id  # their only branch, if it is one
    if branch_id:
        load_branch(session, ctx, branch_id)
    if employee_id:
        employee = session.get(Employee, employee_id)
        if employee is None or employee.organization_id != ctx.organization_id:
            raise NotFound("Employee not found")
        ctx.check_branch(employee.branch_id)
    row = KpiTarget(organization_id=ctx.organization_id, month=month, metric=metric, target_value=target_value,
                    branch_id=branch_id, department=department, employee_id=employee_id,
                    note=(note or "").strip()[:500] or None, created_by_user_id=ctx.user_id, status="pending")
    if ctx.role == "owner":  # the owner's own target needs nobody else's approval
        row.status, row.decided_by_user_id, row.decided_at = "approved", ctx.user_id, timeutil.now()
    session.add(row)
    session.flush()
    if row.status == "pending":
        notifications.send(session, ctx.organization_id, notifications.role_users(session, ctx.organization_id, ("owner",)),
                           "approval", f"Chỉ tiêu KPI tháng {month[5:]}/{month[:4]} chờ duyệt",
                           dashboard.METRICS[metric][0], link="dashboard?view=kpi", skip=ctx.user_id)
    session.commit()
    return row


def _load(session: Session, ctx: TenantContext, target_id: str) -> KpiTarget:
    row = session.get(KpiTarget, target_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Target not found", code="target_not_found")
    if row.branch_id:
        ctx.check_branch(row.branch_id)
    return row


def decide(session: Session, ctx: TenantContext, target_id: str, *, approve: bool, note: str | None = None) -> KpiTarget:
    ctx = permissions.require(session, ctx, "kpi.approve" if approve else "kpi.reject")
    row = _load(session, ctx, target_id)
    if row.status != "pending":
        raise Conflict("Already decided", code="target_decided")
    note = (note or "").strip()[:500] or None
    if not approve and not note:
        raise InvalidRequest("Say why it is refused", code="decision_note_required")
    row.status = "approved" if approve else "rejected"
    row.decided_by_user_id, row.decided_at, row.decision_note = ctx.user_id, timeutil.now(), note
    notifications.send(session, ctx.organization_id, {row.created_by_user_id}, "approval",
                       f"Chỉ tiêu KPI {dashboard.METRICS[row.metric][0]} {'đã duyệt' if approve else 'không được duyệt'}", note,
                       link="dashboard?view=kpi", skip=ctx.user_id)
    session.commit()
    return row


def withdraw(session: Session, ctx: TenantContext, target_id: str) -> None:
    """The person who proposed it, or the owner, takes back a target nobody decided on yet."""
    row = _load(session, ctx, target_id)
    if row.status != "pending":
        raise Conflict("Already decided", code="target_decided")
    if row.created_by_user_id != ctx.user_id:
        ctx = permissions.require(session, ctx, "kpi.withdraw")
    session.delete(row)
    session.commit()


def progress(session: Session, ctx: TenantContext, month: str) -> dict:
    """The month's targets with the result so far. Of several approved targets for the same thing the latest counts."""
    ctx = permissions.require(session, ctx, "kpi.view")
    first, last = _month(month)
    rows = list(session.execute(select(KpiTarget).where(KpiTarget.organization_id == ctx.organization_id,
                                                        KpiTarget.month == month).order_by(KpiTarget.created_at)).scalars())
    rows = [r for r in rows if ctx.sees_branch(r.branch_id)]
    current = {_key(r): r.id for r in rows if r.status == "approved"}
    branches = dict(session.execute(select(Branch.id, Branch.name).where(
        Branch.organization_id == ctx.organization_id)).all())
    people = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.id.in_({r.employee_id for r in rows if r.employee_id}))).all()) if rows else {}
    users = dict(session.execute(select(User.id, User.full_name).where(User.id.in_(
        {u for r in rows for u in (r.created_by_user_id, r.decided_by_user_id) if u}))).all()) if rows else {}
    boards: dict[tuple, dashboard.Board] = {}

    def actual(r: KpiTarget):
        key = (r.branch_id, r.department, r.employee_id)
        if key not in boards:
            boards[key] = dashboard.Board(session, ctx, dashboard.scope(
                session, ctx, start_day=first, end_day=last, branch_id=r.branch_id, department=r.department,
                employee_id=r.employee_id))
        return boards[key].value(r.metric)

    out = []
    for r in rows:
        in_force = current.get(_key(r)) == r.id
        value = actual(r) if in_force else None
        out.append({
            "id": r.id, "metric": r.metric, "label": dashboard.METRICS[r.metric][0], "unit": dashboard.METRICS[r.metric][1],
            "branch_id": r.branch_id, "department": r.department, "employee_id": r.employee_id,
            "scope": " · ".join(x for x in (branches.get(r.branch_id) or "Toàn hệ thống",
                                            DEPARTMENT_LABELS.get(r.department), people.get(r.employee_id)) if x),
            "target_value": r.target_value, "actual": value,
            "achieved_pct": dashboard.pct(value, r.target_value) if value is not None else None,
            "status": r.status, "in_force": in_force, "note": r.note, "decision_note": r.decision_note,
            "created_by": users.get(r.created_by_user_id), "created_at": r.created_at,
            "decided_by": users.get(r.decided_by_user_id), "decided_at": r.decided_at,
            "own": r.created_by_user_id == ctx.user_id,
        })
    order = {"pending": 0, "approved": 1, "rejected": 3}
    out.sort(key=lambda r: (order[r["status"]] if r["in_force"] or r["status"] != "approved" else 2, r["label"], r["scope"]))
    return {"month": month, "month_over": timeutil.local_today("Asia/Ho_Chi_Minh") > last, "targets": out,
            "can_propose": permissions.has(session, ctx, "kpi.propose"), "can_decide": permissions.has(session, ctx, "kpi.approve")}
