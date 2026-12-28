"""Customer records over their life (acceptance 2.3, 2.5): codes, duplicates and merging, hiding and restoring,
a new lead for someone already on file.

- **Code**: every customer gets KH000001, KH000002… (unique in the spa, never reused, searchable).
- **Duplicates** (TC-002-04): the phone number is unique, so a second record of one person has another phone.
  Candidates: same email, or same name (accents and case ignored) with the same birthday, or the same name and
  phone numbers that differ in one digit. Listed for people who may approve merges.
- **Merge with approval** (TC-002-04): anyone who edits customers asks ("keep A, merge B, because…"); a person
  with ``customers.merge`` (owner, manager by default), not the one who asked unless owner, approves. Then every
  booking, payment, plan, record, conversation, call… of B moves to A, A's empty details are filled from B, B is
  hidden with a link to A. Both records as they were, and the rows moved, are kept on the request; both care
  histories say what happened. Nothing is deleted.
- **Hide and restore** (TC-002-19): ``customers.delete`` (the owner alone, one record at a time; managers may restore). Never a hard delete: a record without
  any transaction is hidden with a reason; one with bookings, payments or records too, but only with nothing
  ahead (no upcoming booking, no money owed or held). Hidden records are out of lists, search and booking; their
  phone number brings up "hidden record: restore?". Restoring brings it back as it was.
- **Lead already on file** (TC-002-26): a new lead whose phone is an existing customer does not create a second
  record: the lead (name given, source, need, note) is written into that customer's care history, the need is
  kept if they had none, a hidden record is restored. Chat (AI) and the "Khách cũ" dialog both do this.
"""

from __future__ import annotations

import json
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa import timeutil
from spa.db import Base
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    Booking,
    Customer,
    CustomerMergeRequest,
    DocumentCounter,
    FeedbackRequest,
    User,
)
from spa.models.crm import LEAD_SOURCES, TIERS
from spa.services import customers, permissions
from spa.tenancy import TenantContext

STATUS_RANK = {s: i for i, s in enumerate(("declined", "new", "contacted", "follow_up", "booked", "customer"))}
FILLABLE = ("email", "gender", "date_of_birth", "address", "interest", "branch_id", "assigned_user_id", "next_follow_up_on")
SOURCE_LABELS = {"facebook": "Facebook", "zalo": "Zalo", "tiktok": "TikTok", "google": "Google", "website": "website",
                 "referral": "người quen giới thiệu", "walk_in": "khách vãng lai", "phone": "điện thoại", "other": "khác"}


# ------------------------------------------------------------------ codes


def next_code(session: Session, organization_id: str) -> str:
    """One step that adds and reads, so two new customers at the same moment never get the same number."""
    step = update(DocumentCounter).where(
        DocumentCounter.organization_id == organization_id, DocumentCounter.doc_type == "KH", DocumentCounter.year == 0,
    ).values(last_number=DocumentCounter.last_number + 1).returning(DocumentCounter.last_number)
    number = session.execute(step, execution_options={"synchronize_session": False}).scalar_one_or_none()
    if number is None:  # the very first customer
        try:
            with session.begin_nested():
                session.add(DocumentCounter(organization_id=organization_id, doc_type="KH", year=0, last_number=1))
            number = 1
        except IntegrityError:  # somebody else's was first, a moment ago
            number = session.execute(step, execution_options={"synchronize_session": False}).scalar_one()
    return f"KH{number:06d}"


# ------------------------------------------------------------------ helpers


def _user(ctx: TenantContext) -> str | None:
    return ctx.user_id if ctx.user_id not in (None, "system") else None


def _brief(customer: Customer) -> str:
    return f"{customer.code or ''} {customer.full_name} ({customers.mask_phone(customer.phone)})".strip()


def _snapshot(customer: Customer) -> dict:
    out = {}
    for column in Customer.__table__.columns:
        value = getattr(customer, column.name)
        out[column.name] = value.isoformat() if hasattr(value, "isoformat") else value
    return out


def _live(session: Session, ctx: TenantContext, customer_id: str) -> Customer:
    customer = customers.get_visible_customer(session, ctx, customer_id)
    if customer.deleted_at is not None:
        raise Conflict("This customer record is hidden", code="customer_hidden")
    return customer


def _history_counts(session: Session, customer_id: str) -> dict[str, int]:
    """Rows in other tables that point at this customer, per table (activities left out)."""
    out = {}
    for table, column in _customer_columns():
        if table.name == "customer_activities":
            continue
        n = session.execute(select(func.count()).select_from(table).where(column == customer_id)).scalar()
        if n:
            out[table.name] = n
    return out


def _customer_columns():
    for table in Base.metadata.sorted_tables:
        if table.name in ("customers", "customer_merge_requests"):
            continue
        for column in table.columns:
            if any(fk.column.table.name == "customers" for fk in column.foreign_keys):
                yield table, column


# ------------------------------------------------------------------ duplicates


def _digits_apart(a: str, b: str) -> bool:
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b, strict=True)) == 1


def duplicates_of(session: Session, ctx: TenantContext, customer: Customer) -> list[dict]:
    rows = session.execute(select(Customer).where(Customer.organization_id == customer.organization_id,
                                                  Customer.deleted_at.is_(None), Customer.id != customer.id)).scalars()
    name = customers.fold(customer.full_name)
    out = []
    for other in rows:
        reasons = []
        if customer.email and other.email and customer.email.lower() == other.email.lower():
            reasons.append("Trùng email")
        if customers.fold(other.full_name) == name:
            if customer.date_of_birth and customer.date_of_birth == other.date_of_birth:
                reasons.append("Trùng tên và ngày sinh")
            elif _digits_apart(customer.phone, other.phone):
                reasons.append("Trùng tên, số điện thoại khác một chữ số")
        if reasons:
            out.append({"customer": other, "reasons": reasons})
    return out


def duplicate_pairs(session: Session, ctx: TenantContext) -> list[dict]:
    """Every pair of live records that look like one person (for people who approve merges)."""
    permissions.require(session, ctx, "customers.merge")
    rows = list(session.execute(select(Customer).where(Customer.organization_id == ctx.organization_id,
                                                       Customer.deleted_at.is_(None))
                                .order_by(Customer.created_at)).scalars())
    visible = customers.visible_ids(session, ctx, [c.id for c in rows])
    rows = [c for c in rows if c.id in visible]
    pending = {(r.keep_id, r.merge_id) for r in session.execute(select(CustomerMergeRequest).where(
        CustomerMergeRequest.organization_id == ctx.organization_id, CustomerMergeRequest.status == "pending")).scalars()}
    seen, out = set(), []
    by_name: dict[str, list[Customer]] = {}
    for c in rows:
        by_name.setdefault(customers.fold(c.full_name), []).append(c)
    by_email: dict[str, list[Customer]] = {}
    for c in rows:
        if c.email:
            by_email.setdefault(c.email.lower(), []).append(c)
    groups = list(by_name.values()) + list(by_email.values())
    for group in groups:
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                key = tuple(sorted((a.id, b.id)))
                if key in seen:
                    continue
                reasons = [d["reasons"] for d in duplicates_of(session, ctx, a) if d["customer"].id == b.id]
                if reasons:
                    seen.add(key)
                    out.append({"a": a, "b": b, "reasons": reasons[0],
                                "pending": (a.id, b.id) in pending or (b.id, a.id) in pending})
    rendered = customers.to_out(session, ctx, [x for p in out for x in (p["a"], p["b"])])
    by_id = {r["id"]: r for r in rendered}
    return [{"a": by_id[p["a"].id], "b": by_id[p["b"].id], "reasons": p["reasons"], "pending": p["pending"]}
            for p in out]


# ------------------------------------------------------------------ merging


def request_merge(session: Session, ctx: TenantContext, *, keep_id: str, merge_id: str, reason: str | None) -> CustomerMergeRequest:
    ctx = permissions.require(session, ctx, "customers.merge_request")
    if keep_id == merge_id:
        raise InvalidRequest("Choose two different records", code="merge_same_customer")
    keep, merge = _live(session, ctx, keep_id), _live(session, ctx, merge_id)
    reason = (reason or "").strip()[:500]
    if len(reason) < 3:
        raise InvalidRequest("Say why these are the same person", code="merge_reason_required")
    open_one = session.execute(select(CustomerMergeRequest.id).where(
        CustomerMergeRequest.organization_id == ctx.organization_id, CustomerMergeRequest.status == "pending",
        or_(CustomerMergeRequest.keep_id.in_((keep.id, merge.id)), CustomerMergeRequest.merge_id.in_((keep.id, merge.id))))).first()
    if open_one:
        raise Conflict("One of these records already waits for a merge decision", code="merge_pending")
    row = CustomerMergeRequest(organization_id=ctx.organization_id, keep_id=keep.id, merge_id=merge.id, reason=reason,
                               status="pending", requested_by_user_id=_user(ctx))
    session.add(row)
    customers.add_activity(session, ctx, keep, "note", f"Đề nghị gộp hồ sơ {_brief(merge)} vào hồ sơ này: {reason}")
    customers.add_activity(session, ctx, merge, "note", f"Đề nghị gộp hồ sơ này vào {_brief(keep)}: {reason}")
    session.commit()
    return row


def _request(session: Session, ctx: TenantContext, request_id: str) -> CustomerMergeRequest:
    row = session.get(CustomerMergeRequest, request_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Merge request not found", code="merge_request_not_found")
    if row.status != "pending":
        raise Conflict("This request is already decided", code="merge_decided")
    return row


def approve_merge(session: Session, ctx: TenantContext, request_id: str, note: str | None = None) -> CustomerMergeRequest:
    ctx = permissions.require(session, ctx, "customers.merge_approve")
    row = _request(session, ctx, request_id)
    if row.requested_by_user_id == _user(ctx) and ctx.role != "owner":
        raise Forbidden("Someone else approves a merge you asked for", code="merge_self_approval")
    keep, merge = _live(session, ctx, row.keep_id), _live(session, ctx, row.merge_id)
    row.snapshot_json = json.dumps({"keep": _snapshot(keep), "merge": _snapshot(merge)}, ensure_ascii=False, default=str)
    moved = {}
    for table, column in _customer_columns():
        query = update(table).where(column == merge.id)
        if table.name == "feedback_requests":
            # One feedback request per customer, branch and day: a day both had stays with the merged record.
            taken = {(b, d) for b, d in session.execute(select(FeedbackRequest.branch_id, FeedbackRequest.visit_day)
                                                        .where(FeedbackRequest.customer_id == keep.id)).all()}
            ids = [i for i, b, d in session.execute(select(FeedbackRequest.id, FeedbackRequest.branch_id,
                                                           FeedbackRequest.visit_day)
                                                    .where(FeedbackRequest.customer_id == merge.id)).all()
                   if (b, d) not in taken]
            query = update(table).where(table.c.id.in_(ids)) if ids else None
        if query is None:
            continue
        count = session.execute(query.values({column.name: keep.id})).rowcount
        if count:
            moved[table.name] = count
    for field in FILLABLE:
        if getattr(keep, field) in (None, "") and getattr(merge, field) not in (None, ""):
            setattr(keep, field, getattr(merge, field))
    if STATUS_RANK.get(merge.lead_status, 0) > STATUS_RANK.get(keep.lead_status, 0):
        keep.lead_status = merge.lead_status
    if TIERS.index(merge.tier) > TIERS.index(keep.tier):
        keep.tier = merge.tier
    keep.do_not_contact = keep.do_not_contact or merge.do_not_contact  # the safer choice
    if merge.last_activity_at and (keep.last_activity_at is None or merge.last_activity_at > keep.last_activity_at):
        keep.last_activity_at = merge.last_activity_at
    now = timeutil.now()
    merge.merged_into_id = keep.id
    merge.deleted_at = now
    merge.deleted_by_user_id = _user(ctx)
    merge.delete_reason = f"Gộp vào {keep.code}"
    row.status, row.decided_at, row.decided_by_user_id = "approved", now, _user(ctx)
    row.decision_note = (note or "").strip()[:500] or None
    row.moved_json = json.dumps(moved)
    total = sum(moved.values())
    customers.add_activity(session, ctx, keep, "note",
                           f"Đã gộp hồ sơ {_brief(merge)} vào hồ sơ này ({total} mục lịch hẹn, thu tiền, hồ sơ… chuyển sang). "
                           f"Lý do: {row.reason}")
    customers.add_activity(session, ctx, merge, "note", f"Hồ sơ này đã được gộp vào {_brief(keep)}.")
    session.commit()
    return row


def reject_merge(session: Session, ctx: TenantContext, request_id: str, note: str | None) -> CustomerMergeRequest:
    row = _request(session, ctx, request_id)
    own = row.requested_by_user_id == _user(ctx)
    if not own:
        ctx = permissions.require(session, ctx, "customers.merge_reject")
        if not (note or "").strip():
            raise InvalidRequest("Say why the merge is refused", code="merge_reject_reason_required")
    row.status = "cancelled" if own else "rejected"
    row.decided_at, row.decided_by_user_id = timeutil.now(), _user(ctx)
    row.decision_note = (note or "").strip()[:500] or None
    keep = session.get(Customer, row.keep_id)
    customers.add_activity(session, ctx, keep, "note",
                           f"{'Rút' if own else 'Từ chối'} đề nghị gộp hồ sơ {_brief(session.get(Customer, row.merge_id))}"
                           + (f": {row.decision_note}" if row.decision_note else ""))
    session.commit()
    return row


def merge_requests(session: Session, ctx: TenantContext, status: str | None = "pending") -> list[dict]:
    permissions.require(session, ctx, "customers.view")
    query = select(CustomerMergeRequest).where(CustomerMergeRequest.organization_id == ctx.organization_id)
    if status:
        query = query.where(CustomerMergeRequest.status == status)
    rows = list(session.execute(query.order_by(CustomerMergeRequest.requested_at.desc()).limit(200)).scalars())
    ids = {i for r in rows for i in (r.keep_id, r.merge_id)}
    people = {c.id: c for c in session.execute(select(Customer).where(Customer.id.in_(ids))).scalars()} if ids else {}
    seen = customers.visible_ids(session, ctx, people)
    own_only = customers.own_only(session, ctx)  # staff: their own requests, and those between two of their customers
    visible = [r for r in rows if r.keep_id in seen and (
        not own_only or r.merge_id in seen or r.requested_by_user_id == _user(ctx))]
    rendered = {c["id"]: c for c in customers.to_out(session, ctx, list(people.values()))}
    names = dict(session.execute(select(User.id, User.full_name).where(User.id.in_(
        {u for r in visible for u in (r.requested_by_user_id, r.decided_by_user_id) if u}))).all()) if visible else {}
    can_approve = permissions.has(session, ctx, "customers.merge")
    return [{
        "id": r.id, "status": r.status, "reason": r.reason, "keep": rendered[r.keep_id], "merge": rendered[r.merge_id],
        "keep_history": _history_counts(session, r.keep_id) if r.status == "pending" else None,
        "merge_history": _history_counts(session, r.merge_id) if r.status == "pending" else None,
        "requested_by": names.get(r.requested_by_user_id), "requested_at": r.requested_at,
        "decided_by": names.get(r.decided_by_user_id), "decided_at": r.decided_at, "decision_note": r.decision_note,
        "moved": json.loads(r.moved_json) if r.moved_json else None,
        "own": r.requested_by_user_id == _user(ctx),
        "can_approve": can_approve and (r.requested_by_user_id != _user(ctx) or ctx.role == "owner"),
    } for r in visible]


# ------------------------------------------------------------------ hiding and restoring


def hide(session: Session, ctx: TenantContext, customer_id: str, reason: str | None) -> Customer:
    permissions.require(session, ctx, "customers.delete")
    customer = _live(session, ctx, customer_id)
    reason = (reason or "").strip()[:500]
    if len(reason) < 3:
        raise InvalidRequest("Say why the record is removed", code="delete_reason_required")
    now = timeutil.now()
    ahead = session.execute(select(func.count(Booking.id)).where(
        Booking.customer_id == customer.id, Booking.status.in_(("held", "confirmed", "checked_in")),
        Booking.end_at > now)).scalar()
    if ahead:
        raise Conflict("The customer has bookings ahead", code="customer_has_bookings", details={"count": ahead})
    from spa.services import finance  # noqa: PLC0415  (finance imports customers)

    balance = finance.balances(session, ctx.organization_id, [customer.id]).get(customer.id, {}).get("balance", 0)
    if balance:
        raise Conflict("The customer still owes or holds money", code="customer_has_balance",
                       details={"balance_vnd": balance})
    history = _history_counts(session, customer.id)
    customer.deleted_at, customer.deleted_by_user_id, customer.delete_reason = now, _user(ctx), reason
    customers.add_activity(session, ctx, customer, "note",
                           ("Ẩn hồ sơ (đã có lịch sử giao dịch, dữ liệu được giữ)" if history else "Xóa hồ sơ (xóa mềm)")
                           + f": {reason}")
    session.commit()
    return customer


def restore(session: Session, ctx: TenantContext, customer_id: str) -> Customer:
    ctx = permissions.require(session, ctx, "customers.restore")
    customer = customers.get_customer(session, ctx, customer_id, include_hidden=True)
    if not customers.can_see(session, ctx, customer):
        raise NotFound("Customer not found")
    if customer.deleted_at is None:
        raise Conflict("This record is not hidden", code="customer_not_hidden")
    if customer.merged_into_id:
        raise Conflict("Merged records are not restored: their history is in the record kept",
                       code="customer_merged", details={"customer_id": customer.merged_into_id})
    customer.deleted_at = customer.deleted_by_user_id = customer.delete_reason = None
    customers.add_activity(session, ctx, customer, "note", "Phục hồi hồ sơ")
    session.commit()
    return customer


def hidden(session: Session, ctx: TenantContext) -> list[dict]:
    ctx = permissions.require(session, ctx, "customers.restore")
    rows = [c for c in session.execute(select(Customer).where(
        Customer.organization_id == ctx.organization_id, Customer.deleted_at.is_not(None))
        .order_by(Customer.deleted_at.desc()).limit(300)).scalars() if customers.can_see(session, ctx, c)]
    out = customers.to_out(session, ctx, rows)
    names = dict(session.execute(select(User.id, User.full_name).where(
        User.id.in_({c.deleted_by_user_id for c in rows if c.deleted_by_user_id}))).all()) if rows else {}
    codes = dict(session.execute(select(Customer.id, Customer.code).where(
        Customer.id.in_({c.merged_into_id for c in rows if c.merged_into_id}))).all()) if rows else {}
    for row, c in zip(out, rows, strict=True):
        row.update(deleted_at=c.deleted_at, delete_reason=c.delete_reason, deleted_by=names.get(c.deleted_by_user_id),
                   merged_into_id=c.merged_into_id, merged_into_code=codes.get(c.merged_into_id),
                   history=_history_counts(session, c.id))
    return out


# ------------------------------------------------------------------ a lead for someone on file


def record_lead(session: Session, ctx: TenantContext, customer: Customer, *, full_name: str | None = None,
                source: str | None = None, interest: str | None = None, note: str | None = None) -> Customer:
    """A new lead with the phone of an existing record: written into that record, no second one made."""
    if source is not None and source not in LEAD_SOURCES:
        raise InvalidRequest("Unknown source", code="invalid_source")
    if customer.merged_into_id:
        customer = session.get(Customer, customer.merged_into_id)
    restored = customer.deleted_at is not None
    if restored:
        customer.deleted_at = customer.deleted_by_user_id = customer.delete_reason = None
    interest = (interest or "").strip()[:200] or None
    parts = [f"Lead mới từ {SOURCE_LABELS.get(source or 'other', source)}"]
    given = (full_name or "").strip()
    if given and customers.fold(given) != customers.fold(customer.full_name):
        parts.append(f"xưng tên «{given[:200]}»")
    if interest:
        parts.append(f"quan tâm: {interest}")
    if note and note.strip():
        parts.append(note.strip()[:500])
    if restored:
        parts.append("hồ sơ đang ẩn được phục hồi")
    if interest and not customer.interest:
        customer.interest = interest
    if customer.lead_status == "declined":
        customer.lead_status = "new"  # asked again: back to the pipeline
    customers.add_activity(session, ctx, customer, "note", "; ".join(parts) + ".")
    session.commit()
    return customer


def record_lead_api(session: Session, ctx: TenantContext, customer_id: str, **fields) -> Customer:
    ctx = permissions.require(session, ctx, "customers.add")
    # Another branch's customer too: the front desk only saw a masked "Khách cũ", the lead still goes to them.
    customer = customers.get_customer(session, ctx, customer_id, include_hidden=True)
    if customer.assigned_user_id is None and customers.own_only(session, ctx):
        customer.assigned_user_id = ctx.user_id  # nobody's: whoever wrote the lead down looks after them
    return record_lead(session, ctx, customer, **fields)
