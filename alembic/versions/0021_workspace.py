"""Internal workspace: staff chat rooms, members and messages; documents (folders, files, access lists).

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

T = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "chat_rooms",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("name", sa.String(100)),
        sa.Column("direct_key", sa.String(80)),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("created_at", T, nullable=False),
        sa.Column("last_message_at", T),
        sa.CheckConstraint("kind IN ('direct', 'group')", name="ck_chat_rooms_kind"),
        sa.UniqueConstraint("organization_id", "direct_key", name="uq_chat_rooms_direct"),
    )
    op.create_table(
        "chat_members",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("room_id", sa.String(36), sa.ForeignKey("chat_rooms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("joined_at", T, nullable=False),
        sa.Column("last_read_at", T),
        sa.CheckConstraint("role IN ('admin', 'member')", name="ck_chat_members_role"),
        sa.UniqueConstraint("room_id", "user_id", name="uq_chat_members"),
    )
    op.create_index("ix_chat_members_user", "chat_members", ["user_id"])
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("room_id", sa.String(36), sa.ForeignKey("chat_rooms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sender_user_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("body", sa.Text),
        sa.Column("file_id", sa.String(36)),
        sa.Column("created_at", T, nullable=False),
        sa.Column("deleted_at", T),
    )
    op.create_index("ix_chat_messages_room_time", "chat_messages", ["room_id", "created_at"])
    op.create_table(
        "drive_folders",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("parent_id", sa.String(36), sa.ForeignKey("drive_folders.id")),
        sa.Column("root_id", sa.String(36)),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("created_at", T, nullable=False),
        sa.Column("deleted_at", T),
        sa.CheckConstraint("scope IN ('shared', 'personal')", name="ck_drive_folders_scope"),
    )
    op.create_index("ix_drive_folders_parent", "drive_folders", ["organization_id", "parent_id"])
    op.create_table(
        "drive_files",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("folder_id", sa.String(36), sa.ForeignKey("drive_folders.id")),
        sa.Column("root_id", sa.String(36)),
        sa.Column("owner_user_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("room_id", sa.String(36), sa.ForeignKey("chat_rooms.id", ondelete="CASCADE")),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("uploaded_by_user_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("created_at", T, nullable=False),
        sa.Column("deleted_at", T),
        sa.Column("deleted_by_user_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.CheckConstraint("scope IN ('shared', 'personal', 'chat')", name="ck_drive_files_scope"),
    )
    op.create_index("ix_drive_files_folder", "drive_files", ["organization_id", "folder_id"])
    op.create_index("ix_drive_files_owner", "drive_files", ["owner_user_id"])
    op.create_table(
        "drive_access",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("folder_id", sa.String(36), sa.ForeignKey("drive_folders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("value", sa.String(36)),
        sa.Column("level", sa.String(8), nullable=False),
        sa.CheckConstraint("kind IN ('everyone', 'role', 'user')", name="ck_drive_access_kind"),
        sa.CheckConstraint("level IN ('view', 'edit')", name="ck_drive_access_level"),
        sa.UniqueConstraint("folder_id", "kind", "value", name="uq_drive_access"),
    )


def downgrade() -> None:
    op.drop_table("drive_access")
    op.drop_index("ix_drive_files_owner", "drive_files")
    op.drop_index("ix_drive_files_folder", "drive_files")
    op.drop_table("drive_files")
    op.drop_index("ix_drive_folders_parent", "drive_folders")
    op.drop_table("drive_folders")
    op.drop_index("ix_chat_messages_room_time", "chat_messages")
    op.drop_table("chat_messages")
    op.drop_index("ix_chat_members_user", "chat_members")
    op.drop_table("chat_members")
    op.drop_table("chat_rooms")
