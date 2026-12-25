"""Automatic e-invoices: made, signed and sent with nobody pressing a button; never twice; never in the way of a payment."""

from __future__ import annotations

from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from spa.errors import InvalidRequest
from spa.main import create_app
from spa.models import AutomationRun, Invoice, InvoiceLine, StaffNotification
from spa.services import auto_invoices, automation, einvoice_xml, finance, invoices, setup
from tests.conftest import vn
from tests.test_api import API, auth, login
from tests.test_invoices import SELLER, _facial, _setup


def _on(w, clock, gateway="demo", **more):
    _setup(w, clock, gateway=gateway)
    invoices.save_settings(w.session, w.owner, auto_issue="paid", **more)


def _pay(w, customer, amount):
    p = finance.record_payment(w.session, w.owner, branch_id=w.branch_id, customer_id=customer.id, amount_vnd=amount, method="cash")
    return p, auto_invoices.after_change(w.session, w.org_id, w.branch_id, customer.id)


def _all(w):
    return w.session.execute(select(Invoice).order_by(Invoice.number)).scalars().all()


def test_off_until_the_owner_turns_it_on(world, clock):
    w = world
    _setup(w, clock)
    _facial(w, clock, w.customers[0], 9)
    assert _pay(w, w.customers[0], 500_000)[1] == []
    assert auto_invoices.run_due(w.session) == {"issued": 0, "failed": 0}


def test_paid_in_full_makes_one_signed_invoice(world, clock):
    w = world
    _on(w, clock)
    _facial(w, clock, w.customers[0], 9)
    assert auto_invoices.after_change(w.session, w.org_id, w.branch_id, w.customers[0].id) == []  # nothing paid yet
    assert _pay(w, w.customers[0], 200_000)[1] == []  # still owes 300.000
    payment, made = _pay(w, w.customers[0], 300_000)
    [invoice] = _all(w)
    assert made == [invoice.id]
    assert (invoice.status, invoice.is_auto, invoice.number, invoice.total_vnd) == ("coded", True, 1, 500_000)
    assert einvoice_xml.verify(invoice.xml)["valid"]
    # the receipt shows it, and further passes make nothing new
    assert finance.receipt(w.session, w.owner, payment.id)["invoice"]["id"] == invoice.id
    assert auto_invoices.after_change(w.session, w.org_id, w.branch_id, w.customers[0].id) == []
    assert auto_invoices.run_due(w.session)["issued"] == 0
    assert len(_all(w)) == 1


def test_completed_mode_does_not_wait_for_the_money(world, clock):
    w = world
    _on(w, clock)
    invoices.save_settings(w.session, w.owner, auto_issue="completed")
    _facial(w, clock, w.customers[0], 9)
    assert auto_invoices.run_due(w.session)["issued"] == 1


def test_company_details_and_customers_kept_for_a_person(world, clock):
    w = world
    _on(w, clock, auto_summary=True, auto_summary_time="21:30")
    with pytest.raises(InvalidRequest):
        auto_invoices.save_profile(w.session, w.owner, w.customers[0].id, buyer_company="Công ty A", buyer_address="1 LL")
    auto_invoices.save_profile(w.session, w.owner, w.customers[0].id, buyer_company="Công ty A",
                               buyer_tax_code="0100109106", buyer_address="1 Lê Lợi", auto_invoice=True)
    auto_invoices.save_profile(w.session, w.owner, w.customers[1].id, auto_invoice=False)
    _facial(w, clock, w.customers[0], 9)
    _facial(w, clock, w.customers[1], 11)
    _pay(w, w.customers[0], 500_000)
    _pay(w, w.customers[1], 500_000)
    [invoice] = _all(w)
    assert (invoice.buyer_company, invoice.buyer_tax_code) == ("Công ty A", "0100109106")
    clock.set(vn(22))
    assert auto_invoices.run_due(w.session)["issued"] == 0  # the customer held back is not swept into the summary


def test_evening_summary_takes_the_rest_once(world, clock):
    w = world
    _on(w, clock, auto_summary=True, auto_summary_time="21:30")
    _facial(w, clock, w.customers[0], 9)  # never paid
    clock.set(vn(21, 0))
    assert auto_invoices.run_due(w.session)["issued"] == 0
    clock.set(vn(21, 31))
    assert auto_invoices.run_due(w.session)["issued"] == 1
    assert auto_invoices.run_due(w.session)["issued"] == 0
    [invoice] = _all(w)
    assert (invoice.kind, invoice.summary_day) == ("summary", date(2026, 12, 14))


def test_no_certificate_is_reported_once_and_the_payment_stands(world, clock):
    w = world
    _on(w, clock)
    invoices.remove_certificate(w.session, w.owner)
    _facial(w, clock, w.customers[0], 9)
    payment, made = _pay(w, w.customers[0], 500_000)
    assert made == [] and payment.id and _all(w) == []
    auto_invoices.run_due(w.session)
    assert len(w.session.execute(select(AutomationRun).where(AutomationRun.status == "failed")).all()) == 1
    assert len(w.session.execute(select(StaffNotification).where(StaffNotification.kind == "automation")).all()) == 1
    # fixed: the next pass catches up
    invoices.make_test_certificate(w.session, w.owner)
    assert auto_invoices.run_due(w.session)["issued"] == 1


def test_signing_failure_leaves_no_draft_behind(world, clock, monkeypatch):
    w = world
    _on(w, clock)
    _facial(w, clock, w.customers[0], 9)
    monkeypatch.setattr(einvoice_xml, "sign", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("hsm down")))
    assert _pay(w, w.customers[0], 500_000)[1] == []
    assert _all(w) == [] and w.session.execute(select(InvoiceLine)).all() == []
    monkeypatch.undo()
    assert auto_invoices.run_due(w.session)["issued"] == 1
    assert _all(w)[0].number == 1  # no number was lost


def test_paused_makes_nothing_and_catches_up_when_turned_on(world, clock):
    w = world
    _on(w, clock)
    automation.update_rule(w.session, w.owner, "auto_invoices", enabled=False, reason="Kiểm kê")
    _facial(w, clock, w.customers[0], 9)
    assert _pay(w, w.customers[0], 500_000)[1] == []
    automation.update_rule(w.session, w.owner, "auto_invoices", enabled=True)
    assert auto_invoices.run_due(w.session)["issued"] == 1


def test_another_run_holding_the_lease_blocks_this_one(world, clock):
    w = world
    _on(w, clock)
    _facial(w, clock, w.customers[0], 9)
    setting = invoices._settings(w.session, w.org_id)
    assert auto_invoices._claim(w.session, setting)
    assert _pay(w, w.customers[0], 500_000)[1] == []
    clock.advance(minutes=5)  # that worker died: the lease runs out
    assert auto_invoices.run_due(w.session)["issued"] == 1


def _api(*answers):
    seen, queue = [], list(answers)

    def handler(request):
        seen.append(request)
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def test_direct_connection_sends_retries_and_keeps_the_code(world, clock):
    w = world
    _on(w, clock, gateway="api", api_url="https://thue.example/nhan", api_token="bi-mat")
    with pytest.raises(InvalidRequest):
        invoices.save_settings(w.session, w.owner, api_url="http://thue.example/nhan")  # must be https
    assert "bi-mat" not in str(invoices.get_settings(w.session, w.owner))
    _facial(w, clock, w.customers[0], 9)
    _pay(w, w.customers[0], 500_000)
    [invoice] = _all(w)
    assert (invoice.status, invoice.gateway) == ("signed", "api")
    client, seen = _api(httpx.ConnectError("down"), httpx.Response(503),
                        httpx.Response(200, json={"status": "accepted", "code": "M1-26-ABCDE-00000000001"}))
    assert invoices.transmit_due(w.session, client=client) == 1
    assert invoice.status == "signed" and "đã thử 1 lần" in invoice.gateway_message
    assert invoices.transmit_due(w.session, client=client) == 0  # waits its turn
    clock.advance(minutes=5)
    invoices.transmit_due(w.session, client=client)
    clock.advance(minutes=10)
    invoices.transmit_due(w.session, client=client)
    assert (invoice.status, invoice.authority_code) == ("coded", "M1-26-ABCDE-00000000001")
    assert {r.headers["Idempotency-Key"] for r in seen} == {invoice.lookup_code}
    assert seen[0].headers["Authorization"] == "Bearer bi-mat" and seen[0].content == invoice.xml.encode()
    clock.advance(minutes=60)
    assert invoices.transmit_due(w.session, client=client) == 0


def test_direct_connection_refusal_is_shown_and_can_be_fixed(world, clock):
    w = world
    _on(w, clock, gateway="api", api_url="https://thue.example/nhan")
    _facial(w, clock, w.customers[0], 9)
    _pay(w, w.customers[0], 500_000)
    client, _ = _api(httpx.Response(200, json={"status": "rejected", "error_code": "MST01", "message": "Sai mã số thuế"}))
    invoices.transmit_due(w.session, client=client)
    [invoice] = _all(w)
    assert (invoice.status, invoice.gateway_error_code, invoice.gateway_message) == ("rejected", "MST01", "Sai mã số thuế")
    invoices.issue(w.session, w.owner, invoice.id)  # signed again, same number, back in the queue
    assert (invoice.status, invoice.number, invoice.next_send_at is not None) == ("signed", 1, True)


def test_cashier_takes_money_and_the_invoice_is_on_the_receipt(world, clock):
    w = world
    _on(w, clock)
    setup.create_staff_account(w.session, w.owner, email="thu@spa.test", full_name="Thu ngân", password="Spa-test-pass-26",
                               role="cashier", branch_id=w.branch_id, employee_id=None)
    _facial(w, clock, w.customers[0], 9)
    with TestClient(create_app()) as client:
        head = auth(login(client, "thu@spa.test"))
        body = {"branch_id": w.branch_id, "customer_id": w.customers[0].id, "amount_vnd": 500_000, "method": "cash"}
        r = client.post(f"{API}/finance/payments", headers=head, json=body)
        assert r.status_code == 201, r.text
        assert r.json()["invoice"]["status"] == "coded" and r.json()["invoice"]["is_auto"]
        assert client.get(f"{API}/invoice-profiles/{w.customers[0].id}", headers=head).json()["auto_issue"] == "paid"
        assert client.get(f"{API}/automations", headers=head).status_code == 403
