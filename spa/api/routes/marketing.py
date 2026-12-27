"""Marketing: campaigns, content, fanpage comments, landing pages, and the public side of those pages."""

from __future__ import annotations

from datetime import date
from html import escape
from pathlib import Path

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import HTMLResponse
from pydantic import Field

from spa import ratelimit
from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.errors import NotFound
from spa.schemas.api import DecisionIn, _In
from spa.services import guard, landing, marketing

ASSETS = Path(__file__).resolve().parents[2] / "static" / "landing"

router = APIRouter(tags=["marketing"])
page_router = APIRouter(prefix="/l", include_in_schema=False)

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
HEADERS = {"Content-Security-Policy": CSP, "Cache-Control": "no-store", "Referrer-Policy": "strict-origin-when-cross-origin",
           "X-Content-Type-Options": "nosniff"}
MONEY = 10_000_000_000_000


class CampaignIn(_In):
    name: str | None = Field(default=None, max_length=200)
    company_id: str | None = None
    branch_id: str | None = None
    objective: str | None = Field(default=None, max_length=5000)
    audience: str | None = Field(default=None, max_length=5000)
    positioning: str | None = Field(default=None, max_length=5000)
    message: str | None = Field(default=None, max_length=5000)
    platforms: list[str] | None = None
    start_day: date | None = None
    end_day: date | None = None
    budget_vnd: int | None = Field(default=None, ge=0, le=MONEY)
    resources: str | None = Field(default=None, max_length=5000)
    target_leads: int | None = Field(default=None, ge=0, le=10_000_000)
    target_bookings: int | None = Field(default=None, ge=0, le=10_000_000)
    target_revenue_vnd: int | None = Field(default=None, ge=0, le=MONEY)
    owner_user_id: str | None = None


class ContentIn(_In):
    title: str | None = Field(default=None, max_length=300)
    kind: str | None = None
    campaign_id: str | None = None
    branch_id: str | None = None
    platforms: list[str] | None = None
    idea: str | None = Field(default=None, max_length=10000)
    script: str | None = Field(default=None, max_length=50000)
    body: str | None = Field(default=None, max_length=50000)
    visual_brief: str | None = Field(default=None, max_length=10000)
    files: str | None = Field(default=None, max_length=5000)
    file_format: str | None = Field(default=None, max_length=200)
    ai_tools: str | None = Field(default=None, max_length=300)
    licence_note: str | None = Field(default=None, max_length=500)
    is_medical: bool | None = None
    shows_patient: bool | None = None
    patient_consent_ref: str | None = Field(default=None, max_length=300)
    owner_user_id: str | None = None
    due_on: date | None = None
    publish_on: date | None = None
    reusable: bool | None = None


class ActionIn(_In):
    action: str
    note: str | None = Field(default=None, max_length=1000)
    url: str | None = Field(default=None, max_length=500)


class StepIn(_In):
    step: str
    owner_user_id: str | None = None
    due_on: date | None = None
    output: str | None = Field(default=None, max_length=1000)
    done: bool | None = None


class MetricIn(_In):
    platform: str
    day: date
    reach: int = Field(default=0, ge=0, le=MONEY)
    impressions: int = Field(default=0, ge=0, le=MONEY)
    interactions: int = Field(default=0, ge=0, le=MONEY)
    video_views: int = Field(default=0, ge=0, le=MONEY)
    visits: int = Field(default=0, ge=0, le=MONEY)
    cost_vnd: int = Field(default=0, ge=0, le=MONEY)


class StatusIn(_In):
    status: str


class CommentUpdate(_In):
    status: str | None = None
    assigned_user_id: str | None = None
    customer_id: str | None = None
    note: str | None = Field(default=None, max_length=500)


class PageIn(_In):
    slug: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, max_length=200)
    brand: str | None = Field(default=None, max_length=200)
    intro: str | None = Field(default=None, max_length=1000)
    body: str | None = Field(default=None, max_length=20000)
    theme: str | None = None
    branch_id: str | None = None
    company_id: str | None = None
    campaign_id: str | None = None
    service_ids: list[str] | None = Field(default=None, max_length=50)
    show_prices: bool | None = None
    show_team: bool | None = None
    legal_text: str | None = Field(default=None, max_length=5000)
    privacy_text: str | None = Field(default=None, max_length=5000)
    button_label: str | None = Field(default=None, max_length=60)
    thank_you: str | None = Field(default=None, max_length=500)


class PublishIn(_In):
    on: bool


class LeadFormIn(_In):
    full_name: str = Field(max_length=200)
    phone: str = Field(max_length=32)
    message: str | None = Field(default=None, max_length=2000)
    service_id: str | None = Field(default=None, max_length=36)
    agree_privacy: bool = False
    marketing_consent: bool = False
    website: str = Field(default="", max_length=300)  # a field people do not see: only scripts fill it in
    utm_source: str | None = Field(default=None, max_length=200)
    utm_medium: str | None = Field(default=None, max_length=200)
    utm_campaign: str | None = Field(default=None, max_length=200)


NOT_NULL = {"kind", "platforms", "is_medical", "shows_patient", "reusable", "theme", "service_ids", "show_prices", "show_team",
            "budget_vnd"}


def _set(body: _In) -> dict:
    """What was sent; an empty value clears a field, except where there must be one."""
    return {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None or k not in NOT_NULL}


@router.get("/marketing/options")
def options(session: SessionDep, ctx: ContextDep) -> dict:
    return {**marketing.options(session, ctx), "people": marketing.people(session, ctx)}


@router.get("/marketing/campaigns")
def list_campaigns(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return marketing.campaigns(session, ctx)


@router.post("/marketing/campaigns", status_code=status.HTTP_201_CREATED)
def create_campaign(body: CampaignIn, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.create_campaign(session, ctx, **_set(body))


@router.get("/marketing/campaigns/{campaign_id}")
def get_campaign(campaign_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.campaign(session, ctx, campaign_id)


@router.patch("/marketing/campaigns/{campaign_id}")
def update_campaign(campaign_id: str, body: CampaignIn, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.update_campaign(session, ctx, campaign_id, **_set(body))


@router.post("/marketing/campaigns/{campaign_id}/submit")
def submit_campaign(campaign_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.submit_campaign(session, ctx, campaign_id)


@router.post("/marketing/campaigns/{campaign_id}/approve")
def approve_campaign(campaign_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.decide_campaign(session, ctx, campaign_id, approve=True, note=body.note)


@router.post("/marketing/campaigns/{campaign_id}/reject")
def reject_campaign(campaign_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.decide_campaign(session, ctx, campaign_id, approve=False, note=body.note)


@router.post("/marketing/campaigns/{campaign_id}/status")
def move_campaign(campaign_id: str, body: StatusIn, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.move_campaign(session, ctx, campaign_id, body.status)


@router.get("/marketing/contents")
def list_contents(session: SessionDep, ctx: ContextDep, state: str | None = None, campaign_id: str | None = None, kind: str | None = None,
                  platform: str | None = None, reusable: bool = False, q: str | None = None, start: date | None = None,
                  end: date | None = None) -> dict:
    return marketing.contents(session, ctx, status=state or None, campaign_id=campaign_id or None, kind=kind or None,
                              platform=platform or None, reusable=reusable, q=q, start=start, end=end)


@router.post("/marketing/contents", status_code=status.HTTP_201_CREATED)
def create_content(body: ContentIn, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.create_content(session, ctx, **_set(body))


@router.get("/marketing/contents/{content_id}")
def get_content(content_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.content(session, ctx, content_id)


@router.patch("/marketing/contents/{content_id}")
def update_content(content_id: str, body: ContentIn, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.update_content(session, ctx, content_id, **_set(body))


@router.post("/marketing/contents/{content_id}/move")
def move_content(content_id: str, body: ActionIn, session: SessionDep, ctx: ContextDep) -> dict:
    """start, submit, pass_review (a doctor, medical content), approve, send_back, publish."""
    return marketing.move_content(session, ctx, content_id, body.action, note=body.note, url=body.url)


@router.put("/marketing/contents/{content_id}/steps")
def set_step(content_id: str, body: StepIn, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.set_step(session, ctx, content_id, **body.model_dump())


@router.put("/marketing/contents/{content_id}/metrics")
def add_metrics(content_id: str, body: MetricIn, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.add_metrics(session, ctx, content_id, **body.model_dump())


@router.get("/marketing/comments")
def list_comments(session: SessionDep, ctx: ContextDep, state: str | None = None) -> dict:
    return marketing.comments(session, ctx, status=state or None)


@router.patch("/marketing/comments/{comment_id}")
def update_comment(comment_id: str, body: CommentUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return marketing.update_comment(session, ctx, comment_id, **body.model_dump(exclude_unset=True))


# ---------------------------------------------------------------- landing pages (staff)


@router.get("/marketing/pages")
def list_pages(session: SessionDep, ctx: ContextDep) -> dict:
    return landing.list_pages(session, ctx)


@router.post("/marketing/pages", status_code=status.HTTP_201_CREATED)
def create_page(body: PageIn, session: SessionDep, ctx: ContextDep) -> dict:
    return landing.save_page(session, ctx, None, **_set(body))


@router.patch("/marketing/pages/{page_id}")
def update_page(page_id: str, body: PageIn, session: SessionDep, ctx: ContextDep) -> dict:
    return landing.save_page(session, ctx, page_id, **_set(body))


@router.post("/marketing/pages/{page_id}/publish")
def publish_page(page_id: str, body: PublishIn, session: SessionDep, ctx: ContextDep) -> dict:
    return landing.publish(session, ctx, page_id, body.on)


@router.post("/marketing/pages/{page_id}/request-approval")
def request_page_approval(page_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return landing.request_approval(session, ctx, page_id)


@router.get("/marketing/pages/{page_id}/leads")
def page_leads(page_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return guard.hide(session, ctx, landing.submissions(session, ctx, page_id))


@router.get("/marketing/pages/{page_id}/preview")
def page_preview(page_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return landing.preview(session, ctx, page_id)


@router.get("/marketing/traffic")
def traffic(start: date, end: date, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return landing.traffic(session, ctx, start, end)


# ---------------------------------------------------------------- landing pages (visitors)


@router.post("/public/landing/{slug}/lead")
def send_form(slug: str, body: LeadFormIn, session: SessionDep, request: Request) -> dict:
    ip = client_ip(request)
    ratelimit.landing_forms.check(ip)
    ratelimit.landing_forms.miss(ip)  # every form counts towards the limit of its address
    data = body.model_dump()
    if data.pop("website"):
        return {"message": "Cảm ơn anh/chị."}  # a script: nothing is kept, and it is not told
    return landing.submit(session, slug, **data)


def _asset(name: str, media_type: str) -> Response:
    return Response((ASSETS / name).read_bytes(), media_type=media_type,
                    headers={"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"})


@page_router.get("/assets/page.js")
def page_script():
    return _asset("page.js", "text/javascript; charset=utf-8")


@page_router.get("/assets/page.css")
def page_style():
    return _asset("page.css", "text/css; charset=utf-8")


@page_router.get("/{slug}", response_class=HTMLResponse)
def page(slug: str, session: SessionDep, request: Request, utm_source: str = "") -> HTMLResponse:
    ip = client_ip(request)
    ratelimit.landing_lookup.check(ip)
    try:
        data = landing.public_view(session, slug, utm_source[:64])
    except NotFound:
        ratelimit.landing_lookup.miss(ip)
        return HTMLResponse('<!doctype html><html lang="vi"><meta charset="utf-8"><title>Không tìm thấy trang</title>'
                            "<p>Trang này không còn hoạt động.</p></html>", status_code=404, headers=HEADERS)
    return HTMLResponse(render(data), headers=HEADERS)


def _money(value: int) -> str:
    return f"{value:,} đ".replace(",", ".")


def _paragraphs(text: str | None) -> str:
    return "".join(f"<p>{escape(p.strip()).replace(chr(10), '<br>')}</p>" for p in (text or "").split("\n\n") if p.strip())


def render(d: dict) -> str:
    """The whole page as plain HTML, so search engines and slow phones read it without the script."""
    e = escape
    services = "".join(
        f'<li><div class="row"><span>{e(s["name"])}</span>'
        + (f'<span class="price">{_money(s["price_vnd"])}</span>' if s["price_vnd"] is not None else "") + "</div>"
        + (f'<p>{e(s["description"])}</p>' if s["description"] else "") + f'<p>Khoảng {s["minutes"]} phút</p></li>' for s in d["services"])
    team = "".join(f'<li>{e(p["name"])}<span>{e(p["role"])}</span></li>' for p in d["team"])
    places = "".join(
        f'<li><div class="row"><span>{e(p["name"])}</span></div>' + (f'<p>{e(p["address"])}</p>' if p["address"] else "")
        + (f'<p>Điện thoại: <a href="tel:{e(p["phone"])}">{e(p["phone"])}</a></p>' if p["phone"] else "")
        + (f'<p>Email: {e(p["email"])}</p>' if p["email"] else "") + (f'<p>Giờ mở cửa: {e(p["hours"])}</p>' if p["hours"] else "") + "</li>"
        for p in d["places"])
    choices = "".join(f'<option value="{e(s["id"])}">{e(s["name"])}</option>' for s in d["services"])
    phone = next((p["phone"] for p in d["places"] if p["phone"]), None)
    c = d["company"]
    company = ""
    if c:
        company = "<p>" + " · ".join(e(x) for x in (c["name"], f'Mã số thuế: {c["tax_code"]}' if c["tax_code"] else None, c["address"],
                                                    c["phone"], c["email"]) if x) + "</p>"
    call = f'<a href="tel:{e(phone)}">Gọi {e(phone)}</a>' if phone else ""
    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(d["title"])} | {e(d["brand"])}</title>
<meta name="description" content="{e((d["intro"] or d["title"])[:300])}">
<meta property="og:title" content="{e(d["title"])}">
<meta property="og:type" content="website">
<link rel="stylesheet" href="/l/assets/page.css">
</head>
<body class="{e(d["theme"])}">
<div class="top"><div class="wrap"><span class="brand">{e(d["brand"])}</span>{call}</div></div>
<main class="wrap hero"><div class="grid">
<div class="text">
<h1>{e(d["title"])}</h1>
{f'<p class="intro">{e(d["intro"])}</p>' if d["intro"] else ""}
<a class="jump" href="#dang-ky">{e(d["button_label"])}</a>
{_paragraphs(d["body"])}
{f'<h2>Dịch vụ</h2><ul class="list">{services}</ul>' if services else ""}
{f'<h2>Đội ngũ</h2><ul class="people">{team}</ul>' if team else ""}
{f'<h2>Địa chỉ và liên hệ</h2><ul class="list">{places}</ul>' if places else ""}
</div>
<section class="form-card" id="dang-ky">
<h2>{e(d["button_label"])}</h2>
<p class="done" id="done" tabindex="-1" role="status" hidden></p>
<form id="lead" data-slug="{e(d["slug"])}" novalidate>
<label>Họ và tên<input name="full_name" autocomplete="name" maxlength="200" required></label>
<label>Số điện thoại<input name="phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="32" required></label>
{f'<label>Dịch vụ quan tâm<select name="service_id"><option value="">Chưa chọn</option>{choices}</select></label>' if choices else ""}
<label>Lời nhắn<textarea name="message" maxlength="2000"></textarea></label>
<div class="trap" aria-hidden="true"><label>Website<input name="website" tabindex="-1" autocomplete="off"></label></div>
<details><summary>Thông tin của anh/chị được dùng thế nào</summary><div>{e(d["privacy_text"])}</div></details>
<label class="check"><input type="checkbox" name="agree" required><span>Tôi đã đọc và đồng ý để cơ sở dùng thông tin trên để liên hệ tư vấn.</span></label>
<label class="check"><input type="checkbox" name="marketing"><span>Tôi muốn nhận tin ưu đãi (không bắt buộc, có thể hủy bất cứ lúc nào).</span></label>
<p class="error" id="error" role="alert" tabindex="-1" hidden></p>
<button type="submit">{e(d["button_label"])}</button>
</form>
</section>
</div></main>
<footer><div class="wrap">{company}{f'<p>{e(d["legal_text"])}</p>' if d["legal_text"] else ""}<p>{e(d["brand"])}</p></div></footer>
<script src="/l/assets/page.js"></script>
</body>
</html>"""
