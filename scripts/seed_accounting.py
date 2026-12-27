"""Demo accounting integration (Điều 3): the test accounting software connected from a week ago and synced once,
one entry changed by hand on the accounting side (the reconciliation shows it), e-invoices sent to the test
provider with one refused for a wrong buyer tax code (fix it and send again), and this month's VAT figures prepared
by an accountant (ketoanvien@spa.demo) and checked by the chief accountant (ketoan@spa.demo), waiting for the owner's
approval.

    python scripts/seed_accounting.py   # adds to an existing demo database (seed_demo.py calls it too)
"""

from __future__ import annotations

import os
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa import timeutil  # noqa: E402
from spa.db import SessionLocal  # noqa: E402
from spa.models import AccountingConnection, Branch, InvoiceSetting, LedgerRecord, Membership, User  # noqa: E402
from spa.services import accounting, invoices, setup, tax_periods  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

WRONG_TAX_CODE = "0101234567"  # wrong check digit: the test provider refuses it
PASSWORD = os.environ.get("DEMO_PASSWORD") or "Demo-spa-2026"


def _ctx(session, email: str):
    user_id = session.execute(select(User.id).where(User.email == email)).scalar_one_or_none()
    return resolve_context(session, user_id, None) if user_id else None


def add_accounting_demo(session, owner, today: date) -> bool:
    org = owner.organization_id
    if session.execute(select(AccountingConnection.id).where(AccountingConnection.organization_id == org)).first():
        return False
    branch = session.execute(select(Branch).where(Branch.organization_id == org).order_by(Branch.created_at)).scalars().first()
    try:  # at the real time: the steps below happened "just now"
        # E-invoices go to the test provider; one company buyer typed a wrong tax code.
        if session.execute(select(InvoiceSetting.id).where(InvoiceSetting.organization_id == org)).first():
            invoices.save_settings(session, owner, gateway="sandbox")
            work = invoices.unbilled(session, owner, branch.id)["work"]
            if work:
                first = work[0]
                draft = invoices.create_for_customer(
                    session, owner, branch_id=branch.id, customer_id=first["customer_id"],
                    work_keys=[w["key"] for w in work if w["customer_id"] == first["customer_id"]],
                    buyer_tax_code=WRONG_TAX_CODE, buyer_company="Công ty TNHH Thương mại Mẫu (DỮ LIỆU MẪU)",
                    buyer_address="45 Lê Duẩn, Đà Nẵng")
                invoices.issue(session, owner, draft.id)  # refused: ERR_BUYER_TAX_CODE

        accounting.update_connection(session, owner, start_day=today - timedelta(days=7))
        accounting.run(session, org, force=True)
        # Someone corrected the VAT of an invoice by hand in the accounting software.
        entry = session.execute(select(LedgerRecord).where(
            LedgerRecord.organization_id == org, LedgerRecord.entity == "invoice")
            .order_by(LedgerRecord.created_at.desc())).scalars().first()
        if entry is not None:
            vat = json.loads(entry.payload_json).get("TienThue") or 0
            accounting.sandbox_edit(session, owner, entry.remote_id, field="TienThue", value=vat + 10_000)

        # Three people for the tax figures: an accountant prepares, the chief accountant checks, the owner approves.
        chief = _ctx(session, "ketoan@spa.demo")
        if chief is not None:
            if _ctx(session, "ketoanvien@spa.demo") is None:
                setup.create_staff_account(session, owner, email="ketoanvien@spa.demo", full_name="Linh (kế toán viên)",
                                           password=PASSWORD, role="accountant", branch_id=None, employee_id=None,
                                           all_branches=True)
            period = f"{today.year}-{today.month:02d}"
            tax_periods.prepare(session, _ctx(session, "ketoanvien@spa.demo"), period)
            tax_periods.check(session, chief, period)
    finally:
        timeutil.set_clock(None)
    return True


def main() -> None:
    session = SessionLocal()
    membership = session.execute(select(Membership).where(Membership.role == "owner")).scalars().first()
    if membership is None:
        print("No spa yet: run scripts/seed_demo.py first.")
        return
    owner = resolve_context(session, membership.user_id, membership.organization_id)
    added = add_accounting_demo(session, owner, date.today())
    print("Demo accounting added." if added else "Accounting already set up; skipped.")


if __name__ == "__main__":
    main()
