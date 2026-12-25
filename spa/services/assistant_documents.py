"""Where the internal assistant looks for an answer in words (test sheet TC-004-03, 09, 10): knowledge articles in force
today for the asker's role, files in the shared folders they have access to and their own documents. A document they may
not open is never searched, so the answer cannot hint that it exists."""

from __future__ import annotations

import html
import re
import zipfile
from functools import lru_cache
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from spa import timeutil
from spa.models import DriveFile, KnowledgeArticle
from spa.services import knowledge, workspace
from spa.services.textsearch import rank, tokens
from spa.tenancy import TenantContext

READABLE = (".txt", ".md", ".csv", ".docx", ".xlsx")
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_XML_BYTES = 20 * 1024 * 1024
PASSAGE = 900


# --------------------------------------------------------------------------- reading files


def _zip_text(path: Path, names) -> str:
    """Text of the XML parts of a .docx / .xlsx. Sizes are checked before unpacking (zip bombs)."""
    out = []
    with zipfile.ZipFile(path) as z:
        infos = [i for i in z.infolist() if names(i.filename)]
        if sum(i.file_size for i in infos) > MAX_XML_BYTES:
            return ""
        for info in infos:
            xml = z.read(info).decode("utf-8", "replace")
            xml = re.sub(r"</w:p>|</si>|<w:br/>|<w:tab/>", "\n", xml)
            out.append(html.unescape(re.sub(r"<[^>]+>", "", xml)))
    return "\n".join(out)


@lru_cache(maxsize=256)
def _read(path: str, extension: str, _sha: str) -> str:
    p = Path(path)
    try:
        if extension == ".docx":
            return _zip_text(p, lambda n: n == "word/document.xml")
        if extension == ".xlsx":
            return _zip_text(p, lambda n: n == "xl/sharedStrings.xml")
        return p.read_bytes().decode("utf-8-sig", "replace")
    except (OSError, zipfile.BadZipFile, RuntimeError):
        return ""


def _passages(text: str) -> list[str]:
    """Paragraphs joined up to PASSAGE characters, so an answer keeps its context."""
    out, current = [], ""
    for part in re.split(r"\n\s*\n|\r?\n", text):
        part = " ".join(part.split())
        while part:
            piece, part = part[:PASSAGE], part[PASSAGE:]
            if current and len(current) + len(piece) + 1 > PASSAGE:
                out.append(current)
                current = ""
            current = f"{current}\n{piece}".strip()
    if current:
        out.append(current)
    return out


def _sources(session: Session, ctx: TenantContext) -> list[dict]:
    out = []
    articles = session.execute(select(KnowledgeArticle).where(
        KnowledgeArticle.organization_id == ctx.organization_id,
        knowledge.in_force(timeutil.local_today("Asia/Ho_Chi_Minh")))).scalars()
    for a in articles:
        roles = [r for r in a.roles.split(",") if r]
        if a.audience == "internal" and roles and ctx.role != "owner" and not ctx.has_role(*roles):
            continue
        for text in _passages(a.body):
            out.append({"type": "article", "id": a.id, "title": a.title, "version": a.version, "tags": a.tags,
                        "effective_from": a.effective_from, "text": text})
    roots = workspace._visible_shared_roots(session, ctx)
    files = session.execute(select(DriveFile).where(
        DriveFile.organization_id == ctx.organization_id, DriveFile.deleted_at.is_(None),
        DriveFile.size_bytes <= MAX_FILE_BYTES,
        or_((DriveFile.scope == "shared") & DriveFile.root_id.in_(list(roots) or [""]),
            (DriveFile.scope == "personal") & (DriveFile.owner_user_id == ctx.user_id)))
        .order_by(DriveFile.created_at.desc()).limit(300)).scalars()
    seen: set[tuple] = set()
    for f in files:
        extension = Path(f.name).suffix.lower()
        # The same name in the same folder uploaded again is a newer version: only the newest is used.
        if extension not in READABLE or (f.folder_id, f.name.lower()) in seen:
            continue
        seen.add((f.folder_id, f.name.lower()))
        for text in _passages(_read(str(workspace._path(ctx.organization_id, f.id)), extension, f.sha256))[:200]:
            out.append({"type": "file", "id": f.id, "title": f.name, "version": None, "tags": "", "effective_from": None,
                        "uploaded_at": f.created_at, "text": text})
    return out


def search(session: Session, ctx: TenantContext, question: str, limit: int = 3) -> list[dict]:
    """The best passages for a question, best first. At least two of the words asked about, and close to half of them,
    must be there: one shared common word is not a basis for an answer."""
    words = set(tokens(question))
    if not words:
        return []

    def enough(s: dict) -> bool:
        hits = len(words & set(tokens(f"{s['title']} {s['tags']} {s['text']}")))
        return hits >= min(2, len(words)) and hits * 5 >= len(words) * 2

    found = [s for s in rank(question, _sources(session, ctx), lambda s: f"{s['title']} {s['title']} {s['tags']} {s['text']}", limit=5)
             if enough(s)]
    return (found[:1] + [s for s in found[1:] if s["title"] != found[0]["title"]])[:limit]
