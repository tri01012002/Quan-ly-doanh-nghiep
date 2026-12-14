"""Demo e-invoices: the seller details of a sample company, a TEST certificate (self-signed, no legal value)
and the simulated tax authority, invoicing started three days ago.

    python scripts/seed_invoices.py   # adds to an existing demo database (seed_demo.py calls it too)

Shows: the summaries of the last two days issued at closing time, one customer who asked for an invoice
today, today's other work still waiting for the end-of-day summary, and the VAT on a supplier invoice and on
the electricity bill. Teeth whitening is a beauty service: it carries 10% VAT although it is dental work.
Skipped if invoicing is already set up.
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import Branch, Expense, GoodsReceipt, InvoiceSetting, Membership, Service  # noqa: E402
from spa.services import invoices  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

# Obviously not a real company: the tax code is all zeros.
SELLER = {"legal_name": "Công ty TNHH Nha khoa & Spa Mẫu (DỮ LIỆU MẪU)", "tax_code": "0000000000",
          "address": "123 Nguyễn Trãi, Phường Bến Thành, TP. Hồ Chí Minh", "phone": "028 3822 0000",
          "email": "hoadon@spa.demo"}


def add_invoice_demo(session, owner, today: date) -> bool:
    if session.execute(select(InvoiceSetting.id).where(InvoiceSetting.organization_id == owner.organization_id)).first():
        return False
    branch = session.execute(select(Branch).where(Branch.organization_id == owner.organization_id)
                             .order_by(Branch.created_at)).scalars().first()
    tz = timeutil.zone(branch.timezone)

    def clock(days: int, hour: int, minute: int = 0) -> None:
        when = datetime.combine(today + timedelta(days=days), datetime.min.time(), tz).replace(hour=hour, minute=minute)
        timeutil.set_clock(lambda: when.astimezone(timeutil.zone("UTC")))

    clock(-3, 8)
    invoices.save_settings(session, owner, **SELLER, gateway="demo", start_day=today - timedelta(days=2))
    invoices.make_test_certificate(session, owner)
    whiten = session.execute(select(Service).where(Service.organization_id == owner.organization_id,
                                                   Service.code == "WHITEN")).scalar_one_or_none()
    if whiten is not None:
        whiten.vat_rate = "10"
        session.commit()

    for days in (-2, -1):
        clock(days, 21, 15)
        try:
            summary = invoices.create_day_summary(session, owner, branch_id=branch.id, day=today + timedelta(days=days))
            invoices.issue(session, owner, summary.id)
        except Exception as exc:  # nothing done that day
            print(f"  no summary for {today + timedelta(days=days)}: {exc}")

    clock(0, 17)
    work = invoices.unbilled(session, owner, branch.id)["work"]
    if work:
        first = work[0]
        draft = invoices.create_for_customer(session, owner, branch_id=branch.id, customer_id=first["customer_id"],
                                             work_keys=[w["key"] for w in work if w["customer_id"] == first["customer_id"]])
        invoices.issue(session, owner, draft.id)

    # Input VAT: the last supplier invoice and the electricity bill.
    receipt = session.execute(select(GoodsReceipt).where(GoodsReceipt.branch_id == branch.id)
                              .order_by(GoodsReceipt.received_at.desc())).scalars().first()
    if receipt is not None:
        receipt.vat_vnd = round(receipt.total_vnd * 8 / 108)
    for expense in session.execute(select(Expense).where(Expense.branch_id == branch.id,
                                                         Expense.category == "utilities")).scalars():
        expense.vat_vnd = round(expense.amount_vnd / 11)
    session.commit()
    timeutil.set_clock(None)
    return True


def main() -> None:
    session = SessionLocal()
    membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, membership.user_id, membership.organization_id)
    added = add_invoice_demo(session, owner, date.today())
    print("Demo invoices added." if added else "Invoicing already set up; skipped.")


if __name__ == "__main__":
    main()
