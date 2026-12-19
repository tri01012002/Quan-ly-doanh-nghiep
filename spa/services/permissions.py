"""Role permissions the owner can adjust (Cấu hình > Phân quyền).

Each permission has a default set of roles. The owner may grant or withdraw it per role; only the
differences are stored (``role_permissions``). The owner always has every permission and cannot be
edited. Branch scope is separate: an account limited to a branch only ever acts on that branch.

Permissions are checked on the server for every request (the web app only hides what you cannot use),
so calling an API or an export URL directly gives the same answer as the screen.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa.errors import Forbidden, InvalidRequest
from spa.models import RolePermission
from spa.models.org import ROLES
from spa.tenancy import TenantContext

# key -> (label, group, default roles besides the owner)
PERMISSIONS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "customers.view": ("Xem danh sách và hồ sơ khách hàng", "Khách hàng",
                       ("manager", "receptionist", "telesale", "technician", "doctor", "marketing", "accountant",
                        "assistant")),
    "customers.edit": ("Thêm, sửa khách hàng; ghi chú chăm sóc; đổi trạng thái", "Khách hàng",
                       ("manager", "receptionist", "telesale")),
    "customers.assign": ("Giao khách cho người phụ trách, đổi chi nhánh của khách", "Khách hàng",
                         ("manager", "receptionist")),
    "customers.contact": ("Xem số điện thoại, email, ngày sinh, ghi chú của khách (không có: chỉ thấy số đã che)",
                          "Khách hàng", ("manager", "receptionist", "telesale", "doctor")),
    "customers.export": ("Tải danh sách khách hàng (CSV)", "Khách hàng", ("manager",)),
    "customers.merge": ("Xem danh sách nghi trùng, duyệt gộp hồ sơ khách", "Khách hàng", ("manager",)),
    "customers.delete": ("Xóa (ẩn) và phục hồi hồ sơ khách", "Khách hàng", ("manager",)),
    "customers.all_branches": ("Thấy khách của mọi chi nhánh (tài khoản không bị giới hạn chi nhánh)", "Khách hàng",
                               ("manager", "receptionist", "telesale", "doctor", "marketing", "accountant")),
    "reports.export": ("Tải báo cáo (hoa hồng, chấm công…) ra file", "Báo cáo", ("manager", "accountant")),
    "records.view": ("Xem hồ sơ dịch vụ / điều trị và lịch tái khám", "Hồ sơ dịch vụ",
                     ("manager", "receptionist", "technician", "doctor", "assistant")),
    "records.edit": ("Mở hồ sơ, ghi buổi làm, ghi chú, chuyển người phụ trách, hẹn tái khám", "Hồ sơ dịch vụ",
                     ("manager", "receptionist", "technician", "doctor", "assistant")),
    "records.clinical": ("Ghi chẩn đoán, chỉ định, chống chỉ định, phác đồ; đóng hồ sơ (quyết định chuyên môn)",
                         "Hồ sơ dịch vụ", ("doctor",)),
    "records.files": ("Xem, tải lên tệp đính kèm hồ sơ (phim, ảnh trước/sau, cam kết)", "Hồ sơ dịch vụ",
                      ("manager", "technician", "doctor", "assistant")),
}
# Professional decisions are not the owner's by right: an owner who is not a doctor does not sign a diagnosis.
# The owner has it only when their account is linked to an employee in the doctors' department.
NOT_IMPLICIT_FOR_OWNER = {"records.clinical"}
EDITABLE_ROLES = tuple(r for r in ROLES if r != "owner")


def _overrides(session: Session, organization_id: str) -> dict[tuple[str, str], bool]:
    rows = session.execute(select(RolePermission).where(RolePermission.organization_id == organization_id)).scalars()
    return {(r.role, r.permission): r.allowed for r in rows}


def allowed_for(session: Session, organization_id: str, role: str) -> set[str]:
    if role == "owner":
        return set(PERMISSIONS) - NOT_IMPLICIT_FOR_OWNER
    overrides = _overrides(session, organization_id)
    result = set()
    for key, (_, _, defaults) in PERMISSIONS.items():
        if overrides.get((role, key), role in defaults):
            result.add(key)
    return result


def has(session: Session, ctx: TenantContext, permission: str) -> bool:
    if permission not in PERMISSIONS:
        raise KeyError(permission)
    if ctx.role == "owner" and permission in NOT_IMPLICIT_FOR_OWNER:
        return _owner_is_doctor(session, ctx)
    if ctx.role == "owner" or ctx.user_id in (None, "system"):
        return True  # owner, and internal contexts (AI assistant, background jobs)
    cache = session.info.setdefault("permissions_cache", {})
    key = (ctx.organization_id, ctx.role)
    if key not in cache:
        cache[key] = allowed_for(session, ctx.organization_id, ctx.role)
    return permission in cache[key]


def _owner_is_doctor(session: Session, ctx: TenantContext) -> bool:
    if not ctx.employee_id:
        return False
    from spa.models import Employee  # noqa: PLC0415

    employee = session.get(Employee, ctx.employee_id)
    return employee is not None and employee.department == "doctor"


def require(session: Session, ctx: TenantContext, permission: str) -> None:
    if not has(session, ctx, permission):
        raise Forbidden("Your role does not have this permission", code="permission_denied",
                        details={"permission": permission})


def matrix(session: Session, ctx: TenantContext) -> dict:
    """Every permission and which roles have it. Owners and managers may look; only the owner changes it."""
    ctx.require("owner", "manager")
    overrides = _overrides(session, ctx.organization_id)
    items = []
    for key, (label, group, defaults) in PERMISSIONS.items():
        roles = {role: overrides.get((role, key), role in defaults) for role in EDITABLE_ROLES}
        items.append({"key": key, "label": label, "group": group, "roles": roles,
                      "defaults": {role: role in defaults for role in EDITABLE_ROLES}})
    return {"roles": list(EDITABLE_ROLES), "permissions": items}


def set_matrix(session: Session, ctx: TenantContext, changes: list[dict]) -> dict:
    """Apply [{permission, role, allowed}]. A value equal to the default removes the override."""
    ctx.require_settings_editor()
    for change in changes:
        key, role, allowed = change["permission"], change["role"], bool(change["allowed"])
        if key not in PERMISSIONS:
            raise InvalidRequest(f"Unknown permission {key}", code="unknown_permission")
        if role not in EDITABLE_ROLES:
            raise InvalidRequest("The owner's permissions cannot be changed", code="owner_permissions_fixed")
        row = session.execute(select(RolePermission).where(
            RolePermission.organization_id == ctx.organization_id, RolePermission.role == role,
            RolePermission.permission == key,
        )).scalar_one_or_none()
        default = role in PERMISSIONS[key][2]
        if allowed == default:
            if row is not None:
                session.delete(row)
        elif row is None:
            session.add(RolePermission(organization_id=ctx.organization_id, role=role, permission=key, allowed=allowed))
        else:
            row.allowed = allowed
    session.commit()
    session.info.pop("permissions_cache", None)
    return matrix(session, ctx)


def reset(session: Session, ctx: TenantContext) -> dict:
    ctx.require_settings_editor()
    rows = session.execute(select(RolePermission).where(RolePermission.organization_id == ctx.organization_id)).scalars()
    for row in rows:
        session.delete(row)  # one by one so each removal is in the change log
    session.commit()
    session.info.pop("permissions_cache", None)
    return matrix(session, ctx)

