"""A clinic's own website (websites/<name>): what it reads from the CRM and what visitors send into it.

* Address, phone, opening hours and company come from the branch in Cấu hình, so the site follows a change there.
* A form becomes a customer in the CRM (spa.services.web_leads: checks, spam filter, no duplicates, staff notified).
* Picking a free time also books it, through the same engine as the front desk, so it can never double-book. Nobody
  signed in, so the answer never tells whether a phone number is known: a time that cannot be given is always just "taken".
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, DomainError, InvalidRequest, NotFound
from spa.models import Booking, Branch, ChannelAccount, Company, Organization, Service
from spa.ratelimit import MissCounter
from spa.services import bookings, business_models, customers, hours, site, web_leads
from spa.services.customer_app import system_context
from spa.services.massage_menu import OPTIONS

MAX_UPCOMING = 2  # visits one phone number may hold through the website; more go to the front desk as a request
DAYS_AHEAD = 14
SPOKEN = {"en": "Anh", "ko": "Hàn", "zh": "Trung", "ja": "Nhật", "ru": "Nga"}  # the websites' editions
WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# Service on the website -> its code, or else its name, in the CRM's price list. Not found: request only.
DENTAL = {
    "rang-su": ("CROWN", "Bọc răng sứ Zirconia"), "nieng-rang": ("BRACES", "Niềng răng mắc cài kim loại"),
    "implant": ("IMPLANT", "Cấy ghép Implant"), "tay-trang": ("WHITEN", "Tẩy trắng răng"),
    "tong-quat": ("SCALE", "Lấy cao răng"), "noi-nha": ("FILLING", "Trám răng composite"),
    "veneer": ("VENEER", "Dán sứ Veneer"), "rang-khon": ("WISDOM", "Nhổ răng khôn"),
    "thao-lap": ("DENTURE", "Hàm tháo lắp"), "dinh-da": ("GEM", "Gắn đá răng"),
}
SITES = {
    "danama": {
        "name": "Nha khoa Danama", "name_en": "Danama Dental Clinic", "branch": "Danama", "phone": "0935 668 313",
        "address": "274 đường 2/9, Đà Nẵng", "services": DENTAL,
    },
    "apec": {
        "name": "Nha Khoa Quốc Tế APEC", "name_en": "APEC International Dental Clinic", "branch": "APEC", "phone": "076 546 8899",
        "address": "14 Nguyễn Hữu Thọ, phường Hòa Cường, Đà Nẵng", "services": DENTAL,
    },
    "massage": {  # its own pages and server: websites/massage, spa/massage_website.py
        "name": "Danama Spa & Massage", "name_en": "Danama Spa & Massage", "branch": "Danama", "phone": "0935 668 313",
        "address": "274 đường 2/9, Đà Nẵng", "services": {str(k): (o.code, o.name) for k, o in OPTIONS.items()},
    },
}
lookups = MissCounter("clinic_site_slots", limit=150)


def config(name: str) -> dict:
    if name not in SITES:
        raise NotFound("Unknown website")
    return SITES[name]


def branch_of(session: Session, name: str) -> Branch:
    """WEBSITE_BRANCH_ID when set, otherwise the one open branch with the clinic's name."""
    wanted = config(name)["branch"].casefold()
    rows = session.execute(select(Branch).join(Organization, Organization.id == Branch.organization_id).where(
        Branch.is_active.is_(True), Branch.deleted_at.is_(None), Organization.status == "active")).scalars().all()
    if settings.WEBSITE_BRANCH_ID:
        found = [b for b in rows if b.id == settings.WEBSITE_BRANCH_ID]
    else:
        found = [b for b in rows if b.name.casefold() == wanted] or [b for b in rows if wanted in b.name.casefold()]
    if len(found) != 1:
        raise NotFound("The website's branch is not set up", code="site_branch_missing")
    return found[0]


def service_of(session: Session, name: str, branch: Branch, key: str | None) -> Service | None:
    known = config(name)["services"].get(key or "")
    if known is None:
        return None
    rows = business_models.services_for_branch(list(session.execute(select(Service).where(
        Service.organization_id == branch.organization_id, Service.is_active.is_(True))).scalars()), branch)
    code, title = known
    return next((s for s in rows if s.code == code), None) or next(
        (s for s in rows if s.name.casefold() == title.casefold()), None)


def info(session: Session, name: str, lang: str = "vi") -> dict:
    branch = branch_of(session, name)
    company = session.get(Company, branch.company_id) if branch.company_id else None
    if company is not None and not re.search(r"[1-9]", company.tax_code or ""):
        company = None  # a placeholder, not a registered company
    chat = session.execute(select(ChannelAccount.external_id).where(
        ChannelAccount.branch_id == branch.id, ChannelAccount.channel == "webchat", ChannelAccount.is_active.is_(True))
        .order_by(ChannelAccount.created_at)).scalars().first()
    org = session.get(Organization, branch.organization_id)
    title, text = site.policy(session, org, lang, config(name)["name" if lang == "vi" else "name_en"], abroad=True)
    return {
        "address": branch.address, "phone": branch.phone, "email": branch.email, "hours": hours.describe(branch, lang),
        "company": company.name if company else None, "tax_code": company.tax_code if company else None,
        "bookable": [k for k in config(name)["services"] if service_of(session, name, branch, k)],
        "days_ahead": DAYS_AHEAD, "chat": chat, "policy": {"title": title, "text": text},
    }


def listing(session: Session, name: str, url: str, image: str) -> dict:
    """The clinic for search engines (schema.org Dentist). Details the branch does not have yet come from SITES."""
    site_, out_hours, branch = config(name), [], None
    try:
        branch = branch_of(session, name)
    except NotFound:  # the website opened before the CRM is set up
        session.rollback()
    if branch is not None:
        for day, spans in (hours.parse(branch) or {}).items():
            out_hours += [{"@type": "OpeningHoursSpecification", "dayOfWeek": WEEK[int(day)], "opens": a, "closes": b} for a, b in spans]
    return {"@context": "https://schema.org", "@type": "Dentist", "@id": url + "#phong-kham", "name": site_["name"], "alternateName": site_["name_en"], "url": url,
            "image": image, "telephone": (branch and branch.phone) or site_["phone"],
            "address": {"@type": "PostalAddress", "streetAddress": (branch and branch.address) or site_["address"],
                        "addressLocality": "Đà Nẵng", "addressCountry": "VN"},
            **({"openingHoursSpecification": out_hours} if out_hours else {})}


def slots(session: Session, name: str, key: str, day: date, ip: str | None) -> list[dict]:
    lookups.check(ip)
    lookups.miss(ip)
    branch = branch_of(session, name)
    service = service_of(session, name, branch, key)
    zone = timeutil.zone(branch.timezone)
    today = timeutil.now().astimezone(zone).date()
    if service is None or not today <= day <= today + timedelta(days=DAYS_AHEAD):
        return []
    found = bookings.find_slots(session, system_context(branch.organization_id), branch_id=branch.id,
                                service_id=service.id, day=day)
    half_hours = [s["start_at"] for s in found if s["start_at"].astimezone(zone).minute in (0, 30)]
    return [{"start_at": t, "time": t.astimezone(zone).strftime("%H:%M")} for t in half_hours]


def request(session: Session, name: str, *, ip: str | None, service: str | None, start_at: datetime | None,
            wish: str | None, **form) -> dict:
    """Keeps the visitor's details first, then tries to book: a lost time never loses the customer."""
    branch = branch_of(session, name)
    offer = service_of(session, name, branch, service)
    if start_at is not None:
        start_at = timeutil.require_aware(start_at, "start_at")
        if offer is None:
            raise InvalidRequest("This service is booked by the front desk", code="not_bookable")
    wanted = start_at.astimezone(timeutil.zone(branch.timezone)).strftime("%H:%M %d/%m/%Y") if start_at else wish
    form.pop("branch_id", None)  # always this website's own branch
    message = "\n".join(p for p in (f"Muốn đến: {wanted}" if wanted else None, (form.pop("message", None) or "").strip()) if p)
    if spoken := SPOKEN.get(form.get("language") or ""):  # whoever calls back knows which language to start in
        message = "\n".join(p for p in (f"Khách dùng website tiếng {spoken}, nên liên hệ bằng tiếng {spoken}", message) if p)
    form["country"] = form.get("country") or customers.country_of(form.get("phone"))
    lead = web_leads.submit(session, branch.organization_id, ip=ip, branch_id=branch.id, message=message or None, **form)
    received = {"received": True, "booked": False}
    if start_at is None or lead.status == "spam" or lead.customer_id is None:
        return received
    key = f"site:{lead.submission_key}"
    done = session.execute(select(Booking).where(Booking.organization_id == branch.organization_id,
                                                 Booking.idempotency_key == key)).scalar_one_or_none()
    if done is not None:  # pressed twice
        return {"received": True, "booked": True, "start_at": done.start_at}
    upcoming = session.execute(select(func.count()).select_from(Booking).where(
        Booking.customer_id == lead.customer_id, Booking.status.in_(("held", "confirmed")),
        Booking.start_at > timeutil.now())).scalar_one()
    if upcoming >= MAX_UPCOMING:
        return received
    try:
        booking, _ = bookings.create_booking(
            session, system_context(branch.organization_id), branch_id=branch.id, customer_id=lead.customer_id,
            service_id=offer.id, start_at=start_at, channel="website", idempotency_key=key,
            note="Khách tự đặt trên website, chưa gọi xác nhận" + (f" (website tiếng {spoken})" if spoken else ""))
    except DomainError as exc:
        session.rollback()
        raise Conflict("This time is no longer free", code="slot_taken") from exc
    return {"received": True, "booked": True, "start_at": booking.start_at}


def subscribe(session: Session, name: str, *, ip: str | None, contact: str, language: str | None, **form) -> dict:
    """The offers box at the foot of the page: one phone number or email. The answer never tells whether it is known."""
    branch, contact = branch_of(session, name), contact.strip()
    spoken = SPOKEN.get(language or "")
    message = "Đăng ký nhận tin ưu đãi ở cuối trang website" + (f" (website tiếng {spoken})" if spoken else "")
    common = {**form, "ip": ip, "branch_id": branch.id, "language": language, "interest": "Đăng ký nhận tin ưu đãi", "consent": True}
    if "@" in contact:
        web_leads.subscribe_email(session, branch.organization_id, email=contact, message=message, **common)
    else:
        web_leads.submit(session, branch.organization_id, full_name="Khách đăng ký nhận tin", phone=contact,
                         country=customers.country_of(contact), message=message, marketing_consent=True, **common)
    return {"received": True}
