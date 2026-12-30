"""Employees, skill matrix and certifications."""

from __future__ import annotations

from fastapi import APIRouter, Query, status

from spa import timeutil
from spa.api.deps import ContextDep, SessionDep
from spa.models import Employee
from spa.schemas.api import (
    CertificationIn,
    CertificationOut,
    EmployeeIn,
    EmployeeOut,
    EmployeeUpdate,
    ExpiringCertificationOut,
    SkillIn,
    SkillOut,
)
from spa.services import employees, workplaces

router = APIRouter(prefix="/employees", tags=["employees"])


def _out(session: SessionDep, employee: Employee) -> EmployeeOut:
    return EmployeeOut.model_validate(employee).model_copy(update={"also_branch_ids": workplaces.all_of(session, employee)[1:]})


@router.get("", response_model=list[EmployeeOut])
def list_employees(session: SessionDep, ctx: ContextDep, branch_id: str | None = None,
                   department: str | None = None, include_inactive: bool = False, visiting: bool = False):
    return employees.shown(session, ctx, employees.list_employees(
        session, ctx, branch_id=branch_id, department=department, include_inactive=include_inactive, visiting=visiting))


@router.post("", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(body: EmployeeIn, session: SessionDep, ctx: ContextDep):
    return _out(session, employees.create_employee(session, ctx, **body.model_dump()))


@router.get("/certifications/expiring", response_model=list[ExpiringCertificationOut])
def expiring_certifications(session: SessionDep, ctx: ContextDep, within_days: int = Query(default=30, ge=0, le=365)):
    """Licences expiring within N days (or already expired)."""
    today = timeutil.now().date()
    return [
        ExpiringCertificationOut(**CertificationOut.model_validate(cert).model_dump(), employee_name=emp.full_name)
        for cert, emp in employees.expiring_certifications(session, ctx, within_days=within_days, today=today)
    ]


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(employee_id: str, session: SessionDep, ctx: ContextDep):
    return employees.shown(session, ctx, [employees.get_employee(session, ctx, employee_id)])[0]


@router.patch("/{employee_id}", response_model=EmployeeOut)
def update_employee(employee_id: str, body: EmployeeUpdate, session: SessionDep, ctx: ContextDep):
    return _out(session, employees.update_employee(session, ctx, employee_id, **body.model_dump(exclude_unset=True)))


@router.get("/{employee_id}/skills", response_model=list[SkillOut])
def list_skills(employee_id: str, session: SessionDep, ctx: ContextDep):
    return employees.list_skills(session, ctx, employee_id)


@router.put("/{employee_id}/skills", response_model=list[SkillOut])
def set_skills(employee_id: str, body: list[SkillIn], session: SessionDep, ctx: ContextDep):
    """Replace which services this employee may perform."""
    return employees.set_skills(session, ctx, employee_id, [(s.service_id, s.level) for s in body])


@router.post("/{employee_id}/certifications", response_model=CertificationOut, status_code=status.HTTP_201_CREATED)
def add_certification(employee_id: str, body: CertificationIn, session: SessionDep, ctx: ContextDep):
    return employees.add_certification(session, ctx, employee_id, **body.model_dump())


@router.get("/{employee_id}/certifications", response_model=list[CertificationOut])
def list_certifications(employee_id: str, session: SessionDep, ctx: ContextDep):
    return employees.list_certifications(session, ctx, employee_id)
