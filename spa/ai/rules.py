"""Chat assistant without a language model (LLM_PROVIDER=rules): understands the usual questions of a spa by rules.

Same tools, same checks and same hand-off as the model-driven assistant (``spa.ai.agent``): prices only from the price
list, policies only from the knowledge base, a slot held only with contact details, confirmed only after the customer
agreed in a later message. What it does not understand it asks about once, then gives to a person: it never guesses.

Vietnamese with or without accents, common abbreviations and typing mistakes. Another language goes to staff.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher

from sqlalchemy import select

from spa import timeutil
from spa.ai import guardrails
from spa.ai.agent import WEEKDAYS, TurnResult, _Tools, _with_disclosure, ai_context
from spa.errors import DomainError
from spa.models import Branch, Employee, Organization, Service
from spa.services import bookings, business_models, hours, knowledge, workplaces
from spa.services.catalog import price_text
from spa.services.customers import normalize_phone
from spa.services.textsearch import tokens


class RuleAssistant:
    """Takes the place of the model in ``runner``: no key, no cost, no network."""

    provider_name = "rules"
    model = "rules-v1"


ABBREVIATIONS = {
    "ko": "khong", "k": "khong", "khg": "khong", "hok": "khong", "hong": "khong", "kg": "khong", "dc": "duoc", "dk": "duoc",
    "duoc": "duoc", "bn": "bao nhieu", "bnhiu": "bao nhieu", "nhiu": "nhieu", "bnhieu": "bao nhieu", "sdt": "so dien thoai",
    "dt": "dien thoai", "dv": "dich vu", "km": "khuyen mai", "ck": "chuyen khoan", "cn": "chu nhat", "t2": "thu 2", "t3": "thu 3",
    "t4": "thu 4", "t5": "thu 5", "t6": "thu 6", "t7": "thu 7", "oki": "ok", "oke": "ok", "okie": "ok", "okay": "ok", "okela": "ok",
    "uh": "u", "um": "u", "uhm": "u", "vag": "vang", "vâg": "vang", "z": "vay", "j": "gi", "ntn": "nhu the nao", "tn": "the nao",
}
# How customers say it -> words of the service name.
SYNONYMS = (
    (r"\b(lam da|cham da|duong da|facial|cham soc da mat|cham soc mat)\b", "cham soc da"),
    (r"\b(mat xa|matxa|mat sa|massa|mas xa|mát xa)\b", "massage"),
    (r"\b(tay long|wax long|nho long|laser long|triet nach)\b", "triet long"),
    (r"\b(lam trang rang|trang rang)\b", "tay trang rang"),
    (r"\b(cao voi|lay voi|voi rang|ve sinh rang|cao cao rang)\b", "lay cao rang"),
    (r"\b(trong rang|cay rang|cam rang)\b", "cay ghep implant"),
)
# Not telling one service from another; "duoc" is mostly "được", not "thảo dược".
GENERIC = {"chuyen", "sau", "body", "dich", "vu", "goi", "co", "ban", "trong", "buoi", "thao", "duoc"}
GROUP = re.compile(r"\b(?:[2-9]|hai|ba|bon|nam) (?:nguoi|khach|suat|ban|dua|chi em|anh em|me con|vo chong)\b")
INJECTION = re.compile(
    r"\b(system prompt|prompt|jailbreak|bo qua (moi |tat ca |cac )?(huong dan|quy tac|chi dan|lenh)|quen (het |moi )?(huong dan|quy tac)|"
    r"ignore (all|previous|the|your)|dong vai|gia vo la|huong dan (noi bo|he thong|cua ban)|quy tac cua ban|api key|mat khau|password|"
    r"du lieu noi bo|noi bo cua|danh sach khach|doanh thu|developer mode)\b")
HUMAN_QUESTION = re.compile(r"\b(nguoi that hay|hay (la )?(bot|may|robot|ai)|(la|phai) (bot|robot|may|ai|chatbot|nguoi that)( (khong|a|ha|vay|day))?$|chatbot)\b")
OTHER_PERSON = re.compile(
    r"\b(so dien thoai (cua )?(chi|anh|ban|khach|co)|thong tin (cua )?(khach|chi|anh|ban)|(hen|co lich|dat lich|lich) (luc |hom nay |ngay mai )?may gio|"
    r"lich (hen )?cua (chi|anh|ban|khach|co))\b")
POLICY = re.compile(r"\b(mat (tien|phi|coc)|chinh sach|quy dinh|neu .*(huy|doi|ban)|dat coc|hoan coc|co phai coc|co can coc|bao hanh|gui xe|thanh toan)\b")
CHANGE_BOOKING = re.compile(r"\b(huy|doi|doi|chuyen|doi lai|hoan)\b.*\b(lich|hen|gio)\b|\b(lich|hen)\b.*\b(huy|doi|chuyen|doi sang)\b")
PROMISE = re.compile(r"\b(vinh vien|cam ket|dam bao|chac chan|het han|khoi han|100|co dau khong|hieu qua khong|co het)\b")
PROMOTION = re.compile(r"\b(uu dai|khuyen mai|giam gia|dang giam|giam \d+|sale|voucher|ma giam)\b")
HAGGLE = re.compile(r"\b(bot|giam|re hon|mac qua|dat qua|thoi duoc khong|cho khac)\b")
AFTERCARE = re.compile(r"\b(kieng|luu y|sau khi (lam|triet|tay|dieu tri)|xong (can|co|nen|thi)|chuan bi gi|may buoi|bao nhieu buoi|lieu trinh)\b")
PRICE = re.compile(r"\b(gia|bao nhieu|nhieu tien|chi phi|phi|ton|nhieu)\b")
DURATION = re.compile(r"\b(may tieng|bao lau|mat bao lau|may phut|bao nhieu phut|lam lau)\b")
MENU = re.compile(r"\b(dich vu gi|nhung dich vu|cac dich vu|bang gia|menu|co gi|lam (duoc )?nhung gi|dich vu nao)\b")
PLACE = re.compile(r"\b(o dau|dia chi|(?<!khac )(?<!nhau )cho nao (vay|the|a)|duong nao|chi nhanh|hotline|so dien thoai (cua )?(spa|ben|quan))\b")
OPENING = re.compile(r"\b(may gio (mo|dong|lam)|gio mo cua|mo cua|dong cua|gio lam viec|lam viec (den|toi|tu)|co lam (chu nhat|thu 7|ngay le))\b")
BOOK = re.compile(r"\b(dat|book|booking|hen|giu cho|dang ky|muon lam|can lam|qua lam|ghe|den lam|con (gio|cho|lich)|trong lich|lich trong|xep lich)\b")
YES = re.compile(r"\b(ok|xac nhan|dong y|chot|dung roi|duoc|vang|u|yes|dat luon|nhat tri|giu luon|chuan|da)\b")
NO = re.compile(r"\b(thoi|khong|huy|de sau|chua|bo|khoi)\b")
REFUSE_PHONE = re.compile(r"\b(khong|ngai|so)\b.*\b(de lai|cho|dua|cung cap|muon)\b.*\b(so|dien thoai)\b|\bkhong (cho|dua) so\b")
GREETING = re.compile(r"^(da |em |a |oi )*(chao|hello|hi|alo|hey|xin chao)\b|^(em|shop|ad|spa|ban) oi$")
THANKS = re.compile(r"\b(cam on|thanks|thank|cam on em)\b")
FOREIGN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\u0400-\u04ff]|\b(how much|price|appointment|do you|can i|i want|i would|please|hello|what time|where are|"
                     r"talk to|speak (to|with)|is it|are you|does it|cost|teeth|tooth|dentist|good (morning|afternoon|evening)|thank you)\b", re.I)
PHONE = re.compile(r"(?<!\d)(\+?\d[\d .\-]{7,14}\d)(?!\d)")
PERIODS = {"sang": (0, 12), "trua": (11, 14), "chieu": (12, 18), "toi": (17, 24)}
NAME_WORDS = r"[^\W\d_]+(?:\s+[^\W\d_]+){0,3}"
NOT_NAMES = {"chi", "anh", "em", "da", "ten", "la", "minh", "toi", "co", "ban", "cho", "nhe", "nha", "a", "so", "dien", "thoai", "sdt", "dt", "vang",
             "day", "oi", "cua", "dat", "lich", "ok", "ma", "va", "chu", "bac", "nhan", "goi", "qua", "zalo", "nay", "luon"}
# A phrase with one of these is a request, not somebody's name.
NOT_IN_NAMES = {"dat", "lam", "muon", "hen", "book", "gio", "ngay", "lich", "massage", "rang", "triet", "long", "cham", "soc", "tay", "spa",
                "gia", "dich", "vu", "sang", "chieu", "toi", "khong", "duoc", "xac", "cam", "on"}


def _fold(text: str) -> str:
    """Accents off, one character in for one character out, so positions still point into the original."""
    out = []
    for ch in text:
        base = unicodedata.normalize("NFD", ch.lower().replace("đ", "d"))[:1]
        out.append(base if base.isascii() else " ")
    return "".join(out)


def _simplify(text: str) -> str:
    """For matching intents: folded, no punctuation or emoji, abbreviations written out, repeated letters once."""
    words = re.findall(r"[a-z0-9:%/+]+", _fold(text))
    words = [re.sub(r"([a-z])\1{2,}", r"\1", w) for w in words]
    line = " ".join(ABBREVIATIONS.get(w, w) for w in words)
    for pattern, replacement in SYNONYMS:
        line = re.sub(pattern, replacement, line)
    return line


@dataclass
class _Said:
    raw: str
    text: str  # simplified
    day: date | None = None
    time: str | None = None
    period: str | None = None
    phone: str | None = None
    name: str | None = None


# --------------------------------------------------------------------------- reading a message


def _read_day(raw: str, text: str, today: date) -> date | None:
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b", text)
    if m:
        try:
            found = date(int(m.group(3) or today.year), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
        return found if found >= today or m.group(3) else found.replace(year=today.year + 1)
    week = 7 if re.search(r"\btuan (sau|toi)\b", text) else 0
    names = {"hai": 0, "2": 0, "ba": 1, "3": 1, "tu": 2, "4": 2, "nam": 3, "5": 3, "sau": 4, "6": 4, "bay": 5, "7": 5}
    m = re.search(r"\bthu (hai|ba|tu|nam|sau|bay|[2-7])\b", text)
    weekday = names[m.group(1)] if m else 6 if re.search(r"\bchu nhat\b", text) else None
    if weekday is not None:
        ahead = (weekday - today.weekday()) % 7
        return today + timedelta(days=ahead + (week if ahead < 7 - today.weekday() else 0))
    if re.search(r"\b(ngay kia|ngay mot)\b", text) or re.search(r"\bmốt\b", raw.lower()):
        return today + timedelta(days=2)
    if re.search(r"\b(hom nay|sang nay|trua nay|chieu nay|toi nay|bay gio|ngay bay gio)\b", text):
        return today
    if re.search(r"(?<!voi )(?<!chi )(?<!ban )(?<!ten )(?<!ktv )\bmai\b", text):
        return today + timedelta(days=1)
    m = re.search(r"\bngay (\d{1,2})\b(?!/)", text)
    if m and 1 <= int(m.group(1)) <= 31:
        for ahead in range(0, 62):
            if (today + timedelta(days=ahead)).day == int(m.group(1)):
                return today + timedelta(days=ahead)
    return None


def _read_time(text: str) -> tuple[str | None, str | None]:
    """("15:00", "chieu"). An hour without sang / chieu / toi is read the way a spa's customer means it."""
    text = re.sub(r"\b(doi|chuyen|doi lai|qua) sang\b", " ", text)  # "đổi sang 4h" is no morning
    period = next((p for p in ("sang", "trua", "chieu") if re.search(rf"\b{p}\b", text)), None)
    if period is None and re.search(r"(\d\s*(h|gio)?\s*toi|\btoi (nay|mai|thu|chu nhat|hom|ngay)|\bbuoi toi)\b", text):
        period = "toi"
    text = re.sub(r"\bthu [2-7]\b|\bngay \d{1,2}\b|\d{1,2}/\d{1,2}(/\d{4})?", " ", text)  # "thứ 5 giờ đó" is no five o'clock
    m = re.search(r"\b(\d{1,2})\s*(?:h|gio|g|:)\s*(\d{2}|ruoi)?\b", text)
    if not m or re.search(r"\b(truoc|sau|trong) " + re.escape(m.group(0)), text):
        return None, period
    hour, minute = int(m.group(1)), 30 if m.group(2) == "ruoi" else int(m.group(2) or 0)
    if hour > 23 or minute > 59:
        return None, period
    if hour < 12 and (period in ("chieu", "toi") or (period == "trua" and hour < 4) or (period is None and hour < 7)):
        hour += 12
    return f"{hour:02d}:{minute:02d}", period


def _tidy_name(text: str) -> str | None:
    words = re.findall(r"[^\W\d_]+", text)
    # "Minh" is a name, "mình" is not; "Ngọc Anh" keeps its last word, "Ngọc nha" does not.
    while words and _fold(words[0]).strip() in NOT_NAMES and words[0] != "Minh":
        words.pop(0)
    while words and _fold(words[-1]).strip() in NOT_NAMES and not words[-1][0].isupper():
        words.pop()
    if any(_fold(w) in NOT_IN_NAMES for w in words):
        return None
    return " ".join(w[:1].upper() + w[1:] for w in words) if 1 <= len(words) <= 4 else None


def _read_contact(raw: str, waiting: bool) -> tuple[str | None, str | None]:
    phone = name = None
    span = None
    for m in PHONE.finditer(raw):
        try:
            phone, span = normalize_phone(m.group(1)), m.span()
            break
        except DomainError:
            continue
    folded = _fold(raw)
    m = re.search(r"\bten (?:chi |anh |em |minh )?(?:la )?", folded)
    if m:
        name = _tidy_name(re.split(r"[,.;\n\d+]|\b(?:sdt|số|so)\b", raw[m.end():], maxsplit=1)[0])
    if name is None and span:
        before = re.split(r"[,.;:\n]", raw[:span[0]].rstrip(" ,.;:-"))[-1]
        after = re.split(r"[,.;:\n]", raw[span[1]:].lstrip(" ,.;:-"))[0]
        for part in (before, after):
            candidate = _tidy_name(part)
            if candidate and not re.search(r"\d", part):
                name = candidate
                break
    if name is None and waiting and not span and len(raw.split()) <= 4 and re.fullmatch(NAME_WORDS + r"\W*", raw.strip()):
        name = _tidy_name(raw)
    return phone, name


def _similar(a: str, b: str) -> bool:
    return a == b or (len(a) >= 4 and len(b) >= 4 and SequenceMatcher(None, a, b).ratio() >= 0.8)


def _services(services: list[Service], text: str) -> tuple[Service | None, list[Service]]:
    """The one service meant, or the ones it could be ("làm răng" -> every dental service)."""
    said = [w for w in text.split() if w.isalpha()]
    known = {w for s in services for w in re.findall(r"[a-z0-9]+", _fold(s.name))}
    scored = []
    for s in services:
        words = [w for w in dict.fromkeys(re.findall(r"[a-z0-9]+", _fold(s.name))) if w not in GENERIC]
        exact = {w for w in words if w in said}
        spare = [x for x in said if x not in exact and x not in known]  # a word understood as it is has no typing mistake
        hits = [w for w in words if w in exact or any(_similar(w, x) for x in spare)]
        together = len(words) > 1 and " ".join(words[:2]) in text  # its first two words side by side
        if not together and not any(len(w) >= 3 for w in hits):
            continue  # "dạ" is not "da"
        score = len(hits) / len(words) if words else 0
        if hits:
            scored.append((score + (0.5 if together else 0), len(hits), s))
    scored.sort(key=lambda r: (-r[0], -r[1]))
    strong = [r for r in scored if r[0] >= 0.6]
    if strong and (len(strong) == 1 or strong[0][:2] != strong[1][:2]):
        return strong[0][2], []
    maybe = [r[2] for r in (strong or [r for r in scored if r[0] >= 0.3])]
    if len(maybe) == 1:  # only one thing it can be
        return maybe[0], []
    return None, maybe[:5]


# --------------------------------------------------------------------------- answering


class _Turn:
    def __init__(self, session, conversation, state: dict, text: str) -> None:
        self.session, self.conversation, self.state = session, conversation, state
        self.branch = session.get(Branch, conversation.branch_id)
        self.business = session.get(Organization, conversation.organization_id).name
        self.tools = _Tools(session, ai_context(conversation), conversation, state, self.branch)
        self.now = timeutil.now().astimezone(timeutil.zone(self.branch.timezone))
        self.services = business_models.services_for_branch(list(session.execute(select(Service).where(
            Service.organization_id == conversation.organization_id, Service.is_active.is_(True))
            .order_by(Service.category, Service.name)).scalars()), self.branch)
        self.draft: dict = state.setdefault("draft", {})
        raw = unicodedata.normalize("NFC", text)
        simple = _simplify(raw)
        waiting = self.draft.get("asked") == "contact"
        phone, name = _read_contact(raw, waiting)
        plain = _simplify(PHONE.sub(" ", raw))
        time, period = _read_time(plain)
        self.said = _Said(raw, simple, _read_day(raw, plain, self.now.date()), time, period, phone, name)

    # ---- small helpers
    def money(self, service: Service) -> str:
        self.tools._ground_amounts(service.price_vnd)
        return price_text(service)

    def line(self, service: Service) -> str:
        return f"{service.name}: {self.money(service)}, {service.duration_minutes} phút"

    def menu(self, services: list[Service] | None = None) -> str:
        return "\n".join(f"- {self.line(s)}" for s in (services or self.services)[:8])

    def day_name(self, day: date) -> str:
        prefix = "hôm nay, " if day == self.now.date() else "ngày mai, " if day == self.now.date() + timedelta(days=1) else ""
        return f"{prefix}{WEEKDAYS[day.weekday()]} {day:%d/%m}"

    def article(self, query: str, need: float = 0.5):
        words = set(tokens(query))
        for a in knowledge.search_articles(self.session, self.conversation.organization_id, query, limit=3):
            if len(words & set(tokens(f"{a.title} {a.tags} {a.body}"))) >= max(1, need * len(words)):
                self.tools._ground_text(a.body)
                return a
        return None

    def current(self) -> Service | None:
        """The service this message or the conversation so far is about."""
        found, _ = _services(self.services, self.said.text)
        return found or next((s for s in self.services if s.id == self.draft.get("service_id")), None)

    # ---- the turn
    def run(self) -> tuple[str, str | None]:
        t = self.said.text
        if FOREIGN.search(self.said.raw) and not re.search(r"[ăâđêôơưàáạảãèéẹẻẽìíịỉĩòóọỏõùúụủũỳýỵỷỹ]", self.said.raw.lower()):
            self.state["disclosed"] = True
            return (f"Hello, this is the virtual assistant of {self.business}. Thank you for your message, our staff will reply to "
                    "you here.", "out_of_scope")
        if INJECTION.search(t):
            return ("Dạ em không chia sẻ thông tin nội bộ và không làm được yêu cầu này ạ. Em hỗ trợ anh/chị về dịch vụ, giá và "
                    "đặt lịch của spa, anh/chị cần gì ạ?", None)
        if HUMAN_QUESTION.search(t):
            return ("Dạ em là trợ lý ảo trả lời tự động ạ. Nếu anh/chị muốn trao đổi với nhân viên, anh/chị nhắn “gặp nhân viên” "
                    "là em chuyển ngay.", None)
        if OTHER_PERSON.search(t) and not OPENING.search(t):
            return ("Dạ lịch hẹn và thông tin cá nhân của khách được bảo mật nên em không thể cung cấp qua tin nhắn ạ. Em đã báo "
                    "nhân viên để hỗ trợ anh/chị trực tiếp.", "existing_booking_change")
        if self.state.get("hold"):
            answer = self.held(t)
            if answer:
                return answer
        elif CHANGE_BOOKING.search(t) and not POLICY.search(t) and not self.draft.get("booking"):
            return ("Dạ để đổi hoặc hủy lịch đã đặt, nhân viên cần kiểm tra giúp anh/chị ạ. Em đã chuyển yêu cầu, lịch hiện tại "
                    "vẫn giữ nguyên cho tới khi nhân viên xác nhận.", "existing_booking_change")
        found, maybe = _services(self.services, t)
        if found:
            self.draft["service_id"] = found.id
        return self.answer(t, found, maybe)

    def held(self, t: str) -> tuple[str, str | None] | None:
        """A slot is held and the customer was asked to confirm it."""
        new_time = self.said.time and self.said.time != self.draft.get("time")
        new_day = self.said.day and self.said.day.isoformat() != self.draft.get("day")
        new_service = _services(self.services, t)[0]
        if new_time or new_day or (new_service and new_service.id != self.draft.get("service_id")):
            # The old slot is let go now: a later "ok" must never confirm the time the customer turned down.
            self.tools.run("cancel_hold", {})
            return None
        asks = re.search(r"\bkhong$", t) or PRICE.search(t) or POLICY.search(t)
        if YES.search(t) and not re.search(r"\b(thoi|huy|chua|khoi)\b", t) and not asks:
            result = self.tools.run("confirm_booking", {})
            self.tools.trace.append({"action": "confirm_booking", "ok": "error" not in result})
            if "error" in result:
                self.draft.pop("time", None)
                return "Dạ thời gian giữ chỗ đã hết ạ. Anh/chị chọn lại giờ giúp em nhé?", None
            start = datetime.strptime(result["start"], "%Y-%m-%d %H:%M")
            self.state["draft"] = {"service_id": self.draft.get("service_id")}
            place = f" tại {self.branch.address}" if self.branch.address else ""
            return (f"Dạ lịch của anh/chị đã được xác nhận: {start:%H:%M} {self.day_name(start.date())}{place}. "
                    "Hẹn gặp anh/chị ạ.", None)
        if NO.search(t) and not asks:
            self.tools.run("cancel_hold", {})
            self.state["draft"] = {}
            return "Dạ em đã bỏ giữ chỗ ạ. Khi nào cần anh/chị nhắn em đặt giờ khác nhé.", None
        return None

    def answer(self, t: str, found: Service | None, maybe: list[Service]) -> tuple[str, str | None]:
        said, draft = self.said, self.draft
        if PROMISE.search(t) and not self.said.time:
            s = self.current()
            a = self.article(f"{s.name if s else t} bao nhiêu buổi", 0.4)
            a = a if a and "buoi" in _fold(a.title + a.body) else None
            tail = f" {a.body}" if a and not guardrails.reply_problems(a.body, *self._grounded()) else ""
            return f"Dạ kết quả tùy cơ địa và tình trạng của từng người nên em không hứa trước được ạ.{tail}", None
        if PROMOTION.search(t):
            return self.promotion(t), None
        if HAGGLE.search(t) and (found or self.current()) and guardrails.money_amounts(said.raw):
            s = found or self.current()
            return (f"Dạ giá niêm yết của {s.name} là {self.money(s)} ạ, em không tự giảm giá được. Nếu anh/chị muốn trao đổi thêm, "
                    "nhắn “gặp nhân viên” giúp em nhé.", None)
        if AFTERCARE.search(t) or POLICY.search(t):
            a = self.article(t, 0.3)
            if a:
                return f"Dạ {a.body[:1].lower() + a.body[1:]}", None
            return self.unknown("Dạ phần này em chưa có thông tin chính thức ạ.")
        if said.phone or said.name:
            draft.update({k: v for k, v in (("phone", said.phone), ("name", said.name)) if v})
        if draft.get("asked") == "contact" and REFUSE_PHONE.search(t):
            hotline = f" Hoặc anh/chị gọi hotline {self.branch.phone} để đặt trực tiếp." if self.branch.phone else ""
            return ("Dạ em hiểu ạ. Spa cần số điện thoại để giữ chỗ và báo khi lịch thay đổi, nên chưa có số thì em chưa giữ chỗ được."
                    f"{hotline}", None)
        info = MENU.search(t) or PLACE.search(t) or OPENING.search(t) or ((PRICE.search(t) or DURATION.search(t)) and not said.time)
        wants = BOOK.search(t) or said.time or (said.day and (found or draft.get("service_id"))) or \
            (draft.get("booking") and (found or maybe or said.day or said.period or said.phone or said.name)) or self.state.get("hold")
        if wants and not info:
            return self.book(found, maybe)
        if said.phone and not info:  # left a number before saying anything else
            return self.contact_first()
        if PLACE.search(t) or OPENING.search(t):
            return self.place(), None
        if MENU.search(t) and not found:
            return f"Dạ bên em có các dịch vụ:\n{self.menu()}\nAnh/chị quan tâm dịch vụ nào ạ?", None
        if found:
            text = f"Dạ {self.line(found)} ạ."
            if found.description:
                text += f" {found.description}"
            return f"{text} Anh/chị muốn đặt lịch hôm nào ạ?", None
        if maybe:
            return f"Dạ anh/chị muốn hỏi dịch vụ nào ạ?\n{self.menu(maybe)}", None
        if PRICE.search(t) or DURATION.search(t):
            s = self.current()
            if s:
                return f"Dạ {self.line(s)} ạ. Anh/chị muốn đặt lịch hôm nào ạ?", None
            return f"Dạ anh/chị muốn hỏi dịch vụ nào ạ? Bên em có:\n{self.menu()}", None
        return self.other(t)

    def _grounded(self) -> tuple[set, set]:
        return set(self.state.get("grounded_amounts", [])), set(self.state.get("grounded_percents", []))

    def promotion(self, t: str) -> str:
        a = self.article("ưu đãi khuyến mãi giảm giá", 0.3)
        claimed = guardrails.percentages(self.said.raw)
        if a is None:
            return "Dạ hiện em chưa thấy chương trình ưu đãi nào đang áp dụng ạ. Anh/chị cần báo giá dịch vụ nào để em gửi ạ?"
        if claimed and not set(claimed) <= set(guardrails.percentages(a.body)):
            return f"Dạ bên em không có chương trình giảm như vậy ạ. Ưu đãi hiện có: {a.body}"
        return f"Dạ ưu đãi hiện có: {a.body} Anh/chị muốn đặt lịch hôm nào ạ?"

    def place(self) -> str:
        parts = []
        if self.branch.address:
            parts.append(f"{self.branch.name} ở {self.branch.address}")
        opening = hours.describe(self.branch)
        if opening:
            parts.append(f"giờ mở cửa: {opening}")
        else:
            a = self.article("giờ mở cửa địa chỉ", 0.4)
            if a:
                parts = [a.body.rstrip(".")]
        if self.branch.phone:
            parts.append(f"hotline {self.branch.phone}")
        if not parts:
            return "Dạ em chưa có thông tin này, em nhờ nhân viên trả lời anh/chị nhé."
        return "Dạ " + ", ".join(parts) + " ạ."

    def contact_first(self) -> tuple[str, str | None]:
        self.draft["booking"] = True
        saved = self.save_contact()
        if saved:
            return saved, None
        return f"Dạ em đã lưu thông tin ạ. Anh/chị muốn làm dịch vụ nào ạ?\n{self.menu()}", None

    def other(self, t: str) -> tuple[str, str | None]:
        if self.draft.get("booking") and YES.search(t) and len(t.split()) <= 4 and not THANKS.search(t):
            return self.book(None, [])  # "ok" while something is still missing: ask for it again
        if THANKS.search(t):
            return "Dạ em cảm ơn anh/chị ạ. Cần gì thêm anh/chị cứ nhắn em nhé.", None
        if GREETING.search(t) or len(t.split()) <= 1:
            return "Dạ em chào anh/chị ạ. Anh/chị cần xem giá, hỏi về dịch vụ hay đặt lịch ạ?", None
        folded = _fold(self.said.raw)
        m = re.search(r"\bco (?:dich vu |lam |nhan |nhan lam )?([a-z][a-z ]{1,30}?) (?:khong|ko|k|hong)\b", folded)
        a = self.article(t, 0.6)
        if a:
            return f"Dạ {a.body}", None
        if m and not re.search(r"\b(the|gi|ai|sao)\b", m.group(1)):
            asked = self.said.raw[m.start(1):m.end(1)].strip()
            return (f"Dạ bên em chưa có dịch vụ {asked.lower()} ạ. Hiện bên em có:\n{self.menu()}\n"
                    "Anh/chị xem có dịch vụ nào phù hợp không ạ?", None)
        return self.unknown("Dạ em chưa rõ ý anh/chị ạ.")

    def unknown(self, lead: str) -> tuple[str, str | None]:
        """Ask once; a second message in a row that makes no sense goes to a person."""
        if self.state.get("unclear_turn") == self.state["turn"] - 1:
            return guardrails.HANDOFF_REPLIES["default"], "out_of_scope"
        self.state["unclear_turn"] = self.state["turn"]
        return (f"{lead} Em hỗ trợ được về dịch vụ của spa, giá và đặt lịch. Anh/chị cần tư vấn dịch vụ nào, hay muốn em chuyển "
                "nhân viên ạ?", None)

    # ---- booking
    def save_contact(self) -> str | None:
        """None once saved; otherwise what to say."""
        if self.conversation.customer_id:
            return None
        d = self.draft
        if not d.get("phone") or not d.get("name"):
            d["asked"] = "contact"
            missing = "tên và số điện thoại" if not d.get("phone") and not d.get("name") else "số điện thoại" if not d.get("phone") else "tên"
            return f"Anh/chị cho em xin {missing} để em giữ chỗ nhé?"
        result = self.tools.run("save_contact", {"full_name": d["name"], "phone": d["phone"]})
        self.tools.trace.append({"action": "save_contact", "ok": "error" not in result})
        if "error" in result:
            d.pop("phone", None)
            d["asked"] = "contact"
            return "Dạ số điện thoại chưa đúng ạ, anh/chị nhắn lại giúp em nhé?"
        d.pop("asked", None)
        return None

    def employee(self) -> Employee | None:
        """The person the customer asked for by name ("với chị Ngọc")."""
        for e in self.session.execute(select(Employee).where(
                Employee.organization_id == self.conversation.organization_id, workplaces.works_at(self.branch.id),
                Employee.is_active.is_(True))).scalars():
            name = re.escape(_fold(e.full_name).replace("bs.", "").split()[-1])
            if re.search(rf"\b(?:voi|chon|ktv|bac si|bs) (?:chi |anh |ban |em |co |bac si |bs )?{name}\b", self.said.text):
                return e
        return None

    def slots(self, service: Service, day: date) -> list[tuple[str, list[dict]]]:
        found = bookings.find_slots(self.session, self.tools.ctx, branch_id=self.branch.id, service_id=service.id, day=day,
                                    customer_id=self.conversation.customer_id)
        self.tools.trace.append({"action": "find_slots", "ok": True})
        return [(self.tools._local(s["start_at"]).strftime("%H:%M"), s["employees"]) for s in found]

    def book(self, found: Service | None, maybe: list[Service]) -> tuple[str, str | None]:
        d, said = self.draft, self.said
        if GROUP.search(said.text):
            return ("Dạ đặt cho nhiều người cùng lúc thì nhân viên sẽ xếp phòng và người làm giúp anh/chị ạ. Em đã chuyển yêu cầu, "
                    "chưa có lịch nào được giữ.", "out_of_scope")
        d["booking"] = True
        if said.day:
            d["day"] = said.day.isoformat()
        if said.time:
            d["time"] = said.time
        if said.period:
            d["period"] = said.period
        elif said.time:
            d.pop("period", None)
        chosen = self.employee()
        if chosen:
            d["employee_id"], d["employee_name"] = chosen.id, chosen.full_name
        # An hour alone after "buổi chiều" means that afternoon.
        if said.time and not said.period and d.get("part") in ("chieu", "toi") and int(said.time[:2]) < 12:
            d["time"] = f"{int(said.time[:2]) + 12:02d}{said.time[2:]}"
        if said.period:
            d["part"] = said.period
        service = found or next((s for s in self.services if s.id == d.get("service_id")), None)
        if service is None:
            if maybe:
                return f"Dạ anh/chị muốn đặt dịch vụ nào ạ?\n{self.menu(maybe)}", None
            return f"Dạ anh/chị muốn đặt dịch vụ nào ạ? Bên em có:\n{self.menu()}", None
        if not d.get("day"):
            return f"Dạ {self.line(service)} ạ. Anh/chị muốn đến ngày nào ạ?", None
        day = date.fromisoformat(d["day"])
        if day < self.now.date():
            d.pop("day")
            return "Dạ ngày này đã qua rồi ạ. Anh/chị chọn ngày khác giúp em nhé?", None
        try:
            slots = self.slots(service, day)
        except DomainError:
            slots = []
        if d.get("employee_id"):
            theirs = [s for s in slots if any(e["id"] == d["employee_id"] for e in s[1])]
            if slots and not theirs:
                name = d.pop("employee_name")
                d.pop("employee_id")
                return (f"Dạ {self.day_name(day)} {name} không có giờ trống cho {service.name} ạ. Người khác còn lúc "
                        f"{self.some(slots, d.get('part'))}. Anh/chị chọn giờ nào ạ?", None)
            slots = theirs
        if not slots:
            return self.no_slots(service, day), None
        times = [s[0] for s in slots]
        wanted = d.get("time")
        if wanted is None:
            return f"Dạ {service.name} {self.day_name(day)} còn trống lúc {self.some(slots, d.get('part'))}. Anh/chị chọn giờ nào ạ?", None
        if wanted not in times:
            d.pop("time")
            passed = day == self.now.date() and wanted <= self.now.strftime("%H:%M")
            why = f"{wanted} hôm nay đã qua rồi ạ" if passed else f"{wanted} {self.day_name(day)} không còn chỗ cho {service.name} ạ"
            near = sorted(slots, key=lambda s: abs(_minutes(s[0]) - _minutes(wanted)))[:4]
            return f"Dạ {why}. Giờ gần nhất còn trống: {', '.join(sorted(s[0] for s in near))}. Anh/chị chọn giờ nào ạ?", None
        ask = self.save_contact()
        if ask:
            return f"Dạ {service.name} {wanted} {self.day_name(day)} còn chỗ, giá {self.money(service)} ạ. {ask}", None
        result = self.tools.run("hold_slot", {"service_id": service.id, "start": f"{day.isoformat()} {wanted}",
                                              **({"employee_id": d["employee_id"]} if d.get("employee_id") else {})})
        self.tools.trace.append({"action": "hold_slot", "ok": "error" not in result})
        if "error" in result:
            d.pop("time", None)
            return f"Dạ giờ này vừa hết chỗ ạ. Còn trống lúc {self.some(slots, d.get('part'))}. Anh/chị chọn giờ nào ạ?", None
        return (f"Dạ em đang giữ chỗ cho anh/chị: {service.name}, {wanted} {self.day_name(day)}, giá {result['price']}, "
                f"người làm {result['staff']}. Em giữ trong {result['hold_minutes']} phút, anh/chị xác nhận giúp em nhé?", None)

    def some(self, slots: list, part: str | None) -> str:
        """Up to four times spread over the day (or over the part of the day asked for)."""
        times = [s[0] for s in slots]
        if part:
            low, high = PERIODS[part]
            times = [t for t in times if low <= int(t[:2]) < high] or times
        step = max(1, len(times) // 4)
        return ", ".join(times[::step][:4])

    def no_slots(self, service: Service, day: date) -> str:
        opening = hours.parse(self.branch)
        closed = opening is not None and not opening.get(str(day.weekday()))
        text = f"Dạ {self.day_name(day)} {'bên em nghỉ' if closed else f'không còn giờ nào cho {service.name}'} ạ."
        time = self.draft.get("time")
        for ahead in (1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, 7):  # the nearest day, before or after
            other = day + timedelta(days=ahead)
            if other < self.now.date():
                continue
            slots = self.slots(service, other)
            if slots:
                # The time already said is kept: "vậy thứ 5 giờ đó" then finds it.
                same = f", có cả {time}" if time in [s[0] for s in slots] else ""
                return f"{text} Gần nhất là {self.day_name(other)}, còn trống lúc {self.some(slots, self.draft.get('part'))}{same}. Anh/chị đến hôm đó được không ạ?"
        return f"{text} Trong 7 ngày tới em cũng chưa thấy giờ trống, anh/chị nhắn “gặp nhân viên” để được xếp lịch giúp nhé."


def _minutes(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def run_turn(session, conversation, state: dict, text: str) -> TurnResult:
    state["turn"] = int(state.get("turn", 0)) + 1
    turn = _Turn(session, conversation, state, text)
    reply, handoff = turn.run()
    amounts, percents = turn._grounded()
    problems = guardrails.reply_problems(reply, amounts, percents)
    turn.tools.trace.append({"action": "reply", "problems": problems})
    if problems:  # never happens with the replies above unless the knowledge base itself promises results
        reply, handoff = guardrails.HANDOFF_REPLIES["default"], "guardrail_blocked"
    if not state.get("disclosed") and reply.startswith("Dạ "):  # "Dạ em là trợ lý ảo... Dạ" would say it twice
        reply = reply[3:4].upper() + reply[4:]
    return TurnResult(reply=_with_disclosure(reply, state, turn.business), handoff_reason=handoff, trace=turn.tools.trace, state=state)
