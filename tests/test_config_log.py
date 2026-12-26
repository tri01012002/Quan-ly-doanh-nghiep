"""Configuration change log: what is recorded, secrets kept out, who sees it."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from spa.errors import Forbidden
from spa.models import ConfigChange
from spa.services import audit, catalog, channels, employees, setup, shifts
from tests.conftest import vn


def _rows(world, ctx=None, **filters):
    return [(r.entity_type, r.action, r.entity_label, json.loads(r.changes_json), r.actor_name)
            for r in audit.list_changes(world.session, ctx or world.owner, **filters)]


def test_changes_are_logged_with_before_and_after(world):
    audit.set_actor(world.session, world.owner)
    catalog.update_service(world.session, world.owner, world.facial.id, resource_types=None, price_vnd=550_000)
    catalog.update_service(world.session, world.owner, world.facial.id, resource_types=None, price_vnd=550_000)  # no-op
    rows = _rows(world, entity_type="service")
    assert rows[0] == ("service", "update", "Chăm sóc da (FACIAL)", {"price_vnd": [500_000, 550_000]}, "Chủ spa")
    assert sum(1 for r in rows if r[1] == "update" and "price_vnd" in r[3]) == 1

    catalog.update_service(world.session, world.owner, world.laser.id, resource_types=["room"])
    assert _rows(world, entity_type="service")[0][3] == {"resource_types": [["laser_machine", "room"], ["room"]]}

    hoa = world.employees["Hoa"]
    employees.set_skills(world.session, world.owner, hoa.id, [(world.facial.id, 3)])
    assert _rows(world, entity_type="employee", entity_id=hoa.id)[0][3] == {
        "skills": [["Chăm sóc da (bậc 2)", "Triệt lông laser (bậc 1)"], ["Chăm sóc da (bậc 3)"]]}

    shift = shifts.create_shifts(world.session, world.owner, [
        {"employee_id": hoa.id, "start_at": vn(9, day=16), "end_at": vn(17, day=16)}])[0]
    shifts.cancel_shift(world.session, world.owner, shift.id)
    created, cancelled = reversed(_rows(world, entity_type="shift", entity_id=shift.id))
    assert (created[1], created[2], created[3]["status"]) == ("create", "Hoa", [None, "planned"])
    assert cancelled[3] == {"status": ["planned", "cancelled"]}


def test_secrets_never_reach_the_log(world):
    lan = world.ctx_for("receptionist", world.employees["Lan"])
    setup.update_staff_account(world.session, world.owner, lan.user_id, password="new-password-1", role="telesale",
                               branch_id=world.branch_id)
    page = channels.create_account(world.session, world.owner, branch_id=world.branch_id, channel="messenger",
                                   display_name="Page", external_id="PAGE-1", access_token="secret-token-1")
    channels.update_account(world.session, world.owner, page.id, access_token="secret-token-2", ai_enabled=False)
    everything = " ".join(r.changes_json for r in world.session.execute(select(ConfigChange)).scalars())
    assert "secret-token" not in everything and "pbkdf2" not in everything and "$" not in everything
    account = [r for r in _rows(world, entity_type="account", entity_id=lan.user_id) if r[1] == "update"]
    assert {k: v for r in account for k, v in r[3].items()} == {
        "password": [None, "(đã đổi)"], "role": ["receptionist", "telesale"],
        "org_scope": ["all", "branches"], "branch_id": [None, world.branch_id]}
    channel = _rows(world, entity_type="channel")
    assert channel[0][3] == {"access_token": [None, "(đã đổi)"], "ai_enabled": [True, False]}
    assert channel[1][1] == "create" and channel[1][3]["access_token"] == [None, "(đã đổi)"]


def test_who_can_read_the_log(world):
    other = setup.create_branch(world.session, world.owner, name="Chi nhánh 2", timezone="Asia/Ho_Chi_Minh",
                                address=None, phone=None)
    catalog.create_resource(world.session, world.owner, branch_id=other.id, name="Phòng A", resource_type="room")
    catalog.update_service(world.session, world.owner, world.facial.id, resource_types=None, price_vnd=600_000)
    limited = world.ctx_for("manager")
    setup.update_staff_account(world.session, world.owner, limited.user_id, branch_id=world.branch_id)
    from spa.tenancy import resolve_context
    limited = resolve_context(world.session, limited.user_id, None)
    seen = {(r[0], r[2]) for r in _rows(world, limited, limit=200)}
    assert ("resource", "Phòng A") not in seen  # another branch
    assert ("resource", "Phòng 1") in seen and ("service", "Chăm sóc da (FACIAL)") in seen
    assert ("resource", "Phòng A") in {(r[0], r[2]) for r in _rows(world, limit=200)}  # the owner sees all
    with pytest.raises(Forbidden):
        audit.list_changes(world.session, world.ctx_for("receptionist"))
