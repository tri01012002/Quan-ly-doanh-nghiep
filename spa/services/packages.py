"""Service packages (gói dịch vụ): the templates in the price list, selling one, and the sessions a
customer has left.

A sold package is a treatment plan, accepted at once, with one line per session. Its price is spread over
the sessions in proportion to the services' list prices, so each session carries what it is worth inside
the package: that is what the booking it is used in is charged (commission, revenue), and the customer's
balance counts a session as owed only once it is done. Payments and installments are those of the plan.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Customer, Service, ServicePackage, ServicePackageItem, TreatmentPlan, TreatmentPlanItem
from spa.models.package import MAX_SESSIONS
from spa.services import audit, permissions, sales_book
from spa.services import customers as customer_records
from spa.tenancy import TenantContext, load_branch

SELLERS = ("owner", "manager", "receptionist")
VIEWERS = ("owner", "manager", "receptionist", "telesale", "accountant", "doctor", "technician")
# Selling below the list price by more than this needs the owner or a manager (as plan discounts).
FREE_DISCOUNT_PCT = 10


def _package(session: Session, ctx: TenantContext, package_id: str) -> ServicePackage:
    package = session.get(ServicePackage, package_id)
    if package is None or package.organization_id != ctx.organization_id:
        raise NotFound("Package not found")
    return package


def _items(session: Session, package_ids: list[str]) -> dict[str, list[ServicePackageItem]]:
    out: dict[str, list] = defaultdict(list)
    if package_ids:
        for item in session.execute(select(ServicePackageItem).where(ServicePackageItem.package_id.in_(package_ids))
                                    .order_by(ServicePackageItem.sort_order)).scalars():
            out[item.package_id].append(item)
    return out


def _check_items(session: Session, ctx: TenantContext, items: list[dict]) -> list[dict]:
    seen = set()
    for raw in items:
        service = session.get(Service, raw["service_id"])
        if service is None or service.organization_id != ctx.organization_id:
            raise NotFound("Service not found", details={"service_id": raw["service_id"]})
        if service.id in seen:
            raise InvalidRequest("A service appears twice in the package", code="package_duplicate_service")
        seen.add(service.id)
    if sum(raw["sessions"] for raw in items) > MAX_SESSIONS:
        raise InvalidRequest(f"A package holds at most {MAX_SESSIONS} sessions", code="package_too_many_sessions",
                             details={"max": MAX_SESSIONS})
    return items


def _label(items: list[dict]) -> list[list]:
    return sorted([raw["service_id"], raw["sessions"]] for raw in items)


def create_package(session: Session, ctx: TenantContext, *, items: list[dict], **fields) -> ServicePackage:
    ctx = permissions.require(session, ctx, "packages.add")
    _check_items(session, ctx, items)
    package = ServicePackage(organization_id=ctx.organization_id, **fields)
    session.add(package)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("Package code already exists", code="package_code_taken") from exc
    for order, raw in enumerate(items):
        session.add(ServicePackageItem(package_id=package.id, service_id=raw["service_id"], sessions=raw["sessions"],
                                       sort_order=order))
    audit.note(session, ctx.organization_id, entity_type="service_package", entity_id=package.id,
               label=f"{package.name} ({package.code})", changes={"items": [[], _label(items)]})
    session.commit()
    return package


def update_package(session: Session, ctx: TenantContext, package_id: str, *, items: list[dict] | None,
                   **fields) -> ServicePackage:
    """Changes apply to packages sold from now on: one already sold keeps what the customer bought."""
    ctx = permissions.require(session, ctx, "packages.edit")
    package = _package(session, ctx, package_id)
    for key, value in fields.items():
        setattr(package, key, value)
    if items is not None:
        _check_items(session, ctx, items)
        before = [[i.service_id, i.sessions] for i in _items(session, [package.id])[package.id]]
        audit.note(session, ctx.organization_id, entity_type="service_package", entity_id=package.id,
                   label=f"{package.name} ({package.code})", changes={"items": [sorted(before), _label(items)]})
        session.execute(delete(ServicePackageItem).where(ServicePackageItem.package_id == package.id))
        for order, raw in enumerate(items):
            session.add(ServicePackageItem(package_id=package.id, service_id=raw["service_id"],
                                           sessions=raw["sessions"], sort_order=order))
    session.commit()
    return package


def list_packages(session: Session, ctx: TenantContext, *, include_inactive: bool = False) -> list[dict]:
    ctx = permissions.require(session, ctx, "packages.view")
    query = select(ServicePackage).where(ServicePackage.organization_id == ctx.organization_id)
    if not include_inactive:
        query = query.where(ServicePackage.is_active.is_(True))
    packages = list(session.execute(query.order_by(ServicePackage.name)).scalars())
    return packages_out(session, packages)


def packages_out(session: Session, packages: list[ServicePackage]) -> list[dict]:
    items = _items(session, [p.id for p in packages])
    service_ids = {i.service_id for rows in items.values() for i in rows}
    services = {s.id: s for s in session.execute(select(Service).where(Service.id.in_(service_ids))).scalars()} \
        if service_ids else {}
    out = []
    for p in packages:
        rows = [{"service_id": i.service_id, "service_name": services[i.service_id].name,
                 "category": services[i.service_id].category, "sessions": i.sessions,
                 "unit_price_vnd": services[i.service_id].price_vnd} for i in items[p.id]]
        list_value = sum(r["unit_price_vnd"] * r["sessions"] for r in rows)
        out.append({
            "id": p.id, "code": p.code, "name": p.name, "description": p.description, "price_vnd": p.price_vnd,
            "valid_days": p.valid_days, "is_active": p.is_active, "items": rows,
            "sessions": sum(r["sessions"] for r in rows), "list_value_vnd": list_value,
            "saving_vnd": max(list_value - p.price_vnd, 0),
        })
    return out


def split_price(price: int, lines: list[tuple[str, int, int]]) -> dict[str, list[int]]:
    """{service_id: [price of each session]} adding up to ``price`` exactly.

    ``lines``: (service_id, sessions, list price). Each service gets a share in proportion to list price
    × sessions (equal shares per session when every list price is 0); the đồng left by rounding go to
    the first sessions.
    """
    weights = [(sid, n, (unit or 0) * n) for sid, n, unit in lines]
    total = sum(w for _, _, w in weights)
    if total == 0:
        weights = [(sid, n, n) for sid, n, _ in lines]
        total = sum(n for _, n, _ in lines)
    shares = [price * w // total for _, _, w in weights]
    shares[0] += price - sum(shares)
    out = {}
    for (sid, n, _), share in zip(weights, shares):
        base, extra = divmod(share, n)
        out[sid] = [base + (1 if i < extra else 0) for i in range(n)]
    return out


def sell(session: Session, ctx: TenantContext, *, branch_id: str, customer_id: str, package_id: str,
         price_vnd: int | None = None, note: str | None = None) -> TreatmentPlan:
    """Sell a package to a customer: a plan, already accepted, one line per session."""
    ctx = permissions.require(session, ctx, "packages.sell")
    branch = load_branch(session, ctx, branch_id)
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or customer.deleted_at is not None:
        raise NotFound("Customer not found")
    package = _package(session, ctx, package_id)
    if not package.is_active:
        raise Conflict("This package is no longer sold", code="package_inactive")
    rows = _items(session, [package.id])[package.id]
    if not rows:
        raise Conflict("The package has no services", code="package_empty")
    price = package.price_vnd if price_vnd is None else price_vnd
    if price < package.price_vnd and (package.price_vnd - price) * 100 > package.price_vnd * FREE_DISCOUNT_PCT \
            and not permissions.has(session, ctx, "discounts.approve"):
        raise Forbidden("A larger discount needs the owner or a manager", code="discount_needs_manager",
                        details={"max_pct": FREE_DISCOUNT_PCT})
    services = {s.id: s for s in session.execute(
        select(Service).where(Service.id.in_([r.service_id for r in rows]))).scalars()}
    prices = split_price(price, [(r.service_id, r.sessions, services[r.service_id].price_vnd) for r in rows])
    now = timeutil.now()
    today = timeutil.local_today(branch.timezone)
    plan = TreatmentPlan(
        organization_id=ctx.organization_id, branch_id=branch.id, customer_id=customer.id, title=package.name,
        status="accepted", accepted_at=now, created_by_user_id=ctx.user_id, package_id=package.id,
        expires_on=today + timedelta(days=package.valid_days - 1) if package.valid_days else None,
        note=(note or "").strip()[:2000] or None,
    )
    session.add(plan)
    session.flush()
    order = 0
    for r in rows:
        total = r.sessions
        for n, unit in enumerate(prices[r.service_id], start=1):
            session.add(TreatmentPlanItem(
                plan_id=plan.id, service_id=r.service_id, description=f"Buổi {n}/{total}", quantity=1,
                unit_price_vnd=unit, discount_vnd=0, status="planned", sort_order=order, added_by_user_id=ctx.user_id,
            ))
            order += 1
    sales_book.sync(session, plan)
    session.commit()
    return plan


def sessions_left(session: Session, ctx: TenantContext, customer_id: str, *, service_id: str | None = None,
                  branch_timezone: str = "Asia/Ho_Chi_Minh") -> list[dict]:
    """Sessions the customer can still use, per accepted plan and service: packages first, then other
    plans, soonest expiry first. ``next_item_id`` is the line a booking of that service will use."""
    ctx = permissions.require(session, ctx, "packages.view")
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id:
        raise NotFound("Customer not found")
    customer_records.check_served(session, ctx, customer.id)
    plans = {p.id: p for p in session.execute(select(TreatmentPlan).where(
        TreatmentPlan.customer_id == customer_id, TreatmentPlan.status == "accepted")).scalars()}
    if not plans:
        return []
    query = select(TreatmentPlanItem).where(TreatmentPlanItem.plan_id.in_(plans.keys()),
                                            TreatmentPlanItem.status != "cancelled")
    if service_id:
        query = query.where(TreatmentPlanItem.service_id == service_id)
    groups: dict[tuple, list] = defaultdict(list)
    for item in session.execute(query.order_by(TreatmentPlanItem.sort_order)).scalars():
        groups[(item.plan_id, item.service_id)].append(item)
    names = dict(session.execute(select(Service.id, Service.name).where(
        Service.id.in_({k[1] for k in groups}))).all()) if groups else {}
    today = timeutil.local_today(branch_timezone)
    out = []
    for (plan_id, sid), items in groups.items():
        planned = [i for i in items if i.status == "planned"]
        if not planned:
            continue
        plan = plans[plan_id]
        out.append({
            "plan_id": plan_id, "title": plan.title, "is_package": plan.package_id is not None, "package_id": plan.package_id,
            "service_id": sid, "service_name": names.get(sid), "total": len(items), "left": len(planned),
            "next_item_id": planned[0].id, "next_amount_vnd": planned[0].amount_vnd,
            "expires_on": plan.expires_on, "expired": plan.expires_on is not None and today > plan.expires_on,
        })
    out.sort(key=lambda r: (not r["is_package"], r["expired"], r["expires_on"] or today + timedelta(days=36500)))
    return out
