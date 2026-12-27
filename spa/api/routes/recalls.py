"""Recall (nhắc tái khám): rules, who is due, contacting them, results."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import RecallContactIn, RecallRuleIn, RecallRuleUpdate, RecallTargetIn
from spa.services import guard, recalls

router = APIRouter(tags=["recalls"])


@router.get("/recall-rules")
def list_rules(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return recalls.list_rules(session, ctx)


@router.post("/recall-rules", status_code=status.HTTP_201_CREATED)
def create_rule(body: RecallRuleIn, session: SessionDep, ctx: ContextDep) -> dict:
    return recalls.create_rule(session, ctx, **body.model_dump())


@router.patch("/recall-rules/{rule_id}")
def update_rule(rule_id: str, body: RecallRuleUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return recalls.update_rule(session, ctx, rule_id, **body.model_dump(exclude_unset=True))


@router.get("/recalls")
def recall_list(branch_id: str, session: SessionDep, ctx: ContextDep, view: str = "todo") -> dict:
    return guard.hide(session, ctx, recalls.recall_list(session, ctx, branch_id, view))


@router.post("/recalls/message", status_code=status.HTTP_201_CREATED)
def send_message(body: RecallTargetIn, session: SessionDep, ctx: ContextDep) -> dict:
    return recalls.send_message(session, ctx, **body.model_dump())


@router.post("/recalls/contacts", status_code=status.HTTP_201_CREATED)
def record_contact(body: RecallContactIn, session: SessionDep, ctx: ContextDep) -> dict:
    return recalls.record_contact(session, ctx, **body.model_dump())


@router.get("/recalls/results")
def results(branch_id: str, start: date, end: date, session: SessionDep, ctx: ContextDep) -> dict:
    return recalls.results(session, ctx, branch_id, start, end)
