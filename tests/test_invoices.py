from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import Invoice
from spa.services import (
    bookings,
    catalog,
    daily_report,
    einvoice_xml,
    expenses,
    finance,
    inventory,
    invoices,
    tax,
)
from tests.conftest import vn

DAY = date(2026, 12, 14)
SELLER = {"legal_name": "Công ty TNHH Nha khoa Mẫu", "tax_code": "0000000000", "address": "1 Lê Lợi, Quận 1"}


def _setup(w, clock, gateway="demo"):
    clock.set(vn(8))
    invoices.save_settings(w.session, w.owner, **SELLER, gateway=gateway, start_day=DAY)
    invoices.make_test_certificate(w.session, w.owner)
    return catalog.create_service(w.session, w.owner, code="FILL", name="Trám răng", category="dental",
                                  duration_minutes=30, price_vnd=300_000, resource_types=[])


def _facial(w, clock, customer, hour, charged=None):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id,
                                         service_id=w.facial.id, start_at=vn(hour), employee_id=w.employees["Hoa"].id,
                                         idempotency_key=w.key())
    clock.set(vn(hour, 5))
    bookings.check_in(w.session, w.owner, booking.id)
    clock.set(vn(hour, 50))
    bookings.complete(w.session, w.owner, booking.id, charged_vnd=charged)
    return booking


def _filling(w, customer):
    plan = finance.create_plan(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id, title="Trám",
                               items=[{"service_id": _filling.service.id, "quantity": 2}])
    finance.accept_plan(w.session, w.owner, plan.id)
    item_id = finance.get_plan(w.session, w.owner, plan.id)["items"][0]["id"]
    finance.complete_item(w.session, w.owner, item_id, employee_id=w.employees["Hoa"].id)
    return item_id


def test_split_vat_included_and_not():
    assert invoices.split(500_000, 500_000, 1, "10", True) == {
        "unit_price_vnd": 454_545, "discount_vnd": 0, "net_vnd": 454_545, "tax_vnd": 45_455}
    # 20% off a 500.000đ facial: the discount shows before tax
    assert invoices.split(500_000, 400_000, 1, "8", True) == {
        "unit_price_vnd": 462_963, "discount_vnd": 92_593, "net_vnd": 370_370, "tax_vnd": 29_630}
    assert invoices.split(600_000, 600_000, 2, "KCT", True) == {
        "unit_price_vnd": 300_000, "discount_vnd": 0, "net_vnd": 600_000, "tax_vnd": 0}
    assert invoices.split(100_000, 100_000, 1, "10", False)["tax_vnd"] == 10_000
    assert invoices.split(-110_000, -110_000, 1, "10", True) == {
        "unit_price_vnd": -100_000, "discount_vnd": 0, "net_vnd": -100_000, "tax_vnd": -10_000}


def test_settings_and_certificate(world, clock):
    w = world
    clock.set(vn(8))
    with pytest.raises(Forbidden):
        invoices.save_settings(w.session, w.ctx_for("accountant"), **SELLER)
    with pytest.raises(InvalidRequest):
        invoices.save_settings(w.session, w.owner, **{**SELLER, "tax_code": "12345"})
    out = invoices.save_settings(w.session, w.owner, **SELLER)
    assert out["can_sign"] is False and out["symbol_now"] == "C26TAA" and out["gateway"] == "manual"
    # A certificate of another company is refused; a test one is marked as such.
    other = einvoice_xml.test_certificate("0101234567", "Công ty khác", "pw")
    with pytest.raises(InvalidRequest) as err:
        invoices.set_certificate(w.session, w.owner, p12_base64=other, password="pw")
    assert err.value.code == "certificate_other_company"
    with pytest.raises(InvalidRequest) as err:
        invoices.set_certificate(w.session, w.owner, p12_base64=other, password="wrong")
    assert err.value.code == "certificate_unreadable"
    mine = einvoice_xml.test_certificate("0000000000", "Nha khoa Mẫu", "pw")
    out = invoices.set_certificate(w.session, w.owner, p12_base64=mine, password="pw")
    assert out["can_sign"] and out["certificate"]["is_test"] is False
    out = invoices.make_test_certificate(w.session, w.owner)
    assert out["certificate"]["is_test"] and any("THỬ" in x for x in out["warnings"])
    # Secrets are stored encrypted and never shown.
    raw = w.session.execute(__import__("sqlalchemy").text(
        "SELECT certificate_p12, certificate_password FROM invoice_settings")).one()
    assert raw[0].startswith("enc1:") and raw[1].startswith("enc1:")
    assert "certificate_p12" not in out and "certificate_password" not in out


def test_customer_invoice_summary_and_lookup(world, clock):
    w = world
    _filling.service = _setup(w, clock)
    _facial(w, clock, w.customers[0], 9, charged=400_000)
    filling_item = _filling(w, w.customers[0])
    _facial(w, clock, w.customers[1], 11)

    work = invoices.unbilled(w.session, w.owner, w.branch_id, customer_id=w.customers[0].id)
    assert [(x["name"], x["vat_rate"], x["amount_vnd"]) for x in work["work"]] == [
        ("Chăm sóc da", "10", 400_000), ("Trám răng", "KCT", 600_000)]

    desk = w.ctx_for("receptionist")
    with pytest.raises(InvalidRequest):  # a company buyer needs its name and address
        invoices.create_for_customer(w.session, desk, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                     work_keys=[x["key"] for x in work["work"]], buyer_tax_code="0101234567")
    draft = invoices.create_for_customer(w.session, desk, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                         work_keys=[x["key"] for x in work["work"]], buyer_email="khach@example.com")
    assert (draft.status, draft.number, draft.subtotal_vnd) == ("draft", None, 363_636 + 600_000)
    assert draft.total_vnd == 1_000_000 and draft.vat_vnd == 36_364  # 400.000 incl. 10% -> 363.636 + 36.364
    with pytest.raises(Conflict):  # the same work twice
        invoices.create_for_customer(w.session, desk, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                     work_keys=[f"i:{filling_item}"])
    with pytest.raises(NotFound):  # a draft cannot be looked up
        invoices.lookup(w.session, draft.lookup_code)

    issued = invoices.issue(w.session, desk, draft.id)
    assert (issued.status, issued.symbol, issued.number, issued.is_test) == ("coded", "C26TAA", 1, True)
    assert issued.authority_code.startswith("THU-")
    assert einvoice_xml.verify(issued.xml)["valid"]
    assert "<THHDon>Trám răng</THHDon>" not in issued.xml and "<THHDVu>Trám răng</THHDVu>" in issued.xml
    assert "<TSuat>KCT</TSuat>" in issued.xml and "<TgTTTBChu>Một triệu đồng</TgTTTBChu>" in issued.xml
    with pytest.raises(Conflict):
        invoices.delete_draft(w.session, w.owner, issued.id)
    page = invoices.render_html(w.session, invoices.lookup(w.session, issued.lookup_code.lower()))
    assert "BẢN THỬ, KHÔNG CÓ GIÁ TRỊ PHÁP LÝ" in page and "Công ty TNHH Nha khoa Mẫu" in page

    # End of the day: what is left (customers[1]'s facial) goes on the summary invoice.
    clock.set(vn(20))
    summary = invoices.create_day_summary(w.session, w.owner, branch_id=w.branch_id, day=DAY)
    assert summary.buyer_name == invoices.NO_INVOICE_BUYER and summary.total_vnd == 500_000
    with pytest.raises(Conflict):
        invoices.create_day_summary(w.session, w.owner, branch_id=w.branch_id, day=DAY)
    assert invoices.issue(w.session, w.owner, summary.id).number == 2
    assert invoices.unbilled(w.session, w.owner, w.branch_id)["work"] == []

    text = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, DAY))
    assert "chưa lập hóa đơn" not in text


def test_replacement_adjustment_and_manual_sending(world, clock):
    w = world
    _filling.service = _setup(w, clock, gateway="manual")
    _facial(w, clock, w.customers[0], 9)
    keys = [x["key"] for x in invoices.unbilled(w.session, w.owner, w.branch_id)["work"]]
    draft = invoices.create_for_customer(w.session, w.owner, branch_id=w.branch_id, customer_id=w.customers[0].id,
                                         work_keys=keys, buyer_company="Công ty Khách", buyer_tax_code="0101234567",
                                         buyer_address="2 Hai Bà Trưng")
    first = invoices.issue(w.session, w.owner, draft.id)
    assert (first.status, first.number, first.authority_code) == ("signed", 1, None)  # waiting to be sent
    text = daily_report.figures_text(daily_report.build_facts(w.session, w.org_id, DAY))
    assert "1 hóa đơn đã ký chờ mã cơ quan thuế" in text

    # The tax authority refuses: fix the buyer and sign again with the same number.
    invoices.record_authority(w.session, w.owner, first.id, code=None, rejected_reason="Sai tên người mua")
    invoices.update_draft(w.session, w.owner, first.id, buyer_company="Công ty TNHH Khách")
    again = invoices.issue(w.session, w.owner, first.id)
    assert (again.status, again.number) == ("signed", 1) and "Công ty TNHH Khách" in again.xml
    with pytest.raises(InvalidRequest):
        invoices.record_authority(w.session, w.owner, first.id, code="x")
    invoices.record_authority(w.session, w.owner, first.id, code="M1-26-ABCDE-00000000001")

    # A business buyer: the correction needs the written agreement.
    with pytest.raises(InvalidRequest) as err:
        invoices.replace(w.session, w.owner, first.id, reason="Sai địa chỉ", agreement_note=None)
    assert err.value.code == "agreement_required"
    with pytest.raises(Forbidden):
        invoices.replace(w.session, w.ctx_for("receptionist"), first.id, reason="x", agreement_note="y")
    copy = invoices.replace(w.session, w.owner, first.id, reason="Sai địa chỉ", agreement_note="Biên bản 01/12")
    invoices.update_draft(w.session, w.owner, copy.id, buyer_address="3 Hai Bà Trưng")
    with pytest.raises(Conflict):
        invoices.replace(w.session, w.owner, first.id, reason="x", agreement_note="y")  # one draft at a time
    replacement = invoices.issue(w.session, w.owner, copy.id)
    assert replacement.number == 2 and w.session.get(Invoice, first.id).status == "replaced"
    assert "<TCHDon>1</TCHDon>" in replacement.xml and "<SHDCLQuan>1</SHDCLQuan>" in replacement.xml
    assert invoices.unbilled(w.session, w.owner, w.branch_id)["work"] == []  # still billed, once

    # Adjust the replacement down by 55.000đ (10% VAT included).
    adjustment = invoices.adjust(w.session, w.owner, replacement.id, reason="Giảm giá sau", agreement_note="BB 02",
                                 lines=[{"name": "Giảm giá chăm sóc da", "amount_vnd": -55_000, "vat_rate": "10"}])
    assert (adjustment.subtotal_vnd, adjustment.vat_vnd, adjustment.total_vnd) == (-50_000, -5_000, -55_000)
    done = invoices.issue(w.session, w.owner, adjustment.id)
    assert "<TCHDon>2</TCHDon>" in done.xml and "Giảm năm mươi lăm nghìn đồng" in done.xml
    assert einvoice_xml.verify(done.xml)["valid"]
    with pytest.raises(Conflict):
        invoices.replace(w.session, w.owner, adjustment.id, reason="x", agreement_note="y")

    # VAT of December: 500.000 facial (10% incl.) less the adjustment; input VAT from a supplier invoice.
    dealer = expenses.create_supplier(w.session, w.owner, name="Đại lý")
    gloves = inventory.create_material(w.session, w.owner, code="GANG", name="Găng", unit="đôi")
    inventory.receive_goods(w.session, w.owner, branch_id=w.branch_id, supplier_id=dealer.id, vat_vnd=10_000,
                            lines=[{"material_id": gloves.id, "quantity": 100, "unit_cost_vnd": 1_100}])
    expenses.record_expense(w.session, w.owner, branch_id=w.branch_id, category="utilities", description="Điện",
                            amount_vnd=2_200_000, method="bank_transfer", vat_vnd=200_000)
    with pytest.raises(InvalidRequest):
        expenses.record_expense(w.session, w.owner, branch_id=w.branch_id, category="supplier", supplier_id=dealer.id,
                                description="Trả", amount_vnd=110_000, method="cash", vat_vnd=10_000)
    with pytest.raises(Forbidden):
        tax.vat(w.session, w.ctx_for("receptionist"), "2026-12")
    v = tax.vat(w.session, w.owner, "2026-12")
    assert v["by_rate"] == [{"rate": "10", "net_vnd": 454_545 - 50_000, "tax_vnd": 45_455 - 5_000}]
    assert (v["output_vat_vnd"], v["input_vat_vnd"], v["deductible_input_vat_vnd"]) == (40_455, 210_000, 210_000)
    assert v["vat_payable_vnd"] == 0 and v["vat_carried_forward_vnd"] == 169_545
    assert v["invoices"] == 2  # the replaced original is out
    assert v["notes"] == ["2 hóa đơn thử (chứng thư thử hoặc mã giả lập) đang được tính: bỏ ra trước khi kê khai."]
    q = tax.vat(w.session, w.owner, "2026-Q4")
    assert q["label"] == "Quý 4/2026" and q["output_vat_vnd"] == 40_455
    income = tax.income_tax(w.session, w.owner, 2026)
    assert income["rate_pct"] == 20 and [x["quarter"] for x in income["quarters"]] == [1, 2, 3, 4]


def test_invoices_over_http(world, clock):
    from tests.test_api import API, auth, login

    w = world
    _setup(w, clock)
    _facial(w, clock, w.customers[0], 9)
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        owner = auth(login(client, "owner@spa.test"))
        res = client.get(f"{API}/invoices/unbilled", headers=owner, params={"branch_id": w.branch_id})
        assert res.status_code == 200, res.text
        keys = [x["key"] for x in res.json()["work"]]
        res = client.post(f"{API}/invoices", headers=owner, json={
            "branch_id": w.branch_id, "customer_id": w.customers[0].id, "work_keys": keys})
        assert res.status_code == 201, res.text
        invoice_id = res.json()["id"]
        res = client.post(f"{API}/invoices/{invoice_id}/issue", headers=owner)
        assert res.status_code == 200 and res.json()["number_text"] == "1C26TAA-00000001"
        xml = client.get(f"{API}/invoices/{invoice_id}/xml", headers=owner)
        assert xml.status_code == 200 and xml.text.startswith("<HDon>")
        assert client.get(f"{API}/invoices/{invoice_id}/verify", headers=owner).json()["valid"]
        page = client.get(f"/tra-cuu/{res.json()['lookup_code']}")
        assert page.status_code == 200 and "HÓA ĐƠN GIÁ TRỊ GIA TĂNG" in page.text
        assert "frame-ancestors" in page.headers["content-security-policy"]
        assert client.get("/tra-cuu/0000000000000000").status_code == 404
        res = client.get(f"{API}/tax/vat", headers=owner, params={"period": "2026-12"})
        assert res.status_code == 200 and res.json()["output_vat_vnd"] == 45_455
        settings = client.get(f"{API}/invoice-settings", headers=owner).json()
        assert settings["certificate"]["is_test"] and "certificate_p12" not in settings
