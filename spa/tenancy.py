"""Server-verified tenant context: which organization, role and branch a request acts in."""

from __future__ import annotations

from dataclasses import dataclass, replace

from sqlalchemy import and_, or_, select, true
from sqlalchemy.orm import Session

from spa.errors import Forbidden, NotFound, Unauthorized
from spa.models import Branch, Company, Employee, Membership, MembershipBranch, Organization, User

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
    # Set when the account works in exactly one branch. To limit a query use ``branch_ids`` / ``only``.
    branch_id: str | None = None
    # The employee record linked to this user, if any.
    employee_id: str | None = None
    # The branches the account may touch; None: every branch. Empty: an account not placed in a branch yet.
    branch_ids: frozenset[str] | None = None
    # The business role the owner chose (permission_catalog.PROFILES or access_roles); None: found from the data.
    access_role: str | None = None
    # The business role it comes to, worked out once per request (services.permissions.find_profile).
    profile: str | None = None

    def __post_init__(self) -> None:
        if self.branch_ids is None and self.branch_id is not None:
            object.__setattr__(self, "branch_ids", frozenset({self.branch_id}))
        elif self.branch_ids is not None:
            object.__setattr__(self, "branch_id", next(iter(self.branch_ids)) if len(self.branch_ids) == 1 else None)

    def within(self, branch_ids: frozenset[str] | None) -> TenantContext:
        """The same account limited to these branches as well (never wider)."""
        if branch_ids is None:
            return self
        both = branch_ids if self.branch_ids is None else self.branch_ids & branch_ids
        return self if both == self.branch_ids else replace(self, branch_id=None, branch_ids=both)

    def only(self, column):
        """SQL condition: rows of the account's branches."""
        return true() if self.branch_ids is None else column.in_(sorted(self.branch_ids))

    def only_or_shared(self, column):
        """Same, plus rows that belong to no branch in particular."""
        return true() if self.branch_ids is None else or_(column.is_(None), column.in_(sorted(self.branch_ids)))

    def sees_branch(self, branch_id: str | None) -> bool:
        return self.branch_ids is None or branch_id in self.branch_ids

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
        if not self.sees_branch(branch_id):
            raise Forbidden("Your account is limited to another branch", code="branch_forbidden")


def branches_of(session: Session, membership: Membership) -> frozenset[str] | None:
    """The branches an account works in; None: every branch, also ones opened later."""
    if membership.role == "owner" or membership.org_scope == "all":
        return None
    if membership.org_scope in ("company", "brand"):
        column = Branch.company_id if membership.org_scope == "company" else Company.brand
        query = select(Branch.id).outerjoin(Company, Company.id == Branch.company_id).where(
            Branch.organization_id == membership.organization_id, column == membership.scope_ref)
        return frozenset(session.execute(query).scalars())
    more = session.execute(select(MembershipBranch.branch_id).where(
        MembershipBranch.membership_id == membership.id)).scalars()
    return frozenset({*more, *([membership.branch_id] if membership.branch_id else [])})


def works_in(branch_id: str):
    """SQL condition on Membership: the accounts that work in this branch."""
    company = select(Branch.company_id).where(Branch.id == branch_id).scalar_subquery()
    brand = select(Company.brand).join(Branch, Branch.company_id == Company.id).where(
        Branch.id == branch_id).scalar_subquery()
    return or_(
        Membership.role == "owner", Membership.org_scope == "all",
        and_(Membership.org_scope == "branches", or_(
            Membership.branch_id == branch_id,
            Membership.id.in_(select(MembershipBranch.membership_id).where(MembershipBranch.branch_id == branch_id)))),
        and_(Membership.org_scope == "company", Membership.scope_ref == company),
        and_(Membership.org_scope == "brand", Membership.scope_ref == brand))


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
    from spa.services import permissions  # noqa: PLC0415  (it builds on this module)

    branch_ids = branches_of(session, membership)
    return TenantContext(
        user_id=user_id,
        organization_id=membership.organization_id,
        role=membership.role,
        branch_ids=branch_ids,
        employee_id=employee_id,
        access_role=membership.access_role,
        profile=permissions.find_profile(session, membership.organization_id, role=membership.role,
                                         access_role=membership.access_role, branch_ids=branch_ids,
                                         employee_id=employee_id),
    )


def load_branch(session: Session, ctx: TenantContext, branch_id: str) -> Branch:
    branch = session.get(Branch, branch_id)
    if branch is None or branch.organization_id != ctx.organization_id or not branch.is_active:
        raise NotFound("Branch not found")
    ctx.check_branch(branch_id)
    return branch
