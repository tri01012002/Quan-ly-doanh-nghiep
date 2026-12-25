"""Encrypted backups: nothing readable without the key, a restore check that catches damage, pruning."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from spa import backup


@pytest.fixture
def db_url(world, engine):
    return str(engine.url)


def test_backup_is_encrypted_and_restores(db_url, tmp_path):
    key = backup.new_key()
    out = tmp_path / "backups"
    manifest = backup.make_backup(url=db_url, out_dir=out, key=key, copy_dir=tmp_path / "copy", keep_days=30)
    data = (out / manifest["file"]).read_bytes()
    assert b"SQLite format" not in data and "Khách 1".encode() not in data
    assert manifest["row_counts"]["customers"] == 5 and manifest["row_counts"]["users"] == 1
    assert (tmp_path / "copy" / manifest["file"]).exists()
    assert "Khách" not in json.dumps(manifest, ensure_ascii=False)  # the manifest holds counts, no customer data

    result = backup.check_restore(out / manifest["file"], key=key)
    assert result.ok, result.lines
    assert any("customers: 5 rows" in line for line in result.lines)

    restored = backup.restore_sqlite(out / manifest["file"], tmp_path / "restored.db", key=key)
    with pytest.raises(backup.BackupError):
        backup.restore_sqlite(out / manifest["file"], restored, key=key)  # never overwrites by itself


def test_restore_check_catches_wrong_key_and_damage(db_url, tmp_path):
    key = backup.new_key()
    manifest = backup.make_backup(url=db_url, out_dir=tmp_path, key=key, copy_dir="", keep_days=30)
    path = tmp_path / manifest["file"]
    wrong = backup.check_restore(path, key=backup.new_key())
    assert not wrong.ok and "wrong BACKUP_ENCRYPTION_KEY" in wrong.lines[-1]
    data = bytearray(path.read_bytes())
    data[100] ^= 1
    path.write_bytes(bytes(data))
    damaged = backup.check_restore(path, key=key)
    assert not damaged.ok and "damaged or replaced" in damaged.lines[-1]


def test_no_key_no_backup(db_url, tmp_path):
    with pytest.raises(backup.BackupError) as err:
        backup.make_backup(url=db_url, out_dir=tmp_path, key="")
    assert "--new-key" in str(err.value)


def test_prune_keeps_recent_and_foreign_files(tmp_path):
    for name in ("spa-20261101-020000.sqlite.enc", "spa-20261101-020000.json", "spa-20261210-020000.sqlite.enc",
                 "notes.txt"):
        (tmp_path / name).write_text("x")
    removed = backup.prune(tmp_path, 30, now=datetime(2026, 12, 14, tzinfo=UTC))
    assert removed == ["spa-20261101-020000.json", "spa-20261101-020000.sqlite.enc"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["notes.txt", "spa-20261210-020000.sqlite.enc"]


def test_documents_are_backed_up_once_and_restore(db_url, tmp_path, monkeypatch):
    drive = tmp_path / "drive"
    (drive / "org1").mkdir(parents=True)
    (drive / "org1" / "file-a").write_bytes("Hợp đồng thuê mặt bằng".encode())
    (drive / "org1" / "file-b.part").write_bytes(b"half written")
    monkeypatch.setattr(backup.settings, "DRIVE_DIR", str(drive))
    key, out = backup.new_key(), tmp_path / "backups"
    first = backup.make_backup(url=db_url, out_dir=out, key=key, copy_dir=tmp_path / "copy", keep_days=30)
    assert first["drive_files_added"] == 1
    stored = out / "drive" / "org1" / "file-a.enc"
    assert "Hợp đồng".encode() not in stored.read_bytes()
    assert (tmp_path / "copy" / "drive" / "org1" / "file-a.enc").exists()
    (drive / "org1" / "file-c").write_bytes(b"new")
    assert backup.make_backup(url=db_url, out_dir=out, key=key, keep_days=30)["drive_files_added"] == 1
    assert backup.restore_drive(out, tmp_path / "back", key=key) == 2
    assert (tmp_path / "back" / "org1" / "file-a").read_text(encoding="utf-8") == "Hợp đồng thuê mặt bằng"
    with pytest.raises(backup.BackupError):
        backup.restore_drive(out, tmp_path / "again", key=backup.new_key())


def test_files_of_treatment_records_are_backed_up(db_url, tmp_path, monkeypatch):
    """X-rays and signed consents (RECORD_FILES_DIR) come back too, apart from the staff documents."""
    records = tmp_path / "record_files"
    (records / "org1").mkdir(parents=True)
    (records / "org1" / "xray").write_bytes(b"\x89PNG x-ray")
    monkeypatch.setattr(backup.settings, "DRIVE_DIR", str(tmp_path / "none"))
    monkeypatch.setattr(backup.settings, "RECORD_FILES_DIR", str(records))
    key, out = backup.new_key(), tmp_path / "backups"
    first = backup.make_backup(url=db_url, out_dir=out, key=key, copy_dir=tmp_path / "copy", keep_days=30)
    assert (first["drive_files_added"], first["record_files_added"]) == (0, 1)
    assert b"x-ray" not in (out / "records" / "org1" / "xray.enc").read_bytes()
    assert (tmp_path / "copy" / "records" / "org1" / "xray.enc").exists()
    assert backup.make_backup(url=db_url, out_dir=out, key=key, keep_days=30)["record_files_added"] == 0
    assert backup.restore_drive(out, tmp_path / "back", key=key, folder="records") == 1
    assert (tmp_path / "back" / "org1" / "xray").read_bytes() == b"\x89PNG x-ray"
