"""Put the massage website's treatments into the CRM's price list, so that guests can book them there.

    python scripts/massage_menu.py            # what is missing, nothing changed
    python scripts/massage_menu.py --add      # adds the missing ones, at the prices printed on the website,
                                              # and switches off those of the old menu (visits already booked stay)

A treatment the price list already has (same code or name) is left as it is, price included. Afterwards: say who does
which treatment (Nhân viên) and enter shifts. From then on the website shows the free times.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from spa.db import SessionLocal  # noqa: E402
from spa.errors import DomainError  # noqa: E402
from spa.models import Membership, Service  # noqa: E402
from spa.services import business_models, catalog, clinic_site  # noqa: E402
from spa.services.massage_menu import OPTIONS, RETIRED, Option  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402


def missing(session: Session) -> list[Option]:
    branch = clinic_site.branch_of(session, "massage")
    if "therapy" not in business_models.branch_models(branch):
        raise SystemExit(f"Cơ sở {branch.name} chưa bật mảng Massage: bật trong Cấu hình trước")
    rows = session.execute(select(Service).where(Service.organization_id == branch.organization_id)).scalars().all()
    known = {s.code for s in rows} | {s.name.casefold() for s in rows}  # switched off counts too: that was somebody's decision
    return [o for o in OPTIONS.values() if o.code not in known and o.name.casefold() not in known]


def add(session: Session) -> list[Option]:
    branch, todo = clinic_site.branch_of(session, "massage"), missing(session)
    owner = _owner(session, branch.organization_id)
    for o in todo:
        catalog.create_service(session, owner, resource_types=[], code=o.code, name=o.name, category=o.category,
                               duration_minutes=o.minutes, price_vnd=o.price_vnd)
    return todo


def outdated(session: Session) -> list[Service]:
    branch = clinic_site.branch_of(session, "massage")
    return list(session.execute(select(Service).where(
        Service.organization_id == branch.organization_id, Service.code.in_(RETIRED), Service.is_active.is_(True))
        .order_by(Service.name)).scalars())


def _owner(session: Session, organization_id: str):
    owner_id = session.execute(select(Membership.user_id).where(
        Membership.role == "owner", Membership.organization_id == organization_id).order_by(Membership.created_at)).scalars().first()
    return resolve_context(session, owner_id, None)


def retire(session: Session) -> list[Service]:
    rows = outdated(session)
    for s in rows:
        catalog.update_service(session, _owner(session, s.organization_id), s.id, resource_types=None, is_active=False)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--add", action="store_true")
    args = parser.parse_args()
    with SessionLocal() as session:
        try:
            rows = add(session) if args.add else missing(session)
            old = [f"{s.name} ({s.code})" for s in (retire(session) if args.add else outdated(session))]
        except DomainError as exc:
            print(f"Không làm được: {exc.message}", file=sys.stderr)
            return 1
    for o in rows:
        print(f"{'Đã thêm' if args.add else 'Chưa có'}: {o.name} ({o.code}), {o.price_vnd:,}đ".replace(",", "."))
    for name in old:
        print(f"{'Đã tắt' if args.add else 'Sẽ tắt'} (menu cũ): {name}")
    print(f"{len(rows)} dịch vụ {'đã thêm' if args.add else 'chưa có trong bảng giá'}, {len(OPTIONS) - len(rows)} dịch vụ đã có sẵn.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
