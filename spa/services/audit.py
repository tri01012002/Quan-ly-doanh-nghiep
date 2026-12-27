"""Configuration change log.

Every create/update/delete of a configuration record (prices, services, rooms and machines,
staff, skills, shifts, logins, chat channels, AI knowledge, spa and branch details) is written
to ``config_changes`` in the same transaction, by a ``before_flush`` hook: a new settings screen
or script cannot forget to log. Who did it comes from the request's tenant context
(``set_actor``); changes without one (setup, scripts, background jobs) are logged as the system.

Collections replaced with bulk statements (an employee's skills, a service's room/machine
needs) bypass the hook and are logged explicitly with ``note``.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from sqlalchemy import event, inspect, or_, select
from sqlalchemy.orm import Session

from spa.db import new_id
from spa.models import (
    AiCampaign,
    AiSettings,
    AccountingConnection,
    AssignmentRule,
    AttendanceDevice,
    Branch,
    BusinessModelConfig,
    CallAccount,
    CallAgent,
    CallGuide,
    CallScript,
    CareSetting,
    CategoryLead,
    Certification,
    ChannelAccount,
    CommissionAdjustment,
    CommissionPayout,
    CommissionPeriod,
    CommissionRule,
    Company,
    ConfigChange,
    Customer,
    CustomerMergeRequest,
    DeviceUser,
    DiscountRequest,
    Employee,
    EmployeePay,
    InvoiceSetting,
    KnowledgeArticle,
    KpiTarget,
    LandingPage,
    MarketingCampaign,
    Membership,
    MetricApproval,
    Organization,
    Payment,
    PayrollPeriod,
    PayrollSetting,
    RecallRule,
    RefundRequest,
    ReportRecipient,
    Resource,
    RolePermission,
    SecuritySetting,
    Service,
    ServicePackage,
    Shift,
    TreatmentPlan,
    User,
)
from spa.models.catalog import CATEGORY_LABELS
from spa.tenancy import TenantContext

_ACTOR = "audit_actor"
# Bookkeeping a device updates on every request: not a configuration change.
DEVICE_STATUS = {"last_seen_at", "last_seen_ip", "rejected_count", "last_rejected_ip", "attlog_stamp"}
# Login bookkeeping changed by the user themself on every sign-in: not a configuration change.
LOGIN_STATUS = {"mfa_last_step", "token_version", "password_changed_at"}
# Bookkeeping of the accounting sync run, not a configuration change.
SYNC_STATUS = {"sync_lock_until", "last_run_at"}
# How often the AI was used today.
AI_COUNT = {"used_on", "used_count"}
# Whose turn it is in an assignment rule moves with every new customer.
TURN = {"position"}
SKIP = ({"id", "organization_id", "created_at", "updated_at", "scope_key", "last_activity_at"} | DEVICE_STATUS | LOGIN_STATUS
        | SYNC_STATUS | AI_COUNT | TURN)
SECRET = {"password_hash": "password", "access_token": "access_token", "signing_secret": "signing_secret",
          "api_key_secret": "api_key_secret", "webhook_key": "webhook_key", "certificate_p12": "certificate",
          "certificate_password": "certificate_password", "api_key": "api_key", "mfa_secret": "mfa_secret"}
CHANGED = "(đã đổi)"

# entity type shown in the log -> model
TRACKED: dict[type, str] = {
    Organization: "organization",
    Branch: "branch",
    Service: "service",
    ServicePackage: "service_package",
    Resource: "resource",
    Employee: "employee",
    Certification: "certification",
    Shift: "shift",
    Membership: "account",
    User: "account",
    ChannelAccount: "channel",
    KnowledgeArticle: "knowledge",
    CommissionRule: "commission_rule",
    CommissionPeriod: "commission_month",
    CommissionAdjustment: "commission_adjustment",
    CommissionPayout: "commission_payout",
    ReportRecipient: "report_recipient",
    CallAccount: "call_account",
    CallAgent: "call_agent",
    CallScript: "call_script",
    AttendanceDevice: "attendance_device",
    DeviceUser: "attendance_device_user",
    InvoiceSetting: "invoice_settings",
    RolePermission: "permission",
    AccountingConnection: "accounting_connection",
    Customer: "customer",
    CustomerMergeRequest: "customer_merge",
    RefundRequest: "refund_request",
    BusinessModelConfig: "business_model",
    TreatmentPlan: "quote",
    Payment: "payment",
    RecallRule: "recall_rule",
    AiSettings: "ai_settings",
    AiCampaign: "ai_campaign",
    CategoryLead: "category_lead",
    EmployeePay: "employee_pay",
    PayrollSetting: "payroll_settings",
    PayrollPeriod: "payroll_month",
    Company: "company",
    KpiTarget: "kpi_target",
    MetricApproval: "metric_approval",
    DiscountRequest: "discount_request",
    CareSetting: "care_settings",
    AssignmentRule: "assignment_rule",
    CallGuide: "call_guide",
    SecuritySetting: "security_settings",
    MarketingCampaign: "campaign",
    LandingPage: "landing_page",
}
# Pay is confidential: only the owner sees these changes in the log.
OWNER_ONLY_TYPES = ("employee_pay", "payroll_settings", "payroll_month", "security_settings")
# Changes a branch-limited manager may see besides their own branch's: shared by all branches.
SHARED_TYPES = ("organization", "service", "service_package", "knowledge", "invoice_settings", "recall_rule", "permission",
                "accounting_connection", "company", "care_settings", "assignment_rule", "call_guide", "metric_approval")


def set_actor(session: Session, ctx: TenantContext) -> None:
    """Attribute this session's configuration changes to the signed-in user."""
    session.info[_ACTOR] = (ctx.user_id, ctx.organization_id)


def _plain(value: Any) -> Any:
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value


def _value(obj, key: str, value: Any) -> Any:
    if key in SECRET:
        return CHANGED if value else None
    if key == "config_json" and isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return _plain(value)


def _label(session: Session, obj) -> str:
    if isinstance(obj, Service):
        return f"{obj.name} ({obj.code})"
    if isinstance(obj, Employee):
        return obj.full_name
    if isinstance(obj, Shift | Certification):
        employee = session.get(Employee, obj.employee_id)
        who = employee.full_name if employee else "?"
        return f"{obj.name} · {who}" if isinstance(obj, Certification) else who
    if isinstance(obj, Membership):
        user = session.get(User, obj.user_id)
        return f"{user.full_name} ({user.email})" if user else obj.user_id
    if isinstance(obj, User):
        return f"{obj.full_name} ({obj.email})"
    if isinstance(obj, ChannelAccount):
        return f"{obj.display_name} ({obj.channel})"
    if isinstance(obj, KnowledgeArticle):
        return obj.title
    if isinstance(obj, CommissionRule):
        from spa.models.commission import ROLE_LABELS  # noqa: PLC0415

        role = ROLE_LABELS.get(obj.role, obj.role)
        if obj.effective_from and obj.effective_from.year > 2000:
            role += f" (từ {obj.effective_from:%d/%m/%Y})"
        from spa.models.commission import STATUS_LABELS  # noqa: PLC0415

        service = session.get(Service, obj.service_id) if obj.service_id else None
        employee = session.get(Employee, obj.employee_id) if obj.employee_id else None
        scope = service.name if service else f"nhóm {obj.service_group}" if obj.service_group else "mọi dịch vụ"
        people = employee.full_name if employee else "mọi nhân viên"
        if obj.staff_status:
            people += f" ({STATUS_LABELS.get(obj.staff_status, obj.staff_status).lower()})"
        return " · ".join([role, scope, people])
    if isinstance(obj, ReportRecipient):
        user = session.get(User, obj.user_id)
        return f"Nhận báo cáo Zalo · {user.full_name if user else obj.user_id}"
    if isinstance(obj, CallAccount):
        return f"Tổng đài {obj.display_name}"
    if isinstance(obj, CallAgent):
        employee = session.get(Employee, obj.employee_id)
        return f"Mã tổng đài {obj.agent_ref} · {employee.full_name if employee else '?'}"
    if isinstance(obj, CallScript):
        return "Kịch bản chấm cuộc gọi"
    if isinstance(obj, AttendanceDevice):
        return f"Máy chấm công {obj.display_name} ({obj.serial_number})"
    if isinstance(obj, DeviceUser):
        employee = session.get(Employee, obj.employee_id)
        return f"Mã máy chấm công {obj.pin} · {employee.full_name if employee else '?'}"
    if isinstance(obj, CategoryLead):
        user = session.get(User, obj.user_id)
        return f"Trưởng hạng mục {CATEGORY_LABELS.get(obj.category, obj.category)} · {user.full_name if user else '?'}"
    if isinstance(obj, RecallRule):
        return f"Nhắc tái khám · {obj.name}"
    if isinstance(obj, InvoiceSetting):
        return f"Hóa đơn & thuế · {obj.legal_name}"
    if isinstance(obj, AccountingConnection):
        return "Kết nối phần mềm kế toán"
    if isinstance(obj, RolePermission):
        return f"Quyền {obj.permission} · vai trò {obj.role}"
    if isinstance(obj, Customer):
        return f"Khách {obj.code + ' ' if obj.code else ''}{obj.full_name}"
    if isinstance(obj, CustomerMergeRequest):
        keep, merge = session.get(Customer, obj.keep_id), session.get(Customer, obj.merge_id)
        return f"Gộp {merge.code if merge else '?'} vào {keep.code if keep else '?'}"
    if isinstance(obj, BusinessModelConfig):
        from spa.services.business_models import LABELS  # noqa: PLC0415

        return f"Trường hồ sơ {LABELS.get(obj.model, obj.model)}"
    if isinstance(obj, RefundRequest):
        customer = session.get(Customer, obj.customer_id)
        return f"Hoàn {obj.amount_vnd:,} đ · {customer.full_name if customer else '?'}".replace(",", ".")
    if isinstance(obj, Payment):
        customer = session.get(Customer, obj.customer_id)
        return (f"Phiếu {obj.receipt_no} · {obj.amount_vnd:,} đ".replace(",", ".")
                + f" · {customer.full_name if customer else '?'}")
    if isinstance(obj, TreatmentPlan):
        customer = session.get(Customer, obj.customer_id)
        return f"Báo giá «{obj.title}» · {customer.full_name if customer else '?'}"
    if isinstance(obj, EmployeePay):
        employee = session.get(Employee, obj.employee_id)
        return f"Lương · {employee.full_name if employee else '?'}"
    if isinstance(obj, PayrollSetting):
        return "Cài đặt tính lương"
    if isinstance(obj, PayrollPeriod):
        year, month = obj.month.split("-")
        return f"Bảng lương tháng {month}/{year}"
    if isinstance(obj, CommissionPeriod):
        year, month = obj.month.split("-")
        return f"Hoa hồng tháng {month}/{year}"
    if isinstance(obj, CommissionAdjustment | CommissionPayout):
        year, month = obj.month.split("-")
        employee = session.get(Employee, obj.employee_id)
        what = "Điều chỉnh hoa hồng" if isinstance(obj, CommissionAdjustment) else "Chi hoa hồng"
        return f"{what} tháng {month}/{year} · {employee.full_name if employee else '?'}"
    if isinstance(obj, KpiTarget):
        from spa.services.dashboard import METRICS  # noqa: PLC0415

        return f"Chỉ tiêu {METRICS[obj.metric][0] if obj.metric in METRICS else obj.metric} tháng {obj.month[5:]}/{obj.month[:4]}"
    if isinstance(obj, MetricApproval):
        return f"Duyệt công thức chỉ số lần {obj.version}"
    if isinstance(obj, DiscountRequest):
        plan = session.get(TreatmentPlan, obj.plan_id)
        return f"Giảm giá {obj.discount_vnd:,} đ · {plan.title if plan else '?'}".replace(",", ".")
    if isinstance(obj, CareSetting):
        return "Chăm sóc khách tự động"
    if isinstance(obj, SecuritySetting):
        return "Cảnh báo truy cập dữ liệu"
    if isinstance(obj, AiSettings):
        return "Trợ lý AI"
    if isinstance(obj, CallGuide | LandingPage):
        return obj.title
    return getattr(obj, "name", None) or obj.id


def _organization_id(session: Session, obj) -> str | None:
    if isinstance(obj, Organization):
        return obj.id
    if isinstance(obj, User):
        membership = session.execute(select(Membership.organization_id).where(Membership.user_id == obj.id)).first()
        return membership[0] if membership else None
    return getattr(obj, "organization_id", None)


def _columns(obj) -> list[str]:
    return [c.key for c in inspect(obj).mapper.column_attrs if c.key not in SKIP]


def _entity_id(obj) -> str:
    if isinstance(obj, CareSetting | SecuritySetting | AiSettings):
        return obj.organization_id  # one row per spa, without an id of its own
    return obj.user_id if isinstance(obj, Membership) else obj.id


def _add(session: Session, organization_id: str | None, *, branch_id, entity_type, entity_id, label, action, changes):
    if not organization_id:
        return
    actor = session.info.get(_ACTOR)
    user_id = actor[0] if actor and actor[1] == organization_id else None
    actor_name = None
    if user_id:
        user = session.get(User, user_id)
        actor_name = user.full_name if user else None
    session.add(ConfigChange(
        organization_id=organization_id, branch_id=branch_id, user_id=user_id, actor_name=actor_name,
        entity_type=entity_type, entity_id=entity_id, entity_label=label[:300], action=action,
        changes_json=json.dumps(changes, ensure_ascii=False, default=str),
    ))


def note(session: Session, organization_id: str, *, entity_type: str, entity_id: str, label: str,
         changes: dict, branch_id: str | None = None) -> None:
    """Log a change made with bulk statements (skills, a service's resource needs)."""
    changes = {k: v for k, v in changes.items() if v[0] != v[1]}
    if changes:
        _add(session, organization_id, branch_id=branch_id, entity_type=entity_type, entity_id=entity_id,
             label=label, action="update", changes=changes)


def _branch_id(obj) -> str | None:
    if isinstance(obj, Branch):
        return obj.id
    return getattr(obj, "branch_id", None)


@event.listens_for(Session, "before_flush")
def _record(session: Session, flush_context, instances) -> None:
    with session.no_autoflush:
        _record_changes(session)


def _record_changes(session: Session) -> None:
    for obj in list(session.new):
        if type(obj) not in TRACKED:
            continue
        if getattr(obj, "id", "none") is None:
            obj.id = new_id()  # the log needs the id before the INSERT assigns it
        for column in inspect(obj).mapper.columns:
            # Plain defaults (status "planned", is_active True) would only be filled in by the
            # INSERT: apply them now so the "create" entry shows them.
            default = column.default
            if default is not None and default.is_scalar and getattr(obj, column.key) is None:
                setattr(obj, column.key, default.arg)
        entity_type = TRACKED.get(type(obj))
        if entity_type is None or isinstance(obj, User):
            continue  # a new login is logged through its membership (role, branch)
        changes = {k: [None, _value(obj, k, getattr(obj, k))] for k in _columns(obj) if getattr(obj, k) is not None}
        _add(session, _organization_id(session, obj), branch_id=_branch_id(obj), entity_type=entity_type,
             entity_id=_entity_id(obj) or "", label=_label(session, obj), action="create", changes=changes)
    for obj in list(session.dirty):
        entity_type = TRACKED.get(type(obj))
        if entity_type is None or not session.is_modified(obj, include_collections=False):
            continue
        state = inspect(obj)
        changes = {}
        for key in _columns(obj):
            history = state.attrs[key].load_history()
            if not history.has_changes():
                continue
            before = history.deleted[0] if history.deleted else None
            after = getattr(obj, key)
            if before == after:
                continue
            name = SECRET.get(key, key)
            changes[name] = [_value(obj, key, before), _value(obj, key, after)]
            if key in SECRET:
                changes[name] = [None, CHANGED]
        if changes:
            _add(session, _organization_id(session, obj), branch_id=_branch_id(obj), entity_type=entity_type,
                 entity_id=_entity_id(obj), label=_label(session, obj), action="update", changes=changes)
    for obj in list(session.deleted):
        entity_type = TRACKED.get(type(obj))
        if entity_type is None:
            continue
        changes = {k: [_value(obj, k, getattr(obj, k)), None] for k in _columns(obj) if getattr(obj, k) is not None}
        _add(session, _organization_id(session, obj), branch_id=_branch_id(obj), entity_type=entity_type,
             entity_id=_entity_id(obj), label=_label(session, obj), action="delete", changes=changes)


def list_changes(session: Session, ctx: TenantContext, *, entity_type: str | None = None,
                 entity_id: str | None = None, before_id: str | None = None, limit: int = 50) -> list[ConfigChange]:
    """Newest first. Owners and managers only; a branch-limited manager sees their branch and
    the settings shared by every branch (spa name, services and prices, AI knowledge). Permission
    "audit.view" (Excel: the owner and the chief accountant by default)."""
    from spa.services import permissions  # noqa: PLC0415

    permissions.require(session, ctx, "audit.view")
    query = select(ConfigChange).where(ConfigChange.organization_id == ctx.organization_id)
    if ctx.branch_ids is not None:
        query = query.where(ctx.only(ConfigChange.branch_id) | ConfigChange.entity_type.in_(SHARED_TYPES))
    if ctx.role != "owner":
        query = query.where(ConfigChange.entity_type.not_in(OWNER_ONLY_TYPES))
        # A customer's own changes (phone, name...) only to who may open that customer.
        from spa.services import customers  # noqa: PLC0415

        query = query.where(or_(ConfigChange.entity_type != "customer", ConfigChange.entity_id.in_(
            select(Customer.id).where(customers.visible_condition(session, ctx)))))
    if entity_type:
        query = query.where(ConfigChange.entity_type == entity_type)
    if entity_id:
        query = query.where(ConfigChange.entity_id == entity_id)
    if before_id:
        query = query.where(ConfigChange.id < before_id)
    limit = max(1, min(limit, 200))
    return list(session.execute(query.order_by(ConfigChange.id.desc()).limit(limit)).scalars())
