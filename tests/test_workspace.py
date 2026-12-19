"""Internal workspace: staff chat (who reads what) and documents (access lists, personal space, trash, file safety)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from spa.config import get_settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.main import create_app
from spa.services import workspace


@pytest.fixture(autouse=True)
def _drive_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "DRIVE_DIR", str(tmp_path / "drive"))


def _people(world):
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    mai = world.ctx_for("technician", world.employees["Mai"])
    acc = world.ctx_for("accountant")
    mgr = world.ctx_for("manager")
    return hoa, mai, acc, mgr


def test_direct_and_group_chat(world):
    s, owner = world.session, world.owner
    hoa, mai, acc, mgr = _people(world)

    room = workspace.open_direct(s, hoa, mai.user_id)
    assert workspace.open_direct(s, mai, hoa.user_id)["id"] == room["id"]      # one room per pair
    workspace.send(s, hoa, room["id"], body="Chị ơi 3h em đổi ca được không?")
    assert workspace.unread_total(s, mai) == 1
    assert workspace.list_rooms(s, mai)[0]["unread"] == 1
    page = workspace.messages(s, mai, room["id"])
    assert page["messages"][0]["body"].startswith("Chị ơi")
    assert workspace.unread_total(s, mai) == 0
    assert workspace.messages(s, hoa, room["id"])["other_read_at"] is not None

    # The owner is not a member: the chat does not exist for them.
    with pytest.raises(NotFound):
        workspace.messages(s, owner, room["id"])
    with pytest.raises(InvalidRequest):
        workspace.open_direct(s, hoa, hoa.user_id)

    group = workspace.create_group(s, mgr, name="Ca sáng", user_ids=[hoa.user_id, mai.user_id])
    assert group["my_role"] == "admin" and len(group["members"]) == 3
    with pytest.raises(Forbidden):
        workspace.update_group(s, hoa, group["id"], name="Đổi tên")
    workspace.update_group(s, mgr, group["id"], add_user_ids=[acc.user_id], remove_user_ids=[mai.user_id])
    with pytest.raises(NotFound):
        workspace.messages(s, mai, group["id"])
    assert {m["user_id"] for m in workspace.get_room(s, acc, group["id"])["members"]} == \
        {mgr.user_id, hoa.user_id, acc.user_id}
    texts = [m["body"] for m in workspace.messages(s, acc, group["id"])["messages"]]
    assert texts[0].endswith("đã tạo nhóm “Ca sáng”") and "đã thêm" in texts[1]

    msg = workspace.send(s, hoa, group["id"], body="Em tới rồi")
    with pytest.raises(Forbidden):
        workspace.delete_message(s, acc, msg["id"])
    workspace.delete_message(s, hoa, msg["id"])
    last = workspace.messages(s, acc, group["id"])["messages"][-1]
    assert last["deleted"] and last["body"] is None

    # The last admin leaving hands the group to someone.
    workspace.leave_group(s, mgr, group["id"])
    assert any(m["role"] == "admin" for m in workspace.get_room(s, hoa, group["id"])["members"])
    with pytest.raises(InvalidRequest):
        workspace.leave_group(s, hoa, room["id"])


def test_chat_files_only_for_members(world):
    s = world.session
    hoa, mai, acc, _ = _people(world)
    room = workspace.open_direct(s, hoa, mai.user_id)
    msg = workspace.send_file(s, hoa, room["id"], name="phac-do.pdf", data=b"%PDF-1.4 test")
    assert msg["file"]["content_type"] == "application/pdf"
    path, f = workspace.download(s, mai, msg["file"]["id"])
    assert path.read_bytes() == b"%PDF-1.4 test"
    with pytest.raises(NotFound):
        workspace.download(s, acc, msg["file"]["id"])
    with pytest.raises(NotFound):
        workspace.download(s, world.owner, msg["file"]["id"])
    # A chat file is not in anyone's documents and cannot be renamed there.
    with pytest.raises(Forbidden):
        workspace.delete_file(s, hoa, msg["file"]["id"])


def test_shared_folders_follow_the_access_list(world):
    s, owner = world.session, world.owner
    hoa, mai, acc, mgr = _people(world)

    with pytest.raises(Forbidden):
        workspace.create_folder(s, hoa, space="shared", name="Của Hoa")
    procedures = workspace.create_folder(s, owner, space="shared", name="Quy trình")
    workspace.set_access(s, owner, procedures["id"], [{"kind": "everyone", "level": "view"},
                                                      {"kind": "role", "value": "manager", "level": "edit"}])
    books = workspace.create_folder(s, acc, space="shared", name="Kế toán")      # its maker manages it

    assert [f["name"] for f in workspace.browse(s, hoa, space="shared")["folders"]] == ["Quy trình"]
    assert {f["name"] for f in workspace.browse(s, owner, space="shared")["folders"]} == {"Quy trình", "Kế toán"}
    assert {f["name"]: f["level"] for f in workspace.browse(s, acc, space="shared")["folders"]} == \
        {"Quy trình": "view", "Kế toán": "edit"}
    with pytest.raises(NotFound):
        workspace.browse(s, mgr, space="shared", folder_id=books["id"])

    sub = workspace.create_folder(s, mgr, space="shared", name="Massage", parent_id=procedures["id"])
    f = workspace.upload(s, mgr, space="shared", folder_id=sub["id"], name="Quy trình massage.docx", data=b"doc")
    view = workspace.browse(s, hoa, space="shared", folder_id=sub["id"])
    assert view["level"] == "view" and [x["name"] for x in view["files"]] == ["Quy trình massage.docx"]
    assert [c["name"] for c in view["path"]] == ["Quy trình", "Massage"]
    workspace.download(s, hoa, f["id"])
    with pytest.raises(Forbidden):
        workspace.upload(s, hoa, space="shared", folder_id=sub["id"], name="x.txt", data=b"x")
    with pytest.raises(Forbidden):
        workspace.delete_file(s, hoa, f["id"])
    with pytest.raises(Forbidden):
        workspace.set_access(s, mgr, procedures["id"], [])
    assert [r["name"] for r in workspace.search(s, hoa, "massage")] == ["Quy trình massage.docx"]
    assert workspace.search(s, mgr, "hoa-don") == []          # not in a folder the manager can open

    # One person given edit on the accounting folder.
    workspace.set_access(s, acc, books["id"], [{"kind": "user", "value": hoa.user_id, "level": "edit"}])
    workspace.upload(s, hoa, space="shared", folder_id=books["id"], name="hoa-don.xlsx", data=b"x")
    entry = workspace.get_access(s, acc, books["id"])["entries"][0]
    assert entry["value"] == hoa.user_id and entry["label"].startswith("User ") and entry["level"] == "edit"
    assert [r["name"] for r in workspace.search(s, hoa, "hoa-don")] == ["hoa-don.xlsx"]
    assert workspace.search(s, mgr, "hoa-don") == []
    with pytest.raises(Conflict):
        workspace.delete_folder(s, acc, books["id"])


def test_personal_space_trash_and_file_safety(world):
    s, owner = world.session, world.owner
    hoa, mai, _, _ = _people(world)
    folder = workspace.create_folder(s, hoa, space="mine", name="Chứng chỉ")
    f = workspace.upload(s, hoa, space="mine", folder_id=folder["id"], name="chung-chi.jpg", data=b"\xff\xd8jpg")
    assert f["content_type"] == "image/jpeg" and f["previewable"]
    assert workspace.browse(s, mai, space="mine")["folders"] == []
    for other in (mai, owner):
        with pytest.raises(NotFound):
            workspace.download(s, other, f["id"])

    with pytest.raises(InvalidRequest) as blocked:
        workspace.upload(s, hoa, space="mine", name="virus.exe", data=b"MZ")
    assert blocked.value.code == "file_type_blocked"
    with pytest.raises(InvalidRequest):
        workspace.upload(s, hoa, space="mine", name="trang.html", data=b"<script>")
    with pytest.raises(InvalidRequest):
        workspace.upload(s, hoa, space="mine", name="rong.txt", data=b"")
    # Names cannot climb out of the folder; the stored path is the file id.
    odd = workspace.upload(s, hoa, space="mine", name="../../a.txt", data=b"a")
    assert odd["name"] == "a.txt"

    workspace.delete_file(s, hoa, f["id"])
    workspace.delete_folder(s, hoa, folder["id"])
    assert workspace.browse(s, hoa, space="mine")["folders"] == []
    assert [t["name"] for t in workspace.trash(s, hoa)] == ["chung-chi.jpg"]
    workspace.restore_file(s, hoa, f["id"])                      # brings its folder back too
    assert [x["name"] for x in workspace.browse(s, hoa, space="mine")["folders"]] == ["Chứng chỉ"]

    workspace.delete_file(s, hoa, f["id"])
    world_clock = workspace.timeutil.now
    workspace.timeutil.now = lambda: world_clock() + timedelta(days=31)
    try:
        assert workspace.purge(s) == 1
    finally:
        workspace.timeutil.now = world_clock
    with pytest.raises(NotFound):
        workspace.restore_file(s, hoa, f["id"])


def test_size_limits(world, monkeypatch):
    s = world.session
    hoa = world.ctx_for("technician", world.employees["Hoa"])
    monkeypatch.setattr(get_settings(), "DRIVE_MAX_FILE_MB", 1)
    with pytest.raises(InvalidRequest) as big:
        workspace.upload(s, hoa, space="mine", name="lon.pdf", data=b"x" * (1024 * 1024 + 1))
    assert big.value.code == "file_too_large"
    monkeypatch.setattr(get_settings(), "DRIVE_QUOTA_MB", 0)
    with pytest.raises(Conflict):
        workspace.upload(s, hoa, space="mine", name="nho.pdf", data=b"x")


def test_routes_exist():
    paths = create_app().openapi()["paths"]
    for path in ("/api/v1/chat/rooms", "/api/v1/chat/unread", "/api/v1/chat/people", "/api/v1/chat/groups",
                 "/api/v1/chat/direct/{user_id}", "/api/v1/chat/rooms/{room_id}/messages",
                 "/api/v1/chat/rooms/{room_id}/files", "/api/v1/drive", "/api/v1/drive/files",
                 "/api/v1/drive/files/{file_id}/content", "/api/v1/drive/folders/{folder_id}/access",
                 "/api/v1/drive/trash", "/api/v1/drive/search"):
        assert path in paths, path
