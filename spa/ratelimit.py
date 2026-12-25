"""In-process counters for public pages that look things up by a code in the address.

Codes are random and long, so guessing one is already impractical; this caps how fast one address can try:
after PUBLIC_LOOKUP_MAX_MISSES_PER_10_MIN unknown codes in 10 minutes the address gets 429 until the
window passes. Kept in this process's memory (enough for one API process; use Redis with several).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from spa.config import settings
from spa.errors import TooManyRequests

WINDOW_SECONDS = 600
_MAX_KEYS = 10_000


class MissCounter:
    def __init__(self, name: str, limit: int | None = None):
        self.name = name
        self.limit = limit  # None: PUBLIC_LOOKUP_MAX_MISSES_PER_10_MIN
        self._misses: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _trim(self, key: str, now: float) -> deque[float]:
        history = self._misses[key]
        while history and now - history[0] > WINDOW_SECONDS:
            history.popleft()
        return history

    def check(self, key: str | None) -> None:
        """Raise 429 when this address has missed too often."""
        key = key or "unknown"
        with self._lock:
            if len(self._trim(key, time.monotonic())) >= (self.limit or settings.PUBLIC_LOOKUP_MAX_MISSES_PER_10_MIN):
                raise TooManyRequests("Too many wrong codes, please wait a few minutes", code="too_many_attempts")

    def miss(self, key: str | None) -> None:
        key = key or "unknown"
        now = time.monotonic()
        with self._lock:
            self._trim(key, now).append(now)
            if len(self._misses) > _MAX_KEYS:  # drop idle addresses so memory stays bounded
                for stale in [k for k, v in self._misses.items() if not v or now - v[-1] > WINDOW_SECONDS]:
                    del self._misses[stale]

    def reset(self) -> None:
        with self._lock:
            self._misses.clear()


invoice_lookup = MissCounter("invoice_lookup")
feedback_lookup = MissCounter("feedback_lookup")
landing_lookup = MissCounter("landing_lookup")
# Forms sent from landing pages: each one counts (a family or an office behind one address still gets through).
landing_forms = MissCounter("landing_forms", limit=8)
