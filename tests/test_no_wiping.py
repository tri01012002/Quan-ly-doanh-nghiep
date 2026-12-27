"""Nobody empties the system: only the owner removes a customer, one at a time, and it can be undone."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from spa.errors import Forbidden
from spa.models import Customer, RolePermission, UserPermission
from spa.services import customer_lifecycle, permission_admin, permissions
from spa.services.permission_catalog import BUILT_IN
from tests.test_api import API, auth, client, login  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parent.parent
ROLES = ("manager", "receptionist", "telesale", "technician", "doctor", "assistant", "marketing", "cashier", "accountant",
         "chief_accountant")


def test_only_the_owner_removes_a_customer(world):
    w = world
    for role in ROLES:
        ctx = w.ctx_for(role)
        assert not permissions.has(w.session, ctx, "customers.delete"), role
        with pytest.raises(Forbidden):
            customer_lifecycle.hide(w.session, ctx, w.customers[0].id, "Thử xóa")
    assert permissions.has(w.session, w.owner, "customers.delete")
    customer_lifecycle.hide(w.session, w.owner, w.customers[0].id, "Khách xin xóa")
    left = [c for c in w.session.query(Customer) if c.deleted_at is None]
    assert len(left) == len(w.customers) - 1  # that one, nobody else
    customer_lifecycle.restore(w.session, w.ctx_for("manager"), w.customers[0].id)
    assert w.session.get(Customer, w.customers[0].id).deleted_at is None


def test_the_right_cannot_be_given_away_nor_left_over_from_before(world):
    w = world
    manager = w.ctx_for("manager")
    with pytest.raises(Forbidden):
        permissions.set_matrix(w.session, w.owner, [{"permission": "customers.delete", "role": "manager", "allowed": True}])
    with pytest.raises(Forbidden):
        permission_admin.save_account(w.session, w.owner, manager.user_id, reason="Thử cấp",
                                      exceptions=[{"permission": "customers.delete", "allowed": True}])
    w.session.rollback()
    # What an older version had stored counts for nothing.
    w.session.query(RolePermission).filter_by(permission="customers.delete").delete()
    w.session.add_all(RolePermission(organization_id=w.org_id, role=r, permission="customers.delete", allowed=True)
                      for r in BUILT_IN if r != "owner")
    w.session.add(UserPermission(organization_id=w.org_id, user_id=manager.user_id, permission="customers.delete", allowed=True,
                                 reason="cũ", created_by_user_id=w.owner.user_id))
    w.session.commit()
    permissions.clear_cache(w.session)
    assert not permissions.has(w.session, manager, "customers.delete")


def test_no_address_removes_customers_in_bulk(client, world):  # noqa: F811
    owner = auth(login(client, "owner@spa.test"))
    ids = [c.id for c in world.customers]
    assert client.request("DELETE", f"{API}/customers", headers=owner).status_code == 405
    for path in ("/customers/delete", f"/customers/{','.join(ids)}/delete", "/customers/*/delete"):
        assert client.post(f"{API}{path}", headers=owner, json={"reason": "Xóa hết", "ids": ids}).status_code in (404, 405, 422), path
    world.session.expire_all()
    assert all(world.session.get(Customer, i).deleted_at is None for i in ids)


def test_the_scripts_people_run_have_no_wipe_command():
    for name in ("deploy/noi-bo/noi-bo.ps1", "deploy/lan/lan.ps1", "deploy/demo/demo.ps1"):
        text = (ROOT / name).read_text("utf-8-sig")
        assert "'reset'" not in text and "made-on" not in text, name
        assert not re.search(r"down\b[^\n]*(-v\b|--volumes)|volume (rm|prune)|DROP |Remove-Item", text), name
