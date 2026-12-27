"""Stock: materials, standard usage per service (định mức), goods received, usage taken automatically when
a service is done, counts and write-offs, lot / serial tracing, and lab orders.

Usage takes from the lot that expires first (expired lots are skipped: they wait to be written off). If
nothing is left, the usage is still recorded without a lot, so stock goes negative and shows as a warning.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Branch,
    Customer,
    Employee,
    GoodsReceipt,
    LabOrder,
    Material,
    Service,
    ServiceMaterial,
    StockLot,
    StockMovement,
    Supplier,
    TreatmentPlan,
    TreatmentPlanItem,
    User,
)
from spa.models.inventory import MATERIAL_CATEGORIES
from spa.services import commissions, periods, permissions
from spa.services import customers as customer_records
from spa.services.finance import _next_number
from spa.tenancy import TenantContext, load_branch

STOCK_USERS = ("owner", "manager", "accountant", "receptionist")
STOCK_ADMINS = ("owner", "manager", "accountant")
LAB_ROLES = ("owner", "manager", "receptionist", "doctor", "technician", "accountant")
WRITE_OFF_REASONS = ("damaged", "expired", "lost", "other")
EXPIRY_WARNING_DAYS = 30
MAX_MILLI = 10**12
NOT_USED = "none"  # in the lots chosen for a service: this material was not used this time


# ------------------------------------------------------------------ quantities


def to_milli(quantity, code: str = "invalid_quantity", *, allow_zero: bool = False) -> int:
    """Plain number of units (2, 0.25) -> thousandths. Rejects more than three decimals."""
    try:
        value = Decimal(str(quantity)) * 1000
    except (InvalidOperation, TypeError):
        raise InvalidRequest("Invalid quantity", code=code) from None
    if value != value.to_integral_value() or not (0 if allow_zero else 1) <= value <= MAX_MILLI:
        raise InvalidRequest("Quantity must be positive, at most 3 decimals", code=code)
    return int(value)


def units(milli: int | None) -> float:
    return round((milli or 0) / 1000, 3)


def _cost(milli: int, unit_cost: int) -> int:
    return (abs(milli) * unit_cost + 500) // 1000


def _clean(text: str | None, limit: int) -> str | None:
    text = (text or "").strip()
    return text[:limit] or None


# ------------------------------------------------------------------ materials and standard usage


def _material(session: Session, ctx: TenantContext, material_id: str) -> Material:
    material = session.get(Material, material_id)
    if material is None or material.organization_id != ctx.organization_id:
        raise NotFound("Material not found", code="material_not_found")
    return material


def create_material(session: Session, ctx: TenantContext, *, code: str, name: str, unit: str,
                    category: str = "consumable", track_lots: bool = False, min_stock: float = 0) -> Material:
    ctx = permissions.require(session, ctx, "materials.add")
    if category not in MATERIAL_CATEGORIES:
        raise InvalidRequest("Unknown category", code="invalid_material_category")
    code, name, unit = (_clean(code, 32) or "").upper(), _clean(name, 200), _clean(unit, 32)
    if not code or not name or not unit:
        raise InvalidRequest("Code, name and unit are required", code="material_fields")
    if session.execute(select(Material.id).where(Material.organization_id == ctx.organization_id,
                                                 Material.code == code)).first():
        raise Conflict("A material with this code exists", code="material_exists")
    material = Material(organization_id=ctx.organization_id, code=code, name=name, unit=unit, category=category,
                        track_lots=track_lots, min_stock_milli=to_milli(min_stock, allow_zero=True))
    session.add(material)
    session.commit()
    return material


def update_material(session: Session, ctx: TenantContext, material_id: str, **fields) -> Material:
    ctx = permissions.require(session, ctx, "materials.edit")
    material = _material(session, ctx, material_id)
    if fields.get("name") is not None:
        material.name = _clean(fields["name"], 200) or material.name
    if fields.get("unit") is not None:
        material.unit = _clean(fields["unit"], 32) or material.unit
    if fields.get("category") is not None:
        if fields["category"] not in MATERIAL_CATEGORIES:
            raise InvalidRequest("Unknown category", code="invalid_material_category")
        material.category = fields["category"]
    if fields.get("track_lots") is not None:
        material.track_lots = fields["track_lots"]
    if fields.get("min_stock") is not None:
        material.min_stock_milli = to_milli(fields["min_stock"], allow_zero=True)
    if fields.get("is_active") is not None:
        material.is_active = fields["is_active"]
    session.commit()
    return material


def set_norms(session: Session, ctx: TenantContext, service_id: str, rows: list[dict]) -> list[dict]:
    """Replace a service's standard usage. Owner only, like prices: it sets the cost of every service."""
    ctx = permissions.require(session, ctx, "services.materials")
    service = session.get(Service, service_id)
    if service is None or service.organization_id != ctx.organization_id:
        raise NotFound("Service not found")
    seen = set()
    for r in rows:
        _material(session, ctx, r["material_id"])
        if r["material_id"] in seen:
            raise InvalidRequest("A material is listed twice", code="norm_duplicate")
        seen.add(r["material_id"])
    for old in session.execute(select(ServiceMaterial).where(ServiceMaterial.service_id == service.id)).scalars():
        session.delete(old)
    session.flush()
    for r in rows:
        session.add(ServiceMaterial(service_id=service.id, material_id=r["material_id"],
                                    quantity_milli=to_milli(r["quantity"])))
    session.commit()
    return norms(session, ctx)[service.id]["materials"] if rows else []


def norms(session: Session, ctx: TenantContext) -> dict[str, dict]:
    """{service_id: {service, materials[], cost_vnd}}: the material cost of one unit of each service, at
    the last purchase price."""
    ctx = permissions.require(session, ctx, "stock.view")
    services = session.execute(select(Service).where(Service.organization_id == ctx.organization_id,
                                                     Service.is_active.is_(True)).order_by(Service.name)).scalars().all()
    rows = session.execute(select(ServiceMaterial, Material).join(Material, Material.id == ServiceMaterial.material_id)
                           .where(Material.organization_id == ctx.organization_id)).all()
    by_service: dict[str, list] = defaultdict(list)
    for norm, m in rows:
        by_service[norm.service_id].append({"material_id": m.id, "code": m.code, "name": m.name, "unit": m.unit,
                                            "quantity": units(norm.quantity_milli),
                                            "cost_vnd": _cost(norm.quantity_milli, m.last_cost_vnd)})
    out = {s.id: {"service_id": s.id, "service_name": s.name, "price_vnd": s.price_vnd,
                  "materials": by_service[s.id], "cost_vnd": sum(r["cost_vnd"] for r in by_service[s.id])}
           for s in services}
    for row in out.values():
        _hide_costs(session, ctx, [row, *row["materials"]])
    return out


# ------------------------------------------------------------------ receiving goods


def receive_goods(session: Session, ctx: TenantContext, *, branch_id: str, supplier_id: str, lines: list[dict],
                  invoice_no: str | None = None, note: str | None = None, vat_vnd: int = 0) -> GoodsReceipt:
    """Phiếu nhập: each line becomes a lot (with its lot / serial number and expiry). Materials tracked
    by lot need a lot number on every line."""
    ctx = permissions.require(session, ctx, "stock.receive")
    branch = load_branch(session, ctx, branch_id)
    supplier = session.get(Supplier, supplier_id)
    if supplier is None or supplier.organization_id != ctx.organization_id:
        raise NotFound("Supplier not found", code="supplier_not_found")
    if not 1 <= len(lines) <= 100:
        raise InvalidRequest("1 to 100 lines", code="receipt_lines")
    today = timeutil.local_today(branch.timezone)
    prepared = []
    for line in lines:
        material = _material(session, ctx, line["material_id"])
        milli = to_milli(line["quantity"])
        cost = line.get("unit_cost_vnd")
        if cost is None or not 0 <= cost <= commissions.MAX_AMOUNT:
            raise InvalidRequest("Unit cost out of range", code="invalid_amount")
        lot_no = _clean(line.get("lot_no"), 64)
        if material.track_lots and not lot_no:
            raise InvalidRequest(f"{material.name}: enter the lot / serial number", code="lot_required",
                                 details={"material": material.name})
        expiry = line.get("expiry_day")
        if expiry is not None and expiry < today:
            raise InvalidRequest(f"{material.name} is already expired", code="expired_goods",
                                 details={"material": material.name})
        prepared.append((material, milli, cost, lot_no, expiry))
    now = timeutil.now()
    total = sum(_cost(milli, cost) for _, milli, cost, _, _ in prepared)
    if vat_vnd and (vat_vnd < 0 or vat_vnd >= total):
        raise InvalidRequest("VAT must be part of the total", code="invalid_vat_amount")
    receipt = GoodsReceipt(organization_id=ctx.organization_id, branch_id=branch_id, supplier_id=supplier.id,
                           receipt_no=_next_number(session, ctx.organization_id, "PN", today.year),
                           invoice_no=_clean(invoice_no, 64), received_at=now, received_by_user_id=ctx.user_id,
                           total_vnd=total, vat_vnd=vat_vnd or 0, note=_clean(note, 500))
    session.add(receipt)
    session.flush()
    for material, milli, cost, lot_no, expiry in prepared:
        short = -int(session.execute(select(func.coalesce(func.sum(StockMovement.quantity_milli), 0)).where(
            StockMovement.branch_id == branch_id, StockMovement.material_id == material.id,
            StockMovement.lot_id.is_(None))).scalar_one())
        lot = StockLot(organization_id=ctx.organization_id, branch_id=branch_id, material_id=material.id,
                       goods_receipt_id=receipt.id, lot_no=lot_no, expiry_day=expiry, unit_cost_vnd=cost,
                       quantity_milli=milli, left_milli=milli, received_at=now)
        session.add(lot)
        session.flush()
        session.add(StockMovement(organization_id=ctx.organization_id, branch_id=branch_id, material_id=material.id,
                                  lot_id=lot.id, kind="receive", quantity_milli=milli, cost_vnd=_cost(milli, cost),
                                  at=now, user_id=ctx.user_id))
        if short > 0:
            # Used before it was received (negative stock): it comes out of this lot now, so what is left in the lots
            # is what is on the shelf. The total does not change.
            part = min(short, milli)
            lot.left_milli -= part
            for lot_id, sign in ((lot.id, -1), (None, 1)):
                session.add(StockMovement(organization_id=ctx.organization_id, branch_id=branch_id,
                                          material_id=material.id, lot_id=lot_id, kind="adjust", reason="settle",
                                          quantity_milli=sign * part, cost_vnd=_cost(part, cost), at=now,
                                          user_id=ctx.user_id, note="Bù phần đã dùng khi kho âm"))
            session.flush()
        material.last_cost_vnd = cost
    session.commit()
    return receipt


def void_goods_receipt(session: Session, ctx: TenantContext, receipt_id: str, reason: str | None) -> GoodsReceipt:
    """Entered by mistake, nothing of it used yet: stock goes back out and nothing is owed."""
    ctx = permissions.require(session, ctx, "stock.void")
    receipt = session.get(GoodsReceipt, receipt_id)
    if receipt is None or receipt.organization_id != ctx.organization_id:
        raise NotFound("Goods receipt not found", code="goods_receipt_not_found")
    ctx.check_branch(receipt.branch_id)
    reason = _clean(reason, 500)
    if not reason:
        raise InvalidRequest("Say why", code="void_reason_required")
    if receipt.voided_at is not None:
        raise Conflict("Already cancelled", code="goods_receipt_voided")
    periods.ensure_open_at(session, receipt.branch_id, receipt.received_at, "goods_receipt")
    lots = session.execute(select(StockLot).where(StockLot.goods_receipt_id == receipt.id)).scalars().all()
    if any(lot.left_milli != lot.quantity_milli for lot in lots):
        raise Conflict("Some of these goods were already used; count the stock instead", code="receipt_stock_used")
    now = timeutil.now()
    for lot in lots:
        session.add(StockMovement(organization_id=receipt.organization_id, branch_id=receipt.branch_id,
                                  material_id=lot.material_id, lot_id=lot.id, kind="void",
                                  quantity_milli=-lot.left_milli, cost_vnd=_cost(lot.left_milli, lot.unit_cost_vnd),
                                  at=now, user_id=ctx.user_id, note=reason))
        lot.left_milli = 0
    receipt.voided_at = now
    receipt.voided_by_user_id = ctx.user_id
    receipt.void_reason = reason
    session.flush()
    for lot in lots:  # its price was a mistake too: back to the last one really paid
        material = session.get(Material, lot.material_id)
        if material.last_cost_vnd == lot.unit_cost_vnd:
            material.last_cost_vnd = session.execute(select(StockLot.unit_cost_vnd).join(
                GoodsReceipt, GoodsReceipt.id == StockLot.goods_receipt_id).where(
                StockLot.material_id == material.id, GoodsReceipt.voided_at.is_(None))
                .order_by(StockLot.received_at.desc()).limit(1)).scalar() or 0
    session.commit()
    return receipt


def goods_receipts(session: Session, ctx: TenantContext, branch_id: str, start_day: date, end_day: date) -> list[dict]:
    ctx = permissions.require(session, ctx, "stock.receive")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    rows = session.execute(select(GoodsReceipt).where(GoodsReceipt.branch_id == branch_id, GoodsReceipt.received_at >= start,
                                                      GoodsReceipt.received_at < end)
                           .order_by(GoodsReceipt.received_at.desc())).scalars().all()
    if not rows:
        return []
    suppliers = dict(session.execute(select(Supplier.id, Supplier.name).where(Supplier.id.in_({r.supplier_id for r in rows}))).all())
    users = dict(session.execute(select(User.id, User.full_name).where(User.id.in_({r.received_by_user_id for r in rows}))).all())
    lots = session.execute(select(StockLot, Material).join(Material, Material.id == StockLot.material_id)
                           .where(StockLot.goods_receipt_id.in_([r.id for r in rows]))).all()
    lines: dict[str, list] = defaultdict(list)
    for lot, m in lots:
        lines[lot.goods_receipt_id].append({"material": m.name, "unit": m.unit, "quantity": units(lot.quantity_milli),
                                            "unit_cost_vnd": lot.unit_cost_vnd, "lot_no": lot.lot_no,
                                            "expiry_day": lot.expiry_day, "left": units(lot.left_milli)})
    return [{"id": r.id, "receipt_no": r.receipt_no, "invoice_no": r.invoice_no, "received_at": r.received_at,
             "supplier_id": r.supplier_id, "supplier_name": suppliers.get(r.supplier_id),
             "received_by": users.get(r.received_by_user_id), "total_vnd": r.total_vnd, "vat_vnd": r.vat_vnd, "note": r.note,
             "voided_at": r.voided_at, "void_reason": r.void_reason, "lines": lines[r.id]} for r in rows]


# ------------------------------------------------------------------ taking from stock


def _take(session: Session, *, organization_id: str, branch_id: str, material: Material, milli: int, kind: str,
          user_id: str | None, lot: StockLot | None = None, today: date | None = None, **refs) -> int:
    """Remove ``milli`` from stock: from ``lot`` if given, else the earliest-expiring usable lots; the rest
    without a lot (negative stock). Returns the cost taken."""
    now = timeutil.now()
    cost = 0
    remaining = milli
    if lot is not None:
        candidates = [lot]
    else:
        query = (select(StockLot).where(StockLot.branch_id == branch_id, StockLot.material_id == material.id,
                                        StockLot.left_milli > 0)
                 .order_by(StockLot.expiry_day.is_(None), StockLot.expiry_day, StockLot.received_at))
        if today is not None:
            query = query.where(or_(StockLot.expiry_day.is_(None), StockLot.expiry_day >= today))
        candidates = session.execute(query).scalars().all()
    for candidate in candidates:
        if remaining <= 0:
            break
        part = min(remaining, candidate.left_milli)
        if part <= 0:
            continue
        candidate.left_milli -= part
        part_cost = _cost(part, candidate.unit_cost_vnd)
        cost += part_cost
        session.add(StockMovement(organization_id=organization_id, branch_id=branch_id, material_id=material.id,
                                  lot_id=candidate.id, kind=kind, quantity_milli=-part, cost_vnd=part_cost, at=now,
                                  user_id=user_id, **refs))
        remaining -= part
    if remaining > 0:
        if lot is not None:
            raise Conflict("Not that much left in this lot", code="lot_insufficient",
                           details={"left": units(lot.left_milli)})
        part_cost = _cost(remaining, material.last_cost_vnd)
        cost += part_cost
        session.add(StockMovement(organization_id=organization_id, branch_id=branch_id, material_id=material.id,
                                  lot_id=None, kind=kind, quantity_milli=-remaining, cost_vnd=part_cost, at=now,
                                  user_id=user_id, **refs))
    return cost


def consume_for_service(session: Session, *, organization_id: str, branch_id: str, service_id: str, factor: int,
                        user_id: str | None, booking_id: str | None = None, plan_item_id: str | None = None,
                        customer_id: str | None = None, lots: dict[str, str] | None = None,
                        ctx: TenantContext | None = None) -> int:
    """Take the standard usage of ``factor`` units of a service. ``lots``: {material_id: lot_id} chosen by
    the doctor (the implant actually placed), or ``NOT_USED`` when this stage did not use it (a crown
    fitted on an implant placed months ago); otherwise the lot expiring first. Does not commit."""
    branch = session.get(Branch, branch_id)
    today = timeutil.local_today(branch.timezone)
    lots = lots or {}
    total = 0
    for norm, material in session.execute(select(ServiceMaterial, Material).join(
            Material, Material.id == ServiceMaterial.material_id).where(ServiceMaterial.service_id == service_id)).all():
        lot = None
        if lots.get(material.id) == NOT_USED:
            continue
        if lots.get(material.id):
            lot = session.get(StockLot, lots[material.id])
            if lot is None or lot.material_id != material.id or lot.branch_id != branch_id:
                raise NotFound("Lot not found", code="lot_not_found")
        total += _take(session, organization_id=organization_id, branch_id=branch_id, material=material,
                       milli=norm.quantity_milli * factor, kind="use", user_id=user_id, today=today, lot=lot,
                       booking_id=booking_id, plan_item_id=plan_item_id, customer_id=customer_id, service_id=service_id)
    return total


def lots_for_service(session: Session, ctx: TenantContext, branch_id: str, service_id: str) -> list[dict]:
    """Lot-tracked materials a service uses, with the lots on the shelf: to pick the one placed."""
    ctx = permissions.require(session, ctx, "stock.view")
    branch = load_branch(session, ctx, branch_id)
    today = timeutil.local_today(branch.timezone)
    out = []
    for norm, material in session.execute(select(ServiceMaterial, Material).join(
            Material, Material.id == ServiceMaterial.material_id).where(
            ServiceMaterial.service_id == service_id, Material.track_lots.is_(True))).all():
        lots = session.execute(select(StockLot).where(StockLot.branch_id == branch.id,
                                                      StockLot.material_id == material.id, StockLot.left_milli > 0)
                               .order_by(StockLot.expiry_day.is_(None), StockLot.expiry_day)).scalars().all()
        out.append({"material_id": material.id, "name": material.name, "unit": material.unit,
                    "quantity": units(norm.quantity_milli),
                    "lots": [{"id": l.id, "lot_no": l.lot_no, "expiry_day": l.expiry_day, "left": units(l.left_milli),
                              "expired": bool(l.expiry_day and l.expiry_day < today)} for l in lots]})
    return out


def reverse_usage(session: Session, *, user_id: str | None, booking_id: str | None = None,
                  plan_item_id: str | None = None) -> None:
    """Put back what was taken for a booking (only its own usage, not a plan line's) or a plan line.
    Does not commit."""
    query = select(StockMovement).where(StockMovement.kind.in_(("use", "return")))
    if plan_item_id is not None:
        query = query.where(StockMovement.plan_item_id == plan_item_id)
    else:
        query = query.where(StockMovement.booking_id == booking_id, StockMovement.plan_item_id.is_(None))
    net: dict[tuple, list] = defaultdict(lambda: [0, 0, None])
    for m in session.execute(query).scalars():
        key = (m.branch_id, m.material_id, m.lot_id)
        net[key][0] += m.quantity_milli
        net[key][1] += m.cost_vnd if m.quantity_milli < 0 else -m.cost_vnd
        net[key][2] = m
    now = timeutil.now()
    for (branch_id, material_id, lot_id), (quantity, cost, sample) in net.items():
        if quantity >= 0:
            continue
        if lot_id is not None:
            session.get(StockLot, lot_id).left_milli += -quantity
        session.add(StockMovement(organization_id=sample.organization_id, branch_id=branch_id, material_id=material_id,
                                  lot_id=lot_id, kind="return", quantity_milli=-quantity, cost_vnd=max(cost, 0), at=now,
                                  user_id=user_id, booking_id=sample.booking_id, plan_item_id=sample.plan_item_id,
                                  customer_id=sample.customer_id, service_id=sample.service_id))


def use_manually(session: Session, ctx: TenantContext, *, branch_id: str, material_id: str, quantity: float,
                 lot_id: str | None = None, customer_id: str | None = None, note: str | None = None) -> int:
    """Xuất dùng: something used that no service's standard usage covers (shared gloves, a spare implant)."""
    ctx = permissions.require(session, ctx, "stock.use")
    branch = load_branch(session, ctx, branch_id)
    material = _material(session, ctx, material_id)
    lot = _lot(session, ctx, lot_id, material) if lot_id else None
    if lot is not None and lot.branch_id != branch.id:
        raise NotFound("Lot not found", code="lot_not_found")
    if customer_id is not None:
        customer = session.get(Customer, customer_id)
        if customer is None or customer.organization_id != ctx.organization_id:
            raise NotFound("Customer not found")
        customer_records.check_served(session, ctx, customer.id)
    cost = _take(session, organization_id=ctx.organization_id, branch_id=branch.id, material=material,
                 milli=to_milli(quantity), kind="use", user_id=ctx.user_id, lot=lot,
                 today=timeutil.local_today(branch.timezone), customer_id=customer_id, note=_clean(note, 500))
    session.commit()
    return cost


def _lot(session: Session, ctx: TenantContext, lot_id: str, material: Material | None = None) -> StockLot:
    lot = session.get(StockLot, lot_id)
    if lot is None or lot.organization_id != ctx.organization_id or (material and lot.material_id != material.id):
        raise NotFound("Lot not found", code="lot_not_found")
    ctx.check_branch(lot.branch_id)
    return lot


def on_hand(session: Session, branch_id: str, material_id: str) -> int:
    return int(session.execute(select(func.coalesce(func.sum(StockMovement.quantity_milli), 0)).where(
        StockMovement.branch_id == branch_id, StockMovement.material_id == material_id)).scalar_one())


def count_stock(session: Session, ctx: TenantContext, *, branch_id: str, material_id: str, counted: float,
                note: str | None = None) -> dict:
    """Kiểm kê: set what is on the shelf. Less than the books: taken from the earliest lots (expired first);
    more: added as a lot without number at the last cost."""
    ctx = permissions.require(session, ctx, "stock.count")
    branch = load_branch(session, ctx, branch_id)
    material = _material(session, ctx, material_id)
    counted_milli = to_milli(counted, allow_zero=True)
    before = on_hand(session, branch.id, material.id)
    diff = counted_milli - before
    now = timeutil.now()
    if diff < 0:
        # Only lots with something left can lose it; negative stock (no lot) is covered first by the count.
        lots_left = sum(l.left_milli for l in session.execute(select(StockLot).where(
            StockLot.branch_id == branch.id, StockLot.material_id == material.id)).scalars())
        _take(session, organization_id=ctx.organization_id, branch_id=branch.id, material=material,
              milli=min(-diff, lots_left), kind="adjust", user_id=ctx.user_id, reason="count", note=_clean(note, 500))
        if -diff > lots_left:
            session.add(StockMovement(organization_id=ctx.organization_id, branch_id=branch.id, material_id=material.id,
                                      kind="adjust", quantity_milli=-(-diff - lots_left),
                                      cost_vnd=_cost(-diff - lots_left, material.last_cost_vnd), at=now,
                                      user_id=ctx.user_id, reason="count", note=_clean(note, 500)))
    elif diff > 0:
        if before < 0:
            # Usage recorded without stock: the count settles it, no new lot for that part.
            covered = min(diff, -before)
            session.add(StockMovement(organization_id=ctx.organization_id, branch_id=branch.id, material_id=material.id,
                                      kind="adjust", quantity_milli=covered, cost_vnd=_cost(covered, material.last_cost_vnd),
                                      at=now, user_id=ctx.user_id, reason="count", note=_clean(note, 500)))
            diff -= covered
        if diff > 0:
            lot = StockLot(organization_id=ctx.organization_id, branch_id=branch.id, material_id=material.id,
                           unit_cost_vnd=material.last_cost_vnd, quantity_milli=diff, left_milli=diff, received_at=now)
            session.add(lot)
            session.flush()
            session.add(StockMovement(organization_id=ctx.organization_id, branch_id=branch.id, material_id=material.id,
                                      lot_id=lot.id, kind="adjust", quantity_milli=diff,
                                      cost_vnd=_cost(diff, material.last_cost_vnd), at=now, user_id=ctx.user_id,
                                      reason="count", note=_clean(note, 500)))
    session.commit()
    return {"before": units(before), "counted": units(counted_milli), "difference": units(counted_milli - before)}


def write_off(session: Session, ctx: TenantContext, *, lot_id: str, quantity: float, reason: str,
              note: str | None = None) -> int:
    """Hủy hàng: expired, damaged, lost; from a given lot. Returns the value written off."""
    ctx = permissions.require(session, ctx, "stock.write_off")
    if reason not in WRITE_OFF_REASONS:
        raise InvalidRequest("Unknown reason", code="invalid_reason")
    lot = _lot(session, ctx, lot_id)
    material = session.get(Material, lot.material_id)
    cost = _take(session, organization_id=ctx.organization_id, branch_id=lot.branch_id, material=material,
                 milli=to_milli(quantity), kind="adjust", user_id=ctx.user_id, lot=lot, reason=reason,
                 note=_clean(note, 500))
    session.commit()
    return cost


# ------------------------------------------------------------------ overviews


def stock(session: Session, ctx: TenantContext, branch_id: str) -> dict:
    """Every material at the branch: on hand, value, minimum, usage over 30 days, days it lasts, lots."""
    ctx = permissions.require(session, ctx, "stock.view")
    branch = load_branch(session, ctx, branch_id)
    today = timeutil.local_today(branch.timezone)
    since = timeutil.now() - timedelta(days=30)
    materials = session.execute(select(Material).where(Material.organization_id == ctx.organization_id)
                                .order_by(Material.name)).scalars().all()
    totals = dict(session.execute(select(StockMovement.material_id, func.sum(StockMovement.quantity_milli)).where(
        StockMovement.branch_id == branch_id).group_by(StockMovement.material_id)).all())
    used = dict(session.execute(select(StockMovement.material_id, func.sum(StockMovement.quantity_milli)).where(
        StockMovement.branch_id == branch_id, StockMovement.kind.in_(("use", "return")), StockMovement.at >= since)
        .group_by(StockMovement.material_id)).all())
    lots: dict[str, list] = defaultdict(list)
    for lot in session.execute(select(StockLot).where(StockLot.branch_id == branch_id, StockLot.left_milli > 0)
                               .order_by(StockLot.expiry_day.is_(None), StockLot.expiry_day)).scalars():
        lots[lot.material_id].append(lot)
    rows = []
    for m in materials:
        quantity = int(totals.get(m.id) or 0)
        if not m.is_active and quantity == 0:
            continue
        mine = lots[m.id]
        usage = -int(used.get(m.id) or 0)
        expiring = [l for l in mine if l.expiry_day and today <= l.expiry_day <= today + timedelta(days=EXPIRY_WARNING_DAYS)]
        expired = [l for l in mine if l.expiry_day and l.expiry_day < today]
        rows.append({
            "id": m.id, "code": m.code, "name": m.name, "unit": m.unit, "category": m.category,
            "track_lots": m.track_lots, "is_active": m.is_active, "min_stock": units(m.min_stock_milli),
            "on_hand": units(quantity), "value_vnd": sum(_cost(l.left_milli, l.unit_cost_vnd) for l in mine),
            "last_cost_vnd": m.last_cost_vnd, "used_30d": units(usage),
            "days_left": int(quantity / (usage / 30)) if usage > 0 and quantity > 0 else None,
            "low": m.is_active and quantity < m.min_stock_milli, "negative": quantity < 0,
            "expiring": units(sum(l.left_milli for l in expiring)), "expired": units(sum(l.left_milli for l in expired)),
            "lots": [{"id": l.id, "lot_no": l.lot_no, "expiry_day": l.expiry_day, "left": units(l.left_milli),
                      "unit_cost_vnd": l.unit_cost_vnd, "expired": bool(l.expiry_day and l.expiry_day < today)}
                     for l in mine],
        })
    total = sum(r["value_vnd"] for r in rows)
    see_value = permissions.has(session, ctx, "stock.value")
    if not see_value:  # quantities only: no cost, no total (test sheet: "nhân viên không được xem tiền tổng kho")
        total = None
        for r in rows:
            r["value_vnd"] = r["last_cost_vnd"] = None
            for lot in r["lots"]:
                lot["unit_cost_vnd"] = None
    return {
        "materials": rows, "value_vnd": total, "sees_value": see_value,
        "low": len([r for r in rows if r["low"]]), "negative": len([r for r in rows if r["negative"]]),
        "expiring": len([r for r in rows if r["expiring"]]), "expired": len([r for r in rows if r["expired"]]),
    }


def movements(session: Session, ctx: TenantContext, branch_id: str, start_day: date, end_day: date,
              material_id: str | None = None) -> list[dict]:
    ctx = permissions.require(session, ctx, "stock.receive")
    branch = load_branch(session, ctx, branch_id)
    start, end = timeutil.range_bounds(start_day, end_day, branch.timezone)
    query = select(StockMovement).where(StockMovement.branch_id == branch_id, StockMovement.at >= start,
                                        StockMovement.at < end)
    if material_id:
        query = query.where(StockMovement.material_id == material_id)
    rows = session.execute(query.order_by(StockMovement.at.desc()).limit(500)).scalars().all()
    return _hide_costs(session, ctx, _movements_out(session, ctx, rows))


def _hide_costs(session: Session, ctx: TenantContext, rows: list[dict]) -> list[dict]:
    if not permissions.has(session, ctx, "stock.value"):
        for r in rows:
            for key in ("cost_vnd", "unit_cost_vnd"):
                if key in r:
                    r[key] = None
    return rows


def _movements_out(session: Session, ctx: TenantContext, rows: list[StockMovement]) -> list[dict]:
    if not rows:
        return []
    materials = {m.id: m for m in session.execute(select(Material).where(Material.id.in_({r.material_id for r in rows}))).scalars()}
    lots = dict(session.execute(select(StockLot.id, StockLot.lot_no).where(StockLot.id.in_({r.lot_id for r in rows if r.lot_id}))).all())
    customers = customer_records.names(session, ctx, [r.customer_id for r in rows])
    services = dict(session.execute(select(Service.id, Service.name).where(Service.id.in_({r.service_id for r in rows if r.service_id}))).all())
    users = dict(session.execute(select(User.id, User.full_name).where(User.id.in_({r.user_id for r in rows if r.user_id}))).all())
    return [{"id": r.id, "at": r.at, "kind": r.kind, "reason": r.reason, "material_id": r.material_id,
             "material": materials[r.material_id].name, "unit": materials[r.material_id].unit,
             "quantity": units(r.quantity_milli), "cost_vnd": r.cost_vnd, "lot_no": lots.get(r.lot_id),
             "customer_id": r.customer_id, "customer_name": customers.get(r.customer_id),
             "service_name": services.get(r.service_id), "booking_id": r.booking_id, "plan_item_id": r.plan_item_id,
             "user": users.get(r.user_id), "note": r.note} for r in rows]


def trace_lot(session: Session, ctx: TenantContext, lot_id: str) -> dict:
    """Truy xuất: which patients got material from this lot (a recalled implant batch)."""
    ctx = permissions.require(session, ctx, "stock.view")
    lot = _lot(session, ctx, lot_id)
    material = session.get(Material, lot.material_id)
    rows = session.execute(select(StockMovement).where(StockMovement.lot_id == lot.id)
                           .order_by(StockMovement.at)).scalars().all()
    return {"lot_no": lot.lot_no, "material": material.name, "expiry_day": lot.expiry_day,
            "quantity": units(lot.quantity_milli), "left": units(lot.left_milli),
            "movements": _hide_costs(session, ctx, _movements_out(session, ctx, rows))}


def customer_materials(session: Session, ctx: TenantContext, customer_id: str) -> list[dict]:
    """Lot-tracked materials (implants) a patient received: for their record and warranty."""
    ctx = permissions.require(session, ctx, "stock.view")
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or (
            not customer_records.can_serve(session, ctx, customer.id)):
        raise NotFound("Customer not found")
    rows = session.execute(select(StockMovement).join(Material, Material.id == StockMovement.material_id).where(
        StockMovement.customer_id == customer.id, Material.track_lots.is_(True),
        StockMovement.kind.in_(("use", "return"))).order_by(StockMovement.at)).scalars().all()
    net: dict[tuple, dict] = {}
    for row in _hide_costs(session, ctx, _movements_out(session, ctx, rows)):
        key = (row["material_id"], row["lot_no"], row["plan_item_id"] or row["booking_id"])
        entry = net.setdefault(key, {**row, "quantity": 0.0})
        entry["quantity"] = round(entry["quantity"] - row["quantity"], 3)
    return [r for r in net.values() if r["quantity"] > 0]


# ------------------------------------------------------------------ lab orders


def _lab(session: Session, ctx: TenantContext, order_id: str) -> LabOrder:
    order = session.get(LabOrder, order_id)
    if order is None or order.organization_id != ctx.organization_id:
        raise NotFound("Lab order not found", code="lab_order_not_found")
    ctx.check_branch(order.branch_id)
    customer_records.check_served(session, ctx, order.customer_id)
    return order


def create_lab_order(session: Session, ctx: TenantContext, *, branch_id: str, supplier_id: str, customer_id: str,
                     description: str, due_day: date, cost_vnd: int = 0, tooth: str | None = None,
                     shade: str | None = None, plan_item_id: str | None = None, doctor_employee_id: str | None = None,
                     note: str | None = None, remake_of_id: str | None = None) -> LabOrder:
    ctx = permissions.require(session, ctx, "labo.add")
    branch = load_branch(session, ctx, branch_id)
    supplier = session.get(Supplier, supplier_id)
    if supplier is None or supplier.organization_id != ctx.organization_id:
        raise NotFound("Supplier not found", code="supplier_not_found")
    if supplier.kind != "lab":
        raise InvalidRequest("That supplier is not a lab", code="supplier_not_lab")
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or customer.deleted_at is not None:
        raise NotFound("Customer not found")
    customer_records.check_served(session, ctx, customer.id)
    if plan_item_id is not None:
        item = session.get(TreatmentPlanItem, plan_item_id)
        owner = session.get(TreatmentPlan, item.plan_id) if item is not None else None
        if owner is None or owner.customer_id != customer.id:
            raise NotFound("Plan item not found", code="plan_item_not_found")
    if doctor_employee_id is None and ctx.role in ("doctor", "technician"):
        doctor_employee_id = ctx.employee_id
    if doctor_employee_id is not None:
        doctor = session.get(Employee, doctor_employee_id)
        if doctor is None or doctor.organization_id != ctx.organization_id:
            raise NotFound("Employee not found")
    if due_day < timeutil.local_today(branch.timezone):
        raise InvalidRequest("The due date is in the past", code="lab_due_past")
    if not 0 <= cost_vnd <= commissions.MAX_AMOUNT:
        raise InvalidRequest("Amount out of range", code="invalid_amount")
    description = _clean(description, 200)
    if not description:
        raise InvalidRequest("Say what is ordered", code="lab_description")
    order = LabOrder(organization_id=ctx.organization_id, branch_id=branch_id, supplier_id=supplier.id,
                     customer_id=customer.id, plan_item_id=plan_item_id, doctor_employee_id=doctor_employee_id,
                     description=description, tooth=_clean(tooth, 64), shade=_clean(shade, 32), cost_vnd=cost_vnd,
                     due_day=due_day, note=_clean(note, 500), remake_of_id=remake_of_id, created_by_user_id=ctx.user_id)
    session.add(order)
    session.commit()
    return order


def receive_lab_order(session: Session, ctx: TenantContext, order_id: str, cost_vnd: int | None = None) -> LabOrder:
    """The work came back: from now on its cost is owed to the lab."""
    ctx = permissions.require(session, ctx, "labo.edit")
    order = _lab(session, ctx, order_id)
    if order.status != "sent":
        raise Conflict("Only work still at the lab can be received", code="lab_not_sent")
    if cost_vnd is not None:
        if not 0 <= cost_vnd <= commissions.MAX_AMOUNT:
            raise InvalidRequest("Amount out of range", code="invalid_amount")
        if cost_vnd != order.cost_vnd and ctx.role == "technician":
            # What is owed to the lab: the front desk or accounting enters the bill.
            raise Forbidden("The front desk or accounting changes the lab's price", code="role_forbidden")
        order.cost_vnd = cost_vnd
    order.status = "received"
    order.received_at = timeutil.now()
    session.commit()
    return order


def fit_lab_order(session: Session, ctx: TenantContext, order_id: str) -> LabOrder:
    ctx = permissions.require(session, ctx, "labo.edit")
    order = _lab(session, ctx, order_id)
    if order.status != "received":
        raise Conflict("Receive the work before fitting it", code="lab_not_received")
    order.status = "fitted"
    order.fitted_at = timeutil.now()
    session.commit()
    return order


def remake_lab_order(session: Session, ctx: TenantContext, order_id: str, *, reason: str, due_day: date,
                     cost_vnd: int = 0) -> LabOrder:
    """Did not fit (colour, bite): sent back. The new order usually costs nothing (the lab's mistake)."""
    ctx = permissions.require(session, ctx, "labo.edit")
    order = _lab(session, ctx, order_id)
    if order.status not in ("received", "fitted"):
        raise Conflict("Only work that came back can be remade", code="lab_not_received")
    reason = _clean(reason, 500)
    if not reason:
        raise InvalidRequest("Say why it is remade", code="remake_reason_required")
    order.status = "remake"
    order.remake_reason = reason
    session.flush()
    return create_lab_order(session, ctx, branch_id=order.branch_id, supplier_id=order.supplier_id,
                            customer_id=order.customer_id, description=order.description, due_day=due_day,
                            cost_vnd=cost_vnd, tooth=order.tooth, shade=order.shade, plan_item_id=order.plan_item_id,
                            doctor_employee_id=order.doctor_employee_id, note=f"Làm lại: {reason}",
                            remake_of_id=order.id)


def cancel_lab_order(session: Session, ctx: TenantContext, order_id: str) -> LabOrder:
    ctx = permissions.require(session, ctx, "labo.cancel")
    order = _lab(session, ctx, order_id)
    if order.status != "sent":
        raise Conflict("Only work still at the lab can be cancelled", code="lab_not_sent")
    order.status = "cancelled"
    session.commit()
    return order


def lab_orders(session: Session, ctx: TenantContext, branch_id: str, *, open_only: bool = True,
               customer_id: str | None = None) -> list[dict]:
    ctx = permissions.require(session, ctx, "labo.view")
    branch = load_branch(session, ctx, branch_id)
    today = timeutil.local_today(branch.timezone)
    query = select(LabOrder).where(LabOrder.branch_id == branch_id)
    if open_only:
        query = query.where(LabOrder.status.in_(("sent", "received")))
    if customer_id:
        query = query.where(LabOrder.customer_id == customer_id)
    rows = session.execute(query.order_by(LabOrder.due_day.desc() if not open_only else LabOrder.due_day)
                           .limit(300)).scalars().all()
    hidden = customer_records.hidden_from(session, ctx, [r.customer_id for r in rows])
    rows = [r for r in rows if r.customer_id not in hidden]
    if not rows:
        return []
    suppliers = dict(session.execute(select(Supplier.id, Supplier.name).where(Supplier.id.in_({r.supplier_id for r in rows}))).all())
    customers = customer_records.names(session, ctx, [r.customer_id for r in rows])
    doctors = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.id.in_({r.doctor_employee_id for r in rows if r.doctor_employee_id}))).all())
    return [{"id": r.id, "supplier_id": r.supplier_id, "supplier_name": suppliers.get(r.supplier_id),
             "customer_id": r.customer_id, "customer_name": customers.get(r.customer_id),
             "doctor_name": doctors.get(r.doctor_employee_id), "description": r.description, "tooth": r.tooth,
             "shade": r.shade, "cost_vnd": r.cost_vnd, "status": r.status, "sent_at": r.sent_at, "due_day": r.due_day,
             "received_at": r.received_at, "fitted_at": r.fitted_at, "remake_of_id": r.remake_of_id,
             "remake_reason": r.remake_reason, "note": r.note, "plan_item_id": r.plan_item_id,
             "overdue": r.status == "sent" and r.due_day < today} for r in rows]


# ------------------------------------------------------------------ daily report


def report_facts(session: Session, branch: Branch, day: date) -> dict:
    """Stock and lab lines of the evening report."""
    materials = session.execute(select(Material).where(Material.organization_id == branch.organization_id,
                                                       Material.is_active.is_(True))).scalars().all()
    totals = dict(session.execute(select(StockMovement.material_id, func.sum(StockMovement.quantity_milli)).where(
        StockMovement.branch_id == branch.id).group_by(StockMovement.material_id)).all())
    low = [m.name for m in materials if int(totals.get(m.id) or 0) < m.min_stock_milli and int(totals.get(m.id) or 0) >= 0]
    negative = [m.name for m in materials if int(totals.get(m.id) or 0) < 0]
    expiring = session.execute(select(func.count()).select_from(StockLot).where(
        StockLot.branch_id == branch.id, StockLot.left_milli > 0, StockLot.expiry_day.is_not(None),
        StockLot.expiry_day <= day + timedelta(days=EXPIRY_WARNING_DAYS))).scalar_one()
    labs_late = [d for (d,) in session.execute(select(LabOrder.description).where(
        LabOrder.branch_id == branch.id, LabOrder.status == "sent", LabOrder.due_day <= day))]
    labs_tomorrow = session.execute(select(func.count()).select_from(LabOrder).where(
        LabOrder.branch_id == branch.id, LabOrder.status == "sent", LabOrder.due_day == day + timedelta(days=1))).scalar_one()
    start, end = timeutil.range_bounds(day, day, branch.timezone)
    taken = dict(session.execute(select(StockMovement.kind, func.coalesce(func.sum(StockMovement.cost_vnd), 0)).where(
        StockMovement.branch_id == branch.id, StockMovement.kind.in_(("use", "return")), StockMovement.at >= start,
        StockMovement.at < end).group_by(StockMovement.kind)).all())
    material_cost = taken.get("use", 0) - taken.get("return", 0)  # what was put back was not used
    return {"low_stock": low, "negative_stock": negative, "expiring_lots": expiring, "labs_late": labs_late,
            "labs_due_tomorrow": labs_tomorrow, "material_cost_vnd": int(material_cost)}
