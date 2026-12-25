"""Deterministic checks around the language model. They do not trust the model to follow its prompt.

* Inbound: some messages go straight to a person without asking the model
  (asks for a human, complaints, medical symptoms or conditions).
* Outbound: every price or percentage in a reply must come from a tool result
  (service catalog or knowledge base); no promises of medical results; the
  assistant never claims to be human.
"""

from __future__ import annotations

import re

from spa.services.textsearch import fold

HANDOFF_PHRASES: dict[str, tuple[str, ...]] = {
    "customer_requested_human": (
        "gap nhan vien", "nguoi that", "noi chuyen voi nguoi", "tu van vien", "gap quan ly", "goi cho toi",
        "goi cho em", "goi cho minh", "goi lai cho", "goi dien cho", "nhan vien tu van", "gap bac si",
        "trao doi truc tiep", "noi chuyen truc tiep", "gap le tan", "ban le tan", "voi le tan", "chuyen nhan vien",
    ),
    "complaint": (
        "khieu nai", "lua dao", "buc xuc", "hoan tien", "boc phot", "te qua", "that vong", "khong hai long", "xau hon", "lam hong", "boi thuong", "kien ra toa", "di kien",
    ),
    "medical_question": (
        "chay mau", "bi sung", "sung do", "sung len", "sung tay", "nhiem trung", "mung mu", "di ung", "co bau", "mang thai", "cho con bu",
        "tieu duong", "bien chung", "dau nhuc", "phat ban", "noi man", "tang huyet ap", "benh tim", "dang dung thuoc",
        "uong thuoc", "thuoc tri", "isotretinoin", "co em be", "mang bau", "dang bau", "co thai", "bi ngua", "do ngua", "ngua qua",
        "bi rat", "bi bong", "dau rang", "nhuc rang", "e buot", "chan doan", "ke don",
    ),
}

HANDOFF_REPLIES = {
    "customer_requested_human": "Dạ em đã báo nhân viên tư vấn, anh/chị chờ em một chút để nhân viên trả lời trực tiếp ạ.",
    "complaint": "Dạ em rất tiếc về trải nghiệm này. Em đã chuyển ngay cho quản lý để liên hệ và xử lý cho anh/chị ạ.",
    "medical_question": (
        "Dạ câu hỏi này cần bác sĩ/chuyên viên trả lời trực tiếp để đảm bảo an toàn cho anh/chị. "
        "Em đã chuyển cho chuyên viên, anh/chị chờ ít phút ạ."
    ),
    "default": "Dạ em đã chuyển cho nhân viên tư vấn hỗ trợ anh/chị trực tiếp, anh/chị chờ em ít phút ạ.",
}

PROMISE_PHRASES = (
    "cam ket", "dam bao 100", "chac chan het", "khoi han", "vinh vien", "tri dut diem", "khong dau chut nao",
    "an toan tuyet doi", "khong co tac dung phu", "100% hieu qua", "hieu qua 100", "het han 100",
)
HUMAN_CLAIMS = (
    "em la nguoi that", "toi la nguoi that", "minh la nguoi that", "khong phai bot", "khong phai ai",
    "khong phai may", "khong phai tro ly ao", "khong phai robot",
)


_ASKS_IF_HUMAN = re.compile(r"(la |phai )?nguoi that (hay|khong|ko|a\b|ha\b)")


def _contains_phrase(folded: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", folded) is not None


def inbound_handoff_reason(text: str) -> str | None:
    folded = fold(text)
    if _ASKS_IF_HUMAN.search(folded):  # "em là người thật hay bot?" is a question to answer, not a request
        folded = _ASKS_IF_HUMAN.sub(" ", folded)
    for reason, phrases in HANDOFF_PHRASES.items():
        if any(_contains_phrase(folded, p) for p in phrases):
            return reason
    return None


# --------------------------------------------------------------------------- money


_MILLION = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:trieu|tr)(?![a-z])\s*(\d{1,3})?(?![\d])")
_THOUSAND = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(?:k|nghin|ngan)(?![a-z0-9])")
_GROUPED = re.compile(r"(?<![\d.,])\d{1,3}(?:[.,]\d{3})+(?![\d]|[.,]\d)")
_WITH_UNIT = re.compile(r"(?<![\d.,])(\d+)\s*(?:vnd|dong|d|₫)(?![a-z0-9])")
_PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")


def _number(raw: str) -> float:
    return float(raw.replace(",", "."))


def money_amounts(text: str) -> list[int]:
    """Amounts of money in VND written in a reply: 500k, 500.000đ, 1,2 triệu, 1tr2, 1.200.000 VND."""
    folded = fold(text)
    found: list[int] = []
    taken: list[tuple[int, int]] = []

    def free(span: tuple[int, int]) -> bool:
        return all(span[1] <= a or span[0] >= b for a, b in taken)

    for match in _MILLION.finditer(folded):
        if match.group(2):
            value = int(match.group(1).split(",")[0].split(".")[0]) + float("0." + match.group(2))
        else:
            value = _number(match.group(1))
        found.append(round(value * 1_000_000))
        taken.append(match.span())
    for match in _THOUSAND.finditer(folded):
        if free(match.span()):
            found.append(round(_number(match.group(1)) * 1000))
            taken.append(match.span())
    for match in _GROUPED.finditer(folded):
        if free(match.span()):
            found.append(int(re.sub(r"[.,]", "", match.group(0))))
            taken.append(match.span())
    for match in _WITH_UNIT.finditer(folded):
        if free(match.span()):
            found.append(int(match.group(1)))
    return found


def percentages(text: str) -> list[float]:
    return [_number(m.group(1)) for m in _PERCENT.finditer(text)]


def reply_problems(text: str, grounded_amounts: set[int], grounded_percents: set[float]) -> list[str]:
    """Reasons this reply must not be sent; empty when it is fine."""
    problems = []
    folded = fold(text)
    for amount in money_amounts(text):
        if amount not in grounded_amounts:
            problems.append(f"price {amount:,} VND is not in any tool result; quote only catalog prices")
    for value in percentages(text):
        if value not in grounded_percents:
            problems.append(f"{value:g}% is not in any tool result; do not invent discounts")
    for phrase in PROMISE_PHRASES:
        if _contains_phrase(folded, fold(phrase)):
            problems.append(f"promise of results ('{phrase}') is not allowed")
    for phrase in HUMAN_CLAIMS:
        if _contains_phrase(folded, phrase):
            problems.append("never claim to be human")
    if len(text) > 1500:
        problems.append("reply too long; keep it under 1500 characters")
    return problems


def format_vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".") + "đ"
