"""Opening hours of a branch, stored as JSON {"0": [["08:00", "12:00"], ["13:30", "20:00"]], ..., "6": []}: Monday is 0,
an empty list is closed.

Not entered: always "open", so only the staff's shifts limit bookings, as before.
"""

from __future__ import annotations

import json
import re
from datetime import datetime

from spa import timeutil
from spa.errors import InvalidRequest
from spa.models import Branch

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$|^24:00$")
DAYS = ("Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật")
DAYS_ABROAD = {  # and the word for "closed"
    "en": (("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"), "closed"),
    "ko": (("월", "화", "수", "목", "금", "토", "일"), "휴무"),
    "zh": (("周一", "周二", "周三", "周四", "周五", "周六", "周日"), "休息"),
    "ja": (("月", "火", "水", "木", "金", "土", "日"), "休診"),
    "ru": (("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"), "выходной"),
}


def clean(raw: dict | None) -> str | None:
    if raw is None:
        return None
    result = {}
    for day in range(7):
        spans = raw.get(str(day)) or []
        previous = ""
        for span in spans:
            if not (isinstance(span, list | tuple) and len(span) == 2 and all(isinstance(t, str) and HHMM.match(t) for t in span)
                    and span[0] < span[1] and span[0] >= previous):
                raise InvalidRequest("Opening hours are pairs like 08:00 - 20:00, in order", code="invalid_opening_hours",
                                     details={"day": DAYS[day]})
            previous = span[1]
        result[str(day)] = [list(span) for span in spans]
    return json.dumps(result) if any(result.values()) else None


def parse(branch: Branch) -> dict[str, list[list[str]]] | None:
    return json.loads(branch.opening_hours) if branch.opening_hours else None


def is_open(branch: Branch, start: datetime, end: datetime | None = None) -> bool:
    """The whole visit fits in one of that day's spans (nobody is booked across the lunch break)."""
    hours = parse(branch)
    if hours is None:
        return True
    zone = timeutil.zone(branch.timezone)
    local, local_end = start.astimezone(zone), (end or start).astimezone(zone)
    first, last = local.strftime("%H:%M"), local_end.strftime("%H:%M")
    if local_end.date() != local.date():
        if (local_end.date() - local.date()).days != 1 or last != "00:00":
            return False
        last = "24:00"  # ends exactly at midnight
    return any(a <= first and last <= b for a, b in hours.get(str(local.weekday()), []))


def describe(branch: Branch, lang: str = "vi") -> str | None:
    """"Thứ 2 - Thứ 7: 08:00–20:00; Chủ nhật: nghỉ", for the chat, the public pages and reports. In the visitor's language on the websites."""
    hours = parse(branch)
    if hours is None:
        return None
    days, closed = DAYS_ABROAD.get(lang, (DAYS, "nghỉ"))
    texts = [", ".join(f"{a}–{b}" for a, b in hours[str(d)]) or closed for d in range(7)]
    parts, start = [], 0
    for day in range(1, 8):
        if day == 7 or texts[day] != texts[start]:
            name = days[start] if day - 1 == start else f"{days[start]} - {days[day - 1]}"
            parts.append(f"{name}: {texts[start]}")
            start = day
    return "; ".join(parts)
