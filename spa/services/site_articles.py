"""Content production: idea -> plan -> production -> two approvals -> published (test sheet Điều 9, 10, 11).

* Every step is written to the history with the person, the time and the version; versions keep their text.
* Approval is by two different people, neither of them the author. Medical content also needs a doctor's approval of
  the same version. Content made with AI needs the licence / consent of what it uses before it goes for approval.
* Changing the title or text at any later point makes a new version: approvals fall away, the published copy stays
  as it was approved until the new version is approved and published.
* A translation remembers the version it was made from. When the original changes it is marked for review and
  cannot be published until someone goes over it.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import SiteArticleEvent, SiteArticle, Customer, DriveFile, Membership, User  # noqa: F401
from spa.models.operations import ARTICLE_KINDS, ARTICLE_STAGES
from spa.services import permissions, workspace
from spa.services.customers import LANGUAGES
from spa.tenancy import TenantContext

STAGE_LABELS = {"idea": "Ý tưởng", "planned": "Đã lên kế hoạch", "producing": "Đang sản xuất", "review1": "Chờ duyệt cấp 1",
                "review2": "Chờ duyệt cấp 2", "approved": "Đã duyệt", "published": "Đã xuất bản", "archived": "Lưu trữ"}
TEXT_FIELDS = ("title", "body")
FIELDS = ("title", "body", "kind", "channel", "brief", "kpi", "owner_user_id", "deadline", "is_medical", "uses_ai",
          "license_note", "file_id", "show_on_site")


def _viewer(session: Session, ctx: TenantContext) -> None:
    if not any(permissions.has(session, ctx, p) for p in ("marketing.manage", "marketing.approve", "marketing.review")):
        permissions.require(session, ctx, "marketing.manage")


def _get(session: Session, ctx: TenantContext, item_id: str) -> SiteArticle:
    _viewer(session, ctx)
    item = session.get(SiteArticle, item_id)
    if item is None or item.organization_id != ctx.organization_id:
        raise NotFound("Content not found", code="content_not_found")
    return item


def _event(session: Session, ctx: TenantContext, item: SiteArticle, action: str, note: str | None = None, *,
           text: bool = False) -> None:
    session.flush()
    seq = session.execute(select(func.coalesce(func.max(SiteArticleEvent.seq), 0)).where(
        SiteArticleEvent.item_id == item.id)).scalar_one() + 1
    session.add(SiteArticleEvent(item_id=item.id, seq=seq, version=item.version, action=action, note=(note or "").strip()[:500] or None,
                             title=item.title if text else None, body=item.body if text else None, user_id=ctx.user_id))
    item.updated_at = timeutil.now()


def _check(session: Session, ctx: TenantContext, fields: dict) -> dict:
    if "title" in fields:
        fields["title"] = (fields["title"] or "").strip()[:300]
        if not fields["title"]:
            raise InvalidRequest("Give it a title", code="content_title")
    if fields.get("kind") is not None and fields["kind"] not in ARTICLE_KINDS:
        raise InvalidRequest("Unknown kind", code="content_kind")
    if fields.get("owner_user_id") and session.execute(select(Membership.id).where(
            Membership.organization_id == ctx.organization_id, Membership.user_id == fields["owner_user_id"],
            Membership.status == "active")).first() is None:
        raise InvalidRequest("Unknown person", code="content_owner")
    if fields.get("file_id"):
        workspace.download(session, ctx, fields["file_id"])  # must exist and be open to whoever attaches it
    return fields


def create(session: Session, ctx: TenantContext, **fields) -> dict:
    permissions.require(session, ctx, "marketing.manage")
    fields = _check(session, ctx, {k: v for k, v in fields.items() if k in FIELDS and v is not None})
    if "title" not in fields:
        raise InvalidRequest("Give it a title", code="content_title")
    item = _new(session, ctx, language="vi", **fields)
    _event(session, ctx, item, "created", text=True)
    session.commit()
    return out(session, ctx, item.id)


def _new(session: Session, ctx: TenantContext, **fields) -> SiteArticle:
    year = timeutil.local_today("Asia/Ho_Chi_Minh").year
    prefix = f"BW{year}-"
    last = session.execute(select(func.max(SiteArticle.code)).where(
        SiteArticle.organization_id == ctx.organization_id, SiteArticle.code.like(f"{prefix}%"))).scalar()
    item = SiteArticle(organization_id=ctx.organization_id, code=f"{prefix}{int(last[len(prefix):]) + 1 if last else 1:04d}",
                       created_by_user_id=ctx.user_id, **{"owner_user_id": ctx.user_id, "body": "", **fields})
    session.add(item)
    session.flush()
    return item


def translate(session: Session, ctx: TenantContext, item_id: str, language: str) -> dict:
    """A translation to work on, starting from the approved text of the original."""
    permissions.require(session, ctx, "marketing.manage")
    source = _get(session, ctx, item_id)
    if source.source_item_id:
        raise InvalidRequest("Translate the original, not a translation", code="content_translate_original")
    if source.approved_version is None:
        raise Conflict("Approve the original first", code="content_not_approved")
    if language not in LANGUAGES or language == source.language:
        raise InvalidRequest("Pick another language", code="invalid_language")
    if session.execute(select(SiteArticle.id).where(SiteArticle.source_item_id == source.id,
                                                    SiteArticle.language == language)).first():
        raise Conflict("This translation already exists", code="content_translation_exists")
    item = _new(session, ctx, language=language, kind="translation", title=source.title, body=source.body,
                channel=source.channel, is_medical=source.is_medical, source_item_id=source.id,
                source_version=source.approved_version, stage="producing", show_on_site=source.show_on_site)
    _event(session, ctx, item, "created", f"Dịch từ {source.code} bản {source.approved_version}", text=True)
    session.commit()
    return out(session, ctx, item.id)


def update(session: Session, ctx: TenantContext, item_id: str, *, expected_version: int | None = None, **fields) -> dict:
    permissions.require(session, ctx, "marketing.manage")
    item = _get(session, ctx, item_id)
    if item.stage == "archived":
        raise Conflict("Archived", code="content_archived")
    if expected_version is not None and expected_version != item.version:
        raise Conflict("Somebody changed it meanwhile", code="version_mismatch")
    fields = _check(session, ctx, {k: v for k, v in fields.items() if k in FIELDS})
    changed = {k for k, v in fields.items() if getattr(item, k) != v}
    if not changed:
        return out(session, ctx, item.id)
    for key in changed:
        setattr(item, key, fields[key])
    # What was approved is the text, the picture and whether it is medical: any of them changed means approving again.
    if changed & {*TEXT_FIELDS, "file_id", "is_medical", "uses_ai", "license_note"} and item.stage not in ("idea", "planned", "producing"):
        item.version += 1
        item.stage = "producing"
        item.first_approver_id = item.final_approver_id = None
        _event(session, ctx, item, "changed", "Sửa sau khi gửi duyệt: cần duyệt lại", text=True)
    else:
        _event(session, ctx, item, "edited", ", ".join(sorted(changed)), text=bool(changed & set(TEXT_FIELDS)))
    session.commit()
    return out(session, ctx, item.id)


def outdated(session: Session, item: SiteArticle) -> bool:
    if not item.source_item_id:
        return False
    source = session.get(SiteArticle, item.source_item_id)
    return source.version > (item.source_version or 0)


def _need(condition, message: str, code: str) -> None:
    if not condition:
        raise Conflict(message, code=code)


def act(session: Session, ctx: TenantContext, item_id: str, action: str, note: str | None = None) -> dict:
    item = _get(session, ctx, item_id)
    note = (note or "").strip() or None
    if action in ("plan", "produce", "submit", "reviewed_source", "archive"):
        permissions.require(session, ctx, "marketing.manage")
    if action == "plan":
        _need(item.stage == "idea", "Only an idea is planned", "content_stage")
        _need(item.owner_user_id and item.deadline and item.brief, "Fill in the person, the deadline and the brief", "content_plan_missing")
        item.stage = "planned"
    elif action == "produce":
        _need(item.stage == "planned", "Plan it first", "content_stage")
        item.stage = "producing"
    elif action == "submit":
        _need(item.stage == "producing", "Not in production", "content_stage")
        _need(item.body.strip() or item.file_id, "There is nothing to approve yet", "content_empty")
        _need(not item.uses_ai or (item.license_note or "").strip(), "Say where the AI images, voices and faces come from", "content_license")
        _need(not outdated(session, item), "The original changed: go over the translation first", "content_translation_outdated")
        item.stage = "review1"
    elif action == "approve":
        permissions.require(session, ctx, "marketing.approve")
        _need(item.stage in ("review1", "review2"), "Not waiting for approval", "content_stage")
        _need(ctx.user_id not in (item.owner_user_id, item.created_by_user_id), "Someone else must approve your own content", "content_self_approval")
        if item.stage == "review1":
            item.first_approver_id, item.stage = ctx.user_id, "review2"
            action = "approved_1"
        else:
            _need(ctx.user_id != item.first_approver_id, "The second approval is by another person", "content_same_approver")
            item.final_approver_id, item.stage, item.approved_version = ctx.user_id, "approved", item.version
            action = "approved_2"
    elif action == "approve_medical":
        permissions.require(session, ctx, "marketing.review")
        _need(item.is_medical, "Not medical content", "content_not_medical")
        _need(item.stage in ("review1", "review2", "approved"), "Not waiting for approval", "content_stage")
        _need(ctx.user_id not in (item.owner_user_id, item.created_by_user_id), "Someone else must approve your own content", "content_self_approval")
        item.medical_version, item.medical_approver_id = item.version, ctx.user_id
    elif action == "return":
        if not permissions.has(session, ctx, "marketing.review"):
            permissions.require(session, ctx, "marketing.approve")
        _need(item.stage in ("review1", "review2", "approved"), "Not waiting for approval", "content_stage")
        if not note:
            raise InvalidRequest("Say what to change", code="content_note_required")
        item.stage, item.first_approver_id, item.final_approver_id = "producing", None, None
    elif action == "publish":
        permissions.require(session, ctx, "marketing.approve")
        _need(item.stage == "approved" and item.approved_version == item.version, "Not approved yet", "content_not_approved")
        _need(not item.is_medical or item.medical_version == item.version, "A doctor must approve medical content first", "content_medical_missing")
        _need(not outdated(session, item), "The original changed: go over the translation first", "content_translation_outdated")
        item.stage, item.published_at, item.published_version = "published", timeutil.now(), item.version
        item.published_title, item.published_body = item.title, item.body
    elif action == "unpublish":
        permissions.require(session, ctx, "marketing.approve")
        _need(item.published_version is not None, "Not published", "content_stage")
        item.published_at = item.published_version = item.published_title = item.published_body = None
        if item.stage == "published":
            item.stage = "approved"
    elif action == "reviewed_source":
        _need(item.source_item_id, "Not a translation", "content_stage")
        source = session.get(SiteArticle, item.source_item_id)
        _need(source.approved_version == source.version, "Approve the original first", "content_not_approved")
        item.source_version = source.version
        if item.stage not in ("producing", "idea", "planned"):
            item.version += 1
            item.stage, item.first_approver_id, item.final_approver_id = "producing", None, None
        note = note or f"Đã rà soát theo {source.code} bản {source.version}"
    elif action == "archive":
        item.stage = "archived"
        item.published_at = item.published_version = item.published_title = item.published_body = None
    else:
        raise InvalidRequest("Unknown action", code="content_action")
    _event(session, ctx, item, action, note)
    session.commit()
    return out(session, ctx, item.id)


# --------------------------------------------------------------------------- reading


def _row(session: Session, item: SiteArticle, names: dict, today: date) -> dict:
    keys = ("id", "code", "title", "kind", "channel", "language", "stage", "version", "approved_version", "owner_user_id",
            "deadline", "is_medical", "medical_version", "uses_ai", "file_id", "source_item_id", "source_version",
            "show_on_site", "published_at", "published_version", "updated_at")
    return {**{k: getattr(item, k) for k in keys}, "stage_label": STAGE_LABELS[item.stage],
            "owner_name": names.get(item.owner_user_id), "outdated": outdated(session, item),
            "late": bool(item.deadline and item.deadline < today and item.stage not in ("published", "archived"))}


def _names(session: Session, ctx: TenantContext) -> dict[str, str]:
    return dict(session.execute(select(User.id, User.full_name).join(Membership, Membership.user_id == User.id).where(
        Membership.organization_id == ctx.organization_id)).all())


def listing(session: Session, ctx: TenantContext, *, stage: str | None = None, q: str | None = None) -> dict:
    _viewer(session, ctx)
    query = select(SiteArticle).where(SiteArticle.organization_id == ctx.organization_id)
    if stage:
        query = query.where(SiteArticle.stage == stage)
    rows = session.execute(query.order_by(SiteArticle.updated_at.desc()).limit(500)).scalars().all()
    if q:
        from spa.services.textsearch import fold  # noqa: PLC0415

        rows = [r for r in rows if fold(q) in fold(f"{r.code} {r.title} {r.channel or ''}")]
    names, today = _names(session, ctx), timeutil.local_today("Asia/Ho_Chi_Minh")
    counts = dict(session.execute(select(SiteArticle.stage, func.count()).where(
        SiteArticle.organization_id == ctx.organization_id).group_by(SiteArticle.stage)).all())
    return {"items": [_row(session, r, names, today) for r in rows], "counts": {s: counts.get(s, 0) for s in ARTICLE_STAGES},
            "stages": STAGE_LABELS, "people": [{"user_id": k, "full_name": v} for k, v in sorted(names.items(), key=lambda x: x[1])]}


def out(session: Session, ctx: TenantContext, item_id: str) -> dict:
    item = _get(session, ctx, item_id)
    names = _names(session, ctx)
    events = session.execute(select(SiteArticleEvent).where(SiteArticleEvent.item_id == item.id).order_by(SiteArticleEvent.seq.desc())).scalars()
    source = session.get(SiteArticle, item.source_item_id) if item.source_item_id else None
    f = session.get(DriveFile, item.file_id) if item.file_id else None
    return {**_row(session, item, names, timeutil.local_today("Asia/Ho_Chi_Minh")),
            **{k: getattr(item, k) for k in ("brief", "kpi", "body", "license_note", "published_title")},
            "first_approver": names.get(item.first_approver_id), "final_approver": names.get(item.final_approver_id),
            "medical_approver": names.get(item.medical_approver_id), "file_name": f.name if f else None,
            "source": {"id": source.id, "code": source.code, "title": source.title, "version": source.version,
                       "body": source.body} if source else None,
            "translations": [{"id": t.id, "code": t.code, "language": t.language, "stage_label": STAGE_LABELS[t.stage],
                              "outdated": outdated(session, t)} for t in session.execute(select(SiteArticle).where(
                                  SiteArticle.source_item_id == item.id)).scalars()],
            "events": [{"version": e.version, "action": e.action, "note": e.note, "by": names.get(e.user_id),
                        "at": e.created_at, "title": e.title, "body": e.body} for e in events],
            "can_edit": permissions.has(session, ctx, "marketing.manage"),
            "can_approve": permissions.has(session, ctx, "marketing.approve"),
            "can_approve_medical": permissions.has(session, ctx, "marketing.review")}


def published(session: Session, organization_id: str, language: str) -> list[SiteArticle]:
    """What the public website shows: the approved copy only, in this language."""
    return list(session.execute(select(SiteArticle).where(
        SiteArticle.organization_id == organization_id, SiteArticle.language == language,
        SiteArticle.show_on_site.is_(True), or_(SiteArticle.channel.is_(None), SiteArticle.channel != "Chính sách"),
        SiteArticle.published_version.is_not(None))
        .order_by(SiteArticle.published_at.desc()).limit(30)).scalars())
