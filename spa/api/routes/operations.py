"""Automations, website forms, the public page and its articles, results by source, tickets and the system page."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select

from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.config import settings
from spa.errors import NotFound
from spa.models import Organization
from spa.schemas.operations import (
    ContentActionIn, ContentIn, ContentUpdate, LeadFormIn, MetricIn, RuleIn, TicketIn, TicketMoveIn,
    TicketUpdate, TranslateIn,
)
from spa.services import automation, guard, site, site_articles, source_report, system_status, tickets, web_leads

ASSETS = Path(__file__).resolve().parents[2] / "static" / "site"
router = APIRouter(tags=["operations"])
page_router = APIRouter(prefix="/site", include_in_schema=False)
SITE_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "img-src 'self' data:; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff",
}


# ---- automations
@router.get("/automations")
def list_automations(session: SessionDep, ctx: ContextDep) -> dict:
    return automation.overview(session, ctx)


@router.patch("/automations/{key}")
def update_automation(key: str, body: RuleIn, session: SessionDep, ctx: ContextDep) -> dict:
    return automation.update_rule(session, ctx, key, **body.model_dump())


@router.post("/automations/{key}/run")
def run_automation(key: str, session: SessionDep, ctx: ContextDep) -> dict:
    return automation.run_now(session, ctx, key)


@router.get("/automation-log")
def automation_log(session: SessionDep, ctx: ContextDep, key: str | None = None,
                   status: str | None = Query(default=None, pattern="^(done|skipped|failed|pending)$")) -> list[dict]:
    return automation.log(session, ctx, key=key, status=status)


@router.post("/automation-log/messages/{message_id}/retry", status_code=status.HTTP_204_NO_CONTENT)
def retry_message(message_id: str, session: SessionDep, ctx: ContextDep) -> None:
    automation.retry_message(session, ctx, message_id)


# ---- website
@router.post("/public/leads/{organization_id}", status_code=status.HTTP_201_CREATED)
def submit_lead(organization_id: str, body: LeadFormIn, session: SessionDep, request: Request) -> dict:
    """The website form. The answer is the same for a new customer, a known one and spam: nothing leaks."""
    web_leads.submit(session, organization_id, ip=client_ip(request), **body.model_dump())
    return {"received": True}


@router.get("/web-leads")
def list_web_leads(session: SessionDep, ctx: ContextDep, days: int = 30,
                   status: str | None = Query(default=None, pattern="^(accepted|existing|spam)$")) -> dict:
    return guard.hide(session, ctx, web_leads.listing(session, ctx, status=status, days=days))


@router.post("/web-leads/{lead_id}/not-spam", status_code=status.HTTP_204_NO_CONTENT)
def not_spam(lead_id: str, session: SessionDep, ctx: ContextDep) -> None:
    web_leads.not_spam(session, ctx, lead_id)


@page_router.get("/assets/{name}")
def asset(name: str) -> Response:
    kinds = {"site.css": "text/css; charset=utf-8", "site.js": "text/javascript; charset=utf-8"}
    if name not in kinds:
        raise NotFound("No such file")
    return Response((ASSETS / name).read_bytes(), media_type=kinds[name],
                    headers={"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"})


@page_router.get("")
def only_site(session: SessionDep) -> RedirectResponse:
    """/site: straight to the page when this server holds one spa."""
    ids = session.execute(select(Organization.id).where(Organization.status == "active").limit(2)).scalars().all()
    if len(ids) != 1:
        raise NotFound("Unknown site")
    return RedirectResponse(f"/site/{ids[0]}", headers={"Cache-Control": "no-store"})


@page_router.get("/{organization_id}/policy", response_class=HTMLResponse)
def policy(organization_id: str, session: SessionDep, lang: str = "vi") -> HTMLResponse:
    return HTMLResponse(site.render_policy(session, organization_id, lang), headers=SITE_HEADERS)


@page_router.get("/{organization_id}", response_class=HTMLResponse)
def page(organization_id: str, session: SessionDep, request: Request, lang: str | None = None) -> HTMLResponse:
    language = lang or (request.headers.get("accept-language") or "vi")[:2].lower()
    return HTMLResponse(site.render(session, organization_id, language, settings.API_PREFIX), headers=SITE_HEADERS)


# ---- what each source of customers costs and brings
@router.get("/marketing/report")
def marketing_report(month: str, session: SessionDep, ctx: ContextDep) -> dict:
    return source_report.report(session, ctx, month)


@router.put("/marketing/metrics", status_code=status.HTTP_204_NO_CONTENT)
def save_metric(body: MetricIn, session: SessionDep, ctx: ContextDep) -> None:
    source_report.save_metric(session, ctx, **body.model_dump())


# ---- articles of the public web page
@router.get("/site-articles")
def list_article(session: SessionDep, ctx: ContextDep, stage: str | None = None, q: str | None = None) -> dict:
    return site_articles.listing(session, ctx, stage=stage, q=q)


@router.post("/site-articles", status_code=status.HTTP_201_CREATED)
def create_article(body: ContentIn, session: SessionDep, ctx: ContextDep) -> dict:
    return site_articles.create(session, ctx, **body.model_dump())


@router.get("/site-articles/{item_id}")
def get_article(item_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return site_articles.out(session, ctx, item_id)


@router.patch("/site-articles/{item_id}")
def update_article(item_id: str, body: ContentUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return site_articles.update(session, ctx, item_id, **body.model_dump(exclude_unset=True))


@router.post("/site-articles/{item_id}/actions")
def act_on_article(item_id: str, body: ContentActionIn, session: SessionDep, ctx: ContextDep) -> dict:
    return site_articles.act(session, ctx, item_id, body.action, body.note)


@router.post("/site-articles/{item_id}/translations", status_code=status.HTTP_201_CREATED)
def translate(item_id: str, body: TranslateIn, session: SessionDep, ctx: ContextDep) -> dict:
    return site_articles.translate(session, ctx, item_id, body.language)


# ---- tickets
@router.get("/tickets")
def list_tickets(kind: str, session: SessionDep, ctx: ContextDep) -> dict:
    return tickets.listing(session, ctx, kind)


@router.post("/tickets", status_code=status.HTTP_201_CREATED)
def create_ticket(body: TicketIn, session: SessionDep, ctx: ContextDep) -> dict:
    return tickets.create(session, ctx, **body.model_dump())


@router.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return tickets.out(session, ctx, ticket_id)


@router.patch("/tickets/{ticket_id}")
def update_ticket(ticket_id: str, body: TicketUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return tickets.update(session, ctx, ticket_id, **body.model_dump(exclude_unset=True))


@router.post("/tickets/{ticket_id}/move")
def move_ticket(ticket_id: str, body: TicketMoveIn, session: SessionDep, ctx: ContextDep) -> dict:
    return tickets.move(session, ctx, ticket_id, body.status, body.note)


# ---- system
@router.get("/system")
def system(session: SessionDep, ctx: ContextDep) -> dict:
    return system_status.status(session, ctx)


@router.post("/system/backup")
def backup_now(session: SessionDep, ctx: ContextDep) -> dict:
    return system_status.backup_now(session, ctx)
