"""Sets up a real, empty system and gives people their accounts, each with a password of its own.

    python scripts/accounts.py init --owner-name "Nguyễn A" --owner-login chu --branches "Danama, APEC"
    python scripts/accounts.py add --role telesale --branch Danama --names "Lan, Hồng"

Nothing made up goes in: no customers, visits or prices. Run by deploy/noi-bo/noi-bo.ps1. The passwords are printed once
(name, login, password, separated by tabs) and stored nowhere but as hashes: whoever forgets theirs gets a new one from
the owner in Cấu hình > Tài khoản đăng nhập.
"""

from __future__ import annotations

import argparse
import re
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from spa.db import SessionLocal  # noqa: E402
from spa.errors import DomainError  # noqa: E402
from spa.models import Branch, Employee, Membership, User  # noqa: E402
from spa.services import employees, setup  # noqa: E402
from spa.services.customers import fold  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

DOMAIN = "danama.local"  # a login name, not a mailbox: nothing is ever sent there
CODES = {"telesale": ("telesale", "TS"), "receptionist": ("reception", "LT"), "technician": ("technician", "KTV"),
         "doctor": ("doctor", "BS"), "assistant": ("assistant", "PT"), "marketing": ("marketing", "MK")}
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i: read off a screen and typed on a phone


def password() -> str:
    part = ["".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(3)]
    return "-".join((part[0].capitalize(), *part[1:]))


def split(text: str) -> list[str]:
    return [" ".join(p.split()) for p in text.split(",") if p.strip()]


def login_for(session: Session, name: str) -> str:
    """Quỳnh -> quynh@danama.local; a second Quỳnh -> quynh2@..."""
    base = re.sub(r"[^a-z0-9]", "", fold(name)) or "nhanvien"
    for n in range(1, 1000):
        email = f"{base}{n if n > 1 else ''}@{DOMAIN}"
        if session.execute(select(User.id).where(User.email == email)).first() is None:
            return email
    raise SystemExit("Quá nhiều tài khoản trùng tên")


def init(session: Session, owner_name: str, owner_login: str, branches: list[str], organization: str = "Danama") -> list[tuple[str, str, str]]:
    secret = password()
    email = owner_login if "@" in owner_login else f"{owner_login}@{DOMAIN}"
    ids = setup.bootstrap(session, organization_name=organization, branch_name=branches[0], timezone="Asia/Ho_Chi_Minh",
                          owner_email=email, owner_name=owner_name, owner_password=secret)
    owner = resolve_context(session, ids["user_id"], None)
    for name in branches[1:]:
        setup.create_branch(session, owner, name=name, timezone="Asia/Ho_Chi_Minh", address=None, phone=None)
    return [(owner_name, email, secret)]


def add(session: Session, names: list[str], role: str, branch_name: str) -> list[tuple[str, str, str]]:
    """An employee record and an account each. A name that already has an account of this role is left as it is."""
    owner_id = session.execute(select(Membership.user_id).where(Membership.role == "owner").order_by(Membership.created_at)).scalars().first()
    if owner_id is None:
        raise SystemExit("Hệ thống chưa được khởi tạo: chạy init trước")
    owner = resolve_context(session, owner_id, None)
    branch = next((b for b in session.execute(select(Branch).where(Branch.is_active.is_(True))).scalars()
                   if b.name.casefold() == branch_name.casefold()), None)
    if branch is None:
        raise SystemExit(f"Không có cơ sở {branch_name}")
    department, prefix = CODES[role]
    made = []
    for name in names:
        if session.execute(select(Employee.id).where(Employee.full_name == name, Employee.department == department,
                                                     Employee.user_id.is_not(None))).first():
            print(f"Đã có tài khoản {role} tên {name}, bỏ qua", file=sys.stderr)
            continue
        used = set(session.execute(select(Employee.code)).scalars())
        code = next(c for c in (f"{prefix}{n:02d}" for n in range(1, 1000)) if c not in used)
        person = employees.create_employee(session, owner, branch_id=branch.id, code=code, full_name=name, department=department)
        email, secret = login_for(session, name), password()
        setup.create_staff_account(session, owner, email=email, full_name=name, password=secret, role=role, branch_id=branch.id,
                                   employee_id=person.id)
        made.append((name, email, secret))
    return made


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    does = parser.add_subparsers(dest="does", required=True)
    first = does.add_parser("init")
    first.add_argument("--owner-name", required=True)
    first.add_argument("--owner-login", default="chu")
    first.add_argument("--branches", default="Danama")
    more = does.add_parser("add")
    more.add_argument("--names", required=True)
    more.add_argument("--role", choices=sorted(CODES), default="telesale")
    more.add_argument("--branch", default="Danama")
    args = parser.parse_args()
    with SessionLocal() as session:
        try:
            made = (init(session, args.owner_name, args.owner_login, split(args.branches)) if args.does == "init"
                    else add(session, split(args.names), args.role, args.branch))
        except DomainError as exc:
            print(f"Không tạo được: {exc.message}", file=sys.stderr)
            return 1
    for row in made:
        print("\t".join(row))
    return 0


if __name__ == "__main__":
    sys.exit(main())
