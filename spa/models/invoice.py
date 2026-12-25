"""E-invoices (hóa đơn điện tử) made, numbered and signed here, under Nghị định 123/2020 as amended by
Nghị định 70/2025 and Thông tư 78/2021.

Everything happens in this system: the invoice data, its number, the XML in the tax authority's format, the
digital signature with the company's own certificate, the PDF-like view, the customer's lookup page, the
corrections and the tax figures. The single step that legally goes outside is sending the signed XML to the
tax authority (to get its code, "có mã"): a business that issues fewer than the threshold for direct
connection must do it through a licensed transmission service (T-VAN). That step sits behind a gateway
setting ("manual": download the XML and send it yourself; "demo": a simulated code for trying things out;
"sandbox": a test provider that checks the data and refuses what a real one would, with its error code).

Since 1 June 2025 an issued invoice is never cancelled: a mistake is fixed by a replacement invoice (thay
thế) or an adjustment invoice (điều chỉnh). Only a draft (no number yet) can be deleted.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column

from spa import timeutil
from spa.crypto import EncryptedText
from spa.db import Base, UTCDateTime, new_id

# VAT treatment of a line: not subject (khám chữa bệnh), not declared, or a rate in percent.
VAT_RATES = ("KCT", "KKKNT", "0", "5", "8", "10")
INVOICE_STATUSES = ("draft", "signed", "sent", "coded", "rejected", "replaced")
INVOICE_KINDS = ("normal", "summary", "replacement", "adjustment")
GATEWAYS = ("manual", "demo", "sandbox", "api")
AUTO_ISSUE = ("off", "paid", "completed")


class InvoiceSetting(Base):
    """The seller as printed on every invoice, the defaults and the signing certificate (one per company)."""

    __tablename__ = "invoice_settings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False, unique=True)
    legal_name: Mapped[str] = mapped_column(String(400), nullable=False)
    tax_code: Mapped[str] = mapped_column(String(14), nullable=False)
    address: Mapped[str] = mapped_column(String(400), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(200))
    bank_account: Mapped[str | None] = mapped_column(String(64))
    bank_name: Mapped[str | None] = mapped_column(String(200))
    # Template "1" = hóa đơn giá trị gia tăng; symbol letters after "C<yy>T" (e.g. "AA").
    series_letters: Mapped[str] = mapped_column(String(2), nullable=False, default="AA")
    prices_include_vat: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # VAT of a service without its own: dental care is not subject to VAT, beauty services are.
    vat_dental: Mapped[str] = mapped_column(String(8), nullable=False, default="KCT")
    vat_spa: Mapped[str] = mapped_column(String(8), nullable=False, default="10")
    vat_aesthetic: Mapped[str] = mapped_column(String(8), nullable=False, default="10")
    vat_other: Mapped[str] = mapped_column(String(8), nullable=False, default="10")
    # Company income tax rate used for the estimate on the tax page (percent).
    cit_rate: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    # Work done before this day was invoiced some other way: it is never offered for billing here.
    start_day: Mapped[date] = mapped_column(Date, nullable=False)
    gateway: Mapped[str] = mapped_column(String(16), nullable=False, default="manual")
    # PKCS#12 (.p12/.pfx) of the company's digital signature, base64, and its password: encrypted at rest.
    certificate_p12: Mapped[str | None] = mapped_column(EncryptedText)
    certificate_password: Mapped[str | None] = mapped_column(EncryptedText)
    certificate_subject: Mapped[str | None] = mapped_column(String(500))
    certificate_serial: Mapped[str | None] = mapped_column(String(80))
    certificate_issuer: Mapped[str | None] = mapped_column(String(500))
    certificate_not_after: Mapped[datetime | None] = mapped_column(UTCDateTime)
    certificate_is_test: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Gateway "api": where the signed XML is posted by itself (the tax authority's own connection once granted, or a
    # licensed transmitter), and the bearer token for it.
    api_url: Mapped[str | None] = mapped_column(String(300))
    api_token: Mapped[str | None] = mapped_column(EncryptedText)
    # Invoices made, signed and sent without anybody pressing a button (spa.services.auto_invoices): "paid" as soon
    # as the work is done and the customer owes nothing, "completed" as soon as the work is done, "off" by hand.
    auto_issue: Mapped[str] = mapped_column(String(16), nullable=False, default="off", server_default="off")
    # Every evening at this local time, one summary invoice for the day's work nobody took an invoice for.
    auto_summary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false())
    auto_summary_time: Mapped[str] = mapped_column(String(5), nullable=False, default="21:30", server_default="21:30")
    # One automatic run at a time: two workers never invoice the same work twice.
    auto_lock_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)

    __table_args__ = (
        CheckConstraint("gateway IN ('manual', 'demo', 'sandbox', 'api')", name="ck_invoice_settings_gateway"),
        CheckConstraint("auto_issue IN ('off', 'paid', 'completed')", name="ck_invoice_settings_auto"),
    )


class InvoiceSeries(Base):
    """Running invoice numbers: one sequence per symbol (template + year + letters), from 1 each year."""

    __tablename__ = "invoice_series"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    template: Mapped[str] = mapped_column(String(1), nullable=False, default="1")
    symbol: Mapped[str] = mapped_column(String(6), nullable=False)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (UniqueConstraint("organization_id", "template", "symbol", name="uq_invoice_series"),)


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    branch_id: Mapped[str] = mapped_column(ForeignKey("branches.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    # The invoice a replacement or adjustment fixes; the reason and the buyer agreement behind it.
    related_invoice_id: Mapped[str | None] = mapped_column(ForeignKey("invoices.id"))
    correction_reason: Mapped[str | None] = mapped_column(String(500))
    agreement_note: Mapped[str | None] = mapped_column(String(500))
    # Day of the work for a summary of the day's sales to people who took no invoice.
    summary_day: Mapped[date | None] = mapped_column(Date)
    template: Mapped[str] = mapped_column(String(1), nullable=False, default="1")
    symbol: Mapped[str | None] = mapped_column(String(6))
    number: Mapped[int | None] = mapped_column(Integer)
    issue_day: Mapped[date | None] = mapped_column(Date)
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    buyer_name: Mapped[str | None] = mapped_column(String(200))
    buyer_company: Mapped[str | None] = mapped_column(String(400))
    buyer_tax_code: Mapped[str | None] = mapped_column(String(14))
    buyer_id_number: Mapped[str | None] = mapped_column(String(12))
    buyer_address: Mapped[str | None] = mapped_column(String(400))
    buyer_email: Mapped[str | None] = mapped_column(String(200))
    buyer_phone: Mapped[str | None] = mapped_column(String(32))
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="TM/CK")
    note: Mapped[str | None] = mapped_column(String(500))
    subtotal_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    vat_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    xml: Mapped[str | None] = mapped_column(Text)
    gateway: Mapped[str | None] = mapped_column(String(16))
    is_test: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    authority_code: Mapped[str | None] = mapped_column(String(64))
    gateway_message: Mapped[str | None] = mapped_column(String(500))
    gateway_error_code: Mapped[str | None] = mapped_column(String(48))  # the provider's code when it refused
    lookup_code: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    # Made by the system (automatic issuing); created_by is then the owner, whose certificate signs it.
    is_auto: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=sa_false())
    next_send_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # gateway "api": when to try again
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=timeutil.now)
    signed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    signed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    coded_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'signed', 'sent', 'coded', 'rejected', 'replaced')",
                        name="ck_invoices_status"),
        CheckConstraint("kind IN ('normal', 'summary', 'replacement', 'adjustment')", name="ck_invoices_kind"),
        UniqueConstraint("organization_id", "template", "symbol", "number", name="uq_invoices_number"),
        Index("ix_invoices_branch_day", "branch_id", "issue_day"),
        Index("ix_invoices_customer", "customer_id"),
    )


class InvoiceLine(Base):
    """One line. ``booking_id`` / ``plan_item_id`` mark the work it bills, so nothing is billed twice."""

    __tablename__ = "invoice_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    service_id: Mapped[str | None] = mapped_column(ForeignKey("services.id"))
    code: Mapped[str | None] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="Lần")
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # As charged to the customer (VAT included when prices include VAT), before and after the discount.
    list_amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    vat_rate: Mapped[str] = mapped_column(String(8), nullable=False)
    # Split for the invoice: before tax, the discount before tax, and the tax.
    unit_price_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    net_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tax_vnd: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    booking_id: Mapped[str | None] = mapped_column(ForeignKey("bookings.id"))
    plan_item_id: Mapped[str | None] = mapped_column(ForeignKey("treatment_plan_items.id"))
    work_day: Mapped[date | None] = mapped_column(Date)

    __table_args__ = (
        Index("ix_invoice_lines_invoice", "invoice_id", "position"),
        Index("ix_invoice_lines_booking", "booking_id"),
        Index("ix_invoice_lines_plan_item", "plan_item_id"),
    )
