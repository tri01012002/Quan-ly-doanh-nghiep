"""Acceptance and handover (test sheet Điều 8, 13, 15, 16, 17): defects, change requests, handover items, incidents and
the acceptance of each module, with what may follow what enforced here and every step kept.

* A defect is closed only after a retest that passed; found again, it is reopened and counted.
* A change request cannot be started before it is approved, and approving needs its reason, impact, cost and schedule.
* An acceptance is pass or fail with evidence, never just "done".
"""

from __future__ import annotations

import json
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Membership, Ticket, TicketEvent, User
from spa.models.operations import SEVERITIES, TICKET_KINDS
from spa.services import automation, permissions
from spa.tenancy import TenantContext

KINDS = {
    "bug": {"label": "Lỗi", "prefix": "LOI", "first": "open", "details": ("steps", "expected", "found_in", "fixed_in"),
            "flow": {"open": ("fixing",), "fixing": ("retest",), "retest": ("closed", "fixing"), "closed": ("fixing",)}},
    "change": {"label": "Yêu cầu thay đổi", "prefix": "CR", "first": "draft",
               "details": ("reason", "impact", "schedule", "cost_vnd", "version"),
               "flow": {"draft": ("pending",), "pending": ("approved", "rejected", "draft"), "approved": ("doing",),
                        "doing": ("done",), "rejected": ("draft",), "done": ()}},
    "handover": {"label": "Bàn giao", "prefix": "BG", "first": "waiting", "details": ("category", "location", "holder", "expires"),
                 "flow": {"waiting": ("delivered",), "delivered": ("verified", "waiting"), "verified": ("revoked",),
                          "revoked": ("waiting",)}},
    "incident": {"label": "Sự cố", "prefix": "SC", "first": "open", "details": ("data_affected", "action", "cause"),
                 "flow": {"open": ("handling",), "handling": ("resolved",), "resolved": ("closed", "handling"), "closed": ()}},
    "acceptance": {"label": "Nghiệm thu", "prefix": "NT", "first": "todo", "details": ("criteria", "version", "evidence"),
                   "flow": {"todo": ("passed", "failed"), "failed": ("todo", "passed"), "passed": ("todo",)}},
}
STATUS_LABELS = {
    "open": "Mới", "fixing": "Đang sửa", "retest": "Chờ kiểm tra lại", "closed": "Đã đóng", "draft": "Nháp",
    "pending": "Chờ duyệt", "approved": "Đã duyệt", "rejected": "Từ chối", "doing": "Đang triển khai", "done": "Đã triển khai",
    "waiting": "Chưa bàn giao", "delivered": "Đã giao, chờ xác nhận", "verified": "Đã xác nhận", "revoked": "Đã thu hồi",
    "handling": "Đang xử lý", "resolved": "Đã khắc phục", "todo": "Chưa kiểm tra", "passed": "Đạt", "failed": "Không đạt",
}
FINAL = ("closed", "done", "verified", "passed", "rejected", "revoked")
# Moves that need a sentence saying why or with what result.
NOTE_NEEDED = {("retest", "closed"), ("retest", "fixing"), ("closed", "fixing"), ("pending", "rejected"),
               ("handling", "resolved"), ("todo", "failed"), ("verified", "revoked"), ("passed", "todo")}
# Decisions that need "tickets.approve".
DECISIONS = {"change": ("approved", "rejected"), "acceptance": ("passed", "failed"), "handover": ("verified",)}


def _get(session: Session, ctx: TenantContext, ticket_id: str) -> Ticket:
    permissions.require(session, ctx, "tickets.manage")
    ticket = session.get(Ticket, ticket_id)
    if ticket is None or ticket.organization_id != ctx.organization_id:
        raise NotFound("Ticket not found", code="ticket_not_found")
    return ticket


def _event(session: Session, ctx: TenantContext, ticket: Ticket, before: str | None, after: str | None, note: str | None) -> None:
    session.flush()
    seq = session.execute(select(func.coalesce(func.max(TicketEvent.seq), 0)).where(
        TicketEvent.ticket_id == ticket.id)).scalar_one() + 1
    session.add(TicketEvent(ticket_id=ticket.id, seq=seq, from_status=before, to_status=after,
                            note=(note or "").strip()[:1000] or None, user_id=ctx.user_id))
    ticket.updated_at = timeutil.now()


def _check(session: Session, ctx: TenantContext, kind: str, fields: dict) -> dict:
    if "title" in fields:
        fields["title"] = (fields["title"] or "").strip()[:300]
        if not fields["title"]:
            raise InvalidRequest("Give it a title", code="ticket_title")
    if fields.get("severity") and fields["severity"] not in SEVERITIES:
        raise InvalidRequest("Unknown severity", code="ticket_severity")
    if fields.get("owner_user_id") and session.execute(select(Membership.id).where(
            Membership.organization_id == ctx.organization_id, Membership.user_id == fields["owner_user_id"],
            Membership.status == "active")).first() is None:
        raise InvalidRequest("Unknown person", code="ticket_owner")
    if "details" in fields:
        raw = fields.pop("details") or {}
        details = {k: raw[k] for k in KINDS[kind]["details"] if raw.get(k) not in (None, "")}
        if "cost_vnd" in details:
            try:
                details["cost_vnd"] = int(details["cost_vnd"])
            except (TypeError, ValueError):
                raise InvalidRequest("Cost must be a number", code="ticket_cost") from None
            if details["cost_vnd"] < 0:
                raise InvalidRequest("Cost must be a number", code="ticket_cost")
        fields["details_json"] = json.dumps({k: v if isinstance(v, int) else str(v)[:2000] for k, v in details.items()},
                                            ensure_ascii=False)
    return fields


def create(session: Session, ctx: TenantContext, *, kind: str, title: str, **fields) -> dict:
    permissions.require(session, ctx, "tickets.manage")
    if kind not in TICKET_KINDS:
        raise InvalidRequest("Unknown kind", code="ticket_kind")
    fields = _check(session, ctx, kind, {"title": title, **{k: v for k, v in fields.items() if v is not None}})
    if kind in ("bug", "incident") and not fields.get("severity"):
        raise InvalidRequest("Pick how serious it is", code="ticket_severity")
    prefix = KINDS[kind]["prefix"] + "-"
    last = session.execute(select(func.max(Ticket.code)).where(
        Ticket.organization_id == ctx.organization_id, Ticket.code.like(f"{prefix}%"))).scalar()
    ticket = Ticket(organization_id=ctx.organization_id, kind=kind, status=KINDS[kind]["first"],
                    code=f"{prefix}{int(last[len(prefix):]) + 1 if last else 1:04d}", created_by_user_id=ctx.user_id, **fields)
    session.add(ticket)
    _event(session, ctx, ticket, None, ticket.status, None)
    if kind == "incident":
        automation.notify(session, ctx.organization_id, automation.people(session, ctx.organization_id, ("owner", "manager"))
                          | {ticket.owner_user_id}, f"Sự cố mới: {ticket.title}", ticket.description[:300])
    elif ticket.owner_user_id and ticket.owner_user_id != ctx.user_id:
        automation.notify(session, ctx.organization_id, {ticket.owner_user_id}, f"{ticket.code}: {ticket.title}", "Bạn được giao mục này.")
    session.commit()
    return out(session, ctx, ticket.id)


def update(session: Session, ctx: TenantContext, ticket_id: str, **fields) -> dict:
    ticket = _get(session, ctx, ticket_id)
    if ticket.kind == "change" and ticket.status not in ("draft", "pending"):
        raise Conflict("What was approved is not edited: write another request", code="ticket_locked")
    fields = _check(session, ctx, ticket.kind, fields)
    changed = [k for k, v in fields.items() if getattr(ticket, k) != v]
    for key in changed:
        setattr(ticket, key, fields[key])
    if changed:
        if ticket.kind == "change" and ticket.status == "pending" and set(changed) - {"owner_user_id", "deadline"}:
            _event(session, ctx, ticket, "pending", "draft", "Nội dung đổi khi đang chờ duyệt: gửi duyệt lại")
            ticket.status = "draft"
        else:
            _event(session, ctx, ticket, None, None, "Sửa: " + ", ".join(k.replace("details_json", "chi tiết") for k in changed))
    session.commit()
    return out(session, ctx, ticket.id)


def move(session: Session, ctx: TenantContext, ticket_id: str, status: str, note: str | None = None) -> dict:
    ticket = _get(session, ctx, ticket_id)
    flow = KINDS[ticket.kind]["flow"]
    if status not in flow.get(ticket.status, ()):
        raise Conflict("Not allowed from here", code="ticket_transition", details={
            "from": STATUS_LABELS[ticket.status], "allowed": [STATUS_LABELS[s] for s in flow.get(ticket.status, ())]})
    note = (note or "").strip() or None
    if (ticket.status, status) in NOTE_NEEDED and not note:
        raise InvalidRequest("Write the result or the reason", code="ticket_note_required")
    details = json.loads(ticket.details_json)
    if status in DECISIONS.get(ticket.kind, ()):
        permissions.require(session, ctx, "tickets.approve")
    if ticket.kind == "change" and status == "pending":
        missing = [k for k in ("reason", "impact", "schedule", "cost_vnd") if k not in details]
        if missing:
            raise InvalidRequest("Reason, impact, schedule and cost are needed", code="ticket_change_incomplete",
                                 details={"missing": missing})
    if ticket.kind == "change" and status == "approved":
        if ticket.created_by_user_id == ctx.user_id and ctx.role != "owner":
            raise Forbidden("Someone else must approve your request", code="ticket_self_approval")
        ticket.approved_by_user_id, ticket.approved_at = ctx.user_id, timeutil.now()
    if ticket.kind == "acceptance" and status == "passed":
        if not details.get("evidence"):
            raise InvalidRequest("Add the evidence first", code="ticket_evidence")
        ticket.approved_by_user_id, ticket.approved_at = ctx.user_id, timeutil.now()
    if (ticket.status, status) == ("closed", "fixing"):
        ticket.reopened += 1
    _event(session, ctx, ticket, ticket.status, status, note)
    ticket.status = status
    session.commit()
    return out(session, ctx, ticket.id)


def _row(ticket: Ticket, names: dict, today: date) -> dict:
    keys = ("id", "code", "kind", "title", "description", "module", "clause", "severity", "status", "owner_user_id",
            "deadline", "reopened", "approved_at", "created_at", "updated_at")
    return {**{k: getattr(ticket, k) for k in keys}, "status_label": STATUS_LABELS[ticket.status],
            "owner_name": names.get(ticket.owner_user_id), "created_by": names.get(ticket.created_by_user_id),
            "approved_by": names.get(ticket.approved_by_user_id), "details": json.loads(ticket.details_json),
            "late": bool(ticket.deadline and ticket.deadline < today and ticket.status not in FINAL),
            "next": [{"status": s, "label": STATUS_LABELS[s], "note_required": (ticket.status, s) in NOTE_NEEDED}
                     for s in KINDS[ticket.kind]["flow"].get(ticket.status, ())]}


def _names(session: Session, ctx: TenantContext) -> dict[str, str]:
    return dict(session.execute(select(User.id, User.full_name).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == ctx.organization_id)).all())


def listing(session: Session, ctx: TenantContext, kind: str) -> dict:
    ctx = permissions.require(session, ctx, "tickets.view")
    if kind not in TICKET_KINDS:
        raise InvalidRequest("Unknown kind", code="ticket_kind")
    rows = session.execute(select(Ticket).where(Ticket.organization_id == ctx.organization_id, Ticket.kind == kind)
                           .order_by(Ticket.code.desc())).scalars().all()
    names, today = _names(session, ctx), timeutil.local_today("Asia/Ho_Chi_Minh")
    items = [_row(t, names, today) for t in rows]
    if kind in ("acceptance", "handover"):  # a checklist reads from the top
        items.reverse()
    items.sort(key=lambda t: t["status"] in FINAL)
    by_kind = {k: {"total": 0, "open": 0} for k in TICKET_KINDS}
    for k, status, n in session.execute(select(Ticket.kind, Ticket.status, func.count()).where(
            Ticket.organization_id == ctx.organization_id).group_by(Ticket.kind, Ticket.status)):
        by_kind[k]["total"] += n
        by_kind[k]["open"] += 0 if status in FINAL else n
    return {"items": items, "kinds": {k: {"label": v["label"], "details": v["details"], **by_kind[k]} for k, v in KINDS.items()},
            "people": [{"user_id": k, "full_name": v} for k, v in sorted(names.items(), key=lambda x: x[1])],
            "can_approve": permissions.has(session, ctx, "tickets.approve")}


def out(session: Session, ctx: TenantContext, ticket_id: str) -> dict:
    ticket = _get(session, ctx, ticket_id)
    names = _names(session, ctx)
    events = session.execute(select(TicketEvent).where(TicketEvent.ticket_id == ticket.id).order_by(TicketEvent.seq.desc())).scalars()
    return {**_row(ticket, names, timeutil.local_today("Asia/Ho_Chi_Minh")), "events": [
        {"from": STATUS_LABELS.get(e.from_status), "to": STATUS_LABELS.get(e.to_status), "note": e.note,
         "by": names.get(e.user_id), "at": e.created_at} for e in events]}
