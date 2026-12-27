"""FastAPI dependencies: database session and authenticated tenant context."""

from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from spa.config import settings
from spa.db import get_session
from spa.errors import Forbidden, Unauthorized
from spa.models import User
from spa.security import decode_token
from spa.services import audit, guard
from spa.tenancy import TenantContext, resolve_context

_bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[Session, Depends(get_session)]


def _claims(credentials: HTTPAuthorizationCredentials | None) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise Unauthorized("Missing bearer token")
    try:
        return decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid or expired token") from exc


def _check_version(session: Session, claims: dict) -> User:
    user = session.get(User, str(claims.get("sub", "")))
    if user is None or not user.is_active:
        raise Unauthorized("User not found or inactive")
    if int(claims.get("ver", 0)) != (user.token_version or 0):
        raise Unauthorized("This session has ended, please sign in again", code="session_ended")
    return user


def _context(session: Session, claims: dict, x_organization_id: str | None, purposes: tuple[str, ...]) -> TenantContext:
    purpose = claims.get("purpose", "access")
    if purpose not in purposes:
        if purpose == "mfa_setup":
            raise Forbidden("Set up two-step login first", code="mfa_setup_required")
        raise Unauthorized("Invalid or expired token")
    _check_version(session, claims)
    ctx = resolve_context(session, str(claims.get("sub", "")), x_organization_id)
    audit.set_actor(session, ctx)  # configuration changes in this request are logged under this user
    return ctx


def get_context(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    x_organization_id: Annotated[str | None, Header()] = None,
) -> TenantContext:
    return _context(session, _claims(credentials), x_organization_id, ("access",))


def get_setup_context(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    x_organization_id: Annotated[str | None, Header()] = None,
) -> TenantContext:
    """Also accepts a sign-in that must set up two-step login first: only for /auth/me, /auth/mfa/* and the like."""
    return _context(session, _claims(credentials), x_organization_id, ("access", "mfa_setup"))


def get_mfa_user(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """The user behind a step-one token (password checked, 2FA code not yet)."""
    claims = _claims(credentials)
    if claims.get("purpose") != "mfa":
        raise Unauthorized("Invalid or expired token")
    return _check_version(session, claims)


def client_ip(request: Request) -> str | None:
    """The visitor's address (correct behind a proxy only with uvicorn --proxy-headers)."""
    if settings.CLIENT_IP_HEADER:
        return (request.headers.get(settings.CLIENT_IP_HEADER) or "").strip() or None
    return request.client.host if request.client else None



def export_reason(request: Request, _signed_in: Annotated[TenantContext, Depends(get_context)]) -> str:
    """Every file taken out of the system says what it is for (header X-Export-Reason)."""
    return guard.reason(request.headers.get(guard.REASON_HEADER))


ExportReason = Annotated[str, Depends(export_reason)]
ContextDep = Annotated[TenantContext, Depends(get_context)]
SetupContextDep = Annotated[TenantContext, Depends(get_setup_context)]
MfaUserDep = Annotated[User, Depends(get_mfa_user)]
