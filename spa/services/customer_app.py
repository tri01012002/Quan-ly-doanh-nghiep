"""The customers' app (PWA): sign-in by SMS code, consent, the catalogue, the customer's own packages and
bookings, booking and cancelling within the spa's rules.

Everything a customer does goes through here with an ``AppCustomer`` (their account and customer record);
nothing reaches another customer's data. Bookings use the same engine as the front desk (shifts, skills,
rooms, no double booking) under a system context, channel ``app``.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound, TooManyRequests, Unauthorized
from spa.models import (
    Booking,
    Branch,
    Customer,
    CustomerAppAccount,
    CustomerAppSetting,
    CustomerOtp,
    Employee,
    Organization,
    Payment,
    RecordFollowUp,
    Service,
    TreatmentPlan,
)
from spa.models.booking import ACTIVE_STATUSES
from spa.models.customer_app import CONSENT_VERSION
from spa.security import issue_token
from spa.services import bookings, customers, finance, packages, permissions, sms
from spa.tenancy import TenantContext

SIGNUP_MINUTES = 15


@dataclass
class AppCustomer:
    account: CustomerAppAccount
    customer: Customer

    @property
    def organization_id(self) -> str:
        return self.customer.organization_id


def system_context(organization_id: str) -> TenantContext:
    """Acts for the app inside the booking engine (like the chat assistant): front-desk rights, no user."""
    return TenantContext(user_id=None, organization_id=organization_id, role="receptionist")


# ------------------------------------------------------------------ settings (owner)


def settings_for(session: Session, organization_id: str) -> CustomerAppSetting:
    row = session.execute(select(CustomerAppSetting).where(
        CustomerAppSetting.organization_id == organization_id)).scalar_one_or_none()
    return row or CustomerAppSetting(organization_id=organization_id, enabled=False, cancel_cutoff_hours=3,
                                     max_upcoming_bookings=3)


def update_settings(session: Session, ctx: TenantContext, **fields) -> CustomerAppSetting:
    ctx = permissions.require(session, ctx, "customer_app.configure")
    row = settings_for(session, ctx.organization_id)
    for key, value in fields.items():
        if value is not None:
            setattr(row, key, value)
    row.updated_at = timeutil.now()
    session.add(row)
    session.commit()
    return row


def app_stats(session: Session, ctx: TenantContext) -> dict:
    ctx = permissions.require(session, ctx, "customer_app.view")
    accounts = session.execute(select(func.count()).select_from(CustomerAppAccount).where(
        CustomerAppAccount.organization_id == ctx.organization_id, CustomerAppAccount.closed_at.is_(None))).scalar_one()
    since = timeutil.now() - timedelta(days=30)
    booked = session.execute(select(func.count()).select_from(Booking).where(
        Booking.organization_id == ctx.organization_id, Booking.channel == "app", Booking.created_at >= since)).scalar_one()
    return {"accounts": accounts, "bookings_30_days": booked}


def _organization(session: Session, organization_id: str) -> tuple[Organization, CustomerAppSetting]:
    org = session.get(Organization, organization_id)
    if org is None or org.status != "active":
        raise NotFound("Spa not found", code="spa_not_found")
    setting = settings_for(session, org.id)
    if not setting.enabled:
        raise Forbidden("This spa's app is not open", code="app_disabled")
    return org, setting


# ------------------------------------------------------------------ public information


def public_info(session: Session, organization_id: str) -> dict:
    org, setting = _organization(session, organization_id)
    branches = session.execute(select(Branch).where(Branch.organization_id == org.id, Branch.is_active.is_(True))
                               .order_by(Branch.name)).scalars().all()
    return {
        "name": org.name,
        "branches": [{"id": b.id, "name": b.name, "address": b.address, "phone": b.phone,
                      "timezone": b.timezone} for b in branches],
        "cancel_cutoff_hours": setting.cancel_cutoff_hours,
        "max_upcoming_bookings": setting.max_upcoming_bookings,
        "consent_version": CONSENT_VERSION,
    }


def catalog(session: Session, organization_id: str) -> dict:
    _organization(session, organization_id)
    services = session.execute(select(Service).where(Service.organization_id == organization_id,
                                                     Service.is_active.is_(True))
                               .order_by(Service.category, Service.name)).scalars().all()
    ctx = system_context(organization_id)
    return {
        "services": [{"id": s.id, "name": s.name, "category": s.category, "description": s.description,
                      "duration_minutes": s.duration_minutes, "price_vnd": s.price_vnd, "price_varies": s.price_varies} for s in services],
        "packages": [{k: p[k] for k in ("id", "name", "description", "price_vnd", "valid_days", "items", "sessions",
                                        "list_value_vnd", "saving_vnd")}
                     for p in packages.list_packages(session, ctx)],
    }


# ------------------------------------------------------------------ sign-in by SMS code


def _code_hash(organization_id: str, phone: str, code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"{organization_id}:{phone}:{code}".encode(), hashlib.sha256).hexdigest()


def _count(session: Session, *conditions) -> int:
    return session.execute(select(func.count()).select_from(CustomerOtp).where(*conditions)).scalar_one()


def request_code(session: Session, organization_id: str, raw_phone: str, ip: str | None) -> dict:
    """Send a 6-digit sign-in code by SMS. Limited per phone and per address so it cannot be used to spam."""
    org, _ = _organization(session, organization_id)
    phone = customers.normalize_phone(raw_phone)
    now = timeutil.now()
    if (_count(session, CustomerOtp.organization_id == org.id, CustomerOtp.phone == phone,
               CustomerOtp.created_at > now - timedelta(minutes=15)) >= settings.OTP_MAX_PER_PHONE_15_MIN
            or _count(session, CustomerOtp.organization_id == org.id, CustomerOtp.phone == phone,
                      CustomerOtp.created_at > now - timedelta(days=1)) >= settings.OTP_MAX_PER_PHONE_DAY
            or (ip and _count(session, CustomerOtp.ip == ip,
                              CustomerOtp.created_at > now - timedelta(hours=1)) >= settings.OTP_MAX_PER_IP_HOUR)):
        raise TooManyRequests("Too many codes requested, try again later", code="otp_rate_limited")
    code = f"{secrets.randbelow(1_000_000):06d}"
    session.add(CustomerOtp(organization_id=org.id, phone=phone, code_hash=_code_hash(org.id, phone, code), ip=ip,
                            created_at=now, expires_at=now + timedelta(minutes=settings.OTP_VALID_MINUTES)))
    session.commit()
    sent = sms.send(phone, f"{code} la ma dang nhap app {org.name}. Ma het han sau {settings.OTP_VALID_MINUTES} phut. "
                           f"Khong chia se ma nay cho ai.")
    out = {"phone": phone, "expires_in_minutes": settings.OTP_VALID_MINUTES}
    if not sent:  # development without an SMS provider: the app shows the code so it can be tried
        out["dev_code"] = code
    return out


def prune_codes(session: Session) -> None:
    """Sign-in codes are only needed for the rate limits: drop them after two days."""
    from sqlalchemy import delete

    session.execute(delete(CustomerOtp).where(CustomerOtp.created_at < timeutil.now() - timedelta(days=2)))
    session.commit()


def _account(session: Session, customer_id: str) -> CustomerAppAccount | None:
    return session.execute(select(CustomerAppAccount).where(
        CustomerAppAccount.customer_id == customer_id)).scalar_one_or_none()


def _customer_token(account: CustomerAppAccount) -> str:
    return issue_token(account.id, version=account.token_version, purpose="customer",
                       minutes=settings.CUSTOMER_TOKEN_DAYS * 24 * 60)


def verify_code(session: Session, organization_id: str, raw_phone: str, code: str) -> dict:
    """Check the code. Returns ``{token}`` for a customer who already agreed to the terms, otherwise
    ``{signup_token, full_name}``: they confirm their name and agree first (``sign_up``)."""
    org, _ = _organization(session, organization_id)
    phone = customers.normalize_phone(raw_phone)
    now = timeutil.now()
    otp = session.execute(select(CustomerOtp).where(
        CustomerOtp.organization_id == org.id, CustomerOtp.phone == phone, CustomerOtp.used_at.is_(None),
        CustomerOtp.expires_at > now).order_by(CustomerOtp.created_at.desc()).limit(1)).scalar_one_or_none()
    if otp is None or otp.attempts >= settings.OTP_MAX_ATTEMPTS:
        raise Unauthorized("The code has expired, ask for a new one", code="otp_expired")
    if not hmac.compare_digest(otp.code_hash, _code_hash(org.id, phone, (code or "").strip())):
        otp.attempts += 1
        session.commit()
        raise Unauthorized("Wrong code", code="otp_wrong",
                           details={"attempts_left": max(settings.OTP_MAX_ATTEMPTS - otp.attempts, 0)})
    otp.used_at = now
    customer = session.execute(select(Customer).where(Customer.organization_id == org.id,
                                                      Customer.phone == phone)).scalar_one_or_none()
    account = _account(session, customer.id) if customer else None
    if account is not None and account.closed_at is None and account.consent_version >= CONSENT_VERSION:
        account.last_login_at = now
        session.commit()
        return {"token": _customer_token(account)}
    session.commit()
    signup = issue_token(f"{org.id}:{phone}", purpose="customer_signup", minutes=SIGNUP_MINUTES)
    return {"signup_token": signup, "full_name": customer.full_name if customer else None}


def sign_up(session: Session, claims: dict, *, full_name: str, consent: bool, health_consent: bool) -> dict:
    """After the code: confirm the name and agree to the data-processing terms (required), and optionally to
    the handling of health information. Links the phone to the existing customer record, or creates one."""
    if claims.get("purpose") != "customer_signup":
        raise Unauthorized("Invalid or expired token")
    if not consent:
        raise InvalidRequest("You must agree to the terms to use the app", code="consent_required")
    organization_id, phone = str(claims.get("sub", "")).split(":", 1)
    _organization(session, organization_id)
    full_name = (full_name or "").strip()[:200]
    if not full_name:
        raise InvalidRequest("Enter your name", code="name_required")
    now = timeutil.now()
    customer = session.execute(select(Customer).where(Customer.organization_id == organization_id,
                                                      Customer.phone == phone)).scalar_one_or_none()
    if customer is None:
        customer = Customer(organization_id=organization_id, full_name=full_name, phone=phone, source="website")
        session.add(customer)
        session.flush()
    account = _account(session, customer.id)
    if account is None:
        account = CustomerAppAccount(organization_id=organization_id, customer_id=customer.id, token_version=0,
                                     consent_version=CONSENT_VERSION, consent_at=now)
        session.add(account)
    account.consent_version = CONSENT_VERSION
    account.consent_at = now
    account.health_consent_at = now if health_consent else None
    account.closed_at = None
    account.last_login_at = now
    session.commit()
    return {"token": _customer_token(account)}


def from_claims(session: Session, claims: dict) -> AppCustomer:
    """The customer behind an app token, refused once they signed out everywhere or closed the account."""
    if claims.get("purpose") != "customer":
        raise Unauthorized("Invalid or expired token")
    account = session.get(CustomerAppAccount, str(claims.get("sub", "")))
    if account is None or account.closed_at is not None or int(claims.get("ver", -1)) != account.token_version:
        raise Unauthorized("Please sign in again", code="session_ended")
    customer = session.get(Customer, account.customer_id)
    _organization(session, customer.organization_id)
    return AppCustomer(account=account, customer=customer)


def profile(me: AppCustomer) -> dict:
    c = me.customer
    return {"full_name": c.full_name, "phone": c.phone, "email": c.email,
            "consent_at": me.account.consent_at, "health_consent": me.account.health_consent_at is not None}


def update_profile(session: Session, me: AppCustomer, *, full_name: str | None = None, email: str | None = None,
                   health_consent: bool | None = None) -> dict:
    if full_name is not None and full_name.strip():
        me.customer.full_name = full_name.strip()[:200]
    if email is not None:
        me.customer.email = email.strip()[:254] or None
    if health_consent is not None:
        me.account.health_consent_at = timeutil.now() if health_consent else None
    session.commit()
    return profile(me)


def sign_out_everywhere(session: Session, me: AppCustomer) -> None:
    me.account.token_version += 1
    session.commit()


def close_account(session: Session, me: AppCustomer) -> None:
    """The customer withdraws consent and closes their app account: every session ends. Their visits and
    payments stay with the spa (accounting records must be kept); the owner handles a full erasure request."""
    me.account.closed_at = timeutil.now()
    me.account.token_version += 1
    session.commit()


# ------------------------------------------------------------------ packages and bookings


def my_packages(session: Session, me: AppCustomer) -> list[dict]:
    ctx = system_context(me.organization_id)
    rows = packages.sessions_left(session, ctx, me.customer.id)
    return [{k: r[k] for k in ("plan_id", "package_id", "title", "is_package", "service_id", "service_name", "total", "left",
                               "expires_on", "expired")} for r in rows]


def my_treatments(session: Session, me: AppCustomer) -> dict:
    """The customer's own treatment plans (phác đồ): steps, what is done, what is paid, follow-up visits due.

    Health information: only with their separate consent. Staff notes, discounts and drafts never sent to them are left
    out; sold packages are in ``my_packages``."""
    if me.account.health_consent_at is None:
        raise Forbidden("Allow the use of your health information first", code="health_consent_required")
    plans = session.execute(select(TreatmentPlan).where(
        TreatmentPlan.organization_id == me.organization_id, TreatmentPlan.customer_id == me.customer.id,
        TreatmentPlan.package_id.is_(None),
        or_(TreatmentPlan.status.in_(("accepted", "completed")),
            and_(TreatmentPlan.status == "draft", TreatmentPlan.sent_at.is_not(None))))
        .order_by(TreatmentPlan.created_at.desc()).limit(30)).scalars().all()
    zones = dict(session.execute(select(Branch.id, Branch.timezone).where(Branch.id.in_({p.branch_id for p in plans}))).all())
    paid: dict[str, list[dict]] = {}
    for p in session.execute(select(Payment).where(Payment.plan_id.in_([p.id for p in plans]), Payment.voided_at.is_(None))
                             .order_by(Payment.received_at.desc())).scalars():
        paid.setdefault(p.plan_id, []).append({"receipt_no": p.receipt_no, "at": p.received_at, "method": p.method,
                                               "amount_vnd": p.amount_vnd * (1 if p.kind == "payment" else -1)})
    out = []
    for plan in plans:
        today = timeutil.local_today(zones[plan.branch_id])
        data = finance.plans_data(session, [plan], today)[plan.id]
        full = finance.plan_out(session, plan, data)
        started = {i.id: i.started_at is not None for i in data["items"]}
        steps = [{"id": i["id"], "name": i["description"] or i["service_name"], "service_name": i["service_name"],
                  "tooth": i["tooth"], "quantity": i["quantity"], "amount_vnd": i["amount_vnd"], "done_at": i["done_at"],
                  "staff_name": i["employee_name"] if i["status"] == "done" else None,
                  "status": "done" if i["status"] == "done" else "doing" if started[i["id"]] else "next"}
                 for i in full["items"] if i["status"] != "cancelled"]
        quote = plan.status == "draft"
        out.append({
            "id": plan.id, "title": plan.title, "doctor_name": full["doctor_name"], "status": "quote" if quote else plan.status,
            "started_at": plan.accepted_at, "valid_until": plan.valid_until if quote else None,
            "expired": bool(quote and plan.valid_until and plan.valid_until < today), "steps": steps,
            "installments": [{k: i[k] for k in ("due_day", "amount_vnd", "note")} for i in full["installments"]],
            "payments": paid.get(plan.id, []),
            **{k: full[k] for k in ("value_vnd", "paid_vnd", "remaining_vnd", "overdue_vnd", "next_due")},
        })
    visits = session.execute(select(RecordFollowUp.due_on).where(
        RecordFollowUp.customer_id == me.customer.id, RecordFollowUp.status.in_(("scheduled", "reminded")))
        .order_by(RecordFollowUp.due_on).limit(5)).scalars().all()
    return {"plans": out, "follow_ups": [{"due_on": d} for d in visits]}


def _branch(session: Session, me: AppCustomer, branch_id: str) -> Branch:
    branch = session.get(Branch, branch_id)
    if branch is None or branch.organization_id != me.organization_id or not branch.is_active:
        raise NotFound("Branch not found")
    return branch


def availability(session: Session, me: AppCustomer, *, branch_id: str, service_id: str, day: date) -> list[dict]:
    """Free start times; each with the staff who could take it (first names, so the customer may choose)."""
    _branch(session, me, branch_id)
    slots = bookings.find_slots(session, system_context(me.organization_id), branch_id=branch_id,
                                service_id=service_id, day=day, customer_id=me.customer.id)
    return [{"start_at": s["start_at"], "end_at": s["end_at"], "staff": s["employees"]} for s in slots]


def _upcoming(session: Session, me: AppCustomer) -> int:
    return session.execute(select(func.count()).select_from(Booking).where(
        Booking.customer_id == me.customer.id, Booking.status.in_(ACTIVE_STATUSES),
        Booking.start_at > timeutil.now())).scalar_one()


def book(session: Session, me: AppCustomer, *, branch_id: str, service_id: str, start_at: datetime,
         employee_id: str | None, note: str | None, idempotency_key: str) -> Booking:
    _branch(session, me, branch_id)
    setting = settings_for(session, me.organization_id)
    if _upcoming(session, me) >= setting.max_upcoming_bookings:
        raise Conflict("You already have the most upcoming bookings allowed", code="too_many_upcoming",
                       details={"max": setting.max_upcoming_bookings})
    booking, _ = bookings.create_booking(
        session, system_context(me.organization_id), branch_id=branch_id, customer_id=me.customer.id,
        service_id=service_id, start_at=start_at, employee_id=employee_id, channel="app",
        note=(note or "").strip()[:500] or None, idempotency_key=f"app:{me.account.id}:{idempotency_key}")
    return booking


def _own(session: Session, me: AppCustomer, booking_id: str) -> Booking:
    booking = session.get(Booking, booking_id)
    if booking is None or booking.customer_id != me.customer.id:
        raise NotFound("Booking not found")
    return booking


def _check_cutoff(session: Session, me: AppCustomer, booking: Booking) -> None:
    hours = settings_for(session, me.organization_id).cancel_cutoff_hours
    if booking.start_at - timeutil.now() < timedelta(hours=hours):
        raise Conflict(f"Changes are only possible until {hours} hours before the appointment; please call the spa",
                       code="too_late_to_change", details={"hours": hours})


def cancel(session: Session, me: AppCustomer, booking_id: str, reason: str | None) -> Booking:
    booking = _own(session, me, booking_id)
    _check_cutoff(session, me, booking)
    return bookings.cancel(session, system_context(me.organization_id), booking.id,
                           reason=("Khách hủy trên app" + (f": {reason.strip()[:200]}" if reason and reason.strip() else "")),
                           expected_version=booking.version)


def reschedule(session: Session, me: AppCustomer, booking_id: str, *, start_at: datetime,
               employee_id: str | None) -> Booking:
    booking = _own(session, me, booking_id)
    _check_cutoff(session, me, booking)
    return bookings.reschedule(session, system_context(me.organization_id), booking.id,
                               expected_version=booking.version, start_at=start_at, employee_id=employee_id)


def my_bookings(session: Session, me: AppCustomer) -> list[dict]:
    rows = session.execute(select(Booking).where(Booking.customer_id == me.customer.id)
                           .order_by(Booking.start_at.desc()).limit(100)).scalars().all()
    services = dict(session.execute(select(Service.id, Service.name).where(
        Service.id.in_({b.service_id for b in rows}))).all()) if rows else {}
    staff = dict(session.execute(select(Employee.id, Employee.full_name).where(
        Employee.id.in_({b.employee_id for b in rows}))).all()) if rows else {}
    branches = dict(session.execute(select(Branch.id, Branch.name).where(
        Branch.id.in_({b.branch_id for b in rows}))).all()) if rows else {}
    hours = settings_for(session, me.organization_id).cancel_cutoff_hours
    now = timeutil.now()
    out = []
    for b in rows:
        status = bookings.effective_status(b, now)
        out.append({
            "id": b.id, "branch_id": b.branch_id, "branch_name": branches.get(b.branch_id), "service_id": b.service_id,
            "service_name": services.get(b.service_id), "staff_name": staff.get(b.employee_id),
            "start_at": b.start_at, "end_at": b.end_at, "status": status, "price_vnd": b.price_vnd,
            "can_change": status in ("held", "confirmed") and b.start_at - now >= timedelta(hours=hours),
        })
    return out
