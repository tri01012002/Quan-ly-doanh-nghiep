"""A call summary made without a language model: only sentences that were really said, sorted by what they are about.

Every line is copied from the transcript, so nothing can be added to it. What was not heard is listed as not heard, and
what the transcript leaves doubtful (an amount outside the price list, "chắc", "hình như") is marked for a person to
check. Staff correct the result like any other summary.
"""

from __future__ import annotations

import re

from spa.ai import guardrails
from spa.services.textsearch import fold

WORRY = re.compile(r"\b(sợ|lo lắng|hơi lo|đắt quá|mắc quá|cao quá|có đau|có hại|suy nghĩ|chưa chắc|chưa quyết|bận)\b")
TOPICS = (
    ("Khách cần", re.compile(r"\b(muon|can|quan tam|hoi|tu van|dang tim|bi (dau|nam|mun|xin)|dinh lam)\b")),
    ("Giá đã nói", None),  # any sentence with an amount or a percentage
    ("Lịch hẹn", re.compile(r"\b(hen|dat lich|giu cho|\d{1,2} ?(h|gio)\b|sang mai|chieu mai|ngay mai|thu (hai|ba|tu|nam|sau|bay|[2-7])|chu nhat|cuoi tuan)\b")),
    ("Băn khoăn", WORRY),  # with its accents: "sợ" is not "số"
    ("Kết quả", re.compile(r"\b(dong y|chot|xac nhan|goi lai|khong (can|co nhu cau|quan tam)|cam on|hen gap)\b")),
)
DOUBT = re.compile(r"\b(chac la|hinh nhu|khoang|nghe khong ro|khong nho|co the|de (em|minh|chi|anh) xem)\b")
PHONE = re.compile(r"(?<!\d)0\d{9}(?!\d)")


def sentences(transcript: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+|\n+", transcript or "")
    return [" ".join(p.split()) for p in parts if len(p.split()) >= 3]


def summarize(transcript: str, prices: set[int]) -> str:
    """Plain text, one topic per line. Empty when there is nothing to go on."""
    said = sentences(transcript)
    if not said:
        return ""
    used: set[int] = set()
    lines, missing, doubts = [], [], []
    for label, pattern in TOPICS:
        found = []
        for i, sentence in enumerate(said):
            folded = fold(sentence)
            hit = bool(guardrails.money_amounts(sentence) or guardrails.percentages(sentence)) if pattern is None else \
                pattern.search(sentence.lower() if pattern is WORRY else folded)
            if hit and i not in used:
                found.append(i)
        if label == "Kết quả":
            found = found[-2:]  # how it ended
        found = found[:2]
        used.update(found)
        if found:
            lines.append(f"{label}: " + " / ".join(f"“{said[i]}”" for i in found))
        else:
            missing.append(label.lower())
    for sentence in said:
        strange = [a for a in guardrails.money_amounts(sentence) if a >= 10_000 and a not in prices]
        if strange:
            doubts.append(f"“{sentence}” (số tiền không có trong bảng giá)")
        elif DOUBT.search(fold(sentence)):
            doubts.append(f"“{sentence}”")
    phones = list(dict.fromkeys(PHONE.findall(re.sub(r"(?<=\d)[ .](?=\d)", "", transcript))))
    if phones:
        lines.append("Số điện thoại nghe được: " + ", ".join(phones))
    if doubts:
        lines.append("Cần kiểm tra lại: " + " / ".join(doubts[:3]))
    if missing:
        lines.append("Không nghe thấy: " + ", ".join(missing))
    return "\n".join(lines)
