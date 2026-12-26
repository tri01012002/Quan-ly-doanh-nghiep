"""Services (price list) and bookable resources."""

from __future__ import annotations

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import PackageIn, PackageUpdate, ResourceIn, ResourceOut, ServiceIn, ServiceOut, ServiceUpdate
from spa.services import business_models, catalog, packages, permissions
from spa.tenancy import load_branch

router = APIRouter(tags=["catalog"])


def _service_out(session, ctx, service) -> ServiceOut:
    out = ServiceOut.model_validate(service)
    out.resource_types = catalog.required_resource_types(session, service.id)
    if not permissions.has_any(session, ctx, "commissions.policy_view", "commissions.configure", "services.commission"):
        out.commission_group = None
    return out


@router.get("/services", response_model=list[ServiceOut])
def list_services(session: SessionDep, ctx: ContextDep, include_inactive: bool = False, branch_id: str | None = None):
    """With branch_id: only the services of the business models that branch runs."""
    ctx = permissions.require(session, ctx, "services.view", "bookings.add", "customer_services.view")
    services = catalog.list_services(session, ctx, include_inactive=include_inactive)
    if ctx.branch_ids is not None and permissions.people(session, ctx, "services").kind == "branch":
        services = business_models.services_of(session, ctx, services)
    if branch_id:
        services = business_models.services_for_branch(services, load_branch(session, ctx, branch_id))
    return [_service_out(session, ctx, s) for s in services]


@router.post("/services", response_model=ServiceOut, status_code=status.HTTP_201_CREATED)
def create_service(body: ServiceIn, session: SessionDep, ctx: ContextDep):
    data = body.model_dump()
    resource_types = data.pop("resource_types")
    return _service_out(session, ctx, catalog.create_service(session, ctx, resource_types=resource_types, **data))


@router.patch("/services/{service_id}", response_model=ServiceOut)
def update_service(service_id: str, body: ServiceUpdate, session: SessionDep, ctx: ContextDep):
    data = body.model_dump(exclude_unset=True)
    resource_types = data.pop("resource_types", None)
    return _service_out(session, ctx, catalog.update_service(session, ctx, service_id, resource_types=resource_types, **data))


@router.get("/branches/{branch_id}/resources", response_model=list[ResourceOut])
def list_resources(branch_id: str, session: SessionDep, ctx: ContextDep):
    return catalog.list_resources(session, ctx, branch_id)


@router.post("/resources", response_model=ResourceOut, status_code=status.HTTP_201_CREATED)
def create_resource(body: ResourceIn, session: SessionDep, ctx: ContextDep):
    return catalog.create_resource(session, ctx, **body.model_dump())


@router.post("/resources/{resource_id}/deactivate", response_model=ResourceOut)
def deactivate_resource(resource_id: str, session: SessionDep, ctx: ContextDep):
    return catalog.set_resource_active(session, ctx, resource_id, False)


@router.post("/resources/{resource_id}/activate", response_model=ResourceOut)
def activate_resource(resource_id: str, session: SessionDep, ctx: ContextDep):
    return catalog.set_resource_active(session, ctx, resource_id, True)


@router.get("/packages")
def list_packages(session: SessionDep, ctx: ContextDep, include_inactive: bool = False) -> list[dict]:
    """Service packages (gói dịch vụ) in the price list, with their sessions and the saving."""
    return packages.list_packages(session, ctx, include_inactive=include_inactive)


@router.post("/packages", status_code=status.HTTP_201_CREATED)
def create_package(body: PackageIn, session: SessionDep, ctx: ContextDep) -> dict:
    data = body.model_dump()
    items = data.pop("items")
    return packages.packages_out(session, [packages.create_package(session, ctx, items=items, **data)])[0]


@router.patch("/packages/{package_id}")
def update_package(package_id: str, body: PackageUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    data = body.model_dump(exclude_unset=True)
    items = data.pop("items", None)
    return packages.packages_out(session, [packages.update_package(session, ctx, package_id, items=items, **data)])[0]
