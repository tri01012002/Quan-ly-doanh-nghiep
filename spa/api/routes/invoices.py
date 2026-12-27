"""E-invoices (settings, certificate, drafts, issuing, corrections), tax figures and the customer's lookup
page."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import HTMLResponse

from spa import ratelimit
from spa.api.deps import ContextDep, SessionDep, client_ip
from spa.errors import NotFound
from spa.schemas.api import (
    AdjustmentIn,
    AuthorityIn,
    CertificateIn,
    CorrectionIn,
    DaySummaryIn,
    InvoiceIn,
    InvoiceProfileIn,
    InvoiceSettingsIn,
    InvoiceUpdate,
)
from spa.services import auto_invoices, invoices, security, tax

router = APIRouter(tags=["invoices"])
# Public: what the customer opens with the lookup code printed on the invoice.
page_router = APIRouter(prefix="/tra-cuu", include_in_schema=False)

PAGE_HEADERS = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'self'",
                "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
                "X-Robots-Tag": "noindex"}


@router.get("/invoice-settings")
def get_settings(session: SessionDep, ctx: ContextDep) -> dict:
    return invoices.get_settings(session, ctx)


@router.put("/invoice-settings")
def save_settings(body: InvoiceSettingsIn, session: SessionDep, ctx: ContextDep) -> dict:
    return invoices.save_settings(session, ctx, **body.model_dump(exclude_unset=True))


@router.put("/invoice-settings/certificate")
def set_certificate(body: CertificateIn, session: SessionDep, ctx: ContextDep) -> dict:
    return invoices.set_certificate(session, ctx, **body.model_dump())


@router.post("/invoice-settings/test-certificate")
def test_certificate(session: SessionDep, ctx: ContextDep) -> dict:
    return invoices.make_test_certificate(session, ctx)


@router.delete("/invoice-settings/certificate")
def remove_certificate(session: SessionDep, ctx: ContextDep) -> dict:
    return invoices.remove_certificate(session, ctx)


@router.get("/invoices")
def list_invoices(branch_id: str, session: SessionDep, ctx: ContextDep, month: str | None = None,
                  status: str | None = None, customer_id: str | None = None) -> dict:
    return invoices.list_invoices(session, ctx, branch_id=branch_id, month=month, status=status,
                                  customer_id=customer_id)


@router.get("/invoices/unbilled")
def unbilled(branch_id: str, session: SessionDep, ctx: ContextDep, customer_id: str | None = None,
             day: date | None = None) -> dict:
    return invoices.unbilled(session, ctx, branch_id, customer_id=customer_id, day=day)


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
def create_invoice(body: InvoiceIn, session: SessionDep, ctx: ContextDep) -> dict:
    invoice = invoices.create_for_customer(session, ctx, **body.model_dump(exclude_none=True))
    return invoices.get_invoice(session, ctx, invoice.id)


@router.post("/invoices/day-summary", status_code=status.HTTP_201_CREATED)
def day_summary(body: DaySummaryIn, session: SessionDep, ctx: ContextDep) -> dict:
    invoice = invoices.create_day_summary(session, ctx, branch_id=body.branch_id, day=body.day)
    return invoices.get_invoice(session, ctx, invoice.id)


@router.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return invoices.get_invoice(session, ctx, invoice_id)


@router.patch("/invoices/{invoice_id}")
def update_invoice(invoice_id: str, body: InvoiceUpdate, session: SessionDep, ctx: ContextDep) -> dict:
    invoices.update_draft(session, ctx, invoice_id, **body.model_dump(exclude_unset=True))
    return invoices.get_invoice(session, ctx, invoice_id)


@router.delete("/invoices/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice(invoice_id: str, session: SessionDep, ctx: ContextDep) -> Response:
    invoices.delete_draft(session, ctx, invoice_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/invoices/{invoice_id}/issue")
def issue(invoice_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    invoices.issue(session, ctx, invoice_id)
    invoices.transmit(session, invoice_id)  # gateway "api" only
    return invoices.get_invoice(session, ctx, invoice_id)


@router.post("/invoices/{invoice_id}/resend")
def resend(invoice_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    invoices.resend(session, ctx, invoice_id)
    return invoices.get_invoice(session, ctx, invoice_id)


@router.get("/invoice-profiles/{customer_id}")
def get_profile(customer_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return auto_invoices.get_profile(session, ctx, customer_id)


@router.put("/invoice-profiles/{customer_id}")
def save_profile(customer_id: str, body: InvoiceProfileIn, session: SessionDep, ctx: ContextDep) -> dict:
    return auto_invoices.save_profile(session, ctx, customer_id, **body.model_dump())


@router.post("/invoices/{invoice_id}/authority")
def authority(invoice_id: str, body: AuthorityIn, session: SessionDep, ctx: ContextDep) -> dict:
    invoices.record_authority(session, ctx, invoice_id, **body.model_dump())
    return invoices.get_invoice(session, ctx, invoice_id)


@router.post("/invoices/{invoice_id}/replace", status_code=status.HTTP_201_CREATED)
def replace(invoice_id: str, body: CorrectionIn, session: SessionDep, ctx: ContextDep) -> dict:
    invoice = invoices.replace(session, ctx, invoice_id, **body.model_dump())
    return invoices.get_invoice(session, ctx, invoice.id)


@router.post("/invoices/{invoice_id}/adjust", status_code=status.HTTP_201_CREATED)
def adjust(invoice_id: str, body: AdjustmentIn, session: SessionDep, ctx: ContextDep) -> dict:
    data = body.model_dump()
    invoice = invoices.adjust(session, ctx, invoice_id, **data)
    return invoices.get_invoice(session, ctx, invoice.id)


@router.get("/invoices/{invoice_id}/xml")
def invoice_xml(invoice_id: str, request: Request, session: SessionDep, ctx: ContextDep) -> Response:
    name, xml = invoices.xml_document(session, ctx, invoice_id)
    security.record(session, ctx, "export", label=f"Hóa đơn {name}", rows=1, ip=client_ip(request))
    return Response(xml, media_type="application/xml; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/invoices/{invoice_id}/verify")
def verify(invoice_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return invoices.verify_invoice(session, ctx, invoice_id)


@router.get("/invoices/{invoice_id}/html", response_class=HTMLResponse)
def invoice_html(invoice_id: str, session: SessionDep, ctx: ContextDep) -> HTMLResponse:
    return HTMLResponse(invoices.invoice_html(session, ctx, invoice_id))


@router.get("/tax/vat")
def vat(period: str, session: SessionDep, ctx: ContextDep) -> dict:
    return tax.vat(session, ctx, period)


@router.get("/tax/income")
def income(year: int, session: SessionDep, ctx: ContextDep) -> dict:
    return tax.income_tax(session, ctx, year)


@page_router.get("/{code}", response_class=HTMLResponse)
def lookup_page(code: str, session: SessionDep, request: Request) -> HTMLResponse:
    ip = client_ip(request)
    ratelimit.invoice_lookup.check(ip)
    try:
        invoice = invoices.lookup(session, code)
    except NotFound:
        ratelimit.invoice_lookup.miss(ip)
        return HTMLResponse("<!DOCTYPE html><meta charset='utf-8'><title>Không tìm thấy</title>"
                            "<p style='font-family:Arial'>Không tìm thấy hóa đơn với mã tra cứu này.</p>",
                            status_code=404, headers=PAGE_HEADERS)
    return HTMLResponse(invoices.render_html(session, invoice), headers=PAGE_HEADERS)


@page_router.get("/{code}/xml")
def lookup_xml(code: str, session: SessionDep, request: Request) -> Response:
    ip = client_ip(request)
    ratelimit.invoice_lookup.check(ip)
    try:
        invoice = invoices.lookup(session, code)
    except NotFound:
        ratelimit.invoice_lookup.miss(ip)
        raise
    return Response(invoice.xml, media_type="application/xml; charset=utf-8", headers={
        **PAGE_HEADERS, "Content-Disposition": f'attachment; filename="{invoice.symbol}-{invoice.number:08d}.xml"'})
