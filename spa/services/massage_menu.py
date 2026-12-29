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
    279: Option("MS-FACIAL-70", "Chăm Sóc Da Mặt Chuyên Sâu 70 phút", "spa", 70, 850_000),
    280: Option("MS-FACIAL-90", "Chăm Sóc Da Mặt Chuyên Sâu 90 phút", "spa", 90, 1_150_000),
    218: Option("MS-AROMA-60", "Thư Giãn Bằng Tinh Dầu Thơm 60 phút", "massage", 60, 550_000),
    219: Option("MS-AROMA-90", "Thư Giãn Bằng Tinh Dầu Thơm 90 phút", "massage", 90, 700_000),
    220: Option("MS-AROMA-120", "Thư Giãn Bằng Tinh Dầu Thơm 120 phút", "massage", 120, 850_000),
    268: Option("MS-FOOT-HOT-60", "Trị Liệu Chân Đá Nóng & Dầu Nóng Thảo Mộc 60 phút", "massage", 60, 600_000),
    269: Option("MS-FOOT-HOT-90", "Trị Liệu Chân Đá Nóng & Dầu Nóng Thảo Mộc 90 phút", "massage", 90, 750_000),
    270: Option("MS-FOOT-HOT-120", "Trị Liệu Chân Đá Nóng & Dầu Nóng Thảo Mộc 120 phút", "massage", 120, 900_000),
    239: Option("MS-4HANDS-90", "Liệu Pháp 4 Tay Cao Cấp 90 phút", "massage", 90, 1_300_000),
    240: Option("MS-THAI-60", "Thư Giãn Truyền Thống Thái 60 phút", "massage", 60, 600_000),
    241: Option("MS-THAI-90", "Thư Giãn Truyền Thống Thái 90 phút", "massage", 90, 800_000),
    242: Option("MS-THAI-120", "Thư Giãn Truyền Thống Thái 120 phút", "massage", 120, 1_050_000),
    235: Option("MS-SHIATSU-60", "Bấm Huyệt Kiểu Shiatsu 60 phút", "massage", 60, 600_000),
    236: Option("MS-SHIATSU-90", "Bấm Huyệt Kiểu Shiatsu 90 phút", "massage", 90, 800_000),
    237: Option("MS-SHIATSU-120", "Bấm Huyệt Kiểu Shiatsu 120 phút", "massage", 120, 1_050_000),
    258: Option("MS-SKIN-70", "Chăm Sóc Phục Hồi Da Nhạy Cảm 70 phút", "spa", 70, 900_000),
    259: Option("MS-SUNBURN-70", "Chăm Sóc Phục Hồi Da Cháy Nắng 70 phút", "spa", 70, 900_000),
    248: Option("MS-BAMBOO-90", "Liệu Pháp Tre Nóng 90 phút", "massage", 90, 850_000),
    249: Option("MS-BAMBOO-120", "Liệu Pháp Tre Nóng 120 phút", "massage", 120, 1_100_000),
    264: Option("MS-NECK-60", "Trị Liệu Chuyên Sâu Cho Lưng - Cổ - Vai - Gáy - Đầu 60 phút", "massage", 60, 650_000),
    265: Option("MS-NECK-90", "Trị Liệu Chuyên Sâu Cho Lưng - Cổ - Vai - Gáy - Đầu 90 phút", "massage", 90, 850_000),
    172: Option("MS-DANAMA-90", "Trị Liệu Toàn Thân Kiểu Danama 90 phút", "massage", 90, 750_000),
    173: Option("MS-DANAMA-120", "Trị Liệu Toàn Thân Kiểu Danama 120 phút", "massage", 120, 950_000),
    260: Option("MS-PRENATAL-60", "Chăm Sóc Mẹ Bầu 60 phút", "massage", 60, 600_000),
    261: Option("MS-PRENATAL-90", "Chăm Sóc Mẹ Bầu 90 phút", "massage", 90, 800_000),
    271: Option("MS-KIDS-60", "Chăm Sóc Nhẹ Nhàng Cho Bé 60 phút", "massage", 60, 500_000),
    272: Option("MS-KIDS-90", "Chăm Sóc Nhẹ Nhàng Cho Bé 90 phút", "massage", 90, 650_000),
    252: Option("MS-HEADSPA-60", "Gội Đầu Dưỡng Sinh 60 phút", "massage", 60, 550_000),
    253: Option("MS-HEADSPA-90", "Gội Đầu Dưỡng Sinh 90 phút", "massage", 90, 700_000),
    266: Option("MS-FOOT-60", "Thư Giãn Chân Trên Ghế 60 phút", "massage", 60, 500_000),
    267: Option("MS-FOOT-90", "Thư Giãn Chân Trên Ghế 90 phút", "massage", 90, 650_000),
    281: Option("MS-COMBO-SAUNA-120", "Combo xông hơi và phục hồi cơ thể 120 phút", "massage", 120, 1_000_000),
    282: Option("MS-COMBO-HEAD-60", "Combo gội đầu kèm thư giãn toàn thân 60 phút", "massage", 60, 550_000),
    284: Option("MS-COMBO-HEAD-90", "Combo gội đầu kèm thư giãn toàn thân 90 phút", "massage", 90, 800_000),
    285: Option("MS-COMBO-HEAD-120", "Combo gội đầu kèm thư giãn toàn thân 120 phút", "massage", 120, 1_100_000),
    283: Option("MS-COMBO-FULL-180", "Combo chăm sóc cơ thể toàn diện 180 phút", "massage", 180, 1_750_000),
}
