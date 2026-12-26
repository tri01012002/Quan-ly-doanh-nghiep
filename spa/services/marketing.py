"""Marketing (contract 9, 10): campaigns with their plan, budget, targets and approval; content from idea to published;
results per platform and day; comments on the fanpage.

Rules kept in code: a plan runs only after it is approved, and changing its figures takes the approval away. Content is
published only when approved; medical content first passes a doctor; an image of a patient needs the written permission's
reference. Every change of text keeps the text before it (``ContentEvent.snapshot``)."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Booking,
    Branch,
    ChannelAccount,
    ContentEvent,
    ContentItem,
    ContentMetric,
    ContentStep,
    Customer,
    LandingPage,
    LandingVisit,
    LeadSubmission,
    MarketingCampaign,
    Membership,
    PageComment,
    User,
)
from spa.models.org import ROLES
from spa.models.marketing import CONTENT_KINDS, CONTENT_STATUSES, CONTENT_STEPS, PLATFORMS
from spa.services import companies, dashboard, notifications, permissions, receivables
from spa.services import customers as customer_records
from spa.tenancy import TenantContext, load_branch

STEP_LABELS = {"research": "Nghiên cứu", "idea": "Ý tưởng", "plan": "Lập kế hoạch", "writing": "Viết nội dung / kịch bản",
               "design": "Thiết kế", "production": "Quay, chụp, sản xuất", "editing": "Biên tập, hậu kỳ", "review": "Kiểm duyệt",
               "approval": "Phê duyệt", "publish": "Xuất bản", "measure": "Đo lường", "optimise": "Tối ưu"}
STATUS_LABELS = {"idea": "Ý tưởng", "in_progress": "Đang thực hiện", "review": "Chờ kiểm duyệt", "approval": "Chờ phê duyệt",
                 "approved": "Đã duyệt", "published": "Đã xuất bản", "revise": "Cần chỉnh sửa"}
CAMPAIGN_LABELS = {"draft": "Nháp", "pending": "Chờ duyệt", "approved": "Đã duyệt", "running": "Đang chạy", "done": "Đã kết thúc",
                   "cancelled": "Đã hủy"}
PLAN_FIELDS = ("name", "company_id", "branch_id", "objective", "audience", "positioning", "message", "platforms", "start_day",
               "end_day", "budget_vnd", "resources", "target_leads", "target_bookings", "target_revenue_vnd", "owner_user_id")
TEXT_FIELDS = ("title", "idea", "script", "body", "visual_brief", "files", "file_format", "ai_tools", "licence_note")
CHECKED_FIELDS = (*TEXT_FIELDS, "kind", "is_medical", "shows_patient", "patient_consent_ref")
CONTENT_FIELDS = (*CHECKED_FIELDS, "campaign_id", "branch_id", "platforms", "owner_user_id", "due_on", "publish_on", "reusable")
VISUAL_KINDS = ("image", "short_video", "video", "ad")
COMMENT_ROLES = ("owner", "manager", "receptionist", "telesale")
TZ = "Asia/Ho_Chi_Minh"


def _today() -> date:
    return timeutil.local_today(TZ)


def _can_view(session: Session, ctx: TenantContext) -> None:
    if not any(permissions.has(session, ctx, p) for p in ("marketing.manage", "marketing.approve", "marketing.review")):
        raise Forbidden("Your role cannot see marketing", code="permission_denied", details={"permission": "marketing.manage"})


def _names(session: Session, ids) -> dict[str, str]:
    ids = {i for i in ids if i}
    return dict(session.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all()) if ids else {}


def _platforms(value: list[str] | None) -> str:
    value = list(dict.fromkeys(value or []))
    if set(value) - set(PLATFORMS):
        raise InvalidRequest("Unknown platform", code="unknown_platform")
    return ",".join(value)


def _split(value: str) -> list[str]:
    return [p for p in (value or "").split(",") if p]


def _next_code(session: Session, model, organization_id: str, prefix: str) -> str:
    start = f"{prefix}-{_today():%Y}-"
    codes = session.execute(select(model.code).where(model.organization_id == organization_id, model.code.like(f"{start}%"))).scalars()
    last = max((int(c[len(start):]) for c in codes if c[len(start):].isdigit()), default=0)
    return f"{start}{last + 1:04d}"


def _member(session: Session, ctx: TenantContext, user_id: str | None) -> None:
    if user_id and session.execute(select(Membership.id).where(
            Membership.organization_id == ctx.organization_id, Membership.user_id == user_id,
            Membership.status == "active")).first() is None:
        raise InvalidRequest("This person has no active account", code="owner_not_found")


def people(session: Session, ctx: TenantContext) -> list[dict]:
    _can_view(session, ctx)
    rows = session.execute(select(User.id, User.full_name, Membership.role).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == ctx.organization_id, Membership.status == "active").order_by(User.full_name)).all()
    return [{"user_id": r[0], "full_name": r[1], "role": r[2]} for r in rows]


def options(session: Session, ctx: TenantContext) -> dict:
    _can_view(session, ctx)
    return {"platforms": list(PLATFORMS), "steps": [{"key": s, "label": STEP_LABELS[s]} for s in CONTENT_STEPS],
            "content_statuses": STATUS_LABELS, "campaign_statuses": CAMPAIGN_LABELS, "content_kinds": list(CONTENT_KINDS),
            "can": {k: permissions.has(session, ctx, f"marketing.{k}") for k in ("manage", "approve", "review")}}


# --------------------------------------------------------------------------- campaigns


def _campaign(session: Session, ctx: TenantContext, campaign_id: str) -> MarketingCampaign:
    row = session.get(MarketingCampaign, campaign_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Campaign not found", code="campaign_not_found")
    if row.branch_id:
        ctx.check_branch(row.branch_id)
    return row


def _set_plan(session: Session, ctx: TenantContext, row: MarketingCampaign, fields: dict) -> bool:
    changed = False
    for key, value in fields.items():
        if key not in PLAN_FIELDS:
            raise InvalidRequest(f"Unknown field {key}", code="unknown_field")
        if key == "platforms":
            value = _platforms(value)
        elif isinstance(value, str):
            value = value.strip() or None
        if key == "company_id" and value:
            companies.get(session, ctx, value)
        if key == "branch_id" and value:
            load_branch(session, ctx, value)
        if key == "owner_user_id":
            _member(session, ctx, value)
        if getattr(row, key) != value:
            changed = True
            setattr(row, key, value)
    if not row.name or not row.start_day or not row.end_day:
        raise InvalidRequest("A campaign needs a name and its days", code="campaign_fields")
    if row.end_day < row.start_day:
        raise InvalidRequest("The last day is before the first", code="invalid_dates")
    if any((getattr(row, k) or 0) < 0 for k in ("budget_vnd", "target_leads", "target_bookings", "target_revenue_vnd")):
        raise InvalidRequest("Amounts and targets cannot be negative", code="invalid_amount")
    return changed


def create_campaign(session: Session, ctx: TenantContext, **fields) -> dict:
    permissions.require(session, ctx, "marketing.manage")
    row = MarketingCampaign(organization_id=ctx.organization_id, code=_next_code(session, MarketingCampaign, ctx.organization_id, "CD"),
                            created_by_user_id=ctx.user_id, status="draft", budget_vnd=0, platforms="")
    with session.no_autoflush:
        _set_plan(session, ctx, row, {"branch_id": ctx.branch_id, "owner_user_id": ctx.user_id, **fields})
    session.add(row)
    session.commit()
    return campaign(session, ctx, row.id)


def update_campaign(session: Session, ctx: TenantContext, campaign_id: str, **fields) -> dict:
    """An approved plan that changes waits for approval again."""
    permissions.require(session, ctx, "marketing.manage")
    row = _campaign(session, ctx, campaign_id)
    if row.status in ("done", "cancelled"):
        raise Conflict("This campaign is closed", code="campaign_closed")
    if _set_plan(session, ctx, row, fields) and row.status != "draft":
        row.status, row.decided_by_user_id, row.decided_at, row.decision_note = "draft", None, None, None
    session.commit()
    return campaign(session, ctx, campaign_id)


def submit_campaign(session: Session, ctx: TenantContext, campaign_id: str) -> dict:
    permissions.require(session, ctx, "marketing.manage")
    row = _campaign(session, ctx, campaign_id)
    if row.status != "draft":
        raise Conflict("Only a draft is sent for approval", code="campaign_status")
    missing = [k for k in ("objective", "audience", "message", "platforms", "owner_user_id") if not getattr(row, k)]
    if missing:
        raise InvalidRequest("The plan is not complete", code="campaign_incomplete", details={"missing": missing})
    row.status = "pending"
    _tell(session, ctx, "marketing.approve", row.branch_id, f"Kế hoạch truyền thông chờ duyệt: {row.name}", row.code,
          f"marketing/{row.id}?view=campaigns")
    session.commit()
    return campaign(session, ctx, campaign_id)


def decide_campaign(session: Session, ctx: TenantContext, campaign_id: str, *, approve: bool, note: str | None = None) -> dict:
    permissions.require(session, ctx, "marketing.approve")
    row = _campaign(session, ctx, campaign_id)
    if row.status != "pending":
        raise Conflict("This plan is not waiting for approval", code="campaign_status")
    note = (note or "").strip()[:500] or None
    if not approve and not note:
        raise InvalidRequest("Say what has to change", code="decision_note_required")
    row.status = "approved" if approve else "draft"
    row.decided_by_user_id, row.decided_at, row.decision_note = ctx.user_id, timeutil.now(), note
    notifications.send(session, ctx.organization_id, {row.owner_user_id, row.created_by_user_id}, "approval",
                       f"Kế hoạch {row.code} {'đã được duyệt' if approve else 'cần chỉnh sửa'}", note,
                       link=f"marketing/{row.id}?view=campaigns", skip=ctx.user_id)
    session.commit()
    return campaign(session, ctx, campaign_id)


def move_campaign(session: Session, ctx: TenantContext, campaign_id: str, status: str) -> dict:
    """approved -> running -> done; any open one -> cancelled."""
    permissions.require(session, ctx, "marketing.manage")
    row = _campaign(session, ctx, campaign_id)
    allowed = {"running": ("approved",), "done": ("running",), "cancelled": ("draft", "pending", "approved", "running")}
    if status not in allowed or row.status not in allowed[status]:
        raise Conflict("The campaign cannot move to this state", code="campaign_status")
    row.status = status
    session.commit()
    return campaign(session, ctx, campaign_id)


def _tell(session: Session, ctx: TenantContext, permission: str, branch_id: str | None, title: str, body: str | None, link: str) -> None:
    roles = tuple(r for r in ROLES if permission in permissions.allowed_for(session, ctx.organization_id, r))
    users = notifications.role_users(session, ctx.organization_id, roles, branch_id)
    if permission != "marketing.review":
        users |= notifications.role_users(session, ctx.organization_id, ("owner",))
    notifications.send(session, ctx.organization_id, users, "content" if permission == "marketing.review" else "approval", title, body,
                       link=link, skip=ctx.user_id)


def _campaign_results(session: Session, rows: list[MarketingCampaign]) -> dict[str, dict]:
    """Contents made, their reach and cost, visits and leads, and what the leads became (up to now)."""
    ids = [r.id for r in rows]
    out = {i: {"contents": 0, "approved": 0, "published": 0, "reach": 0, "impressions": 0, "interactions": 0, "video_views": 0,
               "visits": 0, "cost_vnd": 0, "leads": 0, "new_customers": 0, "bookings": 0, "converted": 0, "revenue_vnd": 0} for i in ids}
    if not ids:
        return out
    of_content = {}
    for content_id, campaign_id, status, approved_at in session.execute(select(
            ContentItem.id, ContentItem.campaign_id, ContentItem.status, ContentItem.approved_at).where(ContentItem.campaign_id.in_(ids))):
        of_content[content_id] = campaign_id
        out[campaign_id]["contents"] += 1
        out[campaign_id]["approved"] += approved_at is not None
        out[campaign_id]["published"] += status == "published"
    if of_content:
        for m in session.execute(select(ContentMetric).where(ContentMetric.content_id.in_(of_content))).scalars():
            row = out[of_content[m.content_id]]
            for key in ("reach", "impressions", "interactions", "video_views", "visits", "cost_vnd"):
                row[key] += getattr(m, key)
    for campaign_id, views in session.execute(select(LandingPage.campaign_id, func.sum(LandingVisit.views)).join(
            LandingVisit, LandingVisit.page_id == LandingPage.id).where(LandingPage.campaign_id.in_(ids)).group_by(LandingPage.campaign_id)):
        out[campaign_id]["visits"] += int(views or 0)
    # Customers of a campaign: the ones created with it, and known customers who sent its form.
    members: dict[str, set[str]] = defaultdict(set)
    first: dict[tuple[str, str], object] = {}
    for customer_id, campaign_id, at in session.execute(select(Customer.id, Customer.campaign_id, Customer.created_at).where(
            Customer.campaign_id.in_(ids), Customer.deleted_at.is_(None))):
        members[campaign_id].add(customer_id)
        first[campaign_id, customer_id] = at
        out[campaign_id]["new_customers"] += 1
    for customer_id, campaign_id, at in session.execute(select(LeadSubmission.customer_id, LeadSubmission.campaign_id,
                                                               LeadSubmission.created_at).where(LeadSubmission.campaign_id.in_(ids))):
        members[campaign_id].add(customer_id)
        key = (campaign_id, customer_id)
        first[key] = min(first.get(key, at), at)
    everyone = set().union(*members.values()) if members else set()
    bookings: dict[str, list] = defaultdict(list)
    work: dict[str, list] = defaultdict(list)
    if everyone:
        for b in session.execute(select(Booking.customer_id, Booking.created_at).where(
                Booking.customer_id.in_(everyone), Booking.status.notin_(("expired", "held", "cancelled")))):
            bookings[b.customer_id].append(b.created_at)
        branches = list(session.execute(select(Branch.id).where(Branch.organization_id == rows[0].organization_id)).scalars())
        for r in receivables._work_rows(session, branches):
            if r["customer_id"] in everyone:
                work[r["customer_id"]].append(r)
    for campaign_id, customers in members.items():
        row = out[campaign_id]
        row["leads"] = len(customers)
        for c in customers:
            since = first[campaign_id, c]
            row["bookings"] += any(at >= since for at in bookings[c])
            after = [w for w in work[c] if w["at"] >= since]
            row["converted"] += bool(after)
            row["revenue_vnd"] += sum(w["amount_vnd"] for w in after)
    return out


def _campaign_out(row: MarketingCampaign, names: dict, results: dict) -> dict:
    r = results[row.id]
    return {
        **{k: getattr(row, k) for k in ("id", "code", *PLAN_FIELDS, "status", "decision_note", "decided_at", "created_at")},
        "platforms": _split(row.platforms), "status_label": CAMPAIGN_LABELS[row.status], "owner_name": names.get(row.owner_user_id),
        "created_by": names.get(row.created_by_user_id), "decided_by": names.get(row.decided_by_user_id),
        "results": {**r, "conversion_rate_pct": dashboard.pct(r["converted"], r["leads"]),
                    "cost_per_lead_vnd": round(r["cost_vnd"] / r["leads"]) if r["leads"] else None,
                    "budget_used_pct": dashboard.pct(r["cost_vnd"], row.budget_vnd),
                    "leads_pct": dashboard.pct(r["leads"], row.target_leads or 0),
                    "bookings_pct": dashboard.pct(r["bookings"], row.target_bookings or 0),
                    "revenue_pct": dashboard.pct(r["revenue_vnd"], row.target_revenue_vnd or 0)},
    }


def campaigns(session: Session, ctx: TenantContext) -> list[dict]:
    _can_view(session, ctx)
    query = select(MarketingCampaign).where(MarketingCampaign.organization_id == ctx.organization_id)
    if ctx.branch_id:
        query = query.where((MarketingCampaign.branch_id == ctx.branch_id) | MarketingCampaign.branch_id.is_(None))
    rows = list(session.execute(query.order_by(MarketingCampaign.start_day.desc(), MarketingCampaign.code.desc())).scalars())
    names = _names(session, {u for r in rows for u in (r.owner_user_id, r.created_by_user_id, r.decided_by_user_id)})
    results = _campaign_results(session, rows)
    return [_campaign_out(r, names, results) for r in rows]


def campaign(session: Session, ctx: TenantContext, campaign_id: str) -> dict:
    _can_view(session, ctx)
    row = _campaign(session, ctx, campaign_id)
    names = _names(session, (row.owner_user_id, row.created_by_user_id, row.decided_by_user_id))
    contents = list(session.execute(select(ContentItem).where(ContentItem.campaign_id == row.id)
                                    .order_by(ContentItem.publish_on, ContentItem.code)).scalars())
    return {**_campaign_out(row, names, _campaign_results(session, [row])), "contents": _contents_out(session, contents)}


# --------------------------------------------------------------------------- content


def _content(session: Session, ctx: TenantContext, content_id: str) -> ContentItem:
    row = session.get(ContentItem, content_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Content not found", code="content_not_found")
    if row.branch_id:
        ctx.check_branch(row.branch_id)
    return row


def _event(session: Session, ctx: TenantContext, row: ContentItem, action: str, note: str | None = None, snapshot: dict | None = None) -> None:
    session.add(ContentEvent(content_id=row.id, user_id=ctx.user_id, action=action, note=(note or None) and note[:1000],
                             snapshot=json.dumps(snapshot, ensure_ascii=False, default=str) if snapshot else None))


def _check_content(session: Session, ctx: TenantContext, key: str, value):
    if key == "platforms":
        return _platforms(value)
    if key in ("is_medical", "shows_patient", "reusable"):
        return bool(value)
    if isinstance(value, str):
        value = value.strip() or None
    if key == "kind" and value not in CONTENT_KINDS:
        raise InvalidRequest("Unknown kind of content", code="content_kind")
    if key == "campaign_id" and value:
        _campaign(session, ctx, value)
    if key == "branch_id" and value:
        load_branch(session, ctx, value)
    if key == "owner_user_id":
        _member(session, ctx, value)
    return value


def create_content(session: Session, ctx: TenantContext, *, steps: list[dict] | None = None, **fields) -> dict:
    permissions.require(session, ctx, "marketing.manage")
    row = ContentItem(organization_id=ctx.organization_id, code=_next_code(session, ContentItem, ctx.organization_id, "ND"),
                      created_by_user_id=ctx.user_id, status="idea", version=1, title="", kind="article", platforms="")
    with session.no_autoflush:
        for key, value in {"branch_id": ctx.branch_id, "owner_user_id": ctx.user_id, **fields}.items():
            setattr(row, key, _check_content(session, ctx, key, value))
    if not row.title:
        raise InvalidRequest("The content needs a title", code="content_title")
    session.add(row)
    session.flush()
    for step in CONTENT_STEPS:
        session.add(ContentStep(content_id=row.id, step=step))
    session.flush()
    for raw in steps or []:
        _set_step(session, ctx, row, **raw)
    _event(session, ctx, row, "created")
    if row.owner_user_id != ctx.user_id:
        notifications.send(session, ctx.organization_id, {row.owner_user_id}, "content", f"Nội dung giao cho bạn: {row.title}",
                           f"{row.code}" + (f" · hạn {row.due_on:%d/%m/%Y}" if row.due_on else ""), link=f"marketing/{row.id}?view=contents")
    session.commit()
    return content(session, ctx, row.id)


def update_content(session: Session, ctx: TenantContext, content_id: str, **fields) -> dict:
    """What was reviewed or approved must be what is published: changing it sends the content back to be edited."""
    permissions.require(session, ctx, "marketing.manage")
    row = _content(session, ctx, content_id)
    before, changed = {}, []
    for key, value in fields.items():
        if key not in CONTENT_FIELDS:
            raise InvalidRequest(f"Unknown field {key}", code="unknown_field")
        value = _check_content(session, ctx, key, value)
        if getattr(row, key) != value:
            before[key] = getattr(row, key)
            changed.append(key)
            setattr(row, key, value)
    if not row.title:
        raise InvalidRequest("The content needs a title", code="content_title")
    if not changed:
        return content(session, ctx, content_id)
    checked = [k for k in changed if k in CHECKED_FIELDS]
    note = None
    if checked:
        row.version += 1
        if row.status in ("review", "approval", "approved", "published"):
            note = "Sửa sau khi gửi duyệt: phải duyệt lại"
            row.status = "revise"
            row.reviewed_by_user_id = row.reviewed_at = row.approved_by_user_id = row.approved_at = None
    row.updated_at = timeutil.now()
    _event(session, ctx, row, "edited", note, before)
    session.commit()
    return content(session, ctx, content_id)


def move_content(session: Session, ctx: TenantContext, content_id: str, action: str, *, note: str | None = None,
                 url: str | None = None) -> dict:
    """start, submit, pass_review, approve, send_back, publish."""
    row = _content(session, ctx, content_id)
    note = (note or "").strip() or None
    now = timeutil.now()
    if action == "start":
        permissions.require(session, ctx, "marketing.manage")
        _expect(row, "idea", "revise")
        row.status = "in_progress"
    elif action == "submit":
        permissions.require(session, ctx, "marketing.manage")
        _expect(row, "idea", "in_progress", "revise")
        missing = []
        if not (row.body or row.script or row.files):
            missing.append("body")
        if not row.platforms:
            missing.append("platforms")
        if row.shows_patient and not row.patient_consent_ref:
            missing.append("patient_consent_ref")
        if (row.kind in VISUAL_KINDS or row.ai_tools) and not row.licence_note:
            missing.append("licence_note")
        if missing:
            raise InvalidRequest("The content is not complete", code="content_incomplete", details={"missing": missing})
        row.status = "review" if row.is_medical else "approval"
        _tell(session, ctx, "marketing.review" if row.is_medical else "marketing.approve", row.branch_id,
              f"{'Kiểm duyệt chuyên môn' if row.is_medical else 'Duyệt nội dung'}: {row.title}", row.code,
              f"marketing/{row.id}?view=contents")
    elif action == "pass_review":
        permissions.require(session, ctx, "marketing.review")
        _expect(row, "review")
        row.status, row.reviewed_by_user_id, row.reviewed_at = "approval", ctx.user_id, now
        _tell(session, ctx, "marketing.approve", row.branch_id, f"Duyệt nội dung: {row.title}", f"{row.code} · đã kiểm duyệt chuyên môn",
              f"marketing/{row.id}?view=contents")
    elif action == "approve":
        permissions.require(session, ctx, "marketing.approve")
        _expect(row, "approval")
        if row.is_medical and row.reviewed_at is None:
            raise Conflict("A doctor has to check medical content first", code="content_needs_review")
        row.status, row.approved_by_user_id, row.approved_at = "approved", ctx.user_id, now
    elif action == "send_back":
        permissions.require(session, ctx, "marketing.review" if row.status == "review" else "marketing.approve")
        _expect(row, "review", "approval", "approved")
        if not note:
            raise InvalidRequest("Say what has to change", code="decision_note_required")
        row.status = "revise"
        row.reviewed_by_user_id = row.reviewed_at = row.approved_by_user_id = row.approved_at = None
    elif action == "publish":
        permissions.require(session, ctx, "marketing.manage")
        if row.status != "approved":
            raise Conflict("Only approved content is published", code="content_not_approved")
        if row.campaign_id and _campaign(session, ctx, row.campaign_id).status not in ("approved", "running"):
            raise Conflict("The plan of this campaign is not approved", code="campaign_not_approved")
        url = (url or "").strip()
        if url and not url.startswith(("https://", "http://")):
            raise InvalidRequest("The link starts with https://", code="invalid_url")
        if not url and set(_split(row.platforms)) - {"print"}:
            raise InvalidRequest("Paste the link of the post", code="content_url_required")
        row.status, row.published_at, row.published_url = "published", now, url or None
    else:
        raise InvalidRequest("Unknown action", code="content_action")
    row.updated_at = now
    for step in {"submit": ("writing",), "pass_review": ("review",), "approve": ("approval",), "publish": ("publish",)}.get(action, ()):
        _finish_step(session, ctx, row, step)
    _event(session, ctx, row, action, note)
    if action in ("pass_review", "approve", "send_back"):
        text = {"pass_review": "đã qua kiểm duyệt chuyên môn", "approve": "đã được duyệt, có thể đăng", "send_back": "cần chỉnh sửa"}[action]
        notifications.send(session, ctx.organization_id, {row.owner_user_id, row.created_by_user_id}, "content",
                           f"{row.title}: {text}", note, link=f"marketing/{row.id}?view=contents", skip=ctx.user_id)
    session.commit()
    return content(session, ctx, content_id)


def _expect(row: ContentItem, *statuses: str) -> None:
    if row.status not in statuses:
        raise Conflict("The content is in another state now", code="content_status", details={"status": STATUS_LABELS[row.status]})


def _step(session: Session, row: ContentItem, step: str) -> ContentStep:
    found = session.execute(select(ContentStep).where(ContentStep.content_id == row.id, ContentStep.step == step)).scalar_one_or_none()
    if found is None:
        raise InvalidRequest("Unknown step", code="content_step")
    return found


def _finish_step(session: Session, ctx: TenantContext, row: ContentItem, step: str) -> None:
    found = _step(session, row, step)
    found.done_at, found.done_by_user_id = timeutil.now(), ctx.user_id


def _set_step(session: Session, ctx: TenantContext, row: ContentItem, *, step: str, owner_user_id: str | None = None,
              due_on: date | None = None, output: str | None = None, done: bool | None = None) -> None:
    found = _step(session, row, step)
    _member(session, ctx, owner_user_id)
    found.owner_user_id, found.due_on = owner_user_id, due_on
    found.output = (output or "").strip()[:1000] or None
    if done is not None and bool(found.done_at) != done:
        if step in ("review", "approval", "publish"):
            raise Conflict("This step closes when the content is reviewed, approved or published", code="content_step_auto")
        if done and not found.output:
            raise InvalidRequest("Write what came out of this step", code="content_step_output")
        found.done_at, found.done_by_user_id = (timeutil.now(), ctx.user_id) if done else (None, None)


def set_step(session: Session, ctx: TenantContext, content_id: str, **fields) -> dict:
    permissions.require(session, ctx, "marketing.manage")
    row = _content(session, ctx, content_id)
    _set_step(session, ctx, row, **fields)
    session.commit()
    return content(session, ctx, content_id)


def add_metrics(session: Session, ctx: TenantContext, content_id: str, *, platform: str, day: date, **figures) -> dict:
    """The platform's own statistics for one day, typed in; saving the same day again corrects it."""
    permissions.require(session, ctx, "marketing.manage")
    row = _content(session, ctx, content_id)
    if row.published_at is None:
        raise Conflict("Results are entered once it is published", code="content_not_published")
    if platform not in _split(row.platforms):
        raise InvalidRequest("This content is not on that platform", code="unknown_platform")
    if day > _today() or day < row.published_at.astimezone(timeutil.zone(TZ)).date():
        raise InvalidRequest("Pick a day since it was published", code="metric_day")
    if any(v is not None and v < 0 for v in figures.values()):
        raise InvalidRequest("Figures cannot be negative", code="invalid_amount")
    found = session.execute(select(ContentMetric).where(ContentMetric.content_id == row.id, ContentMetric.platform == platform,
                                                        ContentMetric.day == day)).scalar_one_or_none()
    if found is None:
        found = ContentMetric(content_id=row.id, platform=platform, day=day)
        session.add(found)
    for key, value in figures.items():
        setattr(found, key, value or 0)
    found.entered_by_user_id, found.entered_at = ctx.user_id, timeutil.now()
    session.commit()
    return content(session, ctx, content_id)


def _contents_out(session: Session, rows: list[ContentItem]) -> list[dict]:
    names = _names(session, {u for r in rows for u in (r.owner_user_id, r.reviewed_by_user_id, r.approved_by_user_id, r.created_by_user_id)})
    plans = dict(session.execute(select(MarketingCampaign.id, MarketingCampaign.name).where(
        MarketingCampaign.id.in_({r.campaign_id for r in rows if r.campaign_id}))).all()) if rows else {}
    sums = {r[0]: r[1:] for r in session.execute(select(
        ContentMetric.content_id, func.sum(ContentMetric.reach), func.sum(ContentMetric.impressions), func.sum(ContentMetric.interactions),
        func.sum(ContentMetric.video_views), func.sum(ContentMetric.visits), func.sum(ContentMetric.cost_vnd)).where(
        ContentMetric.content_id.in_([r.id for r in rows])).group_by(ContentMetric.content_id))} if rows else {}
    today = _today()
    return [{
        **{k: getattr(r, k) for k in ("id", "code", *CONTENT_FIELDS, "status", "version", "reviewed_at", "approved_at", "published_at",
                                      "published_url", "created_at", "updated_at")},
        "platforms": _split(r.platforms), "status_label": STATUS_LABELS[r.status], "campaign_name": plans.get(r.campaign_id),
        "owner_name": names.get(r.owner_user_id), "reviewed_by": names.get(r.reviewed_by_user_id),
        "approved_by": names.get(r.approved_by_user_id), "created_by": names.get(r.created_by_user_id),
        "late": r.status != "published" and bool((r.due_on and r.due_on < today and r.status != "approved")
                                                 or (r.publish_on and r.publish_on < today)),
        "totals": dict(zip(("reach", "impressions", "interactions", "video_views", "visits", "cost_vnd"),
                           (int(v or 0) for v in sums.get(r.id, (0,) * 6)), strict=True)),
    } for r in rows]


def contents(session: Session, ctx: TenantContext, *, status: str | None = None, campaign_id: str | None = None, kind: str | None = None,
             platform: str | None = None, reusable: bool = False, q: str | None = None, start: date | None = None,
             end: date | None = None) -> dict:
    """The content store: filters by state, campaign, kind, platform, reusable, words, and planned day (the calendar)."""
    _can_view(session, ctx)
    query = select(ContentItem).where(ContentItem.organization_id == ctx.organization_id)
    if ctx.branch_id:
        query = query.where((ContentItem.branch_id == ctx.branch_id) | ContentItem.branch_id.is_(None))
    every = list(session.execute(query.order_by(ContentItem.created_at.desc())).scalars())
    counts = {s: sum(r.status == s for r in every) for s in CONTENT_STATUSES}
    from spa.services.textsearch import fold  # noqa: PLC0415

    needle = fold(q or "").strip()

    def keep(r: ContentItem) -> bool:
        day = r.published_at.astimezone(timeutil.zone(TZ)).date() if r.published_at else r.publish_on
        return ((not status or r.status == status) and (not campaign_id or r.campaign_id == campaign_id) and (not kind or r.kind == kind)
                and (not platform or platform in _split(r.platforms)) and (not reusable or r.reusable)
                and (not needle or needle in fold(f"{r.code} {r.title} {r.idea or ''} {r.body or ''}"))
                and (not (start or end) or (day is not None and (not start or day >= start) and (not end or day <= end))))

    return {"counts": counts, "items": _contents_out(session, [r for r in every if keep(r)][:300])}


def content(session: Session, ctx: TenantContext, content_id: str) -> dict:
    _can_view(session, ctx)
    row = _content(session, ctx, content_id)
    steps = list(session.execute(select(ContentStep).where(ContentStep.content_id == row.id)).scalars())
    events = list(session.execute(select(ContentEvent).where(ContentEvent.content_id == row.id)
                                  .order_by(ContentEvent.created_at.desc())).scalars())
    metrics = list(session.execute(select(ContentMetric).where(ContentMetric.content_id == row.id)
                                   .order_by(ContentMetric.day.desc(), ContentMetric.platform)).scalars())
    names = _names(session, {s.owner_user_id for s in steps} | {s.done_by_user_id for s in steps} | {e.user_id for e in events}
                   | {m.entered_by_user_id for m in metrics})
    order = {s: i for i, s in enumerate(CONTENT_STEPS)}
    return {
        **_contents_out(session, [row])[0],
        "steps": [{"step": s.step, "label": STEP_LABELS[s.step], "owner_user_id": s.owner_user_id, "owner_name": names.get(s.owner_user_id),
                   "due_on": s.due_on, "output": s.output, "done_at": s.done_at, "done_by": names.get(s.done_by_user_id)}
                  for s in sorted(steps, key=lambda s: order[s.step])],
        "events": [{"id": e.id, "at": e.created_at, "user": names.get(e.user_id), "action": e.action, "note": e.note,
                    "before": json.loads(e.snapshot) if e.snapshot else None} for e in events],
        "metrics": [{k: getattr(m, k) for k in ("platform", "day", "reach", "impressions", "interactions", "video_views", "visits",
                                                "cost_vnd")} | {"entered_by": names.get(m.entered_by_user_id)} for m in metrics],
        "can": {k: permissions.has(session, ctx, f"marketing.{k}") for k in ("manage", "approve", "review")},
    }


# --------------------------------------------------------------------------- comments on the fanpage


def receive_comment(session: Session, account: ChannelAccount, value: dict) -> PageComment | None:
    """One change of Meta's page feed. Only comments are kept; the page's own answer closes the comment it answers."""
    if value.get("item") != "comment" or not value.get("comment_id"):
        return None
    external_id, verb = str(value["comment_id"])[:128], value.get("verb")
    found = session.execute(select(PageComment).where(PageComment.channel_account_id == account.id,
                                                      PageComment.external_id == external_id)).scalar_one_or_none()
    sender = value.get("from") or {}
    now = timeutil.now()
    if str(sender.get("id", "")) == str(account.external_id):
        parent = session.execute(select(PageComment).where(
            PageComment.channel_account_id == account.id, PageComment.external_id == str(value.get("parent_id", "")),
            PageComment.status == "new")).scalar_one_or_none()
        if verb == "add" and parent is not None:
            parent.status, parent.handled_at, parent.note = "replied", now, "Trang đã trả lời trên Facebook"
            session.commit()
        return parent
    text = (value.get("message") or "").strip()[:4000]
    if verb == "remove":
        if found is not None:
            found.text = "(khách đã xóa bình luận)"
            if found.status == "new":
                found.status, found.handled_at = "ignored", now
            session.commit()
        return found
    if found is not None:
        found.text = text or found.text
        session.commit()
        return found
    row = PageComment(organization_id=account.organization_id, branch_id=account.branch_id, channel_account_id=account.id,
                      external_id=external_id, post_id=str(value.get("post_id") or "")[:128] or None,
                      author_name=str(sender.get("name") or "")[:200] or None, text=text or "(bình luận không có chữ)", status="new")
    session.add(row)
    session.flush()
    notifications.send(session, account.organization_id,
                       notifications.role_users(session, account.organization_id, ("receptionist", "telesale", "marketing"), account.branch_id),
                       "comment", f"Bình luận mới trên {account.display_name}", f"{row.author_name or 'Khách'}: {row.text[:200]}",
                       link="marketing?view=comments")
    session.commit()
    return row


def _comment_viewer(session: Session, ctx: TenantContext) -> None:
    if not ctx.has_role(*COMMENT_ROLES) and not permissions.has(session, ctx, "marketing.manage"):
        raise Forbidden("Your role cannot answer comments", code="permission_denied")


def comments(session: Session, ctx: TenantContext, *, status: str | None = None) -> dict:
    _comment_viewer(session, ctx)
    query = select(PageComment).where(PageComment.organization_id == ctx.organization_id)
    if ctx.branch_id:
        query = query.where(PageComment.branch_id == ctx.branch_id)
    if customer_records.own_only(session, ctx) and not permissions.has(session, ctx, "marketing.manage"):
        query = query.where(or_(PageComment.assigned_user_id.is_(None), PageComment.assigned_user_id == ctx.user_id))
    counts = dict(session.execute(query.with_only_columns(PageComment.status, func.count()).group_by(PageComment.status)).all())
    if status:
        query = query.where(PageComment.status == status)
    rows = list(session.execute(query.order_by(PageComment.created_at.desc()).limit(200)).scalars())
    names = _names(session, {r.assigned_user_id for r in rows} | {r.handled_by_user_id for r in rows})
    customers = dict(session.execute(select(Customer.id, Customer.full_name).where(
        Customer.id.in_(customer_records.visible_ids(session, ctx, {r.customer_id for r in rows})))).all()) if rows else {}
    pages = dict(session.execute(select(ChannelAccount.id, ChannelAccount.display_name).where(
        ChannelAccount.organization_id == ctx.organization_id)).all())
    return {"counts": {s: counts.get(s, 0) for s in ("new", "replied", "ignored")}, "comments": [{
        "id": r.id, "page": pages.get(r.channel_account_id), "author_name": r.author_name, "text": r.text, "status": r.status,
        "created_at": r.created_at, "assigned_user_id": r.assigned_user_id, "assigned_name": names.get(r.assigned_user_id),
        "customer_id": r.customer_id if r.customer_id in customers else None, "customer_name": customers.get(r.customer_id),
        "note": r.note, "handled_at": r.handled_at,
        "handled_by": names.get(r.handled_by_user_id),
        "url": f"https://www.facebook.com/{r.external_id}" if r.external_id.replace("_", "").isdigit() else None} for r in rows]}


def update_comment(session: Session, ctx: TenantContext, comment_id: str, *, status: str | None = None, assigned_user_id: str | None = None,
                   customer_id: str | None = None, note: str | None = None) -> dict:
    """Hand it to someone, link the customer it became, or close it: answered on Facebook, or no answer needed."""
    _comment_viewer(session, ctx)
    row = session.get(PageComment, comment_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Comment not found", code="comment_not_found")
    ctx.check_branch(row.branch_id)
    if assigned_user_id:
        _member(session, ctx, assigned_user_id)
        row.assigned_user_id = assigned_user_id
        notifications.send(session, ctx.organization_id, {assigned_user_id}, "comment", "Bình luận chuyển cho bạn",
                           f"{row.author_name or 'Khách'}: {row.text[:200]}", link="marketing?view=comments", skip=ctx.user_id)
    if customer_id:
        from spa.services.customers import get_visible_customer  # noqa: PLC0415

        row.customer_id = get_visible_customer(session, ctx, customer_id).id
    if note is not None:
        row.note = note.strip()[:500] or None
    if status:
        if status not in ("new", "replied", "ignored"):
            raise InvalidRequest("Unknown status", code="comment_status")
        if status == "ignored" and not row.note:
            raise InvalidRequest("Say why no answer is needed", code="comment_note_required")
        row.status = status
        row.handled_at, row.handled_by_user_id = (None, None) if status == "new" else (timeutil.now(), ctx.user_id)
    session.commit()
    return comments(session, ctx)
