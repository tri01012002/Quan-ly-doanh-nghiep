"""Who may add staff and give them logins (test sheet TC-002-03).

The owner always. A manager only when the owner grants "staff.manage" (Cấu hình > Phân quyền), and then only for
the roles below: never another manager, an accountant or the owner, so nobody can raise their own rights by
making an account. Branch limits apply on top (checked where the branch is known).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from spa.errors import Forbidden
from spa.services import permissions
from spa.tenancy import TenantContext

SUBORDINATE_ROLES = ("receptionist", "telesale", "technician", "doctor", "marketing", "assistant", "cashier")


def allowed(session: Session, ctx: TenantContext) -> bool:
    return ctx.role == "owner" or (ctx.role == "manager" and permissions.has(session, ctx, "staff.manage"))


def require(session: Session, ctx: TenantContext, role: str | None = None) -> None:
    if ctx.role == "owner":
        return
    if not allowed(session, ctx):
        ctx.require_settings_editor()
    if role is not None and role not in SUBORDINATE_ROLES:
        raise Forbidden("You can only manage accounts below yours", code="role_above_yours")
