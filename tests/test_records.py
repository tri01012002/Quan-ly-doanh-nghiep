"""Acceptance 2.6: service records per business model (TC-002-08), attached files and their access
(TC-002-27), follow-up visits and their reminders (TC-002-28)."""

from __future__ import annotations

from datetime import date

import pytest

from spa.config import settings
from spa.models import CareTask, Customer, OutboundMessage, User
from spa.services import channels, records
from tests.conftest import vn
from tests.test_crm_classification import API, client, login, new_customer, spa  # noqa: F401  (fixtures)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n%test\n"


@pytest.fixture(autouse=True)
def files_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RECORD_FILES_DIR", str(tmp_path / "record_files"))
    return tmp_path / "record_files"


def _account(client, spa, email, name, role, branch_id=None):
    res = client.post(f"{API}/staff-accounts", headers=spa["owner"], json={
        "email": email, "full_name": name, "password": "Spa-test-pass-26", "role": role, "branch_id": branch_id})
    assert res.status_code == 201, res.text
    return login(client, email)


@pytest.fixture
def people(client, spa):
    # Who sees whose customers: tests/test_customer_scope.py.
    res = client.put(f"{API}/permissions", headers=spa["owner"], json=[
        {"permission": "records.dental", "role": "technician", "allowed": True}])
    assert res.status_code == 200, res.text
    return {"doctor": _account(client, spa, "bs@spa.test", "BS. Minh", "doctor", spa["b1"]), **spa}


def _both_treat(session, customer):
    """The doctor and the technician of the branch are both given this customer."""
    org = session.get(Customer, customer["id"]).organization_id
    for user in session.query(User).filter(User.email.in_(("bs@spa.test", "ktv@spa.test"))):
        session.add(CareTask(organization_id=org, customer_id=customer["id"], assigned_user_id=user.id, kind="call_back",
                             title="Cùng điều trị", due_at=vn(15), status="open"))
    session.commit()


def _record(client, headers, spa, customer, **body):
    res = client.post(f"{API}/records", headers=headers, json={
        "customer_id": customer["id"], "branch_id": spa["b1"], **body})
    assert res.status_code == 201, res.text
    return res.json()


def test_fields_follow_the_model_and_clinical_decisions_need_a_doctor(client, people, session):
    p = people
    customer = new_customer(client, p["reception"])
    _both_treat(session, customer)
    schema = client.get(f"{API}/records/schema", headers=p["reception"]).json()
    assert set(schema) == {"dental", "aesthetic", "therapy"}
    assert {f["key"] for f in schema["dental"]["fields"] if f["clinical"]} >= {"diagnosis", "indication"}
    assert "pain_score" in {f["key"] for f in schema["therapy"]["fields"]}

    record = _record(client, p["reception"], p, customer, model="dental", title="Đau răng hàm dưới",
                     fields={"chief_complaint": "Đau khi nhai", "teeth": "36"})
    assert record["code"].startswith("HS2026-") and record["status"] == "open"
    assert record["fields"] == {"chief_complaint": "Đau khi nhai", "teeth": "36"}
    url = f"{API}/records/{record['id']}"
    # Fields of another model, wrong values: refused.
    r = client.patch(url, headers=p["reception"], json={"fields": {"pain_score": 5}})
    assert r.json()["error"]["code"] == "unknown_record_field"
    r = client.post(f"{API}/records", headers=p["reception"], json={
        "customer_id": customer["id"], "branch_id": p["b1"], "model": "therapy", "title": "Đau vai",
        "fields": {"pain_score": 12}})
    assert r.json()["error"]["code"] == "invalid_record_field"
    # Diagnosis is a professional decision: not the front desk, not a technician, not the owner who is no doctor.
    for who in ("reception", "tech", "owner"):
        r = client.patch(url, headers=p[who], json={"fields": {"diagnosis": "Sâu răng"}})
        assert r.status_code == 403 and r.json()["error"]["code"] == "permission_denied", who
    r = client.patch(url, headers=p["doctor"], json={"fields": {"diagnosis": "Viêm tủy răng 36",
                                                                "indication": "Điều trị tủy", "xray_taken": True}})
    assert r.status_code == 200, r.text
    entries = r.json()["entries"]
    clinical = next(e for e in entries if e["kind"] == "clinical")
    assert (clinical["actor_name"], clinical["actor_role"]) == ("BS. Minh", "doctor")
    assert {c["field"] for c in clinical["changes"]} == {"diagnosis", "indication"}
    plain = next(e for e in entries if e["kind"] == "fields")
    assert plain["changes"] == [{"field": "xray_taken", "label": "Đã chụp phim", "before": None, "after": True}]

    # Visits move it into treatment; closing is the doctor's; a closed record does not change.
    r = client.post(f"{url}/entries", headers=p["tech"], json={"kind": "visit", "body": "Lấy tủy lần 1"})
    assert r.json()["status"] == "in_treatment"
    assert client.patch(url, headers=p["reception"], json={"status": "closed"}).status_code == 403
    assert client.patch(url, headers=p["doctor"], json={"status": "closed"}).json()["status"] == "closed"
    r = client.post(f"{url}/entries", headers=p["tech"], json={"kind": "note", "body": "thêm"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "record_closed"
    kinds = [e["kind"] for e in client.get(url, headers=p["reception"]).json()["entries"]]
    assert kinds[-1] == "created" and kinds[0] == "status" and "visit" in kinds


def test_hand_over_and_branch_scope(client, people, session):
    p = people
    customer = new_customer(client, p["reception"])
    employees = client.get(f"{API}/employees", headers=p["owner"])
    record = _record(client, p["reception"], p, customer, model="therapy", title="Đau cổ vai gáy")
    url = f"{API}/records/{record['id']}"
    emp = client.post(f"{API}/employees", headers=p["owner"], json={
        "branch_id": p["b1"], "code": "KTV09", "full_name": "Ngọc", "department": "technician"})
    assert emp.status_code == 201, emp.text
    r = client.patch(url, headers=p["reception"], json={"owner_employee_id": emp.json()["id"],
                                                        "transfer_note": "KTV Hoa nghỉ phép"})
    transfer = next(e for e in r.json()["entries"] if e["kind"] == "transfer")
    assert transfer["body"] == "Chuyển người phụ trách: chưa có → Ngọc. KTV Hoa nghỉ phép"
    assert r.json()["owner_name"] == "Ngọc"
    # Another branch's front desk does not see it, by id or in lists.
    assert client.get(url, headers=p["reception2"]).status_code == 404
    assert client.get(f"{API}/records", headers=p["reception2"]).json() == []
    assert client.get(f"{API}/records", headers=p["marketing"]).status_code == 403
    assert employees.status_code == 200


def test_files_are_only_served_to_who_may_see_them(client, people, files_dir, session):
    p = people
    customer = new_customer(client, p["reception"])
    _both_treat(session, customer)
    record = _record(client, p["reception"], p, customer, model="aesthetic", title="Trị nám")
    url = f"{API}/records/{record['id']}/files"
    up = client.post(f"{url}?filename=anh-truoc.png&category=photo_before", headers={**p["tech"], "Content-Type": "image/png"},
                     content=PNG)
    assert up.status_code == 201, up.text
    file_id = up.json()["id"]
    stored = list(files_dir.rglob("*"))
    assert any(f.is_file() and "anh-truoc" not in f.name for f in stored)  # random name on disk
    # Front desk may see the record but not its files (records.files), by API or direct URL.
    assert client.post(f"{url}?filename=x.png", headers={**p["reception"], "Content-Type": "image/png"},
                       content=PNG).status_code == 403
    file_url = f"{API}/records/files/{file_id}"
    assert client.get(file_url, headers=p["reception"]).status_code == 403
    assert client.get(file_url).status_code == 401  # no token, no file
    assert client.get(file_url, headers=p["doctor"]).content == PNG
    assert "files" in client.get(f"{API}/records/{record['id']}", headers=p["doctor"]).json()
    assert client.get(f"{API}/records/{record['id']}", headers=p["reception"]).json()["files"] == []
    other_branch = _account(client, p, "bs2@spa.test", "BS. Lan", "doctor", p["b2"])
    assert client.get(file_url, headers=other_branch).status_code == 404
    # Only images and PDFs, and the content must match the type.
    bad = client.post(f"{url}?filename=virus.png", headers={**p["tech"], "Content-Type": "image/png"}, content=b"MZ\x90\x00")
    assert bad.json()["error"]["code"] == "invalid_file_type"
    bad = client.post(f"{url}?filename=a.exe", headers={**p["tech"], "Content-Type": "application/octet-stream"}, content=b"MZ")
    assert bad.json()["error"]["code"] == "invalid_file_type"
    assert client.post(f"{url}?filename=cam-ket.pdf&category=consent", headers={**p["tech"], "Content-Type": "application/pdf"},
                       content=PDF).status_code == 201
    # Removing needs a reason; then the file is gone from every URL, the history keeps it.
    assert client.request("DELETE", file_url, headers=p["doctor"], json={}).status_code == 422
    assert client.request("DELETE", file_url, headers=p["doctor"], json={"reason": "Chụp nhầm khách"}).status_code == 204
    assert client.get(file_url, headers=p["doctor"]).status_code == 404
    history = [e["body"] for e in client.get(f"{API}/records/{record['id']}", headers=p["doctor"]).json()["entries"]]
    assert "Gỡ tệp anh-truoc.png: Chụp nhầm khách" in history and "Tải lên tệp anh-truoc.png" in history


ZNS_CONFIG = {"templates": {"follow_up": {"template_id": "777", "params": {
    "ten_khach": "customer_name", "ngay": "due_date", "ho_so": "record_title"}}}}


def test_follow_ups_due_list_and_reminders(world, clock):
    w = world
    clock.set(vn(9))  # Monday 14/12
    front = w.ctx_for("receptionist")
    w.customers[0].assigned_user_id = front.user_id
    w.session.commit()
    record = records.create_record(w.session, front, customer_id=w.customers[0].id, branch_id=w.branch_id,
                                   model="aesthetic", title="Laser trị nám")
    with pytest.raises(Exception) as err:
        records.add_follow_up(w.session, front, record.id, due_on=date(2026, 12, 1))
    assert err.value.code == "follow_up_in_past"
    first = records.add_follow_up(w.session, front, record.id, due_on=date(2026, 12, 16), note="Kiểm tra da sau 2 ngày")
    later = records.add_follow_up(w.session, front, record.id, due_on=date(2026, 12, 30))
    assert w.session.get(type(record), record.id).status == "follow_up"
    due = records.due_follow_ups(w.session, front, w.branch_id, days=7)
    assert [(d["id"], d["days_left"]) for d in due] == [(first.id, 2)]

    # No ZNS set up: nothing to send. With the template: the day before, once.
    assert records.enqueue_follow_up_reminders(w.session)["queued"] == 0
    channels.create_account(w.session, w.owner, branch_id=w.branch_id, channel="zns", display_name="ZNS",
                            external_id="OA-ZNS", access_token="zns-token", config=ZNS_CONFIG)
    assert records.enqueue_follow_up_reminders(w.session) == {"queued": 0, "skipped": 0}  # 2 days ahead
    clock.set(vn(9, day=15))
    assert records.enqueue_follow_up_reminders(w.session)["queued"] == 1
    assert records.enqueue_follow_up_reminders(w.session)["queued"] == 0
    message = w.session.query(OutboundMessage).filter_by(kind="follow_up").one()
    assert '"ngay": "16/12/2026"' in message.payload_json and "Laser trị nám" in message.payload_json
    assert w.session.get(type(first), first.id).status == "reminded"

    # Moved to another day: reminded again then. Paused: not reminded.
    records.update_follow_up(w.session, front, first.id, due_on=date(2026, 12, 18))
    clock.set(vn(9, day=17))
    assert records.enqueue_follow_up_reminders(w.session)["queued"] == 1
    records.update_follow_up(w.session, front, later.id, status="paused")
    clock.set(vn(9, day=29))
    assert records.enqueue_follow_up_reminders(w.session)["queued"] == 0
    records.update_follow_up(w.session, front, first.id, status="done")
    with pytest.raises(Exception) as err:
        records.update_follow_up(w.session, front, first.id, status="scheduled")
    assert err.value.code == "follow_up_closed"
    # Nobody without records.edit changes them.
    with pytest.raises(Exception) as err:
        records.update_follow_up(w.session, w.ctx_for("marketing"), later.id, status="scheduled")
    assert err.value.code == "permission_denied"
    history = [e["body"] for e in records.get_record(w.session, front, record.id)["entries"]]
    assert "Tái khám 18/12/2026: Đã nhắc → Khách đã đến" in history[0]
