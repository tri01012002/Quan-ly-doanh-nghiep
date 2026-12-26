"""Who may do what: the owner's own roles, exceptions per account, data scopes, staff teams and the permission log.

The defaults live in ``spa.services.permission_catalog``; only what the owner changed is stored here (and in
``role_permissions``).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id


class AccessRole(Base):
    """A role the owner made on top of a base role, or the owner's name and description for a built-in one (same key)."""

    __tablename__ = "access_roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    key: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(String(300))
    base_role: Mapped[str] = mapped_column(String(32), nullable=False)
    # The role its defaults come from: the base role, or the role it was copied from.
    defaults_from: Mapped[str] = mapped_column(String(32), nullable=False)
    business_model: Mapped[str | None] = mapped_column(String(16))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("organization_id", "key", name="uq_access_roles_key"),)


class UserPermission(Base):
    """An exception for one account: a permission given or taken away, whatever its role says."""

    __tablename__ = "user_permissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    permission: Mapped[str] = mapped_column(String(64), nullable=False)
    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("organization_id", "user_id", "permission", name="uq_user_permissions"),)


class DataScope(Base):
    """Whose records a role or one account reaches, where it differs from the default. ``action`` "" is viewing."""

    __tablename__ = "data_scopes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    subject_type: Mapped[str] = mapped_column(String(8), nullable=False)  # role | user
    subject_id: Mapped[str] = mapped_column(String(36), nullable=False)
    resource: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    branch_ids: Mapped[str | None] = mapped_column(Text)  # comma-separated, for "selected"

    __table_args__ = (
        UniqueConstraint("organization_id", "subject_type", "subject_id", "resource", "action", name="uq_data_scopes"),
        CheckConstraint("subject_type IN ('role', 'user')", name="ck_data_scopes_subject"),
    )


class MembershipBranch(Base):
    """The branches of an account that works in several (``memberships.org_scope`` "branches")."""

    __tablename__ = "membership_branches"

    membership_id: Mapped[str] = mapped_column(ForeignKey("memberships.id"), primary_key=True)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), primary_key=True)


class StaffTeam(Base):
    """A group of staff in a branch with its leader (nhóm Massage, ca tối…)."""

    __tablename__ = "staff_teams"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    lead_employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("branch_id", "name", name="uq_staff_teams_name"),
        Index("ix_staff_teams_lead", "lead_employee_id"),
    )


class StaffTeamMember(Base):
    __tablename__ = "staff_team_members"

    team_id: Mapped[str] = mapped_column(ForeignKey("staff_teams.id"), primary_key=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id"), primary_key=True)


class PermissionChange(Base):
    """One line of the permission log. Only ever added to; no foreign keys, so it outlives what it describes."""

    __tablename__ = "permission_changes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    actor_user_id: Mapped[str | None] = mapped_column(String(36))
    actor_name: Mapped[str | None] = mapped_column(String(200))
    # permission | scope | role | account
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    role: Mapped[str | None] = mapped_column(String(32))
    role_name: Mapped[str | None] = mapped_column(String(100))
    user_id: Mapped[str | None] = mapped_column(String(36))
    user_name: Mapped[str | None] = mapped_column(String(200))
    target: Mapped[str] = mapped_column(String(64), nullable=False)  # permission key, resource, or field
    label: Mapped[str] = mapped_column(String(300), nullable=False)
    before: Mapped[str | None] = mapped_column(String(300))
    after: Mapped[str | None] = mapped_column(String(300))
    reason: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="applied")  # applied | refused

    __table_args__ = (Index("ix_permission_changes_org", "organization_id", "at"),)


@event.listens_for(PermissionChange, "before_update")
@event.listens_for(PermissionChange, "before_delete")
def _append_only(mapper, connection, target) -> None:
    raise RuntimeError("The permission log is never changed")
