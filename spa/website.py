"""A clinic's public website as its own server: WEBSITE=danama uvicorn spa.website:app --port 8001

WEBSITE_DESIGN=v2 serves the second look of the same site (websites/danama-v2): two servers, two ports, same data.

Same database as the CRM, but only the site, its form and its chat answer here: the management app and its API are
not reachable from the website's address.
"""

from __future__ import annotations

import html
import json
import re
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from spa import middleware, models  # noqa: F401  (models registers tables)
from spa.api.deps import SessionDep, client_ip
from spa.api.routes import webchat
from spa.config import settings
from spa.errors import DomainError
from spa.schemas.operations import LeadFormIn
from spa.services import clinic_site

ROOT = Path(__file__).resolve().parent.parent / "websites"
PAGE_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                               "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-src 'self'; "
                               "base-uri 'self'; form-action 'none'; frame-ancestors 'none'; object-src 'none'",
    "Cache-Control": "no-cache",
}
PAGES = {
    "": None, "gioi-thieu": "Giới thiệu", "dich-vu": "Dịch vụ nha khoa", "tong-quat": "Nha khoa tổng quát",
    "tham-my": "Nha khoa thẩm mỹ", "cong-nghe": "Công nghệ nha khoa", "cam-nhan": "Cảm nhận khách hàng",
    "kien-thuc": "Kiến thức nha khoa", "lien-he": "Liên hệ và đặt lịch", "chinh-sach": "Chính sách dữ liệu cá nhân",
}


class RequestIn(LeadFormIn):
    service: str | None = Field(default=None, max_length=40)
    start_at: datetime | None = None
    wish: str | None = Field(default=None, max_length=80)


def _titles() -> dict[str, tuple[str | None, str | None]]:
    """Address -> title and description, from the site's own content files."""
    found: dict[str, tuple[str | None, str | None]] = {path: (title, None) for path, title in PAGES.items()}
    data = (ROOT / "shared" / "data.js").read_text("utf-8")
    for key, name, text in re.findall(r"\{ id: '([\w-]+)', name: '([^']+)'.*?text: '([^']+)'", data, re.S):
        found[f"dich-vu/{key}"] = (name, text)
    posts = (ROOT / "shared" / "posts.js").read_text("utf-8")
    for post in json.loads(posts[posts.index("["):posts.rindex("]") + 1]):
        found[f"kien-thuc/{post['id']}"] = (post["title"], post["summary"])
    return found


def create_website(name: str, design: str = "") -> FastAPI:
    name_shown = clinic_site.config(name)["name"]
    folder, titles = ROOT / (f"{name}-{design}" if design else name), _titles()
    if not (folder / "index.html").is_file():
        raise RuntimeError(f"No website design in {folder}")
    production = settings.ENVIRONMENT == "production"
    middleware.install_log_redaction()
    app = FastAPI(title=name_shown, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(middleware.SecurityHeaders)
    api = f"{settings.API_PREFIX}/site"

    @app.exception_handler(DomainError)
    async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code,
                            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}})

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get(f"{api}/info")
    def info(session: SessionDep) -> dict:
        return clinic_site.info(session, name)

    @app.get(f"{api}/slots")
    def slots(service: str, day: date, session: SessionDep, request: Request) -> dict:
        return {"slots": clinic_site.slots(session, name, service, day, client_ip(request))}

    @app.post(f"{api}/requests", status_code=201)
    def send(body: RequestIn, session: SessionDep, request: Request) -> dict:
        return clinic_site.request(session, name, ip=client_ip(request), **body.model_dump())

    app.include_router(webchat.router, prefix=settings.API_PREFIX)

    @app.get("/robots.txt")
    def robots(request: Request) -> PlainTextResponse:
        return PlainTextResponse(f"User-agent: *\nAllow: /\nSitemap: {request.base_url}sitemap.xml\n" if production
                                 else "User-agent: *\nDisallow: /\n")

    @app.get("/sitemap.xml")
    def sitemap(request: Request) -> Response:
        urls = "".join(f"<url><loc>{html.escape(str(request.base_url) + path)}</loc></url>" for path in titles)
        return Response(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
                        media_type="application/xml")

    app.mount("/shared", StaticFiles(directory=ROOT / "shared"), name="shared")
    app.mount("/photos", StaticFiles(directory=folder / "photos"), name="photos")
    if (folder / "video").is_dir():
        app.mount("/video", StaticFiles(directory=folder / "video"), name="video")
    files = {"style.css": "text/css; charset=utf-8", "app.js": "text/javascript; charset=utf-8", "logo.png": "image/png"}
    if (folder / "noi-dung.js").is_file():  # what the clinic fills in itself: doctors, customers, feedback
        files["noi-dung.js"] = files["app.js"]

    @app.get("/{path:path}")
    def page(path: str) -> Response:
        if path in files:
            return Response((folder / path).read_bytes(), media_type=files[path], headers={"Cache-Control": "public, max-age=300"})
        path = path.strip("/")
        title, text = titles.get(path, (None, None))
        text = (folder / "index.html").read_text("utf-8") if text is None else re.sub(
            r'(<meta name="description" content=")[^"]*', lambda m: m[1] + html.escape(text),
            (folder / "index.html").read_text("utf-8"))
        if title:
            text = text.replace(f"<title>{name_shown}</title>", f"<title>{html.escape(title)} | {name_shown}</title>")
        # The same files also open as a plain preview: these marks tell the page a server is behind it.
        text = text.replace('<html lang="vi">', '<html lang="vi" data-live>').replace("<head>", '<head><base href="/">')
        headers = dict(PAGE_HEADERS) if production else {**PAGE_HEADERS, "X-Robots-Tag": "noindex"}
        return HTMLResponse(text, status_code=200 if path in titles else 404, headers=headers)

    return app


app = create_website(settings.WEBSITE, settings.WEBSITE_DESIGN)
