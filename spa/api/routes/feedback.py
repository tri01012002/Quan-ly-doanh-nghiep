"""Customer feedback: the customer's page (no login, the token in the link is the key) and the managers' view."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from spa import ratelimit
from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.errors import NotFound
from spa.schemas.api import FeedbackIn, FollowUpIn
from spa.services import feedback, guard

ASSETS = Path(__file__).resolve().parents[2] / "static" / "feedback"

router = APIRouter(tags=["feedback"])
# Short link for the message: https://<spa server>/f/<token>. Mounted at the server root.
page_router = APIRouter(prefix="/f", include_in_schema=False)

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
HEADERS = {"Content-Security-Policy": CSP, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
           "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex"}


@router.get("/public/feedback/{token}")
def public_view(token: str, session: SessionDep, request: Request) -> dict:
    return _guarded(request, lambda: feedback.public_view(session, token))


@router.post("/public/feedback/{token}")
def submit(token: str, body: FeedbackIn, session: SessionDep, request: Request) -> dict:
    return _guarded(request, lambda: feedback.submit(session, token, [r.model_dump() for r in body.ratings]))


def _guarded(request: Request, call):
    """Unknown tokens count against the visitor's address (429 after too many)."""
    ip = client_ip(request)
    ratelimit.feedback_lookup.check(ip)
    try:
        return call()
    except NotFound:
        ratelimit.feedback_lookup.miss(ip)
        raise


@router.get("/feedback/summary")
def summary(branch_id: str, start_day: date, end_day: date, session: SessionDep, ctx: ContextDep) -> dict:
    return guard.hide(session, ctx, feedback.summary(session, ctx, branch_id=branch_id, start_day=start_day, end_day=end_day))


@router.post("/feedback/ratings/{rating_id}/follow-up")
def follow_up(rating_id: str, body: FollowUpIn, session: SessionDep, ctx: ContextDep) -> dict:
    return feedback.record_follow_up(session, ctx, rating_id, body.note)


def _asset(name: str, media_type: str) -> Response:
    return Response((ASSETS / name).read_bytes(), media_type=media_type,
                    headers={"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"})


@page_router.get("/assets/page.js")
def page_script():
    return _asset("page.js", "text/javascript; charset=utf-8")


@page_router.get("/assets/page.css")
def page_style():
    return _asset("page.css", "text/css; charset=utf-8")


@page_router.get("/{token}", response_class=HTMLResponse)
def page(token: str):
    """The same page for every token; the script reads the token from the address and asks the API."""
    return HTMLResponse((ASSETS / "page.html").read_text(encoding="utf-8"), headers=HEADERS)
