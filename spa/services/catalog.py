"""Service catalog and bookable resources."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Branch, Resource, Service, ServiceResourceRequirement
from spa.models.catalog import SERVICE_CATEGORIES
from spa.models.invoice import VAT_RATES
from spa.services import audit, business_models, notifications, permissions
from spa.tenancy import TenantContext, load_branch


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


def _check_models(session: Session, ctx: TenantContext, *categories: str) -> None:
    """The price list is shared by the whole spa. Whoever is limited to some branches changes only services of the
    business models those branches run (a spa manager: not the dental ones), and not of a model another branch runs too."""
    if permissions.people(session, ctx, "services", "edit").kind == "all":
        return
    kind = permissions.PROFILES.get(permissions.access(session, ctx).role.defaults_from)
    kind = kind.business_model if kind else None
    branches = session.execute(select(Branch).where(Branch.organization_id == ctx.organization_id, Branch.is_active.is_(True),
                                                    Branch.deleted_at.is_(None))).scalars().all()
    mine = {m for b in branches if ctx.sees_branch(b.id) for m in business_models.branch_models(b)}
    if kind:
        mine &= {"dental"} if kind == "dental" else {"aesthetic", "therapy"}
    for category in categories:
        model = business_models.CATEGORY_MODEL.get(category)
        if model not in mine:
            raise Forbidden("This kind of service is not your branch's", code="service_other_model",
                            details={"model_label": business_models.LABELS.get(model, category)})
        shared = next((b.name for b in branches if not ctx.sees_branch(b.id) and model in business_models.branch_models(b)), None)
        if shared:
            raise Forbidden("Another branch offers this service too: the owner changes it", code="service_shared",
                            details={"branch": shared})


# What a field of a service needs beyond "services.edit": each can be granted on its own.
PRICE_ON_ADVICE = "giá tùy tình trạng, báo sau khi khám và tư vấn"
_FIELD_PERMISSIONS = {"price_vnd": "services.price", "price_varies": "services.price", "price_note": "services.price", "vat_rate": "services.price", "commission_group": "services.commission"}


def price_text(service: Service) -> str:
    """The price as said to customers."""
    return PRICE_ON_ADVICE if service.price_varies else f"{service.price_vnd:,}".replace(",", ".") + "đ"


def create_service(session: Session, ctx: TenantContext, *, resource_types: list[str], **fields) -> Service:
    """Someone who may add services but not set prices: the service starts without a price and off, and the owner is
    told to price it."""
    ctx = permissions.require(session, ctx, "services.add")
    if fields.get("category") in SERVICE_CATEGORIES:
        _check_models(session, ctx, fields["category"])
    for key, needed in _FIELD_PERMISSIONS.items():
        if fields.get(key) and not permissions.has(session, ctx, needed):
            raise permissions.refuse(needed)
    unpriced = not permissions.has(session, ctx, "services.price")
    if unpriced:
        fields["is_active"] = False
    if fields.get("category") not in SERVICE_CATEGORIES:
        raise InvalidRequest(f"category must be one of {SERVICE_CATEGORIES}")
    _check_vat(fields)
    if fields.get("price_varies"):
        fields["price_vnd"] = 0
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
    if unpriced:
        notifications.send(session, ctx.organization_id, permissions.users_with(session, ctx.organization_id, "services.price"),
                           "approval", f"Dịch vụ mới chờ đặt giá: {service.name}",
                           f"Mã {service.code}. Đặt giá bán rồi bật hoạt động để dùng.", link="settings/services",
                           skip=ctx.user_id)
    session.commit()
    return service


def update_service(session: Session, ctx: TenantContext, service_id: str, *, resource_types: list[str] | None, **fields) -> Service:
    ctx = permissions.require(session, ctx, "services.edit", "services.price", "services.commission", "services.deactivate",
                              "services.restore")
    service = get_service(session, ctx, service_id)
    if "category" in fields and fields["category"] not in SERVICE_CATEGORIES:
        raise InvalidRequest(f"category must be one of {SERVICE_CATEGORIES}")
    _check_vat(fields)
    if fields.get("price_varies", service.price_varies):
        fields["price_vnd"] = 0
    fields = {k: v for k, v in fields.items() if getattr(service, k) != v}
    if resource_types is not None and sorted(set(resource_types)) == sorted(required_resource_types(session, service.id)):
        resource_types = None
    needed = {_FIELD_PERMISSIONS.get(k, "services.edit") for k in fields if k != "is_active"}
    if resource_types is not None:
        needed.add("services.edit")
    if "is_active" in fields:
        needed.add("services.restore" if fields["is_active"] else "services.deactivate")
    for key in sorted(needed):
        permissions.require(session, ctx, key)
    if needed - {"services.commission"}:
        _check_models(session, ctx, service.category, fields.get("category", service.category))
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
    ctx = permissions.require(session, ctx, "resources.add")
    load_branch(session, ctx, branch_id)
    resource = Resource(organization_id=ctx.organization_id, branch_id=branch_id, name=name, resource_type=resource_type)
    session.add(resource)
    session.commit()
    return resource


def list_resources(session: Session, ctx: TenantContext, branch_id: str) -> list[Resource]:
    permissions.require(session, ctx, "resources.view", "bookings.add")
    load_branch(session, ctx, branch_id)
    return list(
        session.execute(
            select(Resource)
            .where(Resource.organization_id == ctx.organization_id, Resource.branch_id == branch_id)
            .order_by(Resource.resource_type, Resource.name)
        ).scalars()
    )


def set_resource_active(session: Session, ctx: TenantContext, resource_id: str, is_active: bool) -> Resource:
    ctx = permissions.require(session, ctx, "resources.unlock" if is_active else "resources.lock")
    resource = session.get(Resource, resource_id)
    if resource is None or resource.organization_id != ctx.organization_id:
        raise NotFound("Resource not found")
    ctx.check_branch(resource.branch_id)
    resource.is_active = is_active
    session.commit()
    return resource
