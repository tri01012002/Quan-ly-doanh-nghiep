"""Small Vietnamese-aware keyword search (diacritics-insensitive), used for services and FAQ.

Good enough for a catalog of tens to hundreds of entries. Swap for the interview
project's embedding RAG (``rag/``) once the knowledge base grows to documents.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Callable, Iterable
from typing import TypeVar

T = TypeVar("T")

_STOPWORDS = {
    "la", "co", "khong", "cho", "em", "anh", "chi", "minh", "toi", "ban", "a", "ah", "oi", "nha", "nhe", "vay",
    "the", "nao", "gi", "bao", "nhieu", "voi", "va", "cua", "o", "duoc", "muon", "hoi", "xin", "can", "lam",
    "ko", "k", "dc", "di", "roi", "thi", "ma", "nay", "do", "mot", "nhung", "cac",
}


def fold(text: str) -> str:
    """Lowercase and strip Vietnamese diacritics: 'Triệt lông' -> 'triet long'."""
    text = text.lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", fold(text)) if t not in _STOPWORDS]


def rank(query: str, items: Iterable[T], text_of: Callable[[T], str], limit: int = 5) -> list[T]:
    """Rank by matched query terms (rarer terms weigh more) plus matched adjacent word pairs."""
    items = list(items)
    q = tokens(query)
    if not q or not items:
        return []
    docs = [tokens(text_of(item)) for item in items]
    sets = [set(d) for d in docs]
    pairs = [set(zip(d, d[1:])) for d in docs]
    q_pairs = set(zip(q, q[1:]))
    n = len(items)
    idf = {t: math.log(1 + n / (1 + sum(t in s for s in sets))) for t in set(q)}
    scored = []
    for index, item in enumerate(items):
        score = sum(idf[t] for t in set(q) if t in sets[index])
        score += 0.5 * len(q_pairs & pairs[index])
        if score > 0:
            scored.append((score, index, item))
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [item for _, _, item in scored[:limit]]
