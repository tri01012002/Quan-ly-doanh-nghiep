"""What staff say on the phone (contract 5.2): the script of each stage, tips per service group, frequent questions,
answers to objections and the recording notice, in several languages. Staff see approved ones; an edit takes the
approval away until a manager approves again."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.errors import Conflict, InvalidRequest, NotFound
from spa.models import CallGuide, User
from spa.models.care import CALL_STAGES, GUIDE_KINDS, GUIDE_LANGUAGES
from spa.models.catalog import SERVICE_CATEGORIES
from spa.services import knowledge, permissions
from spa.services.textsearch import rank
from spa.tenancy import TenantContext

READERS = ("owner", "manager", "receptionist", "telesale", "doctor", "marketing", "technician", "assistant")
KIND_LABELS = {"stage": "Kịch bản theo giai đoạn", "tip": "Gợi ý tư vấn", "faq": "Câu hỏi thường gặp", "objection": "Xử lý từ chối",
               "notice": "Thông báo ghi âm"}
STAGE_LABELS = {"opening": "Mở đầu", "discovery": "Tìm hiểu nhu cầu", "consulting": "Tư vấn", "objection": "Xử lý từ chối",
                "closing": "Chốt lịch hẹn", "follow_up": "Chăm sóc sau cuộc gọi"}
LANGUAGE_LABELS = {"vi": "Tiếng Việt", "en": "English", "ko": "한국어", "ja": "日本語", "zh": "中文"}

# Neutral first drafts: no price, no promise, no medical claim. The spa fills in the brackets and approves them.
STARTERS = (
    ("notice", None, "Thông báo ghi âm cuộc gọi",
     "Cuộc gọi này được ghi âm để nâng cao chất lượng phục vụ. Nếu anh/chị không đồng ý, em sẽ dừng ghi âm và vẫn tiếp tục "
     "hỗ trợ anh/chị ạ."),
    ("stage", "opening", "Mở đầu cuộc gọi",
     "Dạ em chào anh/chị [tên khách]. Em là [tên nhân viên], gọi từ [tên cơ sở].\nAnh/chị có để lại thông tin quan tâm tới "
     "[dịch vụ]. Anh/chị tiện nói chuyện khoảng 3 phút không ạ?"),
    ("stage", "discovery", "Tìm hiểu nhu cầu",
     "1. Anh/chị đang quan tâm điều gì nhất ở [dịch vụ] ạ?\n2. Trước đây anh/chị đã làm dịch vụ này ở đâu chưa?\n"
     "3. Anh/chị dự định làm trong khoảng thời gian nào?\n4. Anh/chị có đang điều trị hoặc dùng thuốc gì cần bác sĩ biết trước không ạ?"),
    ("stage", "consulting", "Tư vấn",
     "Giới thiệu dịch vụ theo đúng mô tả trong danh mục.\nBáo giá đúng bảng giá, không tự hứa giảm giá.\n"
     "Câu hỏi về bệnh lý, thuốc, chống chỉ định: mời khách khám với bác sĩ, không tự kết luận."),
    ("objection", None, "Khách nói giá cao",
     "Dạ em hiểu ạ. Anh/chị đang so sánh với dịch vụ nào để em giải thích phần khác nhau?\n[Nêu những gì đã bao gồm trong giá "
     "theo bảng giá]\nNếu cần ưu đãi thêm, em gửi yêu cầu để quản lý duyệt rồi báo lại anh/chị."),
    ("objection", None, "Khách nói để suy nghĩ thêm",
     "Dạ vâng ạ. Anh/chị còn băn khoăn điểm nào để em gửi thêm thông tin?\nEm xin phép gọi lại vào [ngày, giờ khách chọn] được không ạ?"),
    ("stage", "closing", "Chốt lịch hẹn",
     "Em còn lịch lúc [giờ 1] hoặc [giờ 2], anh/chị chọn giờ nào ạ?\nEm xác nhận lại: [dịch vụ], [ngày giờ], tại [địa chỉ].\n"
     "Em có thể gửi tin nhắc lịch qua Zalo cho anh/chị không ạ?"),
    ("stage", "follow_up", "Khách yêu cầu ngừng liên hệ",
     "Dạ em ghi nhận và xin lỗi vì đã làm phiền. Bên em sẽ không gọi hay nhắn tin quảng cáo cho anh/chị nữa.\n"
     "(Chọn kết quả «Yêu cầu ngừng liên hệ tiếp thị» trong nhiệm vụ)"),
)


def _out(guide: CallGuide, names: dict[str, str]) -> dict:
    return {"id": guide.id, "kind": guide.kind, "kind_label": KIND_LABELS[guide.kind], "stage": guide.stage,
            "stage_label": STAGE_LABELS.get(guide.stage), "category": guide.category, "language": guide.language, "title": guide.title,
            "body": guide.body, "sort_order": guide.sort_order, "is_active": guide.is_active, "approved": guide.approved_at is not None,
            "approved_by": names.get(guide.approved_by_user_id), "approved_at": guide.approved_at, "updated_at": guide.updated_at}


def options() -> dict:
    return {"kinds": KIND_LABELS, "stages": STAGE_LABELS, "languages": LANGUAGE_LABELS}


def _names(session: Session, rows: list[CallGuide]) -> dict[str, str]:
    ids = {r.approved_by_user_id for r in rows if r.approved_by_user_id}
    return dict(session.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all()) if ids else {}


def list_guides(session: Session, ctx: TenantContext, *, manage: bool = False) -> dict:
    """The approved ones in use; ``manage`` (managers) adds drafts and turned-off ones."""
    ctx = permissions.require(session, ctx, "guides.edit" if manage else "guides.view")
    query = select(CallGuide).where(CallGuide.organization_id == ctx.organization_id)
    if not manage:
        query = query.where(CallGuide.is_active.is_(True), CallGuide.approved_at.is_not(None))
    rows = list(session.execute(query.order_by(CallGuide.sort_order, CallGuide.created_at)).scalars())
    order = {s: i for i, s in enumerate((*CALL_STAGES, None))}
    kinds = {k: i for i, k in enumerate(("notice", "stage", "tip", "faq", "objection"))}
    rows.sort(key=lambda g: (kinds[g.kind], order[g.stage], g.sort_order))
    names = _names(session, rows)
    return {**options(), "guides": [_out(g, names) for g in rows]}


def suggest(session: Session, ctx: TenantContext, *, q: str, language: str = "vi", category: str | None = None) -> list[dict]:
    """What to answer: approved guides and articles whose words match what the customer said."""
    ctx = permissions.require(session, ctx, "guides.view")
    rows = list(session.execute(select(CallGuide).where(
        CallGuide.organization_id == ctx.organization_id, CallGuide.is_active.is_(True), CallGuide.approved_at.is_not(None),
        CallGuide.language == language, CallGuide.kind.in_(("faq", "objection", "tip")))).scalars())
    if category:
        rows = [g for g in rows if g.category in (None, category)]
    found = [{"source": KIND_LABELS[g.kind], "id": g.id, "title": g.title, "body": g.body}
             for g in rank(q, rows, lambda g: f"{g.title} {g.title} {g.body}", 4)]
    if language == "vi":  # the knowledge base is in Vietnamese
        found += [{"source": "Kho kiến thức", "id": a.id, "title": a.title, "body": a.body}
                  for a in knowledge.search_articles(session, ctx.organization_id, q, 2)]
    return found


def save(session: Session, ctx: TenantContext, guide_id: str | None, **fields) -> dict:
    ctx = permissions.require(session, ctx, "guides.edit")
    if guide_id is None:
        guide = CallGuide(organization_id=ctx.organization_id, created_by_user_id=ctx.user_id, kind="stage", title="", body="",
                          language="vi")
    else:
        guide = _load(session, ctx, guide_id)
    changed = False
    for key, value in fields.items():
        if key in ("title", "body"):
            value = (value or "").strip()
        if key in ("stage", "category"):
            value = value or None
        if getattr(guide, key) != value:
            changed = changed or key not in ("sort_order", "is_active")
            setattr(guide, key, value)
    if guide.kind not in GUIDE_KINDS or guide.language not in GUIDE_LANGUAGES or (guide.stage and guide.stage not in CALL_STAGES):
        raise InvalidRequest("Unknown kind, stage or language", code="guide_kind")
    if guide.category and guide.category not in SERVICE_CATEGORIES:
        raise InvalidRequest("Unknown service group", code="invalid_category")
    if guide.kind == "stage" and not guide.stage:
        raise InvalidRequest("Pick the stage of the call", code="guide_stage")
    if not guide.title or not guide.body or len(guide.title) > 300 or len(guide.body) > 8000:
        raise InvalidRequest("A guide needs a title and a text", code="guide_text")
    if changed:
        guide.approved_at = guide.approved_by_user_id = None
    guide.updated_at = timeutil.now()
    session.add(guide)
    session.commit()
    return _out(guide, _names(session, [guide]))


def _load(session: Session, ctx: TenantContext, guide_id: str) -> CallGuide:
    guide = session.get(CallGuide, guide_id)
    if guide is None or guide.organization_id != ctx.organization_id:
        raise NotFound("Guide not found", code="guide_not_found")
    return guide


def approve(session: Session, ctx: TenantContext, guide_id: str) -> dict:
    ctx = permissions.require(session, ctx, "guides.approve")
    guide = _load(session, ctx, guide_id)
    if guide.approved_at is not None:
        raise Conflict("Already approved", code="guide_approved")
    if "[" in guide.body and "]" in guide.body and guide.kind == "notice":
        raise InvalidRequest("Fill in the text in brackets first", code="guide_placeholder")
    guide.approved_at, guide.approved_by_user_id = timeutil.now(), ctx.user_id
    session.commit()
    return _out(guide, _names(session, [guide]))


def delete(session: Session, ctx: TenantContext, guide_id: str) -> None:
    ctx = permissions.require(session, ctx, "guides.delete")
    session.delete(_load(session, ctx, guide_id))
    session.commit()


def add_starters(session: Session, ctx: TenantContext) -> dict:
    """Neutral drafts to start from; staff do not see them until a manager has edited and approved each one."""
    ctx = permissions.require(session, ctx, "guides.edit")
    have = set(session.execute(select(CallGuide.title).where(CallGuide.organization_id == ctx.organization_id)).scalars())
    for order, (kind, stage, title, body) in enumerate(STARTERS):
        if title not in have:
            session.add(CallGuide(organization_id=ctx.organization_id, kind=kind, stage=stage, title=title, body=body,
                                  sort_order=order, created_by_user_id=ctx.user_id))
    session.commit()
    return list_guides(session, ctx, manage=True)
