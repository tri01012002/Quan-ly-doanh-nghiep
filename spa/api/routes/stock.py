"""Money and goods out: suppliers, expenses and fixed monthly costs, materials and standard usage, goods
receipts, stock, counts and write-offs, lot tracing, lab orders."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import (
    CountIn,
    ExpenseIn,
    GoodsReceiptIn,
    LabOrderIn,
    LabReceiveIn,
    LabRemakeIn,
    MaterialIn,
    MaterialUpdate,
    NormsIn,
    RecurringIn,
    RecurringUpdate,
    SupplierIn,
    SupplierUpdate,
    UseIn,
    VoidIn,
    WriteOffIn,
)
from spa.services import expenses, inventory, permissions

router = APIRouter(tags=["stock"])


# ------------------------------------------------------------------ suppliers


@router.get("/suppliers")
def list_suppliers(session: SessionDep, ctx: ContextDep, include_inactive: bool = False) -> list[dict]:
    return expenses.list_suppliers(session, ctx, include_inactive=include_inactive)


@router.post("/suppliers", status_code=status.HTTP_201_CREATED)
def create_supplier(body: SupplierIn, session: SessionDep, ctx: ContextDep) -> dict:
    supplier = expenses.create_supplier(session, ctx, **body.model_dump())
    return {"id": supplier.id, "name": supplier.name, "kind": supplier.kind}


@router.patch("/suppliers/{supplier_id}")
def update_supplier(supplier_id: str, body: SupplierUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    supplier = expenses.update_supplier(session, ctx, supplier_id, **body.model_dump(exclude_unset=True))
    return {"id": supplier.id, "name": supplier.name, "kind": supplier.kind, "is_active": supplier.is_active}


@router.get("/suppliers/{supplier_id}/statement")
def supplier_statement(supplier_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return expenses.supplier_statement(session, ctx, supplier_id)


# ------------------------------------------------------------------ expenses


@router.get("/expenses")
def list_expenses(branch_id: str, start: date, end: date, session: SessionDep, ctx: ContextDep,
                  category: str | None = None) -> dict:
    return expenses.list_expenses(session, ctx, branch_id, start, end, category)


@router.post("/expenses", status_code=status.HTTP_201_CREATED)
def record_expense(body: ExpenseIn, session: SessionDep, ctx: ContextDep) -> dict:
    expense = expenses.record_expense(session, ctx, **body.model_dump())
    return expenses.expenses_out(session, [expense])[0]


@router.post("/expenses/{expense_id}/void")
def void_expense(expense_id: str, body: VoidIn, session: SessionDep, ctx: ContextDep) -> dict:
    expense = expenses.void_expense(session, ctx, expense_id, body.reason)
    return expenses.expenses_out(session, [expense])[0]


@router.get("/fixed-costs")
def fixed_costs(branch_id: str, session: SessionDep, ctx: ContextDep, month: str | None = None) -> list[dict]:
    return expenses.recurring_status(session, ctx, branch_id, month)


@router.post("/fixed-costs", status_code=status.HTTP_201_CREATED)
def create_fixed_cost(body: RecurringIn, session: SessionDep, ctx: ContextDep) -> dict:
    row = expenses.create_recurring(session, ctx, **body.model_dump())
    return {"id": row.id}


@router.patch("/fixed-costs/{recurring_id}")
def update_fixed_cost(recurring_id: str, body: RecurringUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    row = expenses.update_recurring(session, ctx, recurring_id, **body.model_dump(exclude_unset=True))
    return {"id": row.id, "is_active": row.is_active}


# ------------------------------------------------------------------ materials and standard usage


@router.post("/materials", status_code=status.HTTP_201_CREATED)
def create_material(body: MaterialIn, session: SessionDep, ctx: ContextDep) -> dict:
    material = inventory.create_material(session, ctx, **body.model_dump())
    return {"id": material.id, "code": material.code, "name": material.name}


@router.patch("/materials/{material_id}")
def update_material(material_id: str, body: MaterialUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    material = inventory.update_material(session, ctx, material_id, **body.model_dump(exclude_unset=True))
    return {"id": material.id, "is_active": material.is_active}


@router.get("/service-materials")
def service_norms(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return list(inventory.norms(session, ctx).values())


@router.put("/service-materials/{service_id}")
def set_norms(service_id: str, body: NormsIn, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return inventory.set_norms(session, ctx, service_id, [m.model_dump() for m in body.materials])


@router.get("/service-materials/{service_id}/lots")
def lots_for_service(service_id: str, branch_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return inventory.lots_for_service(session, ctx, branch_id, service_id)


# ------------------------------------------------------------------ stock


@router.get("/stock")
def stock(branch_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return inventory.stock(session, ctx, branch_id)


@router.get("/stock/movements")
def movements(branch_id: str, start: date, end: date, session: SessionDep, ctx: ContextDep,
              material_id: str | None = None) -> list[dict]:
    return inventory.movements(session, ctx, branch_id, start, end, material_id)


@router.get("/stock/receipts")
def goods_receipts(branch_id: str, start: date, end: date, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return inventory.goods_receipts(session, ctx, branch_id, start, end)


@router.post("/stock/receipts", status_code=status.HTTP_201_CREATED)
def receive_goods(body: GoodsReceiptIn, session: SessionDep, ctx: ContextDep) -> dict:
    data = body.model_dump()
    receipt = inventory.receive_goods(session, ctx, **data)
    return {"id": receipt.id, "receipt_no": receipt.receipt_no, "total_vnd": receipt.total_vnd}


@router.post("/stock/receipts/{receipt_id}/void")
def void_goods_receipt(receipt_id: str, body: VoidIn, session: SessionDep, ctx: ContextDep) -> dict:
    receipt = inventory.void_goods_receipt(session, ctx, receipt_id, body.reason)
    return {"id": receipt.id, "voided_at": receipt.voided_at}


@router.post("/stock/use")
def use_manually(body: UseIn, session: SessionDep, ctx: ContextDep) -> dict:
    cost = inventory.use_manually(session, ctx, **body.model_dump())
    return {"cost_vnd": cost if permissions.has(session, ctx, "stock.value") else None}


@router.post("/stock/count")
def count_stock(body: CountIn, session: SessionDep, ctx: ContextDep) -> dict:
    return inventory.count_stock(session, ctx, **body.model_dump())


@router.post("/stock/write-off")
def write_off(body: WriteOffIn, session: SessionDep, ctx: ContextDep) -> dict:
    return {"cost_vnd": inventory.write_off(session, ctx, **body.model_dump())}


@router.get("/stock/lots/{lot_id}")
def trace_lot(lot_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return inventory.trace_lot(session, ctx, lot_id)


@router.get("/customers/{customer_id}/materials")
def customer_materials(customer_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return inventory.customer_materials(session, ctx, customer_id)


# ------------------------------------------------------------------ lab orders


def _lab_out(session, ctx, order) -> dict:
    rows = inventory.lab_orders(session, ctx, order.branch_id, open_only=False, customer_id=order.customer_id)
    return next(r for r in rows if r["id"] == order.id)


@router.get("/lab-orders")
def lab_orders(branch_id: str, session: SessionDep, ctx: ContextDep, open_only: bool = True,
               customer_id: str | None = None) -> list[dict]:
    return inventory.lab_orders(session, ctx, branch_id, open_only=open_only, customer_id=customer_id)


@router.post("/lab-orders", status_code=status.HTTP_201_CREATED)
def create_lab_order(body: LabOrderIn, session: SessionDep, ctx: ContextDep) -> dict:
    return _lab_out(session, ctx, inventory.create_lab_order(session, ctx, **body.model_dump()))


@router.post("/lab-orders/{order_id}/receive")
def receive_lab_order(order_id: str, body: LabReceiveIn, session: SessionDep, ctx: ContextDep) -> dict:
    return _lab_out(session, ctx, inventory.receive_lab_order(session, ctx, order_id, body.cost_vnd))


@router.post("/lab-orders/{order_id}/fit")
def fit_lab_order(order_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return _lab_out(session, ctx, inventory.fit_lab_order(session, ctx, order_id))


@router.post("/lab-orders/{order_id}/remake")
def remake_lab_order(order_id: str, body: LabRemakeIn, session: SessionDep, ctx: ContextDep) -> dict:
    return _lab_out(session, ctx, inventory.remake_lab_order(session, ctx, order_id, **body.model_dump()))


@router.post("/lab-orders/{order_id}/cancel")
def cancel_lab_order(order_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return _lab_out(session, ctx, inventory.cancel_lab_order(session, ctx, order_id))
