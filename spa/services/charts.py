"""Per-trade charts on service records (phase 13).

Each service record may carry one small chart for its trade, so a doctor or technician fills a few taps instead of
free text, and the next visit can see the trend:

* dental: the teeth touched at this visit (FDI numbers, adult 11-48 and milk teeth 51-85), each with a state and the
  surfaces involved. The customer's tooth chart is the latest state of every tooth over all dental records.
* therapy: pain before and after (0-10), the body areas worked on, the pressure used.
* aesthetic: skin type, Fitzpatrick type and how strong each concern is (1-5).

Charts are health data: stored encrypted with the record and read by the same people as the record.
"""

from __future__ import annotations

import json

from spa.errors import InvalidRequest

ADULT_TEETH = tuple(f"{q}{n}" for q in (1, 2, 3, 4) for n in range(1, 9))
MILK_TEETH = tuple(f"{q}{n}" for q in (5, 6, 7, 8) for n in range(1, 6))
TEETH = ADULT_TEETH + MILK_TEETH
TOOTH_STATES = {
    "sound": "Bình thường", "caries": "Sâu", "filled": "Đã trám", "root_canal": "Đã chữa tủy", "crown": "Bọc sứ",
    "veneer": "Mặt dán sứ", "bridge": "Cầu răng", "implant": "Implant", "missing": "Mất răng", "extract": "Cần nhổ",
    "watch": "Theo dõi",
}
SURFACES = "MODBL"  # gần (mesial), nhai (occlusal), xa (distal), ngoài (buccal), trong (lingual)

BODY_AREAS = {
    "head": "Đầu", "neck": "Cổ", "shoulders": "Vai", "upper_back": "Lưng trên", "lower_back": "Thắt lưng",
    "arms": "Tay", "hands": "Bàn tay", "hips": "Hông", "thighs": "Đùi", "knees": "Gối", "calves": "Bắp chân",
    "feet": "Bàn chân",
}
PRESSURES = {"light": "Nhẹ", "medium": "Vừa", "firm": "Mạnh"}

SKIN_TYPES = {"normal": "Thường", "dry": "Khô", "oily": "Dầu", "combination": "Hỗn hợp", "sensitive": "Nhạy cảm"}
SKIN_CONCERNS = {
    "acne": "Mụn", "pigmentation": "Nám, tàn nhang", "wrinkles": "Nếp nhăn", "pores": "Lỗ chân lông",
    "redness": "Đỏ, kích ứng", "scars": "Sẹo", "dehydration": "Thiếu nước", "sagging": "Chảy xệ",
}

NOTE_LIMIT = 300


def _bad(message: str, field: str):
    return InvalidRequest(message, code="record_chart", details={"field": field})


def _int(value, low: int, high: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise _bad(f"{field} must be a whole number from {low} to {high}", field)
    return value


def _note(value, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value.strip()) > NOTE_LIMIT:
        raise _bad(f"Note up to {NOTE_LIMIT} characters", field)
    return value.strip() or None


def _keys(value, allowed: dict, field: str) -> list[str]:
    if not isinstance(value, list) or any(v not in allowed for v in value):
        raise _bad("Unknown value", field)
    return [k for k in allowed if k in value]  # fixed order, no duplicates


def _dental(chart: dict) -> dict:
    teeth = chart.get("teeth")
    if not isinstance(teeth, dict) or not teeth:
        raise _bad("Mark at least one tooth", "teeth")
    out = {}
    for number, entry in teeth.items():
        number = str(number)
        if number not in TEETH:
            raise _bad("Tooth numbers follow FDI: 11-48, milk teeth 51-85", f"teeth.{number}")
        if not isinstance(entry, dict) or entry.get("state") not in TOOTH_STATES:
            raise _bad("Unknown tooth state", f"teeth.{number}.state")
        surfaces = entry.get("surfaces") or ""
        if not isinstance(surfaces, str) or any(s not in SURFACES for s in surfaces.upper()):
            raise _bad("Surfaces are letters from M, O, D, B, L", f"teeth.{number}.surfaces")
        item = {"state": entry["state"]}
        surfaces = "".join(s for s in SURFACES if s in surfaces.upper())
        if surfaces:
            item["surfaces"] = surfaces
        note = _note(entry.get("note"), f"teeth.{number}.note")
        if note:
            item["note"] = note
        out[number] = item
    return {"teeth": dict(sorted(out.items(), key=lambda kv: TEETH.index(kv[0])))}


def _therapy(chart: dict) -> dict:
    out = {}
    for key in ("pain_before", "pain_after"):
        if chart.get(key) is not None:
            out[key] = _int(chart[key], 0, 10, key)
    if chart.get("areas") is not None:
        areas = _keys(chart["areas"], BODY_AREAS, "areas")
        if areas:
            out["areas"] = areas
    if chart.get("pressure") is not None:
        if chart["pressure"] not in PRESSURES:
            raise _bad("Unknown pressure", "pressure")
        out["pressure"] = chart["pressure"]
    if not out:
        raise _bad("Fill the pain scale or the areas", "pain_before")
    return out


def _aesthetic(chart: dict) -> dict:
    out = {}
    if chart.get("skin_type") is not None:
        if chart["skin_type"] not in SKIN_TYPES:
            raise _bad("Unknown skin type", "skin_type")
        out["skin_type"] = chart["skin_type"]
    if chart.get("fitzpatrick") is not None:
        out["fitzpatrick"] = _int(chart["fitzpatrick"], 1, 6, "fitzpatrick")
    concerns = chart.get("concerns")
    if concerns is not None:
        if not isinstance(concerns, dict) or any(k not in SKIN_CONCERNS for k in concerns):
            raise _bad("Unknown skin concern", "concerns")
        picked = {k: _int(concerns[k], 1, 5, f"concerns.{k}") for k in SKIN_CONCERNS if k in concerns}
        if picked:
            out["concerns"] = picked
    if not out:
        raise _bad("Fill the skin type or a concern", "skin_type")
    return out


VALIDATORS = {"dental": _dental, "therapy": _therapy, "aesthetic": _aesthetic}


def clean(category: str, chart) -> str | None:
    """Check a chart against its record's trade and return the JSON to store (None for no chart)."""
    if chart is None or chart == {}:
        return None
    if category not in VALIDATORS:
        raise _bad("This kind of record has no chart", "chart")
    if not isinstance(chart, dict):
        raise _bad("Chart must be an object", "chart")
    return json.dumps(VALIDATORS[category](chart), ensure_ascii=False, separators=(",", ":"))


def load(stored: str | None) -> dict | None:
    return json.loads(stored) if stored else None


def options() -> dict:
    """Labels for the forms, so the screen and the server use one list."""
    return {
        "teeth": {"adult": list(ADULT_TEETH), "milk": list(MILK_TEETH)},
        "tooth_states": TOOTH_STATES, "surfaces": list(SURFACES),
        "body_areas": BODY_AREAS, "pressures": PRESSURES,
        "skin_types": SKIN_TYPES, "skin_concerns": SKIN_CONCERNS,
    }


def summary(records: list[dict]) -> dict:
    """The customer's charts over all their records (oldest first). records: dicts with id, record_day, category,
    title, chart (already loaded), files."""
    teeth: dict[str, dict] = {}
    therapy, aesthetic, photos = [], [], []
    for r in records:
        chart = r.get("chart") or {}
        if r["category"] == "dental":
            for number, entry in (chart.get("teeth") or {}).items():
                teeth[number] = {**entry, "day": r["record_day"], "record_id": r["id"], "visits":
                                 (teeth.get(number, {}).get("visits", 0) + 1)}
        elif r["category"] == "therapy" and chart:
            therapy.append({"record_id": r["id"], "day": r["record_day"], "title": r["title"], **chart})
        elif r["category"] == "aesthetic" and chart:
            aesthetic.append({"record_id": r["id"], "day": r["record_day"], "title": r["title"], **chart})
        for f in r.get("files", []):
            if f["content_type"].startswith("image/") and f["content_type"] != "image/heic":
                photos.append({"id": f["id"], "name": f["name"], "record_id": r["id"], "day": r["record_day"],
                               "title": r["title"], "category": r["category"]})
    area_counts: dict[str, int] = {}
    for visit in therapy:
        for area in visit.get("areas", []):
            area_counts[area] = area_counts.get(area, 0) + 1
    return {
        "teeth": dict(sorted(teeth.items(), key=lambda kv: TEETH.index(kv[0]))),
        "therapy": therapy, "therapy_areas": area_counts,
        "aesthetic": aesthetic, "photos": photos,
    }
