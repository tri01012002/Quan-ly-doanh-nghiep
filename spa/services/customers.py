"""Customer records with lead source and marketing consent."""

from __future__ import annotations

import re

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Customer
from spa.models.crm import LEAD_SOURCES
from spa.tenancy import EVERYONE, FRONT_DESK, TenantContext


def normalize_phone(raw: str) -> str:
    """Normalize Vietnamese phone numbers to 0xxxxxxxxx so duplicates are caught."""
    digits = re.sub(r"[^\d+]", "", raw.strip())
    if digits.startswith("+84"):
        digits = "0" + digits[3:]
    elif digits.startswith("84") and len(digits) == 11:
        digits = "0" + digits[2:]
    if not re.fullmatch(r"0\d{9,10}", digits):
        raise InvalidRequest("Invalid phone number", code="invalid_phone")
    return digits


def get_customer(session: Session, ctx: TenantContext, customer_id: str) -> Customer:
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id:
        raise NotFound("Customer not found")
    return customer


def create_customer(session: Session, ctx: TenantContext, **fields) -> Customer:
    ctx.require(*FRONT_DESK)
    if fields.get("source") not in LEAD_SOURCES:
        raise InvalidRequest(f"source must be one of {LEAD_SOURCES}")
    phone = normalize_phone(fields.pop("phone"))
    existing = session.execute(
        select(Customer).where(Customer.organization_id == ctx.organization_id, Customer.phone == phone)
    ).scalar_one_or_none()
    if existing is not None:
        raise Conflict(
            "A customer with this phone number already exists",
            code="customer_exists",
            details={"customer_id": existing.id},
        )
    customer = Customer(organization_id=ctx.organization_id, phone=phone, **fields)
    if customer.marketing_consent:
        customer.consent_updated_at = timeutil.now()
    session.add(customer)
    session.commit()
    return customer


def update_customer(session: Session, ctx: TenantContext, customer_id: str, **fields) -> Customer:
    ctx.require(*FRONT_DESK)
    customer = get_customer(session, ctx, customer_id)
    if "source" in fields and fields["source"] not in LEAD_SOURCES:
        raise InvalidRequest(f"source must be one of {LEAD_SOURCES}")
    if "phone" in fields:
        fields["phone"] = normalize_phone(fields["phone"])
    consent_changed = (
        "marketing_consent" in fields and fields["marketing_consent"] != customer.marketing_consent
    ) or ("do_not_contact" in fields and fields["do_not_contact"] != customer.do_not_contact)
    for key, value in fields.items():
        setattr(customer, key, value)
    if consent_changed:
        customer.consent_updated_at = timeutil.now()
    session.commit()
    return customer


def search_customers(session: Session, ctx: TenantContext, *, q: str | None, limit: int = 50) -> list[Customer]:
    ctx.require(*EVERYONE)
    query = select(Customer).where(Customer.organization_id == ctx.organization_id)
    if q:
        term = q.strip()
        conditions = [Customer.full_name.ilike(f"%{term}%")]
        try:
            conditions.append(Customer.phone == normalize_phone(term))
        except InvalidRequest:
            digits = re.sub(r"\D", "", term)
            if digits:
                conditions.append(Customer.phone.like(f"%{digits}%"))
        query = query.where(or_(*conditions))
    return list(session.execute(query.order_by(Customer.created_at.desc()).limit(limit)).scalars())


def can_contact_for_marketing(customer: Customer) -> bool:
    """Gate for every outbound marketing message or call (Decree 91/2020, PDPL)."""
    return customer.marketing_consent and not customer.do_not_contact
