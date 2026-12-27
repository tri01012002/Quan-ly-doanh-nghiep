"""Moving from the demo to the real system: the made-up data goes into one file, what people typed goes over, nothing is lost."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from scripts import accounts, from_demo
from spa import timeutil
from spa.db import Base
from spa.models import Branch, Customer, CustomerActivity
from spa.services import customers, setup
from spa.tenancy import resolve_context

ROOT = Path(__file__).resolve().parent.parent
OPENED = datetime(2026, 12, 26, 3, 0, 7, tzinfo=UTC)


@pytest.fixture
def demo(tmp_path):
    """A small demo: one seeded customer, one of the live data, two typed by people, one seeded that a person changed."""
    home = tmp_path / "demo"
    home.mkdir()
    (home / "drive").mkdir()
    (home / "drive" / "a.txt").write_text("tệp")
    engine = create_engine(f"sqlite:///{home / 'demo.db'}")
    Base.metadata.create_all(engine)
    now = [OPENED - timedelta(hours=1)]
    timeutil.set_clock(lambda: now[0])
    with Session(engine, expire_on_commit=False) as s:
        ids = setup.bootstrap(s, organization_name="Demo", branch_name="Danama", timezone="Asia/Ho_Chi_Minh",
                              owner_email="owner@spa.demo", owner_name="Chủ", owner_password="Mat-khau-demo-1")
        owner = resolve_context(s, ids["user_id"], None)
        branch = s.execute(select(Branch.id)).scalar_one()
        nobody = type(owner)(user_id=None, organization_id=owner.organization_id, role="owner")

        def add(who, name, phone, **more):
            return customers.create_customer(s, who, full_name=name, phone=phone, branch_id=branch, **more)

        add(owner, "Khách giả", "0911000001")
        changed = add(owner, "Khách giả hai", "0911000002", interest="Thứ bịa ra", notes="Ghi chú bịa")
        now[0] = OPENED + timedelta(hours=5)
        now[0] = now[0].replace(second=0, microsecond=0)
        add(nobody, "Khách tự sinh", "0900100200")
        now[0] = OPENED + timedelta(hours=6, seconds=3, microseconds=412)
        real = add(owner, "Khách Thật", "0903111222", source="zalo", interest="Niềng răng", notes="Hỏi giá")
        customers.add_note(s, owner, real.id, kind="call", body="Hẹn gọi lại thứ Hai")
        add(owner, "Số Đầu 0900", "0900100777")  # the live data's range, but a person typed it
        customers.update_customer(s, owner, changed.id, full_name="Chị Hoa", phone="0903111333")
        gone = add(owner, "Nhập nhầm", "0903111444")
        gone.deleted_at = now[0]
        s.commit()
    engine.dispose()
    timeutil.set_clock(None)
    (home / "made-on").write_text("2026-12-26")
    os.utime(home / "made-on", (OPENED.timestamp(), OPENED.timestamp()))
    file = tmp_path / "du-lieu-gia.tar.gz"
    from_demo.pack(home, file)
    return home, file


def test_only_what_people_typed_counts_as_real(demo):
    found = from_demo.read(demo[1])
    assert {c["full_name"] for c in found["customers"]} == {"Khách Thật", "Số Đầu 0900", "Chị Hoa"}
    assert found["hidden"] == 1
    hoa = next(c for c in found["customers"] if c["full_name"] == "Chị Hoa")
    assert hoa["was_fake"] and "interest" not in hoa["fields"] and hoa["notes"] is None  # the made-up part stays behind
    assert not any("bịa" in h["body"] for h in hoa["history"])


def test_they_arrive_with_their_history_once(demo, session):
    accounts.init(session, "Chủ thật", "chu", ["Danama", "APEC"])
    found = from_demo.read(demo[1])
    assert len(from_demo.move(session, found)["moved"]) == 3
    made = session.execute(select(Customer).where(Customer.phone == "0903111222")).scalar_one()
    assert (made.source, made.interest, made.notes) == ("zalo", "Niềng răng", "Hỏi giá")
    assert made.created_at == OPENED + timedelta(hours=6, seconds=3, microseconds=412)
    bodies = session.execute(select(CustomerActivity.body).where(CustomerActivity.customer_id == made.id)).scalars().all()
    assert bodies.count("Hỏi giá") == 1 and "Hẹn gọi lại thứ Hai" in bodies
    again = from_demo.move(session, found)
    assert not again["moved"] and len(again["there"]) == 3
    assert session.execute(select(func.count()).select_from(Customer)).scalar_one() == 3


def test_it_never_writes_into_a_demo(demo, session):
    setup.bootstrap(session, organization_name="Demo", branch_name="Danama", timezone="Asia/Ho_Chi_Minh",
                    owner_email="owner@spa.demo", owner_name="Chủ", owner_password="Mat-khau-demo-1")
    with pytest.raises(SystemExit):
        from_demo.move(session, from_demo.read(demo[1]))
    assert session.execute(select(func.count()).select_from(Customer)).scalar_one() == 0


def test_the_file_can_be_used_again_and_the_present_data_is_kept(demo, tmp_path):
    home, file = demo
    count = "SELECT count(*) FROM customers"
    before = sqlite3.connect(home / "demo.db").execute(count).fetchone()
    with sqlite3.connect(home / "demo.db") as db:
        db.execute("DELETE FROM customer_activities")
        db.execute("DELETE FROM customers")
    kept = from_demo.unpack(file, home)
    assert sqlite3.connect(home / "demo.db").execute(count).fetchone() == before
    assert (home / "drive" / "a.txt").read_text() == "tệp" and (home / "made-on").is_file()
    assert sqlite3.connect(kept / "demo.db").execute(count).fetchone() == (0,)
    (tmp_path / "la.tar.gz").write_bytes(b"khong phai")
    with pytest.raises(tarfile.TarError):
        from_demo.unpack(tmp_path / "la.tar.gz", home)
    assert (home / "demo.db").is_file()


def test_the_old_address_leads_to_the_real_system():
    """In a process of its own: it changes the app's routes."""
    code = """
import sys; sys.path.insert(0, 'deploy/lan')
from fastapi.testclient import TestClient
import lan_app
c = TestClient(lan_app.app, base_url='http://192.168.1.50:8010', follow_redirects=False)
r = c.get('/'); assert (r.status_code, r.headers['location']) == (307, 'http://192.168.1.50:8020/'), (r.status_code, r.headers)
assert c.get('/assets/x.js').status_code == 307
assert c.post('/api/v1/customers', json={}).status_code == 410 and c.get('/api/v1/customers').status_code == 410
assert c.get('/health').status_code == 200
lan_app.MOVED_TO = ''
assert c.get('/').status_code == 200 and c.get('/api/v1/customers').status_code == 401
"""
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "LAN_MOVED_TO": "8020"}, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-1500:]
