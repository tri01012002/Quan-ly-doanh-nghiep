"""Put the dental services of APEC's printed price list into the CRM.

    python scripts/dental_menu.py            # what is missing, nothing changed
    python scripts/dental_menu.py --add      # adds the missing ones

Dental prices depend on the case, so none of them has a fixed price: the front desk enters it with each booking and
sees the printed range as a hint. A service already there (same code or name) is left as it is. The printed list has
no durations: MINUTES are a starting point to correct in Cấu hình > Dịch vụ & bảng giá.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from spa.db import SessionLocal  # noqa: E402
from spa.errors import DomainError  # noqa: E402
from spa.models import Membership, Service  # noqa: E402
from spa.services import catalog  # noqa: E402
from spa.tenancy import resolve_context  # noqa: E402

PIEZO = "; phụ phí 500.000đ nếu nhổ bằng máy Piezotome"
# code, name, minutes, printed price. SCALE, WHITEN and WISDOM are the codes the websites look for.
SERVICES = [
    ("NK-KHAM", "Khám và tư vấn nha khoa", 30, "miễn phí"),
    ("SCALE", "Cạo vôi răng + Đánh bóng răng", 30, "150.000 – 300.000đ"),
    ("NK-NHACHU", "Điều trị nha chu", 60, "1.000.000 – 2.000.000đ"),
    ("NK-TRAMSAU", "Trám răng sâu", 30, "300.000 – 500.000đ"),
    ("NK-TRAMTM", "Trám thẩm mỹ", 45, "500.000 – 1.500.000đ"),
    ("NK-ICON", "Điều trị đốm trắng bằng Icon", 60, "1.000.000đ"),
    ("NK-TUYSUA", "Nội nha răng sữa", 45, "300.000 – 500.000đ"),
    ("NK-TUY12", "Nội nha răng vĩnh viễn 1 – 2 chân", 60, "400.000 – 800.000đ"),
    ("NK-TUY34", "Nội nha răng vĩnh viễn 3 – 4 chân", 90, "800.000 – 2.000.000đ / răng"),
    ("WISDOM", "Tiểu phẫu răng khôn", 60, "1.000.000 – 2.000.000đ"),
    ("NK-KHONPIEZO", "Tiểu phẫu răng khôn bằng máy Piezotome", 60, "1.500.000 – 3.500.000đ"),
    ("NK-NHOSUA", "Nhổ răng sữa", 15, "30.000 – 50.000đ"),
    ("NK-NHO1", "Nhổ răng vĩnh viễn 1 chân", 30, "200.000 – 400.000đ" + PIEZO),
    ("NK-NHO23", "Nhổ răng vĩnh viễn 2 – 3 chân", 45, "300.000 – 500.000đ" + PIEZO),
    ("WHITEN", "Tẩy trắng răng tại phòng", 60, "2.000.000đ"),
    ("NK-TAYNHA", "Tẩy trắng răng tại nhà", 30, "1.500.000đ"),
    ("NK-LOIKIM", "Tái tạo thân – lõi răng (Kim Sứ)", 45, "500.000đ"),
    ("NK-LOISU", "Tái tạo thân – lõi răng (Toàn Sứ)", 45, "1.000.000đ"),
    ("IMP-HAN", "Implant Hàn Quốc", 90, "15.000.000đ"),
    ("IMP-PHAP", "Implant Pháp", 90, "25.000.000đ"),
    ("IMP-MY", "Implant Mỹ", 90, "30.000.000đ"),
    ("IMP-THUYSI", "Implant Thụy Sỹ", 90, "35.000.000đ"),
    ("IMP-XUONG", "Ghép xương", 90, "10.000.000 – 15.000.000đ"),
    ("IMP-XOANGKIN", "Nâng xoang kín", 60, "5.000.000đ"),
    ("IMP-XOANGHO", "Nâng xoang hở", 90, "7.000.000đ"),
    ("IMP-ALL4", "Implant All-on 4", 180, "90.000.000 – 110.000.000đ"),
    ("IMP-ALL6", "Implant All-on 6", 180, "130.000.000 – 150.000.000đ"),
    ("IMP-RTITAN", "Răng titan (trên Implant)", 60, "40.000.000đ"),
    ("IMP-RSU", "Răng toàn sứ (trên Implant)", 60, "50.000.000đ"),
    ("SU-TITAN", "Răng sứ Titan", 60, "2.500.000đ"),
    ("SU-ZIRCONIA", "Răng sứ Zirconia", 60, "5.000.000đ"),
    ("SU-CERCON", "Răng sứ Cercon HT+", 60, "7.000.000đ"),
    ("SU-LAVA", "Răng sứ Lava", 60, "8.000.000đ"),
    ("SU-CERAMILL", "Sứ Ceramill Zolid HT+", 60, "10.000.000đ"),
    ("SU-ORODENT", "Sứ Orodent", 60, "12.000.000đ"),
    ("SU-EMAX", "Dán sứ Veneer Emax", 60, "7.000.000đ"),
    ("SU-INLAY", "Dán sứ Inlay, Onlay", 60, "8.000.000đ"),
    ("SU-NONEPREP", "Dán sứ None Prep", 60, "9.000.000đ"),
    ("SU-IMPLANT", "Sứ trên trụ Implant", 60, "18.000.000đ"),
    ("SU-NACERA", "Sứ Nacera", 60, "20.000.000đ"),
    ("NIENG-KL", "Niềng răng mắc cài kim loại thường", 60, "mức độ 1: 25 triệu, mức độ 2: 30 triệu, mức độ 3: 35 triệu"),
    ("NIENG-TUKHOA", "Niềng răng mắc cài kim loại tự khóa", 60, "mức độ 1: 30 triệu, mức độ 2: 40 triệu, mức độ 3: 55 triệu"),
    ("NIENG-SU", "Niềng răng mắc cài sứ cao cấp", 60, "mức độ 1: 35 triệu, mức độ 2: 45 triệu, mức độ 3: 60 triệu"),
    ("NIENG-TRONG", "Niềng răng mắc cài mặt trong", 60, "mức độ 1: 50 triệu, mức độ 2: 70 triệu, mức độ 3: 90 triệu"),
    ("NIENG-INVIS", "Niềng răng Invisalign", 60, "mức độ 1: 80 triệu, mức độ 2: 100 triệu, mức độ 3: 120 triệu"),
    ("TL-DUC", "Răng tháo lắp sứ Đức", 45, "3.000.000đ / răng"),
    ("TL-COMPOSITE", "Răng tháo lắp Composite", 45, "2.000.000đ / răng"),
    ("TL-MY", "Răng tháo lắp Mỹ", 45, "1.600.000đ / răng"),
    ("TL-Y", "Răng tháo lắp Ý", 45, "1.400.000đ / răng"),
    ("TL-NHAT", "Răng tháo lắp Nhật", 45, "1.200.000đ / răng"),
    ("TL-HAN", "Răng tháo lắp Hàn Quốc", 45, "800.000đ / răng"),
    ("TL-VN", "Răng tháo lắp Việt Nam", 45, "500.000đ / răng"),
    ("TL-LUOI", "Lưới hàm tháo lắp", 45, "500.000đ / răng"),
    ("TL-DEMCUNG", "Đệm hàm cứng", 45, "500.000đ / hàm"),
    ("TL-DEMMEM", "Đệm hàm mềm", 45, "1.000.000đ / hàm"),
    ("HK-KIMLOAI", "Hàm khung kim loại", 45, "1.500.000đ / hàm"),
    ("HK-TITAN", "Hàm khung titan", 45, "3.000.000đ / hàm"),
    ("HK-NHUADEO", "Hàm khung nhựa dẻo", 45, "2.000.000đ / hàm"),
]


def run(session: Session, organization_id: str, *, add: bool) -> list[tuple]:
    """The services missing from this spa's price list, added when ``add``."""
    rows = session.execute(select(Service).where(Service.organization_id == organization_id)).scalars().all()
    known = {s.code for s in rows} | {s.name.casefold() for s in rows}  # switched off counts too: somebody's decision
    todo = [s for s in SERVICES if s[0] not in known and s[1].casefold() not in known]
    if add and todo:
        owner_id = session.execute(select(Membership.user_id).where(
            Membership.role == "owner", Membership.status == "active", Membership.organization_id == organization_id)
            .order_by(Membership.created_at)).scalars().first()
        owner = resolve_context(session, owner_id, None)
        for code, name, minutes, price in todo:
            free = price == "miễn phí"
            catalog.create_service(session, owner, resource_types=[], code=code, name=name, category="dental",
                                   duration_minutes=minutes, price_varies=not free, price_note=None if free else price)
    return todo


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--add", action="store_true")
    args = parser.parse_args()
    from spa.models import Organization  # noqa: PLC0415

    with SessionLocal() as session:
        organizations = session.execute(select(Organization.id)).scalars().all()
        if len(organizations) != 1:
            print("Lệnh này dành cho hệ thống có đúng một doanh nghiệp", file=sys.stderr)
            return 1
        try:
            rows = run(session, organizations[0], add=args.add)
        except DomainError as exc:
            print(f"Không làm được: {exc.message}", file=sys.stderr)
            return 1
    for code, name, minutes, price in rows:
        print(f"{'Đã thêm' if args.add else 'Chưa có'}: {name} ({code}), {minutes} phút, {price}")
    print(f"{len(rows)} dịch vụ {'đã thêm' if args.add else 'chưa có'}, {len(SERVICES) - len(rows)} dịch vụ đã có sẵn.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
