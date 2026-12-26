"""Roles, permissions, data scopes, exceptions per account, their log, and staff teams."""

from __future__ import annotations

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import (
    AccountAccessIn,
    PermissionChange,
    PermissionsResetIn,
    PermissionsSaveIn,
    RoleIn,
    RoleUpdate,
    TeamIn,
    TeamUpdate,
)
from spa.services import permission_admin, teams

router = APIRouter(tags=["access"])


@router.get("/permissions")
def get_permissions(session: SessionDep, ctx: ContextDep) -> dict:
    """Which role has which permission and data scope ("permissions.view")."""
    return permission_admin.matrix(session, ctx)


@router.put("/permissions")
def set_permissions(body: PermissionsSaveIn | list[PermissionChange], session: SessionDep, ctx: ContextDep) -> dict:
    """Grant or withdraw permissions and set scopes per role (owner only). The owner always has everything."""
    if isinstance(body, list):
        body = PermissionsSaveIn(changes=body)
    return permission_admin.save(session, ctx, **body.model_dump())


@router.post("/permissions/reset")
def reset_permissions(session: SessionDep, ctx: ContextDep, body: PermissionsResetIn | None = None) -> dict:
    """One role or all of them back to the defaults (owner only)."""
    return permission_admin.reset(session, ctx, **(body.model_dump() if body else {}))


@router.get("/permissions/history")
def history(session: SessionDep, ctx: ContextDep, role: str | None = None, user_id: str | None = None, kind: str | None = None,
            before: str | None = None, limit: int = 100) -> list[dict]:
    """Newest first. There is no way to change or delete a line."""
    return permission_admin.history(session, ctx, role=role, user_id=user_id, kind=kind, before=before, limit=limit)


@router.post("/roles", status_code=status.HTTP_201_CREATED)
def create_role(body: RoleIn, session: SessionDep, ctx: ContextDep) -> dict:
    return permission_admin.create_role(session, ctx, **body.model_dump())


@router.patch("/roles/{key}")
def update_role(key: str, body: RoleUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return permission_admin.update_role(session, ctx, key, **body.model_dump(exclude_unset=True))


@router.get("/permissions/accounts")
def accounts(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return permission_admin.accounts(session, ctx)


@router.get("/permissions/accounts/{user_id}")
def account(user_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    """What the role gives, the exceptions, and what the account may do in the end."""
    return permission_admin.account(session, ctx, user_id)


@router.put("/permissions/accounts/{user_id}")
def save_account(user_id: str, body: AccountAccessIn, session: SessionDep, ctx: ContextDep) -> dict:
    return permission_admin.save_account(session, ctx, user_id, **body.model_dump())


@router.get("/teams")
def list_teams(session: SessionDep, ctx: ContextDep, branch_id: str | None = None) -> list[dict]:
    return teams.listing(session, ctx, branch_id=branch_id)


@router.post("/teams", status_code=status.HTTP_201_CREATED)
def create_team(body: TeamIn, session: SessionDep, ctx: ContextDep) -> dict:
    return teams.create(session, ctx, **body.model_dump())


@router.patch("/teams/{team_id}")
def update_team(team_id: str, body: TeamUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return teams.update(session, ctx, team_id, **body.model_dump(exclude_unset=True))
