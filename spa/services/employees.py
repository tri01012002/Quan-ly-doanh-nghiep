"""Employee records, skill matrix and certifications."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import Branch, Certification, Employee, EmployeeSkill, Service
from spa.models.hr import DEPARTMENTS
from spa.services import audit, business_models, permissions, staff_access, workplaces
from spa.tenancy import TenantContext, load_branch


def get_employee(session: Session, ctx: TenantContext, employee_id: str) -> Employee:
    employee = session.get(Employee, employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise NotFound("Employee not found")
    ctx.check_branch(employee.branch_id)
    return employee


# What a field of the staff record needs beyond "staff.edit": each can be granted on its own.
_FIELD_PERMISSIONS = {"job_title": "staff.title", "department": "staff.department", "branch_id": "staff.transfer",
                      "annual_leave_days": "leave.configure", "also_branch_ids": "staff.transfer"}
# What everybody may know of a colleague (to book, to chat); the rest is for whoever sees staff records.
PRIVATE_FIELDS = ("phone", "hired_on", "probation_until", "annual_leave_days")


def shown(session: Session, ctx: TenantContext, rows: list[Employee]) -> list[dict]:
    """Staff records as this account may see them: contact and contract details only with "staff.view", in scope."""
    reach = permissions.people(session, ctx, "staff") if permissions.has(session, ctx, "staff.view") else None
    elsewhere = workplaces.others(session, [e.id for e in rows])
    out = []
    for e in rows:
        row = {c: getattr(e, c) for c in ("id", "branch_id", "user_id", "code", "full_name", "department", "job_title",
                                          "business_models", "is_active", *PRIVATE_FIELDS)}
        row["also_branch_ids"] = elsewhere.get(e.id, [])
        if e.id != ctx.employee_id and not (reach is not None and reach.covers(e.id, e.branch_id)):
            row.update(dict.fromkeys(PRIVATE_FIELDS))
        out.append(row)
    return out


def create_employee(session: Session, ctx: TenantContext, **fields) -> Employee:
    ctx = permissions.require(session, ctx, "staff.add")
    if fields.get("department") not in DEPARTMENTS:
        raise InvalidRequest(f"department must be one of {DEPARTMENTS}")
    staff_access.check_department(ctx, fields["department"])
    if fields.get("annual_leave_days") is None or not permissions.has(session, ctx, "leave.configure"):
        fields.pop("annual_leave_days", None)  # the usual allowance
    load_branch(session, ctx, fields["branch_id"])
    models = fields.pop("business_models", None)
    also = fields.pop("also_branch_ids", None)
    if also:
        permissions.require(session, ctx, "staff.transfer")
    employee = Employee(organization_id=ctx.organization_id, **fields)
    business_models.set_employee_models(session, employee, models)
    session.add(employee)
    try:
        session.flush()
        if also:
            workplaces.set_others(session, ctx, employee, also)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("Employee code already exists", code="employee_code_taken") from exc
    return employee


def update_employee(session: Session, ctx: TenantContext, employee_id: str, **fields) -> Employee:
    employee = get_employee(session, ctx, employee_id)
    if fields.get("annual_leave_days", 0) is None:
        fields.pop("annual_leave_days")
    if fields.get("also_branch_ids", 0) is None:
        fields.pop("also_branch_ids")
    now_at = set(workplaces.all_of(session, employee)[1:])
    home = fields.get("branch_id") or employee.branch_id
    fields = {k: v for k, v in fields.items() if k == "business_models" or (
        set(v) - {home} != now_at if k == "also_branch_ids" else getattr(employee, k) != v)}
    for key in sorted({_FIELD_PERMISSIONS.get(k, "staff.edit") for k in fields if k != "is_active"}
                      or ({"staff.edit"} if "is_active" not in fields else set())):
        permissions.require(session, ctx, key)
    if "is_active" in fields:
        permissions.require(session, ctx, "staff.unlock" if fields["is_active"] else "staff.lock")
    staff_access.check_person(session, ctx, employee)
    if "department" in fields:
        staff_access.check_department(ctx, fields["department"])
    if "department" in fields and fields["department"] not in DEPARTMENTS:
        raise InvalidRequest(f"department must be one of {DEPARTMENTS}")
    if "branch_id" in fields:
        load_branch(session, ctx, fields["branch_id"])
    set_models = "business_models" in fields
    models = fields.pop("business_models", None)
    also = fields.pop("also_branch_ids", None)
    for key, value in fields.items():
        setattr(employee, key, value)
    if also is not None or employee.branch_id in now_at:  # the new own branch is no longer one of the others
        workplaces.set_others(session, ctx, employee, sorted(now_at) if also is None else also)
    if set_models:
        business_models.set_employee_models(session, employee, models)
    elif "branch_id" in fields and employee.business_models:
        # Moving branch: keep only the models the new branch runs.
        branch = session.get(Branch, employee.branch_id)
        kept = [m for m in business_models.parse(employee.business_models) if m in business_models.branch_models(branch)]
        employee.business_models = ",".join(kept) or None
    session.commit()
    return employee


def list_employees(
    session: Session,
    ctx: TenantContext,
    *,
    branch_id: str | None = None,
    department: str | None = None,
    include_inactive: bool = False,
    visiting: bool = False,
) -> list[Employee]:
    """``visiting``: with ``branch_id``, also whoever works there in turns but belongs to another branch."""
    query = select(Employee).where(Employee.organization_id == ctx.organization_id)
    if branch_id:
        ctx.check_branch(branch_id)
        query = query.where(workplaces.works_at(branch_id) if visiting else Employee.branch_id == branch_id)
    else:
        query = query.where(ctx.only(Employee.branch_id))
    if department:
        query = query.where(Employee.department == department)
    if not include_inactive:
        query = query.where(Employee.is_active.is_(True))
    return list(session.execute(query.order_by(Employee.full_name)).scalars())


def set_skills(session: Session, ctx: TenantContext, employee_id: str, skills: list[tuple[str, int]]) -> list[EmployeeSkill]:
    """Replace the employee's skill list with (service_id, level) pairs."""
    ctx = permissions.require(session, ctx, "staff.skills")
    employee = get_employee(session, ctx, employee_id)
    staff_access.check_person(session, ctx, employee)
    service_ids = {service_id for service_id, _ in skills}
    if len(service_ids) != len(skills):
        raise InvalidRequest("Each service may appear only once")
    if service_ids:
        found = set(
            session.execute(
                select(Service.id).where(Service.id.in_(service_ids), Service.organization_id == ctx.organization_id)
            ).scalars()
        )
        missing = service_ids - found
        if missing:
            raise NotFound("Service not found", details={"service_ids": sorted(missing)})
    names = dict(session.execute(select(Service.id, Service.name).where(Service.organization_id == ctx.organization_id)).all())
    before = sorted(f"{names.get(s.service_id, s.service_id)} (bậc {s.level})" for s in session.execute(
        select(EmployeeSkill).where(EmployeeSkill.employee_id == employee.id)).scalars())
    after = sorted(f"{names.get(sid, sid)} (bậc {level})" for sid, level in skills)
    for sid in service_ids:
        business_models.check_skill(session, employee, session.get(Service, sid))
    audit.note(session, ctx.organization_id, entity_type="employee", entity_id=employee.id, label=employee.full_name,
               branch_id=employee.branch_id, changes={"skills": [before, after]})
    session.execute(delete(EmployeeSkill).where(EmployeeSkill.employee_id == employee.id))
    rows = [EmployeeSkill(employee_id=employee.id, service_id=sid, level=level) for sid, level in skills]
    session.add_all(rows)
    session.commit()
    return rows


def list_skills(session: Session, ctx: TenantContext, employee_id: str) -> list[EmployeeSkill]:
    employee = get_employee(session, ctx, employee_id)
    return list(session.execute(select(EmployeeSkill).where(EmployeeSkill.employee_id == employee.id)).scalars())


def list_certifications(session: Session, ctx: TenantContext, employee_id: str) -> list[Certification]:
    employee = get_employee(session, ctx, employee_id)
    return list(session.execute(
        select(Certification).where(Certification.employee_id == employee.id).order_by(Certification.expires_on)
    ).scalars())


def add_certification(session: Session, ctx: TenantContext, employee_id: str, **fields) -> Certification:
    ctx = permissions.require(session, ctx, "staff.skills")
    employee = get_employee(session, ctx, employee_id)
    staff_access.check_person(session, ctx, employee)
    issued_on, expires_on = fields.get("issued_on"), fields.get("expires_on")
    if issued_on and expires_on and expires_on < issued_on:
        raise InvalidRequest("expires_on is before issued_on")
    cert = Certification(organization_id=ctx.organization_id, employee_id=employee.id, **fields)
    session.add(cert)
    session.commit()
    return cert


def expiring_certifications(session: Session, ctx: TenantContext, *, within_days: int, today: date) -> list[tuple[Certification, Employee]]:
    """Certifications that expire within N days (or already expired), for alerts."""
    ctx = permissions.require(session, ctx, "staff.view")
    query = (
        select(Certification, Employee)
        .join(Employee, Employee.id == Certification.employee_id)
        .where(
            Certification.organization_id == ctx.organization_id,
            Certification.expires_on.is_not(None),
            Certification.expires_on <= today + timedelta(days=within_days),
            Employee.is_active.is_(True),
        )
        .order_by(Certification.expires_on)
    )
    query = query.where(ctx.only(Employee.branch_id))
    return [(cert, emp) for cert, emp in session.execute(query).all()]
