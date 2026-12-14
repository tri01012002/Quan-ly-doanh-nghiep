"""Time clocks: devices and their user numbers (settings), punches and file import (managers), and the
fixed ``/iclock/*`` paths a ZKTeco device calls itself (ADMS / "cloud server" push)."""

from __future__ import annotations

import logging
from datetime import date

from fastapi import APIRouter, Request, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.exc import IntegrityError

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import AttendanceDeviceIn, AttendanceDeviceUpdate, DeviceUserIn
from spa.services import devices

log = logging.getLogger(__name__)
router = APIRouter(tags=["time clocks"])
# Mounted at the server root: the device firmware only lets you set the server address and port.
iclock_router = APIRouter(prefix="/iclock", include_in_schema=False)


@router.get("/attendance-devices")
def list_devices(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return [devices.device_out(d) for d in devices.list_devices(session, ctx)]


@router.post("/attendance-devices", status_code=status.HTTP_201_CREATED)
def create_device(body: AttendanceDeviceIn, session: SessionDep, ctx: ContextDep) -> dict:
    return devices.device_out(devices.create_device(session, ctx, **body.model_dump()))


@router.patch("/attendance-devices/{device_id}")
def update_device(device_id: str, body: AttendanceDeviceUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return devices.device_out(devices.update_device(session, ctx, device_id, **body.model_dump(exclude_unset=True)))


@router.get("/attendance-devices/{device_id}/users")
def list_users(device_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    """User numbers linked to employees, and numbers seen in punches that nobody is linked to yet."""
    return devices.list_users(session, ctx, device_id)


@router.put("/attendance-devices/{device_id}/users")
def set_user(device_id: str, body: DeviceUserIn, session: SessionDep, ctx: ContextDep) -> dict:
    user = devices.set_user(session, ctx, device_id, pin=body.pin, employee_id=body.employee_id)
    return {"id": user.id, "pin": user.pin, "employee_id": user.employee_id}


@router.delete("/attendance-device-users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: str, session: SessionDep, ctx: ContextDep) -> None:
    devices.delete_user(session, ctx, user_id)


@router.post("/attendance-devices/{device_id}/import")
async def import_file(device_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    """Body: the raw attlog.dat file copied off the device (any content type)."""
    return devices.import_file(session, ctx, device_id, await request.body())


@router.get("/attendance/punches")
def list_punches(branch_id: str, day: date, session: SessionDep, ctx: ContextDep,
                 device_id: str | None = None) -> list[dict]:
    return devices.list_punches(session, ctx, branch_id=branch_id, day=day, device_id=device_id)


@router.get("/attendance/devices-status")
def devices_status(session: SessionDep, ctx: ContextDep) -> dict:
    return devices.status(session, ctx)


# --------------------------------------------------------------------------- the device's own calls


def _text(body: str, code: int = 200) -> PlainTextResponse:
    return PlainTextResponse(body, status_code=code)


def _device(request: Request, session):
    """The registered, active device by ?SN=, if it calls from an allowed address."""
    device = devices.device_by_serial(session, request.query_params.get("SN"))
    if device is None:
        log.warning("time clock with unknown serial %r from %s", request.query_params.get("SN"),
                    request.client.host if request.client else None)
        return None, _text("UNKNOWN DEVICE", 404)
    ip = request.client.host if request.client else None
    allowed = devices.address_allowed(device, ip)
    devices.seen(session, device, ip, allowed=allowed)
    if not allowed:
        return None, _text("FORBIDDEN", 403)
    return device, None


@iclock_router.get("/cdata")
def cdata_get(request: Request, session: SessionDep) -> PlainTextResponse:
    device, refused = _device(request, session)
    if refused:
        return refused
    if request.query_params.get("options") == "all":
        return _text(devices.handshake(session, device))
    return _text("OK")


@iclock_router.post("/cdata")
async def cdata_post(request: Request, session: SessionDep) -> PlainTextResponse:
    device, refused = _device(request, session)
    if refused:
        return refused
    body = (await request.body()).decode("utf-8", errors="replace")
    try:
        counts = devices.receive(session, device, table=request.query_params.get("table"),
                                 stamp=request.query_params.get("Stamp"), body=body)
    except IntegrityError:  # the same punches arriving twice at once: let the device send them again
        session.rollback()
        return _text("RETRY", 503)
    if counts:
        log.info("time clock %s: %s", device.serial_number, counts)
    return _text("OK")


@iclock_router.get("/getrequest")
def getrequest(request: Request, session: SessionDep) -> PlainTextResponse:
    """The device asks for commands: there are none."""
    _, refused = _device(request, session)
    return refused or _text("OK")


@iclock_router.post("/devicecmd")
def devicecmd(request: Request, session: SessionDep) -> PlainTextResponse:
    _, refused = _device(request, session)
    return refused or _text("OK")
