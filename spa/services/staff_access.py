"""Who may add staff and give them logins (test sheet TC-002-03).

The owner always. Anyone else needs the permission for the action ("staff.*", "accounts.*" in Cấu hình > Phân quyền), a
data scope that covers the person, and then only for people below them: never another manager, an accountant or the
owner, nor themselves, so nobody can raise their own rights by making or changing an account.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa.errors import Forbidden
from spa.models import Employee, Membership
from spa.services import permissions
from spa.tenancy import TenantContext

SUBORDINATE_ROLES = ("receptionist", "telesale", "technician", "doctor", "marketing", "assistant", "cashier")
SUBORDINATE_DEPARTMENTS = ("reception", "telesale", "technician", "doctor", "marketing", "assistant")


def require(session: Session, ctx: TenantContext, *keys: str, role: str | None = None) -> TenantContext:
    """One of these permissions, and ``role`` (of the account) below the asker's own."""
    ctx = permissions.require(session, ctx, *keys)
    if ctx.role != "owner" and role is not None and role not in SUBORDINATE_ROLES:
        raise Forbidden("You can only manage accounts below yours", code="role_above_yours")
    return ctx


def check_department(ctx: TenantContext, department: str | None) -> None:
    if ctx.role != "owner" and department not in SUBORDINATE_DEPARTMENTS:
        raise Forbidden("You can only manage staff below you", code="role_above_yours")


def check_person(session: Session, ctx: TenantContext, employee: Employee) -> None:
    """The person is below the asker and inside their data scope; nobody edits their own staff record."""
    if ctx.role == "owner":
        return
    if employee.id == ctx.employee_id:
        raise Forbidden("Nobody changes their own staff record", code="own_record")
    if not permissions.people(session, ctx, "staff", "edit").covers(employee.id, employee.branch_id):
        raise Forbidden("This person is outside your data scope", code="branch_forbidden")
    check_department(ctx, employee.department)
    if employee.user_id is not None:
        role = session.execute(select(Membership.role).where(
            Membership.organization_id == ctx.organization_id, Membership.user_id == employee.user_id)).scalar()
        if role is not None and role not in SUBORDINATE_ROLES:
            raise Forbidden("You can only manage staff below you", code="role_above_yours")
