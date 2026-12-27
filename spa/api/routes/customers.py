"""Customers (CRM): list and filters, record, classification, care history, export."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request, Response, status

from spa.api.deps import ContextDep, ExportReason, SessionDep, client_ip
from spa.schemas.api import (
    CollaboratorIn,
    ReferrerIn,
    CustomerActivityOut,
    CustomerIn,
    CustomerNoteEditIn,
    CustomerNoteIn,
    CustomerOut,
    CustomerUpdate,
    DecisionIn,
    LeadIn,
    MergeRequestIn,
    ReasonIn,
)
from spa.services import customer_lifecycle, customers, guard, security

router = APIRouter(prefix="/customers", tags=["customers"])


def _filters(lead_status, tier, source, assigned, branch_id, follow_up_due) -> dict:
    return {"lead_status": lead_status, "tier": tier, "source": source, "assigned": assigned,
            "branch_id": branch_id, "follow_up_due": follow_up_due}


@router.get("", response_model=list[CustomerOut])
def search_customers(session: SessionDep, ctx: ContextDep, q: str | None = None,
                     lead_status: str | None = None, tier: str | None = None, source: str | None = None,
                     assigned: str | None = Query(default=None, description='"me", "none" or a user id'),
                     branch_id: str | None = None, follow_up_due: bool = False, desk: bool = False,
                     limit: int = Query(default=50, ge=1, le=5000)):
    """Search by name (with or without accents) or phone number, with optional filters. Only customers the account may
    see; ``desk`` (booking a visit, taking money): also anybody's customer by the whole phone number, masked."""
    items = customers.search_customers(session, ctx, q=q, limit=limit, desk=desk,
                                       **_filters(lead_status, tier, source, assigned, branch_id, follow_up_due))
    return guard.hide(session, ctx, customers.to_out(session, ctx, items))


@router.get("/summary")
def summary(session: SessionDep, ctx: ContextDep, q: str | None = None, tier: str | None = None,
            source: str | None = None, assigned: str | None = None, branch_id: str | None = None) -> dict:
    """Customers per status for the current filters, and how many are due a call back."""
    return customers.counts(session, ctx, q=q, tier=tier, source=source, assigned=assigned, branch_id=branch_id)


@router.get("/export")
def export(request: Request, why: ExportReason, session: SessionDep, ctx: ContextDep, q: str | None = None, lead_status: str | None = None,
           tier: str | None = None, source: str | None = None, assigned: str | None = None,
           branch_id: str | None = None, follow_up_due: bool = False) -> Response:
    """CSV of the customer list (needs the export permission; same scope and masking as the screen)."""
    body = customers.export_csv(session, ctx, q=q,
                                **_filters(lead_status, tier, source, assigned, branch_id, follow_up_due))
    guard.log_export(session, ctx, "Danh sách khách hàng", why, rows=max(0, body.count("\n") - 1), ip=client_ip(request))
    return Response(content=body.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="khach-hang.csv"'})


@router.get("/assignees")
def assignees(session: SessionDep, ctx: ContextDep) -> list[dict]:
    """Staff accounts that can look after customers."""
    return customers.assignable_users(session, ctx)


@router.post("", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
def create_customer(body: CustomerIn, session: SessionDep, ctx: ContextDep):
    customer = customers.create_customer(session, ctx, **body.model_dump())
    return customers.to_out(session, ctx, [customer])[0]


@router.get("/duplicates")
def duplicates(session: SessionDep, ctx: ContextDep) -> list[dict]:
    """Pairs of records that look like one person (customers.merge)."""
    return guard.hide(session, ctx, customer_lifecycle.duplicate_pairs(session, ctx))


@router.get("/merge-requests")
def merge_requests(session: SessionDep, ctx: ContextDep, status: str | None = "pending") -> list[dict]:
    return guard.hide(session, ctx, customer_lifecycle.merge_requests(session, ctx, status or None))


@router.post("/merge-requests", status_code=status.HTTP_201_CREATED)
def request_merge(body: MergeRequestIn, session: SessionDep, ctx: ContextDep) -> dict:
    row = customer_lifecycle.request_merge(session, ctx, **body.model_dump())
    return {"id": row.id, "status": row.status}


@router.post("/merge-requests/{request_id}/approve")
def approve_merge(request_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    row = customer_lifecycle.approve_merge(session, ctx, request_id, body.note)
    return {"id": row.id, "status": row.status, "keep_id": row.keep_id}


@router.post("/merge-requests/{request_id}/reject")
def reject_merge(request_id: str, body: DecisionIn, session: SessionDep, ctx: ContextDep) -> dict:
    row = customer_lifecycle.reject_merge(session, ctx, request_id, body.note)
    return {"id": row.id, "status": row.status}


@router.get("/hidden")
def hidden(session: SessionDep, ctx: ContextDep) -> list[dict]:
    """Removed (hidden) and merged records, newest first (customers.restore)."""
    return guard.hide(session, ctx, customer_lifecycle.hidden(session, ctx))


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: str, request: Request, session: SessionDep, ctx: ContextDep):
    customer = customers.get_visible_customer(session, ctx, customer_id)
    security.record(session, ctx, "customer", customer_id, ip=client_ip(request))
    return customers.to_out(session, ctx, [customer])[0]


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: str, body: CustomerUpdate, session: SessionDep, ctx: ContextDep):
    customer = customers.update_customer(session, ctx, customer_id, **body.model_dump(exclude_unset=True))
    return customers.to_out(session, ctx, [customer])[0]


@router.post("/{customer_id}/phone")
def reveal_phone(customer_id: str, request: Request, session: SessionDep, ctx: ContextDep,
                 use: str = Query(default="view", pattern="^(view|call|copy)$")) -> dict:
    """The number behind the stars of a list, one customer at a time; every request is in the access log."""
    return guard.reveal_phone(session, ctx, customer_id, use=use, ip=client_ip(request))


@router.get("/{customer_id}/duplicates")
def duplicates_of(customer_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    customer = customers.get_visible_customer(session, ctx, customer_id)
    found = customer_lifecycle.duplicates_of(session, ctx, customer)
    found = [d for d in found if customers.can_see(session, ctx, d["customer"])]
    rows = customers.to_out(session, ctx, [d["customer"] for d in found])
    return [{**row, "reasons": d["reasons"]} for row, d in zip(rows, found, strict=True)]


@router.post("/{customer_id}/delete", response_model=CustomerOut)
def hide_customer(customer_id: str, body: ReasonIn, session: SessionDep, ctx: ContextDep):
    customer = customer_lifecycle.hide(session, ctx, customer_id, body.reason)
    return customers.to_out(session, ctx, [customer])[0]


@router.post("/{customer_id}/restore", response_model=CustomerOut)
def restore_customer(customer_id: str, session: SessionDep, ctx: ContextDep):
    customer = customer_lifecycle.restore(session, ctx, customer_id)
    return customers.to_out(session, ctx, [customer])[0]


@router.post("/{customer_id}/lead", response_model=CustomerOut)
def record_lead(customer_id: str, body: LeadIn, session: SessionDep, ctx: ContextDep):
    """A new lead with this customer's phone: noted in their history instead of a second record."""
    customer = customer_lifecycle.record_lead_api(session, ctx, customer_id, **body.model_dump())
    return customers.to_out(session, ctx, [customer])[0]


@router.get("/{customer_id}/activities", response_model=list[CustomerActivityOut])
def list_activities(customer_id: str, session: SessionDep, ctx: ContextDep):
    """Care history, newest first: notes, calls, status / owner / tier changes."""
    return customers.activities(session, ctx, customer_id)


@router.post("/{customer_id}/activities", response_model=CustomerActivityOut, status_code=status.HTTP_201_CREATED)
def add_activity(customer_id: str, body: CustomerNoteIn, session: SessionDep, ctx: ContextDep):
    activity = customers.add_note(session, ctx, customer_id, **body.model_dump())
    return CustomerActivityOut(id=activity.id, kind=activity.kind, body=activity.body,
                               actor_name=activity.actor_name, created_at=activity.created_at)


@router.patch("/{customer_id}/activities/{activity_id}")
def edit_activity(customer_id: str, activity_id: str, body: CustomerNoteEditIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Correct a note one wrote; the earlier text stays in the change log."""
    note = customers.edit_note(session, ctx, customer_id, activity_id, body.body)
    return {"id": note.id, "body": note.body, "edited_at": note.edited_at}


@router.get("/{customer_id}/changes")
def list_changes(customer_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    """Edits of this record field by field: who, when, before, after."""
    return customers.changes(session, ctx, customer_id)


@router.put("/{customer_id}/collaborator", response_model=CustomerOut)
def set_collaborator(customer_id: str, body: CollaboratorIn, session: SessionDep, ctx: ContextDep):
    """Put the CTV who brought the customer, by their code (CTV001), or remove it (code empty)."""
    customer = customers.set_collaborator(session, ctx, customer_id, body.code)
    return customers.to_out(session, ctx, [customer])[0]


@router.put("/{customer_id}/referrer", response_model=CustomerOut)
def set_referrer(customer_id: str, body: ReferrerIn, session: SessionDep, ctx: ContextDep):
    """Put the staff member who brought the customer (nhân viên giới thiệu), or remove them (employee_id empty)."""
    customer = customers.set_referrer(session, ctx, customer_id, body.employee_id)
    return customers.to_out(session, ctx, [customer])[0]
