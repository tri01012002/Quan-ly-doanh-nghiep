"""Opening hours of a branch: stored as JSON {"0": ["08:00", "20:00"], ..., "6": null} (0 = Monday, null = closed).

Not set: always "open", so only the staff's shifts limit bookings, as before.
"""

from __future__ import annotations

import json
import re
from datetime import datetime

from spa import timeutil
from spa.errors import InvalidRequest
from spa.models import Branch

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")


def clean(raw: dict | None) -> str | None:
    if not raw:
        return None
    out = {}
    for day in range(7):
        value = raw.get(str(day))
        if value is None:
            out[str(day)] = None
            continue
        if not isinstance(value, list) or len(value) != 2 or not all(isinstance(v, str) and HHMM.match(v) for v in value) \
                or value[0] >= value[1]:
            raise InvalidRequest("Opening time must be before closing time", code="invalid_opening_hours",
                                 details={"day": DAYS[day]})
        out[str(day)] = value
    if not any(out.values()):
        raise InvalidRequest("Open at least one day", code="invalid_opening_hours")
    return json.dumps(out)


def parse(branch: Branch) -> dict[str, list[str] | None] | None:
    return json.loads(branch.opening_hours) if branch.opening_hours else None


def is_open(branch: Branch, start: datetime, end: datetime | None = None) -> bool:
    """The whole visit fits in one day's opening hours."""
    hours = parse(branch)
    if hours is None:
        return True
    zone = timeutil.zone(branch.timezone)
    local, local_end = start.astimezone(zone), (end or start).astimezone(zone)
    today = hours.get(str(local.weekday()))
    if not today or local_end.date() != local.date():
        return False
    return today[0] <= local.strftime("%H:%M") and local_end.strftime("%H:%M") <= today[1]


def describe(branch: Branch) -> str | None:
    """"Thứ Hai - Thứ Bảy 08:00-20:00, Chủ Nhật nghỉ" for the chat, the website and messages."""
    hours = parse(branch)
    if hours is None:
        return None
    parts, start = [], 0
    for day in range(1, 8):
        if day == 7 or hours[str(day)] != hours[str(start)]:
            name = DAYS[start] if day - start == 1 else f"{DAYS[start]} - {DAYS[day - 1]}"
            value = hours[str(start)]
            parts.append(f"{name} " + (f"{value[0]}-{value[1]}" if value else "nghỉ"))
            start = day
    return ", ".join(parts)
