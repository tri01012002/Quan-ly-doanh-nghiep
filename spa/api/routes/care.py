"""Care of customers: tasks, automatic rules, call guides, and the internal assistant."""

from __future__ import annotations

from fastapi import APIRouter, Query, status
from pydantic import AwareDatetime, Field

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.api import _In
from spa.services import ai_config, assistant, care, guard, guides

router = APIRouter(tags=["care"])


class TaskIn(_In):
    customer_id: str
    kind: str = "call_back"
    title: str = Field(min_length=1, max_length=300)
    due_at: AwareDatetime
    assigned_user_id: str | None = None


class TaskDoneIn(_In):
    result: str
    note: str | None = Field(default=None, max_length=1000)
    next_at: AwareDatetime | None = None


class TaskUpdate(_In):
    assigned_user_id: str | None = None
    due_at: AwareDatetime | None = None
    cancel_reason: str | None = Field(default=None, max_length=1000)


@router.get("/care/tasks")
def tasks(session: SessionDep, ctx: ContextDep, view: str = "open", mine: bool = False, customer_id: str | None = None) -> dict:
    return guard.hide(session, ctx, care.tasks(session, ctx, view=view, mine=mine, customer_id=customer_id))


@router.post("/care/tasks", status_code=status.HTTP_201_CREATED)
def create_task(body: TaskIn, session: SessionDep, ctx: ContextDep) -> dict:
    return care.create_task(session, ctx, **body.model_dump())


@router.post("/care/tasks/{task_id}/done")
def finish_task(task_id: str, body: TaskDoneIn, session: SessionDep, ctx: ContextDep) -> dict:
    """The result; the next task is made from it (another try, or the call-back the customer asked for)."""
    return care.finish_task(session, ctx, task_id, **body.model_dump())


@router.patch("/care/tasks/{task_id}")
def update_task(task_id: str, body: TaskUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    return care.update_task(session, ctx, task_id, **body.model_dump(exclude_unset=True))


# ---------------------------------------------------------------- automatic care: settings and assignment rules


class ScoringIn(_In):
    points: dict[str, int] = Field(default_factory=dict)
    levels: dict[str, int] = Field(default_factory=dict)


class CareSettingsIn(_In):
    auto_assign: bool | None = None
    auto_tasks: bool | None = None
    alerts: bool | None = None
    reassign: bool | None = None
    first_contact_minutes: int | None = None
    escalate_after_minutes: int | None = None
    retry_hours: int | None = None
    max_attempts: int | None = None
    no_reply_days: int | None = None
    after_visit_days: int | None = None
    at_risk_days: int | None = None
    scoring: ScoringIn | None = None


class RuleIn(_In):
    name: str | None = Field(default=None, max_length=200)
    priority: int | None = Field(default=None, ge=1, le=1000)
    branch_id: str | None = None
    source: str | None = None
    interest_words: str | None = Field(default=None, max_length=500)
    method: str | None = None
    user_ids: list[str] | None = Field(default=None, max_length=100)
    is_active: bool | None = None


@router.get("/care/settings")
def get_settings(session: SessionDep, ctx: ContextDep) -> dict:
    return care.get_settings(session, ctx)


@router.patch("/care/settings")
def update_settings(body: CareSettingsIn, session: SessionDep, ctx: ContextDep) -> dict:
    """Owner only: these rules are the spa's own decision."""
    return care.update_settings(session, ctx, **body.model_dump(exclude_unset=True, exclude_none=True))


@router.get("/care/rules")
def list_rules(session: SessionDep, ctx: ContextDep) -> dict:
    return care.list_rules(session, ctx)


def _rule(body: RuleIn) -> dict:
    data = body.model_dump(exclude_unset=True)
    return {k: v for k, v in data.items() if v is not None or k in ("branch_id", "source", "interest_words")}


@router.post("/care/rules", status_code=status.HTTP_201_CREATED)
def create_rule(body: RuleIn, session: SessionDep, ctx: ContextDep) -> dict:
    return care.save_rule(session, ctx, None, **_rule(body))


@router.patch("/care/rules/{rule_id}")
def update_rule(rule_id: str, body: RuleIn, session: SessionDep, ctx: ContextDep) -> dict:
    return care.save_rule(session, ctx, rule_id, **_rule(body))


@router.delete("/care/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: str, session: SessionDep, ctx: ContextDep) -> None:
    care.delete_rule(session, ctx, rule_id)


# ---------------------------------------------------------------- call guides


class GuideIn(_In):
    kind: str = "stage"
    stage: str | None = None
    category: str | None = None
    language: str = "vi"
    title: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=8000)
    sort_order: int = Field(default=0, ge=0, le=1000)


class GuideUpdate(_In):
    kind: str | None = None
    stage: str | None = None
    category: str | None = None
    language: str | None = None
    title: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=8000)
    sort_order: int | None = Field(default=None, ge=0, le=1000)
    is_active: bool | None = None


@router.get("/call-guides")
def list_guides(session: SessionDep, ctx: ContextDep, manage: bool = False) -> dict:
    return guides.list_guides(session, ctx, manage=manage)


@router.get("/call-guides/suggest")
def suggest(session: SessionDep, ctx: ContextDep, q: str = Query(min_length=2, max_length=300), language: str = "vi",
            category: str | None = None) -> list[dict]:
    """Approved answers whose words match what the customer said."""
    return guides.suggest(session, ctx, q=q, language=language, category=category or None)


@router.post("/call-guides", status_code=status.HTTP_201_CREATED)
def create_guide(body: GuideIn, session: SessionDep, ctx: ContextDep) -> dict:
    return guides.save(session, ctx, None, **body.model_dump())


@router.post("/call-guides/starters")
def starters(session: SessionDep, ctx: ContextDep) -> dict:
    """Neutral drafts to edit and approve."""
    return guides.add_starters(session, ctx)


@router.patch("/call-guides/{guide_id}")
def update_guide(guide_id: str, body: GuideUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    data = body.model_dump(exclude_unset=True)
    return guides.save(session, ctx, guide_id, **{k: v for k, v in data.items() if v is not None or k in ("stage", "category")})


@router.post("/call-guides/{guide_id}/approve")
def approve_guide(guide_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return guides.approve(session, ctx, guide_id)


@router.delete("/call-guides/{guide_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_guide(guide_id: str, session: SessionDep, ctx: ContextDep) -> None:
    guides.delete(session, ctx, guide_id)


# ---------------------------------------------------------------- the internal assistant


class QuestionIn(_In):
    question: str = Field(min_length=2, max_length=1000)


@router.get("/assistant")
def assistant_home(session: SessionDep, ctx: ContextDep, page: str | None = Query(default=None, max_length=40)) -> dict:
    """Past questions and what can be asked; ``page``: the screen the person is on, for questions about it."""
    return assistant.home(session, ctx, page)


@router.post("/assistant")
def ask(body: QuestionIn, session: SessionDep, ctx: ContextDep) -> dict:
    """An answer with its sources, or a refusal saying who to ask."""
    return assistant.ask(session, ctx, body.question, ai_config.llm_for(session, ctx.organization_id, "assistant"))
