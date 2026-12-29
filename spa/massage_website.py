"""The CRM side of the massage website: uvicorn spa.massage_website:app --port 8004

The pages are a Next.js server of their own (websites/massage), which passes on /public/... from its visitors
(DANAMA_BACKEND_URL). Only what is here can be reached that way, nothing else of the CRM. Do not publish this port.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from fastapi import FastAPI, Header, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from spa import middleware, models  # noqa: F401  (models registers tables)
from spa.api.deps import SessionDep, client_ip
from spa.errors import DomainError
from spa.services import massage_site

Lang = Literal["vi", "en", "ko", "zh", "ja", "ru"]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=80)]
Slug = Annotated[str, Path(max_length=160, pattern=r"^[\w-]+$")]
Visitor = Annotated[str | None, Header(alias="X-Visitor", max_length=80)]


class FormIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    fullName: str = Field(max_length=200)
    phone: str = Field(max_length=40)
    note: str | None = Field(default=None, max_length=1000)
    langCode: Lang = "vi"
    consent: bool = False
    website: str | None = Field(default=None, max_length=300)  # hidden field: only bots fill it in
    elapsedSeconds: int | None = Field(default=None, ge=0)
    page: str | None = Field(default=None, max_length=300)
    utmSource: str | None = Field(default=None, max_length=40)
    utmCampaign: str | None = Field(default=None, max_length=120)

    def common(self) -> dict:
        return {"full_name": self.fullName, "phone": self.phone, "language": self.langCode, "consent": self.consent,
                "website": self.website, "elapsed_seconds": self.elapsedSeconds, "page": self.page,
                "utm_source": self.utmSource, "utm_campaign": self.utmCampaign}


class ItemIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    priceOptionId: int
    guests: int = Field(default=1, ge=1, le=massage_site.MAX_GUESTS)


class BookingIn(FormIn):
    email: str | None = Field(default=None, max_length=254)
    whatsappId: str | None = Field(default=None, max_length=80)
    lineId: str | None = Field(default=None, max_length=80)
    wechatId: str | None = Field(default=None, max_length=80)
    scheduledAt: AwareDatetime
    items: list[ItemIn] = Field(min_length=1, max_length=8)


class ConsultationIn(FormIn):
    contactMethod: Literal["call", "zalo", "whatsapp", "kakao", "line", "wechat"] = "call"


class LikeIn(BaseModel):
    liked: bool


middleware.install_log_redaction()
app = FastAPI(title="Danama Spa", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(middleware.InTurn, free=("/health",))
app.add_middleware(middleware.SecurityHeaders)


def _error(status: int, code: str, message: str, details: object = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "error": message, "code": code, "details": details})


@app.exception_handler(DomainError)
async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
    return _error(exc.status_code, exc.code, exc.message, exc.details)


@app.exception_handler(RequestValidationError)
async def _invalid(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return _error(400, "form_invalid", "Please check the form", {"fields": {str(e["loc"][-1]): "invalid" for e in exc.errors()}})


def _ok(data: object) -> dict:
    return {"success": True, "data": data}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/public/prices")
def prices(session: SessionDep) -> dict:
    return _ok(massage_site.prices(session))


@app.get("/public/availability")
def availability(session: SessionDep, request: Request, day: date, option: Annotated[list[int], Query(max_length=8)],
                 guests: Annotated[int, Query(ge=1, le=massage_site.MAX_GUESTS)] = 1) -> dict:
    return _ok(massage_site.availability(session, options=option, guests=guests, day=day, ip=client_ip(request)))


@app.post("/public/bookings", status_code=201)
def book(body: BookingIn, session: SessionDep, request: Request, key: Key) -> dict:
    return _ok(massage_site.book(
        session, ip=client_ip(request), submission_key=key, items=[(i.priceOptionId, i.guests) for i in body.items],
        start_at=body.scheduledAt, note=body.note, whatsapp=body.whatsappId, line=body.lineId, wechat=body.wechatId,
        email=body.email, **body.common()))


@app.post("/public/leads/consultation", status_code=201)
def consult(body: ConsultationIn, session: SessionDep, request: Request, key: Key) -> dict:
    return _ok(massage_site.consult(session, ip=client_ip(request), submission_key=key, contact_method=body.contactMethod,
                                    note=body.note, **body.common()))


@app.get("/public/posts/{slug}/engagement")
def likes(slug: Slug, session: SessionDep, visitor: Visitor = None) -> dict:
    return _ok(massage_site.likes(session, slug, visitor))


@app.put("/public/posts/{slug}/engagement/like")
def like(slug: Slug, body: LikeIn, session: SessionDep, request: Request,
         visitor: Annotated[str, Header(alias="X-Visitor", min_length=16, max_length=80)]) -> dict:
    return _ok(massage_site.like(session, slug, visitor, body.liked, client_ip(request)))
