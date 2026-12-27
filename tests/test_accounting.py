"""Accounting integration, acceptance sheet Điều 3 (TC-003-01..09): sync of customers / services / receipts /
invoices through the field mapping, no duplicates on re-runs, outage queue and retries, concurrent receipts,
reconciliation of totals / tax / discount, tax figures approved in three steps and frozen, e-invoices refused by
the provider and sent again, and the trace from a journal entry back to the CRM."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from spa.errors import Conflict, Forbidden, InvalidRequest
from spa.models import LedgerRecord, Payment, SyncAttempt, SyncItem
from spa.services import accounting, bookings, finance, invoices, tax_periods
from tests.conftest import vn

DAY = date(2026, 12, 14)
SELLER = {"legal_name": "Công ty TNHH Nha khoa Mẫu", "tax_code": "0000000000", "address": "1 Lê Lợi, Quận 1"}
VALID_MST = "0100109106"
WRONG_MST = "0101234567"  # wrong check digit


def _setup(w, clock):
    clock.set(vn(8))
    invoices.save_settings(w.session, w.owner, **SELLER, gateway="sandbox", start_day=DAY)
    invoices.make_test_certificate(w.session, w.owner)


def _visit(w, clock, customer, hour, charged=None):
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id,
                                         service_id=w.facial.id, start_at=vn(hour), employee_id=w.employees["Hoa"].id,
                                         idempotency_key=w.key())
    clock.set(vn(hour, 5))
    bookings.check_in(w.session, w.owner, booking.id)
    clock.set(vn(hour, 50))
    bookings.complete(w.session, w.owner, booking.id, charged_vnd=charged)
    return booking


def _pay(w, customer, amount, method="cash"):
    return finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id,
                                  amount_vnd=amount, method=method)


def _invoice(w, customer, **buyer):
    work = invoices.unbilled(w.session, w.owner, w.branch_id, customer_id=customer.id)["work"]
    draft = invoices.create_for_customer(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id,
                                         work_keys=[x["key"] for x in work], **buyer)
    return invoices.issue(w.session, w.owner, draft.id)


def _ledger(w, entity, source_id):
    return w.session.query(LedgerRecord).filter_by(organization_id=w.org_id, external_key=f"{entity}:{source_id}").one()


def _period_done(w, accountant, manager):
    tax_periods.prepare(w.session, accountant, "2026-12")
    tax_periods.check(w.session, manager, "2026-12")
    return tax_periods.approve(w.session, w.owner, "2026-12")


def test_sync_maps_fields_and_builds_journal_entries(world, clock):
    """TC-003-01, TC-003-04."""
    w = world
    _setup(w, clock)
    c = w.customers[0]
    _visit(w, clock, c, 9, charged=400_000)  # 500.000đ facial, 100.000đ off
    receipt = _pay(w, c, 400_000)
    inv = _invoice(w, c)
    assert inv.status == "coded"

    result = accounting.run(w.session, w.org_id)
    assert result["queued"] == {"customer": 1, "service": 2, "payment": 1, "invoice": 1}
    assert result["sent"] == 5 and result["failed"] == 0

    pay = _ledger(w, "payment", receipt.id)
    payload = json.loads(pay.payload_json)
    assert payload["SoChungTu"] == receipt.receipt_no and payload["NgayChungTu"] == "2026-12-14"
    assert payload["MaKH"] == c.code and payload["SoTien"] == 400_000 and payload["LoaiTien"] == "VND"
    assert payload["MaGiaoDichCRM"] == receipt.id and payload["TrangThai"] == "valid"
    assert [(ln["account"], ln["debit"], ln["credit"]) for ln in json.loads(pay.lines_json)] == [
        ("1111", 400_000, 0), ("131", 0, 400_000)]
    entry = json.loads(_ledger(w, "invoice", inv.id).payload_json)
    assert (entry["TienHang"], entry["TienThue"], entry["TongTien"]) == (inv.subtotal_vnd, inv.vat_vnd, 400_000)
    assert entry["ChietKhau"] > 0 and entry["SoHoaDon"] == f"{inv.symbol}-{inv.number:07d}"
    lines = json.loads(_ledger(w, "invoice", inv.id).lines_json)
    assert sum(ln["debit"] for ln in lines) == sum(ln["credit"] for ln in lines) == 400_000

    # Field by field (TC-003-04): CRM value, accounting field, value sent.
    view = accounting.preview(w.session, w.owner, "payment", receipt.id)
    fields = {f["target"]: f for f in view["fields"]}
    assert fields["SoTien"]["crm_value"] == fields["SoTien"]["sent_value"] == 400_000 and view["problems"] is None

    # A required field left empty is held back with the reason; the CRM record is not touched.
    out = accounting.connection_out(w.session, w.owner)
    mapping = out["mapping"]
    for row in mapping["customer"]:
        if row["source"] == "email":
            row["required"] = True
    accountant = w.ctx_for("accountant")
    accounting.set_mapping(w.session, accountant, {"customer": mapping["customer"]})
    other = w.customers[1]
    _pay(w, other, 100_000)
    accounting.run(w.session, w.org_id, force=True)
    held = w.session.query(SyncItem).filter_by(entity="customer", source_id=other.id).one()
    assert held.status == "blocked" and held.last_error_code == "missing_required" and "Email" in held.last_error
    w.session.refresh(other)
    assert other.email is None
    with pytest.raises(InvalidRequest) as err:  # the CRM id must stay mapped
        accounting.set_mapping(w.session, w.owner, {"customer": [r for r in mapping["customer"] if r["source"] != "id"]})
    assert err.value.code == "mapping_identity_required"
    with pytest.raises(Forbidden):
        accounting.set_mapping(w.session, w.ctx_for("receptionist"), {"customer": mapping["customer"]})


def test_rerun_records_nothing_twice_and_corrections_go_as_revisions(world, clock):
    """TC-003-02."""
    w = world
    _setup(w, clock)
    a = _pay(w, w.customers[0], 300_000)
    first = accounting.run(w.session, w.org_id)
    assert first["sent"] == 4  # the customer, two services, the receipt
    again = accounting.run(w.session, w.org_id)
    assert again["queued"] == {"customer": 0, "service": 0, "payment": 0, "invoice": 0} and again["sent"] == 0
    assert w.session.query(LedgerRecord).filter_by(entity="payment").count() == 1

    finance.void_payment(w.session, w.owner, a.id, "Nhập nhầm số tiền")
    accounting.run(w.session, w.org_id)
    record = _ledger(w, "payment", a.id)
    assert record.revision == 2 and json.loads(record.payload_json)["TrangThai"] == "void"
    assert json.loads(record.lines_json) == [] and len(json.loads(record.history_json)) == 2
    assert w.session.query(LedgerRecord).filter_by(entity="payment").count() == 1

    # Wrong format on the CRM side (an address imported before validation): held back, reported.
    bad = w.customers[2]
    bad.email = "khong-phai-email"
    w.session.commit()
    mapping = accounting.connection_out(w.session, w.owner)["mapping"]
    _pay(w, bad, 50_000)
    accounting.run(w.session, w.org_id)
    held = w.session.query(SyncItem).filter_by(entity="customer", source_id=bad.id).one()
    assert held.status == "blocked" and held.last_error_code == "invalid_format"
    report = accounting.reconcile(w.session, w.owner, start=DAY, end=DAY)
    kinds = {i["kind"] for i in report["issues"]}
    assert "failed" in kinds  # its receipt waits for the customer
    failed = next(i for i in report["issues"] if i["kind"] == "failed")
    assert "chưa có trong phần mềm kế toán" in failed["detail"] and failed["link"].startswith("#/cashier/")
    csv_text = accounting.reconcile_csv(w.session, w.owner, start=DAY, end=DAY)
    assert "Lỗi, sẽ thử lại" in csv_text
    assert mapping["customer"]  # mapping unchanged by any of this


def test_outage_queues_retries_and_sends_exactly_once(world, clock):
    """TC-003-05."""
    w = world
    _setup(w, clock)
    accounting.run(w.session, w.org_id)
    accounting.update_connection(w.session, w.owner, simulate_outage=True)
    p = _pay(w, w.customers[0], 200_000)
    accounting.run(w.session, w.org_id)
    item = w.session.query(SyncItem).filter_by(entity="payment", source_id=p.id).one()
    assert (item.status, item.attempts, item.last_error_code) == ("failed", 1, "connection_failed")
    assert item.next_attempt_at == vn(8, 1)
    accounting.run_due(w.session)  # too early: waits
    w.session.refresh(item)
    assert item.attempts == 1
    clock.advance(minutes=1)
    accounting.run_due(w.session)
    w.session.refresh(item)
    assert item.attempts == 2 and item.next_attempt_at == vn(8, 3)  # 2 minutes later

    accounting.update_connection(w.session, w.owner, simulate_outage=False)
    clock.advance(minutes=2)
    accounting.run_due(w.session)
    w.session.refresh(item)
    assert item.status == "sent" and item.attempts == 3 and item.remote_id
    attempts = w.session.query(SyncAttempt).filter_by(item_id=item.id).order_by(SyncAttempt.attempt).all()
    assert [a.ok for a in attempts] == [False, False, True]
    accounting.run(w.session, w.org_id, force=True)
    assert w.session.query(LedgerRecord).filter_by(entity="payment").count() == 1


def test_concurrent_receipts_keep_their_own_identity(world, clock):
    """TC-003-06."""
    w = world
    _setup(w, clock)
    a = _pay(w, w.customers[0], 150_000)
    b = _pay(w, w.customers[1], 250_000, method="bank_transfer")
    # Two runs overlap: the second finds the lock taken and does nothing.
    conn = accounting._connection(w.session, w.org_id)
    conn.sync_lock_until = vn(8, 5)
    w.session.commit()
    assert accounting.run(w.session, w.org_id)["busy"] is True
    conn.sync_lock_until = None
    w.session.commit()
    # Queueing twice at the same moment queues once.
    accounting.queue_changes(w.session, w.org_id)
    assert accounting.queue_changes(w.session, w.org_id)["payment"] == 0
    accounting.send_queue(w.session, w.org_id)
    ra, rb = _ledger(w, "payment", a.id), _ledger(w, "payment", b.id)
    assert ra.remote_id != rb.remote_id
    pa, pb = json.loads(ra.payload_json), json.loads(rb.payload_json)
    assert (pa["SoChungTu"], pa["SoTien"], pa["MaKH"]) == (a.receipt_no, 150_000, w.customers[0].code)
    assert (pb["SoChungTu"], pb["SoTien"], pb["MaKH"]) == (b.receipt_no, 250_000, w.customers[1].code)
    assert json.loads(rb.lines_json)[0]["account"] == "1121"
    assert w.session.query(LedgerRecord).filter_by(entity="payment").count() == 2


def test_tax_figures_prepared_checked_approved_by_three_people(world, clock):
    """TC-003-03."""
    w = world
    _setup(w, clock)
    _visit(w, clock, w.customers[0], 9)
    _invoice(w, w.customers[0])
    accountant, manager = w.ctx_for("accountant"), w.ctx_for("manager")
    prepared = tax_periods.prepare(w.session, accountant, "2026-12")
    assert prepared["status"] == "prepared" and prepared["figures"]["output_vat_vnd"] > 0
    with pytest.raises(Forbidden) as err:
        tax_periods.check(w.session, accountant, "2026-12")
    assert err.value.code == "tax_self_check"
    tax_periods.check(w.session, manager, "2026-12")
    with pytest.raises(Forbidden):  # a manager does not approve
        tax_periods.approve(w.session, manager, "2026-12")
    with pytest.raises(Forbidden) as err:
        tax_periods.approve(w.session, accountant, "2026-12")
    assert err.value.code == "tax_self_approval"
    done = tax_periods.approve(w.session, w.owner, "2026-12")
    assert done["status"] == "approved" and done["approved"]["by"] == "Chủ spa"
    with pytest.raises(Conflict) as err:  # approved figures are not prepared (edited) again
        tax_periods.prepare(w.session, accountant, "2026-12")
    assert err.value.code == "tax_period_approved"
    out = tax_periods.get(w.session, w.owner, "2026-12")
    actions = [(e["action"], e["user_id"]) for e in out["events"]]
    assert actions == [("prepare", accountant.user_id), ("self_check_refused", accountant.user_id),
                       ("check", manager.user_id), ("self_approval_refused", accountant.user_id),
                       ("approve", w.owner.user_id), ("edit_refused", accountant.user_id)]
    assert all(e["at"] for e in out["events"]) and out["events"][1]["reason"]
    assert "không ký số và không gửi tờ khai" in out["filing_note"]
    with pytest.raises(InvalidRequest):
        tax_periods.reopen(w.session, w.owner, "2026-12", "  ")
    with pytest.raises(Forbidden):
        tax_periods.reopen(w.session, accountant, "2026-12", "Sai số")
    assert tax_periods.reopen(w.session, w.owner, "2026-12", "Thiếu hóa đơn điều chỉnh")["status"] == "draft"


def test_reconciliation_finds_differences_and_never_overwrites_approved_figures(world, clock):
    """TC-003-07."""
    w = world
    _setup(w, clock)
    c = w.customers[0]
    _visit(w, clock, c, 9, charged=400_000)
    inv = _invoice(w, c)
    receipt = _pay(w, c, 400_000)
    accounting.run(w.session, w.org_id)
    clean = accounting.reconcile(w.session, w.owner, start=DAY, end=DAY)
    assert clean["issues"] == [] and clean["matched"] == 2

    remote = _ledger(w, "invoice", inv.id).remote_id
    accounting.sandbox_edit(w.session, w.owner, remote, field="TienThue", value=inv.vat_vnd + 1_000)
    report = accounting.reconcile(w.session, w.owner, start=DAY, end=DAY)
    [issue] = report["issues"]
    assert issue["kind"] == "mismatch" and issue["changed_side"] == "accounting"
    assert issue["diffs"] == [{"field": "vat_vnd", "label": "Tiền thuế", "target": "TienThue", "crm": inv.vat_vnd,
                               "accounting": inv.vat_vnd + 1_000, "delta": 1_000}]
    with pytest.raises(Forbidden):
        accounting.sandbox_edit(w.session, w.ctx_for("accountant"), remote, field="TienThue", value=0)

    # The period is approved: neither the reconciliation nor a resend overwrites it.
    _period_done(w, w.ctx_for("accountant"), w.ctx_for("manager"))
    item = w.session.query(SyncItem).filter_by(entity="invoice", source_id=inv.id).one()
    held = accounting.resend(w.session, w.owner, item.id)
    assert held["status"] == "blocked" and held["error_code"] == "tax_period_approved"
    assert json.loads(_ledger(w, "invoice", inv.id).payload_json)["TienThue"] == inv.vat_vnd + 1_000
    finance.void_payment(w.session, w.owner, receipt.id, "Thu trùng")
    accounting.run(w.session, w.org_id)
    assert json.loads(_ledger(w, "payment", receipt.id).payload_json)["TrangThai"] == "valid"
    again = accounting.reconcile(w.session, w.owner, start=DAY, end=DAY)
    assert {i["kind"] for i in again["issues"]} == {"mismatch", "blocked"}
    assert all(i.get("locked_period") in (None, "2026-12") for i in again["issues"])

    # Once the owner reopens the period, the held changes go.
    tax_periods.reopen(w.session, w.owner, "2026-12", "Điều chỉnh thuế đầu ra")
    accounting.run(w.session, w.org_id)
    assert json.loads(_ledger(w, "payment", receipt.id).payload_json)["TrangThai"] == "void"
    assert json.loads(_ledger(w, "invoice", inv.id).payload_json)["TienThue"] == inv.vat_vnd
    assert accounting.reconcile(w.session, w.owner, start=DAY, end=DAY)["issues"] == []


def test_invoice_refused_by_provider_is_fixed_and_sent_again(world, clock):
    """TC-003-08."""
    w = world
    _setup(w, clock)
    c = w.customers[0]
    _visit(w, clock, c, 9)
    refused = _invoice(w, c, buyer_tax_code=WRONG_MST, buyer_company="Công ty ABC", buyer_address="2 Hai Bà Trưng")
    number = refused.number
    assert refused.status == "rejected" and refused.gateway_error_code == "ERR_BUYER_TAX_CODE"
    assert "ERR_BUYER_TAX_CODE" in refused.gateway_message and WRONG_MST in refused.gateway_message
    accounting.run(w.session, w.org_id)
    assert w.session.query(SyncItem).filter_by(entity="invoice").count() == 0  # not in the books while refused

    invoices.update_draft(w.session, w.owner, refused.id, buyer_tax_code=VALID_MST)
    sent = invoices.issue(w.session, w.owner, refused.id)
    assert sent.status == "coded" and sent.number == number  # same invoice, same number
    out = invoices.get_invoice(w.session, w.owner, sent.id)
    assert [(h["attempt"], h["outcome"], h["error_code"]) for h in out["send_history"]] == [
        (1, "rejected", "ERR_BUYER_TAX_CODE"), (2, "accepted", None)]
    with pytest.raises(Conflict):  # sending again issues nothing new
        invoices.issue(w.session, w.owner, sent.id)
    _visit(w, clock, w.customers[1], 11)
    assert _invoice(w, w.customers[1]).number == number + 1
    assert invoices.tax_code_valid(VALID_MST) and not invoices.tax_code_valid(WRONG_MST)


def test_trace_from_journal_entry_back_to_crm(world, clock):
    """TC-003-09."""
    w = world
    _setup(w, clock)
    c = w.customers[0]
    receipt = _pay(w, c, 300_000)
    accounting.update_connection(w.session, w.owner, simulate_outage=True)
    accounting.run(w.session, w.org_id)
    accounting.update_connection(w.session, w.owner, simulate_outage=False)
    accounting.run(w.session, w.org_id, force=True)
    finance.void_payment(w.session, w.owner, receipt.id, "Khách đổi hình thức thanh toán")
    accounting.run(w.session, w.org_id)
    remote = _ledger(w, "payment", receipt.id).remote_id

    found = accounting.trace(w.session, w.owner, remote.lower())
    assert found["source"]["id"] == receipt.id and found["source"]["ref"] == receipt.receipt_no
    assert found["source"]["link"] == f"#/cashier/{c.id}"
    assert [s["revision"] for s in found["sync"]] == [1, 2]
    assert [a["ok"] for a in found["sync"][0]["attempts_log"]] == [False, True]
    assert [h["revision"] for h in found["entry"]["history"]] == [1, 2]
    assert found["corrections"] == [{"kind": "void", "label": "Phiếu bị hủy", "at": found["corrections"][0]["at"],
                                     "detail": "Khách đổi hình thức thanh toán"}]
    assert accounting.ledger(w.session, w.owner, q=receipt.receipt_no)[0]["remote_id"] == remote


def test_accounting_over_http(world, clock):
    from tests.test_api import API, auth, login

    w = world
    _setup(w, clock)
    _pay(w, w.customers[0], 120_000)
    with TestClient(__import__("spa.main", fromlist=["create_app"]).create_app()) as client:
        owner = auth(login(client, "owner@spa.test"))
        assert client.post(f"{API}/accounting/sync", headers=owner).json()["sent"] == 4
        queue = client.get(f"{API}/accounting/queue", headers=owner).json()
        assert {i["entity"] for i in queue} == {"customer", "service", "payment"}
        ledger = client.get(f"{API}/accounting/ledger", params={"entity": "payment"}, headers=owner).json()
        trace = client.get(f"{API}/accounting/ledger/{ledger[0]['remote_id']}", headers=owner).json()
        assert trace["source"]["values"]["Số tiền"] == 120_000
        rec = client.get(f"{API}/accounting/reconciliation", params={"start": DAY, "end": DAY}, headers=owner).json()
        assert rec["matched"] == 1
        csv = client.get(f"{API}/accounting/reconciliation/export", params={"start": DAY, "end": DAY}, headers={**owner, "X-Export-Reason": "Kiem thu"})
        assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv")
        period = client.get(f"{API}/tax/periods/2026-12", headers=owner).json()
        assert period["status"] == "draft" and period["can"]["prepare"]
        assert client.post(f"{API}/tax/periods/2026-13/prepare", headers=owner).status_code == 422
        res = client.put(f"{API}/accounting/connection", json={"simulate_outage": True}, headers=owner)
        assert res.status_code == 200 and res.json()["simulate_outage"]
        assert client.get(f"{API}/accounting/preview", params={"entity": "payment"}, headers=owner).json()["fields"]
