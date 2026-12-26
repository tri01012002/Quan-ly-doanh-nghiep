from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import update

from spa import db, ratelimit, timeutil
from spa.db import Base, make_engine
from spa.models import Employee, Membership
from spa.services import catalog, customers, employees, setup, shifts, webchat
from spa.tenancy import resolve_context

VN = ZoneInfo("Asia/Ho_Chi_Minh")
# Monday 14 Dec 2026, 07:00 in Vietnam.
START = datetime(2026, 12, 14, 7, 0, tzinfo=VN)


def vn(hour: int, minute: int = 0, day: int = 14) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=VN)


class Clock:
    def __init__(self, value: datetime) -> None:
        self.value = value.astimezone(UTC)

    def __call__(self) -> datetime:
        return self.value

    def set(self, value: datetime) -> None:
        self.value = value.astimezone(UTC)

    def advance(self, **kwargs) -> None:
        self.value += timedelta(**kwargs)


@pytest.fixture(autouse=True)
def _fresh_webchat_limits():
    webchat.reset_start_limits()
    ratelimit.invoice_lookup.reset()
    ratelimit.feedback_lookup.reset()
    ratelimit.landing_lookup.reset()
    ratelimit.landing_forms.reset()
    yield


@pytest.fixture
def clock():
    value = Clock(START)
    timeutil.set_clock(value)
    yield value
    timeutil.set_clock(None)


@pytest.fixture
def engine(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    db.configure_engine(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    with db.SessionLocal() as session:
        yield session


@dataclass
class World:
    session: object
    org_id: str
    branch_id: str
    owner: object
    facial: object = None  # 60 min + 15 min buffer, needs a room
    laser: object = None  # 30 min, needs a room and the laser machine
    rooms: list = field(default_factory=list)
    employees: dict = field(default_factory=dict)
    customers: list = field(default_factory=list)
    _seq: int = 0

    def key(self) -> str:
        self._seq += 1
        return f"test-key-{self._seq:04d}"

    def ctx_for(self, role: str, employee: Employee | None = None):
        """Create a staff account with ``role`` (linked to ``employee``) and return its context."""
        self._seq += 1
        user = setup.create_staff_account(
            self.session, self.owner, email=f"user{self._seq}@spa.test", full_name=f"User {self._seq}",
            password="Spa-test-pass-26", role=role, branch_id=self.branch_id, employee_id=employee.id if employee else None,
        )
        # Older accounts of every role may still be open to the whole spa; new ones only accountants.
        self.session.execute(update(Membership).where(Membership.user_id == user.id).values(org_scope="all", branch_id=None))
        self.session.commit()
        return resolve_context(self.session, user.id, None)


@pytest.fixture
def world(session, clock) -> World:
    ids = setup.bootstrap(
        session, organization_name="Spa Test", branch_name="Chi nhánh 1", timezone="Asia/Ho_Chi_Minh",
        owner_email="owner@spa.test", owner_name="Chủ spa", owner_password="Spa-test-pass-26",
    )
    owner = resolve_context(session, ids["user_id"], None)
    # An existing spa: front desk and managers keep taking payments, as migration 0031 keeps for real spas.
    # Tests of the Excel defaults (tests/test_accounting_roles.py) take these overrides away.
    from spa.services import permissions

    permissions.grant_legacy(session, ids["organization_id"])
    w = World(session=session, org_id=ids["organization_id"], branch_id=ids["branch_id"], owner=owner)
    w.facial = catalog.create_service(session, owner, code="FACIAL", name="Chăm sóc da", category="spa",
                                      duration_minutes=60, buffer_minutes=15, price_vnd=500_000, resource_types=["room"])
    w.laser = catalog.create_service(session, owner, code="LASER", name="Triệt lông laser", category="aesthetic",
                                     duration_minutes=30, buffer_minutes=0, price_vnd=1_200_000,
                                     resource_types=["room", "laser_machine"])
    w.rooms = [catalog.create_resource(session, owner, branch_id=w.branch_id, name=f"Phòng {i}", resource_type="room")
               for i in (1, 2, 3)]
    catalog.create_resource(session, owner, branch_id=w.branch_id, name="Máy laser", resource_type="laser_machine")
    for code, name, department in [("KTV01", "Hoa", "technician"), ("KTV02", "Mai", "technician"),
                                   ("TS01", "Tuấn", "telesale"), ("LT01", "Lan", "reception")]:
        w.employees[name] = employees.create_employee(session, owner, branch_id=w.branch_id, code=code,
                                                      full_name=name, department=department)
    for name in ("Hoa", "Mai"):
        employees.set_skills(session, owner, w.employees[name].id, [(w.facial.id, 2), (w.laser.id, 1)])
    shifts.create_shifts(session, owner, [
        {"employee_id": w.employees[name].id, "start_at": vn(9), "end_at": vn(17)}
        for name in ("Hoa", "Mai", "Tuấn", "Lan")
    ])
    w.customers = [
        customers.create_customer(session, owner, full_name=f"Khách {i}", phone=f"09000000{i:02d}", source="facebook")
        for i in range(1, 6)
    ]
    return w
