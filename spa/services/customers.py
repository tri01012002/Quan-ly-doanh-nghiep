"""Customer records (CRM): lead source, consent, classification, hand-over and care history.

Who may do what comes from spa.services.permissions (owner-editable). Who sees which customers:

* the owner: every customer of every branch;
* a manager (whoever has "customers.everyone") of a branch: the branch's own customers, whoever came to or has a
  visit at it, and new ones no branch has taken yet;
* other staff: only their own customers (``_mine``): given to them, served by them, or brought in by them while
  nobody else looks after the customer;
* who takes and books the money ("customers.money"): also whoever has a visit, a receipt or a plan at their branch.

To book a visit or take money for somebody else's customer, the desk types the whole phone number (``desk``) and gets
the name and the masked phone, not the record. Contact details are masked for roles without ``customers.contact``, in
lists, search, details and the CSV export alike.
"""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from datetime import date

from sqlalchemy import and_, func, not_, or_, select, true
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (
    Booking, Branch, CareRecord, CareTask, ConfigChange, Conversation, Customer, CustomerActivity, Employee, LandingPage,
    LeadSubmission, MarketingCampaign, Membership, Payment, TreatmentPlan, User,
)
from spa.models.crm import LEAD_SOURCES, LEAD_STATUSES, TIERS
from spa.services import permissions
from spa.tenancy import TenantContext

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GENDERS = ("male", "female", "other")
STATUS_LABELS = {"new": "Mới", "contacted": "Đã liên hệ", "follow_up": "Cần gọi lại", "booked": "Đã hẹn",
                 "customer": "Đã sử dụng dịch vụ", "declined": "Từ chối"}
TIER_LABELS = {"normal": "Thường", "potential": "Tiềm năng", "vip": "VIP"}
SOURCE_LABELS = {"facebook": "Facebook", "instagram": "Instagram", "tiktok": "TikTok", "zalo": "Zalo",
                 "google": "Google", "website": "Website", "referral": "Người quen giới thiệu", "walk_in": "Vãng lai",
                 "phone": "Điện thoại", "other": "Khác"}
GENDER_LABELS = {"male": "Nam", "female": "Nữ", "other": "Khác"}
VALUE_LABELS = {"lead_status": STATUS_LABELS, "tier": TIER_LABELS, "source": SOURCE_LABELS, "gender": GENDER_LABELS}
CONTACT_FIELDS = ("email", "date_of_birth", "notes")


# Dialling codes of the countries offered on the website form, for a number typed without "+".
DIAL_CODES = {"VN": "84", "US": "1", "CA": "1", "AU": "61", "NZ": "64", "GB": "44", "FR": "33", "DE": "49", "KR": "82",
              "JP": "81", "CN": "86", "TW": "886", "HK": "852", "SG": "65", "MY": "60", "TH": "66", "KH": "855",
              "LA": "856", "PH": "63", "ID": "62", "IN": "91", "RU": "7", "AE": "971", "NL": "31", "SE": "46",
              "NO": "47", "DK": "45", "CH": "41", "IT": "39", "ES": "34"}
LANGUAGES = ("vi", "en", "ko", "ja", "zh", "fr", "ru")


def normalize_phone(raw: str, country: str | None = None) -> str:
    """One form per number so duplicates are caught: Vietnamese numbers as 0xxxxxxxxx, others as +<country><number>.
    ``country`` (ISO code) completes a foreign number typed without its country code."""
    digits = re.sub(r"[^\d+]", "", (raw or "").strip())
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if country and country != "VN" and country in DIAL_CODES and not digits.startswith("+"):
        code = DIAL_CODES[country]
        digits = "+" + (digits if digits.startswith(code) and len(digits) > 10 else code + digits.lstrip("0"))
    if digits.startswith("+") and not digits.startswith("+84"):
        if not re.fullmatch(r"\+[1-9]\d{7,14}", digits):
            raise InvalidRequest("Invalid phone number", code="invalid_phone")
        return digits
    if digits.startswith("+84"):
        digits = "0" + digits[3:]
    elif digits.startswith("84") and len(digits) == 11:
        digits = "0" + digits[2:]
    if not re.fullmatch(r"0\d{9,10}", digits):
        raise InvalidRequest("Invalid phone number", code="invalid_phone")
    return digits


def fold(text: str) -> str:
    """Lowercase without Vietnamese marks, for accent-insensitive search: "Ngọc" ~ "ngoc"."""
    text = unicodedata.normalize("NFD", text or "").replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower().strip()


def mask_phone(phone: str) -> str:
    return phone[:3] + "*" * max(0, len(phone) - 6) + phone[-3:] if phone and len(phone) > 6 else "***"


# ---- validation
def _clean_fields(fields: dict) -> dict:
    if "full_name" in fields:
        name = " ".join((fields["full_name"] or "").split())
        if not name:
            raise InvalidRequest("Name is required", code="name_required")
        fields["full_name"] = name[:200]
    if "source" in fields and fields["source"] not in LEAD_SOURCES:
        raise InvalidRequest(f"source must be one of {LEAD_SOURCES}", code="invalid_source")
    if "email" in fields:
        email = (fields["email"] or "").strip() or None
        if email and not EMAIL.match(email):
            raise InvalidRequest("Invalid email address", code="invalid_email")
        fields["email"] = email
    if "gender" in fields:
        fields["gender"] = fields["gender"] or None
        if fields["gender"] and fields["gender"] not in GENDERS:
            raise InvalidRequest("Invalid gender", code="invalid_gender")
    if fields.get("date_of_birth"):
        dob = fields["date_of_birth"]
        if dob > timeutil.now().date() or dob < date(1900, 1, 1):
            raise InvalidRequest("Date of birth is not valid", code="invalid_date_of_birth")
    if fields.get("country"):
        fields["country"] = fields["country"].strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", fields["country"]):
            raise InvalidRequest("Country: two letters", code="invalid_country")
    if fields.get("language") and fields["language"] not in LANGUAGES:
        raise InvalidRequest(f"language must be one of {LANGUAGES}", code="invalid_language")
    if fields.get("timezone"):
        try:
            timeutil.zone(fields["timezone"])
        except ValueError as exc:
            raise InvalidRequest(str(exc), code="invalid_timezone") from exc
    if "interest" in fields:
        fields["interest"] = ((fields["interest"] or "").strip() or None)
        if fields["interest"]:
            fields["interest"] = fields["interest"][:200]
    if "lead_status" in fields and fields["lead_status"] not in LEAD_STATUSES:
        raise InvalidRequest(f"lead_status must be one of {LEAD_STATUSES}", code="invalid_lead_status")
    if "tier" in fields and fields["tier"] not in TIERS:
        raise InvalidRequest(f"tier must be one of {TIERS}", code="invalid_tier")
    return fields


def _check_assignee(session: Session, ctx: TenantContext, user_id: str | None) -> None:
    if user_id is None:
        return
    member = session.execute(select(Membership).where(
        Membership.organization_id == ctx.organization_id, Membership.user_id == user_id,
        Membership.status == "active",
    )).scalar_one_or_none()
    user = session.get(User, user_id)
    if member is None or user is None or not user.is_active:
        raise InvalidRequest("This account cannot be given customers", code="invalid_assignee")


def _check_branch(session: Session, ctx: TenantContext, branch_id: str | None) -> None:
    if branch_id is None:
        return
    branch = session.get(Branch, branch_id)
    if branch is None or branch.organization_id != ctx.organization_id or not branch.is_active:
        raise InvalidRequest("Branch not found", code="invalid_branch")
    ctx.check_branch(branch_id)


# ---- visibility
def own_only(session: Session, ctx: TenantContext) -> bool:
    """True for whoever only sees their own customers: every role but the owner and managers, by default."""
    return not permissions.has(session, ctx, "customers.everyone")


def _dealt_with(branch_id: str | None = None):
    """Customers with a visit booked (whatever became of it), a receipt or a plan at the branch (None: at any)."""
    visits = select(Booking.customer_id).where(Booking.status.notin_(("held", "expired")))
    receipts = select(Payment.customer_id).where(Payment.voided_at.is_(None))
    plans = select(TreatmentPlan.customer_id)
    if branch_id:
        visits, receipts, plans = (visits.where(Booking.branch_id == branch_id), receipts.where(Payment.branch_id == branch_id),
                                   plans.where(TreatmentPlan.branch_id == branch_id))
    return or_(Customer.id.in_(visits), Customer.id.in_(receipts), Customer.id.in_(plans))


def _mine(session: Session, ctx: TenantContext):
    """This person's customers. Given to them, or to contact (a care task, a chat they answer), or served by them (a
    visit, a care record, a treatment plan). Whoever sold or booked the visit, made the quote, took the money or ran the
    campaign counts only while nobody looks after the customer: booking for a colleague's customer does not open their record."""
    live = Booking.status.notin_(("expired", "cancelled"))
    campaigns = select(MarketingCampaign.id).where(or_(MarketingCampaign.owner_user_id == ctx.user_id,
                                                       MarketingCampaign.created_by_user_id == ctx.user_id))
    pages = select(LandingPage.id).where(LandingPage.created_by_user_id == ctx.user_id)
    brought = [
        Customer.campaign_id.in_(campaigns),
        Customer.id.in_(select(LeadSubmission.customer_id).where(or_(
            LeadSubmission.campaign_id.in_(campaigns), LeadSubmission.page_id.in_(pages)))),
        Customer.id.in_(select(Booking.customer_id).where(Booking.created_by_user_id == ctx.user_id, live)),
        Customer.id.in_(select(TreatmentPlan.customer_id).where(TreatmentPlan.created_by_user_id == ctx.user_id)),
        Customer.id.in_(select(Payment.customer_id).where(Payment.received_by_user_id == ctx.user_id, Payment.voided_at.is_(None))),
    ]
    if ctx.employee_id:
        brought.append(Customer.id.in_(select(Booking.customer_id).where(Booking.sales_employee_id == ctx.employee_id, live)))
    conditions = [
        Customer.assigned_user_id == ctx.user_id,
        Customer.id.in_(select(CareTask.customer_id).where(CareTask.assigned_user_id == ctx.user_id, CareTask.status == "open")),
        Customer.id.in_(select(Conversation.customer_id).where(Conversation.assigned_user_id == ctx.user_id,
                                                               Conversation.customer_id.is_not(None))),
        and_(Customer.assigned_user_id.is_(None), or_(*brought)),
    ]
    if ctx.employee_id:
        me = ctx.employee_id
        conditions += [
            Customer.id.in_(select(Booking.customer_id).where(live, or_(
                Booking.employee_id == me, Booking.assistant_employee_id == me))),
            Customer.id.in_(select(CareRecord.customer_id).where(CareRecord.owner_employee_id == me)),
            Customer.id.in_(select(TreatmentPlan.customer_id).where(TreatmentPlan.doctor_employee_id == me)),
        ]
    if permissions.has(session, ctx, "customers.money"):
        conditions.append(_dealt_with(ctx.branch_id))
    return or_(*conditions)


def _branch_scope(session: Session, ctx: TenantContext):
    """The customers of the account's branch; None = every branch."""
    mine = and_(Customer.assigned_user_id.is_not(None), Customer.assigned_user_id == ctx.user_id)
    if ctx.branch_id:
        return or_(Customer.branch_id == ctx.branch_id, mine, _dealt_with(ctx.branch_id),
                   and_(Customer.branch_id.is_(None), not_(_dealt_with())))
    if permissions.has(session, ctx, "customers.all_branches"):
        return None
    # Not limited to a branch but without the all-branches permission: only customers given to them
    # and customers no branch has taken yet.
    return or_(Customer.branch_id.is_(None), mine)


def _scope(session: Session, ctx: TenantContext):
    scope = _mine(session, ctx) if own_only(session, ctx) else _branch_scope(session, ctx)
    return true() if scope is None else scope


def visible_condition(session: Session, ctx: TenantContext):
    """SQL condition for the customers this account may see: in its organization, not hidden, and in its scope (see
    the top of this file). Shared by every screen that lists customers."""
    return and_(Customer.organization_id == ctx.organization_id, Customer.deleted_at.is_(None), _scope(session, ctx))


def counted_condition(session: Session, ctx: TenantContext):
    """For totals without names (customers per source...): who runs marketing or the accounts counts the whole branch,
    not only the customers they may open."""
    if permissions.has(session, ctx, "marketing.manage") or permissions.has(session, ctx, "reports.accounting"):
        scope = _branch_scope(session, ctx)
        return and_(Customer.organization_id == ctx.organization_id, Customer.deleted_at.is_(None),
                    true() if scope is None else scope)
    return visible_condition(session, ctx)


def visible_ids(session: Session, ctx: TenantContext, ids) -> set[str]:
    """Which of these customers this account may see (removed records too, for whoever restores them)."""
    ids = [i for i in set(ids) if i]
    seen: set[str] = set()
    scope = _scope(session, ctx)
    for n in range(0, len(ids), 500):
        seen |= set(session.execute(select(Customer.id).where(
            Customer.id.in_(ids[n:n + 500]), Customer.organization_id == ctx.organization_id, scope)).scalars())
    return seen


def can_see(session: Session, ctx: TenantContext, customer: Customer) -> bool:
    return customer.id in visible_ids(session, ctx, [customer.id])


def can_serve(session: Session, ctx: TenantContext, customer_id: str) -> bool:
    """Whether this account may open the customer's plans, payments and invoice details: its own customers, and for
    staff who take the money or keep the accounts anybody's, as the customer is standing at the desk."""
    if own_only(session, ctx) and (permissions.has(session, ctx, "payments.collect")
                                   or permissions.has(session, ctx, "reports.accounting")):
        return True
    return bool(visible_ids(session, ctx, [customer_id]))


HIDDEN_NAME = "Khách của người khác"
# They receive people at the door and the till: they need the name of whoever comes, even a colleague's customer.
RECEIVE = ("receptionist", "cashier")


def names(session: Session, ctx: TenantContext, ids, *, at_the_desk: bool = False) -> dict[str, str]:
    """Names for the rows of a report or a day's work: the row counts for everyone, the name only shows to who may see
    the customer. ``at_the_desk``: today's visits, where the front desk and the till need every name."""
    ids = {i for i in ids if i}
    found = dict(session.execute(select(Customer.id, Customer.full_name).where(
        Customer.id.in_(ids), Customer.organization_id == ctx.organization_id)).all()) if ids else {}
    if at_the_desk and ctx.role in RECEIVE:
        return found
    seen = visible_ids(session, ctx, found)
    return {k: v if k in seen else HIDDEN_NAME for k, v in found.items()}


def scope_out(session: Session, ctx: TenantContext) -> dict:
    """What the lists are made of, to say on the screen: all, branch, money or mine."""
    if own_only(session, ctx):
        return {"kind": "money" if permissions.has(session, ctx, "customers.money") else "mine"}
    if _branch_scope(session, ctx) is None:
        return {"kind": "all"}
    branch = session.get(Branch, ctx.branch_id) if ctx.branch_id else None
    return {"kind": "branch", "branch_name": branch.name if branch else None}


def get_customer(session: Session, ctx: TenantContext, customer_id: str, *, include_hidden: bool = False) -> Customer:
    """For internal use by other services (bookings, chat): organization check only. Hidden (deleted or
    merged) records are not found, so nothing new is booked or charged on them."""
    customer = session.get(Customer, customer_id)
    if customer is None or customer.organization_id != ctx.organization_id or (
            customer.deleted_at is not None and not include_hidden):
        raise NotFound("Customer not found")
    return customer


def get_visible_customer(session: Session, ctx: TenantContext, customer_id: str) -> Customer:
    """For the CRM screens and API: permission and branch scope apply."""
    permissions.require(session, ctx, "customers.view")
    customer = get_customer(session, ctx, customer_id)
    if not can_see(session, ctx, customer):
        raise NotFound("Customer not found")  # same answer as a missing record: nothing leaks
    return customer


# ---- output
def _names(session: Session, ids: set[str]) -> dict[str, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(session.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all())


def to_out(session: Session, ctx: TenantContext, items: list[Customer]) -> list[dict]:
    contact = permissions.has(session, ctx, "customers.contact")
    users = _names(session, {c.assigned_user_id for c in items})
    branches = dict(session.execute(select(Branch.id, Branch.name).where(
        Branch.organization_id == ctx.organization_id)).all())
    ctv_ids = {c.collaborator_id for c in items if c.collaborator_id} | \
        {c.referrer_employee_id for c in items if c.referrer_employee_id}
    ctvs = {e.id: e for e in session.execute(select(Employee).where(Employee.id.in_(ctv_ids))).scalars()} if ctv_ids else {}
    seen = visible_ids(session, ctx, [c.id for c in items]) if contact else set()
    out = []
    for c in items:
        row = {
            "id": c.id, "code": c.code, "full_name": c.full_name, "phone": c.phone, "email": c.email, "gender": c.gender,
            "date_of_birth": c.date_of_birth, "source": c.source, "marketing_consent": c.marketing_consent,
            "do_not_contact": c.do_not_contact, "consent_updated_at": c.consent_updated_at, "notes": c.notes,
            "created_at": c.created_at, "lead_status": c.lead_status, "tier": c.tier, "interest": c.interest,
            "assigned_user_id": c.assigned_user_id, "assigned_name": users.get(c.assigned_user_id),
            "branch_id": c.branch_id, "branch_name": branches.get(c.branch_id),
            "next_follow_up_on": c.next_follow_up_on, "last_activity_at": c.last_activity_at,
            "country": c.country, "language": c.language, "timezone": c.timezone, "campaign": c.campaign,
            "contact_hidden": False, "hidden": c.deleted_at is not None, "merged_into_id": c.merged_into_id,
            "collaborator_id": c.collaborator_id,
            "collaborator_code": ctvs[c.collaborator_id].code if c.collaborator_id in ctvs else None,
            "collaborator_name": ctvs[c.collaborator_id].full_name if c.collaborator_id in ctvs else None,
            "referrer_employee_id": c.referrer_employee_id,
            "referrer_code": ctvs[c.referrer_employee_id].code if c.referrer_employee_id in ctvs else None,
            "referrer_name": ctvs[c.referrer_employee_id].full_name if c.referrer_employee_id in ctvs else None,
        }
        if c.id not in seen:
            row.update(phone=mask_phone(c.phone), email=None, date_of_birth=None, notes=None, contact_hidden=True)
        out.append(row)
    return out


def _at_the_till(session: Session, ctx: TenantContext, customer_id: str) -> Customer:
    """Who brought a customer goes on the record before the first payment: whoever takes money may open any customer's
    account, so they may put it on a newcomer too."""
    if permissions.has(session, ctx, "payments.collect"):
        return get_customer(session, ctx, customer_id)
    return get_visible_customer(session, ctx, customer_id)


def collaborators(session: Session, ctx: TenantContext) -> list[dict]:
    """Active collaborators (CTV) to pick from: code and name."""
    permissions.require(session, ctx, "customers.view")
    rows = session.execute(select(Employee).where(
        Employee.organization_id == ctx.organization_id, Employee.department == "collaborator",
        Employee.is_active.is_(True)).order_by(Employee.code)).scalars().all()
    return [{"id": e.id, "code": e.code, "full_name": e.full_name, "branch_id": e.branch_id} for e in rows]


def set_collaborator(session: Session, ctx: TenantContext, customer_id: str, code: str | None) -> Customer:
    """Put the CTV (by their code, e.g. CTV001) who brought the customer on the record, or take it off (None).
    The code must belong to an active collaborator of this spa (Excel KT-002, TC-KT-002)."""
    permissions.require(session, ctx, "customers.collaborator")
    customer = _at_the_till(session, ctx, customer_id)
    code = (code or "").strip().upper()
    collaborator_id = None
    if code:
        employee = session.execute(select(Employee).where(
            Employee.organization_id == ctx.organization_id, func.upper(Employee.code) == code)).scalar_one_or_none()
        if employee is None:
            raise NotFound("No collaborator has this code", code="collaborator_not_found", details={"code": code})
        if employee.department != "collaborator":
            raise InvalidRequest("This code is not a collaborator's", code="not_a_collaborator",
                                 details={"code": code, "full_name": employee.full_name})
        if not employee.is_active:
            raise Conflict("This collaborator no longer works with the spa", code="collaborator_inactive",
                           details={"code": code})
        collaborator_id = employee.id
    if customer.collaborator_id != collaborator_id:
        old = session.get(Employee, customer.collaborator_id) if customer.collaborator_id else None
        customer.collaborator_id = collaborator_id
        add_activity(session, ctx, customer, "assign",
                     f"Mã CTV: {old.code if old else '(không)'} → {code or '(không)'}")
        session.commit()
    return customer


def set_referrer(session: Session, ctx: TenantContext, customer_id: str, employee_id: str | None) -> Customer:
    """Put the staff member who brought the customer on the record (Excel KT-006, TC-KT-006), or take it off.
    A staff member, not a CTV (a CTV goes in the CTV code). Their "Giới thiệu" commission applies to the
    customer's services that do not name a referrer of their own; one person may also consult or do the service."""
    permissions.require(session, ctx, "customers.collaborator")
    customer = _at_the_till(session, ctx, customer_id)
    employee = None
    if employee_id:
        employee = session.get(Employee, employee_id)
        if employee is None or employee.organization_id != ctx.organization_id:
            raise NotFound("Employee not found", code="employee_not_found")
        if employee.department == "collaborator":
            raise InvalidRequest("A CTV is put on the customer by their CTV code", code="referrer_is_collaborator",
                                 details={"full_name": employee.full_name, "code": employee.code})
        if not employee.is_active:
            raise Conflict("This employee no longer works at the spa", code="employee_inactive",
                           details={"full_name": employee.full_name})
    if customer.referrer_employee_id != (employee.id if employee else None):
        old = session.get(Employee, customer.referrer_employee_id) if customer.referrer_employee_id else None
        customer.referrer_employee_id = employee.id if employee else None
        add_activity(session, ctx, customer, "assign",
                     f"Nhân viên giới thiệu: {old.full_name if old else '(không)'} → "
                     f"{employee.full_name if employee else '(không)'}")
        session.commit()
    return customer


# ---- activity log
def _actor_name(session: Session, ctx: TenantContext) -> str | None:
    if not ctx.user_id or ctx.user_id == "system":
        return None
    user = session.get(User, ctx.user_id)
    return user.full_name if user else None


def add_activity(session: Session, ctx: TenantContext, customer: Customer, kind: str, body: str) -> CustomerActivity:
    user_id = ctx.user_id if ctx.user_id and ctx.user_id != "system" else None
    activity = CustomerActivity(organization_id=customer.organization_id, customer_id=customer.id, user_id=user_id,
                                actor_name=_actor_name(session, ctx), kind=kind, body=body)
    session.add(activity)
    customer.last_activity_at = timeutil.now()
    return activity


def _describe_changes(session: Session, before: dict, customer: Customer) -> list[tuple[str, str]]:
    entries = []
    if before["lead_status"] != customer.lead_status:
        entries.append(("status", f"Trạng thái: {STATUS_LABELS[before['lead_status']]} → {STATUS_LABELS[customer.lead_status]}"))
    if before["tier"] != customer.tier:
        entries.append(("tier", f"Phân loại: {TIER_LABELS[before['tier']]} → {TIER_LABELS[customer.tier]}"))
    if before["assigned_user_id"] != customer.assigned_user_id:
        names = _names(session, {before["assigned_user_id"], customer.assigned_user_id})
        old = names.get(before["assigned_user_id"], "chưa có")
        new = names.get(customer.assigned_user_id, "chưa có")
        entries.append(("assign", f"Người phụ trách: {old} → {new}"))
    if before["branch_id"] != customer.branch_id:
        names = {b.id: b.name for b in session.execute(select(Branch).where(
            Branch.id.in_({x for x in (before["branch_id"], customer.branch_id) if x}))).scalars()}
        entries.append(("branch", f"Chi nhánh: {names.get(before['branch_id'], 'chưa có')} → "
                                  f"{names.get(customer.branch_id, 'chưa có')}"))
    return entries


# ---- create / update
def find_by_phone(session: Session, ctx: TenantContext, phone: str) -> Customer | None:
    """The record with this phone; for a merged one, the record it went into. Hidden ones are returned
    (with deleted_at set) so the caller can offer to restore instead of failing on the unique phone."""
    customer = session.execute(select(Customer).where(
        Customer.organization_id == ctx.organization_id, Customer.phone == phone)).scalar_one_or_none()
    if customer is not None and customer.merged_into_id:
        return session.get(Customer, customer.merged_into_id)
    return customer


def _exists_details(session: Session, ctx: TenantContext, existing: Customer) -> dict:
    # Name and masked phone only: enough to say "this is <name>, use their record?" without leaking.
    return {"customer_id": existing.id, "full_name": existing.full_name, "code": existing.code,
            "phone": mask_phone(existing.phone), "visible": can_see(session, ctx, existing),
            "hidden": existing.deleted_at is not None, "lead_status": existing.lead_status}


def create_customer(session: Session, ctx: TenantContext, **fields) -> Customer:
    permissions.require(session, ctx, "customers.edit")
    fields = _clean_fields(dict(fields))
    phone = normalize_phone(fields.pop("phone"), fields.get("country"))
    existing = find_by_phone(session, ctx, phone)
    if existing is not None:
        raise Conflict("A customer with this phone number already exists", code="customer_exists",
                       details=_exists_details(session, ctx, existing))
    if fields.get("assigned_user_id") and fields["assigned_user_id"] != ctx.user_id:
        permissions.require(session, ctx, "customers.assign")
    _check_assignee(session, ctx, fields.get("assigned_user_id"))
    if not fields.get("assigned_user_id") and own_only(session, ctx):
        fields["assigned_user_id"] = ctx.user_id  # who brings a customer in looks after them until a manager decides
    fields.setdefault("branch_id", None)
    if fields["branch_id"] is None:
        fields["branch_id"] = ctx.branch_id
    _check_branch(session, ctx, fields["branch_id"])
    from spa.services.customer_lifecycle import next_code  # noqa: PLC0415  (it imports this module)

    customer = Customer(organization_id=ctx.organization_id, phone=phone, code=next_code(session, ctx.organization_id),
                        **fields)
    customer.lead_status = customer.lead_status or "new"
    customer.tier = customer.tier or "normal"
    if customer.marketing_consent:
        customer.consent_updated_at = timeutil.now()
    session.add(customer)
    session.flush()
    if customer.notes:
        add_activity(session, ctx, customer, "note", customer.notes)
    session.commit()
    return customer


def update_customer(session: Session, ctx: TenantContext, customer_id: str, **fields) -> Customer:
    permissions.require(session, ctx, "customers.edit")
    customer = get_visible_customer(session, ctx, customer_id)
    fields = _clean_fields(dict(fields))
    if ("assigned_user_id" in fields and fields["assigned_user_id"] != customer.assigned_user_id
            and fields["assigned_user_id"] != ctx.user_id) or \
            ("branch_id" in fields and fields["branch_id"] != customer.branch_id):
        permissions.require(session, ctx, "customers.assign")
    if not permissions.has(session, ctx, "customers.contact"):
        blocked = [k for k in ("phone", *CONTACT_FIELDS) if k in fields]
        if blocked:
            raise InvalidRequest("Your role cannot change contact details", code="contact_hidden")
    if "assigned_user_id" in fields:
        _check_assignee(session, ctx, fields["assigned_user_id"])
    if "branch_id" in fields:
        _check_branch(session, ctx, fields["branch_id"])
    if "phone" in fields:
        fields["phone"] = normalize_phone(fields["phone"], fields.get("country", customer.country))
        other = find_by_phone(session, ctx, fields["phone"])
        if other is not None and other.id != customer.id:
            raise Conflict("Another customer has this phone number", code="customer_exists",
                           details=_exists_details(session, ctx, other))
    before = {k: getattr(customer, k) for k in ("lead_status", "tier", "assigned_user_id", "branch_id")}
    consent_changed = (
        "marketing_consent" in fields and fields["marketing_consent"] != customer.marketing_consent
    ) or ("do_not_contact" in fields and fields["do_not_contact"] != customer.do_not_contact)
    for key, value in fields.items():
        setattr(customer, key, value)
    if consent_changed:
        customer.consent_updated_at = timeutil.now()
    for kind, body in _describe_changes(session, before, customer):
        add_activity(session, ctx, customer, kind, body)
    session.commit()
    return customer


def add_note(session: Session, ctx: TenantContext, customer_id: str, *, kind: str, body: str,
             lead_status: str | None = None, next_follow_up_on: date | None = None) -> CustomerActivity:
    """A care entry typed by staff (note, call, message, visit), optionally moving the status on."""
    permissions.require(session, ctx, "customers.edit")
    customer = get_visible_customer(session, ctx, customer_id)
    if kind not in ("note", "call", "message", "visit"):
        raise InvalidRequest("kind must be note, call, message or visit", code="invalid_activity_kind")
    body = (body or "").strip()
    if not body:
        raise InvalidRequest("Write what happened", code="note_required")
    activity = add_activity(session, ctx, customer, kind, body[:4000])
    before = {k: getattr(customer, k) for k in ("lead_status", "tier", "assigned_user_id", "branch_id")}
    if lead_status is not None:
        _clean_fields({"lead_status": lead_status})
        customer.lead_status = lead_status
    elif customer.lead_status == "new" and kind in ("call", "message", "visit"):
        customer.lead_status = "contacted"
    if next_follow_up_on is not None or lead_status == "follow_up":
        customer.next_follow_up_on = next_follow_up_on
    for change_kind, text in _describe_changes(session, before, customer):
        add_activity(session, ctx, customer, change_kind, text)
    session.commit()
    return activity


def move_lead_status(session: Session, ctx: TenantContext, customer: Customer, status: str, *,
                     only_from: tuple[str, ...], why: str) -> None:
    """Move the funnel because of something done elsewhere (a quote sent, accepted, declined), only when
    the customer is in one of ``only_from``; written to the care history with the reason."""
    if customer.lead_status in only_from and customer.lead_status != status:
        add_activity(session, ctx, customer, "status",
                     f"Trạng thái: {STATUS_LABELS[customer.lead_status]} → {STATUS_LABELS[status]} ({why})")
        customer.lead_status = status


def mark_status_from_booking(session: Session, customer_id: str, status: str) -> None:
    """Bookings move the funnel forward on their own: booked when a visit is made, customer once done.
    Never moves a customer backwards (a cancelled booking does not undo "customer")."""
    customer = session.get(Customer, customer_id)
    if customer is None:
        return
    order = {"new": 0, "contacted": 1, "follow_up": 1, "declined": 1, "booked": 2, "customer": 3}
    if order.get(status, 0) > order.get(customer.lead_status, 0):
        session.add(CustomerActivity(organization_id=customer.organization_id, customer_id=customer.id,
                                     kind="status", body=f"Trạng thái: {STATUS_LABELS[customer.lead_status]} → "
                                                         f"{STATUS_LABELS[status]} (theo lịch hẹn)"))
        customer.lead_status = status
        customer.last_activity_at = timeutil.now()


# ---- lists
def _filtered(session: Session, ctx: TenantContext, *, q: str | None = None, lead_status: str | None = None,
              tier: str | None = None, source: str | None = None, assigned: str | None = None,
              branch_id: str | None = None, follow_up_due: bool = False, desk: bool = False):
    exact_phone = None
    if q:
        term = q.strip()
        try:
            exact_phone = normalize_phone(term)
        except InvalidRequest:
            exact_phone = None
    scope = _scope(session, ctx)
    if desk and exact_phone and (permissions.has(session, ctx, "customers.edit")
                                 or permissions.has(session, ctx, "payments.collect")):
        scope = or_(scope, Customer.phone == exact_phone)  # shown masked: see to_out
    query = select(Customer).where(Customer.organization_id == ctx.organization_id, Customer.deleted_at.is_(None), scope)
    if q:
        term = q.strip()
        folded = fold(term)
        conditions = [Customer.full_name.ilike(f"%{term}%"), Customer.code == term.upper()]
        if exact_phone:
            conditions.append(Customer.phone == exact_phone)
        else:
            digits = re.sub(r"\D", "", term)
            if digits and len(digits) >= 3:
                conditions.append(Customer.phone.like(f"%{digits}%"))
        # Accent-insensitive name match is done in Python below (SQLite has no unaccent).
        query = query.where(or_(*conditions, Customer.id.in_(_folded_matches(session, ctx, folded))))
    if lead_status:
        query = query.where(Customer.lead_status == lead_status)
    if tier:
        query = query.where(Customer.tier == tier)
    if source:
        query = query.where(Customer.source == source)
    if assigned == "me":
        query = query.where(Customer.assigned_user_id == ctx.user_id)
    elif assigned == "none":
        query = query.where(Customer.assigned_user_id.is_(None))
    elif assigned:
        query = query.where(Customer.assigned_user_id == assigned)
    if branch_id:
        query = query.where(Customer.branch_id == branch_id)
    if follow_up_due:
        query = query.where(Customer.next_follow_up_on.is_not(None),
                            Customer.next_follow_up_on <= timeutil.now().date(),
                            Customer.lead_status.in_(("new", "contacted", "follow_up")))
    return query


def _folded_matches(session: Session, ctx: TenantContext, folded: str) -> list[str]:
    if not folded:
        return []
    rows = session.execute(select(Customer.id, Customer.full_name).where(
        Customer.organization_id == ctx.organization_id)).all()
    return [cid for cid, name in rows if folded in fold(name)]


def search_customers(session: Session, ctx: TenantContext, *, q: str | None = None, limit: int = 50,
                     **filters) -> list[Customer]:
    permissions.require(session, ctx, "customers.view")
    query = _filtered(session, ctx, q=q, **filters)
    return list(session.execute(query.order_by(Customer.created_at.desc()).limit(limit)).scalars())


def counts(session: Session, ctx: TenantContext, **filters) -> dict:
    """How many customers per status for the current filters (status itself ignored)."""
    permissions.require(session, ctx, "customers.view")
    filters.pop("lead_status", None)
    query = _filtered(session, ctx, **filters).subquery()
    rows = session.execute(select(query.c.lead_status, func.count()).group_by(query.c.lead_status)).all()
    result = {s: 0 for s in LEAD_STATUSES}
    result.update(dict(rows))
    due = session.execute(select(func.count()).select_from(
        _filtered(session, ctx, follow_up_due=True, **{k: v for k, v in filters.items() if k != "follow_up_due"})
        .subquery())).scalar_one()
    return {"by_status": result, "total": sum(result.values()), "follow_up_due": due, "scope": scope_out(session, ctx)}


def activities(session: Session, ctx: TenantContext, customer_id: str) -> list[dict]:
    customer = get_visible_customer(session, ctx, customer_id)
    contact = permissions.has(session, ctx, "customers.contact")
    rows = session.execute(select(CustomerActivity).where(CustomerActivity.customer_id == customer.id)
                           .order_by(CustomerActivity.created_at.desc(), CustomerActivity.id.desc())).scalars()
    out = []
    for row in rows:
        body = row.body
        if not contact and row.kind in ("note", "call", "message", "visit"):
            body = "(ẩn: vai trò của bạn không xem được nội dung ghi chú)"  # notes may hold contact details
        out.append({"id": row.id, "kind": row.kind, "body": body, "actor_name": row.actor_name,
                    "created_at": row.created_at})
    return out


FIELD_LABELS = {"full_name": "Họ tên", "phone": "Số điện thoại", "email": "Email", "gender": "Giới tính",
                "date_of_birth": "Ngày sinh", "source": "Nguồn", "marketing_consent": "Đồng ý nhận tin",
                "do_not_contact": "Không liên hệ", "notes": "Ghi chú", "lead_status": "Trạng thái",
                "tier": "Phân loại", "interest": "Nhu cầu", "assigned_user_id": "Người phụ trách",
                "branch_id": "Chi nhánh", "next_follow_up_on": "Ngày gọi lại", "consent_updated_at": None,
                "country": "Quốc gia", "language": "Ngôn ngữ", "timezone": "Múi giờ", "campaign": "Chiến dịch"}


def changes(session: Session, ctx: TenantContext, customer_id: str) -> list[dict]:
    """Field-by-field edits of this record (from the change log): who, when, before and after."""
    customer = get_visible_customer(session, ctx, customer_id)
    contact = permissions.has(session, ctx, "customers.contact")
    rows = session.execute(select(ConfigChange).where(
        ConfigChange.organization_id == ctx.organization_id, ConfigChange.entity_type == "customer",
        ConfigChange.entity_id == customer.id,
    ).order_by(ConfigChange.id.desc()).limit(200)).scalars()
    users = {}
    branch_names: dict = {}
    out = []
    for row in rows:
        data = json.loads(row.changes_json or "{}")
        fields = []
        for key, (before, after) in data.items():
            label = FIELD_LABELS.get(key, key)
            if label is None:
                continue
            if not contact and key in ("phone", *CONTACT_FIELDS):
                before, after = ("(ẩn)" if before else None), ("(ẩn)" if after else None)
            if key == "assigned_user_id":
                missing = {x for x in (before, after) if x and x not in users}
                users.update(_names(session, missing))
                before, after = users.get(before, before), users.get(after, after)
            elif key == "branch_id":
                names = branch_names.setdefault("map", dict(session.execute(select(Branch.id, Branch.name).where(
                    Branch.organization_id == ctx.organization_id)).all()))
                before, after = names.get(before, before), names.get(after, after)
            elif key in VALUE_LABELS:
                before, after = VALUE_LABELS[key].get(before, before), VALUE_LABELS[key].get(after, after)
            elif isinstance(after, bool) or isinstance(before, bool):
                before = None if before is None else ("Có" if before else "Không")
                after = None if after is None else ("Có" if after else "Không")
            fields.append({"field": key, "label": label, "before": before, "after": after})
        if fields:
            out.append({"id": row.id, "created_at": row.created_at, "actor_name": row.actor_name,
                        "action": row.action, "fields": fields})
    return out


def export_csv(session: Session, ctx: TenantContext, **filters) -> str:
    """The customer list as CSV (Excel-friendly, UTF-8 with BOM). Same scope and masking as the screen."""
    permissions.require(session, ctx, "customers.view")
    permissions.require(session, ctx, "customers.export")
    items = list(session.execute(_filtered(session, ctx, **filters).order_by(Customer.created_at.desc())
                                 .limit(20000)).scalars())
    rows = to_out(session, ctx, items)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Họ tên", "Số điện thoại", "Email", "Nguồn", "Trạng thái", "Phân loại", "Nhu cầu",
                     "Người phụ trách", "Chi nhánh", "Ngày gọi lại", "Đồng ý nhận tin", "Không liên hệ", "Ngày tạo"])
    for r in rows:
        writer.writerow([
            r["full_name"], r["phone"], r["email"] or "", r["source"], STATUS_LABELS[r["lead_status"]],
            TIER_LABELS[r["tier"]], r["interest"] or "", r["assigned_name"] or "", r["branch_name"] or "",
            r["next_follow_up_on"].isoformat() if r["next_follow_up_on"] else "",
            "Có" if r["marketing_consent"] else "Không", "Có" if r["do_not_contact"] else "",
            r["created_at"].astimezone(timeutil.zone("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y %H:%M"),
        ])
    return "﻿" + buffer.getvalue()


def assignable_users(session: Session, ctx: TenantContext) -> list[dict]:
    """Active staff accounts that can be given customers (for the "người phụ trách" picker)."""
    permissions.require(session, ctx, "customers.view")
    query = (select(User.id, User.full_name, Membership.role, Membership.branch_id)
             .join(Membership, Membership.user_id == User.id)
             .where(Membership.organization_id == ctx.organization_id, Membership.status == "active",
                    User.is_active.is_(True)).order_by(User.full_name))
    if ctx.branch_id:
        query = query.where(or_(Membership.branch_id.is_(None), Membership.branch_id == ctx.branch_id))
    return [{"user_id": uid, "full_name": name, "role": role, "branch_id": branch}
            for uid, name, role, branch in session.execute(query).all()]


def can_contact_for_marketing(customer: Customer) -> bool:
    """Gate for every outbound marketing message or call (Decree 91/2020, PDPL)."""
    return customer.marketing_consent and not customer.do_not_contact
