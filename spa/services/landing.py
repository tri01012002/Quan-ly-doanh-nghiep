"""Public pages of a brand (contract 6.2): introduction, services, team, address, legal and privacy text, and a form whose
answers become customers in the CRM with their source and campaign. Written and previewed by marketing; only someone who
approves content can put a page online. Visits are counted without cookies or visitor data."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import false, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (
    Branch,
    CareSetting,
    Company,
    Customer,
    Employee,
    LandingPage,
    LandingVisit,
    LeadSubmission,
    MarketingCampaign,
    Organization,
    Service,
)
from spa.services import companies, customers, hours, notifications, permissions, workplaces
from spa.tenancy import TenantContext, load_branch

THEMES = ("dental", "aesthetic", "therapy")
SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,78}[a-z0-9])$")
RESERVED = {"assets"}
TEXT_LIMITS = {"title": 200, "brand": 200, "intro": 1000, "body": 20000, "legal_text": 5000, "privacy_text": 5000,
               "button_label": 60, "thank_you": 500}
DEPARTMENTS_SHOWN = {"doctor": "Bác sĩ", "technician": "Kỹ thuật viên"}


def _page(session: Session, ctx: TenantContext, page_id: str) -> LandingPage:
    row = session.get(LandingPage, page_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Page not found", code="landing_not_found")
    if row.branch_id:
        ctx.check_branch(row.branch_id)
    return row


def _out(row: LandingPage, stats: dict) -> dict:
    return {**{k: getattr(row, k) for k in ("id", "slug", *TEXT_LIMITS, "theme", "branch_id", "company_id", "campaign_id", "show_prices",
                                            "show_team", "is_published", "created_at")},
            "service_ids": json.loads(row.service_ids), "path": f"/l/{row.slug}", **stats}


def _stats(session: Session, rows: list[LandingPage], days: int = 30) -> dict[str, dict]:
    since = timeutil.local_today("Asia/Ho_Chi_Minh") - timedelta(days=days - 1)
    out = {r.id: {"views": 0, "leads": 0, "sources": []} for r in rows}
    if rows:
        for page_id, source, views, leads in session.execute(select(
                LandingVisit.page_id, LandingVisit.source, func.sum(LandingVisit.views), func.sum(LandingVisit.leads)).where(
                LandingVisit.page_id.in_(out), LandingVisit.day >= since).group_by(LandingVisit.page_id, LandingVisit.source)):
            out[page_id]["views"] += int(views or 0)
            out[page_id]["leads"] += int(leads or 0)
            out[page_id]["sources"].append({"source": source or "Truy cập trực tiếp", "views": int(views or 0), "leads": int(leads or 0)})
    for stats in out.values():
        stats["sources"].sort(key=lambda s: -s["views"])
    return out


def list_pages(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "landing.edit")
    query = select(LandingPage).where(LandingPage.organization_id == ctx.organization_id)
    query = query.where(ctx.only_or_shared(LandingPage.branch_id))
    rows = list(session.execute(query.order_by(LandingPage.created_at.desc())).scalars())
    stats = _stats(session, rows)
    return {"pages": [_out(r, stats[r.id]) for r in rows], "can_publish": permissions.has(session, ctx, "landing.publish"), "days": 30}


def save_page(session: Session, ctx: TenantContext, page_id: str | None, **fields) -> dict:
    """Changing what a published page says takes it offline until it is approved again."""
    ctx = permissions.require(session, ctx, "landing.edit")
    if page_id is None:
        row = LandingPage(organization_id=ctx.organization_id, created_by_user_id=ctx.user_id, slug="", title="", privacy_text="",
                          theme="aesthetic", service_ids="[]", is_published=False, button_label="Đăng ký tư vấn",
                          thank_you="Cảm ơn anh/chị. Nhân viên sẽ gọi lại trong giờ làm việc.")
        fields = {"branch_id": ctx.branch_id, **fields}
    else:
        row = _page(session, ctx, page_id)
    changed = False
    with session.no_autoflush:
        for key, value in fields.items():
            if key in TEXT_LIMITS:
                value = (value or "").strip() or None
                if value and len(value) > TEXT_LIMITS[key]:
                    raise InvalidRequest(f"{key} is too long", code="landing_field")
                if value is None and key in ("button_label", "thank_you"):
                    continue
            elif key == "slug":
                value = (value or "").strip().lower()
                if not SLUG.match(value) or value in RESERVED:
                    raise InvalidRequest("The address uses a-z, 0-9 and dashes", code="landing_slug")
            elif key == "theme" and value not in THEMES:
                raise InvalidRequest("Unknown colours", code="landing_theme")
            elif key == "branch_id" and value:
                load_branch(session, ctx, value)
            elif key == "company_id" and value:
                companies.get(session, ctx, value)
            elif key == "campaign_id" and value:
                campaign = session.get(MarketingCampaign, value)
                if campaign is None or campaign.organization_id != ctx.organization_id:
                    raise NotFound("Campaign not found", code="campaign_not_found")
            elif key == "service_ids":
                known = set(session.execute(select(Service.id).where(Service.organization_id == ctx.organization_id,
                                                                     Service.id.in_(value or [""]))).scalars())
                if set(value or []) - known:
                    raise NotFound("Service not found")
                value = json.dumps(list(dict.fromkeys(value or [])))
            if getattr(row, key) != value:
                changed = changed or key != "campaign_id"
                setattr(row, key, value)
    if not row.title or not row.slug:
        raise InvalidRequest("A page needs a title and an address", code="landing_title")
    if not row.privacy_text:
        raise InvalidRequest("Write how the visitor's data is used", code="landing_privacy")
    if changed and row.is_published and not permissions.has(session, ctx, "landing.publish"):
        row.is_published = False
        _ask_approval(session, ctx, row)
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("This address is used by another page", code="landing_slug_taken") from exc
    return _out(row, _stats(session, [row])[row.id])


def _ask_approval(session: Session, ctx: TenantContext, row: LandingPage) -> None:
    from spa.services.marketing import _tell  # noqa: PLC0415

    _tell(session, ctx, "landing.publish", row.branch_id, f"Trang đăng ký chờ duyệt: {row.title}", f"/l/{row.slug}",
          "marketing?view=pages")


def publish(session: Session, ctx: TenantContext, page_id: str, on: bool) -> dict:
    """Taking a page offline is always allowed for marketing; putting it online needs the approver."""
    ctx = permissions.require(session, ctx, "landing.publish" if on else "landing.edit")
    row = _page(session, ctx, page_id)
    if on and not (row.branch_id or row.company_id):
        raise InvalidRequest("Pick the branch or the company the page is for", code="landing_owner")
    row.is_published = on
    session.commit()
    return _out(row, _stats(session, [row])[row.id])


def request_approval(session: Session, ctx: TenantContext, page_id: str) -> dict:
    ctx = permissions.require(session, ctx, "landing.edit")
    row = _page(session, ctx, page_id)
    if row.is_published:
        raise Conflict("The page is already online", code="landing_published")
    _ask_approval(session, ctx, row)
    session.commit()
    return _out(row, _stats(session, [row])[row.id])


def submissions(session: Session, ctx: TenantContext, page_id: str) -> list[dict]:
    """The forms sent from a page, newest first; phone numbers only for who may see them."""
    ctx = permissions.require(session, ctx, "landing.edit")
    row = _page(session, ctx, page_id)
    contact = permissions.has(session, ctx, "customers.contact")
    rows = session.execute(select(LeadSubmission, Customer).join(Customer, Customer.id == LeadSubmission.customer_id).where(
        LeadSubmission.page_id == row.id).order_by(LeadSubmission.created_at.desc()).limit(300)).all()
    names, seen = customers.names(session, ctx, [c.id for _, c in rows]), customers.visible_ids(session, ctx, [c.id for _, c in rows])
    return [{"id": s.id, "at": s.created_at, "customer_id": c.id if c.id in seen else None, "customer_name": names[c.id],
             "phone": c.phone if contact and c.id in seen else customers.mask_phone(c.phone), "is_new_customer": s.is_new_customer, "message": s.message,
             "utm_source": s.utm_source, "utm_medium": s.utm_medium, "utm_campaign": s.utm_campaign, "lead_status": c.lead_status}
            for s, c in rows]


# --------------------------------------------------------------------------- the public side


def _public_page(session: Session, slug: str) -> LandingPage:
    row = session.execute(select(LandingPage).where(LandingPage.slug == slug.lower()[:80])).scalar_one_or_none()
    organization = session.get(Organization, row.organization_id) if row else None
    if row is None or not row.is_published or organization is None or organization.status != "active":
        raise NotFound("Page not found", code="landing_not_found")
    return row


def view_data(session: Session, row: LandingPage) -> dict:
    """What a visitor sees; also the preview for staff."""
    branch = session.get(Branch, row.branch_id) if row.branch_id else None
    company = session.get(Company, row.company_id or (branch.company_id if branch else None) or "")
    places = [branch] if branch else list(session.execute(select(Branch).where(
        Branch.organization_id == row.organization_id, Branch.is_active.is_(True), Branch.company_id == row.company_id)
        .order_by(Branch.name)).scalars())
    ids = json.loads(row.service_ids)
    found = {s.id: s for s in session.execute(select(Service).where(Service.id.in_(ids or [""]), Service.is_active.is_(True))).scalars()}
    team = []
    if row.show_team:
        team = [{"name": e.full_name, "role": DEPARTMENTS_SHOWN[e.department]} for e in session.execute(select(Employee).where(
            Employee.organization_id == row.organization_id, Employee.is_active.is_(True),
            or_(false(), *(workplaces.works_at(b.id) for b in places)), Employee.department.in_(DEPARTMENTS_SHOWN))
            .order_by(Employee.department, Employee.full_name)).scalars()]
    organization = session.get(Organization, row.organization_id)
    return {
        "slug": row.slug, "title": row.title, "brand": row.brand or (company.brand if company else None) or organization.name,
        "theme": row.theme, "intro": row.intro, "body": row.body,
        "services": [{"id": s.id, "name": s.name, "description": s.description, "minutes": s.duration_minutes,
                      "price_vnd": s.price_vnd if row.show_prices and not s.price_varies else None} for s in (found[i] for i in ids if i in found)],
        "team": team,
        "places": [{"name": b.name, "address": b.address, "phone": b.phone, "email": b.email, "hours": hours.describe(b)} for b in places],
        "company": {"name": company.name, "tax_code": company.tax_code, "address": company.address, "phone": company.phone,
                    "email": company.email} if company else None,
        "legal_text": row.legal_text, "privacy_text": row.privacy_text, "button_label": row.button_label,
    }


def preview(session: Session, ctx: TenantContext, page_id: str) -> dict:
    ctx = permissions.require(session, ctx, "landing.edit")
    return view_data(session, _page(session, ctx, page_id))


def _count(session: Session, row: LandingPage, source: str | None, *, views: int = 0, leads: int = 0) -> None:
    day, source = timeutil.local_today("Asia/Ho_Chi_Minh"), re.sub(r"[^\w .-]", "", source or "")[:64]
    query = select(LandingVisit).where(LandingVisit.page_id == row.id, LandingVisit.day == day, LandingVisit.source == source)
    found = session.execute(query).scalar_one_or_none()
    if found is None:
        try:
            with session.begin_nested():
                session.add(LandingVisit(page_id=row.id, day=day, source=source, views=0, leads=0))
        except IntegrityError:
            pass  # another visitor of the same minute made the row
        found = session.execute(query).scalar_one()
    found.views = LandingVisit.views + views
    found.leads = LandingVisit.leads + leads


def public_view(session: Session, slug: str, source: str | None = None) -> dict:
    row = _public_page(session, slug)
    data = view_data(session, row)
    _count(session, row, source, views=1)
    session.commit()
    return data


def lead_givers(session: Session, organization_id: str, branch_id: str | None) -> set[str]:
    """Whoever may give a new customer to a colleague: told about leads nobody has yet. The owner is not."""
    owners = notifications.role_users(session, organization_id, ("owner",))
    return permissions.users_with(session, organization_id, "customers.assign", branch_id) - owners


def submit(session: Session, slug: str, *, full_name: str, phone: str, message: str | None = None, service_id: str | None = None,
           agree_privacy: bool, marketing_consent: bool = False, utm_source: str | None = None, utm_medium: str | None = None,
           utm_campaign: str | None = None) -> dict:
    """A visitor's form. A known phone number adds to that customer's history and changes nothing on their record, so the
    form cannot be used to rename someone; the answer to the visitor is the same either way."""
    row = _public_page(session, slug)
    if not agree_privacy:
        raise InvalidRequest("Agree to how your data is used first", code="privacy_required")
    name = " ".join((full_name or "").split())[:200]
    if not name:
        raise InvalidRequest("Name is required", code="name_required")
    ctx = TenantContext(user_id="system", organization_id=row.organization_id, role="manager")
    phone = customers.normalize_phone(phone)
    service = session.get(Service, service_id) if service_id and service_id in json.loads(row.service_ids) else None
    message = (message or "").strip()[:2000] or None
    customer = customers.find_by_phone(session, ctx, phone)
    is_new = customer is None
    if is_new:
        customer = customers.create_customer(
            session, ctx, full_name=name, phone=phone, source="website", branch_id=row.branch_id,
            interest=service.name[:200] if service else None, marketing_consent=marketing_consent)
        customer.campaign_id = row.campaign_id
    session.add(LeadSubmission(
        organization_id=row.organization_id, page_id=row.id, campaign_id=row.campaign_id, customer_id=customer.id,
        is_new_customer=is_new, message=message, utm_source=_utm(utm_source), utm_medium=_utm(utm_medium),
        utm_campaign=_utm(utm_campaign), consent_text=row.privacy_text))
    wanted = " · ".join(x for x in (service.name if service else None, message) if x)
    customers.add_activity(session, ctx, customer, "note", f"Gửi form «{row.title}»" + (f": {wanted}" if wanted else "")
                           + ("" if is_new else f" (tên điền trên form: {name})"))
    if customer.lead_status == "declined":
        customers.move_lead_status(session, ctx, customer, "new", only_from=("declined",), why="khách gửi form đăng ký lại")
    _count(session, row, utm_source, leads=1)
    care = session.get(CareSetting, row.organization_id)
    if not (is_new and care and care.auto_assign):
        # The assignment rules give a new lead to someone within a minute; without them, tell the people who call leads.
        # Nobody's yet: those who see every customer of the branch, to give it to someone.
        targets = {customer.assigned_user_id} if customer.assigned_user_id else lead_givers(
            session, row.organization_id, row.branch_id)
        notifications.send(session, row.organization_id, targets, "lead_assigned", f"Khách đăng ký từ trang {row.title}",
                           f"{customer.full_name}" + (f" · {wanted}" if wanted else ""), link=f"customers/{customer.id}")
    session.commit()
    return {"message": row.thank_you}


def _utm(value: str | None) -> str | None:
    return re.sub(r"[^\w .-]", "", value or "")[:100] or None


def traffic(session: Session, ctx: TenantContext, start_day: date, end_day: date) -> list[dict]:
    """Views and forms per page and day, for the marketing report."""
    ctx = permissions.require(session, ctx, "landing.edit")
    pages = {p["id"]: p for p in list_pages(session, ctx)["pages"]}
    rows: dict = defaultdict(lambda: [0, 0])
    if pages:
        for v in session.execute(select(LandingVisit).where(LandingVisit.page_id.in_(pages), LandingVisit.day >= start_day,
                                                            LandingVisit.day <= end_day)).scalars():
            rows[v.day, v.page_id][0] += v.views
            rows[v.day, v.page_id][1] += v.leads
    return [{"day": day, "page": pages[page]["title"], "views": v, "leads": n} for (day, page), (v, n) in sorted(rows.items(), key=lambda x: str(x[0]))]
