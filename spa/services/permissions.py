"""Who may do what, and to whose records (Cấu hình > Phân quyền).

For every request the server puts together, from the database: the account's business role, the permissions of that
role with the owner's changes, the exceptions made for that one account, and the limits nobody can grant past. The web
app hides what an account cannot use, but the answer is always given here, so an API or an export address opened by hand
says the same as the screen, and a permission withdrawn stops working at the next request.

``require`` checks a permission and returns the context to go on with: the same account, limited to the branches the
data scope of that function covers. ``people`` answers for scopes that are about persons (my team, my own, whoever I am
assigned to). The catalogue of permissions is in ``permission_catalog``; what the owner's page does is in
``permission_admin``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import false, select, true
from sqlalchemy.orm import Session

from spa.errors import Forbidden
from spa.models import (
    AccessRole,
    Branch,
    Company,
    DataScope,
    Employee,
    Membership,
    RolePermission,
    StaffTeam,
    StaffTeamMember,
    UserPermission,
)
from spa.services import permission_catalog as catalog
from spa.services.permission_catalog import (  # noqa: F401  (used through this module)
    LEGACY_GRANTS,
    NEVER,
    NOT_IMPLICIT_FOR_OWNER,
    PERMISSIONS,
    PROFILES,
    RESOURCES,
)
from spa.tenancy import TenantContext, branches_of, works_in

ROWS = {row.id: row for row in catalog.ROWS}
SPA_MODELS = {"therapy", "aesthetic"}
# Row action -> the part of a resource whose scope may be narrower than viewing.
_SCOPE_ACTION = {"approve": "approve", "reject": "approve", "cancel": "approve"}


def never(base_role: str, permission: str) -> bool:
    return base_role in NEVER.get(permission, ())


def clear_cache(session: Session) -> None:
    session.info.pop("permissions_cache", None)


# --------------------------------------------------------------------------- which business role


@dataclass(frozen=True)
class Role:
    key: str
    base_role: str
    defaults_from: str  # a key of PROFILES


def role_of(session: Session, organization_id: str, key: str) -> Role | None:
    if key in PROFILES:
        return Role(key, PROFILES[key].base_role, key)
    row = session.execute(select(AccessRole).where(
        AccessRole.organization_id == organization_id, AccessRole.key == key)).scalar_one_or_none()
    return Role(row.key, row.base_role, row.defaults_from) if row else None


def role_name(session: Session, organization_id: str, key: str) -> str:
    row = session.execute(select(AccessRole.name).where(
        AccessRole.organization_id == organization_id, AccessRole.key == key)).scalar_one_or_none()
    return row or (PROFILES[key].name if key in PROFILES else key)


def leads_team(session: Session, employee_id: str | None) -> bool:
    return employee_id is not None and session.execute(select(StaffTeam.id).where(
        StaffTeam.lead_employee_id == employee_id, StaffTeam.is_active.is_(True)).limit(1)).first() is not None


def find_profile(session: Session, organization_id: str, *, role: str, access_role: str | None,
                 branch_ids: frozenset[str] | None, employee_id: str | None) -> str:
    """The business role of an account: the one the owner chose, or else found from its branch and team."""
    if access_role:
        chosen = role_of(session, organization_id, access_role)
        if chosen is not None and chosen.base_role == role:
            return chosen.key
    if role == "manager" and branch_ids is not None and len(branch_ids) == 1:
        models = set((session.execute(select(Branch.business_models).where(
            Branch.id.in_(branch_ids))).scalar() or "").split(","))
        return "manager_spa" if models & SPA_MODELS else "manager_dental"
    if role == "technician" and leads_team(session, employee_id):
        return "team_lead"
    return role


# --------------------------------------------------------------------------- what the role and the account add up to


@dataclass(frozen=True)
class ScopeChoice:
    scope: str
    branch_ids: frozenset[str] | None = None


@dataclass
class Access:
    role: Role
    inherited: set[str]  # what the role gives
    exceptions: dict[str, bool]
    allowed: set[str]
    role_scopes: dict[tuple[str, str], ScopeChoice] = field(default_factory=dict)
    user_scopes: dict[tuple[str, str], ScopeChoice] = field(default_factory=dict)

    def scope(self, resource: str, action: str = "") -> ScopeChoice:
        found = self.user_scopes.get((resource, action)) or self.role_scopes.get((resource, action))
        return found or ScopeChoice(default_scope(resource, action, self.role.defaults_from))


def default_scope(resource: str, action: str, defaults_from: str) -> str:
    spec = RESOURCES[resource]
    if defaults_from == "owner":
        return "all"
    return (spec.action_defaults[action] if action else spec.defaults)[defaults_from]


def role_overrides(session: Session, organization_id: str) -> dict[tuple[str, str], bool]:
    rows = session.execute(select(RolePermission).where(RolePermission.organization_id == organization_id)).scalars()
    return {(r.role, r.permission): r.allowed for r in rows if r.permission in PERMISSIONS}


def role_allows(role: Role, key: str, overrides: dict[tuple[str, str], bool]) -> bool:
    return not never(role.base_role, key) and overrides.get((role.key, key), role.defaults_from in PERMISSIONS[key].default)


def allowed_for(session: Session, organization_id: str, role_key: str) -> set[str]:
    """What a role gives, without exceptions for one account."""
    if role_key == "owner":
        return set(PERMISSIONS) - NOT_IMPLICIT_FOR_OWNER
    role = role_of(session, organization_id, role_key)
    overrides = role_overrides(session, organization_id)
    return {key for key in PERMISSIONS if role is not None and role_allows(role, key, overrides)}


def scope_choices(session: Session, organization_id: str, subject_type: str, subject_id: str,
                  defaults_from: str) -> dict[tuple[str, str], ScopeChoice]:
    """The stored choices that count for a role made from ``defaults_from`` (a wider one than it may have does not)."""
    rows = session.execute(select(DataScope).where(
        DataScope.organization_id == organization_id, DataScope.subject_type == subject_type,
        DataScope.subject_id == subject_id)).scalars()
    return {(r.resource, r.action): ScopeChoice(r.scope, frozenset(b for b in (r.branch_ids or "").split(",") if b)
                                                if r.scope == "selected" else None)
            for r in rows if r.resource in RESOURCES and r.scope in catalog.works(RESOURCES[r.resource], defaults_from)}


def access_of(session: Session, organization_id: str, user_id: str, profile: str, base_role: str) -> Access:
    cache = session.info.setdefault("permissions_cache", {})
    key = (organization_id, user_id, profile, base_role)
    if key in cache:
        return cache[key]
    role = role_of(session, organization_id, profile) or Role(base_role, base_role, base_role)
    inherited = allowed_for(session, organization_id, role.key)
    exceptions = dict(session.execute(select(UserPermission.permission, UserPermission.allowed).where(
        UserPermission.organization_id == organization_id, UserPermission.user_id == user_id)).all())
    exceptions = {k: v for k, v in exceptions.items() if k in PERMISSIONS}
    allowed = {k for k in PERMISSIONS if exceptions.get(k, k in inherited) and not never(role.base_role, k)}
    cache[key] = Access(role, inherited, exceptions, allowed,
                        scope_choices(session, organization_id, "role", role.key, role.defaults_from),
                        scope_choices(session, organization_id, "user", user_id, role.defaults_from))
    return cache[key]


def _internal(ctx: TenantContext) -> bool:
    return ctx.user_id in (None, "system")  # AI receptionist, background jobs


def profile_of(session: Session, ctx: TenantContext) -> str:
    return ctx.profile or find_profile(session, ctx.organization_id, role=ctx.role, access_role=ctx.access_role,
                                       branch_ids=ctx.branch_ids, employee_id=ctx.employee_id)


def access(session: Session, ctx: TenantContext) -> Access:
    return access_of(session, ctx.organization_id, ctx.user_id, profile_of(session, ctx), ctx.role)


def scope_action(resource: str, action: str) -> str:
    """The key under which a row's action is scoped: "" for viewing or where one scope covers everything."""
    if action == "view":
        return ""
    actions = RESOURCES[resource].actions
    wanted = _SCOPE_ACTION.get(action, "edit")
    return wanted if wanted in actions else "edit" if "edit" in actions else ""


def has(session: Session, ctx: TenantContext, permission: str) -> bool:
    found = PERMISSIONS[permission]  # KeyError on a typo
    if ctx.role == "owner" and permission in NOT_IMPLICIT_FOR_OWNER:
        return _owner_is_doctor(session, ctx)
    if ctx.role == "owner" or _internal(ctx):
        return True
    mine = access(session, ctx)
    if permission not in mine.allowed:
        return False
    resource = ROWS[found.row].scope
    return resource is None or "none" not in (
        mine.scope(resource).scope, mine.scope(resource, scope_action(resource, found.action)).scope)


def has_any(session: Session, ctx: TenantContext, *keys: str) -> bool:
    return any(has(session, ctx, key) for key in keys)


def _owner_is_doctor(session: Session, ctx: TenantContext) -> bool:
    if not ctx.employee_id:
        return False
    employee = session.get(Employee, ctx.employee_id)
    return employee is not None and employee.department == "doctor"


def refuse(permission: str) -> Forbidden:
    return Forbidden("Your role does not have this permission", code="permission_denied",
                     details={"permission": permission, "label": PERMISSIONS[permission].label})


def refuse_own(ctx: TenantContext, employee_id: str | None) -> None:
    """Nobody but the owner enters what decides their own pay: salary, bonus, workdays, commission and its rates."""
    if ctx.role != "owner" and ctx.employee_id is not None and employee_id == ctx.employee_id:
        raise Forbidden("Lương, ngày công và hoa hồng của chính bạn phải do chủ spa hoặc người khác nhập",
                        code="own_pay")


def require(session: Session, ctx: TenantContext, *keys: str) -> TenantContext:
    """Refuse unless the account has one of these permissions. Returns the context limited to the branches that
    function covers for the account: go on with it."""
    for key in keys:
        if has(session, ctx, key):
            resource = ROWS[PERMISSIONS[key].row].scope
            if resource is None or ctx.role == "owner" or _internal(ctx):
                return ctx
            return ctx.within(people(session, ctx, resource, PERMISSIONS[key].action).branch_ids)
    raise refuse(keys[0])


# --------------------------------------------------------------------------- whose records


@dataclass(frozen=True)
class People:
    """The branches and the staff a data scope covers; None means no limit of that kind."""

    kind: str
    branch_ids: frozenset[str] | None = None
    employee_ids: frozenset[str] | None = None

    def covers(self, employee_id: str | None, branch_id: str | None) -> bool:
        return (self.branch_ids is None or branch_id in self.branch_ids) and \
            (self.employee_ids is None or employee_id in self.employee_ids)

    def where(self, employee_column, branch_column=None):
        condition = true() if self.employee_ids is None else employee_column.in_(sorted(self.employee_ids)) \
            if self.employee_ids else false()
        if branch_column is not None and self.branch_ids is not None:
            condition = condition & branch_column.in_(sorted(self.branch_ids))
        return condition

    @property
    def everyone(self) -> bool:
        return self.employee_ids is None


def users_of(session: Session, ctx: TenantContext, reach: People) -> set[str]:
    """The accounts behind the staff a scope covers, the asker always included."""
    if not reach.employee_ids:
        return {ctx.user_id}
    return {ctx.user_id, *session.execute(select(Employee.user_id).where(
        Employee.id.in_(reach.employee_ids), Employee.user_id.is_not(None))).scalars()}


def team_ids(session: Session, employee_id: str | None) -> frozenset[str]:
    """Whoever is in the teams this person leads (or, for someone who leads none, in their own teams)."""
    if employee_id is None:
        return frozenset()
    teams = session.execute(select(StaffTeam.id).where(
        StaffTeam.lead_employee_id == employee_id, StaffTeam.is_active.is_(True))).scalars().all()
    if not teams:
        teams = session.execute(select(StaffTeamMember.team_id).join(StaffTeam, StaffTeam.id == StaffTeamMember.team_id).where(
            StaffTeamMember.employee_id == employee_id, StaffTeam.is_active.is_(True))).scalars().all()
    members = session.execute(select(StaffTeamMember.employee_id).where(StaffTeamMember.team_id.in_(teams))).scalars()
    return frozenset({employee_id, *members})


def _place(session: Session, ctx: TenantContext, choice: ScopeChoice) -> frozenset[str] | None:
    """Branches a scope about places covers, inside the account's own."""
    if choice.scope == "selected":
        chosen = choice.branch_ids or frozenset()
        return chosen if ctx.branch_ids is None else chosen & ctx.branch_ids
    if choice.scope in ("company", "brand", "branch") and ctx.branch_ids is None and ctx.employee_id:
        # An account open to every branch, with a function kept to where its holder works.
        home = session.get(Employee, ctx.employee_id).branch_id
        if choice.scope == "branch":
            return None  # the owner opened every branch to the account: those are its branches
        column = Branch.company_id if choice.scope == "company" else Company.brand
        value = session.execute(select(column).select_from(Branch).outerjoin(
            Company, Company.id == Branch.company_id).where(Branch.id == home)).scalar()
        if value is None:
            return frozenset({home})
        return frozenset(session.execute(select(Branch.id).outerjoin(Company, Company.id == Branch.company_id).where(
            Branch.organization_id == ctx.organization_id, column == value)).scalars())
    return ctx.branch_ids


def _resolve(session: Session, ctx: TenantContext, choice: ScopeChoice) -> People:
    kind, me = choice.scope, ctx.employee_id
    if kind in catalog.BRANCH_KINDS:
        return People(kind, _place(session, ctx, choice))
    if kind == "financial":
        return People(kind, ctx.branch_ids)
    if kind == "none":
        return People(kind, frozenset(), frozenset())
    if kind == "team":
        return People(kind, ctx.branch_ids, team_ids(session, me))
    if kind == "department" and me:
        employee = session.get(Employee, me)
        query = select(Employee.id).where(Employee.organization_id == ctx.organization_id,
                                          Employee.department == employee.department, ctx.only(Employee.branch_id))
        return People(kind, ctx.branch_ids, frozenset(session.execute(query).scalars()))
    return People(kind, ctx.branch_ids, frozenset({me} if me else ()))


def people(session: Session, ctx: TenantContext, resource: str, action: str = "view") -> People:
    """Whose records of this resource the account reaches when doing ``action`` (never more than it may see)."""
    if ctx.role == "owner" or _internal(ctx):
        return People("all", ctx.branch_ids)
    mine = access(session, ctx)
    seen = _resolve(session, ctx, mine.scope(resource))
    wanted = scope_action(resource, action)
    if not wanted:
        return seen
    found = _resolve(session, ctx, mine.scope(resource, wanted))

    def both(a, b):
        return b if a is None else a if b is None else a & b

    return People(found.kind if found.employee_ids is not None or seen.employee_ids is None else seen.kind,
                  both(seen.branch_ids, found.branch_ids), both(seen.employee_ids, found.employee_ids))


# --------------------------------------------------------------------------- which accounts


def context_of(session: Session, membership: Membership) -> TenantContext:
    """The context another account of the spa would act in (who to notify, what the owner's page shows)."""
    employee_id = session.execute(select(Employee.id).where(
        Employee.organization_id == membership.organization_id, Employee.user_id == membership.user_id)).scalar_one_or_none()
    branch_ids = branches_of(session, membership)
    return TenantContext(
        user_id=membership.user_id, organization_id=membership.organization_id, role=membership.role,
        branch_ids=branch_ids, employee_id=employee_id, access_role=membership.access_role,
        profile=find_profile(session, membership.organization_id, role=membership.role, access_role=membership.access_role,
                             branch_ids=branch_ids, employee_id=employee_id))


def users_with(session: Session, organization_id: str, permission: str, branch_id: str | None = None) -> set[str]:
    """Active accounts that have a permission (in this branch): whom to tell that something waits for them."""
    query = select(Membership).where(Membership.organization_id == organization_id, Membership.status == "active")
    if branch_id:
        query = query.where(works_in(branch_id))
    return {m.user_id for m in session.execute(query).scalars() if has(session, context_of(session, m), permission)}


def grant_legacy(session: Session, organization_id: str) -> None:
    """Store LEGACY_GRANTS for one spa (what migrations 0031 and 0038 do for spas that already exist)."""
    existing = role_overrides(session, organization_id)
    for base, old in LEGACY_GRANTS:
        for role in catalog.SPLIT_FROM.get(base, (base,)):
            for key in catalog.SPLIT.get(old, (old,)):
                if (role, key) not in existing:
                    session.add(RolePermission(organization_id=organization_id, role=role, permission=key, allowed=True))
    session.commit()
    clear_cache(session)


# The owner's page (kept here so callers have one place to look).
def matrix(session: Session, ctx: TenantContext) -> dict:
    from spa.services import permission_admin  # noqa: PLC0415

    return permission_admin.matrix(session, ctx)


def set_matrix(session: Session, ctx: TenantContext, changes: list[dict], **kwargs) -> dict:
    from spa.services import permission_admin  # noqa: PLC0415

    return permission_admin.save(session, ctx, changes=changes, **kwargs)


def reset(session: Session, ctx: TenantContext, role: str | None = None) -> dict:
    from spa.services import permission_admin  # noqa: PLC0415

    return permission_admin.reset(session, ctx, role)
