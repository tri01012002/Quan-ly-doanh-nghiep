"""Services (price list) and bookable resources."""

from __future__ import annotations

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import ResourceIn, ResourceOut, ServiceIn, ServiceOut, ServiceUpdate
from spa.services import catalog

router = APIRouter(tags=["catalog"])


def _service_out(session, service) -> ServiceOut:
    out = ServiceOut.model_validate(service)
    out.resource_types = catalog.required_resource_types(session, service.id)
    return out


@router.get("/services", response_model=list[ServiceOut])
def list_services(session: SessionDep, ctx: ContextDep, include_inactive: bool = False):
    return [_service_out(session, s) for s in catalog.list_services(session, ctx, include_inactive=include_inactive)]


@router.post("/services", response_model=ServiceOut, status_code=status.HTTP_201_CREATED)
def create_service(body: ServiceIn, session: SessionDep, ctx: ContextDep):
    data = body.model_dump()
    resource_types = data.pop("resource_types")
    return _service_out(session, catalog.create_service(session, ctx, resource_types=resource_types, **data))


@router.patch("/services/{service_id}", response_model=ServiceOut)
def update_service(service_id: str, body: ServiceUpdate, session: SessionDep, ctx: ContextDep):
    data = body.model_dump(exclude_unset=True)
    resource_types = data.pop("resource_types", None)
    return _service_out(session, catalog.update_service(session, ctx, service_id, resource_types=resource_types, **data))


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
