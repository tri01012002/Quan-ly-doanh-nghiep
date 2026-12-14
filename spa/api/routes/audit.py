"""Configuration change log (owner and managers)."""

from __future__ import annotations

import json
from fastapi import APIRouter, Query

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import ConfigChangeOut
from spa.services import audit

router = APIRouter(tags=["config change log"])


@router.get("/config-changes", response_model=list[ConfigChangeOut])
def list_config_changes(session: SessionDep, ctx: ContextDep, entity_type: str | None = None,
                        entity_id: str | None = None, before_id: str | None = None,
                        limit: int = Query(50, ge=1, le=200)):
    """Newest first. Next page: ``before_id`` = the last row's ``id``.
    ``changes`` maps field -> [before, after]; passwords and channel tokens show only "(đã đổi)"."""
    rows = audit.list_changes(session, ctx, entity_type=entity_type, entity_id=entity_id, before_id=before_id, limit=limit)
    return [ConfigChangeOut(
        id=r.id, created_at=r.created_at, branch_id=r.branch_id, user_id=r.user_id, actor_name=r.actor_name,
        entity_type=r.entity_type, entity_id=r.entity_id, entity_label=r.entity_label, action=r.action,
        changes=json.loads(r.changes_json),
    ) for r in rows]
