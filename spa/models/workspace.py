"""Internal workspace: staff chat (direct and group) and documents (shared folders with access lists, personal files).

Files live on disk under ``DRIVE_DIR/<organization>/<file id>``; these tables hold names, places and who may see them.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

ROOM_KINDS = ("direct", "group")
MEMBER_ROLES = ("admin", "member")
# shared: under a shared folder with an access list. personal: only its owner. chat: the members of a room.
FILE_SCOPES = ("shared", "personal", "chat")
FOLDER_SCOPES = ("shared", "personal")
ACCESS_KINDS = ("everyone", "role", "user")
ACCESS_LEVELS = ("view", "edit")


class ChatRoom(Base):
    __tablename__ = "chat_rooms"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str | None] = mapped_column(String(100))
    # direct rooms: the two user ids sorted and joined, so a pair has one room.
    direct_key: Mapped[str | None] = mapped_column(String(80))
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    last_message_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint("kind IN ('direct', 'group')", name="ck_chat_rooms_kind"),
        UniqueConstraint("organization_id", "direct_key", name="uq_chat_rooms_direct"),
    )


class ChatMember(Base):
    __tablename__ = "chat_members"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    room_id: Mapped[str] = mapped_column(ForeignKey("chat_rooms.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="member")
    joined_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    last_read_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint("role IN ('admin', 'member')", name="ck_chat_members_role"),
        UniqueConstraint("room_id", "user_id", name="uq_chat_members"),
        Index("ix_chat_members_user", "user_id"),
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    room_id: Mapped[str] = mapped_column(ForeignKey("chat_rooms.id", ondelete="CASCADE"), nullable=False)
    sender_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str | None] = mapped_column(Text)
    file_id: Mapped[str | None] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (Index("ix_chat_messages_room_time", "room_id", "created_at"),)


class DriveFolder(Base):
    __tablename__ = "drive_folders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("drive_folders.id"))
    # The top shared folder this one sits in (itself for a top folder): its access list applies.
    root_id: Mapped[str | None] = mapped_column(String(36))
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint("scope IN ('shared', 'personal')", name="ck_drive_folders_scope"),
        Index("ix_drive_folders_parent", "organization_id", "parent_id"),
    )


class DriveFile(Base):
    __tablename__ = "drive_files"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    folder_id: Mapped[str | None] = mapped_column(ForeignKey("drive_folders.id"))
    root_id: Mapped[str | None] = mapped_column(String(36))
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    room_id: Mapped[str | None] = mapped_column(ForeignKey("chat_rooms.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    deleted_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("scope IN ('shared', 'personal', 'chat')", name="ck_drive_files_scope"),
        Index("ix_drive_files_folder", "organization_id", "folder_id"),
        Index("ix_drive_files_owner", "owner_user_id"),
    )


class DriveAccess(Base):
    """Who may open a top shared folder (and everything inside): everyone, a role, or one person; view or edit."""

    __tablename__ = "drive_access"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    folder_id: Mapped[str] = mapped_column(ForeignKey("drive_folders.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    value: Mapped[str | None] = mapped_column(String(36))
    level: Mapped[str] = mapped_column(String(8), nullable=False, default="view")

    __table_args__ = (
        CheckConstraint("kind IN ('everyone', 'role', 'user')", name="ck_drive_access_kind"),
        CheckConstraint("level IN ('view', 'edit')", name="ck_drive_access_level"),
        UniqueConstraint("folder_id", "kind", "value", name="uq_drive_access"),
    )


class PushSubscription(Base):
    """One browser or phone that asked for push notifications (Web Push), for one staff account."""

    __tablename__ = "push_subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(1000), nullable=False, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200), nullable=False)
    auth: Mapped[str] = mapped_column(String(100), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    last_sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (Index("ix_push_subscriptions_user", "user_id"),)
