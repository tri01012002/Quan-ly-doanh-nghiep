"""Who looked at customer data, and alerts when it looks unusual (contract 8.2, 8.3).

The routes that open one customer, a treatment record, a file, or take a list out call ``record``. The owner gets an
alert when one account opens far more customers than usual, works at odd hours, takes out a big list, or when there are
many wrong passwords. An alert is closed with a note saying what it was.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import AssistantQuery, Customer, DataAccessLog, LoginAttempt, Membership, SecurityAlert, SecuritySetting, User
from spa.models.security import FAILURES
from spa.services import notifications, permissions
from spa.services.customers import mask_phone
from spa.tenancy import TenantContext

ACTIONS = {
    "customer": "Mở hồ sơ khách", "record": "Mở hồ sơ dịch vụ / điều trị", "file": "Mở tệp hồ sơ",
    "account": "Mở công nợ và thanh toán của khách", "export": "Tải tệp về máy", "phone": "Xem số điện thoại",
}
KIND_LABELS = {"many_customers": "Mở nhiều hồ sơ khách bất thường", "off_hours": "Mở dữ liệu khách ngoài giờ làm việc",
               "big_export": "Xuất danh sách lớn", "failed_logins": "Nhiều lần đăng nhập sai"}
REPEAT_MINUTES = 10
LIMITS = {"max_customers_per_hour": (5, 5000), "max_export_rows": (1, 100000), "max_failed_logins": (3, 1000),
          "work_start_hour": (0, 23), "work_end_hour": (1, 24), "lock_minutes": (0, 240)}
SWITCHES = ("alerts_enabled", "hide_phones", "watermark", "block_copy")
TZ = "Asia/Ho_Chi_Minh"


def rules(session: Session, organization_id: str) -> SecuritySetting:
    row = session.get(SecuritySetting, organization_id)
    if row is None:
        defaults = {c.name: c.default.arg for c in SecuritySetting.__table__.columns if c.default is not None}
        row = SecuritySetting(organization_id=organization_id, **defaults)  # not added: only used for its values
    return row


def record(session: Session, ctx: TenantContext, action: str, entity_id: str | None = None, *, label: str | None = None,
           rows: int | None = None, ip: str | None = None) -> None:
    """Write one access (the same person opening the same thing again within 10 minutes is one access)."""
    if ctx.user_id in (None, "system"):
        return
    now = timeutil.now()
    if action != "export" and session.execute(select(DataAccessLog.id).where(
            DataAccessLog.user_id == ctx.user_id, DataAccessLog.action == action, DataAccessLog.entity_id == entity_id,
            DataAccessLog.label == label if label else DataAccessLog.label.is_(None),
            DataAccessLog.created_at > now - timedelta(minutes=REPEAT_MINUTES)).limit(1)).first():
        return
    log = DataAccessLog(organization_id=ctx.organization_id, user_id=ctx.user_id, action=action, entity_id=entity_id,
                        label=(label or None) and label[:300], rows=rows, ip=(ip or None) and ip[:64])
    session.add(log)
    session.flush()
    if ctx.role != "owner":  # the owner is who the alerts are for
        _check(session, ctx, log, now)
    session.commit()


def _alert(session: Session, organization_id: str, kind: str, key: str, detail: str, user_id: str | None = None) -> bool:
    if session.execute(select(SecurityAlert.id).where(SecurityAlert.organization_id == organization_id,
                                                      SecurityAlert.dedupe_key == key)).first():
        return False
    try:
        with session.begin_nested():
            session.add(SecurityAlert(organization_id=organization_id, kind=kind, user_id=user_id, dedupe_key=key,
                                      detail=detail[:500]))
    except IntegrityError:
        return False  # another request wrote the same alert a moment ago
    notifications.send(session, organization_id, notifications.role_users(session, organization_id, ("owner",)), "security",
                       KIND_LABELS[kind], detail, link="settings/security")
    return True


def _check(session: Session, ctx: TenantContext, log: DataAccessLog, now: datetime) -> None:
    limits = rules(session, ctx.organization_id)
    if not limits.alerts_enabled:
        return
    user = session.get(User, ctx.user_id)
    local = now.astimezone(timeutil.zone(TZ))
    if log.action == "export" and (log.rows or 0) >= limits.max_export_rows:
        _alert(session, ctx.organization_id, "big_export", f"export:{log.id}",
               f"{user.full_name} xuất {log.rows} dòng ({log.label or 'danh sách'}) lúc {local:%H:%M %d/%m/%Y}", ctx.user_id)
    if not limits.work_start_hour <= local.hour < limits.work_end_hour:
        _alert(session, ctx.organization_id, "off_hours", f"hours:{ctx.user_id}:{local:%Y%m%d}",
               f"{user.full_name} mở dữ liệu khách lúc {local:%H:%M %d/%m/%Y}, ngoài khung "
               f"{limits.work_start_hour}h–{limits.work_end_hour}h", ctx.user_id)
    if log.action != "export":
        count = session.execute(select(func.count(func.distinct(DataAccessLog.entity_id))).where(
            DataAccessLog.user_id == ctx.user_id, DataAccessLog.organization_id == ctx.organization_id,
            DataAccessLog.action != "export", DataAccessLog.created_at > now - timedelta(hours=1))).scalar_one()
        if count > limits.max_customers_per_hour:
            _alert(session, ctx.organization_id, "many_customers", f"many:{ctx.user_id}:{local:%Y%m%d%H}",
                   f"{user.full_name} mở {count} khách trong một giờ (ngưỡng {limits.max_customers_per_hour}), "
                   f"tới {local:%H:%M %d/%m/%Y}", ctx.user_id)


def check_logins(session: Session) -> int:
    """Background job: many wrong passwords on the accounts of one spa within an hour."""
    now = timeutil.now()
    rows = session.execute(select(Membership.organization_id, func.count(func.distinct(LoginAttempt.id)),
                                  func.count(func.distinct(LoginAttempt.email)))
                           .join(User, User.id == Membership.user_id).join(LoginAttempt, LoginAttempt.email == User.email)
                           .where(LoginAttempt.outcome.in_((*FAILURES, "locked")),
                                  LoginAttempt.created_at > now - timedelta(hours=1))
                           .group_by(Membership.organization_id)).all()
    made = 0
    for organization_id, tries, accounts in rows:
        limits = rules(session, organization_id)
        if limits.alerts_enabled and tries >= limits.max_failed_logins:
            local = now.astimezone(timeutil.zone(TZ))
            made += _alert(session, organization_id, "failed_logins", f"logins:{local:%Y%m%d%H}",
                           f"{tries} lần đăng nhập sai trên {accounts} tài khoản trong một giờ, tới {local:%H:%M %d/%m/%Y}")
    session.commit()
    return made


def prune(session: Session) -> None:
    session.execute(delete(DataAccessLog).where(
        DataAccessLog.created_at < timeutil.now() - timedelta(days=settings.ACCESS_LOG_DAYS)))
    session.execute(delete(AssistantQuery).where(
        AssistantQuery.created_at < timeutil.now() - timedelta(days=settings.ACCESS_LOG_DAYS)))
    session.commit()


# --------------------------------------------------------------------------- the owner's screen


def _require(session: Session, ctx: TenantContext) -> None:
    permissions.require(session, ctx, "security.view")


def overview(session: Session, ctx: TenantContext) -> dict:
    _require(session, ctx)
    current = rules(session, ctx.organization_id)
    alerts = list(session.execute(select(SecurityAlert).where(SecurityAlert.organization_id == ctx.organization_id)
                                  .order_by(SecurityAlert.resolved_at.is_not(None), SecurityAlert.created_at.desc())
                                  .limit(200)).scalars())
    names = _names(session, {a.user_id for a in alerts} | {a.resolved_by_user_id for a in alerts})
    return {
        "settings": {k: getattr(current, k) for k in (*SWITCHES, *LIMITS)},
        "can_edit": permissions.has(session, ctx, "security.configure"), "keep_days": settings.ACCESS_LOG_DAYS,
        "open": sum(a.resolved_at is None for a in alerts),
        "alerts": [{"id": a.id, "kind": a.kind, "kind_label": KIND_LABELS[a.kind], "detail": a.detail, "user": names.get(a.user_id),
                    "created_at": a.created_at, "resolved_at": a.resolved_at, "resolved_by": names.get(a.resolved_by_user_id),
                    "resolution": a.resolution} for a in alerts],
    }


def _names(session: Session, ids: set) -> dict[str, str]:
    ids = {i for i in ids if i}
    return dict(session.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all()) if ids else {}


def update_settings(session: Session, ctx: TenantContext, **fields) -> dict:
    ctx = permissions.require(session, ctx, "security.configure")
    row = session.get(SecuritySetting, ctx.organization_id)
    if row is None:
        row = rules(session, ctx.organization_id)
        session.add(row)
    for key, value in fields.items():
        if key in SWITCHES:
            setattr(row, key, bool(value))
            continue
        low, high = LIMITS[key]
        if not low <= value <= high:
            raise InvalidRequest(f"{key} must be {low} to {high}", code="security_setting_range",
                                 details={"field": key, "min": low, "max": high})
        setattr(row, key, value)
    if row.work_end_hour <= row.work_start_hour:
        raise InvalidRequest("The working day ends after it starts", code="security_hours")
    session.commit()
    return overview(session, ctx)


def resolve(session: Session, ctx: TenantContext, alert_id: str, note: str) -> dict:
    _require(session, ctx)
    alert = session.get(SecurityAlert, alert_id)
    if alert is None or alert.organization_id != ctx.organization_id:
        raise NotFound("Alert not found", code="alert_not_found")
    if alert.resolved_at is not None:
        raise Conflict("Already closed", code="alert_resolved")
    if not (note or "").strip():
        raise InvalidRequest("Say what it was", code="alert_note_required")
    alert.resolved_at, alert.resolved_by_user_id, alert.resolution = timeutil.now(), ctx.user_id, note.strip()[:500]
    session.commit()
    return overview(session, ctx)


def access_log(session: Session, ctx: TenantContext, *, user_id: str | None = None, customer_id: str | None = None,
               action: str | None = None, days: int = 7) -> list[dict]:
    """Who opened what, newest first (at most 500 rows)."""
    _require(session, ctx)
    query = select(DataAccessLog).where(DataAccessLog.organization_id == ctx.organization_id,
                                        DataAccessLog.created_at > timeutil.now() - timedelta(days=max(1, min(days, 366))))
    if user_id:
        query = query.where(DataAccessLog.user_id == user_id)
    if customer_id:
        query = query.where(DataAccessLog.entity_id == customer_id)
    if action:
        query = query.where(DataAccessLog.action == action)
    rows = list(session.execute(query.order_by(DataAccessLog.created_at.desc()).limit(500)).scalars())
    users = _names(session, {r.user_id for r in rows})
    people = {c.id: c for c in session.execute(select(Customer).where(
        Customer.id.in_({r.entity_id for r in rows if r.entity_id}))).scalars()} if rows else {}
    return [{"id": r.id, "at": r.created_at, "user_id": r.user_id, "user": users.get(r.user_id, "?"), "action": r.action,
             "action_label": ACTIONS.get(r.action, r.action), "customer_id": r.entity_id if r.entity_id in people else None,
             "customer": f"{people[r.entity_id].full_name} ({mask_phone(people[r.entity_id].phone)})" if r.entity_id in people else None,
             "label": r.label, "rows": r.rows, "ip": r.ip} for r in rows]


def access_users(session: Session, ctx: TenantContext) -> list[dict]:
    _require(session, ctx)
    rows = session.execute(select(User.id, User.full_name).join(Membership, Membership.user_id == User.id)
                           .where(Membership.organization_id == ctx.organization_id).order_by(User.full_name)).all()
    return [{"user_id": r[0], "full_name": r[1]} for r in rows]
