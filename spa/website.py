"""A clinic's public website as its own server: WEBSITE=danama uvicorn spa.website:app --port 8001

WEBSITE_DESIGN=v2 serves the second look of the same site (websites/danama-v2): two servers, two ports, same data.

Same database as the CRM, but only the site, its form and its chat answer here: the management app and its API are
not reachable from the website's address.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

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
                               "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-src 'self' https://www.google.com; "
                               "base-uri 'self'; form-action 'none'; frame-ancestors 'none'; object-src 'none'",
    "Cache-Control": "no-cache",
}
PAGES = {
    "": None, "gioi-thieu": "Giới thiệu", "dich-vu": "Dịch vụ nha khoa", "tong-quat": "Nha khoa tổng quát",
    "tham-my": "Nha khoa thẩm mỹ", "cong-nghe": "Công nghệ nha khoa", "cam-nhan": "Cảm nhận khách hàng",
    "kien-thuc": "Kiến thức nha khoa", "lien-he": "Liên hệ và đặt lịch", "chinh-sach": "Chính sách dữ liệu cá nhân",
}
MORE_PAGES = {"apec": {"quy-trinh": "Quy trình thăm khám", "bao-hanh": "Chính sách bảo hành", "vo-trung": "Tiêu chuẩn vô trùng"}}
# Editions under /en, /ko...: a design has the ones it has a <code>.js for. Code -> locale for shared links, <html lang>.
EDITIONS = {"en": ("en_US", "en"), "ko": ("ko_KR", "ko"), "zh": ("zh_CN", "zh-Hans"), "ja": ("ja_JP", "ja"), "ru": ("ru_RU", "ru")}


class SubscribeIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    submission_key: str = Field(min_length=8, max_length=80)
    contact: str = Field(max_length=254)  # a phone number or an email address
    language: str | None = Field(default=None, max_length=5)
    website: str | None = Field(default=None, max_length=300)  # hidden field: only bots fill it in
    elapsed_seconds: int | None = Field(default=None, ge=0)
    page: str | None = Field(default=None, max_length=300)


class RequestIn(LeadFormIn):
    service: str | None = Field(default=None, max_length=40)
    start_at: datetime | None = None
    wish: str | None = Field(default=None, max_length=80)


def _tag(value: str) -> str:
    return html.escape(value, quote=True)


def _titles(name: str) -> dict[str, tuple[str | None, str | None]]:
    """Address -> title and description, from the site's own content files."""
    found: dict[str, tuple[str | None, str | None]] = {path: (title, None) for path, title in (PAGES | MORE_PAGES.get(name, {})).items()}
    data = (ROOT / "shared" / "data.js").read_text("utf-8")
    for key, name, text in re.findall(r"\{ id: '([\w-]+)', name: '([^']+)'.*?text: '([^']+)'", data, re.S):
        found[f"dich-vu/{key}"] = (name, text)
    posts = (ROOT / "shared" / "posts.js").read_text("utf-8")
    for post in json.loads(posts[posts.index("["):posts.rindex("]") + 1]):
        found[f"kien-thuc/{post['id']}"] = (post["title"], post["summary"])
    return found


def _json(file: Path) -> dict:
    """The object in one of the site's script files that are written as JSON (en.js, en-links.js)."""
    text = file.read_text("utf-8")
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def _article(path: str) -> dict | None:
    """The post at an address, to put its text in the page for whoever reads it without running scripts."""
    posts = (ROOT / "shared" / "posts.js").read_text("utf-8")
    return next((p for p in json.loads(posts[posts.index("["):posts.rindex("]") + 1]) if f"kien-thuc/{p['id']}" == path), None)


def create_website(name: str, design: str = "") -> FastAPI:
    name_shown = clinic_site.config(name)["name"]
    folder, titles = ROOT / (f"{name}-{design}" if design else name), _titles(name)
    if not (folder / "index.html").is_file():
        raise RuntimeError(f"No website design in {folder}")
    files = {"style.css": "text/css; charset=utf-8", "app.js": "text/javascript; charset=utf-8", "logo.png": "image/png", "og.jpg": "image/jpeg"}
    # Per edition: Vietnamese text -> its language. The addresses after /en, /ko... are English in all of them.
    words = {lang: _json(folder / f"{lang}.js")["words"] for lang in EDITIONS if (folder / f"{lang}.js").is_file()}
    links = _json(folder / "en-links.js") if words else {}
    files |= {f"{f}.js": files["app.js"] for f in (*words, *(["en-links"] if words else []))}
    files |= {f"og-{lang}.jpg": "image/jpeg" for lang in words if (folder / f"og-{lang}.jpg").is_file()}
    abroad = {f"{lang}/{links.get(path, path)}".rstrip("/"): (lang, path) for lang in words for path in titles}
    if (folder / "noi-dung.js").is_file():  # what the clinic fills in itself: doctors, customers, feedback
        files["noi-dung.js"] = files["app.js"]
    # The tab icon: the clinic's own when its folder has one.
    icons = {size: next(f for f in (folder / f"icon-{size}.png", ROOT / "shared" / "brand" / f"icon-{size}.png") if f.is_file())
             for size in (48, 180)}
    production = settings.ENVIRONMENT == "production"
    middleware.install_log_redaction()
    app = FastAPI(title=name_shown, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(middleware.InTurn, free=("/health", "/shared/", "/photos/", "/video/", *(f"/{f}" for f in files)))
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
    def info(session: SessionDep, lang: Literal["vi", "en", "ko", "zh", "ja", "ru"] = "vi") -> dict:
        return clinic_site.info(session, name, lang)

    @app.get(f"{api}/slots")
    def slots(service: str, day: date, session: SessionDep, request: Request) -> dict:
        return {"slots": clinic_site.slots(session, name, service, day, client_ip(request))}

    @app.post(f"{api}/requests", status_code=201)
    def send(body: RequestIn, session: SessionDep, request: Request) -> dict:
        return clinic_site.request(session, name, ip=client_ip(request), **body.model_dump())

    @app.post(f"{api}/subscribe", status_code=201)
    def subscribe(body: SubscribeIn, session: SessionDep, request: Request) -> dict:
        return clinic_site.subscribe(session, name, ip=client_ip(request), **body.model_dump())

    app.include_router(webchat.router, prefix=settings.API_PREFIX)

    def base(request: Request) -> str:
        return (settings.WEBSITE_URL or str(request.base_url)).rstrip("/") + "/"

    def stamp(match: re.Match) -> str:
        """Scripts and styles carry their version, so a browser keeps them until they change (Caddy: one year)."""
        file = ROOT / "shared" / match[2][len("../shared/"):] if match[2].startswith("../shared/") else folder / match[2]
        return f'{match[1]}{match[2]}?v={int(file.stat().st_mtime):x}"'

    @app.get("/favicon.ico")
    def favicon() -> Response:
        return Response(icons[48].read_bytes(), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/icon-{size}.png")
    def icon(size: Literal["48", "180"]) -> Response:
        return Response(icons[int(size)].read_bytes(), media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/robots.txt")
    def robots(request: Request) -> PlainTextResponse:
        return PlainTextResponse(f"User-agent: *\nAllow: /\nSitemap: {base(request)}sitemap.xml\n" if production
                                 else "User-agent: *\nDisallow: /\n")

    @app.get("/sitemap.xml")
    def sitemap(request: Request) -> Response:
        urls = "".join(f"<url><loc>{html.escape(base(request) + path)}</loc></url>" for path in (*titles, *abroad))
        return Response(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
                        media_type="application/xml")

    app.mount("/shared", StaticFiles(directory=ROOT / "shared"), name="shared")
    app.mount("/photos", StaticFiles(directory=folder / "photos"), name="photos")
    if (folder / "video").is_dir():
        app.mount("/video", StaticFiles(directory=folder / "video"), name="video")
    def asset(file: str) -> Callable[[], Response]:
        return lambda: Response((folder / file).read_bytes(), media_type=files[file], headers={"Cache-Control": "public, max-age=300"})

    for file in files:
        app.add_api_route(f"/{file}", asset(file), methods=["GET", "HEAD"], response_model=None)

    @app.get("/{path:path}")
    def page(path: str, request: Request, session: SessionDep) -> Response:
        path = path.strip("/")
        lang = path.split("/")[0] if path.split("/")[0] in words else "vi"
        key = abroad.get(path, (lang, None))[1] if lang != "vi" else path if path in titles else None  # its Vietnamese address
        known, home = key is not None, base(request)

        def say(text: str | None) -> str | None:
            return words[lang].get(text, text) if lang != "vi" and text else text

        title, summary = (say(text) for text in titles.get(key, (None, None)))
        text = (folder / "index.html").read_text("utf-8")
        summary = summary or say(re.search(r'<meta name="description" content="([^"]*)', text)[1])
        brand = clinic_site.config(name)["name_en"] if lang != "vi" else name_shown
        full = f"{title} | {brand}" if title else brand
        post, address, image = _article(key or ""), home + path if known else home, home + (f"og-{lang}.jpg" if f"og-{lang}.jpg" in files else "og.jpg")
        editions = {"vi": home + key} | {EDITIONS[code][1]: home + where for where, (code, of) in abroad.items() if of == key} if known and words else {}
        language = EDITIONS[lang][1] if lang != "vi" else "vi"
        data = [clinic_site.listing(session, name, home, image)]
        if post:
            data.append({"@context": "https://schema.org", "@type": "Article", "headline": title, "description": summary,
                         "mainEntityOfPage": address, "image": image, "inLanguage": language,
                         "publisher": {"@id": home + "#phong-kham"}})
        head = "".join((
            '<base href="/">', f'<link rel="canonical" href="{_tag(address)}">' if known else "",
            *(f'<link rel="alternate" hreflang="{k}" href="{_tag(v)}">' for k, v in editions.items()),
            f'<link rel="alternate" hreflang="x-default" href="{_tag(editions["en"])}">' if editions else "",
            '<link rel="icon" type="image/png" sizes="48x48" href="/icon-48.png">',
            '<link rel="apple-touch-icon" href="/icon-180.png">',
            '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
            *(f'<meta property="og:{k}" content="{_tag(v)}">' for k, v in (
                ("type", "article" if post else "website"), ("site_name", brand), ("locale", EDITIONS[lang][0] if lang != "vi" else "vi_VN"),
                ("title", full), ("description", summary), ("url", address), ("image", image), ("image:width", "1200"),
                ("image:height", "630"))),
            '<meta name="twitter:card" content="summary_large_image">',
            # "<" is written as an escape so that no text can close the element.
            '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c") + "</script>"))
        body = f"<h1>{_tag(title or say('Chăm sóc tận tâm, kiến tạo nụ cười'))}</h1><p>{_tag(summary)}</p>" + "".join(
            f"<h2>{_tag(say(h))}</h2>" + "".join(f"<p>{_tag(say(p))}</p>" for p in ps) for h, ps in (post or {}).get("body", []))
        text = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m[1] + _tag(summary), text)
        text = re.sub(r'<meta name="claude:search"[^>]*>\n?', "", text)  # describes the design preview, not the clinic
        text = text.replace(f"<title>{name_shown}</title>", f"<title>{_tag(full)}</title>")
        text = text.replace('<script src="en.js"></script>', f'<script src="{lang}.js"></script>' if lang != "vi" else "")
        text = re.sub(r'((?:src|href)=")((?:\.\./shared/)?[\w-]+\.(?:js|css))"', stamp, text)
        # The same files also open as a plain preview: these marks tell the page a server is behind it. The script puts
        # the real page in place of the plain text in <main>.
        text = text.replace('<html lang="vi">', f'<html lang="{language}" data-live>').replace("<head>", "<head>" + head)
        text = text.replace('<main id="view"></main>', f'<main id="view"><div class="w first">{body}</div></main>')
        headers = dict(PAGE_HEADERS) if production else {**PAGE_HEADERS, "X-Robots-Tag": "noindex"}
        return HTMLResponse(text, status_code=200 if known else 404, headers=headers)

    return app


app = create_website(settings.WEBSITE, settings.WEBSITE_DESIGN)
