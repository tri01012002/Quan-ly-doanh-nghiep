"""Back end of the settings screens: staff accounts, certifications, resources, channel scoping."""

from __future__ import annotations

from datetime import date

import pytest

from spa.errors import Forbidden, InvalidRequest, NotFound
from spa.services import catalog, channels, employees, permissions, setup
from spa.tenancy import resolve_context


def _account(world, user_id):
    return next(a for a in setup.list_staff_accounts(world.session, world.owner) if a["user_id"] == user_id)


def test_list_and_update_staff_accounts(world):
    receptionist = world.ctx_for("receptionist", world.employees["Lan"])
    rows = {a["email"]: a for a in setup.list_staff_accounts(world.session, world.owner)}
    assert rows["owner@spa.test"]["role"] == "owner"
    lan = next(a for a in rows.values() if a["user_id"] == receptionist.user_id)
    assert (lan["role"], lan["employee_name"], lan["status"]) == ("receptionist", "Lan", "active")

    row = setup.update_staff_account(world.session, world.owner, receptionist.user_id, role="telesale",
                                     branch_id=world.branch_id, password="new-password-1")
    assert (row["role"], row["branch_id"]) == ("telesale", world.branch_id)
    setup.login(world.session, lan["email"], "new-password-1")
    with pytest.raises(Exception):
        setup.login(world.session, lan["email"], "Spa-test-pass-26")

    setup.update_staff_account(world.session, world.owner, receptionist.user_id, active=False)
    assert _account(world, receptionist.user_id)["status"] == "disabled"
    with pytest.raises(Forbidden):
        resolve_context(world.session, receptionist.user_id, None)
    setup.update_staff_account(world.session, world.owner, receptionist.user_id, active=True)
    assert resolve_context(world.session, receptionist.user_id, None).role == "telesale"


def test_account_changes_are_guarded(world):
    manager = world.ctx_for("manager")
    technician = world.ctx_for("technician", world.employees["Hoa"])
    # Accounts are settings: only the owner changes them; managers can only look.
    with pytest.raises(Forbidden) as not_owner:
        setup.update_staff_account(world.session, manager, technician.user_id, active=False)
    assert not_owner.value.code == "permission_denied"
    with pytest.raises(Forbidden):
        setup.create_staff_account(world.session, manager, email="x@spa.test", full_name="X", password="Spa-test-pass-26",
                                   role="receptionist", branch_id=None, employee_id=None)
    assert technician.user_id in {a["user_id"] for a in setup.list_staff_accounts(world.session, manager)}
    with pytest.raises(InvalidRequest) as own:
        setup.update_staff_account(world.session, world.owner, world.owner.user_id, active=False)
    assert own.value.code == "cannot_change_self"
    # One owner: the account that set the system up. Nobody else can be made or created an owner.
    with pytest.raises(InvalidRequest) as single:
        setup.update_staff_account(world.session, world.owner, technician.user_id, role="owner")
    assert single.value.code == "single_owner"
    with pytest.raises(InvalidRequest) as single:
        setup.create_staff_account(world.session, world.owner, email="o2@spa.test", full_name="O2",
                                   password="Spa-test-pass-26", role="owner", branch_id=None, employee_id=None)
    assert single.value.code == "single_owner"
    with pytest.raises(InvalidRequest):
        setup.update_staff_account(world.session, world.owner, technician.user_id, password="short")
    with pytest.raises(Forbidden):
        setup.list_staff_accounts(world.session, technician)
    assert _account(world, technician.user_id)["role"] == "technician"


def test_branch_manager_sees_only_their_branch(world):
    other = setup.create_branch(world.session, world.owner, name="Chi nhánh 2", timezone="Asia/Ho_Chi_Minh",
                                address=None, phone=None)
    user = setup.create_staff_account(world.session, world.owner, email="ql1@spa.test", full_name="QL 1",
                                      password="Spa-test-pass-26", role="manager", branch_id=world.branch_id,
                                      employee_id=None)
    branch_manager = resolve_context(world.session, user.id, None)
    elsewhere = setup.create_staff_account(world.session, world.owner, email="ql2@spa.test", full_name="QL 2",
                                           password="Spa-test-pass-26", role="receptionist", branch_id=other.id,
                                           employee_id=None)
    listed = {a["user_id"] for a in setup.list_staff_accounts(world.session, branch_manager)}
    assert elsewhere.id not in listed and user.id in listed
    with pytest.raises(Forbidden):
        setup.update_staff_account(world.session, branch_manager, elsewhere.id, active=False)

    page = channels.create_account(world.session, world.owner, branch_id=other.id, channel="messenger",
                                   display_name="Page 2", external_id="PAGE-2")
    with pytest.raises(Forbidden):  # "channels.view": the owner's to grant, then only of their branch
        channels.list_accounts(world.session, branch_manager)
    permissions.set_matrix(world.session, world.owner, [
        {"permission": "channels.view", "role": branch_manager.profile, "allowed": True}])
    assert page.id not in {a.id for a in channels.list_accounts(world.session, branch_manager)}
    with pytest.raises(Forbidden):
        channels.update_account(world.session, branch_manager, page.id, ai_enabled=False)


def test_certifications_and_resource_reactivation(world):
    hoa = world.employees["Hoa"].id
    employees.add_certification(world.session, world.owner, hoa, name="Chứng chỉ laser", number="L-1",
                                issued_on=date(2025, 1, 1), expires_on=date(2027, 1, 1))
    employees.add_certification(world.session, world.owner, hoa, name="Chăm sóc da", number=None,
                                issued_on=None, expires_on=date(2026, 6, 1))
    certs = employees.list_certifications(world.session, world.owner, hoa)
    assert [c.name for c in certs] == ["Chăm sóc da", "Chứng chỉ laser"]  # soonest expiry first

    room = world.rooms[0]
    assert not catalog.set_resource_active(world.session, world.owner, room.id, False).is_active
    assert catalog.set_resource_active(world.session, world.owner, room.id, True).is_active
    with pytest.raises(NotFound):
        employees.list_certifications(world.session, world.owner, "missing")


def test_shift_cancel_keeps_attendance_history(world, clock):
    from spa.errors import Conflict
    from spa.services import attendance, shifts
    from tests.conftest import vn

    lan, tuan = world.employees["Lan"].id, world.employees["Tuấn"].id
    lan_shift, tuan_shift = (shifts.list_shifts(world.session, world.owner, branch_id=world.branch_id,
                                                start_day=date(2026, 12, 14), end_day=date(2026, 12, 14),
                                                employee_id=e)[0] for e in (lan, tuan))
    clock.set(vn(9, 5))
    attendance.check_in(world.session, world.owner, employee_id=lan, method="manual")
    with pytest.raises(Conflict) as attended:
        shifts.cancel_shift(world.session, world.owner, lan_shift.id)
    assert attended.value.code == "shift_already_attended"
    assert shifts.cancel_shift(world.session, world.owner, tuan_shift.id).status == "cancelled"  # sent home: fine

    later = shifts.create_shifts(world.session, world.owner, [
        {"employee_id": tuan, "start_at": vn(18), "end_at": vn(20)}])[0]
    clock.set(vn(21))
    with pytest.raises(Conflict) as ended:
        shifts.cancel_shift(world.session, world.owner, later.id)
    assert ended.value.code == "shift_ended"


def test_spa_name_and_branch_details(world):
    from spa.errors import Conflict
    manager = world.ctx_for("manager")
    with pytest.raises(Forbidden):
        setup.update_organization(world.session, manager, name="Khác")
    assert setup.update_organization(world.session, world.owner, name="  Spa Hoa Mộc ").name == "Spa Hoa Mộc"

    owner = world.owner
    branch = setup.update_branch(world.session, owner, world.branch_id, name="Quận 1",
                                 address="12 Lê Lợi, Q.1", phone="028 3822 1234")
    assert (branch.name, branch.address, branch.phone) == ("Quận 1", "12 Lê Lợi, Q.1", "028 3822 1234")
    assert setup.update_branch(world.session, owner, world.branch_id, address="  ").address is None
    with pytest.raises(InvalidRequest) as bad_phone:
        setup.update_branch(world.session, owner, world.branch_id, phone="gọi em")
    assert bad_phone.value.code == "invalid_phone"
    with pytest.raises(InvalidRequest):
        setup.update_branch(world.session, owner, world.branch_id, name=" ")
    # Managers can't change branch details, the time zone or turn it off; the zone is fixed once shifts exist.
    for change in ({"address": "khác"}, {"is_active": False}):
        with pytest.raises(Forbidden):
            setup.update_branch(world.session, manager, world.branch_id, **change)
    with pytest.raises(Conflict) as locked:
        setup.update_branch(world.session, world.owner, world.branch_id, timezone="Asia/Bangkok")
    assert locked.value.code == "timezone_locked"
    fresh = setup.create_branch(world.session, world.owner, name="Hà Nội", timezone="Asia/Ho_Chi_Minh",
                                address=None, phone=None)
    assert setup.update_branch(world.session, world.owner, fresh.id, timezone="Asia/Bangkok").timezone == "Asia/Bangkok"


def test_turning_a_branch_off(world, clock):
    from spa.errors import Conflict
    from spa.services import bookings
    from tests.conftest import vn

    def close(branch_id):
        with pytest.raises(Conflict) as err:
            setup.update_branch(world.session, world.owner, branch_id, is_active=False)
        return err.value

    assert close(world.branch_id).code == "last_branch"
    second = setup.create_branch(world.session, world.owner, name="Chi nhánh 2", timezone="Asia/Ho_Chi_Minh",
                                 address=None, phone=None)
    booking, _ = bookings.create_booking(world.session, world.owner, branch_id=world.branch_id,
                                         customer_id=world.customers[0].id, service_id=world.facial.id,
                                         start_at=vn(10), idempotency_key=world.key())
    err = close(world.branch_id)
    assert (err.code, err.details) == ("branch_has_bookings", {"count": 1})
    bookings.cancel(world.session, world.owner, booking.id, reason=None)
    page = channels.create_account(world.session, world.owner, branch_id=world.branch_id, channel="messenger",
                                   display_name="Page", external_id="PAGE-1", access_token="t")
    assert close(world.branch_id).code == "branch_has_channels"
    channels.update_account(world.session, world.owner, page.id, is_active=False)

    setup.update_branch(world.session, world.owner, world.branch_id, is_active=False)
    assert [b.name for b in setup.list_branches(world.session, world.owner)] == ["Chi nhánh 2"]
    listed = setup.list_branches(world.session, world.owner, include_inactive=True)
    assert {(b.name, b.is_active) for b in listed} == {("Chi nhánh 1", False), ("Chi nhánh 2", True)}
    with pytest.raises(NotFound):  # nothing new can be booked there
        bookings.find_slots(world.session, world.owner, branch_id=world.branch_id, service_id=world.facial.id,
                            day=date(2026, 12, 14))
    setup.update_branch(world.session, world.owner, world.branch_id, is_active=True)
    assert second.is_active


def test_only_the_owner_changes_settings(world):
    """Every change under Cấu hình is the owner's; a manager (even of every branch) can only look."""
    from spa.services import calls, commissions, daily_report, knowledge, shifts

    s, w = world.session, world
    manager = w.ctx_for("manager")
    hoa = w.employees["Hoa"].id
    attempts = {
        "service": lambda c: catalog.create_service(s, c, code="X", name="X", category="spa", duration_minutes=30,
                                                     buffer_minutes=0, price_vnd=1, resource_types=[]),
        "price": lambda c: catalog.update_service(s, c, w.facial.id, resource_types=None, price_vnd=1),
        "room": lambda c: catalog.create_resource(s, c, branch_id=w.branch_id, name="P9", resource_type="room"),
        "room off": lambda c: catalog.set_resource_active(s, c, w.rooms[0].id, False),
        "employee": lambda c: employees.create_employee(s, c, branch_id=w.branch_id, code="N1", full_name="N",
                                                        department="reception"),
        "employee edit": lambda c: employees.update_employee(s, c, hoa, full_name="Hoa 2"),
        "skills": lambda c: employees.set_skills(s, c, hoa, []),
        "certification": lambda c: employees.add_certification(s, c, hoa, name="x", number=None, issued_on=None,
                                                               expires_on=None),
        "channel": lambda c: channels.create_account(s, c, branch_id=w.branch_id, channel="webchat",
                                                     display_name="Web"),
        "knowledge": lambda c: knowledge.create_article(s, c, title="t", body="b"),
        "commission": lambda c: commissions.set_rule(s, c, role="performer", kind="percent", percent=5),
        "call centre": lambda c: calls.create_account(s, c, branch_id=w.branch_id, provider="generic",
                                                      display_name="H"),
        "call script": lambda c: calls.update_script(s, c, criteria=calls.DEFAULT_CRITERIA, min_talk_seconds=30),
        "daily report": lambda c: daily_report.update_settings(s, c, enabled=False),
        "account": lambda c: setup.create_staff_account(s, c, email="n@spa.test", full_name="N",
                                                        password="Spa-test-pass-26", role="receptionist",
                                                        branch_id=None, employee_id=None),
        "branch": lambda c: setup.update_branch(s, c, w.branch_id, phone="0281234567"),
    }
    for name, attempt in attempts.items():
        with pytest.raises(Forbidden) as refused:
            attempt(manager)
        assert refused.value.code == "permission_denied", name
    for name, attempt in attempts.items():
        attempt(w.owner)  # the owner can do every one of them
    # Managers still see the settings.
    assert catalog.list_services(s, manager) and calls.get_script(s, manager)["criteria"]
