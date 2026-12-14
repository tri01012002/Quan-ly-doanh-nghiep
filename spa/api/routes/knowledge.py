"""Knowledge base the assistant answers from (FAQ, policies, aftercare, current promotions)."""

from __future__ import annotations

from fastapi import APIRouter, status

from spa.api.deps import ContextDep, SessionDep
from spa.schemas.chat import ArticleIn, ArticleOut, ArticleUpdate
from spa.services import knowledge

router = APIRouter(prefix="/knowledge-articles", tags=["knowledge"])


@router.get("", response_model=list[ArticleOut])
def list_articles(session: SessionDep, ctx: ContextDep):
    return knowledge.list_articles(session, ctx)


@router.post("", response_model=ArticleOut, status_code=status.HTTP_201_CREATED)
def create_article(body: ArticleIn, session: SessionDep, ctx: ContextDep):
    return knowledge.create_article(session, ctx, **body.model_dump())


@router.patch("/{article_id}", response_model=ArticleOut)
def update_article(article_id: str, body: ArticleUpdate, session: SessionDep, ctx: ContextDep):
    return knowledge.update_article(session, ctx, article_id, **body.model_dump(exclude_unset=True))
