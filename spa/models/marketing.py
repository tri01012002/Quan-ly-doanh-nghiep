"""Marketing: campaigns (plan, budget, targets, approval), content from idea to published with its approvals and
history, results typed in per day, landing pages whose form creates customers, and comments on the fanpage."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.db import Base, UTCDateTime, new_id

PLATFORMS = ("facebook", "tiktok", "youtube", "instagram", "website", "zalo", "google", "landing_page", "print")
CAMPAIGN_STATUSES = ("draft", "pending", "approved", "running", "done", "cancelled")
CONTENT_KINDS = ("article", "image", "short_video", "video", "ad", "landing_page", "other")
# Contract 10.3: ý tưởng, đang thực hiện, chờ kiểm duyệt, chờ phê duyệt, đã duyệt, đã xuất bản, cần chỉnh sửa.
CONTENT_STATUSES = ("idea", "in_progress", "review", "approval", "approved", "published", "revise")
# Contract 10.1: the stages before review and approval; review, approval, publishing are the statuses above.
CONTENT_STEPS = ("research", "idea", "plan", "writing", "design", "production", "editing", "review", "approval",
                 "publish", "measure", "optimise")
COMMENT_STATUSES = ("new", "replied", "ignored")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


class MarketingCampaign(Base):
    __tablename__ = "marketing_campaigns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    company_id: Mapped[str | None] = mapped_column(ForeignKey("companies.id"))
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    objective: Mapped[str | None] = mapped_column(Text)
    audience: Mapped[str | None] = mapped_column(Text)
    positioning: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str | None] = mapped_column(Text)
    platforms: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    start_day: Mapped[date] = mapped_column(Date, nullable=False)
    end_day: Mapped[date] = mapped_column(Date, nullable=False)
    budget_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    resources: Mapped[str | None] = mapped_column(Text)
    target_leads: Mapped[int | None] = mapped_column(Integer)
    target_bookings: Mapped[int | None] = mapped_column(Integer)
    target_revenue_vnd: Mapped[int | None] = mapped_column(BigInteger)
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    decided_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decision_note: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_marketing_campaigns_code"),
        CheckConstraint(_in("status", CAMPAIGN_STATUSES), name="ck_marketing_campaigns_status"),
        CheckConstraint("end_day >= start_day", name="ck_marketing_campaigns_days"),
        CheckConstraint("budget_vnd >= 0", name="ck_marketing_campaigns_budget"),
    )


class ContentItem(Base):
    __tablename__ = "content_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    campaign_id: Mapped[str | None] = mapped_column(ForeignKey("marketing_campaigns.id"))
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="article")
    platforms: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="idea")
    idea: Mapped[str | None] = mapped_column(Text)
    script: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    visual_brief: Mapped[str | None] = mapped_column(Text)
    # Draft, final and source files: links to Tài liệu or a storage address, one per line.
    files: Mapped[str | None] = mapped_column(Text)
    file_format: Mapped[str | None] = mapped_column(String(200))
    # Contract 9.2-9.4: AI tools used, licences of third-party material, patient images only with permission.
    ai_tools: Mapped[str | None] = mapped_column(String(300))
    licence_note: Mapped[str | None] = mapped_column(String(500))
    is_medical: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    shows_patient: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    patient_consent_ref: Mapped[str | None] = mapped_column(String(300))
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    due_on: Mapped[date | None] = mapped_column(Date)
    publish_on: Mapped[date | None] = mapped_column(Date)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    approved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    published_url: Mapped[str | None] = mapped_column(String(500))
    reusable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_content_items_code"),
        CheckConstraint(_in("status", CONTENT_STATUSES), name="ck_content_items_status"),
        CheckConstraint(_in("kind", CONTENT_KINDS), name="ck_content_items_kind"),
        Index("ix_content_items_org", "organization_id", "status"),
        Index("ix_content_items_publish", "organization_id", "publish_on"),
    )


class ContentStep(Base):
    """One stage of making a piece of content: who does it, by when, and what came out of it."""

    __tablename__ = "content_steps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    content_id: Mapped[str] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), nullable=False)
    step: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    due_on: Mapped[date | None] = mapped_column(Date)
    output: Mapped[str | None] = mapped_column(String(1000))
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    done_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        UniqueConstraint("content_id", "step", name="uq_content_steps_step"),
        CheckConstraint(_in("step", CONTENT_STEPS), name="ck_content_steps_step"),
    )


class ContentEvent(Base):
    """History of a piece of content: who changed or decided what. ``snapshot`` keeps the text before a change."""

    __tablename__ = "content_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    content_id: Mapped[str] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str | None] = mapped_column(String(1000))
    snapshot: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_content_events_content", "content_id", "created_at"),)


class ContentMetric(Base):
    """Results of one published piece on one platform and day, typed in from the platform's own statistics."""

    __tablename__ = "content_metrics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    content_id: Mapped[str] = mapped_column(ForeignKey("content_items.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(String(16), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    reach: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    impressions: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    interactions: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    video_views: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    visits: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    cost_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    entered_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    entered_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (UniqueConstraint("content_id", "platform", "day", name="uq_content_metrics_day"),)


class LandingPage(Base):
    """A public page of the brand (/l/<slug>) with a form: what a visitor sends becomes a customer in the CRM."""

    __tablename__ = "landing_pages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(200))
    intro: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)
    theme: Mapped[str] = mapped_column(String(16), nullable=False, default="aesthetic")
    branch_id: Mapped[str | None] = mapped_column(ForeignKey("branches.id"))
    company_id: Mapped[str | None] = mapped_column(ForeignKey("companies.id"))
    campaign_id: Mapped[str | None] = mapped_column(ForeignKey("marketing_campaigns.id"))
    service_ids: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    show_prices: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    show_team: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    legal_text: Mapped[str | None] = mapped_column(Text)
    privacy_text: Mapped[str] = mapped_column(Text, nullable=False)
    button_label: Mapped[str] = mapped_column(String(60), nullable=False, default="Đăng ký tư vấn")
    thank_you: Mapped[str] = mapped_column(String(500), nullable=False,
                                           default="Cảm ơn anh/chị. Nhân viên sẽ gọi lại trong giờ làm việc.")
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (Index("ix_landing_pages_org", "organization_id"),)


class LandingVisit(Base):
    """How many times a page was opened and its form sent, per day (no cookies, no visitor data)."""

    __tablename__ = "landing_visits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    page_id: Mapped[str] = mapped_column(ForeignKey("landing_pages.id", ondelete="CASCADE"), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    views: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    leads: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (UniqueConstraint("page_id", "day", "source", name="uq_landing_visits_day"),)


class LeadSubmission(Base):
    """A form sent from a landing page: what they wrote, where they came from, and which customer it became."""

    __tablename__ = "lead_submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    page_id: Mapped[str] = mapped_column(ForeignKey("landing_pages.id"), nullable=False)
    campaign_id: Mapped[str | None] = mapped_column(ForeignKey("marketing_campaigns.id"))
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), nullable=False)
    is_new_customer: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    message: Mapped[str | None] = mapped_column(Text)
    utm_source: Mapped[str | None] = mapped_column(String(100))
    utm_medium: Mapped[str | None] = mapped_column(String(100))
    utm_campaign: Mapped[str | None] = mapped_column(String(100))
    # The privacy text the visitor agreed to, as it was shown.
    consent_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        Index("ix_lead_submissions_page", "page_id", "created_at"),
        Index("ix_lead_submissions_customer", "customer_id"),
    )


class PageComment(Base):
    """A comment on a post of the fanpage, followed until someone answers it on Facebook."""

    __tablename__ = "page_comments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    channel_account_id: Mapped[str] = mapped_column(ForeignKey("channel_accounts.id"), nullable=False)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False)
    post_id: Mapped[str | None] = mapped_column(String(128))
    author_name: Mapped[str | None] = mapped_column(String(200))
    text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="new")
    assigned_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    handled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    handled_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(String(500))

    __table_args__ = (
        UniqueConstraint("channel_account_id", "external_id", name="uq_page_comments_external"),
        CheckConstraint(_in("status", COMMENT_STATUSES), name="ck_page_comments_status"),
        Index("ix_page_comments_status", "organization_id", "status"),
    )
