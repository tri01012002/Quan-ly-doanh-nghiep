"""FastAPI application entry point: uvicorn spa.main:app --reload"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from spa import crypto, middleware, models  # noqa: F401  (models registers tables)
from spa.api.routes import (
    access,
    accounting,
    ai,
    audit,
    auth,
    bookings,
    business_models,
    operations,
    calendar,
    calls,
    care,
    customer_app,
    customer_services,
    catalog,
    channels,
    commissions,
    customers,
    daily_report,
    dashboard,
    devices,
    employees,
    feedback,
    finance,
    stock,
    profit,
    recalls,
    invoices,
    inbox,
    knowledge,
    leave,
    marketing,
    records,
    payroll,
    workspace,
    crm,
    reports,
    schedule,
    security,
    staff_app,
    wifi_attendance,
    webchat,
    work,
)
from spa.config import DEV_SECRET_KEY, settings
from spa.errors import DomainError

WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"


def _check_production_settings() -> None:
    crypto.check_keys()  # a malformed DATA_ENCRYPTION_KEYS fails here, not at the first webhook
    if settings.ENVIRONMENT != "production":
        return
    if settings.SECRET_KEY == DEV_SECRET_KEY or len(settings.SECRET_KEY) < 32:
        raise RuntimeError("Set a random SECRET_KEY of at least 32 characters in production")
    if crypto.DEV_DATA_KEY in crypto.configured_keys():
        raise RuntimeError("Set DATA_ENCRYPTION_KEYS in production (python scripts/rotate_secrets.py --new-key)")
    problems = middleware.production_problems()
    if problems:
        raise RuntimeError("Unsafe production settings:\n- " + "\n- ".join(problems))


def create_app() -> FastAPI:
    _check_production_settings()
    middleware.install_log_redaction()
    production = settings.ENVIRONMENT == "production"
    # No public map of the API in production: /docs, /redoc and /openapi.json are off.
    app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION,
                  docs_url=None if production else "/docs", redoc_url=None if production else "/redoc",
                  openapi_url=None if production else "/openapi.json")
    app.add_middleware(middleware.InTurn, free=("/health",))
    app.add_middleware(middleware.SecurityHeaders)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DomainError)
    async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}},
        )

    @app.get("/health", tags=["ops"])
    def health() -> dict:
        return {"status": "ok", "version": settings.APP_VERSION}

    for module in (auth, calendar, catalog, employees, customers, schedule, bookings, reports, channels, inbox, knowledge,
                   webchat, audit, commissions, daily_report, calls, devices, leave, feedback, finance,
                   stock, profit, invoices, recalls, customer_app, work, payroll, workspace, crm, records,
                   business_models, accounting, dashboard, care, marketing, security, operations,
                   staff_app, access, customer_services, ai, wifi_attendance):
        app.include_router(module.router, prefix=settings.API_PREFIX)
    # Time clocks call /iclock/* at the server root (their firmware fixes the path).
    app.include_router(devices.iclock_router)
    # Short links sent to customers: /f/<token> (feedback after a visit).
    app.include_router(feedback.page_router)
    # The invoice lookup printed on every e-invoice: /tra-cuu/<code>.
    app.include_router(invoices.page_router)
    # Landing pages with a registration form: /l/<address>. The spa's public web page: /site/<organization>.
    app.include_router(marketing.page_router)
    app.include_router(operations.page_router)
    if not production and WEB_DIST.joinpath("index.html").is_file():
        # Trying it out on one machine: the built web app from this same server, no Node.js and no proxy needed.
        # In production Caddy serves these files with its own security headers.
        app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
    return app


app = create_app()
