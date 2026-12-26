"""Business models (acceptance 2.1, TC-002-01): dental, aesthetic, and massage / physiotherapy in one system.

- **Per branch**: each branch runs some of the models (Branch.business_models). A branch sells only the
  services of its models (dental services → dental, aesthetic → aesthetic, spa and other → massage), books
  only those, opens only those records. A model cannot be switched off while it still has bookings ahead.
- **Per person**: an employee can be limited to some models of their branch (Employee.business_models; empty:
  all of them). They then see only those records, the services they may be given are only of those models.
- **Fields per model**: the owner renames, reorders, hides, makes required or clinical the built-in record
  fields of each model and adds the spa's own (BusinessModelConfig). The record form, its checks and closing
  (every required field filled) follow it.
- **Central view**: the owner (and managers, accountants for their scope) see every model side by side:
  branches, services, staff, open records, follow-ups due, bookings and revenue of the last days.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest
from spa.models import (
    Booking,
    Branch,
    BusinessModelConfig,
    Employee,
    RecordFollowUp,
    Service,
    CareRecord,
)
from spa.services import permissions
from spa.tenancy import TenantContext

MODELS = ("dental", "aesthetic", "therapy")
LABELS = {"dental": "Nha khoa", "aesthetic": "Thẩm mỹ", "therapy": "Massage / Vật lý trị liệu"}
CATEGORY_MODEL = {"dental": "dental", "aesthetic": "aesthetic", "spa": "therapy", "other": "therapy"}
FIELD_TYPES = ("text", "line", "bool", "number", "select")
VIEWERS = ("owner", "manager", "accountant")

# Built-in record fields: key, label, type, clinical, extra (options / min / max).
BUILT_IN: dict[str, list[tuple]] = {
    "dental": [
        ("chief_complaint", "Lý do đến khám", "text", False, {}),
        ("teeth", "Răng liên quan", "line", False, {}),
        ("medical_history", "Tiền sử bệnh, dị ứng, thuốc đang dùng", "text", True, {}),
        ("examination", "Khám lâm sàng", "text", True, {}),
        ("xray_taken", "Đã chụp phim", "bool", False, {}),
        ("diagnosis", "Chẩn đoán", "text", True, {}),
        ("indication", "Chỉ định điều trị", "text", True, {}),
        ("anesthesia", "Gây tê / thuốc đã dùng", "line", True, {}),
    ],
    "aesthetic": [
        ("concern", "Vấn đề khách muốn cải thiện", "text", False, {}),
        ("treatment_area", "Vùng điều trị", "line", False, {}),
        ("skin_type", "Loại da (Fitzpatrick)", "select", False, {"options": ["I", "II", "III", "IV", "V", "VI"]}),
        ("allergies", "Dị ứng, tiền sử", "text", True, {}),
        ("contraindications", "Chống chỉ định", "text", True, {}),
        ("indication", "Chỉ định liệu trình, thông số máy", "text", True, {}),
        ("photos_before", "Đã chụp ảnh trước điều trị", "bool", False, {}),
        ("consent_signed", "Khách đã ký cam kết", "bool", False, {}),
    ],
    "therapy": [
        ("complaint", "Vấn đề, vị trí đau mỏi", "text", False, {}),
        ("pain_score", "Mức đau (0–10)", "number", False, {"min": 0, "max": 10}),
        ("pressure", "Lực ưa thích", "select", False, {"options": ["Nhẹ", "Vừa", "Mạnh"]}),
        ("history", "Tiền sử chấn thương, bệnh lý", "text", True, {}),
        ("contraindications", "Chống chỉ định", "text", True, {}),
        ("assessment", "Đánh giá", "text", True, {}),
        ("protocol", "Phác đồ, số buổi", "text", True, {}),
    ],
}


# ------------------------------------------------------------------ models of branches, people, services


def parse(value: str | None) -> list[str]:
    return [m for m in MODELS if m in (value or "").split(",")]


def service_model(service: Service) -> str:
    return CATEGORY_MODEL.get(service.category, "therapy")


def branch_models(branch: Branch) -> list[str]:
    return parse(branch.business_models)


def employee_models(session: Session, employee: Employee) -> list[str]:
    """What this person works in: their own list within their branch's, or everything their branch runs."""
    branch = session.get(Branch, employee.branch_id)
    own = parse(employee.business_models)
    return [m for m in branch_models(branch) if not own or m in own]


def ctx_models(session: Session, ctx: TenantContext) -> list[str] | None:
    """Models a signed-in person is limited to; None: not limited (no employee, or no list set)."""
    if not ctx.employee_id:
        return None
    employee = session.get(Employee, ctx.employee_id)
    if employee is None or not employee.business_models:
        return None
    return parse(employee.business_models)


def _clean_list(models: list[str] | None, *, allow_empty: bool) -> list[str]:
    models = list(dict.fromkeys(models or []))
    unknown = [m for m in models if m not in MODELS]
    if unknown:
        raise InvalidRequest("Unknown business model", code="invalid_business_model", details={"models": unknown})
    if not models and not allow_empty:
        raise InvalidRequest("A branch runs at least one business model", code="business_models_required")
    return [m for m in MODELS if m in models]


def services_of(session: Session, ctx: TenantContext, services: list[Service]) -> list[Service]:
    """Only the kinds of service the branches of this account offer."""
    mine = {m for b in session.execute(select(Branch).where(
        Branch.organization_id == ctx.organization_id, ctx.only(Branch.id))).scalars() for m in branch_models(b)}
    return [s for s in services if service_model(s) in mine]


def check_service_at_branch(branch: Branch, service: Service) -> None:
    model = service_model(service)
    if model not in branch_models(branch):
        raise InvalidRequest("This branch does not offer this kind of service", code="service_not_offered_at_branch",
                             details={"model": model, "model_label": LABELS[model], "branch": branch.name})


def check_record_at_branch(branch: Branch, model: str) -> None:
    if model not in branch_models(branch):
        raise InvalidRequest("This branch does not run this business model", code="model_not_at_branch",
                             details={"model": model, "model_label": LABELS[model], "branch": branch.name})


def set_branch_models(session: Session, ctx: TenantContext, branch: Branch, models: list[str]) -> None:
    """Owner only (called from update_branch). A model still booked ahead cannot be switched off."""
    ctx = permissions.require(session, ctx, "branches.edit")
    models = _clean_list(models, allow_empty=False)
    dropped = [m for m in branch_models(branch) if m not in models]
    if dropped:
        categories = [c for c, m in CATEGORY_MODEL.items() if m in dropped]
        ahead = session.execute(select(func.count(Booking.id)).join(Service, Service.id == Booking.service_id).where(
            Booking.branch_id == branch.id, Booking.status.in_(("held", "confirmed", "checked_in")),
            Booking.start_at >= timeutil.now(), Service.category.in_(categories))).scalar()
        if ahead:
            raise Conflict("Bookings ahead still use this business model", code="business_model_in_use",
                           details={"bookings": ahead, "models": [LABELS[m] for m in dropped]})
    branch.business_models = ",".join(models)
    for employee in session.execute(select(Employee).where(Employee.branch_id == branch.id,
                                                           Employee.business_models.is_not(None))).scalars():
        kept = [m for m in parse(employee.business_models) if m in models]
        employee.business_models = ",".join(kept) or None


def set_employee_models(session: Session, employee: Employee, models: list[str] | None) -> None:
    """Empty or None: every model of the branch. Otherwise a subset of the branch's models."""
    models = _clean_list(models, allow_empty=True)
    branch = session.get(Branch, employee.branch_id)
    outside = [m for m in models if m not in branch_models(branch)]
    if outside:
        raise InvalidRequest("The branch does not run this business model", code="model_not_at_branch",
                             details={"models": [LABELS[m] for m in outside], "branch": branch.name})
    employee.business_models = ",".join(models) or None


def check_skill(session: Session, employee: Employee, service: Service) -> None:
    model = service_model(service)
    if model not in employee_models(session, employee):
        raise InvalidRequest("This person does not work in this business model", code="skill_outside_model",
                             details={"service": service.name, "model_label": LABELS[model]})


def services_for_branch(services: list[Service], branch: Branch) -> list[Service]:
    models = branch_models(branch)
    return [s for s in services if service_model(s) in models]


# ------------------------------------------------------------------ record fields per model


def _built_in(model: str) -> list[dict]:
    return [{"key": k, "label": label, "type": t, "clinical": clinical, "required": False, "hidden": False,
             "built_in": True, "options": extra.get("options"), "min": extra.get("min"), "max": extra.get("max")}
            for k, label, t, clinical, extra in BUILT_IN[model]]


def _config_row(session: Session, organization_id: str, model: str) -> BusinessModelConfig | None:
    return session.execute(select(BusinessModelConfig).where(
        BusinessModelConfig.organization_id == organization_id, BusinessModelConfig.model == model)).scalar_one_or_none()


def fields(session: Session, organization_id: str, model: str) -> list[dict]:
    """The model's fields as this spa set them up, in order; hidden ones included (flagged)."""
    base = {f["key"]: f for f in _built_in(model)}
    row = _config_row(session, organization_id, model)
    if row is None:
        return list(base.values())
    out = []
    for item in json.loads(row.fields_json):
        if item["key"] in base:
            f = dict(base.pop(item["key"]))
            for k in ("label", "required", "hidden", "clinical"):
                if k in item:
                    f[k] = item[k]
            if f["type"] == "select" and item.get("options"):
                f["options"] = item["options"]
        else:
            f = {**item, "built_in": False}
        out.append(f)
    return out + list(base.values())  # built-ins added in a later version show at the end


def schema(session: Session, organization_id: str) -> dict:
    return {m: {"label": LABELS[m], "fields": fields(session, organization_id, m)} for m in MODELS}


def _slug(label: str) -> str:
    text = unicodedata.normalize("NFD", label.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")[:40] or "truong"


def save_fields(session: Session, ctx: TenantContext, model: str, items: list[dict]) -> list[dict]:
    """Owner only. Built-in fields can be renamed, moved, hidden, made required or clinical, never removed
    (records keep their values). New fields get a key from their label, kept for good once used."""
    ctx = permissions.require(session, ctx, "business_models.configure")
    if model not in MODELS:
        raise InvalidRequest("Unknown business model", code="invalid_business_model")
    base = {f["key"]: f for f in _built_in(model)}
    existing = {f["key"]: f for f in fields(session, ctx.organization_id, model)}
    out, seen, labels = [], set(), set()
    for item in items:
        label = (item.get("label") or "").strip()[:120]
        if not label:
            raise InvalidRequest("Every field needs a name", code="field_label_required")
        if label.lower() in labels:
            raise InvalidRequest("Two fields have the same name", code="field_label_duplicate", details={"label": label})
        labels.add(label.lower())
        flags = {k: bool(item.get(k, False)) for k in ("required", "hidden", "clinical")}
        if flags["required"] and flags["hidden"]:
            raise InvalidRequest("A hidden field cannot be required", code="field_hidden_required", details={"label": label})
        key = item.get("key")
        if key in base:
            entry = {"key": key, "label": label, **flags}
            if base[key]["type"] == "select" and item.get("options"):
                entry["options"] = _options(item["options"], label)
        else:
            kind = item.get("type")
            if key in existing and not existing[key]["built_in"]:
                kind = existing[key]["type"]  # a field's type stays: records already hold values of it
            if kind not in FIELD_TYPES:
                raise InvalidRequest("Unknown field type", code="invalid_field_type", details={"label": label})
            if not key or key not in existing:
                key = "c_" + _slug(label)
                n = 2
                while key in seen or key in base or (key in existing and existing[key]["label"] != label):
                    key = f"c_{_slug(label)}_{n}"
                    n += 1
            entry = {"key": key, "label": label, "type": kind, **flags}
            if kind == "select":
                entry["options"] = _options(item.get("options"), label)
            if kind == "number":
                low, high = item.get("min"), item.get("max")
                if low is not None and high is not None and low > high:
                    raise InvalidRequest("Minimum above maximum", code="invalid_field_range", details={"label": label})
                entry["min"], entry["max"] = low, high
        if key in seen:
            raise InvalidRequest("A field is listed twice", code="field_duplicate", details={"key": key})
        seen.add(key)
        out.append(entry)
    removed = [k for k, f in existing.items() if k not in seen and not f["built_in"]]
    if removed:  # the spa's own fields are hidden, not dropped: records may hold values
        for k in removed:
            f = existing[k]
            out.append({"key": k, "label": f["label"], "type": f["type"], "options": f.get("options"),
                        "min": f.get("min"), "max": f.get("max"), "required": False, "hidden": True,
                        "clinical": f["clinical"]})
    row = _config_row(session, ctx.organization_id, model)
    if row is None:
        row = BusinessModelConfig(organization_id=ctx.organization_id, model=model, fields_json="[]")
        session.add(row)
    row.fields_json = json.dumps(out, ensure_ascii=False)
    row.updated_by_user_id = ctx.user_id if ctx.user_id not in (None, "system") else None
    row.updated_at = timeutil.now()
    session.commit()
    return fields(session, ctx.organization_id, model)


def _options(options, label: str) -> list[str]:
    cleaned = list(dict.fromkeys(str(o).strip()[:100] for o in (options or []) if str(o).strip()))
    if len(cleaned) < 2:
        raise InvalidRequest("A choice list needs at least two choices", code="field_options_required",
                             details={"label": label})
    return cleaned[:30]


def reset_fields(session: Session, ctx: TenantContext, model: str) -> list[dict]:
    """Back to the built-in fields (values already written stay in the records)."""
    ctx = permissions.require(session, ctx, "business_models.configure")
    row = _config_row(session, ctx.organization_id, model)
    if row is not None:
        session.delete(row)
        session.commit()
    return fields(session, ctx.organization_id, model)


# ------------------------------------------------------------------ central view


def overview(session: Session, ctx: TenantContext, days: int = 30) -> dict:
    """Every model side by side, over the branches this person sees."""
    ctx = permissions.require(session, ctx, "business_models.view")
    days = max(1, min(days, 366))
    query = select(Branch).where(Branch.organization_id == ctx.organization_id, Branch.is_active.is_(True))
    query = query.where(ctx.only(Branch.id))
    branches = list(session.execute(query.order_by(Branch.name)).scalars())
    branch_ids = [b.id for b in branches]
    since = timeutil.now() - timedelta(days=days)
    services = list(session.execute(select(Service).where(Service.organization_id == ctx.organization_id,
                                                          Service.is_active.is_(True))).scalars())
    staff = list(session.execute(select(Employee).where(Employee.branch_id.in_(branch_ids),
                                                        Employee.is_active.is_(True))).scalars()) if branch_ids else []
    done = session.execute(select(Service.category, Booking.branch_id, func.count(Booking.id),
                                  func.coalesce(func.sum(Booking.price_vnd), 0))
                           .join(Service, Service.id == Booking.service_id)
                           .where(Booking.branch_id.in_(branch_ids), Booking.status == "completed",
                                  Booking.start_at >= since)
                           .group_by(Service.category, Booking.branch_id)).all() if branch_ids else []
    records = dict(session.execute(select(CareRecord.model, func.count(CareRecord.id)).where(
        CareRecord.branch_id.in_(branch_ids), CareRecord.status != "closed")
        .group_by(CareRecord.model)).all()) if branch_ids else {}
    today = timeutil.local_today(branches[0].timezone) if branches else None
    due = dict(session.execute(select(CareRecord.model, func.count(RecordFollowUp.id))
                               .join(CareRecord, CareRecord.id == RecordFollowUp.record_id)
                               .where(RecordFollowUp.branch_id.in_(branch_ids),
                                      RecordFollowUp.status.in_(("scheduled", "paused", "reminded")),
                                      RecordFollowUp.due_on <= today + timedelta(days=7))
                               .group_by(CareRecord.model)).all()) if branch_ids else {}
    out = []
    for model in MODELS:
        at = [b for b in branches if model in branch_models(b)]
        per_branch = {b.id: {"bookings": 0, "revenue_vnd": 0} for b in at}
        for category, branch_id, count, revenue in done:
            if CATEGORY_MODEL.get(category, "therapy") == model and branch_id in per_branch:
                per_branch[branch_id]["bookings"] += count
                per_branch[branch_id]["revenue_vnd"] += int(revenue)
        out.append({
            "model": model, "label": LABELS[model],
            "branches": [{"id": b.id, "name": b.name, **per_branch[b.id]} for b in at],
            "services": sum(1 for s in services if service_model(s) == model),
            "staff": sum(1 for e in staff if e.department in ("doctor", "technician")
                         and model in employee_models(session, e)),
            "open_records": records.get(model, 0),
            "follow_ups_due": due.get(model, 0),
            "bookings": sum(v["bookings"] for v in per_branch.values()),
            "revenue_vnd": sum(v["revenue_vnd"] for v in per_branch.values()),
        })
    total = sum(m["revenue_vnd"] for m in out)
    for m in out:
        m["share"] = round(m["revenue_vnd"] / total * 100, 1) if total else 0
    return {"days": days, "models": out,
            "branches": [{"id": b.id, "name": b.name, "models": branch_models(b)} for b in branches]}

