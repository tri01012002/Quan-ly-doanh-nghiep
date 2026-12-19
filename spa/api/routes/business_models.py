"""Business models (nha khoa / thẩm mỹ / massage): the central view and each model's record fields."""

from __future__ import annotations

from fastapi import APIRouter

from spa.api.deps import ContextDep, SessionDep
from spa.errors import NotFound
from spa.schemas.api import ModelFieldsIn
from spa.services import business_models

router = APIRouter(tags=["business-models"])


@router.get("/business-models")
def overview(session: SessionDep, ctx: ContextDep, days: int = 30) -> dict:
    return business_models.overview(session, ctx, days)


@router.get("/business-models/{model}/fields")
def get_fields(model: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    if model not in business_models.MODELS:
        raise NotFound("Unknown business model")
    return business_models.fields(session, ctx.organization_id, model)


@router.put("/business-models/{model}/fields")
def save_fields(model: str, body: ModelFieldsIn, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return business_models.save_fields(session, ctx, model, body.fields)


@router.post("/business-models/{model}/fields/reset")
def reset_fields(model: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return business_models.reset_fields(session, ctx, model)
