"""Monthly payroll: pay terms, settings, bonuses / deductions, the month's payslips, closing, own payslips."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, status
from pydantic import Field

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import _In
from spa.services import payroll

router = APIRouter(tags=["payroll"])


class SettingsIn(_In):
    standard_workdays: int | None = None
    hours_per_day: int | None = None
    insurance_cap_vnd: int | None = None
    unemployment_cap_vnd: int | None = None
    personal_deduction_vnd: int | None = None
    dependent_deduction_vnd: int | None = None
    flat_tax_threshold_vnd: int | None = None
    holidays: list[str] | None = Field(default=None, max_length=60)


class PayIn(_In):
    pay_type: str | None = None
    base_salary_vnd: int | None = None
    hourly_rate_vnd: int | None = None
    allowance_vnd: int | None = None
    insurance_salary_vnd: int | None = None
    tax_mode: str | None = None
    dependents: int | None = None


class AdjustmentIn(_In):
    branch_id: str
    month: str
    employee_id: str
    kind: str
    amount_vnd: int
    note: str = Field(max_length=300)


class MonthIn(_In):
    branch_id: str
    month: str


class ExpenseIn(MonthIn):
    method: str = "bank_transfer"
    paid_on: date | None = None
    confirm_duplicate: bool = False


@router.get("/payroll/settings")
def get_settings(session: SessionDep, ctx: ContextDep) -> dict:
    return payroll.get_settings(session, ctx)


@router.put("/payroll/settings")
def put_settings(body: SettingsIn, session: SessionDep, ctx: ContextDep) -> dict:
    return payroll.update_settings(session, ctx, **body.model_dump())


@router.get("/payroll/pay")
def list_pay(branch_id: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return payroll.list_pay(session, ctx, branch_id=branch_id)


@router.put("/payroll/pay/{employee_id}")
def set_pay(employee_id: str, body: PayIn, session: SessionDep, ctx: ContextDep) -> dict:
    return payroll.set_pay(session, ctx, employee_id, **body.model_dump())


@router.get("/payroll")
def statement(branch_id: str, month: str, session: SessionDep, ctx: ContextDep) -> dict:
    return payroll.statement(session, ctx, branch_id=branch_id, month=month)


@router.post("/payroll/adjustments", status_code=status.HTTP_201_CREATED)
def add_adjustment(body: AdjustmentIn, session: SessionDep, ctx: ContextDep) -> dict:
    row = payroll.add_adjustment(session, ctx, **body.model_dump())
    return {"id": row.id}


@router.delete("/payroll/adjustments/{adjustment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_adjustment(adjustment_id: str, session: SessionDep, ctx: ContextDep) -> None:
    payroll.delete_adjustment(session, ctx, adjustment_id)


@router.post("/payroll/close")
def close(body: MonthIn, session: SessionDep, ctx: ContextDep) -> dict:
    return payroll.close_month(session, ctx, **body.model_dump())


@router.post("/payroll/reopen")
def reopen(body: MonthIn, session: SessionDep, ctx: ContextDep) -> dict:
    return payroll.reopen_month(session, ctx, **body.model_dump())


@router.post("/payroll/expense")
def record_expense(body: ExpenseIn, session: SessionDep, ctx: ContextDep) -> dict:
    return payroll.record_expense(session, ctx, **body.model_dump())


@router.get("/payroll/mine")
def my_payslips(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return payroll.my_slips(session, ctx)
