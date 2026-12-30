"""What the massage website (websites/massage) sells: number of an option there -> the service in the CRM's price list.

The website prints these prices until the CRM has a service with the same code (or name): then the CRM's price and
duration are shown. scripts/massage_menu.py puts the missing ones into the CRM. tests/test_massage_site.py keeps this
table and websites/massage/src/data/services.ts the same.
"""

from __future__ import annotations

from typing import NamedTuple


class Option(NamedTuple):
    code: str
    name: str
    category: str
    minutes: int
    price_vnd: int


OPTIONS: dict[int, Option] = {
    1011: Option("DM-HEAD-90", "Massage Đầu 90 phút", "massage", 90, 600_000),
    1021: Option("DM-SHOULDER-90", "Massage Vai 90 phút", "massage", 90, 600_000),
    1031: Option("DM-BACK-90", "Massage Lưng (Thận) 90 phút", "massage", 90, 600_000),
    1041: Option("DM-BELLY-90", "Massage Bụng (Tỳ Vị) 90 phút", "massage", 90, 600_000),
    1051: Option("DM-LIVER-90", "Massage Gan (Dưỡng Sinh) 90 phút", "massage", 90, 600_000),
    2011: Option("DM-BODY-60", "Massage Body 60 phút", "massage", 60, 600_000),
    2012: Option("DM-BODY-90", "Massage Body 90 phút", "massage", 90, 700_000),
    2013: Option("DM-BODY-120", "Massage Body 120 phút", "massage", 120, 800_000),
    2021: Option("DM-THAI-60", "Massage Thái 60 phút", "massage", 60, 750_000),
    2022: Option("DM-THAI-90", "Massage Thái 90 phút", "massage", 90, 900_000),
    2023: Option("DM-THAI-120", "Massage Thái 120 phút", "massage", 120, 1_050_000),
    3011: Option("DM-HAIR-45", "Gội Đầu Dưỡng Sinh Thư Giãn 45 phút", "massage", 45, 190_000),
    3012: Option("DM-HAIR-70", "Gội Đầu Dưỡng Sinh Thư Giãn 70 phút", "massage", 70, 290_000),
    3013: Option("DM-HAIR-120", "Gội Đầu Dưỡng Sinh Thư Giãn 120 phút", "massage", 120, 390_000),
    3021: Option("DM-FEET-45", "Thư Giãn Chân 45 phút", "massage", 45, 250_000),
    3022: Option("DM-FEET-60", "Thư Giãn Chân 60 phút", "massage", 60, 350_000),
    4011: Option("DM-VIP-120", "Gói Danama VIP Massage 120 phút", "massage", 120, 800_000),
    4021: Option("DM-INTERMEDIATE-120", "Gói Danama Intermediate 120 phút", "massage", 120, 1_300_000),
    4031: Option("DM-PREMIUM-150", "Gói Danama Premium 150 phút", "massage", 150, 1_500_000),
}

# The menu before 29/12/2026: no longer sold. scripts/massage_menu.py --add switches these off.
RETIRED = frozenset((
    "MS-FACIAL-70", "MS-FACIAL-90", "MS-AROMA-60", "MS-AROMA-90", "MS-AROMA-120", "MS-FOOT-HOT-60", "MS-FOOT-HOT-90",
    "MS-FOOT-HOT-120", "MS-4HANDS-90", "MS-THAI-60", "MS-THAI-90", "MS-THAI-120", "MS-SHIATSU-60", "MS-SHIATSU-90",
    "MS-SHIATSU-120", "MS-SKIN-70", "MS-SUNBURN-70", "MS-BAMBOO-90", "MS-BAMBOO-120", "MS-NECK-60", "MS-NECK-90",
    "MS-DANAMA-90", "MS-DANAMA-120", "MS-PRENATAL-60", "MS-PRENATAL-90", "MS-KIDS-60", "MS-KIDS-90", "MS-HEADSPA-60",
    "MS-HEADSPA-90", "MS-FOOT-60", "MS-FOOT-90", "MS-COMBO-SAUNA-120", "MS-COMBO-HEAD-60", "MS-COMBO-HEAD-90",
    "MS-COMBO-HEAD-120", "MS-COMBO-FULL-180",
))
