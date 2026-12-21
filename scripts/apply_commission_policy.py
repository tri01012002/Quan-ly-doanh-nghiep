"""Put the owner's dental commission policy (21/12/2026) into a spa's settings: commission on payment, the commission
groups of dental services (by name) and the rates of spa.services.commission_policy.

    python scripts/apply_commission_policy.py                       # only shows what would change
    python scripts/apply_commission_policy.py --apply               # makes the changes (as the owner)
    python scripts/apply_commission_policy.py --apply --from 2027-01-01   # rates for services from that day on

Uses the database of the app's settings (DATABASE_URL). Running it again changes nothing. Months already closed
keep what they froze; open months are recalculated. Massage, aesthetics and CTV get no rate (none was given).
The same can be done by hand in Cấu hình > Hoa hồng.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from spa.db import SessionLocal  # noqa: E402
from spa.models import Membership, Organization  # noqa: E402
from spa.services import audit, commission_policy  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="make the changes (default: only show them)")
    parser.add_argument("--from", dest="effective_from", type=date.fromisoformat, default=None,
                        help="rates apply to services from this day (YYYY-MM-DD); default: from always")
    parser.add_argument("--organization", default=None, help="organization id, when the database has several")
    args = parser.parse_args()

    session = SessionLocal()
    query = select(Membership).where(Membership.role == "owner")
    if args.organization:
        query = query.where(Membership.organization_id == args.organization)
    owners = session.execute(query).scalars().all()
    orgs = {m.organization_id for m in owners}
    if len(orgs) != 1:
        names = [session.get(Organization, o).name for o in orgs]
        print("Choose the spa with --organization <id>:" if orgs else "No spa found.", *names)
        return
    owner = resolve_context(session, owners[0].user_id, owners[0].organization_id)
    audit.set_actor(session, owner)  # the change log names the owner
    changes = commission_policy.apply_dental(session, owner, effective_from=args.effective_from,
                                             dry_run=not args.apply)
    print(session.get(Organization, owner.organization_id).name)
    for line in changes or ["Không có gì cần đổi: chính sách đã có sẵn."]:
        print(" -", line)
    if changes and not args.apply:
        print("Chưa đổi gì. Chạy lại với --apply để áp dụng.")


if __name__ == "__main__":
    main()
