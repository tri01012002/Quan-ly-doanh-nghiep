"""Companies behind the branches, KPI targets and their approval, large discounts and their approval, who looked at
customer data, security alerts, and the questions put to the internal AI assistant."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

DECISION_STATUSES = ("pending", "approved", "rejected")
ALERT_KINDS = ("many_customers", "off_hours", "big_export", "failed_logins")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class Company(Base):
    """A legal company (and its brand) that runs one or more branches. ``Branch.company_id`` points here."""

    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(200))
    tax_code: Mapped[str | None] = mapped_column(String(20))
    address: Mapped[str | None] = mapped_column(String(500))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(254))
    website: Mapped[str | None] = mapped_column(String(300))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("organization_id", "name", name="uq_companies_name"),)


class KpiTarget(Base):
    """A monthly target for one metric of the dashboard, for the whole system, a branch, a department or a person.
    Only approved targets are compared with the results; a new figure is a new row, so the history stays."""

    __tablename__ = "kpi_targets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)
    metric: Mapped[str] = mapped_column(String(32), nullable=False)
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    department: Mapped[str | None] = mapped_column(String(32))
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    target_value: Mapped[int] = mapped_column(BigInteger, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    decided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decision_note: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        CheckConstraint(_in("status", DECISION_STATUSES), name="ck_kpi_targets_status"),
        CheckConstraint("target_value >= 0", name="ck_kpi_targets_value"),
        Index("ix_kpi_targets_month", "organization_id", "month"),
    )


class MetricApproval(Base):
    """The owner approved the metric formulas as they were written (``definitions_hash``). When the formulas in the
    code change, the hash no longer matches and the dashboard says they wait for approval."""

    __tablename__ = "metric_approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    definitions_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_metric_approvals_org", "organization_id", "approved_at"),)


class DiscountRequest(Base):
    """A discount above the free limit on a quote line: asked by staff and decided by a manager, or given by a
    manager directly (recorded as approved). Approving it is what changes the line."""

    __tablename__ = "discount_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    plan_id: Mapped[str] = mapped_column(ForeignKey("treatment_plans.id"), nullable=False)
    item_id: Mapped[str] = mapped_column(ForeignKey("treatment_plan_items.id"), nullable=False)
    gross_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    requested_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    decided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decision_note: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        CheckConstraint(_in("status", DECISION_STATUSES), name="ck_discount_requests_status"),
        CheckConstraint("discount_vnd > 0 AND discount_vnd <= gross_vnd", name="ck_discount_requests_amount"),
        Index("ix_discount_requests_plan", "plan_id"),
        Index("ix_discount_requests_status", "organization_id", "status"),
    )


class SecuritySetting(Base):
    """What counts as unusual access to customer data (one row per spa; without a row the defaults apply)."""

    __tablename__ = "security_settings"

    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    alerts_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    max_customers_per_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    max_export_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    max_failed_logins: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    work_start_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    work_end_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=23)
    # On the screens (services/guard.py). lock_minutes 0: the screen never locks itself.
    hide_phones: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    watermark: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    block_copy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    lock_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)


class DataAccessLog(Base):
    """Who opened a customer, a treatment record or a file, or took data out, and when. Written once per person,
    item and 10 minutes. Kept ACCESS_LOG_DAYS."""

    __tablename__ = "data_access_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(64))
    label: Mapped[str | None] = mapped_column(String(300))
    rows: Mapped[int | None] = mapped_column(Integer)
    ip: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        Index("ix_data_access_logs_org", "organization_id", "created_at"),
        Index("ix_data_access_logs_user", "user_id", "created_at"),
    )


class SecurityAlert(Base):
    """Something unusual that the owner has to look at; closed with a note saying what it was."""

    __tablename__ = "security_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    detail: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    resolved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    resolution: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        CheckConstraint(_in("kind", ALERT_KINDS), name="ck_security_alerts_kind"),
        UniqueConstraint("organization_id", "dedupe_key", name="uq_security_alerts_dedupe"),
        Index("ix_security_alerts_org", "organization_id", "created_at"),
    )


class AssistantQuery(Base):
    """A question to the internal assistant, what it answered from, or why it refused."""

    __tablename__ = "assistant_queries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    question: Mapped[str] = mapped_column(String(1000), nullable=False)
    topic: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    used_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("status IN ('answered', 'refused', 'no_data')", name="ck_assistant_queries_status"),
        Index("ix_assistant_queries_user", "user_id", "created_at"),
    )
