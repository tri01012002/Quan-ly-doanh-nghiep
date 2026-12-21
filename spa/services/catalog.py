"""Service catalog and bookable resources."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Resource, Service, ServiceResourceRequirement
from spa.models.catalog import SERVICE_CATEGORIES
from spa.models.invoice import VAT_RATES
from spa.services import audit
from spa.tenancy import MANAGERS, TenantContext, load_branch


def get_service(session: Session, ctx: TenantContext, service_id: str) -> Service:
    service = session.get(Service, service_id)
    if service is None or service.organization_id != ctx.organization_id:
        raise NotFound("Service not found")
    return service


def required_resource_types(session: Session, service_id: str) -> list[str]:
    return list(
        session.execute(
            select(ServiceResourceRequirement.resource_type)
            .where(ServiceResourceRequirement.service_id == service_id)
            .order_by(ServiceResourceRequirement.resource_type)
        ).scalars()
    )


def _check_vat(fields: dict) -> None:
    """VAT of the service on invoices; "" clears it (the category's default applies). Also tidies the commission
    group name (spaces), so services of one group match its rates."""
    if "commission_group" in fields:
        from spa.services.commissions import clean_group  # noqa: PLC0415

        fields["commission_group"] = clean_group(fields["commission_group"])
    if "vat_rate" in fields:
        fields["vat_rate"] = fields["vat_rate"] or None
        if fields["vat_rate"] is not None and fields["vat_rate"] not in VAT_RATES:
            raise InvalidRequest(f"vat_rate must be one of {VAT_RATES}", code="invalid_vat_rate")


def create_service(session: Session, ctx: TenantContext, *, resource_types: list[str], **fields) -> Service:
    ctx.require_settings_editor()
    if fields.get("category") not in SERVICE_CATEGORIES:
        raise InvalidRequest(f"category must be one of {SERVICE_CATEGORIES}")
    _check_vat(fields)
    service = Service(organization_id=ctx.organization_id, **fields)
    session.add(service)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("Service code already exists", code="service_code_taken") from exc
    for resource_type in sorted(set(resource_types)):
        session.add(ServiceResourceRequirement(service_id=service.id, resource_type=resource_type))
    audit.note(session, ctx.organization_id, entity_type="service", entity_id=service.id,
               label=f"{service.name} ({service.code})", changes={"resource_types": [[], sorted(set(resource_types))]})
    session.commit()
    return service


def update_service(session: Session, ctx: TenantContext, service_id: str, *, resource_types: list[str] | None, **fields) -> Service:
    ctx.require_settings_editor()
    service = get_service(session, ctx, service_id)
    if "category" in fields and fields["category"] not in SERVICE_CATEGORIES:
        raise InvalidRequest(f"category must be one of {SERVICE_CATEGORIES}")
    _check_vat(fields)
    for key, value in fields.items():
        setattr(service, key, value)
    if resource_types is not None:
        audit.note(session, ctx.organization_id, entity_type="service", entity_id=service.id,
                   label=f"{service.name} ({service.code})",
                   changes={"resource_types": [required_resource_types(session, service.id), sorted(set(resource_types))]})
        session.execute(delete(ServiceResourceRequirement).where(ServiceResourceRequirement.service_id == service.id))
        for resource_type in sorted(set(resource_types)):
            session.add(ServiceResourceRequirement(service_id=service.id, resource_type=resource_type))
    session.commit()
    return service


def list_services(session: Session, ctx: TenantContext, *, include_inactive: bool = False) -> list[Service]:
    query = select(Service).where(Service.organization_id == ctx.organization_id).order_by(Service.category, Service.name)
    if not include_inactive:
        query = query.where(Service.is_active.is_(True))
    return list(session.execute(query).scalars())


def create_resource(session: Session, ctx: TenantContext, *, branch_id: str, name: str, resource_type: str) -> Resource:
    ctx.require_settings_editor()
    load_branch(session, ctx, branch_id)
    resource = Resource(organization_id=ctx.organization_id, branch_id=branch_id, name=name, resource_type=resource_type)
    session.add(resource)
    session.commit()
    return resource


def list_resources(session: Session, ctx: TenantContext, branch_id: str) -> list[Resource]:
    load_branch(session, ctx, branch_id)
    return list(
        session.execute(
            select(Resource)
            .where(Resource.organization_id == ctx.organization_id, Resource.branch_id == branch_id)
            .order_by(Resource.resource_type, Resource.name)
        ).scalars()
    )


def set_resource_active(session: Session, ctx: TenantContext, resource_id: str, is_active: bool) -> Resource:
    ctx.require_settings_editor()
    resource = session.get(Resource, resource_id)
    if resource is None or resource.organization_id != ctx.organization_id:
        raise NotFound("Resource not found")
    ctx.check_branch(resource.branch_id)
    resource.is_active = is_active
    session.commit()
    return resource
