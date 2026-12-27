"""Moves people from the demo to the real system (deploy/noi-bo) without losing what they typed for real.

    python scripts/from_demo.py pack /tmp/x.tar.gz           # in the demo: everything it holds, in one file
    python scripts/from_demo.py list /backups/x.tar.gz       # in the real system: the customers people typed, nothing changed
    python scripts/from_demo.py move /backups/x.tar.gz       # ... puts those customers in, with their care history
    python scripts/from_demo.py unpack /tmp/x.tar.gz         # in a demo: looks at a packed one again

Nothing is ever deleted: the demo keeps its data, and unpack sets the present one aside. Run by noi-bo.ps1 and lan.ps1.

Who is real: the seeds and scripts/demo_live.py make every fake customer before the demo opens ("made-on"), or later in
their own number range, at whole minutes, with nobody signed in. Everybody else was typed by a person or came from the
website form. A made-up record whose name or number a person changed counts too, with only what that person changed.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sqlite3
import sys
import tarfile
import tempfile
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

HOME = Path("/app/storage/demo")
VN = ZoneInfo("Asia/Ho_Chi_Minh")
FIELDS = ("email", "gender", "date_of_birth", "source", "marketing_consent", "do_not_contact", "lead_status", "tier", "interest",
          "next_follow_up_on", "country", "language", "timezone", "campaign")
KINDS = {"meeting": "visit", "stage": "note"}
OTHER = {"service": "dịch vụ", "employee": "nhân viên", "account": "tài khoản", "branch": "cơ sở", "resource": "phòng/máy",
         "material": "vật tư", "supplier": "nhà cung cấp", "commission_rule": "luật hoa hồng", "campaign": "chiến dịch",
         "knowledge": "bài tư vấn", "call_guide": "kịch bản gọi", "quote": "báo giá"}


# --------------------------------------------------------------------------- the file

def pack(home: Path, target: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "demo.db"
        with closing(sqlite3.connect(home / "demo.db")) as live, closing(sqlite3.connect(copy)) as out:
            live.backup(out)  # whole, although the demo is running
            if out.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise SystemExit("Dữ liệu demo bị hỏng, không đóng gói")
        part = target.with_name(target.name + ".part")
        with tarfile.open(part, "w:gz") as tar:
            tar.add(copy, "demo.db")
            for item in sorted(home.iterdir()):
                if not item.name.startswith("demo.db"):
                    tar.add(item, item.name)
        part.replace(target)


def unpack(source: Path, home: Path) -> Path | None:
    """The packed demo in place of the present one, which is kept beside it. Restart the demo afterwards."""
    fresh = home.with_name(home.name + "-moi")
    shutil.rmtree(fresh, ignore_errors=True)  # left half-made by a run that failed
    fresh.mkdir(parents=True)
    with tarfile.open(source) as tar:
        tar.extractall(fresh, filter="data")
    if not (fresh / "demo.db").is_file() or not (fresh / "made-on").is_file():
        raise SystemExit("Tệp này không phải dữ liệu demo")
    kept = None
    if home.exists():
        kept = home.with_name(f"{home.name}-cu-{datetime.now(VN):%Y%m%d-%H%M%S}")
        home.rename(kept)
    fresh.rename(home)
    return kept


# --------------------------------------------------------------------------- who is real

def when(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text).replace(tzinfo=UTC) if text else None


def digits(phone: str) -> str:
    return re.sub(r"\D", "", phone)[-9:]


def seeded_numbers() -> set[str]:
    text = "".join(p.read_text(encoding="utf-8") for p in Path(__file__).parent.glob("seed_*.py"))
    return {digits(n) for n in re.findall(r"\+?\d[\d .\-]{7,}\d", text)}


def by_machine(moment: datetime) -> bool:
    return moment.second == 0 and moment.microsecond == 0


def read(file: Path) -> dict:
    """What people typed in the demo: {"customers": [...], "hidden": n, "other": [...]}."""
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(file) as tar:
        names = tar.getnames()
        tar.extract("demo.db", tmp, filter="data")
        opened = datetime.fromtimestamp(tar.getmember("made-on").mtime, UTC) if "made-on" in names else None
        with closing(sqlite3.connect(Path(tmp) / "demo.db")) as db:
            db.row_factory = sqlite3.Row
            return _read(db, opened)


def _read(db: sqlite3.Connection, opened: datetime | None) -> dict:
    seeds = seeded_numbers()
    log = [dict(r) for r in db.execute("SELECT * FROM config_changes ORDER BY created_at")]
    made_by = {r["entity_id"]: r["actor_name"] for r in log if r["entity_type"] == "customer" and r["action"] == "create"}
    typed: dict[str, set[str]] = {}  # customer -> fields a person changed after the demo opened
    for r in log:
        moment = when(r["created_at"])
        if r["entity_type"] == "customer" and r["action"] == "update" and not by_machine(moment) and opened and moment > opened:
            typed.setdefault(r["entity_id"], set()).update(json.loads(r["changes_json"]))
    people = {r["id"]: r["full_name"] for r in db.execute("SELECT id, full_name FROM users")}
    places = {r["id"]: r["name"] for r in db.execute("SELECT id, name FROM branches")}
    customers, hidden = [], 0
    for r in db.execute("SELECT * FROM customers ORDER BY created_at"):
        moment = when(r["created_at"])
        live = r["phone"].startswith("0900") and made_by.get(r["id"]) is None and by_machine(moment)
        fake = live or (moment <= opened if opened else digits(r["phone"]) in seeds or r["phone"].startswith("0900"))
        changed = typed.get(r["id"], set())
        if fake and not changed & {"phone", "full_name"}:
            continue
        if r["deleted_at"] or r["merged_into_id"]:
            hidden += 1
            continue
        only = changed if fake else None
        out = {k: r[k] for k in FIELDS if (only is None or k in only) and r[k] is not None}
        for key in ("marketing_consent", "do_not_contact"):
            if key in out:
                out[key] = bool(out[key])
        for key in ("date_of_birth", "next_follow_up_on"):
            if key in out:
                out[key] = date.fromisoformat(out[key])
        customers.append({
            "full_name": r["full_name"], "phone": r["phone"], "fields": out, "was_fake": fake,
            "notes": r["notes"] if only is None or "notes" in only else None,
            "created_at": max(moment, opened) if fake and opened else moment,
            "by": made_by.get(r["id"]) or ("sửa từ hồ sơ mẫu" if fake else "form trên web"),
            "branch": places.get(r["branch_id"]), "assigned": people.get(r["assigned_user_id"]),
            "history": _history(db, r["id"], people, opened if fake else None),
        })
    other = sorted({(OTHER[r["entity_type"]], r["entity_label"], r["actor_name"]) for r in log
                    if r["entity_type"] in OTHER and r["action"] == "create" and r["actor_name"] and opened
                    and when(r["created_at"]) > opened and not by_machine(when(r["created_at"]))})
    return {"customers": customers, "hidden": hidden, "other": other}


def _history(db: sqlite3.Connection, customer_id: str, people: dict, since: datetime | None) -> list[dict]:
    found = [{"at": when(r["created_at"]), "kind": r["kind"], "body": r["body"], "who": r["actor_name"]}
             for r in db.execute("SELECT * FROM customer_activities WHERE customer_id = ?", (customer_id,))]
    found += [{"at": when(r["created_at"]), "kind": KINDS.get(r["kind"], r["kind"]), "body": r["body"],
               "who": people.get(r["author_user_id"])}
              for r in db.execute("SELECT * FROM customer_notes WHERE customer_id = ?", (customer_id,))]
    # Services, staff and tills are not the same in the real system, so visits and money go over as text to enter again.
    for r in db.execute("SELECT b.*, s.name AS service FROM bookings b JOIN services s ON s.id = b.service_id WHERE b.customer_id = ?",
                        (customer_id,)):
        found.append({"at": when(r["created_at"]), "kind": "note", "who": None,
                      "body": f"[Bản dùng thử] Lịch {when(r['start_at']).astimezone(VN):%H:%M %d/%m/%Y}, {r['service']}, "
                              f"trạng thái: {r['status']}. Cần đặt lại nếu lịch còn hiệu lực."})
    for r in db.execute("SELECT * FROM payments WHERE customer_id = ? AND voided_at IS NULL", (customer_id,)):
        amount = f"{r['amount_vnd']:,}".replace(",", ".")
        found.append({"at": when(r["received_at"]), "kind": "note", "who": None,
                      "body": f"[Bản dùng thử] Đã ghi {amount} đ ({r['kind']}, {r['method']}) lúc "
                              f"{when(r['received_at']).astimezone(VN):%H:%M %d/%m/%Y}. Cần ghi lại nếu là tiền thật."})
    return sorted((f for f in found if since is None or f["at"] > since), key=lambda f: f["at"])


# --------------------------------------------------------------------------- into the real system

def move(session, found: dict) -> dict:
    """Each customer through the same checks as the screens. A number already there is left as it is: safe to run again."""
    from sqlalchemy import select  # noqa: PLC0415

    from spa.errors import Conflict, DomainError  # noqa: PLC0415
    from spa.models import Branch, CustomerActivity, Membership, User  # noqa: PLC0415
    from spa.services import customers  # noqa: PLC0415
    from spa.tenancy import resolve_context  # noqa: PLC0415

    owners = session.execute(select(User).join(Membership, Membership.user_id == User.id).where(Membership.role == "owner")).scalars().all()
    if not owners or any(u.email.endswith("@spa.demo") for u in owners):
        raise SystemExit("Đây không phải bản dùng thật: không chuyển")
    owner = resolve_context(session, owners[0].id, None)
    places = {b.name.casefold(): b.id for b in session.execute(select(Branch)).scalars()}
    staff: dict[str, list[str]] = {}
    for user in session.execute(select(User).where(User.is_active.is_(True))).scalars():
        staff.setdefault(user.full_name.casefold(), []).append(user.id)
    done = {"moved": [], "there": [], "failed": [], "unassigned": 0}
    for c in found["customers"]:
        same_name = staff.get((c["assigned"] or "").casefold(), [])
        assigned = same_name[0] if len(same_name) == 1 else None
        try:
            made = customers.create_customer(session, owner, full_name=c["full_name"], phone=c["phone"], **c["fields"],
                                             branch_id=places.get((c["branch"] or "").casefold()), assigned_user_id=assigned)
        except Conflict:
            session.rollback()
            done["there"].append(c)
            continue
        except DomainError as exc:
            session.rollback()
            done["failed"].append((c, exc.message))
            continue
        made.notes, made.created_at = c["notes"], c["created_at"]
        for h in c["history"]:
            session.add(CustomerActivity(organization_id=made.organization_id, customer_id=made.id, user_id=None, actor_name=h["who"],
                                         kind=h["kind"], body=h["body"], created_at=h["at"]))
        made.last_activity_at = c["history"][-1]["at"] if c["history"] else None
        session.commit()
        done["moved"].append(c)
        done["unassigned"] += assigned is None
    return done


def show(found: dict) -> None:
    rows = found["customers"]
    print(f"Khách do người nhập (không phải dữ liệu giả): {len(rows)}")
    for n, c in enumerate(rows, 1):
        print(f"  {n}. {c['full_name']} · {c['phone']} · {c['created_at'].astimezone(VN):%d/%m %H:%M} · {c['by']}"
              f" · {len(c['history'])} dòng lịch sử")
    if found["hidden"]:
        print(f"Bỏ qua {found['hidden']} hồ sơ đã bị xóa hoặc gộp ở bản dùng thử.")
    if found["other"]:
        print("Người dùng còn tự thêm các mục sau. Chúng không tự chuyển, cần nhập lại nếu là thật:")
        for kind, label, who in found["other"]:
            print(f"  - {kind}: {label} ({who})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("does", choices=("pack", "list", "move", "unpack"))
    parser.add_argument("file", type=Path)
    parser.add_argument("--home", type=Path, default=HOME)
    args = parser.parse_args()
    if args.does == "pack":
        pack(args.home, args.file)
    elif args.does == "unpack":
        kept = unpack(args.file, args.home)
        print(f"Đã nạp. Dữ liệu demo trước đó giữ ở {kept}" if kept else "Đã nạp.")
    else:
        found = read(args.file)
        if args.does == "list":
            show(found)
            return 0 if found["customers"] else 3  # 3: nobody to move
        from spa.db import SessionLocal  # noqa: PLC0415

        with SessionLocal() as session:
            done = move(session, found)
        print(f"Đã chuyển {len(done['moved'])} khách. Đã có sẵn số điện thoại, giữ nguyên: {len(done['there'])}.")
        if done["unassigned"]:
            print(f"{done['unassigned']} khách chưa có người phụ trách: chủ giao trong mục Khách hàng.")
        for c, why in done["failed"]:
            print(f"KHÔNG chuyển được {c['full_name']} · {c['phone']}: {why}. Nhập tay khách này.")
        return 1 if done["failed"] else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
