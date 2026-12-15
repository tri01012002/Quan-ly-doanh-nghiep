"""Recall (nhắc tái khám): customers due for their next check-up, scaling or yearly implant check.

A rule says which services start the clock and after how many days the customer is due again. The due day
is computed from the last visit with one of those services, so a customer who comes back is no longer due
without anyone ticking anything. Every contact (a ZNS message, a call and its result) is kept, which is how
the spa sees who was reached and who came back.

A recall message invites the customer to book: it is marketing under Nghị định 91/2020, so only customers
who agreed to be contacted (marketing_consent) and did not ask to stop (do_not_contact) are contacted, by
message or by phone.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

CONTACT_METHODS = ("zns", "call", "desk")
# zns: queued / skipped (reason in note). call: what the call came to. desk: told at the front desk.
CONTACT_RESULTS = ("queued", "skipped", "booked", "call_back", "no_answer", "declined", "wrong_number", "opted_out",
                   "told")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class RecallRule(Base):
    __tablename__ = "recall_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=180)
    # The service offered when the customer books (e.g. scaling); None: the customer chooses.
    suggest_service_id: Mapped[str | None] = mapped_column(ForeignKey("services.id"))
    # Send the ZNS by itself: days_before the due day, and once more follow_up_days after it if not booked.
    auto_send: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    days_before: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    follow_up_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_recall_rules_name"),
        CheckConstraint("interval_days BETWEEN 7 AND 1095", name="ck_recall_rules_interval"),
        CheckConstraint("days_before BETWEEN 0 AND 60", name="ck_recall_rules_before"),
        CheckConstraint("follow_up_days BETWEEN 0 AND 90", name="ck_recall_rules_follow_up"),
    )


class RecallRuleService(Base):
    """A service whose visit starts (or restarts) the rule's clock."""

    __tablename__ = "recall_rule_services"

    rule_id: Mapped[str] = mapped_column(ForeignKey("recall_rules.id", ondelete="CASCADE"), primary_key=True)
    service_id: Mapped[str] = mapped_column(ForeignKey("services.id"), primary_key=True)


class RecallContact(Base):
    __tablename__ = "recall_contacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    rule_id: Mapped[str] = mapped_column(ForeignKey("recall_rules.id", ondelete="CASCADE"), nullable=False)
    # The due day this contact was about: a later visit moves the due day, and old contacts stay with the old one.
    due_day: Mapped[date] = mapped_column(Date, nullable=False)
    method: Mapped[str] = mapped_column(String(8), nullable=False)
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    call_back_day: Mapped[date | None] = mapped_column(Date)
    outbound_message_id: Mapped[str | None] = mapped_column(ForeignKey("outbound_messages.id", ondelete="SET NULL"))
    # None: sent by the background job.
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint(_in("method", CONTACT_METHODS), name="ck_recall_contacts_method"),
        CheckConstraint(_in("result", CONTACT_RESULTS), name="ck_recall_contacts_result"),
        Index("ix_recall_contacts_customer", "customer_id", "rule_id", "due_day"),
        Index("ix_recall_contacts_org_time", "organization_id", "created_at"),
    )
