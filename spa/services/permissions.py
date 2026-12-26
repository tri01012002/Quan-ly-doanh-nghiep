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
                        "assistant", "cashier", "chief_accountant")),
    "customers.edit": ("Thêm, sửa khách hàng; ghi chú chăm sóc; đổi trạng thái", "Khách hàng",
                       ("manager", "receptionist", "telesale", "accountant", "chief_accountant")),
    "customers.assign": ("Giao khách cho người phụ trách, đổi chi nhánh của khách", "Khách hàng",
                         ("manager", "receptionist")),
    # Excel nghiệp vụ kế toán, Phân quyền "Xem thông tin khách hàng": thu ngân, kế toán, kế toán trưởng "Có".
    "customers.contact": ("Xem số điện thoại, email, ngày sinh, ghi chú của khách (không có: chỉ thấy số đã che)",
                          "Khách hàng", ("manager", "receptionist", "telesale", "doctor", "cashier", "accountant",
                                         "chief_accountant")),
    "customers.export": ("Tải danh sách khách hàng (CSV)", "Khách hàng", ("manager",)),
    "customers.merge": ("Xem danh sách nghi trùng, duyệt gộp hồ sơ khách", "Khách hàng", ("manager",)),
    "customers.delete": ("Xóa (ẩn) và phục hồi hồ sơ khách", "Khách hàng", ("manager",)),
    "customers.all_branches": ("Thấy khách của mọi chi nhánh (tài khoản không bị giới hạn chi nhánh)", "Khách hàng",
                               ("manager", "receptionist", "telesale", "doctor", "marketing", "accountant", "cashier",
                                "chief_accountant")),
    "customers.collaborator": ("Gắn, đổi mã CTV (cộng tác viên) giới thiệu khách", "Khách hàng",
                               ("manager", "receptionist", "accountant", "chief_accountant")),
    "reports.export": ("Tải báo cáo (hoa hồng, chấm công…) ra file", "Báo cáo",
                       ("manager", "accountant", "chief_accountant")),
    # Accounting (Excel "Nghiệp vụ kế toán", sheet Phân quyền): "Có" = given by default, "Theo quyền" /
    # "Không mặc định" = not given but the owner may grant it, "Không" = never (see NEVER below).
    "revenue.record": ("Ghi nhận doanh thu: số tiền thu, giảm giá, nhân viên tư vấn / thực hiện / giới thiệu / phụ tá "
                       "và tỷ lệ chia", "Kế toán", ("manager", "receptionist", "accountant", "chief_accountant")),
    "payments.collect": ("Thu tiền (tiền mặt, chuyển khoản, thẻ, đặt cọc, tạm ứng), tạo và in phiếu thu, chốt két",
                         "Kế toán", ("cashier", "accountant", "chief_accountant")),
    "refunds.request": ("Lập phiếu hoàn tiền (chờ phê duyệt)", "Kế toán", ("accountant", "chief_accountant")),
    "refunds.approve": ("Phê duyệt hoàn tiền", "Kế toán", ("chief_accountant",)),
    "commissions.configure": ("Cấu hình chính sách hoa hồng (tỷ lệ, cách tính, ngày hiệu lực)", "Kế toán",
                              ("chief_accountant",)),
    "reports.accounting": ("Xem báo cáo kế toán: doanh thu ngày / tháng, theo nhân viên, theo CTV, hoa hồng, công nợ, "
                           "lãi lỗ", "Kế toán", ("manager", "accountant", "chief_accountant")),
    # Yêu cầu bổ sung 22/12/2026 (TC-KT-036, 037): khóa sổ theo kỳ và lịch sử thao tác cho vai trò kế toán.
    "books.lock": ("Khóa sổ kế toán: chốt kỳ, không sửa được tiền và hàng của các ngày đã chốt", "Kế toán",
                   ("accountant", "chief_accountant")),
    # Not in the Excel matrix: kept as it was (owner, managers, accountants), plus the chief accountant.
    "commissions.close": ("Chốt bảng hoa hồng tháng (không đổi theo tỷ lệ mới nữa)", "Kế toán",
                          ("manager", "accountant", "chief_accountant")),
    "audit.view": ("Xem lịch sử thao tác (ai sửa gì, lúc nào)", "Kế toán", ("accountant", "chief_accountant")),
    # Phân hệ công & hoa hồng (yêu cầu bổ sung 22/12/2026): kế toán quản lý bảng công, chốt (xác nhận) bảng tổng hợp,
    # theo dõi thanh toán, điều chỉnh (có lý do, tháng chưa chốt); quản lý / kế toán trưởng duyệt; mở lại tháng đã
    # chốt theo quyền riêng.
    "timesheet.manage": ("Kiểm tra, sửa bảng công (ngày công, nửa công, loại nghỉ), bắt buộc ghi lý do", "Kế toán",
                         ("accountant", "chief_accountant")),
    "commissions.approve": ("Duyệt hoặc trả lại bảng tổng hợp công & hoa hồng đã chốt", "Kế toán",
                            ("manager", "chief_accountant")),
    "commissions.pay": ("Ghi nhận đã thanh toán hoa hồng cho nhân viên / CTV", "Kế toán",
                        ("accountant", "chief_accountant")),
    "commissions.adjust": ("Điều chỉnh hoa hồng (cộng / trừ, bắt buộc lý do) trong tháng chưa chốt", "Kế toán",
                           ("accountant", "chief_accountant")),
    "commissions.reopen": ("Mở lại tháng hoa hồng đã chốt (bắt buộc lý do, lưu lịch sử; không mở khi đã trả)", "Kế toán",
                           ("chief_accountant",)),
    "collaborators.manage": ("Quản lý cộng tác viên: thêm, sửa, khóa CTV và mã giới thiệu", "Khách hàng",
                             ("manager", "accountant", "chief_accountant")),
    # Test nghiệm thu Điều 2-17.
    "staff.manage": ("Thêm, sửa nhân viên và tạo tài khoản cho nhân viên cấp dưới (trong phạm vi chi nhánh của mình)",
                     "Quản trị", ()),
    "automation.manage": ("Xem, tạm dừng, chạy lại các quy trình tự động", "Quản trị", ("manager",)),
    "tickets.manage": ("Theo dõi nghiệm thu: lỗi, yêu cầu thay đổi, bàn giao, sự cố", "Quản trị", ("manager",)),
    "tickets.approve": ("Duyệt yêu cầu thay đổi, xác nhận nghiệm thu", "Quản trị", ()),
    # Yêu cầu 26/12/2026: chủ spa thấy mọi khách, quản lý thấy khách của cơ sở mình, nhân viên chỉ thấy khách của mình.
    "customers.everyone": ("Xem mọi khách của cơ sở (không có: chỉ khách mình được giao, mình làm dịch vụ hoặc mình mang về)",
                           "Khách hàng", ("manager",)),
    "customers.money": ("Thấy thêm khách đã có lịch hẹn, phiếu thu hoặc kế hoạch ở cơ sở, để thu tiền và đối soát",
                        "Khách hàng", ("cashier", "accountant", "chief_accountant")),
    "stock.value": ("Xem giá vốn và tổng giá trị tồn kho", "Kế toán", ("manager", "accountant", "chief_accountant")),
    # Hợp đồng Điều 2.9, 5, 9, 10: chỉ tiêu KPI, chăm sóc khách, nội dung truyền thông, trợ lý nội bộ.
    "kpi.propose": ("Lập chỉ tiêu KPI theo tháng (chủ spa duyệt mới có hiệu lực)", "Báo cáo", ("manager",)),
    "care.view_all": ("Xem nhiệm vụ chăm sóc và hiệu quả telesales của mọi người (không có: chỉ thấy của mình)",
                      "Khách hàng", ("manager",)),
    "marketing.manage": ("Lập kế hoạch truyền thông, soạn nội dung, trang đăng ký, nhập kết quả, xử lý bình luận",
                         "Truyền thông", ("manager", "marketing")),
    "marketing.approve": ("Phê duyệt kế hoạch truyền thông và nội dung trước khi xuất bản", "Truyền thông", ("manager",)),
    "marketing.review": ("Kiểm duyệt chuyên môn nội dung y khoa (Điều 9.4)", "Truyền thông", ("doctor",)),
    "assistant.use": ("Hỏi trợ lý AI nội bộ (chỉ trả lời trong phạm vi dữ liệu được xem)", "Báo cáo",
                      ("manager", "receptionist", "telesale", "technician", "doctor", "marketing", "accountant",
                       "assistant", "cashier", "chief_accountant")),
    "security.view": ("Xem nhật ký truy cập dữ liệu khách và cảnh báo bảo mật", "Bảo mật", ()),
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
# The same goes for checking medical content before it is published.
NOT_IMPLICIT_FOR_OWNER = {"records.clinical", "marketing.review"}
# "Không" in the Excel matrix: the owner cannot grant these to that role either.
NEVER: dict[str, tuple[str, ...]] = {
    "refunds.request": ("cashier", "manager", "receptionist"),
    "refunds.approve": ("cashier", "manager", "receptionist"),
    "commissions.configure": ("cashier", "receptionist"),
    "books.lock": ("cashier", "manager", "receptionist"),
    "audit.view": ("receptionist",),
    # Who handles money at the desk or books customers does not approve or adjust commission.
    "commissions.approve": ("cashier", "receptionist"),
    "commissions.adjust": ("cashier", "receptionist"),
    "commissions.reopen": ("cashier", "receptionist"),
    # Medical content is checked by someone with the professional qualification.
    "marketing.review": ("manager", "receptionist", "telesale", "technician", "marketing", "accountant", "assistant",
                         "cashier", "chief_accountant"),
}
# What spas that existed before these permissions could already do: the migration (0031) stores these as
# overrides for them, so nobody loses a daily task on upgrade. New spas start from the Excel defaults.
LEGACY_GRANTS: tuple[tuple[str, str], ...] = (
    ("manager", "payments.collect"), ("receptionist", "payments.collect"),
    ("manager", "audit.view"), ("accountant", "refunds.approve"),
)


def never(role: str, permission: str) -> bool:
    return role in NEVER.get(permission, ())


def grant_legacy(session: Session, organization_id: str) -> None:
    """Store LEGACY_GRANTS for one spa (what migration 0031 does for spas that already exist)."""
    existing = _overrides(session, organization_id)
    for role, key in LEGACY_GRANTS:
        if (role, key) not in existing:
            session.add(RolePermission(organization_id=organization_id, role=role, permission=key, allowed=True))
    session.commit()
    session.info.pop("permissions_cache", None)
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
        if never(role, key):
            continue
        if overrides.get((role, key), role in defaults):
            result.add(key)
    return result


def roles_with(session: Session, organization_id: str, permission: str, *, among: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(r for r in among if permission in allowed_for(session, organization_id, r))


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
    ctx.require("owner", "manager", "chief_accountant")
    overrides = _overrides(session, ctx.organization_id)
    items = []
    for key, (label, group, defaults) in PERMISSIONS.items():
        roles = {role: not never(role, key) and overrides.get((role, key), role in defaults) for role in EDITABLE_ROLES}
        items.append({"key": key, "label": label, "group": group, "roles": roles,
                      "defaults": {role: role in defaults for role in EDITABLE_ROLES},
                      "locked": [role for role in EDITABLE_ROLES if never(role, key)]})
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
        if allowed and never(role, key):
            raise Forbidden("This role may never have this permission", code="permission_never_allowed",
                            details={"permission": key, "role": role})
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

