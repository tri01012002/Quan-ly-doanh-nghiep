"""Knowledge base for the assistant: FAQ, policies, aftercare. Prices come from the service catalog only."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import NotFound
from spa.models import KnowledgeArticle, Service
from spa.services.textsearch import rank
from spa.tenancy import EVERYONE, TenantContext



def create_article(session: Session, ctx: TenantContext, *, title: str, body: str, tags: str = "") -> KnowledgeArticle:
    ctx.require_settings_editor()
    article = KnowledgeArticle(organization_id=ctx.organization_id, title=title.strip(), body=body.strip(), tags=tags)
    session.add(article)
    session.commit()
    return article


def get_article(session: Session, ctx: TenantContext, article_id: str) -> KnowledgeArticle:
    article = session.get(KnowledgeArticle, article_id)
    if article is None or article.organization_id != ctx.organization_id:
        raise NotFound("Article not found")
    return article


def update_article(session: Session, ctx: TenantContext, article_id: str, **fields) -> KnowledgeArticle:
    ctx.require_settings_editor()
    article = get_article(session, ctx, article_id)
    for name, value in fields.items():
        setattr(article, name, value)
    article.updated_at = timeutil.now()
    session.commit()
    return article


def list_articles(session: Session, ctx: TenantContext) -> list[KnowledgeArticle]:
    ctx.require(*EVERYONE)
    return list(session.execute(
        select(KnowledgeArticle).where(KnowledgeArticle.organization_id == ctx.organization_id)
        .order_by(KnowledgeArticle.title)
    ).scalars())


def search_articles(session: Session, organization_id: str, query: str, limit: int = 3) -> list[KnowledgeArticle]:
    articles = session.execute(
        select(KnowledgeArticle).where(
            KnowledgeArticle.organization_id == organization_id, KnowledgeArticle.is_active.is_(True)
        )
    ).scalars().all()
    return rank(query, articles, lambda a: f"{a.title} {a.title} {a.tags} {a.body}", limit)


def search_services(session: Session, organization_id: str, query: str, limit: int = 5) -> list[Service]:
    services = session.execute(
        select(Service).where(Service.organization_id == organization_id, Service.is_active.is_(True))
    ).scalars().all()
    found = rank(query, services, lambda s: f"{s.name} {s.name} {s.code} {s.category} {s.description or ''}", limit)
    return found
