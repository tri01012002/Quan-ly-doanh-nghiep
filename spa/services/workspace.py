"""Internal workspace (phase 11): staff chat and documents.

Chat
* Anyone with an active account can message anyone else in the organization: a direct room per pair, or a group.
* Group admins (the creator, plus anyone they make admin) rename the group and add or remove people; anyone may leave.
* Only the members of a room read it. The spa owner does not read other people's chats either: internal messages
  are personal data (Nghị định 13/2023), so nothing here gives a back door.
* A file sent in a chat is stored like a document (scope "chat") and only the room's members can download it.

Documents
* Shared folders: a top folder carries an access list (everyone / a role / one person; view or edit) that applies to
  everything inside it. The spa owner sees and edits every shared folder; the person who made a top folder manages its
  list. Top folders are made by FOLDER_CREATORS.
* Personal: "Tài liệu của tôi", seen only by its owner.
* Deleting moves a file or an empty folder to the trash; it is restorable for TRASH_DAYS, then the file on disk is
  removed by the hourly job.
* The server decides the content type from the file name (never trusts the browser's) and refuses executable and
  script types, so a document can never run in someone's browser.
"""

from __future__ import annotations

import hashlib
import mimetypes
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.config import get_settings
from spa.errors import Conflict, Forbidden, InvalidRequest, NotFound
from spa.models import (
    ChatMember, ChatMessage, ChatRoom, DriveAccess, DriveFile, DriveFolder, Employee, Membership, User,
)
from spa.services import permissions
from spa.tenancy import EVERYONE, TenantContext

FOLDER_CREATORS = ("owner", "manager", "accountant")
TRASH_DAYS = 30
MAX_MESSAGE = 4000
MAX_GROUP = 200
BLOCKED_EXTENSIONS = {
    ".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".ps1", ".vbs", ".js", ".jse", ".wsf", ".jar", ".sh",
    ".html", ".htm", ".xhtml", ".svg", ".hta", ".dll", ".lnk", ".reg",
}
# Opened in the browser (preview); anything else downloads.
INLINE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf", "text/plain"}
EXTRA_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".webp": "image/webp", ".csv": "text/csv", ".txt": "text/plain", ".md": "text/plain",
}


# --------------------------------------------------------------------------- people


def _names(session: Session, user_ids) -> dict[str, str]:
    ids = set(i for i in user_ids if i)
    if not ids:
        return {}
    return dict(session.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all())


def _active_ids(session: Session, organization_id: str, user_ids) -> set[str]:
    ids = set(user_ids)
    if not ids:
        return set()
    return set(session.execute(select(Membership.user_id).join(User, User.id == Membership.user_id).where(
        Membership.organization_id == organization_id, Membership.status == "active", User.is_active.is_(True),
        Membership.user_id.in_(ids))).scalars())


def people(session: Session, ctx: TenantContext) -> list[dict]:
    """Everyone the user can message: active accounts of the organization, with their job title."""
    permissions.require(session, ctx, "chat.use", "drive.use")
    rows = session.execute(
        select(User.id, User.full_name, Membership.role, Employee.job_title)
        .join(Membership, Membership.user_id == User.id)
        .outerjoin(Employee, and_(Employee.user_id == User.id, Employee.organization_id == ctx.organization_id))
        .where(Membership.organization_id == ctx.organization_id, Membership.status == "active",
               User.is_active.is_(True), User.id != ctx.user_id)
        .order_by(User.full_name)).all()
    return [{"user_id": r[0], "full_name": r[1], "role": r[2], "job_title": r[3]} for r in rows]


# --------------------------------------------------------------------------- chat


def _room(session: Session, ctx: TenantContext, room_id: str) -> tuple[ChatRoom, ChatMember]:
    permissions.require(session, ctx, "chat.use")
    room = session.get(ChatRoom, room_id)
    if room is None or room.organization_id != ctx.organization_id:
        raise NotFound("Chat not found", code="chat_not_found")
    member = session.execute(select(ChatMember).where(ChatMember.room_id == room_id,
                                                      ChatMember.user_id == ctx.user_id)).scalar_one_or_none()
    if member is None:
        raise NotFound("Chat not found", code="chat_not_found")
    return room, member


def _members(session: Session, room_id: str) -> list[ChatMember]:
    return list(session.execute(select(ChatMember).where(ChatMember.room_id == room_id)
                                .order_by(ChatMember.joined_at)).scalars())


def _room_out(session: Session, ctx: TenantContext, room: ChatRoom, member: ChatMember) -> dict:
    members = _members(session, room.id)
    names = _names(session, [m.user_id for m in members])
    last = session.execute(select(ChatMessage).where(ChatMessage.room_id == room.id)
                           .order_by(ChatMessage.created_at.desc()).limit(1)).scalar_one_or_none()
    unread_q = select(func.count()).select_from(ChatMessage).where(
        ChatMessage.room_id == room.id, ChatMessage.deleted_at.is_(None),
        or_(ChatMessage.sender_user_id.is_(None), ChatMessage.sender_user_id != ctx.user_id))
    if member.last_read_at is not None:
        unread_q = unread_q.where(ChatMessage.created_at > member.last_read_at)
    if room.kind == "direct":
        other = next((m.user_id for m in members if m.user_id != ctx.user_id), None)
        title = names.get(other, "Tài khoản đã xóa")
    else:
        other, title = None, room.name
    preview = None
    if last is not None:
        if last.deleted_at:
            preview = "Tin nhắn đã thu hồi"
        elif last.file_id and not last.body:
            preview = "📎 Tệp đính kèm"
        else:
            preview = (last.body or "")[:120]
        if room.kind == "group" and last.sender_user_id:
            sender = "Bạn" if last.sender_user_id == ctx.user_id else names.get(last.sender_user_id, "")
            preview = f"{sender}: {preview}"
    return {
        "id": room.id, "kind": room.kind, "title": title, "other_user_id": other,
        "my_role": member.role,
        "members": [{"user_id": m.user_id, "full_name": names.get(m.user_id, "Tài khoản đã xóa"), "role": m.role}
                    for m in members],
        "last_message_at": room.last_message_at, "preview": preview,
        "unread": session.execute(unread_q).scalar(),
    }


def list_rooms(session: Session, ctx: TenantContext) -> list[dict]:
    permissions.require(session, ctx, "chat.use")
    rows = session.execute(select(ChatRoom, ChatMember).join(ChatMember, ChatMember.room_id == ChatRoom.id)
                           .where(ChatRoom.organization_id == ctx.organization_id, ChatMember.user_id == ctx.user_id)
                           .order_by(func.coalesce(ChatRoom.last_message_at, ChatRoom.created_at).desc())).all()
    return [_room_out(session, ctx, room, member) for room, member in rows]


def get_room(session: Session, ctx: TenantContext, room_id: str) -> dict:
    room, member = _room(session, ctx, room_id)
    return _room_out(session, ctx, room, member)


def unread_total(session: Session, ctx: TenantContext) -> int:
    if not permissions.has(session, ctx, "chat.use"):
        return 0
    q = (select(func.count()).select_from(ChatMessage)
         .join(ChatMember, and_(ChatMember.room_id == ChatMessage.room_id, ChatMember.user_id == ctx.user_id))
         .where(ChatMessage.organization_id == ctx.organization_id, ChatMessage.deleted_at.is_(None),
                or_(ChatMessage.sender_user_id.is_(None), ChatMessage.sender_user_id != ctx.user_id),
                or_(ChatMember.last_read_at.is_(None), ChatMessage.created_at > ChatMember.last_read_at)))
    return session.execute(q).scalar()


def open_direct(session: Session, ctx: TenantContext, user_id: str) -> dict:
    permissions.require(session, ctx, "chat.use")
    if user_id == ctx.user_id:
        raise InvalidRequest("You cannot message yourself", code="chat_self")
    if user_id not in _active_ids(session, ctx.organization_id, [user_id]):
        raise NotFound("Person not found", code="person_not_found")
    key = "|".join(sorted([ctx.user_id, user_id]))
    room = session.execute(select(ChatRoom).where(ChatRoom.organization_id == ctx.organization_id,
                                                  ChatRoom.direct_key == key)).scalar_one_or_none()
    if room is None:
        room = ChatRoom(organization_id=ctx.organization_id, kind="direct", direct_key=key,
                        created_by_user_id=ctx.user_id)
        session.add(room)
        session.flush()
        for uid in (ctx.user_id, user_id):
            session.add(ChatMember(room_id=room.id, user_id=uid, role="member"))
        session.commit()
    return get_room(session, ctx, room.id)


def _group_name(name: str | None) -> str:
    name = (name or "").strip()
    if not name or len(name) > 100:
        raise InvalidRequest("A group needs a name of up to 100 characters", code="chat_group_name")
    return name


def create_group(session: Session, ctx: TenantContext, *, name: str, user_ids: list[str]) -> dict:
    permissions.require(session, ctx, "chat.use")
    name = _group_name(name)
    others = set(user_ids) - {ctx.user_id}
    if not others:
        raise InvalidRequest("Add at least one other person", code="chat_group_empty")
    if len(others) + 1 > MAX_GROUP:
        raise InvalidRequest("Too many people in one group", code="chat_group_too_big")
    if _active_ids(session, ctx.organization_id, others) != others:
        raise NotFound("Person not found", code="person_not_found")
    room = ChatRoom(organization_id=ctx.organization_id, kind="group", name=name, created_by_user_id=ctx.user_id)
    session.add(room)
    session.flush()
    session.add(ChatMember(room_id=room.id, user_id=ctx.user_id, role="admin"))
    for uid in sorted(others):
        session.add(ChatMember(room_id=room.id, user_id=uid, role="member"))
    _system(session, room, f"{_names(session, [ctx.user_id]).get(ctx.user_id)} đã tạo nhóm “{name}”")
    session.commit()
    return get_room(session, ctx, room.id)


def _system(session: Session, room: ChatRoom, text: str) -> None:
    now = timeutil.now()
    session.add(ChatMessage(organization_id=room.organization_id, room_id=room.id, sender_user_id=None, body=text,
                            created_at=now))
    room.last_message_at = now


def update_group(session: Session, ctx: TenantContext, room_id: str, *, name: str | None = None,
                 add_user_ids: list[str] | None = None, remove_user_ids: list[str] | None = None,
                 admin_user_ids: list[str] | None = None) -> dict:
    room, member = _room(session, ctx, room_id)
    if room.kind != "group":
        raise InvalidRequest("Only groups can be changed", code="chat_not_group")
    if member.role != "admin":
        raise Forbidden("Only the group's admins can change it", code="chat_admin_only")
    me = _names(session, [ctx.user_id]).get(ctx.user_id)
    if name is not None and _group_name(name) != room.name:
        room.name = _group_name(name)
        _system(session, room, f"{me} đã đổi tên nhóm thành “{room.name}”")
    current = {m.user_id: m for m in _members(session, room.id)}
    add = set(add_user_ids or []) - set(current)
    if add:
        if _active_ids(session, ctx.organization_id, add) != add:
            raise NotFound("Person not found", code="person_not_found")
        if len(current) + len(add) > MAX_GROUP:
            raise InvalidRequest("Too many people in one group", code="chat_group_too_big")
        for uid in sorted(add):
            session.add(ChatMember(room_id=room.id, user_id=uid, role="member"))
        _system(session, room, f"{me} đã thêm " + ", ".join(_names(session, add).values()))
    remove = set(remove_user_ids or []) & set(current) - {ctx.user_id}
    if remove:
        names = _names(session, remove)
        for uid in remove:
            session.delete(current[uid])
        _system(session, room, f"{me} đã mời " + ", ".join(names.values()) + " ra khỏi nhóm")
    for uid in set(admin_user_ids or []) & set(current) - remove:
        current[uid].role = "admin"
    session.commit()
    return get_room(session, ctx, room.id)


def leave_group(session: Session, ctx: TenantContext, room_id: str) -> None:
    room, member = _room(session, ctx, room_id)
    if room.kind != "group":
        raise InvalidRequest("You cannot leave a direct chat", code="chat_not_group")
    rest = [m for m in _members(session, room.id) if m.user_id != ctx.user_id]
    if member.role == "admin" and rest and not any(m.role == "admin" for m in rest):
        rest[0].role = "admin"          # a group always keeps someone who can manage it
    session.delete(member)
    _system(session, room, f"{_names(session, [ctx.user_id]).get(ctx.user_id)} đã rời nhóm")
    session.commit()


def _message_out(m: ChatMessage, names: dict, files: dict) -> dict:
    f = files.get(m.file_id)
    return {
        "id": m.id, "sender_user_id": m.sender_user_id, "sender_name": names.get(m.sender_user_id),
        "system": m.sender_user_id is None, "created_at": m.created_at,
        "deleted": m.deleted_at is not None,
        "body": None if m.deleted_at else m.body,
        "file": None if (m.deleted_at or f is None or f.deleted_at) else
        {"id": f.id, "name": f.name, "size_bytes": f.size_bytes, "content_type": f.content_type},
    }


def messages(session: Session, ctx: TenantContext, room_id: str, *, before: datetime | None = None,
             after: datetime | None = None, limit: int = 50) -> dict:
    """Newest page (or the page ``before`` a time, or everything ``after`` one); reading marks the room read."""
    room, member = _room(session, ctx, room_id)
    limit = max(1, min(limit, 100))
    q = select(ChatMessage).where(ChatMessage.room_id == room.id)
    if after is not None:
        rows = list(session.execute(q.where(ChatMessage.created_at > after)
                                    .order_by(ChatMessage.created_at).limit(500)).scalars())
        has_more = False
    else:
        if before is not None:
            q = q.where(ChatMessage.created_at < before)
        rows = list(session.execute(q.order_by(ChatMessage.created_at.desc()).limit(limit + 1)).scalars())
        has_more = len(rows) > limit
        rows = list(reversed(rows[:limit]))
    names = _names(session, [m.sender_user_id for m in rows])
    file_ids = [m.file_id for m in rows if m.file_id]
    files = {f.id: f for f in session.execute(select(DriveFile).where(DriveFile.id.in_(file_ids))).scalars()} \
        if file_ids else {}
    member.last_read_at = timeutil.now()
    session.commit()
    # Read receipts for direct chats: when the other person last opened the room.
    other_read = None
    if room.kind == "direct":
        other_read = session.execute(select(ChatMember.last_read_at).where(
            ChatMember.room_id == room.id, ChatMember.user_id != ctx.user_id)).scalar_one_or_none()
    return {"messages": [_message_out(m, names, files) for m in rows], "has_more": has_more,
            "other_read_at": other_read}


def send(session: Session, ctx: TenantContext, room_id: str, *, body: str | None = None,
         file_id: str | None = None) -> dict:
    room, member = _room(session, ctx, room_id)
    body = (body or "").strip() or None
    if body is None and file_id is None:
        raise InvalidRequest("Write something or attach a file", code="chat_empty")
    if body and len(body) > MAX_MESSAGE:
        raise InvalidRequest("Message too long", code="chat_too_long")
    if file_id is not None:
        f = session.get(DriveFile, file_id)
        if f is None or f.room_id != room.id or f.deleted_at is not None:
            raise NotFound("File not found", code="file_not_found")
    now = timeutil.now()
    msg = ChatMessage(organization_id=ctx.organization_id, room_id=room.id, sender_user_id=ctx.user_id,
                      body=body, file_id=file_id, created_at=now)
    session.add(msg)
    room.last_message_at = now
    member.last_read_at = now
    session.commit()
    names = _names(session, [ctx.user_id])
    return _message_out(msg, names, {file_id: session.get(DriveFile, file_id)} if file_id else {})


def send_file(session: Session, ctx: TenantContext, room_id: str, *, name: str, data: bytes,
              body: str | None = None) -> dict:
    room, _ = _room(session, ctx, room_id)
    f = _store(session, ctx, scope="chat", name=name, data=data, room_id=room.id)
    return send(session, ctx, room.id, body=body, file_id=f.id)


def delete_message(session: Session, ctx: TenantContext, message_id: str) -> None:
    """Unsend: only the sender, and the attachment goes with it."""
    msg = session.get(ChatMessage, message_id)
    if msg is None or msg.organization_id != ctx.organization_id:
        raise NotFound("Message not found", code="message_not_found")
    _room(session, ctx, msg.room_id)
    if msg.sender_user_id != ctx.user_id:
        raise Forbidden("You can only unsend your own messages", code="message_not_yours")
    if msg.deleted_at is None:
        msg.deleted_at = timeutil.now()
        if msg.file_id:
            f = session.get(DriveFile, msg.file_id)
            if f is not None and f.deleted_at is None:
                f.deleted_at, f.deleted_by_user_id = msg.deleted_at, ctx.user_id
        session.commit()


# --------------------------------------------------------------------------- documents: access


def _folder(session: Session, ctx: TenantContext, folder_id: str, *, deleted: bool = False) -> DriveFolder:
    permissions.require(session, ctx, "drive.use")
    folder = session.get(DriveFolder, folder_id)
    if folder is None or folder.organization_id != ctx.organization_id or (folder.deleted_at and not deleted):
        raise NotFound("Folder not found", code="folder_not_found")
    return folder


def _access_rows(session: Session, root_ids) -> dict[str, list[DriveAccess]]:
    out: dict[str, list[DriveAccess]] = {}
    ids = list(set(root_ids))
    if ids:
        for a in session.execute(select(DriveAccess).where(DriveAccess.folder_id.in_(ids))).scalars():
            out.setdefault(a.folder_id, []).append(a)
    return out


def _level_from(ctx: TenantContext, root: DriveFolder, rows: list[DriveAccess]) -> str | None:
    if ctx.role == "owner" or root.created_by_user_id == ctx.user_id:
        return "edit"
    best = None
    for a in rows:
        if a.kind == "everyone" or (a.kind == "role" and a.value == ctx.role) or \
                (a.kind == "user" and a.value == ctx.user_id):
            if a.level == "edit":
                return "edit"
            best = "view"
    return best


def _level(session: Session, ctx: TenantContext, folder: DriveFolder) -> str | None:
    """'edit', 'view' or None for the user on this folder."""
    if folder.scope == "personal":
        return "edit" if folder.owner_user_id == ctx.user_id else None
    root = folder if folder.root_id in (None, folder.id) else session.get(DriveFolder, folder.root_id)
    if root is None or root.deleted_at is not None:
        return None
    return _level_from(ctx, root, _access_rows(session, [root.id]).get(root.id, []))


def _need(session: Session, ctx: TenantContext, folder: DriveFolder, level: str) -> None:
    have = _level(session, ctx, folder)
    if have is None:
        raise NotFound("Folder not found", code="folder_not_found")
    if level == "edit" and have != "edit":
        raise Forbidden("You can only view this folder", code="folder_view_only")


def _file(session: Session, ctx: TenantContext, file_id: str, *, deleted: bool = False) -> DriveFile:
    f = session.get(DriveFile, file_id)
    permissions.require(session, ctx, *(("chat.use", "drive.use") if f is not None and f.scope == "chat" else ("drive.use",)))
    if f is None or f.organization_id != ctx.organization_id or (f.deleted_at and not deleted):
        raise NotFound("File not found", code="file_not_found")
    return f


def _file_level(session: Session, ctx: TenantContext, f: DriveFile) -> str | None:
    if f.scope == "personal":
        return "edit" if f.owner_user_id == ctx.user_id else None
    if f.scope == "chat":
        member = session.execute(select(ChatMember.id).where(ChatMember.room_id == f.room_id,
                                                             ChatMember.user_id == ctx.user_id)).first()
        return ("edit" if f.uploaded_by_user_id == ctx.user_id else "view") if member else None
    folder = session.get(DriveFolder, f.folder_id)
    if folder is None or folder.deleted_at is not None:
        return None
    return _level(session, ctx, folder)


def _crumbs(session: Session, folder: DriveFolder | None) -> list[dict]:
    out = []
    while folder is not None:
        out.append({"id": folder.id, "name": folder.name})
        folder = session.get(DriveFolder, folder.parent_id) if folder.parent_id else None
    return list(reversed(out))


# --------------------------------------------------------------------------- documents: browse


def _folder_out(f: DriveFolder, level: str | None = None) -> dict:
    return {"id": f.id, "name": f.name, "scope": f.scope, "parent_id": f.parent_id, "created_at": f.created_at,
            "level": level}


def _file_out(f: DriveFile, names: dict, level: str | None = None) -> dict:
    return {"id": f.id, "name": f.name, "content_type": f.content_type, "size_bytes": f.size_bytes,
            "folder_id": f.folder_id, "scope": f.scope, "created_at": f.created_at,
            "uploaded_by": names.get(f.uploaded_by_user_id), "level": level,
            "previewable": f.content_type in INLINE_TYPES}


def browse(session: Session, ctx: TenantContext, *, space: str, folder_id: str | None = None) -> dict:
    """One level of a folder: sub-folders and files, the path to it, and what the user may do there."""
    permissions.require(session, ctx, "drive.use")
    if space not in ("shared", "mine"):
        raise InvalidRequest("space must be shared or mine", code="drive_space")
    scope = "shared" if space == "shared" else "personal"
    folder = None
    if folder_id:
        folder = _folder(session, ctx, folder_id)
        if folder.scope != scope:
            raise NotFound("Folder not found", code="folder_not_found")
        _need(session, ctx, folder, "view")
        level = _level(session, ctx, folder)
    else:
        level = "edit" if scope == "personal" else None
    fq = select(DriveFolder).where(DriveFolder.organization_id == ctx.organization_id, DriveFolder.scope == scope,
                                   DriveFolder.deleted_at.is_(None), DriveFolder.parent_id == folder_id
                                   if folder_id else DriveFolder.parent_id.is_(None)).order_by(DriveFolder.name)
    if scope == "personal":
        fq = fq.where(DriveFolder.owner_user_id == ctx.user_id)
    folders = list(session.execute(fq).scalars())
    if scope == "shared" and folder is None:
        # Top level: only the folders this user may open, each with its own level.
        access = _access_rows(session, [f.id for f in folders])
        folders_out = [_folder_out(f, lv) for f in folders
                       if (lv := _level_from(ctx, f, access.get(f.id, []))) is not None]
        files = []
    else:
        folders_out = [_folder_out(f, level) for f in folders]
        q = select(DriveFile).where(DriveFile.organization_id == ctx.organization_id, DriveFile.scope == scope,
                                    DriveFile.deleted_at.is_(None))
        q = q.where(DriveFile.folder_id == folder_id) if folder_id else q.where(DriveFile.folder_id.is_(None))
        if scope == "personal":
            q = q.where(DriveFile.owner_user_id == ctx.user_id)
        files = list(session.execute(q.order_by(DriveFile.name)).scalars())
    names = _names(session, [f.uploaded_by_user_id for f in files])
    can_manage = False
    if folder is not None and folder.scope == "shared" and folder.parent_id is None:
        can_manage = ctx.role == "owner" or folder.created_by_user_id == ctx.user_id
    return {
        "space": space, "folder": _folder_out(folder, level) if folder else None,
        "path": _crumbs(session, folder), "level": level,
        "can_create_top": scope == "shared" and folder is None and permissions.has(session, ctx, "drive.folders"),
        "can_manage_access": can_manage,
        "folders": folders_out, "files": [_file_out(f, names, level) for f in files],
    }


def _visible_shared_roots(session: Session, ctx: TenantContext) -> dict[str, str]:
    roots = list(session.execute(select(DriveFolder).where(
        DriveFolder.organization_id == ctx.organization_id, DriveFolder.scope == "shared",
        DriveFolder.parent_id.is_(None), DriveFolder.deleted_at.is_(None))).scalars())
    access = _access_rows(session, [r.id for r in roots])
    return {r.id: lv for r in roots if (lv := _level_from(ctx, r, access.get(r.id, []))) is not None}


def search(session: Session, ctx: TenantContext, q: str) -> list[dict]:
    """Files whose name contains ``q``, among the shared folders the user can open and their own documents."""
    permissions.require(session, ctx, "drive.use")
    q = (q or "").strip()
    if len(q) < 2:
        return []
    roots = _visible_shared_roots(session, ctx)
    like = f"%{q.replace('%', '').replace('_', '')}%"
    files = list(session.execute(select(DriveFile).where(
        DriveFile.organization_id == ctx.organization_id, DriveFile.deleted_at.is_(None),
        DriveFile.name.ilike(like),
        or_(and_(DriveFile.scope == "shared", DriveFile.root_id.in_(list(roots) or [""])),
            and_(DriveFile.scope == "personal", DriveFile.owner_user_id == ctx.user_id)))
        .order_by(DriveFile.created_at.desc()).limit(50)).scalars())
    names = _names(session, [f.uploaded_by_user_id for f in files])
    out = []
    for f in files:
        folder = session.get(DriveFolder, f.folder_id) if f.folder_id else None
        if folder is not None and folder.deleted_at is not None:
            continue
        item = _file_out(f, names, roots.get(f.root_id, "edit") if f.scope == "shared" else "edit")
        item["space"] = "shared" if f.scope == "shared" else "mine"
        item["path"] = " / ".join(c["name"] for c in _crumbs(session, folder))
        out.append(item)
    return out


def usage(session: Session, ctx: TenantContext) -> dict:
    s = get_settings()
    used = session.execute(select(func.coalesce(func.sum(DriveFile.size_bytes), 0)).where(
        DriveFile.organization_id == ctx.organization_id)).scalar()
    return {"used_bytes": used, "quota_bytes": s.DRIVE_QUOTA_MB * 1024 * 1024,
            "max_file_bytes": s.DRIVE_MAX_FILE_MB * 1024 * 1024}


# --------------------------------------------------------------------------- documents: change


def _clean_name(name: str | None, what: str = "name") -> str:
    name = re.sub(r"[\x00-\x1f\\/:*?\"<>|]", "", (name or "")).strip().strip(".")
    if not name or len(name) > 200:
        raise InvalidRequest(f"A {what} of 1-200 characters is needed", code="drive_name")
    return name


def create_folder(session: Session, ctx: TenantContext, *, space: str, name: str,
                  parent_id: str | None = None) -> dict:
    name = _clean_name(name)
    if space == "mine":
        if parent_id:
            parent = _folder(session, ctx, parent_id)
            _need(session, ctx, parent, "edit")
            if parent.scope != "personal":
                raise NotFound("Folder not found", code="folder_not_found")
        folder = DriveFolder(organization_id=ctx.organization_id, scope="personal", parent_id=parent_id,
                             owner_user_id=ctx.user_id, name=name, created_by_user_id=ctx.user_id)
    elif space == "shared":
        if parent_id:
            parent = _folder(session, ctx, parent_id)
            if parent.scope != "shared":
                raise NotFound("Folder not found", code="folder_not_found")
            _need(session, ctx, parent, "edit")
            root_id = parent.root_id or parent.id
        else:
            if not permissions.has(session, ctx, "drive.folders"):
                raise Forbidden("Only the owner, managers and the accountant make top folders",
                                code="drive_top_forbidden")
            root_id = None
        folder = DriveFolder(organization_id=ctx.organization_id, scope="shared", parent_id=parent_id,
                             root_id=root_id, name=name, created_by_user_id=ctx.user_id)
    else:
        raise InvalidRequest("space must be shared or mine", code="drive_space")
    session.add(folder)
    session.flush()
    if folder.scope == "shared" and folder.root_id is None:
        folder.root_id = folder.id
    session.commit()
    return _folder_out(folder, "edit")


def rename_folder(session: Session, ctx: TenantContext, folder_id: str, name: str) -> dict:
    folder = _folder(session, ctx, folder_id)
    _need(session, ctx, folder, "edit")
    folder.name = _clean_name(name)
    session.commit()
    return _folder_out(folder, "edit")


def delete_folder(session: Session, ctx: TenantContext, folder_id: str) -> None:
    folder = _folder(session, ctx, folder_id)
    _need(session, ctx, folder, "edit")
    if folder.scope == "shared" and folder.parent_id is None and ctx.role != "owner" \
            and folder.created_by_user_id != ctx.user_id:
        raise Forbidden("Only the owner or whoever made it deletes a top folder", code="drive_top_forbidden")
    busy = session.execute(select(DriveFolder.id).where(DriveFolder.parent_id == folder.id,
                                                        DriveFolder.deleted_at.is_(None)).limit(1)).first() or \
        session.execute(select(DriveFile.id).where(DriveFile.folder_id == folder.id,
                                                   DriveFile.deleted_at.is_(None)).limit(1)).first()
    if busy:
        raise Conflict("Empty the folder first", code="folder_not_empty")
    folder.deleted_at = timeutil.now()
    session.commit()


def _detect_type(name: str) -> str:
    ext = os.path.splitext(name)[1].lower()
    if ext in BLOCKED_EXTENSIONS:
        raise InvalidRequest("This kind of file cannot be stored", code="file_type_blocked",
                             details={"extension": ext})
    return EXTRA_TYPES.get(ext) or mimetypes.guess_type(name)[0] or "application/octet-stream"


def _path(organization_id: str, file_id: str) -> Path:
    return Path(get_settings().DRIVE_DIR) / organization_id / file_id


def _store(session: Session, ctx: TenantContext, *, scope: str, name: str, data: bytes,
           folder: DriveFolder | None = None, room_id: str | None = None) -> DriveFile:
    name = _clean_name(name, "file name")
    content_type = _detect_type(name)
    limits = usage(session, ctx)
    if not data:
        raise InvalidRequest("The file is empty", code="file_empty")
    if len(data) > limits["max_file_bytes"]:
        raise InvalidRequest("File too large", code="file_too_large",
                             details={"max_mb": limits["max_file_bytes"] // (1024 * 1024)})
    if limits["used_bytes"] + len(data) > limits["quota_bytes"]:
        raise Conflict("The spa's storage is full", code="drive_quota_full")
    f = DriveFile(organization_id=ctx.organization_id, scope=scope, name=name, content_type=content_type,
                  size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), uploaded_by_user_id=ctx.user_id,
                  folder_id=folder.id if folder else None,
                  root_id=(folder.root_id or folder.id) if folder is not None and scope == "shared" else None,
                  owner_user_id=ctx.user_id if scope == "personal" else None, room_id=room_id)
    session.add(f)
    session.flush()
    path = _path(ctx.organization_id, f.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    session.commit()
    return f


def upload(session: Session, ctx: TenantContext, *, space: str, name: str, data: bytes,
           folder_id: str | None = None) -> dict:
    if space == "shared":
        if not folder_id:
            raise InvalidRequest("Pick a shared folder to put the file in", code="drive_folder_required")
        folder = _folder(session, ctx, folder_id)
        if folder.scope != "shared":
            raise NotFound("Folder not found", code="folder_not_found")
        _need(session, ctx, folder, "edit")
        f = _store(session, ctx, scope="shared", name=name, data=data, folder=folder)
    elif space == "mine":
        folder = None
        if folder_id:
            folder = _folder(session, ctx, folder_id)
            _need(session, ctx, folder, "edit")
            if folder.scope != "personal":
                raise NotFound("Folder not found", code="folder_not_found")
        f = _store(session, ctx, scope="personal", name=name, data=data, folder=folder)
    else:
        raise InvalidRequest("space must be shared or mine", code="drive_space")
    return _file_out(f, _names(session, [ctx.user_id]), "edit")


def download(session: Session, ctx: TenantContext, file_id: str) -> tuple[Path, DriveFile]:
    f = _file(session, ctx, file_id)
    if _file_level(session, ctx, f) is None:
        raise NotFound("File not found", code="file_not_found")
    path = _path(f.organization_id, f.id)
    if not path.is_file():
        raise NotFound("The file is missing on the server", code="file_missing")
    return path, f


def log_download(session: Session, ctx: TenantContext, f: DriveFile) -> None:
    """Shared files only (brand originals, contracts...): who took a copy, in the change log, once per person and hour."""
    if f.scope != "shared":
        return
    from spa.models import ConfigChange  # noqa: PLC0415
    from spa.services import audit  # noqa: PLC0415

    if session.execute(select(ConfigChange.id).where(
            ConfigChange.organization_id == ctx.organization_id, ConfigChange.entity_type == "drive_file",
            ConfigChange.entity_id == f.id, ConfigChange.user_id == ctx.user_id, ConfigChange.changes_json.like('%"downloaded"%'),
            ConfigChange.created_at >= timeutil.now() - timedelta(hours=1))).first():
        return
    audit.note(session, ctx.organization_id, entity_type="drive_file", entity_id=f.id, label=f.name,
               changes={"downloaded": [None, f"{f.size_bytes:,} byte".replace(",", ".")]})
    session.commit()


def rename_file(session: Session, ctx: TenantContext, file_id: str, name: str) -> dict:
    f = _file(session, ctx, file_id)
    if f.scope == "chat" or _file_level(session, ctx, f) != "edit":
        raise Forbidden("You cannot rename this file", code="file_view_only")
    name = _clean_name(name, "file name")
    f.content_type = _detect_type(name)
    f.name = name
    session.commit()
    return _file_out(f, _names(session, [f.uploaded_by_user_id]), "edit")


def delete_file(session: Session, ctx: TenantContext, file_id: str) -> None:
    f = _file(session, ctx, file_id)
    if f.scope == "chat" or _file_level(session, ctx, f) != "edit":
        raise Forbidden("You cannot delete this file", code="file_view_only")
    f.deleted_at, f.deleted_by_user_id = timeutil.now(), ctx.user_id
    if f.scope == "shared":
        from spa.services import audit  # noqa: PLC0415

        audit.note(session, ctx.organization_id, entity_type="drive_file", entity_id=f.id, label=f.name,
                   changes={"deleted": [None, "vào thùng rác"]})
    session.commit()


def trash(session: Session, ctx: TenantContext) -> list[dict]:
    """Files the user deleted (or that sat in their personal space), still restorable."""
    permissions.require(session, ctx, "drive.use")
    since = timeutil.now() - timedelta(days=TRASH_DAYS)
    files = list(session.execute(select(DriveFile).where(
        DriveFile.organization_id == ctx.organization_id, DriveFile.scope != "chat",
        DriveFile.deleted_at.is_not(None), DriveFile.deleted_at > since,
        or_(DriveFile.deleted_by_user_id == ctx.user_id, DriveFile.owner_user_id == ctx.user_id))
        .order_by(DriveFile.deleted_at.desc())).scalars())
    names = _names(session, [f.uploaded_by_user_id for f in files])
    out = []
    for f in files:
        item = _file_out(f, names, "edit")
        item["deleted_at"] = f.deleted_at
        item["purge_at"] = f.deleted_at + timedelta(days=TRASH_DAYS)
        out.append(item)
    return out


def restore_file(session: Session, ctx: TenantContext, file_id: str) -> dict:
    f = _file(session, ctx, file_id, deleted=True)
    if f.deleted_at is None:
        level = _file_level(session, ctx, f)
        if level is None:  # same answer as a file that does not exist: not even its name
            raise NotFound("File not found", code="file_not_found")
        return _file_out(f, {}, level)
    if f.scope == "chat" or not (f.deleted_by_user_id == ctx.user_id or f.owner_user_id == ctx.user_id):
        raise NotFound("File not found", code="file_not_found")
    if not _path(f.organization_id, f.id).is_file():
        raise NotFound("The file is gone for good", code="file_missing")
    if f.folder_id:
        folder = session.get(DriveFolder, f.folder_id)
        if folder is not None and folder.deleted_at is not None:
            folder.deleted_at = None        # bring its folder back with it
            parent = session.get(DriveFolder, folder.parent_id) if folder.parent_id else None
            while parent is not None and parent.deleted_at is not None:
                parent.deleted_at = None
                parent = session.get(DriveFolder, parent.parent_id) if parent.parent_id else None
    if _file_level(session, ctx, f) != "edit":
        raise Forbidden("You no longer have edit access to this folder", code="file_view_only")
    f.deleted_at = f.deleted_by_user_id = None
    session.commit()
    return _file_out(f, _names(session, [f.uploaded_by_user_id]), "edit")


def purge(session: Session) -> int:
    """Hourly: remove from disk the files deleted more than TRASH_DAYS ago (rows stay, marked by a 0 size)."""
    cutoff = timeutil.now() - timedelta(days=TRASH_DAYS)
    files = list(session.execute(select(DriveFile).where(DriveFile.deleted_at.is_not(None),
                                                         DriveFile.deleted_at < cutoff,
                                                         DriveFile.size_bytes > 0)).scalars())
    for f in files:
        try:
            _path(f.organization_id, f.id).unlink(missing_ok=True)
        except OSError:
            continue
        f.size_bytes = 0
    if files:
        session.commit()
    return len(files)


# --------------------------------------------------------------------------- documents: who may open a folder


def get_access(session: Session, ctx: TenantContext, folder_id: str) -> dict:
    folder = _folder(session, ctx, folder_id)
    if folder.scope != "shared" or folder.parent_id is not None:
        raise InvalidRequest("Access is set on top shared folders", code="drive_access_top_only")
    _need(session, ctx, folder, "view")
    rows = _access_rows(session, [folder.id]).get(folder.id, [])
    names = _names(session, [a.value for a in rows if a.kind == "user"] + [folder.created_by_user_id])
    return {
        "folder": _folder_out(folder), "created_by": names.get(folder.created_by_user_id),
        "can_manage": ctx.role == "owner" or folder.created_by_user_id == ctx.user_id,
        "entries": [{"kind": a.kind, "value": a.value, "level": a.level,
                     "label": names.get(a.value) if a.kind == "user" else a.value} for a in rows],
    }


def set_access(session: Session, ctx: TenantContext, folder_id: str, entries: list[dict]) -> dict:
    folder = _folder(session, ctx, folder_id)
    if folder.scope != "shared" or folder.parent_id is not None:
        raise InvalidRequest("Access is set on top shared folders", code="drive_access_top_only")
    if not (ctx.role == "owner" or folder.created_by_user_id == ctx.user_id):
        raise Forbidden("Only the owner or whoever made the folder changes who sees it", code="drive_access_forbidden")
    clean: dict[tuple, str] = {}
    users = {e.get("value") for e in entries if e.get("kind") == "user"}
    if users and _active_ids(session, ctx.organization_id, users) != users:
        raise NotFound("Person not found", code="person_not_found")
    for e in entries:
        kind, value, level = e.get("kind"), e.get("value"), e.get("level", "view")
        if level not in ("view", "edit") or kind not in ("everyone", "role", "user"):
            raise InvalidRequest("Bad access entry", code="drive_access_entry")
        if kind == "everyone":
            value = None
        elif kind == "role" and value not in EVERYONE:
            raise InvalidRequest("Unknown role", code="drive_access_entry")
        elif kind == "user" and not value:
            raise InvalidRequest("Bad access entry", code="drive_access_entry")
        key = (kind, value)
        clean[key] = "edit" if "edit" in (level, clean.get(key)) else "view"
    session.execute(delete(DriveAccess).where(DriveAccess.folder_id == folder.id))
    for (kind, value), level in clean.items():
        session.add(DriveAccess(organization_id=ctx.organization_id, folder_id=folder.id, kind=kind, value=value,
                                level=level))
    session.commit()
    return get_access(session, ctx, folder.id)


# --------------------------------------------------------------------------- push notifications


def push_for_message(session: Session, ctx: TenantContext, room_id: str, message: dict) -> list:
    """Encrypted Web Push messages for the other members' devices (sent after the response)."""
    from spa.services import push  # noqa: PLC0415 (push imports models; keep this module light)

    room = session.get(ChatRoom, room_id)
    others = [m.user_id for m in _members(session, room_id) if m.user_id != ctx.user_id]
    sender = message.get("sender_name") or _names(session, [ctx.user_id]).get(ctx.user_id) or ""
    text = message.get("body") or ""
    if message.get("file"):
        text = f"📎 {message['file']['name']}" + (f" · {text}" if text else "")
    title = sender if room.kind == "direct" else room.name
    body = text if room.kind == "direct" else f"{sender}: {text}"
    return push.prepare(session, others, {"title": title, "body": body[:200], "url": f"/#/chat/{room_id}",
                                          "tag": f"chat{room_id}", "kind": "chat"})
