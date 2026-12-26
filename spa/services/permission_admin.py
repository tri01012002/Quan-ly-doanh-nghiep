"""The owner's page "Quản lý vai trò và phân quyền" (Cấu hình > Phân quyền): roles, the permission table, data scopes,
exceptions for one account, and the log of every change.

Only the owner changes anything here. What somebody else tries, and what the limits do not allow, is refused and logged
as refused. Changes work from the next request of the accounts they touch: nothing about rights is kept in a session.
"""

from __future__ import annotations

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    AccessRole,
    Branch,
    Company,
    DataScope,
    Employee,
    Membership,
    MembershipBranch,
    PermissionChange,
    RolePermission,
    StaffTeam,
    StaffTeamMember,
    User,
    UserPermission,
)
from spa.services import permission_catalog as catalog
from spa.services import permissions
from spa.services.permission_catalog import NOT_IMPLICIT_FOR_OWNER, PERMISSIONS, PROFILES, RESOURCES, SCOPES
from spa.tenancy import TenantContext

BASE_ROLE_NAMES = {p.key: p.name for p in PROFILES.values() if p.key == p.base_role} | {"manager": "Quản lý"}
ORG_SCOPES = {"all": "Toàn hệ thống", "company": "Theo doanh nghiệp", "brand": "Theo thương hiệu", "branches": "Cơ sở được giao"}
ON, OFF = "Có quyền", "Không có quyền"


# --------------------------------------------------------------------------- the log


def _log(session: Session, ctx: TenantContext, *, kind: str, target: str, label: str, before: str | None = None,
         after: str | None = None, reason: str | None = None, role: str | None = None, user: User | None = None,
         status: str = "applied") -> None:
    actor = session.get(User, ctx.user_id) if ctx.user_id not in (None, "system") else None
    session.add(PermissionChange(
        organization_id=ctx.organization_id, actor_user_id=actor.id if actor else None,
        actor_name=actor.full_name if actor else None, kind=kind, role=role,
        role_name=permissions.role_name(session, ctx.organization_id, role)[:100] if role else None,
        user_id=user.id if user else None, user_name=user.full_name if user else None, target=target[:64], label=label[:300],
        before=before[:300] if before else before, after=after[:300] if after else after,
        reason=(reason or "").strip()[:500] or None, status=status))


def _refused(session: Session, ctx: TenantContext, error: Exception, **line) -> Exception:
    """Keep a refused attempt in the log, whatever else the request was about to do."""
    session.rollback()
    _log(session, ctx, status="refused", **line)
    session.commit()
    return error


def _only_owner(session: Session, ctx: TenantContext, what: str) -> None:
    if ctx.role != "owner":
        raise _refused(session, ctx, permissions.refuse("permissions.configure"), kind="permission",
                       target="permissions.configure", label=what)


def history(session: Session, ctx: TenantContext, *, role: str | None = None, user_id: str | None = None,
            kind: str | None = None, before: str | None = None, limit: int = 100) -> list[dict]:
    permissions.require(session, ctx, "permissions.view")
    query = select(PermissionChange).where(PermissionChange.organization_id == ctx.organization_id)
    for column, value in ((PermissionChange.role, role), (PermissionChange.user_id, user_id), (PermissionChange.kind, kind)):
        if value:
            query = query.where(column == value)
    if before:
        last = session.get(PermissionChange, before)
        if last is not None:
            query = query.where((PermissionChange.at < last.at) | ((PermissionChange.at == last.at) & (PermissionChange.id < last.id)))
    rows = session.execute(query.order_by(PermissionChange.at.desc(), PermissionChange.id.desc())
                           .limit(max(1, min(limit, 300)))).scalars()
    return [{k: getattr(r, k) for k in ("id", "at", "actor_name", "kind", "role", "role_name", "user_id", "user_name", "target",
                                        "label", "before", "after", "reason", "status")} for r in rows]


# --------------------------------------------------------------------------- roles


def _custom(session: Session, organization_id: str) -> dict[str, AccessRole]:
    return {r.key: r for r in session.execute(select(AccessRole).where(
        AccessRole.organization_id == organization_id).order_by(AccessRole.created_at)).scalars()}


def _accounts(session: Session, organization_id: str) -> list[tuple[Membership, TenantContext]]:
    rows = session.execute(select(Membership).where(Membership.organization_id == organization_id)).scalars()
    return [(m, permissions.context_of(session, m)) for m in rows]


def _scope_text(session: Session, scope: str, branch_ids=None) -> str:
    if scope != "selected":
        return SCOPES[scope]
    names = session.execute(select(Branch.name).where(Branch.id.in_(branch_ids or ())).order_by(Branch.name)).scalars().all()
    return f"{SCOPES[scope]}: {', '.join(names) or 'chưa chọn'}"


def roles_out(session: Session, ctx: TenantContext) -> list[dict]:
    stored = _custom(session, ctx.organization_id)
    counts: dict[str, int] = {}
    where: dict[str, set[str]] = {}  # the branches the accounts of the role work in
    for membership, context in _accounts(session, ctx.organization_id):
        if membership.status == "active":
            counts[context.profile] = counts.get(context.profile, 0) + 1
            where.setdefault(context.profile, set()).update(context.branch_ids or ())
    out = []
    for key in [*PROFILES, *(k for k in stored if k not in PROFILES)]:
        row, built = stored.get(key), PROFILES.get(key)
        role = permissions.role_of(session, ctx.organization_id, key)
        chosen = permissions.scope_choices(session, ctx.organization_id, "role", key, role.defaults_from).get(("customers", ""))
        model = row.business_model if row else built.business_model
        out.append({
            "key": key, "name": row.name if row else built.name,
            "description": (row.description if row else built.description) or "",
            "base_role": role.base_role, "base_role_name": BASE_ROLE_NAMES.get(role.base_role, role.base_role),
            "business_model": model, "business_model_name": {"spa": "Spa", "dental": "Nha khoa"}.get(model, "Mọi mô hình"),
            "default_scope": "Toàn hệ thống" if key == "owner" else SCOPES[
                chosen.scope if chosen else permissions.default_scope("customers", "", role.defaults_from)],
            "accounts": counts.get(key, 0), "is_active": row.is_active if row else True, "built_in": built is not None,
            "locked": key == "owner", "wide": role.defaults_from in catalog.WIDE_ROLES,
            "branch_ids": sorted(where.get(key, ())),
        })
    return out


def create_role(session: Session, ctx: TenantContext, *, name: str, description: str | None = None,
                base_role: str | None = None, copy_from: str | None = None) -> dict:
    """A role of the owner's own: on top of a base role, or a copy of another role with its permissions and scopes."""
    _only_owner(session, ctx, f"Thêm vai trò {name}")
    name = " ".join(name.split())[:100]
    if not name:
        raise InvalidRequest("Name the role", code="role_name_required")
    if any(r["name"].casefold() == name.casefold() for r in roles_out(session, ctx)):
        raise Conflict("Another role has this name", code="role_name_taken")
    source = permissions.role_of(session, ctx.organization_id, copy_from or base_role or "")
    if source is None or source.base_role == "owner":
        raise InvalidRequest("Choose the role to start from", code="role_source")
    model = PROFILES[source.defaults_from].business_model
    row = AccessRole(organization_id=ctx.organization_id, key=f"c_{uuid.uuid4().hex[:12]}", name=name,
                     description=(description or "").strip()[:300] or None, base_role=source.base_role,
                     defaults_from=source.defaults_from, business_model=model, created_by_user_id=ctx.user_id)
    session.add(row)
    session.flush()
    if copy_from:
        for p in session.execute(select(RolePermission).where(
                RolePermission.organization_id == ctx.organization_id, RolePermission.role == source.key)).scalars().all():
            session.add(RolePermission(organization_id=ctx.organization_id, role=row.key, permission=p.permission, allowed=p.allowed))
        for s in session.execute(select(DataScope).where(
                DataScope.organization_id == ctx.organization_id, DataScope.subject_type == "role",
                DataScope.subject_id == source.key)).scalars().all():
            session.add(DataScope(organization_id=ctx.organization_id, subject_type="role", subject_id=row.key,
                                  resource=s.resource, action=s.action, scope=s.scope, branch_ids=s.branch_ids))
    _log(session, ctx, kind="role", target="create", label="Thêm vai trò", role=row.key, after=name,
         reason=f"{'Sao chép từ' if copy_from else 'Tạo trên nền'} {permissions.role_name(session, ctx.organization_id, source.key)}")
    session.commit()
    permissions.clear_cache(session)
    return next(r for r in roles_out(session, ctx) if r["key"] == row.key)


def update_role(session: Session, ctx: TenantContext, key: str, **fields) -> dict:
    """Rename, describe, or stop using a role. A role accounts still use is not stopped."""
    _only_owner(session, ctx, f"Sửa vai trò {key}")
    stored = _custom(session, ctx.organization_id)
    row = stored.get(key)
    if row is None and key not in PROFILES:
        raise NotFound("Role not found", code="role_not_found")
    if key == "owner":
        raise InvalidRequest("The owner's role cannot be changed", code="owner_permissions_fixed")
    now = next(r for r in roles_out(session, ctx) if r["key"] == key)
    if fields.get("is_active") is False:
        if key in PROFILES:
            raise InvalidRequest("A built-in role cannot be turned off", code="role_built_in")
        if session.execute(select(func.count()).select_from(Membership).where(
                Membership.organization_id == ctx.organization_id, Membership.access_role == key)).scalar_one():
            raise Conflict("Give its accounts another role first", code="role_in_use", details={"accounts": now["accounts"]})
    if row is None:
        profile = PROFILES[key]
        row = AccessRole(organization_id=ctx.organization_id, key=key, name=profile.name, description=profile.description,
                         base_role=profile.base_role, defaults_from=key, business_model=profile.business_model,
                         created_by_user_id=ctx.user_id)
        session.add(row)
    for field, label in (("name", "Tên vai trò"), ("description", "Mô tả vai trò"), ("is_active", "Trạng thái vai trò")):
        value = fields.get(field)
        if value is None and not (field == "description" and field in fields):
            continue
        if field == "name":
            value = " ".join(value.split())[:100]
            if any(r["name"].casefold() == value.casefold() and r["key"] != key for r in roles_out(session, ctx)):
                raise Conflict("Another role has this name", code="role_name_taken")
        before = getattr(row, field)
        if before != value:
            setattr(row, field, value)
            shown = {True: "Đang dùng", False: "Ngừng dùng"} if field == "is_active" else {}
            _log(session, ctx, kind="role", target=field, label=label, role=key, before=str(shown.get(before, before or "")),
                 after=str(shown.get(value, value or "")))
    row.updated_at = timeutil.now()
    session.commit()
    permissions.clear_cache(session)
    return next(r for r in roles_out(session, ctx) if r["key"] == key)


# --------------------------------------------------------------------------- the table


def matrix(session: Session, ctx: TenantContext) -> dict:
    """Every permission and which roles have it, their data scopes, and what the page needs to draw itself."""
    permissions.require(session, ctx, "permissions.view")
    info = roles_out(session, ctx)
    catalog_rows = {r.id: r for r in catalog.ROWS}
    editable = [r["key"] for r in info if r["key"] != "owner"]
    roles = {key: permissions.role_of(session, ctx.organization_id, key) for key in editable}
    overrides = permissions.role_overrides(session, ctx.organization_id)
    choices = {key: permissions.scope_choices(session, ctx.organization_id, "role", key, roles[key].defaults_from) for key in editable}
    scopes = {}
    for key in editable:
        scopes[key] = {}
        for resource in RESOURCES.values():
            for action in ("", *resource.actions):
                found = choices[key].get((resource.key, action))
                default = permissions.default_scope(resource.key, action, roles[key].defaults_from)
                scopes[key][f"{resource.key}:{action}"] = {
                    "scope": found.scope if found else default, "default": default,
                    "branch_ids": sorted(found.branch_ids or ()) if found else []}
    return {
        "can_edit": ctx.role == "owner",
        "roles": editable, "role_info": info,
        "permissions": [{
            "key": p.key, "label": p.label, "group": p.group, "row": p.row, "action": p.action,
            "scope_action": permissions.scope_action(catalog_rows[p.row].scope, p.action) if catalog_rows[p.row].scope else "",
            "roles": {k: permissions.role_allows(roles[k], p.key, overrides) for k in editable},
            "defaults": {k: roles[k].defaults_from in p.default and not permissions.never(roles[k].base_role, p.key)
                         for k in editable},
            "locked": [k for k in editable if permissions.never(roles[k].base_role, p.key)],
            "owner": p.key not in NOT_IMPLICIT_FOR_OWNER,
        } for p in PERMISSIONS.values()],
        "actions": [{"key": k, "label": v} for k, v in catalog.ACTIONS.items()],
        "rows": [{"id": r.id, "group": r.group, "label": r.label, "scope": r.scope, "own": r.own, "note": r.note,
                  "cells": {a: c.key for a, c in r.cells.items()}} for r in catalog.ROWS],
        "scope_kinds": [{"key": k, "label": v, "code": catalog.SCOPE_NAMES[k]} for k, v in SCOPES.items()],
        "resources": [{"key": r.key, "label": r.label, "kinds": list(r.kinds), "actions": r.actions} for r in RESOURCES.values()],
        # What the owner may choose from, by role.
        "role_kinds": {k: {r.key: list(catalog.offered(r, roles[k].defaults_from)) for r in RESOURCES.values()} for k in editable},
        "scopes": scopes, **places(session, ctx.organization_id),
    }


def places(session: Session, organization_id: str) -> dict:
    """Companies, brands, branches and teams, for the filters."""
    companies = session.execute(select(Company).where(Company.organization_id == organization_id)
                                .order_by(Company.name)).scalars().all()
    branches = session.execute(select(Branch).where(Branch.organization_id == organization_id, Branch.deleted_at.is_(None))
                               .order_by(Branch.created_at)).scalars().all()
    brand_of = {c.id: c.brand for c in companies}
    teams = session.execute(select(StaffTeam).where(StaffTeam.organization_id == organization_id,
                                                    StaffTeam.is_active.is_(True)).order_by(StaffTeam.name)).scalars()
    return {"companies": [{"id": c.id, "name": c.name, "brand": c.brand} for c in companies],
            "brands": sorted({c.brand for c in companies if c.brand}),
            "branches": [{"id": b.id, "name": b.name, "company_id": b.company_id, "brand": brand_of.get(b.company_id),
                          "is_active": b.is_active} for b in branches],
            "teams": [{"id": t.id, "name": t.name, "branch_id": t.branch_id} for t in teams]}


def _check_scope(session: Session, ctx: TenantContext, resource: str, action: str, scope: str | None,
                 branch_ids: list[str] | None, defaults_from: str, within: frozenset[str] | None = None) -> list[str]:
    spec = RESOURCES.get(resource)
    if spec is None or (action and action not in spec.actions):
        raise InvalidRequest("Unknown data", code="unknown_resource")
    if scope is None:
        return []
    if scope not in spec.kinds:
        raise InvalidRequest("This scope does not apply here", code="scope_not_available")
    if scope not in catalog.offered(spec, defaults_from):
        raise Forbidden("Only the owner and the accountants see this widely", code="scope_too_wide")
    if scope != "selected":
        return []
    chosen = sorted(set(branch_ids or ()))
    known = set(session.execute(select(Branch.id).where(Branch.organization_id == ctx.organization_id)).scalars())
    if not chosen or set(chosen) - known:
        raise InvalidRequest("Choose the branches", code="scope_branches_required")
    if within is not None and set(chosen) - within:
        raise Forbidden("The account is not placed in these branches", code="scope_beyond_organization")
    return chosen


def _set_scope(session: Session, ctx: TenantContext, subject_type: str, subject_id: str, resource: str, action: str,
               scope: str | None, branch_ids: list[str], default: str) -> tuple[str, str] | None:
    """Store a scope (None, or for a role the default: nothing kept). Returns the texts before and after, if it changed."""
    row = session.execute(select(DataScope).where(
        DataScope.organization_id == ctx.organization_id, DataScope.subject_type == subject_type,
        DataScope.subject_id == subject_id, DataScope.resource == resource, DataScope.action == action)).scalar_one_or_none()
    old = (row.scope, sorted(b for b in (row.branch_ids or "").split(",") if b)) if row else (default, [])
    new = (scope or default, branch_ids)
    keep = scope is not None and (subject_type == "user" or scope != default)
    if row is not None and not keep:
        session.delete(row)
    elif keep and row is None:
        session.add(DataScope(organization_id=ctx.organization_id, subject_type=subject_type, subject_id=subject_id,
                              resource=resource, action=action, scope=scope, branch_ids=",".join(branch_ids) or None))
    elif keep:
        row.scope, row.branch_ids = scope, ",".join(branch_ids) or None
    session.flush()
    return None if old == new else (_scope_text(session, *old), _scope_text(session, *new))


def _scope_label(resource: str, action: str) -> str:
    spec = RESOURCES[resource]
    return f"Phạm vi dữ liệu: {spec.label}" + (f" ({spec.actions[action]})" if action else "")


def save(session: Session, ctx: TenantContext, *, changes: list[dict] = (), scopes: list[dict] = (),
         reason: str | None = None) -> dict:
    """Permissions [{permission, role, allowed}] and scopes [{role, resource, action, scope, branch_ids}] of roles, all or
    nothing. ``permission`` may also be one of the old keys that covered several. A default is not stored."""
    _only_owner(session, ctx, "Đổi quyền của vai trò")
    for change in changes:
        for key in [change["permission"]] if change["permission"] in PERMISSIONS else catalog.SPLIT.get(change["permission"], ()):
            _set_permission(session, ctx, key, change["role"], bool(change["allowed"]), reason)
        for resource, granted, withdrawn in catalog.SPLIT_SCOPES.get(change["permission"], ()):
            _save_scope(session, ctx, {"role": change["role"], "resource": resource,
                                       "scope": granted if change["allowed"] else withdrawn}, reason)
        if not any(change["permission"] in known for known in (PERMISSIONS, catalog.SPLIT, catalog.SPLIT_SCOPES)):
            raise InvalidRequest(f"Unknown permission {change['permission']}", code="unknown_permission")
    for scope in scopes:
        _save_scope(session, ctx, scope, reason)
    session.commit()
    permissions.clear_cache(session)
    return matrix(session, ctx)


def _editable_role(session: Session, ctx: TenantContext, key: str) -> permissions.Role:
    role = permissions.role_of(session, ctx.organization_id, key)
    if role is None or role.base_role == "owner":
        raise InvalidRequest("The owner's permissions cannot be changed", code="owner_permissions_fixed")
    return role


def _set_permission(session: Session, ctx: TenantContext, key: str, role_key: str, allowed: bool, reason: str | None) -> None:
    role = _editable_role(session, ctx, role_key)
    label = f"{PERMISSIONS[key].group} · {PERMISSIONS[key].label}"
    if allowed and permissions.never(role.base_role, key):
        raise _refused(session, ctx, Forbidden("This role may never have this permission", code="permission_never_allowed",
                                               details={"permission": key, "role": role_key}),
                       kind="permission", target=key, label=label, role=role_key, before=OFF, after=ON, reason=reason)
    row = session.execute(select(RolePermission).where(
        RolePermission.organization_id == ctx.organization_id, RolePermission.role == role_key,
        RolePermission.permission == key)).scalar_one_or_none()
    default = role.defaults_from in PERMISSIONS[key].default
    before = row.allowed if row is not None else default
    if allowed == default:
        if row is not None:
            session.delete(row)
    elif row is None:
        session.add(RolePermission(organization_id=ctx.organization_id, role=role_key, permission=key, allowed=allowed))
    else:
        row.allowed = allowed
    session.flush()
    if before != allowed:
        _log(session, ctx, kind="permission", target=key, label=label, role=role_key, before=ON if before else OFF,
             after=ON if allowed else OFF, reason=reason)


def _save_scope(session: Session, ctx: TenantContext, change: dict, reason: str | None) -> None:
    role = _editable_role(session, ctx, change["role"])
    resource, action = change["resource"], change.get("action") or ""
    chosen = _check_scope(session, ctx, resource, action, change["scope"], change.get("branch_ids"), role.defaults_from)
    changed = _set_scope(session, ctx, "role", role.key, resource, action, change["scope"], chosen,
                         permissions.default_scope(resource, action, role.defaults_from))
    if changed:
        _log(session, ctx, kind="scope", target=f"{resource}:{action}", label=_scope_label(resource, action), role=role.key,
             before=changed[0], after=changed[1], reason=reason)


def reset(session: Session, ctx: TenantContext, role: str | None = None, reason: str | None = None) -> dict:
    """One role, or every role, back to the defaults (exceptions of single accounts stay). Each step is in the log."""
    _only_owner(session, ctx, "Khôi phục quyền mặc định")
    if role is not None:
        _editable_role(session, ctx, role)
    reason = reason or "Khôi phục mặc định"
    rows = session.execute(select(RolePermission).where(RolePermission.organization_id == ctx.organization_id)).scalars().all()
    for row in rows:
        if role is not None and row.role != role:
            continue
        found = permissions.role_of(session, ctx.organization_id, row.role)
        if row.permission in PERMISSIONS and found is not None:
            _set_permission(session, ctx, row.permission, row.role, found.defaults_from in PERMISSIONS[row.permission].default,
                            reason)
        elif role is None:
            session.delete(row)
    for row in session.execute(select(DataScope).where(
            DataScope.organization_id == ctx.organization_id, DataScope.subject_type == "role")).scalars().all():
        if role is None or row.subject_id == role:
            _save_scope(session, ctx, {"role": row.subject_id, "resource": row.resource, "action": row.action, "scope": None}, reason)
    session.commit()
    permissions.clear_cache(session)
    return matrix(session, ctx)


# --------------------------------------------------------------------------- one account


def _teams_of(session: Session, organization_id: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    teams = {t.id: t for t in session.execute(select(StaffTeam).where(
        StaffTeam.organization_id == organization_id, StaffTeam.is_active.is_(True))).scalars()}
    for team_id, employee_id in session.execute(select(StaffTeamMember.team_id, StaffTeamMember.employee_id)
                                                .where(StaffTeamMember.team_id.in_(teams))):
        team = teams[team_id]
        out.setdefault(employee_id, []).append({"id": team.id, "name": team.name, "leads": team.lead_employee_id == employee_id})
    return out


def accounts(session: Session, ctx: TenantContext) -> list[dict]:
    permissions.require(session, ctx, "permissions.view")
    people = {e.user_id: e for e in session.execute(select(Employee).where(
        Employee.organization_id == ctx.organization_id, Employee.user_id.is_not(None))).scalars()}
    users = {u.id: u for u in session.execute(select(User).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == ctx.organization_id)).scalars()}
    exceptions = dict(session.execute(select(UserPermission.user_id, func.count()).where(
        UserPermission.organization_id == ctx.organization_id).group_by(UserPermission.user_id)).all())
    teams = _teams_of(session, ctx.organization_id)
    names = {r["key"]: r["name"] for r in roles_out(session, ctx)}
    out = []
    for membership, context in _accounts(session, ctx.organization_id):
        user, employee = users[membership.user_id], people.get(membership.user_id)
        out.append({
            "user_id": user.id, "email": user.email, "full_name": user.full_name, "status": membership.status,
            "base_role": membership.role, "profile": context.profile, "profile_name": names.get(context.profile, context.profile),
            "access_role": membership.access_role, "org_scope": "all" if membership.role == "owner" else membership.org_scope,
            "scope_ref": membership.scope_ref,
            "branch_ids": None if context.branch_ids is None else sorted(context.branch_ids),
            "employee_id": employee.id if employee else None, "employee_code": employee.code if employee else None,
            "department": employee.department if employee else None, "job_title": employee.job_title if employee else None,
            "teams": teams.get(employee.id, []) if employee else [], "exceptions": exceptions.get(user.id, 0),
        })
    return sorted(out, key=lambda a: (a["base_role"] != "owner", a["full_name"]))


def _membership(session: Session, ctx: TenantContext, user_id: str) -> tuple[Membership, User]:
    membership = session.execute(select(Membership).where(
        Membership.organization_id == ctx.organization_id, Membership.user_id == user_id)).scalar_one_or_none()
    if membership is None:
        raise NotFound("Account not found")
    return membership, session.get(User, user_id)


def account(session: Session, ctx: TenantContext, user_id: str) -> dict:
    """What the role gives, the exceptions, and what it comes to in the end, as the server will answer."""
    permissions.require(session, ctx, "permissions.view")
    membership, _ = _membership(session, ctx, user_id)
    context = permissions.context_of(session, membership)
    owner = membership.role == "owner"
    mine = None if owner else permissions.access(session, context)
    reasons = {p.permission: p.reason for p in session.execute(select(UserPermission).where(
        UserPermission.organization_id == ctx.organization_id, UserPermission.user_id == user_id)).scalars()}
    scopes = []
    for resource in RESOURCES.values():
        for action in ("", *resource.actions):
            inherited = None if owner else mine.role_scopes.get((resource.key, action)) or permissions.ScopeChoice(
                permissions.default_scope(resource.key, action, mine.role.defaults_from))
            own = None if owner else mine.user_scopes.get((resource.key, action))
            final = own or inherited
            scopes.append({
                "resource": resource.key, "action": action, "label": _scope_label(resource.key, action).removeprefix("Phạm vi dữ liệu: "),
                "inherited": inherited.scope if inherited else "all", "exception": own.scope if own else None,
                "branch_ids": sorted(final.branch_ids or ()) if final else [], "effective": final.scope if final else "all"})
    return {
        **next(a for a in accounts(session, ctx) if a["user_id"] == user_id),
        "permissions": {key: {
            "inherited": key in PERMISSIONS and (owner and key not in NOT_IMPLICIT_FOR_OWNER or bool(mine and key in mine.inherited)),
            "exception": mine.exceptions.get(key) if mine else None, "reason": reasons.get(key),
            "effective": permissions.has(session, context, key),
            "locked": owner or permissions.never(membership.role, key)} for key in PERMISSIONS},
        "scopes": scopes, "can_edit": ctx.role == "owner" and not owner,
        "roles": [r for r in roles_out(session, ctx) if r["base_role"] == membership.role and r["is_active"]],
    }


def save_account(session: Session, ctx: TenantContext, user_id: str, *, reason: str, access_role: str | None = None,
                 org_scope: str | None = None, scope_ref: str | None = None, branch_ids: list[str] | None = None,
                 exceptions: list[dict] = (), scopes: list[dict] = ()) -> dict:
    """The business role, the branches, the exceptions and the scopes of one account, all or nothing, with a reason."""
    _only_owner(session, ctx, "Đổi quyền của một tài khoản")
    membership, user = _membership(session, ctx, user_id)
    if membership.role == "owner":
        raise InvalidRequest("The owner's permissions cannot be changed", code="owner_permissions_fixed")
    reason = " ".join(reason.split())
    if len(reason) < 3:
        raise InvalidRequest("Say why", code="reason_required")
    line = {"user": user, "reason": reason}
    before = permissions.context_of(session, membership)
    if access_role is not None and (access_role or None) != membership.access_role:
        if access_role:
            role = permissions.role_of(session, ctx.organization_id, access_role)
            stored = _custom(session, ctx.organization_id).get(access_role)
            if role is None or role.base_role != membership.role or (stored is not None and not stored.is_active):
                raise InvalidRequest("This role is not made from the account's base role", code="role_other_base")
        membership.access_role = access_role or None
        session.flush()
        after = permissions.context_of(session, membership)
        _log(session, ctx, kind="account", target="access_role", label="Vai trò của tài khoản", role=after.profile,
             before=permissions.role_name(session, ctx.organization_id, before.profile),
             after=permissions.role_name(session, ctx.organization_id, after.profile), **line)
    if org_scope is not None:
        _place(session, ctx, membership, org_scope, scope_ref, branch_ids or [], line)
    context = permissions.context_of(session, membership)
    role = permissions.role_of(session, ctx.organization_id, context.profile)
    rows = {p.permission: p for p in session.execute(select(UserPermission).where(
        UserPermission.organization_id == ctx.organization_id, UserPermission.user_id == user_id)).scalars()}
    inherited = permissions.allowed_for(session, ctx.organization_id, role.key)
    for change in exceptions:
        key, allowed = change["permission"], change["allowed"]
        if key not in PERMISSIONS:
            raise InvalidRequest(f"Unknown permission {key}", code="unknown_permission")
        label = f"{PERMISSIONS[key].group} · {PERMISSIONS[key].label}"
        row = rows.get(key)
        was = row.allowed if row else key in inherited
        if allowed and permissions.never(membership.role, key):
            raise _refused(session, ctx, Forbidden("This account may never have this permission", code="permission_never_allowed",
                                                   details={"permission": key}), kind="permission", target=key, label=label,
                           role=role.key, before=OFF, after=ON, user=session.get(User, user_id), reason=reason)
        if allowed is None:
            if row is not None:
                session.delete(row)
        elif row is None:
            session.add(UserPermission(organization_id=ctx.organization_id, user_id=user_id, permission=key, allowed=allowed,
                                       reason=reason, created_by_user_id=ctx.user_id))
        else:
            row.allowed, row.reason, row.created_by_user_id, row.created_at = allowed, reason, ctx.user_id, timeutil.now()
        now = (key in inherited) if allowed is None else allowed
        if (row.allowed if row and allowed is None else None) is not None or was != now or (row is None and allowed is not None):
            suffix = " (theo vai trò)" if allowed is None else " (ngoại lệ)"
            _log(session, ctx, kind="permission", target=key, label=label, role=role.key, before=ON if was else OFF,
                 after=(ON if now else OFF) + suffix, **line)
    for change in scopes:
        resource, action = change["resource"], change.get("action") or ""
        chosen = _check_scope(session, ctx, resource, action, change["scope"], change.get("branch_ids"), role.defaults_from,
                              context.branch_ids)
        found = permissions.scope_choices(session, ctx.organization_id, "role", role.key, role.defaults_from).get((resource, action))
        default = found.scope if found else permissions.default_scope(resource, action, role.defaults_from)
        changed = _set_scope(session, ctx, "user", user_id, resource, action, change["scope"], chosen, default)
        if changed:
            _log(session, ctx, kind="scope", target=f"{resource}:{action}", label=_scope_label(resource, action), role=role.key,
                 before=changed[0], after=changed[1], **line)
    session.commit()
    permissions.clear_cache(session)
    return account(session, ctx, user_id)


def _place(session: Session, ctx: TenantContext, membership: Membership, org_scope: str, scope_ref: str | None,
           branch_ids: list[str], line: dict) -> None:
    def text(m: Membership) -> str:
        if m.org_scope == "all":
            return ORG_SCOPES["all"]
        if m.org_scope in ("company", "brand"):
            company = session.get(Company, m.scope_ref) if m.org_scope == "company" else None
            return f"{ORG_SCOPES[m.org_scope]}: {company.name if company else m.scope_ref}"
        ids = permissions.context_of(session, m).branch_ids or ()
        names = session.execute(select(Branch.name).where(Branch.id.in_(ids)).order_by(Branch.name)).scalars().all()
        return f"Cơ sở: {', '.join(names) or 'chưa giao'}"

    known = places(session, ctx.organization_id)
    before = text(membership)
    if org_scope == "company" and scope_ref not in {c["id"] for c in known["companies"]} or \
            org_scope == "brand" and scope_ref not in known["brands"]:
        raise InvalidRequest("Choose the company or the brand", code="scope_ref_required")
    chosen = sorted(set(branch_ids)) if org_scope == "branches" else []
    if set(chosen) - {b["id"] for b in known["branches"]}:
        raise NotFound("Branch not found")
    if org_scope != "branches":
        role = permissions.role_of(session, ctx.organization_id, permissions.context_of(session, membership).profile)
        if role.defaults_from not in catalog.WIDE_ROLES:
            raise Forbidden("Give this account its branches by name", code="org_scope_too_wide")
    membership.org_scope = org_scope
    membership.scope_ref = scope_ref if org_scope in ("company", "brand") else None
    session.execute(delete(MembershipBranch).where(MembershipBranch.membership_id == membership.id))
    membership.branch_id = chosen[0] if chosen else None
    session.flush()
    for branch_id in chosen[1:]:
        session.add(MembershipBranch(membership_id=membership.id, branch_id=branch_id))
    session.flush()
    after = text(membership)
    if before != after:
        _log(session, ctx, kind="account", target="org_scope", label="Phạm vi tổ chức của tài khoản", before=before, after=after,
             **line)
