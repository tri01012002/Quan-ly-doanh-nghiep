"""Internal workspace: staff chat (/chat/...) and documents (/drive/...).

Files go up as the raw request body (any content type) with the name in ``?name=``; the server caps the size while
reading, so a large upload is refused before it fills memory.
"""

from __future__ import annotations

from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import Field

from spa.api.deps import ContextDep, SessionDep
from spa.config import get_settings
from spa.errors import InvalidRequest
from spa.schemas.api import _In
from spa.services import push, workspace

router = APIRouter(tags=["workspace"])


async def _body(request: Request) -> bytes:
    limit = get_settings().DRIVE_MAX_FILE_MB * 1024 * 1024
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise InvalidRequest("File too large", code="file_too_large", details={"max_mb": limit // (1024 * 1024)})
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > limit:
            raise InvalidRequest("File too large", code="file_too_large", details={"max_mb": limit // (1024 * 1024)})
    return bytes(data)


# --------------------------------------------------------------------------- chat


class GroupIn(_In):
    name: str = Field(max_length=100)
    user_ids: list[str] = Field(max_length=200)


class GroupPatch(_In):
    name: str | None = Field(default=None, max_length=100)
    add_user_ids: list[str] | None = Field(default=None, max_length=200)
    remove_user_ids: list[str] | None = Field(default=None, max_length=200)
    admin_user_ids: list[str] | None = Field(default=None, max_length=200)


class MessageIn(_In):
    body: str = Field(max_length=4000)


@router.get("/chat/people")
def people(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return workspace.people(session, ctx)


@router.get("/chat/rooms")
def rooms(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return workspace.list_rooms(session, ctx)


@router.get("/chat/unread")
def unread(session: SessionDep, ctx: ContextDep) -> dict:
    return {"unread": workspace.unread_total(session, ctx)}


@router.post("/chat/direct/{user_id}")
def open_direct(user_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.open_direct(session, ctx, user_id)


@router.post("/chat/groups", status_code=status.HTTP_201_CREATED)
def create_group(body: GroupIn, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.create_group(session, ctx, name=body.name, user_ids=body.user_ids)


@router.get("/chat/rooms/{room_id}")
def get_room(room_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.get_room(session, ctx, room_id)


@router.patch("/chat/rooms/{room_id}")
def update_group(room_id: str, body: GroupPatch, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.update_group(session, ctx, room_id, **body.model_dump())


@router.post("/chat/rooms/{room_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave(room_id: str, session: SessionDep, ctx: ContextDep) -> Response:
    workspace.leave_group(session, ctx, room_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/chat/rooms/{room_id}/messages")
def messages(room_id: str, session: SessionDep, ctx: ContextDep, before: datetime | None = None,
             after: datetime | None = None, limit: int = 50) -> dict:
    return workspace.messages(session, ctx, room_id, before=before, after=after, limit=limit)


@router.post("/chat/rooms/{room_id}/messages", status_code=status.HTTP_201_CREATED)
def send(room_id: str, body: MessageIn, session: SessionDep, ctx: ContextDep, tasks: BackgroundTasks) -> dict:
    message = workspace.send(session, ctx, room_id, body=body.body)
    tasks.add_task(push.deliver, workspace.push_for_message(session, ctx, room_id, message))
    return message


@router.post("/chat/rooms/{room_id}/files", status_code=status.HTTP_201_CREATED)
async def send_file(room_id: str, name: str, request: Request, session: SessionDep, ctx: ContextDep,
                    tasks: BackgroundTasks) -> dict:
    message = workspace.send_file(session, ctx, room_id, name=name, data=await _body(request))
    tasks.add_task(push.deliver, workspace.push_for_message(session, ctx, room_id, message))
    return message


@router.delete("/chat/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def unsend(message_id: str, session: SessionDep, ctx: ContextDep) -> Response:
    workspace.delete_message(session, ctx, message_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------- push notifications


class PushIn(_In):
    endpoint: str = Field(max_length=1000)
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class PushOut(_In):
    endpoint: str = Field(max_length=1000)


@router.get("/push")
def push_status(session: SessionDep, ctx: ContextDep, endpoint: str | None = None) -> dict:
    return push.status(session, ctx, endpoint)


@router.post("/push/subscriptions")
def push_subscribe(body: PushIn, request: Request, session: SessionDep, ctx: ContextDep) -> dict:
    return push.subscribe(session, ctx, endpoint=body.endpoint, p256dh=body.p256dh, auth=body.auth,
                          user_agent=request.headers.get("user-agent"))


@router.post("/push/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
def push_unsubscribe(body: PushOut, session: SessionDep, ctx: ContextDep) -> Response:
    push.unsubscribe(session, ctx, body.endpoint)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/push/test")
def push_test(session: SessionDep, ctx: ContextDep) -> dict:
    """Send a test notification to every device of the caller, now (to see it works)."""
    return push.deliver(push.prepare(session, [ctx.user_id], {
        "title": "Danama", "body": "Thông báo đã bật trên thiết bị này", "url": "/#/chat", "tag": "test", "kind": "test"}))


# --------------------------------------------------------------------------- documents


class FolderIn(_In):
    space: str
    name: str = Field(max_length=200)
    parent_id: str | None = None


class NameIn(_In):
    name: str = Field(max_length=200)


class AccessEntry(_In):
    kind: str
    value: str | None = None
    level: str = "view"


class AccessIn(_In):
    entries: list[AccessEntry] = Field(max_length=100)


@router.get("/drive")
def browse(space: str, session: SessionDep, ctx: ContextDep, folder_id: str | None = None) -> dict:
    return workspace.browse(session, ctx, space=space, folder_id=folder_id)


@router.get("/drive/search")
def search(q: str, session: SessionDep, ctx: ContextDep) -> list[dict]:
    return workspace.search(session, ctx, q)


@router.get("/drive/usage")
def usage(session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.usage(session, ctx)


@router.get("/drive/trash")
def trash(session: SessionDep, ctx: ContextDep) -> list[dict]:
    return workspace.trash(session, ctx)


@router.post("/drive/folders", status_code=status.HTTP_201_CREATED)
def create_folder(body: FolderIn, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.create_folder(session, ctx, space=body.space, name=body.name, parent_id=body.parent_id)


@router.patch("/drive/folders/{folder_id}")
def rename_folder(folder_id: str, body: NameIn, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.rename_folder(session, ctx, folder_id, body.name)


@router.delete("/drive/folders/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_folder(folder_id: str, session: SessionDep, ctx: ContextDep) -> Response:
    workspace.delete_folder(session, ctx, folder_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/drive/folders/{folder_id}/access")
def get_access(folder_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.get_access(session, ctx, folder_id)


@router.put("/drive/folders/{folder_id}/access")
def set_access(folder_id: str, body: AccessIn, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.set_access(session, ctx, folder_id, [e.model_dump() for e in body.entries])


@router.post("/drive/files", status_code=status.HTTP_201_CREATED)
async def upload(space: str, name: str, request: Request, session: SessionDep, ctx: ContextDep,
                 folder_id: str | None = None) -> dict:
    return workspace.upload(session, ctx, space=space, name=name, folder_id=folder_id, data=await _body(request))


@router.get("/drive/files/{file_id}/content")
def download(file_id: str, session: SessionDep, ctx: ContextDep, inline: bool = False):
    path, f = workspace.download(session, ctx, file_id)
    workspace.log_download(session, ctx, f)
    disposition = "inline" if inline and f.content_type in workspace.INLINE_TYPES else "attachment"
    return FileResponse(path, media_type=f.content_type, headers={
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(f.name)}",
        "Cache-Control": "private, no-store",
        "Content-Security-Policy": "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox",
    })


@router.patch("/drive/files/{file_id}")
def rename_file(file_id: str, body: NameIn, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.rename_file(session, ctx, file_id, body.name)


@router.delete("/drive/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(file_id: str, session: SessionDep, ctx: ContextDep) -> Response:
    workspace.delete_file(session, ctx, file_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/drive/files/{file_id}/restore")
def restore(file_id: str, session: SessionDep, ctx: ContextDep) -> dict:
    return workspace.restore_file(session, ctx, file_id)
