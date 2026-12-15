"""Sign-in security: lockout records, session version, two-step login (TOTP) and backup codes.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("mfa_secret", sa.Text(), nullable=True))
        batch.add_column(sa.Column("mfa_enabled_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("mfa_last_step", sa.Integer(), nullable=True))

    op.create_table(
        "login_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(300), nullable=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("outcome IN ('ok', 'password_ok', 'bad_password', 'bad_code', 'locked', 'inactive')",
                           name="ck_login_attempts_outcome"),
    )
    op.create_index("ix_login_attempts_email_time", "login_attempts", ["email", "created_at"])
    op.create_index("ix_login_attempts_ip_time", "login_attempts", ["ip", "created_at"])
    op.create_index("ix_login_attempts_user_time", "login_attempts", ["user_id", "created_at"])

    op.create_table(
        "mfa_backup_codes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_mfa_backup_codes_user", "mfa_backup_codes", ["user_id"])


def downgrade() -> None:
    # Dropping the users columns rebuilds users, which many tables point at: SQLite allows that only with
    # foreign keys off, and the pragma works only before the first write of this migration.
    if op.get_bind().dialect.name == "sqlite":
        op.execute("PRAGMA foreign_keys=OFF")
    op.drop_index("ix_mfa_backup_codes_user", table_name="mfa_backup_codes")
    op.drop_table("mfa_backup_codes")
    for name in ("ix_login_attempts_user_time", "ix_login_attempts_ip_time", "ix_login_attempts_email_time"):
        op.drop_index(name, table_name="login_attempts")
    op.drop_table("login_attempts")
    with op.batch_alter_table("users") as batch:
        for column in ("mfa_last_step", "mfa_enabled_at", "mfa_secret", "password_changed_at", "token_version"):
            batch.drop_column(column)
