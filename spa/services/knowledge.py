"""Knowledge base for the assistant: FAQ, policies, aftercare. Prices come from the service catalog only."""

from __future__ import annotations

from datetime import date

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import InvalidRequest, NotFound
from spa.models import KnowledgeArticle, Service
from spa.models.org import ROLES
from spa.services.textsearch import rank
from spa.services import permissions
from spa.tenancy import TenantContext



AUDIENCES = ("public", "internal")


def _check(fields: dict) -> dict:
    if fields.get("audience") is not None and fields["audience"] not in AUDIENCES:
        raise InvalidRequest(f"audience must be one of {AUDIENCES}", code="invalid_audience")
    if fields.get("roles"):
        roles = [r for r in fields["roles"].replace(" ", "").split(",") if r]
        if any(r not in ROLES for r in roles):
            raise InvalidRequest("Unknown role", code="invalid_roles")
        fields["roles"] = ",".join(roles)
    start, end = fields.get("effective_from"), fields.get("effective_to")
    if start and end and end < start:
        raise InvalidRequest("Ends before it starts", code="invalid_range")
    return fields


def in_force(today: date):
    """SQL condition: switched on and today within its dates."""
    return and_(KnowledgeArticle.is_active.is_(True),
                or_(KnowledgeArticle.effective_from.is_(None), KnowledgeArticle.effective_from <= today),
                or_(KnowledgeArticle.effective_to.is_(None), KnowledgeArticle.effective_to >= today))


def create_article(session: Session, ctx: TenantContext, *, title: str, body: str, tags: str = "", **more) -> KnowledgeArticle:
    ctx = permissions.require(session, ctx, "knowledge.configure")
    article = KnowledgeArticle(organization_id=ctx.organization_id, title=title.strip(), body=body.strip(), tags=tags,
                               **_check(more))
    session.add(article)
    session.commit()
    return article


def get_article(session: Session, ctx: TenantContext, article_id: str) -> KnowledgeArticle:
    article = session.get(KnowledgeArticle, article_id)
    if article is None or article.organization_id != ctx.organization_id:
        raise NotFound("Article not found")
    return article


def update_article(session: Session, ctx: TenantContext, article_id: str, **fields) -> KnowledgeArticle:
    ctx = permissions.require(session, ctx, "knowledge.configure")
    article = get_article(session, ctx, article_id)
    _check({"effective_from": article.effective_from, "effective_to": article.effective_to, **fields})
    if any(k in fields and fields[k] != getattr(article, k) for k in ("title", "body")):
        article.version += 1
    for name, value in fields.items():
        if value is None and name not in ("effective_from", "effective_to"):
            continue
        setattr(article, name, value)
    article.updated_at = timeutil.now()
    session.commit()
    return article


def list_articles(session: Session, ctx: TenantContext) -> list[KnowledgeArticle]:
    ctx = permissions.require(session, ctx, "knowledge.view")
    return list(session.execute(
        select(KnowledgeArticle).where(KnowledgeArticle.organization_id == ctx.organization_id)
        .order_by(KnowledgeArticle.title)
    ).scalars())


def search_articles(session: Session, organization_id: str, query: str, limit: int = 3) -> list[KnowledgeArticle]:
    articles = session.execute(
        select(KnowledgeArticle).where(
            KnowledgeArticle.organization_id == organization_id, KnowledgeArticle.audience == "public",
            in_force(timeutil.local_today("Asia/Ho_Chi_Minh")),
        )
    ).scalars().all()
    return rank(query, articles, lambda a: f"{a.title} {a.title} {a.tags} {a.body}", limit)


def search_services(session: Session, organization_id: str, query: str, limit: int = 5) -> list[Service]:
    services = session.execute(
        select(Service).where(Service.organization_id == organization_id, Service.is_active.is_(True))
    ).scalars().all()
    found = rank(query, services, lambda s: f"{s.name} {s.name} {s.code} {s.category} {s.description or ''}", limit)
    return found
