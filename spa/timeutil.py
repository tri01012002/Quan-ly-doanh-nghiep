"""Clock and timezone helpers. All stored times are UTC; days are branch-local."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_clock: Callable[[], datetime] = lambda: datetime.now(UTC)  # noqa: E731


def now() -> datetime:
    value = _clock()
    if value.tzinfo is None:
        raise ValueError("clock must return an aware datetime")
    return value.astimezone(UTC)


def set_clock(clock: Callable[[], datetime] | None) -> None:
    """Override the clock (tests). Pass None to restore the real clock."""
    global _clock
    _clock = clock or (lambda: datetime.now(UTC))


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"unknown timezone: {name}") from exc


def require_aware(value: datetime, field: str = "datetime") -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone offset")
    return value.astimezone(UTC)


def day_bounds(day: date, tz_name: str) -> tuple[datetime, datetime]:
    """UTC [start, end) of a branch-local calendar day."""
    tz = zone(tz_name)
    start = datetime.combine(day, time.min, tzinfo=tz)
    return start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC)


def range_bounds(start_day: date, end_day: date, tz_name: str) -> tuple[datetime, datetime]:
    """UTC [start, end) covering branch-local days start_day..end_day inclusive."""
    if end_day < start_day:
        raise ValueError("end date is before start date")
    start, _ = day_bounds(start_day, tz_name)
    _, end = day_bounds(end_day, tz_name)
    return start, end


def overlap_minutes(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> int:
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    return max(0, int((end - start).total_seconds() // 60))


def local_today(tz_name: str) -> date:
    """Today's date on the branch's wall calendar (respects the test clock)."""
    return now().astimezone(zone(tz_name)).date()
