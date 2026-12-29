"""The customers' app (PWA) API, and its settings for the owner.

``/app/spa/{organization_id}/...``: public (the spa's information, catalogue, sign-in by SMS code).
``/app/me/...``: the signed-in customer (an app token, never a staff one), only their own data.
``/customer-app/...``: staff: the owner's settings, the link and QR code to give customers.
"""

from __future__ import annotations

import base64
import io
from datetime import date
from typing import Annotated

import jwt
import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, Field

from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.errors import Unauthorized
from spa.schemas.api import _In
from spa.security import decode_token
from spa.services import customer_app, permissions, sms
from spa.services.customer_app import AppCustomer

router = APIRouter(tags=["customer app"])
_bearer = HTTPBearer(auto_error=False)


def _claims(credentials: HTTPAuthorizationCredentials | None) -> dict:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise Unauthorized("Missing bearer token")
    try:
        return decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise Unauthorized("Invalid or expired token") from exc


def get_app_customer(session: SessionDep,
                     credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> AppCustomer:
    return customer_app.from_claims(session, _claims(credentials))


MeDep = Annotated[AppCustomer, Depends(get_app_customer)]


class PhoneIn(_In):
    phone: str = Field(min_length=8, max_length=20)


class CodeIn(_In):
    phone: str = Field(min_length=8, max_length=20)
    code: str = Field(min_length=4, max_length=8)


class SignUpIn(_In):
    full_name: str = Field(min_length=1, max_length=200)
    consent: bool
    health_consent: bool = False


class ProfileIn(_In):
    full_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=254)
    health_consent: bool | None = None


class AppBookingIn(_In):
    branch_id: str
    service_id: str
    start_at: AwareDatetime
    employee_id: str | None = None
    note: str | None = Field(default=None, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=64)


class AppRescheduleIn(_In):
    start_at: AwareDatetime
    employee_id: str | None = None


class AppCancelIn(_In):
    reason: str | None = Field(default=None, max_length=200)


class AppSettingsIn(_In):
    enabled: bool | None = None
    cancel_cutoff_hours: int | None = Field(default=None, ge=0, le=72)
    max_upcoming_bookings: int | None = Field(default=None, ge=1, le=20)


class QrIn(_In):
    url: str = Field(min_length=8, max_length=500)


# ---------------------------------------------------------------- public


@router.get("/app/spa/{organization_id}")
def spa_info(organization_id: str, session: SessionDep) -> dict:
    return customer_app.public_info(session, organization_id)


@router.get("/app/spa/{organization_id}/catalog")
def spa_catalog(organization_id: str, session: SessionDep) -> dict:
    return customer_app.catalog(session, organization_id)


@router.post("/app/spa/{organization_id}/otp")
def request_code(organization_id: str, body: PhoneIn, session: SessionDep, request: Request) -> dict:
    """Send a sign-in code by SMS."""
    return customer_app.request_code(session, organization_id, body.phone, client_ip(request))


@router.post("/app/spa/{organization_id}/otp/verify")
def verify_code(organization_id: str, body: CodeIn, session: SessionDep) -> dict:
    return customer_app.verify_code(session, organization_id, body.phone, body.code)


@router.post("/app/signup")
def sign_up(body: SignUpIn, session: SessionDep,
            credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> dict:
    """With the token from the code check: confirm the name and agree to the terms."""
    return customer_app.sign_up(session, _claims(credentials), **body.model_dump())


# ---------------------------------------------------------------- the signed-in customer


@router.get("/app/me")
def me(me: MeDep) -> dict:
    return customer_app.profile(me)


@router.patch("/app/me")
def update_me(body: ProfileIn, session: SessionDep, me: MeDep) -> dict:
    return customer_app.update_profile(session, me, **body.model_dump(exclude_unset=True))


@router.post("/app/me/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(session: SessionDep, me: MeDep) -> None:
    customer_app.sign_out_everywhere(session, me)


@router.post("/app/me/close", status_code=status.HTTP_204_NO_CONTENT)
def close(session: SessionDep, me: MeDep) -> None:
    """Withdraw consent and close the app account."""
    customer_app.close_account(session, me)


@router.get("/app/me/packages")
def my_packages(session: SessionDep, me: MeDep) -> list[dict]:
    return customer_app.my_packages(session, me)


@router.get("/app/me/treatments")
def my_treatments(session: SessionDep, me: MeDep) -> dict:
    """Own treatment plans: steps, progress, payments, follow-up visits. Needs the health-information consent."""
    return customer_app.my_treatments(session, me)


@router.get("/app/me/availability")
def availability(branch_id: str, service_id: str, day: date, session: SessionDep, me: MeDep) -> list[dict]:
    return customer_app.availability(session, me, branch_id=branch_id, service_id=service_id, day=day)


@router.get("/app/me/bookings")
def my_bookings(session: SessionDep, me: MeDep) -> list[dict]:
    return customer_app.my_bookings(session, me)


def _one(session, me, booking_id: str) -> dict:
    return next(b for b in customer_app.my_bookings(session, me) if b["id"] == booking_id)


@router.post("/app/me/bookings", status_code=status.HTTP_201_CREATED)
def book(body: AppBookingIn, session: SessionDep, me: MeDep) -> dict:
    booking = customer_app.book(session, me, **body.model_dump())
    return _one(session, me, booking.id)


@router.post("/app/me/bookings/{booking_id}/cancel")
def cancel(booking_id: str, body: AppCancelIn, session: SessionDep, me: MeDep) -> dict:
    customer_app.cancel(session, me, booking_id, body.reason)
    return _one(session, me, booking_id)


@router.post("/app/me/bookings/{booking_id}/reschedule")
def reschedule(booking_id: str, body: AppRescheduleIn, session: SessionDep, me: MeDep) -> dict:
    customer_app.reschedule(session, me, booking_id, **body.model_dump())
    return _one(session, me, booking_id)


# ---------------------------------------------------------------- staff: settings, link, QR


@router.get("/customer-app/settings")
def get_settings(session: SessionDep, ctx: ContextDep) -> dict:
    ctx = permissions.require(session, ctx, "customer_app.view")
    row = customer_app.settings_for(session, ctx.organization_id)
    return {"organization_id": ctx.organization_id, "enabled": row.enabled,
            "cancel_cutoff_hours": row.cancel_cutoff_hours, "max_upcoming_bookings": row.max_upcoming_bookings,
            "sms_ready": sms.configured(), **customer_app.app_stats(session, ctx)}


@router.patch("/customer-app/settings")
def update_settings(body: AppSettingsIn, session: SessionDep, ctx: ContextDep) -> dict:
    customer_app.update_settings(session, ctx, **body.model_dump(exclude_unset=True))
    return get_settings(session, ctx)


@router.post("/customer-app/qr")
def qr(body: QrIn, session: SessionDep, ctx: ContextDep) -> dict:
    """A QR code (SVG data URI) of the app link, to print at the front desk."""
    permissions.require(session, ctx, "customer_app.view")
    image = qrcode.make(body.url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10)
    buffer = io.BytesIO()
    image.save(buffer)
    return {"data_uri": "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode()}
