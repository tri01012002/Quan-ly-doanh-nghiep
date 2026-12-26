"""Is the system healthy: backups, channel connections, queues, disk (test sheet TC-006-06, TC-008-02, TC-008-07)."""

from __future__ import annotations

import logging
import shutil
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import backup, timeutil
from spa.config import settings
from spa.errors import Conflict
from spa.models import (
    AutomationRun, BackupRun, ChannelAccount, Conversation, Invoice, LoginAttempt, Organization, OutboundMessage, SyncItem,
)
from spa.services import automation, permissions
from spa.tenancy import TenantContext

logger = logging.getLogger(__name__)
BACKUP_OLD_AFTER = timedelta(hours=26)


def run_backup(session: Session, **options) -> BackupRun:
    """One backup, recorded whether it worked or not. A failure is told to every owner; success is only recorded
    after the file was written, so a failed backup can never look like a good one."""
    started = time.monotonic()
    run = BackupRun(ok=False)
    try:
        manifest = backup.make_backup(**options)
        run.ok, run.file, run.size_bytes = True, manifest["file"], manifest["size"]
        run.message = f"Bản cấu trúc {manifest['alembic_version']}, {sum(manifest['row_counts'].values())} dòng ở các bảng chính"
    except Exception as exc:  # no key, no space, no permission, pg_dump missing...
        logger.error("Backup FAILED: %s", exc)
        run.message = f"{type(exc).__name__}: {exc}"[:500]
    run.seconds = round(time.monotonic() - started)
    session.add(run)
    if not run.ok:
        for org in session.execute(select(Organization.id).where(Organization.status == "active")).scalars().all():
            automation.notify(session, org, automation.people(session, org, ("owner",)), "Sao lưu dữ liệu bị lỗi", run.message)
    session.commit()
    return run


def _run_out(run: BackupRun) -> dict:
    return {k: getattr(run, k) for k in ("id", "ok", "file", "size_bytes", "message", "seconds", "created_at")}


def backup_now(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "system.backup")
    if not settings.BACKUP_ENCRYPTION_KEY:
        raise Conflict("Set BACKUP_ENCRYPTION_KEY first", code="backup_key_missing")
    return _run_out(run_backup(session))


def status(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "system.view")
    now, org = timeutil.now(), ctx.organization_id
    runs = session.execute(select(BackupRun).order_by(BackupRun.created_at.desc()).limit(10)).scalars().all()
    good = next((r for r in runs if r.ok), None) or session.execute(select(BackupRun).where(
        BackupRun.ok.is_(True)).order_by(BackupRun.created_at.desc())).scalars().first()
    problems: list[str] = []
    if runs and not runs[0].ok:
        problems.append(f"Lần sao lưu gần nhất bị lỗi: {runs[0].message}")
    if good is None:
        problems.append("Chưa có bản sao lưu nào.")
    elif now - good.created_at > BACKUP_OLD_AFTER:
        problems.append("Bản sao lưu tốt gần nhất đã quá 26 giờ.")

    channels = []
    query = select(ChannelAccount).where(ChannelAccount.organization_id == org, ChannelAccount.is_active.is_(True))
    query = query.where(ctx.only(ChannelAccount.branch_id))
    for account in session.execute(query.order_by(ChannelAccount.created_at)).scalars():
        mine = select(OutboundMessage).where(OutboundMessage.channel_account_id == account.id)
        last_ok = session.execute(select(func.max(OutboundMessage.sent_at)).where(
            OutboundMessage.channel_account_id == account.id)).scalar()
        bad = session.execute(mine.where(OutboundMessage.last_error.is_not(None), OutboundMessage.status.in_(("pending", "failed")))
                              .order_by(OutboundMessage.created_at.desc())).scalars().first()
        waiting = session.execute(select(func.count()).select_from(OutboundMessage).where(
            OutboundMessage.channel_account_id == account.id, OutboundMessage.status == "pending")).scalar_one()
        expired = bool(bad and (bad.last_error or "").startswith("token"))
        if expired:
            problems.append(f"Kênh {account.display_name}: mã truy cập hết hạn hoặc bị thu hồi, {waiting} tin đang chờ.")
        channels.append({"id": account.id, "name": account.display_name, "channel": account.channel, "last_sent_at": last_ok,
                         "last_inbound_at": session.execute(select(func.max(Conversation.last_inbound_at)).where(
                             Conversation.channel_account_id == account.id)).scalar(),
                         "waiting": waiting, "last_error": bad.last_error if bad else None, "token_expired": expired})

    day = now - timedelta(hours=24)

    def count(model, *where) -> int:
        return session.execute(select(func.count()).select_from(model).where(*where)).scalar_one()

    queues = [
        {"label": "Tin nhắn gửi lỗi (24 giờ)", "value": count(OutboundMessage, OutboundMessage.organization_id == org,
                                                                OutboundMessage.status == "failed", OutboundMessage.created_at >= day)},
        {"label": "Quy trình tự động lỗi (24 giờ)", "value": count(AutomationRun, AutomationRun.organization_id == org,
                                                                    AutomationRun.status == "failed", AutomationRun.created_at >= day)},
        {"label": "Hóa đơn chờ mã hoặc bị từ chối", "value": count(Invoice, Invoice.organization_id == org,
                                                                    Invoice.status.in_(("signed", "sent", "rejected")))},
        {"label": "Bản ghi kế toán chưa đồng bộ", "value": count(SyncItem, SyncItem.organization_id == org,
                                                                  SyncItem.status.in_(("failed", "blocked")))},
        {"label": "Đăng nhập sai (24 giờ)", "value": count(LoginAttempt, LoginAttempt.outcome.in_(("bad_password", "bad_code", "locked")), LoginAttempt.created_at >= day)},
    ]
    disk = shutil.disk_usage(Path(settings.DRIVE_DIR).resolve().anchor)
    if disk.free < 2 * 1024 ** 3:
        problems.append("Ổ đĩa còn dưới 2 GB.")
    return {"problems": problems, "backups": [_run_out(r) for r in runs], "last_good_backup_at": good.created_at if good else None,
            "backup_configured": bool(settings.BACKUP_ENCRYPTION_KEY), "channels": channels, "queues": queues,
            "disk_free_bytes": disk.free, "version": settings.APP_VERSION, "environment": settings.ENVIRONMENT,
            "database": "PostgreSQL" if settings.DATABASE_URL.startswith("postgresql") else "SQLite",
            "can_backup": permissions.has(session, ctx, "system.backup")}
