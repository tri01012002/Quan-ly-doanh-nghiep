"""Assistant (phụ tá) and collaborator (cộng tác viên) commission.

Bookings record the assistant who helped; commission rates gain the role "assistant"; employees gain the
departments "assistant" (phụ tá) and "collaborator" (cộng tác viên, paid by commission only).

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

OLD_DEPARTMENTS = "'management', 'reception', 'telesale', 'technician', 'doctor', 'marketing', 'accounting'"
NEW_DEPARTMENTS = OLD_DEPARTMENTS + ", 'assistant', 'collaborator'"


def _foreign_keys_off() -> None:
    # Rebuilding employees (to change its CHECK) drops a table other rows point at: SQLite allows that only
    # with foreign keys off. The pragma works only outside a transaction, i.e. before the first write here;
    # new connections turn it back on (spa.db).
    if op.get_bind().dialect.name == "sqlite":
        op.execute("PRAGMA foreign_keys=OFF")


def _rebuild() -> str:
    """SQLite changes a constraint by rebuilding the table; PostgreSQL alters it in place (and refuses to drop a
    table other tables point to)."""
    return "always" if op.get_bind().dialect.name == "sqlite" else "never"


def upgrade() -> None:
    _foreign_keys_off()
    # Plain ADD COLUMN: bookings is referenced by many tables.
    if op.get_bind().dialect.name == "sqlite":
        op.execute("ALTER TABLE bookings ADD COLUMN assistant_employee_id VARCHAR(36) REFERENCES employees (id)")
    else:
        op.add_column("bookings", sa.Column("assistant_employee_id", sa.String(length=36), nullable=True))
        op.create_foreign_key(None, "bookings", "employees", ["assistant_employee_id"], ["id"])
    with op.batch_alter_table("commission_rules", recreate=_rebuild()) as batch_op:
        batch_op.drop_constraint("ck_commission_rules_role", type_="check")
        batch_op.create_check_constraint("ck_commission_rules_role", "role IN ('performer', 'assistant', 'seller')")
    with op.batch_alter_table("employees", recreate=_rebuild()) as batch_op:
        batch_op.drop_constraint("ck_employees_department", type_="check")
        batch_op.create_check_constraint("ck_employees_department", f"department IN ({NEW_DEPARTMENTS})")


def downgrade() -> None:
    _foreign_keys_off()
    op.execute("DELETE FROM commission_rules WHERE role = 'assistant'")
    op.execute("UPDATE employees SET department = 'technician' WHERE department = 'assistant'")
    op.execute("UPDATE employees SET department = 'telesale' WHERE department = 'collaborator'")
    with op.batch_alter_table("employees", recreate=_rebuild()) as batch_op:
        batch_op.drop_constraint("ck_employees_department", type_="check")
        batch_op.create_check_constraint("ck_employees_department", f"department IN ({OLD_DEPARTMENTS})")
    with op.batch_alter_table("commission_rules", recreate=_rebuild()) as batch_op:
        batch_op.drop_constraint("ck_commission_rules_role", type_="check")
        batch_op.create_check_constraint("ck_commission_rules_role", "role IN ('performer', 'seller')")
    with op.batch_alter_table("bookings", recreate=_rebuild()) as batch_op:
        batch_op.drop_column("assistant_employee_id")
