"""FastAPI dependencies: database session and authenticated tenant context."""

from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from spa.db import get_session
from spa.errors import Unauthorized
from spa.security import decode_token
from spa.services import audit
from spa.tenancy import TenantContext, resolve_context

_bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[Session, Depends(get_session)]


def get_context(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    x_organization_id: Annotated[str | None, Header()] = None,
) -> TenantContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise Unauthorized("Missing bearer token")
    try:
        claims = decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid or expired token") from exc
    ctx = resolve_context(session, str(claims.get("sub", "")), x_organization_id)
    audit.set_actor(session, ctx)  # configuration changes in this request are logged under this user
    return ctx


ContextDep = Annotated[TenantContext, Depends(get_context)]
