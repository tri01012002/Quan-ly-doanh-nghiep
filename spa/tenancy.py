"""Server-verified tenant context: which organization, role and branch a request acts in."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa.errors import Forbidden, NotFound, Unauthorized
from spa.models import Branch, Employee, Membership, Organization, User

MANAGERS = ("owner", "manager")
FRONT_DESK = ("owner", "manager", "receptionist", "telesale")
EVERYONE = ("owner", "manager", "receptionist", "telesale", "technician", "doctor", "marketing", "accountant",
            "assistant", "cashier", "chief_accountant")
# Who may change anything under Cấu hình (prices, services, rooms, staff, shifts, accounts, channels,
# call centre, AI knowledge, commission rates, daily report settings). Managers can still view it.
SETTINGS_EDITORS = ("owner",)


@dataclass(frozen=True)
class TenantContext:
    user_id: str
    organization_id: str
    role: str
    # Set when the membership is limited to one branch.
    branch_id: str | None = None
    # The employee record linked to this user, if any.
    employee_id: str | None = None

    def has_role(self, *roles: str) -> bool:
        """The chief accountant may do whatever an accountant may (Excel nghiệp vụ kế toán: Phân quyền)."""
        return self.role in roles or (self.role == "chief_accountant" and "accountant" in roles)

    @property
    def is_manager(self) -> bool:
        return self.role in MANAGERS

    def require(self, *roles: str) -> None:
        if not self.has_role(*roles):
            raise Forbidden("Your role is not allowed to do this", code="role_forbidden")

    def require_settings_editor(self) -> None:
        if self.role not in SETTINGS_EDITORS:
            raise Forbidden("Only the spa owner can change settings", code="settings_owner_only")

    def check_branch(self, branch_id: str) -> None:
        if self.branch_id is not None and self.branch_id != branch_id:
            raise Forbidden("Your account is limited to another branch", code="branch_forbidden")


def resolve_context(session: Session, user_id: str, organization_id: str | None) -> TenantContext:
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise Unauthorized("User not found or inactive")
    query = (
        select(Membership)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(
            Membership.user_id == user_id,
            Membership.status == "active",
            Organization.status == "active",
        )
    )
    if organization_id:
        query = query.where(Membership.organization_id == organization_id)
    memberships = session.execute(query).scalars().all()
    if not memberships:
        raise Forbidden("No active membership in this organization", code="membership_missing")
    if len(memberships) > 1:
        raise Forbidden(
            "You belong to several organizations; send the X-Organization-Id header",
            code="organization_required",
        )
    membership = memberships[0]
    employee_id = session.execute(
        select(Employee.id).where(
            Employee.organization_id == membership.organization_id,
            Employee.user_id == user_id,
        )
    ).scalar_one_or_none()
    return TenantContext(
        user_id=user_id,
        organization_id=membership.organization_id,
        role=membership.role,
        branch_id=membership.branch_id,
        employee_id=employee_id,
    )


def load_branch(session: Session, ctx: TenantContext, branch_id: str) -> Branch:
    branch = session.get(Branch, branch_id)
    if branch is None or branch.organization_id != ctx.organization_id or not branch.is_active:
        raise NotFound("Branch not found")
    ctx.check_branch(branch_id)
    return branch
