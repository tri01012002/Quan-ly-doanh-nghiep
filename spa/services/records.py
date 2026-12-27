"""Service records (acceptance 2.6): one record per course of care, with the fields of its business model,
a history that is only added to, files served only after a permission check, and follow-up visits.

- **Fields per model**: dental (Nha khoa), aesthetic (Thẩm mỹ), therapy (Massage / Vật lý trị liệu), as the spa set
  them up (services/business_models.py: renamed, hidden, required, its own fields).
  A record takes the model of the service it starts from (dental → dental, aesthetic → aesthetic, spa and
  other → therapy) unless chosen. Clinical fields are written only with ``records.clinical`` (doctors by
  default; the owner only if they are a doctor): every change is signed in the history with the author's
  name and role. Closing or reopening a record is also a clinical decision.
- **History**: creation, visits, notes, field changes (before → after), status, hand-over to another
  professional, files, follow-ups. Never edited or deleted.
- **Files**: JPEG, PNG, WebP or PDF up to RECORD_FILE_MAX_BYTES, content checked against the type, stored
  under a random name outside any static folder and read only through ``GET /records/files/{id}``
  (``records.files`` permission and the record's branch). Removing one hides it and keeps it.
- **Follow-ups (tái khám)**: due day and note; the customer gets the ZNS "follow_up" template the day before
  (once, if the spa registered the template and the customer accepts contact). Pause, move, cancel or mark
  done with ``records.edit``. The due list shows what is due within a few days and what is late.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import settings
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import (
    Booking,
    Branch,
    Customer,
    Employee,
    OutboundMessage,
    RecordFollowUp,
    Service,
    CareRecord,
    ServiceRecordEntry,
    ServiceRecordFile,
    TreatmentPlan,
    User,
)
from spa.models.records import RECORD_MODELS
from spa.services import business_models
from spa.services import customers as customer_records
from spa.services import permissions
from spa.services.channels import account_config
from spa.tenancy import TenantContext, load_branch

MODELS = {m: {"label": label} for m, label in business_models.LABELS.items()}
STATUS_LABELS = {"open": "Mới mở", "in_treatment": "Đang điều trị", "follow_up": "Chờ tái khám", "closed": "Đã đóng"}
FILE_TYPES = {"image/jpeg": (b"\xff\xd8\xff",), "image/png": (b"\x89PNG\r\n\x1a\n",), "application/pdf": (b"%PDF",),
              "image/webp": (b"RIFF",)}
FILE_CATEGORIES = ("xray", "photo_before", "photo_after", "consent", "prescription", "other")
REMIND_DAYS_BEFORE = 1


# ------------------------------------------------------------------ helpers


def schema(session: Session, ctx: TenantContext) -> dict:
    return business_models.schema(session, ctx.organization_id)


def _field_defs(session: Session, record: CareRecord) -> dict[str, dict]:
    return {f["key"]: f for f in business_models.fields(session, record.organization_id, record.model)}


def _models(session: Session, ctx: TenantContext) -> list[str]:
    """Kinds of records the account opens: its permissions per model, within the models the person works in."""
    limited = business_models.ctx_models(session, ctx)
    return [m for m in RECORD_MODELS if (limited is None or m in limited) and permissions.has(session, ctx, f"records.{m}")]


def _in_reach(session: Session, ctx: TenantContext):
    """SQL condition: the records in the account's data scope, of customers it may open."""
    conditions = [CareRecord.organization_id == ctx.organization_id, ctx.only(CareRecord.branch_id),
                  CareRecord.model.in_(_models(session, ctx))]
    found = permissions.people(session, ctx, "records")
    if found.kind not in permissions.catalog.BRANCH_KINDS:
        theirs = CareRecord.customer_id.in_(select(Customer.id).where(customer_records.covered(session, ctx, found)))
        conditions.append(or_(theirs, CareRecord.owner_employee_id.in_(sorted(found.employee_ids or ()))))
    if customer_records.own_only(session, ctx):
        conditions.append(CareRecord.customer_id.in_(select(Customer.id).where(customer_records.visible_condition(session, ctx))))
    return and_(*conditions)


def _user(ctx: TenantContext) -> str | None:
    return ctx.user_id if ctx.user_id not in (None, "system") else None


def _actor(session: Session, ctx: TenantContext) -> str | None:
    user = session.get(User, ctx.user_id) if _user(ctx) else None
    return user.full_name if user else None


def _entry(session: Session, ctx: TenantContext, record: CareRecord, kind: str, body: str | None = None, *,
           changes: list | None = None, booking_id: str | None = None) -> ServiceRecordEntry:
    seq = (session.execute(select(func.max(ServiceRecordEntry.seq)).where(
        ServiceRecordEntry.record_id == record.id)).scalar() or 0) + 1  # autoflush includes lines not yet saved
    entry = ServiceRecordEntry(record_id=record.id, seq=seq, kind=kind, body=body, booking_id=booking_id,
                               changes_json=json.dumps(changes, ensure_ascii=False) if changes else None,
                               user_id=_user(ctx), actor_name=_actor(session, ctx), actor_role=ctx.role)
    session.add(entry)
    record.updated_at = timeutil.now()
    return entry


def _clean(text: str | None, limit: int) -> str | None:
    text = (text or "").strip()
    return text[:limit] or None


def _employee(session: Session, ctx: TenantContext, employee_id: str | None) -> Employee | None:
    if employee_id is None:
        return None
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise InvalidRequest("Unknown employee", code="invalid_employee")
    return employee


def _record(session: Session, ctx: TenantContext, record_id: str) -> CareRecord:
    ctx = permissions.require(session, ctx, "records.view")
    record = session.execute(select(CareRecord).where(CareRecord.id == record_id, _in_reach(session, ctx))).scalar_one_or_none()
    if record is None:
        raise NotFound("Record not found", code="record_not_found")  # out of scope looks the same as missing
    return record


def _check_person_model(session: Session, ctx: TenantContext, model: str) -> None:
    if not permissions.has(session, ctx, f"records.{model}"):
        raise permissions.refuse(f"records.{model}")
    if model not in _models(session, ctx):
        raise InvalidRequest("You do not work in this business model", code="model_not_yours",
                             details={"model_label": business_models.LABELS[model]})


def _validate_fields(defs: dict[str, dict], raw: dict) -> dict:
    out = {}
    for key, value in raw.items():
        if key not in defs:
            raise InvalidRequest(f"Unknown field {key}", code="unknown_record_field", details={"field": key})
        kind, options = defs[key]["type"], defs[key].get("options")
        low, high = defs[key].get("min"), defs[key].get("max")
        if value in (None, ""):
            if defs[key].get("required"):
                raise InvalidRequest("This field is required", code="record_field_required",
                                     details={"field": key, "label": defs[key]["label"]})
            out[key] = None
        elif kind == "bool":
            if not isinstance(value, bool):
                raise InvalidRequest("Yes or no", code="invalid_record_field",
                                     details={"field": key, "label": defs[key]["label"]})
            out[key] = value
        elif kind == "number":
            if isinstance(value, bool) or not isinstance(value, int | float) or (
                    low is not None and value < low) or (high is not None and value > high) or abs(value) > 1e12:
                raise InvalidRequest("Number out of range", code="invalid_record_field",
                                     details={"field": key, "label": defs[key]["label"], "min": low, "max": high})
            out[key] = value
        elif kind == "select":
            if value not in (options or []):
                raise InvalidRequest("Not one of the choices", code="invalid_record_field",
                                     details={"field": key, "label": defs[key]["label"]})
            out[key] = value
        else:
            if not isinstance(value, str):
                raise InvalidRequest("Text expected", code="invalid_record_field", details={"field": key})
            out[key] = _clean(value, 4000 if kind == "text" else 200)
    return out


def _apply_fields(session: Session, ctx: TenantContext, record: CareRecord, raw: dict) -> None:
    """Write fields, one history line for ordinary fields and one signed line for clinical ones."""
    defs = _field_defs(session, record)
    values = _validate_fields(defs, raw)
    current = json.loads(record.fields_json or "{}")
    plain, clinical = [], []
    for key, value in values.items():
        before = current.get(key)
        if before == value:
            continue
        change = {"field": key, "label": defs[key]["label"], "before": before, "after": value}
        (clinical if defs[key]["clinical"] else plain).append(change)
        current[key] = value
    if clinical:
        permissions.require(session, ctx, "records.clinical")
    if plain:
        permissions.require(session, ctx, "records.edit")
    if not plain and not clinical:
        return
    record.fields_json = json.dumps(current, ensure_ascii=False)
    if plain:
        _entry(session, ctx, record, "fields", changes=plain)
    if clinical:
        _entry(session, ctx, record, "clinical", changes=clinical)


def _open(record: CareRecord) -> None:
    if record.status == "closed":
        raise Conflict("The record is closed; reopen it first", code="record_closed")


# ------------------------------------------------------------------ records


def create_record(session: Session, ctx: TenantContext, *, customer_id: str, branch_id: str, title: str | None = None,
                  model: str | None = None, booking_id: str | None = None, plan_id: str | None = None,
                  owner_employee_id: str | None = None, fields: dict | None = None) -> CareRecord:
    ctx = permissions.require(session, ctx, "records.add")
    branch = load_branch(session, ctx, branch_id)
    customer = customer_records.get_customer(session, ctx, customer_id)
    if customer_records.own_only(session, ctx) and not customer_records.can_see(session, ctx, customer):
        raise NotFound("Customer not found")
    booking = None
    if booking_id:
        booking = session.get(Booking, booking_id)
        if booking is None or booking.organization_id != ctx.organization_id or booking.customer_id != customer.id:
            raise NotFound("Booking not found")
    if plan_id:
        plan = session.get(TreatmentPlan, plan_id)
        if plan is None or plan.organization_id != ctx.organization_id or plan.customer_id != customer.id:
            raise NotFound("Plan not found")
    service = session.get(Service, booking.service_id) if booking else None
    model = model or (business_models.service_model(service) if service else None)
    if model not in RECORD_MODELS:
        raise InvalidRequest("Choose dental, aesthetic or therapy", code="invalid_record_model")
    business_models.check_record_at_branch(branch, model)
    _check_person_model(session, ctx, model)
    title = _clean(title, 200) or (service.name if service else None)
    if not title:
        raise InvalidRequest("The record needs a title", code="record_title_required")
    if owner_employee_id is not None and owner_employee_id != ctx.employee_id and (
            booking is None or owner_employee_id != booking.employee_id):
        permissions.require(session, ctx, "records.assign")
    if owner_employee_id is None:
        owner_employee_id = booking.employee_id if booking is not None else (
            ctx.employee_id if ctx.role in ("doctor", "technician") else None)
    _employee(session, ctx, owner_employee_id)
    from spa.services.finance import _next_number  # noqa: PLC0415  (shared document numbering)

    year = timeutil.now().astimezone(timeutil.zone(branch.timezone)).year
    record = CareRecord(organization_id=ctx.organization_id, branch_id=branch_id, customer_id=customer.id,
                           model=model, code=_next_number(session, ctx.organization_id, "HS", year), title=title,
                           status="open", owner_employee_id=owner_employee_id, booking_id=booking_id, plan_id=plan_id,
                           fields_json="{}", created_by_user_id=_user(ctx))
    session.add(record)
    session.flush()
    _entry(session, ctx, record, "created", f"Mở hồ sơ {MODELS[model]['label']}: {title}", booking_id=booking_id)
    if fields:
        _apply_fields(session, ctx, record, fields)
    session.commit()
    return record


def update_record(session: Session, ctx: TenantContext, record_id: str, *, title: str | None = None,
                  status: str | None = None, owner_employee_id: str | None = None, transfer_note: str | None = None,
                  fields: dict | None = None, set_owner: bool = False) -> CareRecord:
    record = _record(session, ctx, record_id)
    if title is not None or (status is not None and status != record.status and "closed" not in (status, record.status)) or not (
            fields or set_owner or status is not None):
        permissions.require(session, ctx, "records.edit")
    if set_owner and owner_employee_id != record.owner_employee_id:
        permissions.require(session, ctx, "records.assign")
    if status is not None and status != record.status:
        if status not in STATUS_LABELS:
            raise InvalidRequest("Unknown status", code="invalid_record_status")
        if status == "closed":
            permissions.require(session, ctx, "records.close")
        elif record.status == "closed":
            permissions.require(session, ctx, "records.reopen")
        if status == "closed":
            values = {**json.loads(record.fields_json or "{}"), **(fields or {})}
            missing = [f["label"] for f in _field_defs(session, record).values()
                       if f.get("required") and not f.get("hidden") and values.get(f["key"]) in (None, "")]
            if missing:
                raise InvalidRequest("Fill the required fields before closing", code="record_fields_missing",
                                     details={"fields": missing})
        _entry(session, ctx, record, "status", f"Trạng thái: {STATUS_LABELS[record.status]} → {STATUS_LABELS[status]}")
        record.status = status
        record.closed_at = timeutil.now() if status == "closed" else None
    if (fields or title or set_owner) and record.status == "closed":
        raise Conflict("The record is closed; reopen it first", code="record_closed")
    if title is not None:
        title = _clean(title, 200)
        if not title:
            raise InvalidRequest("The record needs a title", code="record_title_required")
        if title != record.title:
            _entry(session, ctx, record, "fields", changes=[{"field": "title", "label": "Tên hồ sơ",
                                                             "before": record.title, "after": title}])
            record.title = title
    if set_owner and owner_employee_id != record.owner_employee_id:
        new = _employee(session, ctx, owner_employee_id)
        old = session.get(Employee, record.owner_employee_id) if record.owner_employee_id else None
        note = _clean(transfer_note, 500)
        _entry(session, ctx, record, "transfer",
               f"Chuyển người phụ trách: {old.full_name if old else 'chưa có'} → {new.full_name if new else 'chưa có'}"
               + (f". {note}" if note else ""))
        record.owner_employee_id = owner_employee_id
    if fields:
        _apply_fields(session, ctx, record, fields)
    session.commit()
    return record


def add_entry(session: Session, ctx: TenantContext, record_id: str, *, kind: str, body: str | None,
              booking_id: str | None = None) -> ServiceRecordEntry:
    """A visit (buổi làm / lần khám) or a note. The first visit moves a new record to "in treatment"."""
    permissions.require(session, ctx, "sessions.add" if kind == "visit" else "records.notes_add")
    record = _record(session, ctx, record_id)
    _open(record)
    if kind not in ("visit", "note"):
        raise InvalidRequest("A visit or a note", code="invalid_entry_kind")
    body = _clean(body, 4000)
    if not body:
        raise InvalidRequest("Write what was done or noted", code="entry_body_required")
    if booking_id:
        booking = session.get(Booking, booking_id)
        if booking is None or booking.customer_id != record.customer_id:
            raise NotFound("Booking not found")
    entry = _entry(session, ctx, record, kind, body, booking_id=booking_id)
    if kind == "visit" and record.status == "open":
        _entry(session, ctx, record, "status", f"Trạng thái: {STATUS_LABELS['open']} → {STATUS_LABELS['in_treatment']}")
        record.status = "in_treatment"
    session.commit()
    return entry


def _names(session: Session, model, ids: set) -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(session.execute(select(model.id, model.full_name).where(model.id.in_(ids))).all())


def _customer_out(session: Session, ctx: TenantContext, customer: Customer) -> dict:
    contact = permissions.has(session, ctx, "customers.contact")
    return {"id": customer.id, "full_name": customer.full_name,
            "phone": customer.phone if contact else customer_records.mask_phone(customer.phone)}


def record_summary(session: Session, ctx: TenantContext, records: list[CareRecord]) -> list[dict]:
    customers = {c.id: c for c in session.execute(select(Customer).where(
        Customer.id.in_({r.customer_id for r in records}))).scalars()} if records else {}
    employees = _names(session, Employee, {r.owner_employee_id for r in records})
    branches = dict(session.execute(select(Branch.id, Branch.name).where(
        Branch.id.in_({r.branch_id for r in records}))).all()) if records else {}
    next_due = {}
    if records:
        for f in session.execute(select(RecordFollowUp).where(
                RecordFollowUp.record_id.in_([r.id for r in records]),
                RecordFollowUp.status.in_(("scheduled", "paused", "reminded"))).order_by(RecordFollowUp.due_on)).scalars():
            next_due.setdefault(f.record_id, f.due_on)
    return [{
        "id": r.id, "code": r.code, "title": r.title, "model": r.model, "model_label": MODELS[r.model]["label"],
        "status": r.status, "branch_id": r.branch_id, "branch_name": branches.get(r.branch_id),
        "customer": _customer_out(session, ctx, customers[r.customer_id]),
        "owner_employee_id": r.owner_employee_id, "owner_name": employees.get(r.owner_employee_id),
        "created_at": r.created_at, "updated_at": r.updated_at, "closed_at": r.closed_at,
        "next_follow_up_on": next_due.get(r.id),
    } for r in records]


def list_records(session: Session, ctx: TenantContext, *, branch_id: str | None = None, customer_id: str | None = None,
                 status: str | None = None, model: str | None = None, q: str | None = None,
                 limit: int = 200) -> list[dict]:
    ctx = permissions.require(session, ctx, "records.view")
    query = select(CareRecord).where(_in_reach(session, ctx))
    if branch_id:
        query = query.where(CareRecord.branch_id == branch_id)
    if customer_id:
        query = query.where(CareRecord.customer_id == customer_id)
    if status == "active":
        query = query.where(CareRecord.status != "closed")
    elif status:
        query = query.where(CareRecord.status == status)
    if model:
        query = query.where(CareRecord.model == model)
    if q:
        needle = f"%{q.strip()}%"
        matches = [CareRecord.code.ilike(needle), CareRecord.title.ilike(needle), Customer.full_name.ilike(needle)]
        if permissions.has(session, ctx, "customers.contact"):  # masked numbers must not be found digit by digit
            matches.append(Customer.phone.like(needle))
        query = query.join(Customer, Customer.id == CareRecord.customer_id).where(or_(*matches))
    rows = session.execute(query.order_by(CareRecord.updated_at.desc()).limit(min(limit, 500))).scalars().all()
    return record_summary(session, ctx, rows)


_MAY = {"edit": "records.edit", "assign": "records.assign", "note": "records.notes_add", "visit": "sessions.add",
        "clinical": "records.clinical", "close": "records.close", "reopen": "records.reopen", "files_add": "records.files_add",
        "files_delete": "records.files_delete", "follow_up_add": "follow_ups.add", "follow_up_edit": "follow_ups.edit"}


def get_record(session: Session, ctx: TenantContext, record_id: str) -> dict:
    record = _record(session, ctx, record_id)
    out = record_summary(session, ctx, [record])[0]
    entries = session.execute(select(ServiceRecordEntry).where(ServiceRecordEntry.record_id == record.id)
                              .order_by(ServiceRecordEntry.seq.desc())).scalars().all()
    see_files = permissions.has(session, ctx, "records.files")
    files = session.execute(select(ServiceRecordFile).where(ServiceRecordFile.record_id == record.id,
                                                            ServiceRecordFile.removed_at.is_(None))
                            .order_by(ServiceRecordFile.uploaded_at.desc())).scalars().all() if see_files else []
    follow_ups = session.execute(select(RecordFollowUp).where(RecordFollowUp.record_id == record.id)
                                 .order_by(RecordFollowUp.due_on)).scalars().all()
    users = _names(session, User, {f.uploaded_by_user_id for f in files})
    if not permissions.has(session, ctx, "follow_ups.view"):
        follow_ups = []
    fields = json.loads(record.fields_json or "{}")
    see_clinical = permissions.has_any(session, ctx, "records.clinical_view", "records.clinical")
    if not see_clinical:  # diagnosis, indications, treatment protocol
        hidden = {k for k, d in _field_defs(session, record).items() if d["clinical"]}
        fields = {k: v for k, v in fields.items() if k not in hidden}
        entries = [e for e in entries if e.kind != "clinical"]
    may = {name: permissions.has(session, ctx, key) for name, key in _MAY.items()}
    return {
        **out, "fields": fields, "can_see_clinical": see_clinical, "can": may, "booking_id": record.booking_id,
        "plan_id": record.plan_id,
        "can_edit": permissions.has(session, ctx, "records.edit"),
        "can_clinical": permissions.has(session, ctx, "records.clinical"),
        "can_files": see_files,
        "entries": [{"id": e.id, "kind": e.kind, "body": e.body,
                     "changes": json.loads(e.changes_json) if e.changes_json else None, "booking_id": e.booking_id,
                     "actor_name": e.actor_name, "actor_role": e.actor_role, "created_at": e.created_at}
                    for e in entries],
        "files": [file_out(f, users) for f in files],
        "follow_ups": [follow_up_out(f) for f in follow_ups],
    }


# ------------------------------------------------------------------ files


def _files_dir() -> Path:
    return Path(settings.RECORD_FILES_DIR)


def file_out(f: ServiceRecordFile, users: dict | None = None) -> dict:
    return {"id": f.id, "filename": f.filename, "content_type": f.content_type, "size_bytes": f.size_bytes,
            "category": f.category, "note": f.note, "uploaded_at": f.uploaded_at,
            "uploaded_by": (users or {}).get(f.uploaded_by_user_id)}


def upload_file(session: Session, ctx: TenantContext, record_id: str, *, filename: str, content_type: str,
                data: bytes, category: str = "other", note: str | None = None) -> ServiceRecordFile:
    permissions.require(session, ctx, "records.files_add")
    record = _record(session, ctx, record_id)
    _open(record)
    content_type = (content_type or "").split(";")[0].strip().lower()
    if content_type not in FILE_TYPES:
        raise InvalidRequest("Only JPEG, PNG, WebP or PDF files", code="invalid_file_type")
    if not data:
        raise InvalidRequest("The file is empty", code="empty_file")
    if len(data) > settings.RECORD_FILE_MAX_BYTES:
        raise InvalidRequest("The file is too large", code="file_too_large",
                             details={"max_mb": settings.RECORD_FILE_MAX_BYTES // (1024 * 1024)})
    if not data.startswith(FILE_TYPES[content_type]) or (content_type == "image/webp" and data[8:12] != b"WEBP"):
        raise InvalidRequest("The file content does not match its type", code="invalid_file_type")
    if category not in FILE_CATEGORIES:
        raise InvalidRequest("Unknown file category", code="invalid_file_category")
    name = Path((filename or "tep").replace("\\", "/")).name.strip()[:200] or "tep"
    key = f"{ctx.organization_id}/{uuid.uuid4().hex}"
    path = _files_dir() / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    row = ServiceRecordFile(organization_id=ctx.organization_id, record_id=record.id, filename=name,
                            content_type=content_type, size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                            storage_key=key, category=category, note=_clean(note, 500), uploaded_by_user_id=_user(ctx))
    session.add(row)
    _entry(session, ctx, record, "file", f"Tải lên tệp {name}")
    session.commit()
    return row


def _file(session: Session, ctx: TenantContext, file_id: str) -> tuple[ServiceRecordFile, CareRecord]:
    permissions.require(session, ctx, "records.files")
    row = session.get(ServiceRecordFile, file_id)
    if row is None or row.organization_id != ctx.organization_id or row.removed_at is not None:
        raise NotFound("File not found", code="file_not_found")
    try:
        record = _record(session, ctx, row.record_id)
    except NotFound:
        raise NotFound("File not found", code="file_not_found") from None
    return row, record


def file_customer_id(session: Session, row: ServiceRecordFile) -> str:
    return session.get(CareRecord, row.record_id).customer_id


def read_file(session: Session, ctx: TenantContext, file_id: str) -> tuple[ServiceRecordFile, bytes]:
    row, _ = _file(session, ctx, file_id)
    path = _files_dir() / row.storage_key
    if not path.is_file():
        raise NotFound("File not found", code="file_not_found")
    return row, path.read_bytes()


def remove_file(session: Session, ctx: TenantContext, file_id: str, reason: str | None) -> None:
    permissions.require(session, ctx, "records.files_delete")
    row, record = _file(session, ctx, file_id)
    reason = _clean(reason, 500)
    if not reason:
        raise InvalidRequest("Say why the file is removed", code="remove_reason_required")
    row.removed_at = timeutil.now()
    row.removed_by_user_id = _user(ctx)
    row.remove_reason = reason
    _entry(session, ctx, record, "file", f"Gỡ tệp {row.filename}: {reason}")
    session.commit()


# ------------------------------------------------------------------ follow-ups


def follow_up_out(f: RecordFollowUp) -> dict:
    return {"id": f.id, "record_id": f.record_id, "due_on": f.due_on, "note": f.note, "status": f.status,
            "remind": f.remind, "reminded_at": f.reminded_at, "done_at": f.done_at, "booking_id": f.booking_id}


def _today(session: Session, branch_id: str) -> date:
    return timeutil.local_today(session.get(Branch, branch_id).timezone)


def add_follow_up(session: Session, ctx: TenantContext, record_id: str, *, due_on: date, note: str | None = None,
                  remind: bool = True) -> RecordFollowUp:
    permissions.require(session, ctx, "follow_ups.add")
    record = _record(session, ctx, record_id)
    _open(record)
    if due_on < _today(session, record.branch_id):
        raise InvalidRequest("The follow-up day is in the past", code="follow_up_in_past")
    row = RecordFollowUp(organization_id=record.organization_id, branch_id=record.branch_id, record_id=record.id,
                         customer_id=record.customer_id, due_on=due_on, note=_clean(note, 500), status="scheduled",
                         remind=remind, created_by_user_id=_user(ctx))
    session.add(row)
    _entry(session, ctx, record, "follow_up", f"Hẹn tái khám {due_on.strftime('%d/%m/%Y')}"
           + (f": {row.note}" if row.note else "") + ("" if remind else " (không nhắc)"))
    if record.status in ("open", "in_treatment"):
        _entry(session, ctx, record, "status", f"Trạng thái: {STATUS_LABELS[record.status]} → {STATUS_LABELS['follow_up']}")
        record.status = "follow_up"
    session.commit()
    return row


FOLLOW_UP_LABELS = {"scheduled": "Đã hẹn", "paused": "Tạm dừng nhắc", "reminded": "Đã nhắc", "done": "Khách đã đến",
                    "cancelled": "Hủy"}


def update_follow_up(session: Session, ctx: TenantContext, follow_up_id: str, *, due_on: date | None = None,
                     note: str | None = None, status: str | None = None, remind: bool | None = None) -> RecordFollowUp:
    permissions.require(session, ctx, "follow_ups.edit")
    row = session.get(RecordFollowUp, follow_up_id)
    if row is None or row.organization_id != ctx.organization_id:
        raise NotFound("Follow-up not found", code="follow_up_not_found")
    record = _record(session, ctx, row.record_id)
    if row.status in ("done", "cancelled") and status not in (None, row.status):
        raise Conflict("This follow-up is closed", code="follow_up_closed")
    changes = []
    if due_on is not None and due_on != row.due_on:
        if due_on < _today(session, record.branch_id):
            raise InvalidRequest("The follow-up day is in the past", code="follow_up_in_past")
        changes.append(f"đổi ngày {row.due_on.strftime('%d/%m/%Y')} → {due_on.strftime('%d/%m/%Y')}")
        row.due_on = due_on
        if row.status == "reminded":
            row.status = "scheduled"  # a new day gets a new reminder
        row.reminded_at = None
    if note is not None and _clean(note, 500) != row.note:
        row.note = _clean(note, 500)
        changes.append("sửa ghi chú")
    if remind is not None and remind != row.remind:
        row.remind = remind
        changes.append("bật nhắc" if remind else "tắt nhắc")
    if status is not None and status != row.status:
        if status not in ("scheduled", "paused", "done", "cancelled"):
            raise InvalidRequest("Unknown status", code="invalid_follow_up_status")
        changes.append(f"{FOLLOW_UP_LABELS[row.status]} → {FOLLOW_UP_LABELS[status]}")
        row.status = status
        row.done_at = timeutil.now() if status == "done" else None
    if changes:
        _entry(session, ctx, record, "follow_up", f"Tái khám {row.due_on.strftime('%d/%m/%Y')}: " + ", ".join(changes))
    session.commit()
    return row


def due_follow_ups(session: Session, ctx: TenantContext, branch_id: str, days: int = 7) -> list[dict]:
    """Follow-ups due within ``days`` days, and the late ones (not done, not cancelled)."""
    ctx = permissions.require(session, ctx, "follow_ups.view")
    branch = load_branch(session, ctx, branch_id)
    today = timeutil.local_today(branch.timezone)
    query = select(RecordFollowUp).where(
        RecordFollowUp.branch_id == branch_id, RecordFollowUp.status.in_(("scheduled", "paused", "reminded")),
        RecordFollowUp.due_on <= today + timedelta(days=max(0, min(days, 60))))
    rows = session.execute(query.order_by(RecordFollowUp.due_on)).scalars().all()
    records = {r.id: r for r in session.execute(select(CareRecord).where(
        CareRecord.id.in_({f.record_id for f in rows}), _in_reach(session, ctx))).scalars()} if rows else {}
    rows = [f for f in rows if f.record_id in records]
    summaries = {s["id"]: s for s in record_summary(session, ctx, list(records.values()))}
    return [{**follow_up_out(f), "days_left": (f.due_on - today).days, "record": summaries[f.record_id]} for f in rows]


def _zns_account(session: Session, organization_id: str, branch_id: str):
    from spa.services.reminders import _zns_account as find  # noqa: PLC0415

    return find(session, organization_id, branch_id)


def enqueue_follow_up_reminders(session: Session, now: datetime | None = None,
                                organization_id: str | None = None) -> dict[str, int]:
    """The job: ZNS "follow_up" template the day before each follow-up still scheduled with reminders on.
    One message per (follow-up, day): moving the day sends a new one; pausing stops it."""
    from spa.services import automation  # noqa: PLC0415
    from spa.services.reminders import zns_phone  # noqa: PLC0415

    now = now or timeutil.now()
    counts = {"queued": 0, "skipped": 0}
    rows = session.execute(select(RecordFollowUp).where(RecordFollowUp.status == "scheduled",
                                                        RecordFollowUp.remind.is_(True))).scalars().all()
    for f in rows:
        if organization_id not in (None, f.organization_id) or \
                not automation.enabled(session, f.organization_id, "follow_ups"):
            continue
        branch = session.get(Branch, f.branch_id)
        today = timeutil.local_today(branch.timezone)
        if not today <= f.due_on <= today + timedelta(days=REMIND_DAYS_BEFORE):
            continue
        key = f"followup:{f.id}:{f.due_on.isoformat()}"
        if session.execute(select(OutboundMessage.id).where(OutboundMessage.organization_id == f.organization_id,
                                                            OutboundMessage.idempotency_key == key)).first():
            continue
        account = _zns_account(session, f.organization_id, f.branch_id)
        if account is None:
            counts["skipped"] += 1
            continue
        customer = session.get(Customer, f.customer_id)
        record = session.get(CareRecord, f.record_id)
        template = account_config(account).get("templates", {}).get("follow_up") or {}
        skip = "do_not_contact" if customer.do_not_contact else None if template.get("template_id") else "zns_not_configured"
        payload: dict = {"kind": "follow_up"}
        if skip is None:
            values = {"customer_name": customer.full_name, "record_title": record.title,
                      "due_date": f.due_on.strftime("%d/%m/%Y"), "branch_name": branch.name,
                      "branch_address": branch.address or "", "branch_phone": branch.phone or "",
                      "record_code": record.code}
            payload = {"template_id": str(template["template_id"]),
                       "template_data": {p: values.get(src, "") for p, src in (template.get("params") or {}).items()}}
        session.add(OutboundMessage(
            organization_id=f.organization_id, channel_account_id=account.id, channel="zns",
            recipient=zns_phone(customer.phone), kind="follow_up", payload_json=json.dumps(payload, ensure_ascii=False),
            idempotency_key=key, status="skipped" if skip else "pending", last_error=skip, next_attempt_at=now))
        if skip is None:
            f.status = "reminded"
            f.reminded_at = now
        session.commit()
        counts["skipped" if skip else "queued"] += 1
    return counts
