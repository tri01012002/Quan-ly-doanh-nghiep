"""Companies and brands behind the branches (contract 2.2): one spa group may run several legal companies, each with
one or more branches. Reports can be read for the whole group, one company or one branch."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Branch, Company
from spa.services import permissions
from spa.tenancy import TenantContext

LIMITS = {"name": 200, "brand": 200, "tax_code": 20, "address": 500, "phone": 32, "email": 254, "website": 300}


def get(session: Session, ctx: TenantContext, company_id: str) -> Company:
    company = session.get(Company, company_id)
    if company is None or company.organization_id != ctx.organization_id:
        raise NotFound("Company not found", code="company_not_found")
    return company


def brands(session: Session, organization_id: str) -> dict[str, str]:
    """Branch id -> the brand it trades under (its company's)."""
    return dict(session.execute(select(Branch.id, Company.brand).join(Company, Company.id == Branch.company_id).where(
        Branch.organization_id == organization_id, Company.brand.is_not(None))).all())


def out(company: Company, branches: list[Branch]) -> dict:
    return {**{k: getattr(company, k) for k in ("id", *LIMITS, "is_active")},
            "branches": [{"id": b.id, "name": b.name, "is_active": b.is_active} for b in branches]}


def list_all(session: Session, ctx: TenantContext) -> list[dict]:
    """Companies with their branches; an account limited to a branch sees only that branch's company."""
    ctx = permissions.require(session, ctx, "companies.view")
    branches = list(session.execute(select(Branch).where(Branch.organization_id == ctx.organization_id, Branch.deleted_at.is_(None))
                                    .order_by(Branch.name)).scalars())
    branches = [b for b in branches if ctx.sees_branch(b.id)]
    rows = session.execute(select(Company).where(Company.organization_id == ctx.organization_id)
                           .order_by(Company.name)).scalars()
    result = [out(c, [b for b in branches if b.company_id == c.id]) for c in rows]
    return [r for r in result if r["branches"]] if ctx.branch_ids is not None else result


def _clean(fields: dict) -> dict:
    cleaned = {}
    for key, value in fields.items():
        if key == "is_active":
            cleaned[key] = bool(value)
            continue
        text = (value or "").strip()
        if len(text) > LIMITS[key]:
            raise InvalidRequest(f"{key} is too long", code="company_field")
        cleaned[key] = text or None
    if "name" in cleaned and not cleaned["name"]:
        raise InvalidRequest("The company needs a name", code="name_required")
    tax = cleaned.get("tax_code")
    if tax and not (tax.replace("-", "").isdigit() and len(tax.replace("-", "")) in (10, 12, 13)):
        raise InvalidRequest("A tax code has 10, 12 or 13 digits", code="invalid_tax_code")
    if cleaned.get("email") and "@" not in cleaned["email"]:
        raise InvalidRequest("Invalid email", code="invalid_email")
    if cleaned.get("website") and not cleaned["website"].startswith(("https://", "http://")):
        raise InvalidRequest("The website starts with https://", code="invalid_website")
    return cleaned


def _save(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("Another company has this name", code="company_exists") from exc


def create(session: Session, ctx: TenantContext, **fields) -> dict:
    ctx = permissions.require(session, ctx, "companies.add")
    company = Company(organization_id=ctx.organization_id, **_clean(fields))
    session.add(company)
    _save(session)
    return out(company, [])


def update(session: Session, ctx: TenantContext, company_id: str, **fields) -> dict:
    ctx = permissions.require(session, ctx, "companies.edit")
    company = get(session, ctx, company_id)
    fields = _clean(fields)
    if fields.get("is_active") is False and session.execute(select(Branch.id).where(
            Branch.company_id == company.id, Branch.is_active.is_(True)).limit(1)).first():
        raise Conflict("Move its branches to another company first", code="company_has_branches")
    for key, value in fields.items():
        setattr(company, key, value)
    _save(session)
    return next(c for c in list_all(session, ctx) if c["id"] == company_id)
