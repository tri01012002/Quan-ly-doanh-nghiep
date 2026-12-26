"""Acceptance 2.1 (TC-002-01): three business models (dental, aesthetic, massage) in one system, set up per branch
and per person, record fields configured per model, administered in one place."""

from __future__ import annotations

from datetime import date

import pytest

from spa.errors import DomainError
from spa.models import Booking
from spa.services import bookings, business_models, catalog, employees, records, setup, shifts
from tests.conftest import vn
from tests.test_crm_classification import API, client, spa  # noqa: F401  (fixtures)


def _code(fn):
    with pytest.raises(DomainError) as err:
        fn()
    return err.value.code


@pytest.fixture
def two(world):
    """Chi nhánh 1 runs everything; APEC only dentistry, with a dental chair and a dentist."""
    w = world
    w.dental = catalog.create_service(w.session, w.owner, code="SCALE", name="Lấy cao răng", category="dental",
                                      duration_minutes=30, price_vnd=300_000, resource_types=["dental_chair"])
    apec = setup.create_branch(w.session, w.owner, name="APEC", timezone="Asia/Ho_Chi_Minh",
                               address="APEC Mandala, Đà Nẵng", phone="0236000000", business_models=["dental"])
    for branch_id in (w.branch_id, apec.id):
        catalog.create_resource(w.session, w.owner, branch_id=branch_id, name="Ghế nha 1", resource_type="dental_chair")
        catalog.create_resource(w.session, w.owner, branch_id=branch_id, name="Phòng", resource_type="room")
    w.apec = apec
    w.dentist = employees.create_employee(w.session, w.owner, branch_id=apec.id, code="BS02", full_name="BS. An",
                                          department="doctor")
    employees.set_skills(w.session, w.owner, w.dentist.id, [(w.dental.id, 3)])
    shifts.create_shifts(w.session, w.owner, [{"employee_id": w.dentist.id, "start_at": vn(9), "end_at": vn(17)}])
    return w


def test_each_branch_sells_only_its_models(two, clock):
    w = two
    clock.set(vn(8))
    assert business_models.branch_models(w.apec) == ["dental"]
    # APEC: no massage, no laser: not listed, not searchable for slots, not bookable (also not by the AI).
    offered = business_models.services_for_branch(catalog.list_services(w.session, w.owner), w.apec)
    assert [s.code for s in offered] == ["SCALE"]
    assert _code(lambda: bookings.find_slots(w.session, w.owner, branch_id=w.apec.id, service_id=w.facial.id,
                                             day=date(2026, 12, 14))) == "service_not_offered_at_branch"
    assert _code(lambda: bookings.create_booking(
        w.session, w.owner, branch_id=w.apec.id, customer_id=w.customers[0].id, service_id=w.laser.id,
        start_at=vn(10), idempotency_key=w.key())) == "service_not_offered_at_branch"
    booking, _ = bookings.create_booking(w.session, w.owner, branch_id=w.apec.id, customer_id=w.customers[0].id,
                                         service_id=w.dental.id, start_at=vn(10), idempotency_key=w.key())
    assert booking.employee_id == w.dentist.id
    # Records of other models cannot be opened at APEC; the one customer keeps records in both branches.
    assert _code(lambda: records.create_record(w.session, w.owner, customer_id=w.customers[0].id,
                                               branch_id=w.apec.id, model="therapy", title="Massage")) == "model_not_at_branch"
    records.create_record(w.session, w.owner, customer_id=w.customers[0].id, branch_id=w.apec.id, model="dental",
                          title="Lấy cao răng")
    records.create_record(w.session, w.owner, customer_id=w.customers[0].id, branch_id=w.branch_id, model="therapy",
                          title="Massage cổ vai gáy")
    # A dentist at APEC cannot be given massage.
    assert _code(lambda: employees.set_skills(w.session, w.owner, w.dentist.id, [(w.facial.id, 1)])) == "skill_outside_model"
    # Switching a model off: refused while booked ahead, then allowed; only the owner.
    assert _code(lambda: business_models.set_branch_models(w.session, w.owner, w.apec, ["aesthetic"])) == "business_model_in_use"
    manager = w.ctx_for("manager")
    assert _code(lambda: setup.update_branch(w.session, manager, w.branch_id, business_models=["dental"])) == "settings_owner_only"
    assert _code(lambda: setup.update_branch(w.session, w.owner, w.apec.id, business_models=[])) == "business_models_required"
    w.session.get(Booking, booking.id).status = "cancelled"
    w.session.commit()
    setup.update_branch(w.session, w.owner, w.apec.id, business_models=["dental", "aesthetic"])
    assert w.session.get(type(w.apec), w.apec.id).business_models == "dental,aesthetic"


def test_people_see_only_their_models(two):
    w = two
    nurse = employees.create_employee(w.session, w.owner, branch_id=w.branch_id, code="BS03", full_name="BS. Thu",
                                      department="doctor", business_models=["dental"])
    assert _code(lambda: employees.update_employee(w.session, w.owner, w.dentist.id,
                                                   business_models=["therapy"])) == "model_not_at_branch"
    doctor = w.ctx_for("doctor", nurse)
    dental = records.create_record(w.session, w.owner, customer_id=w.customers[1].id, branch_id=w.branch_id,
                                   model="dental", title="Trám răng")
    massage = records.create_record(w.session, w.owner, customer_id=w.customers[1].id, branch_id=w.branch_id,
                                    model="therapy", title="Massage")
    assert records.list_records(w.session, doctor) == []  # not their customer yet
    w.customers[1].assigned_user_id = doctor.user_id
    w.session.commit()
    assert [r["id"] for r in records.list_records(w.session, doctor)] == [dental.id]
    assert _code(lambda: records.get_record(w.session, doctor, massage.id)) == "record_not_found"
    assert _code(lambda: records.create_record(w.session, doctor, customer_id=w.customers[1].id, branch_id=w.branch_id,
                                               model="aesthetic", title="Laser")) == "model_not_yours"
    # A manager (no list of their own) sees every model of the branch.
    front = w.ctx_for("manager")
    assert {r["id"] for r in records.list_records(w.session, front)} == {dental.id, massage.id}
    # Moving the doctor to APEC keeps only what APEC runs.
    employees.update_employee(w.session, w.owner, nurse.id, branch_id=w.apec.id)
    assert w.session.get(type(nurse), nurse.id).business_models == "dental"


def test_fields_configured_per_model(two):
    w = two
    doctor = w.ctx_for("doctor", w.dentist)
    assert _code(lambda: business_models.save_fields(w.session, w.ctx_for("manager"), "dental", [])) == "settings_owner_only"
    built = business_models.fields(w.session, w.org_id, "dental")
    items = [{"key": f["key"], "label": f["label"], "required": f["key"] == "chief_complaint",
              "hidden": f["key"] == "anesthesia", "clinical": f["clinical"]} for f in built]
    items[0]["label"] = "Lý do khám"
    items.insert(1, {"label": "Bảo hiểm nha khoa", "type": "select", "options": ["Không", "Bảo Việt", "PVI"]})
    items.append({"label": "Số lần chụp phim", "type": "number", "min": 0, "max": 5, "clinical": True})
    saved = business_models.save_fields(w.session, w.owner, "dental", items)
    keys = [f["key"] for f in saved]
    assert keys[:2] == ["chief_complaint", "c_bao_hiem_nha_khoa"] and "c_so_lan_chup_phim" in keys
    assert saved[0]["label"] == "Lý do khám" and saved[0]["required"]
    # Other models are untouched.
    assert business_models.fields(w.session, w.org_id, "therapy") == business_models._built_in("therapy")

    rec = records.create_record(w.session, w.owner, customer_id=w.customers[2].id, branch_id=w.apec.id,
                                model="dental", title="Khám tổng quát", owner_employee_id=w.dentist.id,
                                fields={"chief_complaint": "Ê buốt", "c_bao_hiem_nha_khoa": "PVI"})
    assert _code(lambda: records.update_record(w.session, w.owner, rec.id, fields={"c_bao_hiem_nha_khoa": "AIA"})) \
        == "invalid_record_field"
    assert _code(lambda: records.update_record(w.session, doctor, rec.id, fields={"c_so_lan_chup_phim": 9})) \
        == "invalid_record_field"
    assert _code(lambda: records.update_record(w.session, w.owner, rec.id, fields={"c_so_lan_chup_phim": 1})) \
        == "permission_denied"  # a clinical field of the spa's own: still the doctor's
    records.update_record(w.session, doctor, rec.id, fields={"c_so_lan_chup_phim": 1})
    assert _code(lambda: records.update_record(w.session, w.owner, rec.id, fields={"chief_complaint": ""})) \
        == "record_field_required"
    detail = records.get_record(w.session, doctor, rec.id)
    assert detail["fields"]["c_bao_hiem_nha_khoa"] == "PVI"
    assert any(c["label"] == "Số lần chụp phim" for e in detail["entries"] if e["changes"] for c in e["changes"])

    # A required field must be filled before the record is closed.
    items2 = [dict(f, required=f["key"] in ("chief_complaint", "diagnosis")) for f in saved]
    business_models.save_fields(w.session, w.owner, "dental", items2)
    with pytest.raises(DomainError) as err:
        records.update_record(w.session, doctor, rec.id, status="closed")
    assert err.value.code == "record_fields_missing" and err.value.details["fields"] == ["Chẩn đoán"]
    records.update_record(w.session, doctor, rec.id, fields={"diagnosis": "Mòn cổ răng"})
    records.update_record(w.session, doctor, rec.id, status="closed")

    # Dropping one of the spa's own fields hides it (values stay); reset brings back the built-ins.
    kept = [f for f in business_models.fields(w.session, w.org_id, "dental") if f["key"] != "c_bao_hiem_nha_khoa"]
    after = business_models.save_fields(w.session, w.owner, "dental", kept)
    assert next(f for f in after if f["key"] == "c_bao_hiem_nha_khoa")["hidden"] is True
    assert business_models.reset_fields(w.session, w.owner, "dental") == business_models._built_in("dental")


def test_central_overview_and_api(client, spa):  # noqa: F811
    s = spa
    owner = s["owner"]
    me = client.get(f"{API}/branches", headers=owner).json()
    assert all(b["business_models"] == "dental,aesthetic,therapy" for b in me)
    r = client.patch(f"{API}/branches/{s['b2']}", headers=owner, json={"business_models": ["dental"]})
    assert r.status_code == 200, r.text
    assert r.json()["business_models"] == "dental"
    view = client.get(f"{API}/business-models", headers=owner).json()
    by_model = {m["model"]: m for m in view["models"]}
    assert set(by_model) == {"dental", "aesthetic", "therapy"}
    assert len(by_model["dental"]["branches"]) == 2 and len(by_model["therapy"]["branches"]) == 1
    assert by_model["therapy"]["label"] == "Massage / Vật lý trị liệu"
    assert client.get(f"{API}/business-models", headers=s["reception"]).status_code == 403
    services = client.get(f"{API}/services", headers=owner, params={"branch_id": s["b2"]}).json()
    assert all(x["category"] == "dental" for x in services)
    schema = client.get(f"{API}/records/schema", headers=s["reception"]).json()
    assert schema["therapy"]["label"] == "Massage / Vật lý trị liệu"
    fields = client.get(f"{API}/business-models/dental/fields", headers=owner).json()
    fields.append({"label": "Mã bảo hiểm", "type": "line"})
    r = client.put(f"{API}/business-models/dental/fields", headers=owner, json={"fields": fields})
    assert r.status_code == 200 and r.json()[-1]["key"] == "c_ma_bao_hiem"
    assert client.put(f"{API}/business-models/dental/fields", headers=s["manager"],
                      json={"fields": fields}).status_code == 403
