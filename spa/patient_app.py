"""The APEC customers' app (websites/apec-app) as its own server: uvicorn spa.patient_app:app --port 8003

Opened from its address and added to the phone's home screen; there is no store or .apk version yet. Only the app and the
customer part of the API (``/app/...``) answer here: nothing of the management system.

Outside production it runs on made-up data: the sign-in code is shown on the screen instead of sent by SMS, and whoever
signs up gets a sample treatment (spa/services/app_demo.py). In production codes go by SMS and nothing is made up.
"""

from __future__ import annotations

import io
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel, Field

from spa import middleware, models, timeutil  # noqa: F401  (models registers tables)
from spa.api.deps import SessionDep
from spa.api.routes import customer_app as routes
from spa.config import settings
from spa.db import SessionLocal
from spa.errors import DomainError
from spa.security import decode_token
from spa.services import app_chat, app_demo, clinic_site, customer_app, hours

ROOT = Path(__file__).resolve().parent.parent / "websites"
FOLDER = ROOT / "apec-app"
SITE = "apec"
DEMO = settings.ENVIRONMENT != "production"
# Browsers only open the microphone over HTTPS: the port of the same app with a certificate (deploy/app-apec), if any.
SECURE_PORT = int(os.environ.get("APP_SECURE_PORT") or 0) or None
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                               "font-src https://fonts.gstatic.com; img-src 'self' data: blob:; connect-src 'self'; manifest-src 'self'; "
                               "base-uri 'none'; form-action 'none'; frame-ancestors 'self'; object-src 'none'",
    "Cache-Control": "no-cache", "X-Robots-Tag": "noindex",
    # The assistant listens through the browser (websites/apec-app/talk.js); no audio reaches this server.
    "Permissions-Policy": "camera=(), microphone=(self), geolocation=(), payment=()",
}
FILES = {"style.css": "text/css; charset=utf-8", "app.js": "text/javascript; charset=utf-8", "bot.js": "text/javascript; charset=utf-8",
         "art.js": "text/javascript; charset=utf-8", "bot-lang.js": "text/javascript; charset=utf-8", "talk.js": "text/javascript; charset=utf-8",
         "manifest.webmanifest": "application/manifest+json", "icon-180.png": "image/png", "icon-192.png": "image/png",
         "icon-512.png": "image/png", "icon-mask.png": "image/png", "logo.png": "image/png"}


@asynccontextmanager
async def _start(_app: FastAPI) -> AsyncIterator[None]:
    if DEMO:
        with SessionLocal() as session:
            app_demo.prepare(session)
    yield


middleware.install_log_redaction()
app = FastAPI(title="APEC Dental", docs_url=None, redoc_url=None, openapi_url=None, lifespan=_start)
app.add_middleware(middleware.InTurn, free=("/health", "/shared/", "/photos/", *(f"/{f}" for f in FILES)))
app.add_middleware(middleware.SecurityHeaders)
API = settings.API_PREFIX


@app.exception_handler(DomainError)
async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}})


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get(f"{API}/app/config")
def config(session: SessionDep) -> dict:
    """What the app needs before sign-in: which clinic it is and what can be booked."""
    if DEMO:
        app_demo.top_up(session)
    branch = clinic_site.branch_of(session, SITE)
    known = {key: clinic_site.service_of(session, SITE, branch, key) for key in clinic_site.config(SITE)["services"]}
    setting = customer_app.settings_for(session, branch.organization_id)
    return {"organization_id": branch.organization_id, "branch_id": branch.id, "name": clinic_site.config(SITE)["name"],
            "address": branch.address or clinic_site.config(SITE)["address"], "phone": branch.phone or clinic_site.config(SITE)["phone"],
            "hours": hours.describe(branch, "vi"), "hours_en": hours.describe(branch, "en"), "secure_port": SECURE_PORT, "ai": app_chat.ready(), "demo": DEMO, "enabled": setting.enabled,
            "cancel_cutoff_hours": setting.cancel_cutoff_hours,
            "services": [{"key": k, "id": s.id, "minutes": s.duration_minutes} for k, s in known.items() if s is not None]}


@app.post(f"{API}/app/signup")
def sign_up(body: routes.SignUpIn, session: SessionDep, request: Request) -> dict:
    credentials = request.headers.get("authorization", "")
    claims = routes._claims(HTTPAuthorizationCredentials(scheme="bearer", credentials=credentials[7:])
                            if credentials.lower().startswith("bearer ") else None)
    result = customer_app.sign_up(session, claims, **body.model_dump())
    if DEMO:
        app_demo.fill(session, customer_app.from_claims(session, decode_token(result["token"])).customer)
    return result


class BookingIn(BaseModel):
    service: app_chat.Service | None = None
    day: str | None = Field(default=None, pattern=r"^\d{4}-\d\d-\d\d$")
    time: str | None = Field(default=None, pattern=r"^\d\d:\d\d$")
    waiting_for_yes: bool = False


class ChatIn(BaseModel):
    lang: app_chat.Lang = "vi"
    turns: list[app_chat.Turn] = Field(min_length=1, max_length=40)
    booking: BookingIn | None = None


@app.post(f"{API}/app/me/chat")
def chat(body: ChatIn, request: Request) -> dict:
    """The assistant's next answer in a free conversation. The database is let go before Claude is asked: that takes seconds."""
    credentials = request.headers.get("authorization", "")
    claims = routes._claims(HTTPAuthorizationCredentials(scheme="bearer", credentials=credentials[7:])
                            if credentials.lower().startswith("bearer ") else None)
    with SessionLocal() as session:
        customer_id = customer_app.from_claims(session, claims).customer.id
        branch = clinic_site.branch_of(session, SITE)
        known = clinic_site.config(SITE)
        clinic = {"name": known["name_en"], "address": branch.address or known["address"], "phone": branch.phone or known["phone"],
                  "hours": hours.describe(branch, "en") or "7:30 to 19:30, every day"}
    return app_chat.reply(customer_id, body.turns, lang=body.lang, today=timeutil.local_today("Asia/Ho_Chi_Minh"), clinic=clinic,
                          booking=body.booking.model_dump() if body.booking else None)


# The customer part of the CRM's API, and only that: the staff routes of the same file are not mounted.
_customer = APIRouter()
_customer.routes.extend(r for r in routes.router.routes if r.path.startswith("/app/") and r.path != "/app/signup")
app.include_router(_customer, prefix=API)


@app.get("/qr.svg")
def qr(request: Request) -> Response:
    """The app's address as a QR code, for the page shown on a computer."""
    image = qrcode.make(str(request.base_url), image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=1)
    out = io.BytesIO()
    image.save(out)
    return Response(out.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-cache"})


def _asset(name: str):
    return lambda: Response((FOLDER / name).read_bytes(), media_type=FILES[name], headers={"Cache-Control": "no-cache"})


for _name in FILES:
    app.add_api_route(f"/{_name}", _asset(_name), methods=["GET", "HEAD"], response_model=None)
app.mount("/shared", StaticFiles(directory=ROOT / "shared"), name="shared")
app.mount("/photos", StaticFiles(directory=FOLDER / "photos"), name="photos")


@app.get("/")
def page() -> HTMLResponse:
    text = (FOLDER / "index.html").read_text("utf-8")

    def stamp(match: re.Match) -> str:
        file = ROOT / match[2].lstrip("/") if match[2].startswith("/shared/") else FOLDER / match[2]
        return f'{match[1]}{match[2]}?v={int(file.stat().st_mtime):x}"'

    return HTMLResponse(re.sub(r'((?:src|href)=")((?:/shared/)?[\w-]+\.(?:js|css))"', stamp, text), headers=HEADERS)
