"""The website's contact form -> CRM (test sheet TC-006-02, 04, 05; TC-007-01, 03).

* Checked on the server; every problem comes back per field, nothing is saved half-done.
* ``submission_key`` (made by the page once per form) makes pressing Send twice, or a refresh, one lead.
* Bots: a hidden field, a form filled faster than a person can type, or a message full of links is stored as spam and
  never reaches the customer list; the sender is not told. Each address may send a few forms per ten minutes.
* A phone number already in the CRM adds the enquiry to that customer's history, no second record.
"""

from __future__ import annotations

import re
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import DomainError, InvalidRequest, NotFound, TooManyRequests
from spa.models import Branch, Customer, Organization, WebLead
from spa.models.crm import LEAD_SOURCES
from spa.ratelimit import MissCounter
from spa.services import automation, customer_lifecycle, customers, permissions
from spa.tenancy import TenantContext

MAX_PER_10_MIN = 8
MIN_SECONDS = 2
LINK = re.compile(r"(https?://|www\.|\[url|<a\s)", re.I)
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
# utm_source as ad platforms write it -> the CRM's source
SOURCES = {"fb": "facebook", "facebook": "facebook", "ig": "instagram", "instagram": "instagram", "tiktok": "tiktok",
           "google": "google", "adwords": "google", "zalo": "zalo"}
TIMEZONES = {"KR": "Asia/Seoul", "JP": "Asia/Tokyo", "SG": "Asia/Singapore", "TH": "Asia/Bangkok", "FR": "Europe/Paris",
             "DE": "Europe/Berlin", "GB": "Europe/London", "CN": "Asia/Shanghai", "TW": "Asia/Taipei",
             "HK": "Asia/Hong_Kong", "MY": "Asia/Kuala_Lumpur", "KH": "Asia/Phnom_Penh", "LA": "Asia/Vientiane",
             "NZ": "Pacific/Auckland", "PH": "Asia/Manila", "IN": "Asia/Kolkata", "AE": "Asia/Dubai"}

limiter = MissCounter("web_leads")


def _text(value: str | None, limit: int) -> str | None:
    value = CONTROL.sub("", value or "").strip()
    return value[:limit] or None


def _check_rate(ip: str | None) -> None:
    with limiter._lock:
        import time  # noqa: PLC0415

        if len(limiter._trim(ip or "unknown", time.monotonic())) >= MAX_PER_10_MIN:
            raise TooManyRequests("Too many forms from this address, please wait a few minutes", code="too_many_forms")
    limiter.miss(ip)


def _spam(fields: dict) -> str | None:
    if (fields.get("website") or "").strip():
        return "hidden_field"
    if fields.get("elapsed_seconds") is not None and fields["elapsed_seconds"] < MIN_SECONDS:
        return "too_fast"
    if len(LINK.findall(f"{fields.get('message') or ''} {fields.get('full_name') or ''} {fields.get('interest') or ''}")) >= 2:
        return "links"
    return None


def submit(session: Session, organization_id: str, *, ip: str | None, **fields) -> WebLead:
    org = session.get(Organization, organization_id)
    if org is None or org.status != "active":
        raise NotFound("Unknown website form")
    key = _text(fields.get("submission_key"), 80)
    if not key or len(key) < 8:
        raise InvalidRequest("submission_key is missing", code="submission_key")

    def find() -> WebLead | None:
        return session.execute(select(WebLead).where(WebLead.organization_id == organization_id,
                                                     WebLead.submission_key == key)).scalar_one_or_none()

    again = find()
    if again is not None:
        return again  # pressed twice: the first answer again
    _check_rate(ip)

    problems: dict[str, str] = {}
    country = (_text(fields.get("country"), 2) or "VN").upper()
    language = fields.get("language") if fields.get("language") in customers.LANGUAGES else "vi"
    name = " ".join((_text(fields.get("full_name"), 200) or "").split())
    if len(name) < 2:
        problems["full_name"] = "required"
    phone = None
    try:
        phone = customers.normalize_phone(fields.get("phone") or "", country)
    except DomainError:
        problems["phone"] = "invalid" if (fields.get("phone") or "").strip() else "required"
    email = _text(fields.get("email"), 254)
    if email and not customers.EMAIL.match(email):
        problems["email"] = "invalid"
    if not fields.get("consent"):
        problems["consent"] = "required"
    branch_id = fields.get("branch_id") or None
    if branch_id:
        branch = session.get(Branch, branch_id)
        if branch is None or branch.organization_id != organization_id or not branch.is_active:
            problems["branch_id"] = "invalid"
    if problems:
        raise InvalidRequest("Please check the form", code="form_invalid", details={"fields": problems})

    utm = (_text(fields.get("utm_source"), 40) or "").lower()
    source = SOURCES.get(utm, utm if utm in LEAD_SOURCES else "website")
    spam = _spam(fields)
    lead = WebLead(
        organization_id=organization_id, branch_id=branch_id, submission_key=key, status="spam" if spam else "accepted",
        full_name=name, phone=phone, email=email, country=country, language=language,
        interest=_text(fields.get("interest"), 200), message=_text(fields.get("message"), 2000), source=source,
        campaign=_text(fields.get("utm_campaign"), 120), page=_text(fields.get("page"), 300), spam_reason=spam)
    session.add(lead)
    try:
        session.commit()  # the form is safe before anything else happens to it
    except IntegrityError:
        session.rollback()
        return find()
    if not spam:
        to_customer(session, lead, marketing_consent=bool(fields.get("marketing_consent")))
    return lead


def subscribe_email(session: Session, organization_id: str, *, ip: str | None, email: str, message: str, **fields) -> None:
    """Someone who left only an email for offers: kept with the website's forms and told to staff. Not a customer, since a
    customer is a phone number."""
    key, email = _text(fields.get("submission_key"), 80), _text(email, 254)
    if not customers.EMAIL.match(email or ""):
        raise InvalidRequest("Please check the form", code="form_invalid", details={"fields": {"contact": "invalid"}})
    known = select(WebLead.id).where(WebLead.organization_id == organization_id,
                                     or_(WebLead.submission_key == key, (WebLead.email == email) & (WebLead.phone == "")))
    if session.execute(known.limit(1)).first():
        return
    _check_rate(ip)
    spam = _spam(fields)
    session.add(WebLead(
        organization_id=organization_id, branch_id=fields.get("branch_id"), submission_key=key, email=email, phone="",
        status="spam" if spam else "accepted", spam_reason=spam, full_name="Khách đăng ký nhận tin", source="website",
        language=fields.get("language") if fields.get("language") in customers.LANGUAGES else "vi",
        interest=fields.get("interest"), message=f"{message}. Email: {email}", page=_text(fields.get("page"), 300)))
    try:
        session.flush()
    except IntegrityError:  # pressed twice at the same moment
        session.rollback()
        return
    if not spam:
        from spa.services.landing import lead_givers  # noqa: PLC0415

        automation.notify(session, organization_id, lead_givers(session, organization_id, fields.get("branch_id")),
                          "Khách đăng ký nhận tin trên website", f"Email: {email}")
    session.commit()


def to_customer(session: Session, lead: WebLead, *, marketing_consent: bool = False) -> Customer:
    ctx = TenantContext(user_id=None, organization_id=lead.organization_id, role="receptionist")
    note = f"Form website: {lead.message}" if lead.message else "Gửi form liên hệ trên website"
    if lead.page:
        note += f" (trang {lead.page})"
    customer = customers.find_by_phone(session, ctx, lead.phone)
    if customer is None:
        try:
            customer = customers.create_customer(
                session, ctx, full_name=lead.full_name, phone=lead.phone, email=lead.email, source=lead.source,
                interest=lead.interest, notes=note, branch_id=lead.branch_id, marketing_consent=marketing_consent,
                country=lead.country, language=lead.language, timezone=TIMEZONES.get(lead.country), campaign=lead.campaign)
        except (DomainError, IntegrityError):  # the same number from another form a moment ago
            session.rollback()
            customer = customers.find_by_phone(session, ctx, lead.phone)
            if customer is None:
                raise
            lead.status = "existing"
    else:
        lead.status = "existing"
        customer = customer_lifecycle.record_lead(session, ctx, customer, full_name=lead.full_name, source=lead.source,
                                                  interest=lead.interest, note=note)
        customer.country = customer.country or lead.country
        customer.language = customer.language or lead.language
    lead.customer_id = customer.id
    session.commit()
    from spa.services.landing import lead_givers  # noqa: PLC0415

    if automation.assign_lead(session, customer) is None:
        title = f"Khách để lại thông tin trên website: {customer.full_name}"
        to = {customer.assigned_user_id} if customer.assigned_user_id else lead_givers(
            session, lead.organization_id, lead.branch_id)
        automation.notify(session, lead.organization_id, to, title, lead.interest or lead.message)
        session.commit()
    return customer


def listing(session: Session, ctx: TenantContext, *, status: str | None = None, days: int = 30) -> dict:
    ctx = permissions.require(session, ctx, "leads.view")
    since = timeutil.now() - timedelta(days=max(1, min(days, 365)))
    where = [WebLead.organization_id == ctx.organization_id, WebLead.created_at >= since]
    where.append(ctx.only_or_shared(WebLead.branch_id))
    if customers.own_only(session, ctx):  # forms caught as spam are nobody's customer yet
        where.append(or_(WebLead.status == "spam", WebLead.customer_id.in_(
            select(Customer.id).where(customers.visible_condition(session, ctx)))))
    counts = dict(session.execute(select(WebLead.status, func.count()).where(*where).group_by(WebLead.status)).all())
    if status:
        where.append(WebLead.status == status)
    contact = permissions.has(session, ctx, "customers.contact")
    rows = session.execute(select(WebLead).where(*where).order_by(WebLead.created_at.desc()).limit(200)).scalars()
    return {"counts": {k: counts.get(k, 0) for k in ("accepted", "existing", "spam")}, "items": [
        {"id": r.id, "status": r.status, "spam_reason": r.spam_reason, "full_name": r.full_name,
         "phone": r.phone if contact else customers.mask_phone(r.phone), "country": r.country, "language": r.language,
         "interest": r.interest, "message": r.message if contact else None, "source": r.source, "campaign": r.campaign,
         "customer_id": r.customer_id, "created_at": r.created_at} for r in rows]}


def not_spam(session: Session, ctx: TenantContext, lead_id: str) -> None:
    """A real enquiry caught by the filter: put it in the CRM now."""
    ctx = permissions.require(session, ctx, "leads.handle")
    lead = session.get(WebLead, lead_id)
    if lead is None or lead.organization_id != ctx.organization_id or lead.status != "spam":
        raise NotFound("Form not found", code="web_lead_not_found")
    if not lead.phone:  # an email left for offers, not a customer
        lead.status, lead.spam_reason = "accepted", None
        session.commit()
        return
    lead.status, lead.spam_reason = "accepted", None
    to_customer(session, lead)
