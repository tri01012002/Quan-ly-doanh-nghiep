"""Money and goods going out: suppliers and labs, goods received into stock, materials used, lab orders,
expenses.

Quantities are stored in thousandths of the material's unit (``*_milli``) so 0.25 of a composite
syringe is exact; the API speaks plain numbers. Stock on hand is the sum of movements, so it can go
negative when something was used that was never received: shown as a warning to fix by a count.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

SUPPLIER_KINDS = ("material", "lab", "other")
MATERIAL_CATEGORIES = ("consumable", "drug", "implant", "orthodontic", "prosthetic", "other")
MOVEMENT_KINDS = ("receive", "use", "return", "adjust", "void")
LAB_STATUSES = ("sent", "received", "fitted", "remake", "cancelled")
EXPENSE_CATEGORIES = ("rent", "salary", "utilities", "marketing", "supplies", "equipment", "maintenance", "tax",
                      "bank_fee", "supplier", "other")


class Supplier(Base):
    """Who the clinic buys from: material dealers, dental labs, anyone else paid regularly."""

    __tablename__ = "suppliers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="material")
    phone: Mapped[str | None] = mapped_column(String(32))
    tax_code: Mapped[str | None] = mapped_column(String(20))
    address: Mapped[str | None] = mapped_column(String(500))
    note: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("kind IN ('material','lab','other')", name="ck_suppliers_kind"),
        UniqueConstraint("organization_id", "name", name="uq_suppliers_name"),
    )


class Material(Base):
    """Something kept in stock: composite, anaesthetic, gloves, implant fixtures. ``track_lots``: every
    unit is received with a lot / serial number and the system records which patient got which one."""

    __tablename__ = "materials"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False, default="consumable")
    track_lots: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    min_stock_milli: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # Cost of one unit at the last receipt: used for usage that no lot covers (negative stock).
    last_cost_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_materials_code"),
        CheckConstraint("min_stock_milli >= 0", name="ck_materials_min_stock"),
    )


class ServiceMaterial(Base):
    """Standard usage (định mức): one unit of the service uses this much of the material. Taken from stock
    automatically when the service is done."""

    __tablename__ = "service_materials"

    service_id: Mapped[str] = mapped_column(ForeignKey("services.id"), primary_key=True)
    material_id: Mapped[str] = mapped_column(ForeignKey("materials.id"), primary_key=True)
    quantity_milli: Mapped[int] = mapped_column(BigInteger, nullable=False)

    __table_args__ = (CheckConstraint("quantity_milli > 0", name="ck_service_materials_quantity"),)


class GoodsReceipt(Base):
    """Phiếu nhập kho: goods delivered by a supplier, with the supplier's invoice number. Its total is
    owed to the supplier until paid (an expense in the "supplier" category)."""

    __tablename__ = "goods_receipts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    receipt_no: Mapped[str] = mapped_column(String(32), nullable=False)
    invoice_no: Mapped[str | None] = mapped_column(String(64))
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    received_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    total_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # VAT shown on the supplier's invoice (input VAT), part of total_vnd.
    vat_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    note: Mapped[str | None] = mapped_column(String(500))
    voided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    voided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    void_reason: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        UniqueConstraint("organization_id", "receipt_no", name="uq_goods_receipts_no"),
        Index("ix_goods_receipts_branch", "branch_id", "received_at"),
        Index("ix_goods_receipts_supplier", "supplier_id"),
    )


class StockLot(Base):
    """One delivered batch of a material at one branch: lot / serial number, expiry, cost, what is left."""

    __tablename__ = "stock_lots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    material_id: Mapped[str] = mapped_column(ForeignKey("materials.id"), nullable=False)
    goods_receipt_id: Mapped[str | None] = mapped_column(ForeignKey("goods_receipts.id"))
    lot_no: Mapped[str | None] = mapped_column(String(64))
    expiry_day: Mapped[date | None] = mapped_column(Date)
    unit_cost_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity_milli: Mapped[int] = mapped_column(BigInteger, nullable=False)
    left_milli: Mapped[int] = mapped_column(BigInteger, nullable=False)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("quantity_milli > 0 AND left_milli >= 0 AND left_milli <= quantity_milli",
                        name="ck_stock_lots_quantity"),
        CheckConstraint("unit_cost_vnd >= 0", name="ck_stock_lots_cost"),
        Index("ix_stock_lots_material", "branch_id", "material_id", "expiry_day"),
    )


class StockMovement(Base):
    """Every change of stock, signed: received (+), used (−), returned (+, a use undone), adjusted by a
    count (±), voided receipt (−). ``cost_vnd`` is the value moved (positive), for the cost of services."""

    __tablename__ = "stock_movements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    material_id: Mapped[str] = mapped_column(ForeignKey("materials.id"), nullable=False)
    lot_id: Mapped[str | None] = mapped_column(ForeignKey("stock_lots.id"))
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    quantity_milli: Mapped[int] = mapped_column(BigInteger, nullable=False)
    cost_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))
    plan_item_id: Mapped[str | None] = mapped_column(ForeignKey("treatment_plan_items.id"))
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    service_id: Mapped[str | None] = mapped_column(ForeignKey("services.id"))
    reason: Mapped[str | None] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        CheckConstraint("kind IN ('receive','use','return','adjust','void')", name="ck_stock_movements_kind"),
        Index("ix_stock_movements_material", "branch_id", "material_id", "at"),
        Index("ix_stock_movements_booking", "booking_id"),
        Index("ix_stock_movements_plan_item", "plan_item_id"),
        Index("ix_stock_movements_lot", "lot_id"),
    )


class LabOrder(Base):
    """Work sent to a dental lab (crown, bridge, denture, aligner) for a patient: when it is due back,
    what it costs. The cost is owed to the lab once the work comes back."""

    __tablename__ = "lab_orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.id"), nullable=False)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    plan_item_id: Mapped[str | None] = mapped_column(ForeignKey("treatment_plan_items.id"))
    doctor_employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"))
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    tooth: Mapped[str | None] = mapped_column(String(64))
    shade: Mapped[str | None] = mapped_column(String(32))
    cost_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="sent")
    sent_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    due_day: Mapped[date] = mapped_column(Date, nullable=False)
    received_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    fitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    remake_of_id: Mapped[str | None] = mapped_column(ForeignKey("lab_orders.id"))
    remake_reason: Mapped[str | None] = mapped_column(String(500))
    note: Mapped[str | None] = mapped_column(String(500))
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("status IN ('sent','received','fitted','remake','cancelled')", name="ck_lab_orders_status"),
        CheckConstraint("cost_vnd >= 0", name="ck_lab_orders_cost"),
        Index("ix_lab_orders_branch", "branch_id", "status", "due_day"),
        Index("ix_lab_orders_customer", "customer_id"),
    )


class RecurringExpense(Base):
    """A cost that comes back every month (rent, internet, software): listed as "to pay" until recorded."""

    __tablename__ = "recurring_expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    day_of_month: Mapped[int] = mapped_column(Integer, nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False, default="bank_transfer")
    supplier_id: Mapped[str | None] = mapped_column(ForeignKey("suppliers.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        CheckConstraint("day_of_month BETWEEN 1 AND 28", name="ck_recurring_expenses_day"),
        CheckConstraint("amount_vnd > 0", name="ck_recurring_expenses_amount"),
    )


class Expense(Base):
    """Phiếu chi: money paid out. Cash comes out of the front-desk drawer and is counted at closing.
    Category "supplier" pays what is owed for goods or lab work (not a new cost: the cost is the goods)."""

    __tablename__ = "expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    voucher_no: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    paid_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    # The month the cost belongs to (rent paid on the 5th for this month), YYYY-MM.
    period: Mapped[str] = mapped_column(String(7), nullable=False)
    supplier_id: Mapped[str | None] = mapped_column(ForeignKey("suppliers.id"))
    recurring_id: Mapped[str | None] = mapped_column(ForeignKey("recurring_expenses.id"))
    reference: Mapped[str | None] = mapped_column(String(100))
    # VAT on the supplier's invoice for this cost (input VAT), part of amount_vnd.
    vat_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default="0")
    recorded_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    cash_closing_id: Mapped[str | None] = mapped_column(ForeignKey("cash_closings.id"))
    voided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    voided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    void_reason: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        UniqueConstraint("organization_id", "voucher_no", name="uq_expenses_voucher_no"),
        CheckConstraint("amount_vnd > 0", name="ck_expenses_amount"),
        CheckConstraint("method IN ('cash','bank_transfer','card','ewallet')", name="ck_expenses_method"),
        Index("ix_expenses_branch", "branch_id", "paid_at"),
        Index("ix_expenses_supplier", "supplier_id"),
        Index("ix_expenses_recurring", "recurring_id", "period"),
    )
