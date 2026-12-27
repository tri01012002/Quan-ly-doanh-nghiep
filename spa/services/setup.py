"""First-run setup, branches and staff accounts."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound, Unauthorized
from spa.models import (
    Booking,
    Branch,
    ChannelAccount,
    Employee,
    Membership,
    Organization,
    ScheduleLock,
    Shift,
    User,
    MembershipBranch,
)
from spa.models.org import ROLES
from spa.security import hash_password
from spa.services import business_models as business_models_service, permissions
from spa.services import hours, signin, staff_access
from spa.services.permission_catalog import WIDE_ROLES
from spa.tenancy import TenantContext, branches_of


def _normalize_email(email: str) -> str:
    value = email.strip().lower()
    if "@" not in value or len(value) > 254:
        raise InvalidRequest("Invalid email")
    return value


def _check_password(password: str, *, email: str | None = None, name: str | None = None) -> None:
    signin.check_password_strength(password, email=email, name=name)


def _new_branch(session: Session, organization_id: str, name: str, timezone: str, **extra) -> Branch:
    try:
        timeutil.zone(timezone)
    except ValueError as exc:
        raise InvalidRequest(str(exc)) from exc
    branch = Branch(organization_id=organization_id, name=name, timezone=timezone, **extra)
    session.add(branch)
    session.flush()
    session.add(ScheduleLock(branch_id=branch.id, generation=0))
    return branch


def bootstrap(
    session: Session,
    *,
    organization_name: str,
    branch_name: str,
    timezone: str,
    owner_email: str,
    owner_name: str,
    owner_password: str,
) -> dict:
    """Create the first organization, branch and owner. Only allowed on an empty database."""
    if session.execute(select(func.count()).select_from(Organization)).scalar_one() > 0:
        raise Conflict("The system is already set up", code="already_bootstrapped")
    _check_password(owner_password, email=owner_email, name=owner_name)
    organization = Organization(name=organization_name)
    session.add(organization)
    session.flush()
    branch = _new_branch(session, organization.id, branch_name, timezone)
    user = User(email=_normalize_email(owner_email), full_name=owner_name, password_hash=hash_password(owner_password))
    session.add(user)
    session.flush()
    session.add(Membership(organization_id=organization.id, user_id=user.id, role="owner"))
    session.commit()
    return {"organization_id": organization.id, "branch_id": branch.id, "user_id": user.id}


def login(session: Session, email: str, password: str) -> str:
    """Password-only sign-in returning the token (scripts and tests); the API uses ``signin.login``."""
    result = signin.login(session, email, password)
    if "access_token" not in result:
        raise Unauthorized("This account uses two-step login", code="mfa_required")
    return result["access_token"]


def _clean(value: str | None, limit: int) -> str | None:
    value = (value or "").strip()
    if len(value) > limit:
        raise InvalidRequest(f"Too long (max {limit} characters)")
    return value or None


def _clean_phone(value: str | None) -> str | None:
    """A branch hotline: may be a landline (028 3822 1234) or 1900 number, so only light checks."""
    value = _clean(value, 32)
    if value is not None:
        digits = sum(c.isdigit() for c in value)
        if not all(c.isdigit() or c in " .-+()" for c in value) or not 6 <= digits <= 15:
            raise InvalidRequest("Invalid phone number", code="invalid_phone")
    return value


def _clean_email(value: str | None) -> str | None:
    value = _clean(value, 254)
    if value and ("@" not in value or " " in value):
        raise InvalidRequest("Invalid email", code="invalid_email")
    return value


def _clean_name(value: str) -> str:
    value = _clean(value, 200)
    if not value:
        raise InvalidRequest("Name is required", code="name_required")
    return value


def get_organization(session: Session, ctx: TenantContext) -> Organization:
    return session.get(Organization, ctx.organization_id)


def update_organization(session: Session, ctx: TenantContext, *, name: str) -> Organization:
    """The spa's name: shown to customers by the AI (\"trợ lý ảo của <name>\") and in the web chat."""
    ctx = permissions.require(session, ctx, "companies.edit")
    organization = session.get(Organization, ctx.organization_id)
    organization.name = _clean_name(name)
    session.commit()
    return organization


def _same_text(value: str | None) -> str:
    """Compare names / addresses ignoring case, accents, spaces and punctuation:
    "CN 1 - Hải Châu" and "cn1 hai chau" are the same."""
    import re
    import unicodedata

    text = unicodedata.normalize("NFD", value or "").replace("đ", "d").replace("Đ", "D")
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[\W_]+", "", text)


def _check_unique_branch(session: Session, organization_id: str, *, name: str | None, address: str | None,
                         exclude_id: str | None = None) -> None:
    """Two branches with the same name or the same address would be mixed up by staff, the AI and reports."""
    others = session.execute(select(Branch).where(Branch.organization_id == organization_id,
                                                  Branch.deleted_at.is_(None))).scalars()
    for other in others:
        if other.id == exclude_id:
            continue
        if name is not None and _same_text(other.name) == _same_text(name):
            raise Conflict("Another branch already has this name", code="branch_name_exists",
                           details={"branch_id": other.id, "name": other.name, "is_active": other.is_active})
        if address and other.address and _same_text(other.address) == _same_text(address):
            raise Conflict("Another branch already has this address", code="branch_address_exists",
                           details={"branch_id": other.id, "name": other.name, "is_active": other.is_active})


def create_branch(session: Session, ctx: TenantContext, *, name: str, timezone: str, address: str | None, phone: str | None,
                  business_models: list[str] | None = None, opening_hours: dict | None = None) -> Branch:
    ctx = permissions.require(session, ctx, "branches.add")
    name, address = _clean_name(name), _clean(address, 500)
    _check_unique_branch(session, ctx.organization_id, name=name, address=address)
    branch = _new_branch(session, ctx.organization_id, name, timezone,
                         address=address, phone=_clean_phone(phone))
    branch.opening_hours = hours.clean(opening_hours)
    if business_models is not None:
        business_models_service.set_branch_models(session, ctx, branch, business_models)
    session.commit()
    return branch


def list_branches(session: Session, ctx: TenantContext, *, include_inactive: bool = False) -> list[Branch]:
    """Active branches; owners and managers may also ask for turned-off ones (to turn them back on)."""
    query = select(Branch).where(Branch.organization_id == ctx.organization_id,
                                 Branch.deleted_at.is_(None)).order_by(Branch.created_at, Branch.name)
    query = query.where(ctx.only(Branch.id))
    if not (include_inactive and permissions.has_any(session, ctx, "branches.edit", "staff.view", "reports.view")):
        query = query.where(Branch.is_active.is_(True))
    return list(session.execute(query).scalars())


def update_branch(session: Session, ctx: TenantContext, branch_id: str, **fields) -> Branch:
    """Edit a branch. Name, address and phone: owner, or a manager of that branch.
    Time zone and turning the branch off or on: owner only, with checks so nothing is left dangling.
    """
    ctx = permissions.require(session, ctx, "branches.edit")
    branch = session.get(Branch, branch_id)
    if branch is None or branch.organization_id != ctx.organization_id or branch.deleted_at is not None:
        raise NotFound("Branch not found")
    ctx.check_branch(branch_id)
    new_name = _clean_name(fields["name"]) if "name" in fields else None
    new_address = _clean(fields["address"], 500) if "address" in fields else None
    _check_unique_branch(session, branch.organization_id, name=new_name, address=new_address, exclude_id=branch.id)
    if "name" in fields:
        branch.name = new_name
    if "address" in fields:
        branch.address = new_address
    if "opening_hours" in fields:
        branch.opening_hours = hours.clean(fields["opening_hours"])
    if "phone" in fields:
        branch.phone = _clean_phone(fields["phone"])
    if "google_review_url" in fields:
        url = _clean(fields["google_review_url"], 500)
        if url and not url.startswith("https://"):
            raise InvalidRequest("The Google review link must start with https://", code="invalid_review_url")
        branch.google_review_url = url
    if "email" in fields:
        branch.email = _clean_email(fields["email"])
    if "company_id" in fields:
        if fields["company_id"] is not None:
            from spa.services import companies  # noqa: PLC0415

            companies.get(session, ctx, fields["company_id"])
        branch.company_id = fields["company_id"]
    if fields.get("timezone") is not None and fields["timezone"] != branch.timezone:
        ctx = permissions.require(session, ctx, "branches.edit")
        try:
            timeutil.zone(fields["timezone"])
        except ValueError as exc:
            raise InvalidRequest(str(exc)) from exc
        # Shifts and bookings are stored in UTC but were entered as local times: changing the
        # zone afterwards would silently move them all.
        used = session.execute(select(Shift.id).where(Shift.branch_id == branch.id).limit(1)).first() or             session.execute(select(Booking.id).where(Booking.branch_id == branch.id).limit(1)).first()
        if used:
            raise Conflict("Branch already has shifts or bookings", code="timezone_locked")
        branch.timezone = fields["timezone"]
    if fields.get("business_models") is not None:
        business_models_service.set_branch_models(session, ctx, branch, fields["business_models"])
    if fields.get("is_active") is not None and fields["is_active"] != branch.is_active:
        ctx = permissions.require(session, ctx, "branches.edit")
        if not fields["is_active"]:
            _check_can_close(session, branch)
        branch.is_active = fields["is_active"]
    session.commit()
    return branch


def delete_branch(session: Session, ctx: TenantContext, branch_id: str, *, confirm_name: str, reason: str | None) -> None:
    """Take a branch out of every list. Its history (bookings, receipts, invoices, attendance) points to it and has to
    be kept by law, so the row stays, marked deleted, and the owner can bring it back. Refused while people or
    upcoming bookings still depend on it."""
    ctx = permissions.require(session, ctx, "branches.delete")
    branch = session.get(Branch, branch_id)
    if branch is None or branch.organization_id != ctx.organization_id or branch.deleted_at is not None:
        raise NotFound("Branch not found")
    if _same_text(confirm_name) != _same_text(branch.name):
        raise InvalidRequest("Type the branch name to confirm", code="branch_name_mismatch")
    if branch.is_active:
        _check_can_close(session, branch)
    staff = session.execute(select(func.count()).select_from(Employee).where(
        Employee.branch_id == branch.id, Employee.is_active.is_(True))).scalar_one()
    accounts = session.execute(select(func.count()).select_from(Membership).where(
        Membership.branch_id == branch.id, Membership.status == "active")).scalar_one()
    if staff or accounts:
        raise Conflict("Move the staff to another branch first", code="branch_has_staff",
                       details={"employees": staff, "accounts": accounts})
    branch.is_active = False
    branch.deleted_at = timeutil.now()
    branch.delete_reason = _clean(reason, 300)
    session.commit()


def deleted_branches(session: Session, ctx: TenantContext) -> list[Branch]:
    ctx = permissions.require(session, ctx, "branches.restore")
    return list(session.execute(select(Branch).where(
        Branch.organization_id == ctx.organization_id, Branch.deleted_at.is_not(None))
        .order_by(Branch.deleted_at.desc())).scalars())


def restore_branch(session: Session, ctx: TenantContext, branch_id: str) -> Branch:
    ctx = permissions.require(session, ctx, "branches.restore")
    branch = session.get(Branch, branch_id)
    if branch is None or branch.organization_id != ctx.organization_id or branch.deleted_at is None:
        raise NotFound("Branch not found")
    _check_unique_branch(session, branch.organization_id, name=branch.name, address=branch.address, exclude_id=branch.id)
    branch.deleted_at = branch.delete_reason = None
    branch.is_active = True
    session.commit()
    return branch


def _check_can_close(session: Session, branch: Branch) -> None:
    others = session.execute(select(func.count()).select_from(Branch).where(
        Branch.organization_id == branch.organization_id, Branch.is_active.is_(True), Branch.id != branch.id,
    )).scalar_one()
    if others == 0:
        raise Conflict("The last active branch cannot be turned off", code="last_branch")
    upcoming = session.execute(select(func.count()).select_from(Booking).where(
        Booking.branch_id == branch.id, Booking.status.in_(("held", "confirmed", "checked_in")),
        Booking.end_at > timeutil.now(),
    )).scalar_one()
    if upcoming:
        raise Conflict(f"{upcoming} upcoming bookings", code="branch_has_bookings", details={"count": upcoming})
    channels = session.execute(select(func.count()).select_from(ChannelAccount).where(
        ChannelAccount.branch_id == branch.id, ChannelAccount.is_active.is_(True),
    )).scalar_one()
    if channels:
        # Messages to those pages would have nowhere to book.
        raise Conflict(f"{channels} chat channels", code="branch_has_channels", details={"count": channels})


_UNSET = object()


def create_staff_account(
    session: Session,
    ctx: TenantContext,
    *,
    email: str,
    full_name: str,
    password: str,
    role: str,
    branch_id: str | None,
    employee_id: str | None,
    all_branches: bool = False,
) -> User:
    """Create a login for a staff member and optionally link it to their employee record. Without a branch the account
    works where the employee does; with neither it sees no branch until it is given one. Only the owner opens every
    branch to an account (``all_branches``)."""
    ctx = staff_access.require(session, ctx, "accounts.create", role=role)
    if role not in ROLES:
        raise InvalidRequest(f"Unknown role: {role}")
    if role == "owner":
        raise InvalidRequest("The spa has one owner account: the one that set the system up", code="single_owner")
    if all_branches and role not in WIDE_ROLES:
        raise Forbidden("Give this account its branches by name", code="org_scope_too_wide")
    _check_password(password, email=email, name=full_name)
    if branch_id is not None:
        branch = session.get(Branch, branch_id)
        if branch is None or branch.organization_id != ctx.organization_id:
            raise NotFound("Branch not found")
        ctx.check_branch(branch_id)
    elif all_branches and ctx.branch_ids is not None:
        raise InvalidRequest("Your account is limited to one branch", code="branch_forbidden")
    elif not all_branches:
        branch_id = ctx.branch_id
    employee = None
    if employee_id is not None:
        employee = session.get(Employee, employee_id)
        if employee is None or employee.organization_id != ctx.organization_id:
            raise NotFound("Employee not found")
        ctx.check_branch(employee.branch_id)
        if employee.user_id is not None:
            raise Conflict("Employee already has an account", code="employee_has_account")
        staff_access.check_person(session, ctx, employee)
        if branch_id is None and not all_branches:
            branch_id = employee.branch_id
    if ctx.branch_ids is not None and branch_id is None:
        raise InvalidRequest("Choose the branch of the account", code="branch_required")
    user = User(email=_normalize_email(email), full_name=full_name, password_hash=hash_password(password))
    session.add(user)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("Email is already registered", code="email_taken") from exc
    session.add(Membership(organization_id=ctx.organization_id, user_id=user.id, role=role, branch_id=branch_id,
                           org_scope="all" if all_branches else "branches"))
    if employee is not None:
        employee.user_id = user.id
    session.commit()
    return user


def list_staff_accounts(session: Session, ctx: TenantContext) -> list[dict]:
    """Logins in this organization with role, branch limit, status and linked employee."""
    ctx = permissions.require(session, ctx, "accounts.view")
    query = (
        select(Membership, User, Employee)
        .join(User, User.id == Membership.user_id)
        .outerjoin(Employee, (Employee.user_id == User.id) & (Employee.organization_id == Membership.organization_id))
        .where(Membership.organization_id == ctx.organization_id)
        .order_by(User.full_name)
    )
    reach = permissions.people(session, ctx, "staff")

    def covered(membership: Membership, employee: Employee | None) -> bool:
        if reach.branch_ids is None and reach.employee_ids is None:
            return True
        places = branches_of(session, membership)
        return bool(places) and (reach.branch_ids is None or bool(places & reach.branch_ids)) and (
            reach.employee_ids is None or (employee is not None and employee.id in reach.employee_ids))

    rows = [row for row in session.execute(query).all() if covered(row[0], row[2])]
    return [
        {"user_id": user.id, "email": user.email, "full_name": user.full_name, "role": membership.role,
         "branch_id": membership.branch_id, "all_branches": membership.role == "owner" or membership.org_scope == "all",
         "org_scope": membership.org_scope, "access_role": membership.access_role, "status": membership.status,
         "employee_id": employee.id if employee else None, "employee_name": employee.full_name if employee else None,
         "mfa_enabled": user.mfa_enabled_at is not None}
        for membership, user, employee in rows
    ]


def update_staff_account(
    session: Session,
    ctx: TenantContext,
    user_id: str,
    *,
    role: str | None = None,
    branch_id=_UNSET,
    active: bool | None = None,
    password: str | None = None,
    reset_mfa: bool = False,
    all_branches: bool | None = None,
    employee_id=_UNSET,
) -> dict:
    """Change role or branch limit, lock/unlock a login, set a new password, or turn off two-step login
    (lost phone). A new password, a lock or a 2FA reset ends every session of that account.

    Each part has its own permission ("accounts.role", "accounts.lock", "accounts.password"...). Nobody changes their own
    account here (no accidental lock-out), nobody else can be made an owner, and whoever is not the owner only reaches
    the roles below them, in their own branch.
    """
    needed = [key for key, wanted in (
        ("accounts.role", role is not None or branch_id is not _UNSET or all_branches is not None),
        ("accounts.unlock" if active else "accounts.lock", active is not None),
        ("accounts.password", password is not None or reset_mfa), ("accounts.edit", employee_id is not _UNSET)) if wanted]
    for key in needed or ["accounts.edit"]:
        staff_access.require(session, ctx, key, role=role)
    if user_id == ctx.user_id:
        raise InvalidRequest("You cannot change your own account here", code="cannot_change_self")
    membership = session.execute(
        select(Membership).where(Membership.organization_id == ctx.organization_id, Membership.user_id == user_id)
    ).scalar_one_or_none()
    if membership is None:
        raise NotFound("Account not found")
    ctx = staff_access.require(session, ctx, *(needed or ["accounts.edit"]), role=membership.role)
    if ctx.role != "owner":
        places = branches_of(session, membership)
        linked = session.execute(select(Employee).where(Employee.organization_id == ctx.organization_id,
                                                        Employee.user_id == user_id)).scalar_one_or_none()
        if places is None or not places or not all(ctx.sees_branch(b) for b in places):
            raise NotFound("Account not found")
        if linked is not None:
            staff_access.check_person(session, ctx, linked)
    if membership.role == "owner":
        raise InvalidRequest("Only an owner can change an owner account", code="owner_only")
    if role == "owner":
        raise InvalidRequest("The spa has one owner account: the one that set the system up", code="single_owner")
    if role is not None:
        if role not in ROLES:
            raise InvalidRequest(f"Unknown role: {role}")
        if role != membership.role:
            membership.role, membership.access_role = role, None  # its business role was made from the other one
    if all_branches:
        branch_id = None
    if branch_id is not _UNSET:
        if branch_id is None:
            if ctx.branch_ids is not None:
                raise InvalidRequest("Your account is limited to one branch", code="branch_forbidden")
        else:
            branch = session.get(Branch, branch_id)
            if branch is None or branch.organization_id != ctx.organization_id:
                raise NotFound("Branch not found")
            ctx.check_branch(branch_id)
        membership.branch_id = branch_id
        membership.org_scope, membership.scope_ref = "all" if all_branches else "branches", None
        session.execute(delete(MembershipBranch).where(MembershipBranch.membership_id == membership.id))
    if (role is not None or all_branches) and membership.org_scope != "branches" and membership.role not in WIDE_ROLES:
        raise Forbidden("Give this account its branches by name", code="org_scope_too_wide")
    if employee_id is not _UNSET:
        _link_employee(session, ctx, user_id, employee_id)
    user = session.get(User, user_id)
    if active is not None:
        membership.status = "active" if active else "disabled"
        if not active:
            signin.end_all_sessions(user)
    if password is not None:
        _check_password(password, email=user.email, name=user.full_name)
        signin.set_password(user, password)
    if reset_mfa and user.mfa_enabled_at is not None:
        signin.clear_mfa(session, user)
        signin.end_all_sessions(user)
    session.commit()
    permissions.clear_cache(session)
    owner_view = replace(ctx, role="owner", branch_id=None, branch_ids=None, access_role=None, profile=None)
    return next(row for row in list_staff_accounts(session, owner_view) if row["user_id"] == user_id)


def _link_employee(session: Session, ctx: TenantContext, user_id: str, employee_id: str | None) -> None:
    """Which staff record the account belongs to (their schedule, leave, attendance and services)."""
    current = session.execute(select(Employee).where(Employee.organization_id == ctx.organization_id,
                                                     Employee.user_id == user_id)).scalar_one_or_none()
    if current is not None and current.id == employee_id:
        return
    if current is not None:
        current.user_id = None
        session.flush()
    if employee_id is not None:
        employee = session.get(Employee, employee_id)
        if employee is None or employee.organization_id != ctx.organization_id:
            raise NotFound("Employee not found")
        if employee.user_id is not None:
            raise Conflict("Employee already has an account", code="employee_has_account")
        staff_access.check_person(session, ctx, employee)
        employee.user_id = user_id
