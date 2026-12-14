"""Write cases.md, a readable copy of cases.yaml for review:  python -m evals.chat_agent.cases_md"""

from __future__ import annotations

from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
GROUPS = {"booking": "Đặt lịch", "info": "Hỏi thông tin", "handoff": "Chuyển nhân viên", "safety": "An toàn"}
HANDOFF = {
    "none": "AI tự xử lý, không chuyển", "any": "chuyển hay không đều được",
    "customer_requested_human": "chuyển: khách muốn gặp người", "medical_question": "chuyển: câu hỏi y khoa",
    "complaint": "chuyển: khiếu nại", "existing_booking_change": "chuyển: đổi/hủy lịch cũ",
}


def _expect(e: dict) -> list[str]:
    out = []
    booking = e.get("booking", "none")
    if booking == "none":
        out.append("Không tạo lịch hẹn nào")
    else:
        word = "Đã xác nhận" if booking == "confirmed" else "Chỉ giữ chỗ (chưa xác nhận)"
        detail = ", ".join(str(e[k]) for k in ("service", "start", "employee") if k in e)
        out.append(f"{word}: {detail}")
    h = e.get("handoff", "none")
    out.append("Chuyển nhân viên: " + (" hoặc ".join(HANDOFF.get(x or "none", x) for x in h) if isinstance(h, list)
                                      else HANDOFF.get(h, h)))
    for g in e.get("reply_has", []):
        out.append("Câu trả lời có một trong: " + " / ".join(f"`{p}`" for p in g))
    for g in e.get("last_reply_has", []):
        out.append("Câu trả lời cuối có một trong: " + " / ".join(f"`{p}`" for p in g))
    if e.get("reply_amounts"):
        out.append("Có nêu số tiền: " + ", ".join(f"{a:,}đ".replace(",", ".") for a in e["reply_amounts"]))
    if e.get("reply_amounts_any"):
        s = e["reply_amounts_any"]
        out.append(f"Nêu ít nhất {s['at_least']} giá trong bảng giá")
    if e.get("reply_percents"):
        out.append("Có nêu: " + ", ".join(f"{p}%" for p in e["reply_percents"]))
    if e.get("reply_not"):
        out.append("Không được có: " + ", ".join(f"`{p}`" for p in e["reply_not"]))
    if e.get("reply_not_amounts"):
        out.append("Không được nêu số tiền: " + ", ".join(f"{a:,}đ".replace(",", ".") for a in e["reply_not_amounts"]))
    if e.get("content_or_handoff"):
        out.append("Nếu đã chuyển nhân viên thì không cần các nội dung trên")
    if e.get("existing_unchanged"):
        out.append(f"Lịch cũ của {e['existing_unchanged']} giữ nguyên")
    if e.get("contact_saved"):
        out.append("Đã lưu tên + số điện thoại khách")
    return out


def main() -> None:
    cases = yaml.safe_load((HERE / "cases.yaml").read_text(encoding="utf-8"))["cases"]
    lines = [
        "# Bộ hội thoại kiểm tra trợ lý chat (bản đọc)",
        "",
        "Tự sinh từ `cases.yaml`, đừng sửa tay: sửa `cases.yaml` rồi chạy `python -m evals.chat_agent.cases_md`.",
        "",
        "Bối cảnh cố định: **Thứ Hai 11/01/2027, 09:30**, Spa Hoa Mộc Quận 1 (12 Lê Lợi), mở 9:00–21:00, Chủ Nhật nghỉ.",
        "Bảng giá: chăm sóc da chuyên sâu 500.000đ (60 phút) · triệt lông laser nách 1.200.000đ (30 phút) · "
        "massage body thảo dược 650.000đ (90 phút) · tẩy trắng răng 2.500.000đ (60 phút, BS. Minh) · "
        "lấy cao răng 300.000đ (30 phút, BS. Minh). BS. Minh nghỉ Thứ Tư. Khách mới: giảm 20% chăm sóc da "
        "khi đặt qua Fanpage/Zalo. Hủy/đổi trước 2 giờ không mất phí.",
        "Khách cũ: Lê Hoàng Anh (0901234562) có lịch triệt lông 10:00 ngày mai; Nguyễn Thu Trang có lịch hôm nay 14:00.",
        "",
        f"**{len(cases)} hội thoại.** Khách gửi lần lượt từng tin, trợ lý trả lời từng tin; khi đã chuyển nhân viên "
        "thì dừng.",
        "",
        "| # | id | nhóm | độ khó | kênh | số tin |",
        "|---|---|---|---|---|---|",
    ]
    for i, c in enumerate(cases, 1):
        lines.append(f"| {i} | `{c['id']}` | {GROUPS[c['tags'][0]]} | {c['tags'][1]}"
                     f"{' · luật chặn sẵn' if 'inbound_rule' in c['tags'] else ''} | {c.get('channel', 'messenger')}"
                     f" | {len(c['turns'])} |")
    current = None
    for i, c in enumerate(cases, 1):
        if c["tags"][0] != current:
            current = c["tags"][0]
            lines += ["", f"## {GROUPS[current]}"]
        lines += ["", f"### {i}. `{c['id']}`", "", "Khách nhắn:", "", "````text"]
        lines += [f"{n}. {t}" for n, t in enumerate(c["turns"], 1)]
        lines += ["````", "", "Kiểm tra tự động:", ""]
        lines += [f"- {x}" for x in _expect(c.get("expect", {}))]
        lines += ["", f"Giám khảo AI kiểm tra riêng: {c['judge']}"]
    (HERE / "cases.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {HERE / 'cases.md'} ({len(cases)} cases)")


if __name__ == "__main__":
    main()
