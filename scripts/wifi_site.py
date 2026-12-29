"""Set up the Wi-Fi scanner of a branch and print its secret key once (give it to the scanner, nobody else).

    python scripts/wifi_site.py --branch Danama --url http://192.168.1.241:8015
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from spa.db import SessionLocal  # noqa: E402
from spa.models import Branch, Membership  # noqa: E402
from spa.services import wifi_attendance  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--branch", required=True)
    parser.add_argument("--url", required=True)
    args = parser.parse_args()
    with SessionLocal() as session:
        owner = resolve_context(session, session.execute(select(Membership.user_id).where(
            Membership.role == "owner").order_by(Membership.created_at)).scalars().first(), None)
        branch = session.execute(select(Branch).where(Branch.name == args.branch)).scalar_one()
        print(wifi_attendance.create_site(session, owner, branch_id=branch.id, url=args.url))
