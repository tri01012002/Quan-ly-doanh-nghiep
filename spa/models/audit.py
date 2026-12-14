"""Configuration change log: who changed prices, staff, shifts, accounts, channels... and when."""

from __future__ import annotations

import itertools
import time
import uuid
from datetime import datetime

from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime

_counter = itertools.count()


def log_id() -> str:
    """36 characters that sort in the order rows were written (wall clock, then a counter, then
    randomness), so the log can be listed and paged by id even when timestamps are equal."""
    return f"{time.time_ns():019d}{next(_counter) % 10**6:06d}-{uuid.uuid4().hex[:10]}"


class ConfigChange(Base):
    """One create/update/delete of a configuration record.

    ``changes_json`` maps field -> [before, after]. Secrets (passwords, channel tokens) are
    never stored, only the fact that they changed. ``actor_name`` is a snapshot so the log
    stays readable if the account is renamed or removed later. No foreign keys: the log is written
    in the same flush as the records it describes and must outlive them.
    """

    __tablename__ = "config_changes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=log_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    branch_id: Mapped[str | None] = mapped_column(String(36))
    user_id: Mapped[str | None] = mapped_column(String(36))
    actor_name: Mapped[str | None] = mapped_column(String(200))
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False)
    entity_label: Mapped[str] = mapped_column(String(300), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    changes_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        Index("ix_config_changes_org_time", "organization_id", "created_at"),
        Index("ix_config_changes_entity", "entity_type", "entity_id"),
    )
