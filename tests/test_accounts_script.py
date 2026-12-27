"""The real system for the office (deploy/noi-bo): starts empty, one password a person, and its secrets never reach GitHub."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from sqlalchemy import func, select

from scripts import accounts
from spa.models import Customer, Employee, Membership, Service, User
from spa.security import verify_password
from spa.services import customers, permissions
from spa.tenancy import resolve_context

ROOT = Path(__file__).resolve().parent.parent
NAMES = ["Hằng", "Đào", "Thư", "Thu", "Vy"]


@pytest.fixture
def real(session):
    return session, accounts.init(session, "Chủ thật", "chu", ["Danama", "APEC"])


def test_it_starts_empty_and_everybody_has_a_password_of_their_own(real):
    s, owner = real
    made = accounts.add(s, NAMES, "telesale", "danama")
    assert [(n, e) for n, e, _ in owner + made] == [
        ("Chủ thật", "chu@danama.local"), ("Hằng", "hang@danama.local"), ("Đào", "dao@danama.local"), ("Thư", "thu@danama.local"),
        ("Thu", "thu2@danama.local"), ("Vy", "vy@danama.local")]
    assert len({p for *_, p in owner + made}) == 6 and all(len(p) == 14 for *_, p in made)
    for _, email, password in made:
        user = s.execute(select(User).where(User.email == email)).scalar_one()
        assert verify_password(password, user.password_hash)
        assert s.execute(select(Membership.role).where(Membership.user_id == user.id)).scalar_one() == "telesale"
    assert s.execute(select(Employee.code).order_by(Employee.code)).scalars().all() == ["TS01", "TS02", "TS03", "TS04", "TS05"]
    assert [s.execute(select(func.count()).select_from(m)).scalar_one() for m in (Customer, Service)] == [0, 0]


def test_running_it_again_makes_nobody_twice_and_no_second_owner(real):
    s, _ = real
    accounts.add(s, NAMES[:2], "telesale", "Danama")
    assert [n for n, *_ in accounts.add(s, NAMES[:3], "telesale", "Danama")] == ["Thư"]
    with pytest.raises(Exception, match="already set up"):
        accounts.init(s, "Người khác", "khac", ["X"])
    with pytest.raises(SystemExit):
        accounts.add(s, ["Lan"], "telesale", "Không có")


def test_a_telesale_keeps_to_their_own_customers_and_takes_no_list_out(real):
    s, _ = real
    made = accounts.add(s, ["Vy", "Nhi"], "telesale", "Danama")
    vy, nhi = (resolve_context(s, s.execute(select(User.id).where(User.email == e)).scalar_one(), None) for _, e, _ in made)
    c = customers.create_customer(s, vy, full_name="Khách", phone="0909123123", source="facebook")
    assert c.assigned_user_id == vy.user_id
    assert [x.id for x in customers.search_customers(s, vy)] == [c.id] and customers.search_customers(s, nhi) == []
    assert not any(permissions.has(s, vy, k) for k in ("customers.export", "reports.export", "dashboard.export"))


def test_keys_and_passwords_of_a_machine_stay_on_it():
    for path in (".env", "deploy/noi-bo/.env", "deploy/noi-bo/tai-khoan.txt", "deploy/lan/.env", "deploy/demo/.env", "TAI_KHOAN.md"):
        done = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT, check=False)
        if done.returncode == 128:
            pytest.skip("not a git checkout")
        assert done.returncode == 0, path


def test_the_real_system_is_not_the_demo():
    script = (ROOT / "deploy" / "noi-bo" / "noi-bo.ps1").read_bytes()
    compose = (ROOT / "deploy" / "noi-bo" / "docker-compose.noi-bo.yml").read_text("utf-8")
    assert script.startswith(b"\xef\xbb\xbf")  # Windows PowerShell reads Vietnamese only with this mark
    text = script.decode("utf-8-sig")
    assert "docker-compose.prod.yml" in text and "danama-that" in text
    # Only the move out of the demo touches the demo, and only to read it.
    start, end = text.index("if ($Action -eq 'chuyen') {\n    $lanEnv"), text.index("$ip = (Get-NetIP")
    assert "danama-lan" not in text[:start] + text[end:]
    for danger in ("down -v", "'reset'", "seed_demo", "DEMO_"):
        assert danger not in text + compose, danger
