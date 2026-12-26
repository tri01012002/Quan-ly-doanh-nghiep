"""Per-trade charts on service records: tooth chart, pain scale, skin; checked, encrypted, summed up per customer."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text

from spa.config import get_settings
from spa.errors import Forbidden, InvalidRequest, NotFound
from spa.services import charts, crm


@pytest.fixture(autouse=True)
def _drive_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "DRIVE_DIR", str(tmp_path / "drive"))


def _consented(world, customer):
    crm.update_lead(world.session, world.owner, customer.id, health_consent=True)
    return customer


def test_tooth_chart_keeps_the_latest_state_of_each_tooth(world, clock, engine):
    s, owner = world.session, world.owner
    customer = _consented(world, world.customers[0])
    first = crm.create_record(s, owner, customer.id, title="Khám tổng quát", category="dental",
                              record_day=date(2026, 3, 1),
                              chart={"teeth": {"16": {"state": "caries", "surfaces": "od"},
                                               36: {"state": "missing"}, "21": {"state": "watch", "note": "Ê buốt"}}})
    # Stored cleaned: surfaces in M-O-D-B-L order and upper case, teeth in FDI order.
    assert first["chart"]["teeth"]["16"] == {"state": "caries", "surfaces": "OD"}
    assert list(first["chart"]["teeth"]) == ["16", "21", "36"]
    with engine.connect() as conn:
        raw = conn.execute(text("SELECT chart FROM service_records")).scalar()
    assert raw.startswith("enc1:") and "caries" not in raw

    crm.create_record(s, owner, customer.id, title="Trám răng 16", category="dental", record_day=date(2026, 3, 8),
                      chart={"teeth": {"16": {"state": "filled", "surfaces": "OD"}}})
    teeth = crm.customer_charts(s, owner, customer.id)["teeth"]
    assert teeth["16"]["state"] == "filled" and teeth["16"]["visits"] == 2
    assert teeth["16"]["day"] == date(2026, 3, 8)
    assert teeth["36"]["state"] == "missing" and teeth["21"]["note"] == "Ê buốt"

    for bad in ({"teeth": {"19": {"state": "caries"}}},            # no such tooth
                {"teeth": {"16": {"state": "broken"}}},            # unknown state
                {"teeth": {"16": {"state": "caries", "surfaces": "X"}}},
                {"teeth": {}},
                {"pain_before": 5}):                               # another trade's chart
        with pytest.raises(InvalidRequest) as err:
            crm.create_record(s, owner, customer.id, title="Sai", category="dental", chart=bad)
        assert err.value.code == "record_chart"
    with pytest.raises(InvalidRequest):
        crm.create_record(s, owner, customer.id, title="Khác", category="other", chart={"teeth": {"11": {"state": "sound"}}})
    # Milk teeth are accepted.
    kid = crm.create_record(s, owner, customer.id, title="Răng sữa", category="dental",
                            chart={"teeth": {"75": {"state": "extract"}}})
    assert kid["chart"]["teeth"]["75"]["state"] == "extract"


def test_pain_scale_and_skin_trends(world, clock):
    s, owner = world.session, world.owner
    customer = _consented(world, world.customers[1])
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    for day, before, after in ((1, 7, 4), (8, 5, 2), (15, 3, 1)):
        crm.create_record(s, owner, customer.id, title=f"Trị liệu cổ vai {day}", category="therapy",
                          record_day=date(2026, 4, day),
                          chart={"pain_before": before, "pain_after": after, "areas": ["shoulders", "neck", "neck"],
                                 "pressure": "medium"})
    out = crm.customer_charts(s, owner, customer.id)
    assert [v["pain_before"] for v in out["therapy"]] == [7, 5, 3]          # oldest first, for a trend line
    assert out["therapy"][0]["areas"] == ["neck", "shoulders"]               # fixed order, no duplicates
    assert out["therapy_areas"] == {"neck": 3, "shoulders": 3}
    for bad in ({"pain_before": 11}, {"pain_before": True}, {"areas": ["tail"]}, {"pressure": "max"}, {"areas": []}):
        with pytest.raises(InvalidRequest):
            crm.create_record(s, owner, customer.id, title="Sai", category="therapy", chart=bad)

    record = crm.create_record(s, owner, customer.id, title="Soi da", category="aesthetic", record_day=date(2026, 4, 2),
                               chart={"skin_type": "oily", "fitzpatrick": 3, "concerns": {"acne": 4, "pores": 3}})
    crm.add_record_file(s, owner, record["id"], name="truoc.jpg", data=b"\xff\xd8\xff before")
    crm.add_record_file(s, owner, record["id"], name="phieu.pdf", data=b"%PDF-1.4")
    later = crm.create_record(s, owner, customer.id, title="Soi da lần 2", category="aesthetic",
                              record_day=date(2026, 5, 2), chart={"concerns": {"acne": 2}})
    crm.add_record_file(s, owner, later["id"], name="sau.png", data=b"\x89PNG after")
    out = crm.customer_charts(s, owner, customer.id)
    assert [v["concerns"]["acne"] for v in out["aesthetic"]] == [4, 2]
    assert [p["name"] for p in out["photos"]] == ["truoc.jpg", "sau.png"]   # photos only, for before / after
    with pytest.raises(InvalidRequest):
        crm.create_record(s, owner, customer.id, title="Sai", category="aesthetic", chart={"concerns": {"acne": 6}})

    # The author can fix the chart within the edit window; clearing it is allowed.
    fixed = crm.update_record(s, owner, later["id"], chart={"concerns": {"acne": 3}})
    assert fixed["chart"] == {"concerns": {"acne": 3}}
    assert crm.update_record(s, owner, later["id"], chart=None)["chart"] is None

    # Same readers as the records: a technician who never served this customer, or a receptionist, cannot see them.
    front = world.ctx_for("receptionist", world.employees["Lan"])
    for ctx in (hoa, front):
        with pytest.raises(NotFound):
            crm.customer_charts(s, ctx, customer.id)
    crm.update_lead(s, owner, customer.id, assigned_user_id=front.user_id)
    with pytest.raises(Forbidden):  # not even of their own customer
        crm.customer_charts(s, front, customer.id)


def test_options_match_the_validators():
    opts = charts.options()
    assert len(opts["teeth"]["adult"]) == 32 and len(opts["teeth"]["milk"]) == 20
    assert set(opts["tooth_states"]) == set(charts.TOOTH_STATES)
    assert opts["surfaces"] == ["M", "O", "D", "B", "L"]
