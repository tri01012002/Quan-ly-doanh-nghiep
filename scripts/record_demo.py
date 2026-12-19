"""Records short screen videos of the system for training staff: the customers' app on a phone, then what staff
see. Each step has a Vietnamese caption and every tap is shown, so the video explains itself without sound.

Needs the dev servers running on demo data (API on :8000 with storage/demo.db, web on :5173), the customers' app
turned on (Cấu hình → App khách hàng), Chrome installed, and: pip install playwright.

    python scripts/record_demo.py            # videos in docs/video/ (.mp4 when ffmpeg is on PATH, else .webm)

The booking the demo customer makes is cancelled at the end, so the demo data stays as it was.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import Page, sync_playwright

WEB = "http://localhost:5173"
API = "http://127.0.0.1:8000/api/v1"
OUT = Path(__file__).resolve().parent.parent / "docs" / "video"
CUSTOMER_PHONE = "0901234563"  # Phạm Mỹ Linh in the demo data
STAFF_PASSWORD = "demo12345"   # demo accounts only (localhost)

OVERLAY = """
(() => {
  if (document.getElementById('__cap')) return;
  const style = document.createElement('style');
  style.textContent = `
    #__cap{position:fixed;left:12px;right:12px;bottom:18px;z-index:2147483647;pointer-events:none;
      background:rgba(15,23,42,.92);color:#fff;border-radius:18px;padding:12px 16px;font:600 15px/1.35 system-ui,sans-serif;
      box-shadow:0 10px 30px rgba(0,0,0,.35);transition:opacity .25s;max-width:760px;margin:0 auto}
    #__cap small{display:block;font-weight:400;font-size:13px;color:#cbd5e1;margin-top:3px}
    #__cap b{color:#5eead4}
    .__tap{position:fixed;z-index:2147483646;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;
      background:rgba(20,184,166,.35);border:3px solid #14b8a6;pointer-events:none;animation:__tap .7s ease-out forwards}
    @keyframes __tap{from{transform:scale(.4);opacity:1}to{transform:scale(1.6);opacity:0}}`;
  document.head.appendChild(style);
  const box = document.createElement('div'); box.id = '__cap'; box.style.opacity = 0;
  document.body.appendChild(box);
})()
"""


def caption(page: Page, title: str, sub: str = "", wait: float = 2.6) -> None:
    page.evaluate(OVERLAY)
    page.evaluate("""([t, s]) => { const b = document.getElementById('__cap');
        b.innerHTML = t + (s ? '<small>' + s + '</small>' : ''); b.style.opacity = 1 }""", [title, sub])
    page.wait_for_timeout(int(wait * 1000))


def hide_caption(page: Page) -> None:
    page.evaluate("() => { const b = document.getElementById('__cap'); if (b) b.style.opacity = 0 }")


def tap(page: Page, locator, wait: float = 1.2) -> None:
    """Show a tap ring on the element, then click it."""
    locator.scroll_into_view_if_needed()
    box = locator.bounding_box()
    page.evaluate(OVERLAY)
    page.evaluate("""([x, y]) => { const d = document.createElement('div'); d.className = '__tap';
        d.style.left = x + 'px'; d.style.top = y + 'px'; document.body.appendChild(d); setTimeout(() => d.remove(), 800) }""",
                  [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
    page.wait_for_timeout(450)
    locator.click()
    page.wait_for_timeout(int(wait * 1000))


def type_slow(page: Page, locator, text: str) -> None:
    locator.click()
    locator.press_sequentially(text, delay=110)
    page.wait_for_timeout(500)


def scroll(page: Page, dy: int, wait: float = 1.0) -> None:
    page.mouse.wheel(0, dy)
    page.wait_for_timeout(int(wait * 1000))


def api(path: str, *, token: str | None = None, body: dict | None = None) -> dict:
    req = urllib.request.Request(f"{API}{path}", method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req) as res:
        return json.loads(res.read() or b"null")


# ------------------------------------------------------------------ 1. the customers' app


def customer_video(browser, org_id: str) -> tuple[Path, str | None]:
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              locale="vi-VN", record_video_dir=str(OUT / "_raw"), record_video_size={"width": 390, "height": 844})
    page = ctx.new_page()
    page.goto(f"{WEB}/app.html?spa={org_id}")
    page.wait_for_selector("text=Khám phá dịch vụ")
    caption(page, "App đặt lịch cho khách hàng", "Khách mở link hoặc quét mã QR ở quầy, thêm vào màn hình điện thoại như một app.", 4)
    caption(page, "Màn chào mừng", "Giới thiệu cơ sở và 3 nhóm dịch vụ chính.", 3)
    tap(page, page.get_by_role("button", name="Khám phá dịch vụ"))

    caption(page, "Trang chủ: chọn nhóm dịch vụ", "Nha khoa, Thẩm mỹ, Massage - Vật lý trị liệu. Xem không cần đăng nhập.", 3.5)
    scroll(page, 420)
    caption(page, "Gói ưu đãi", "Khách thấy giá gói, giá lẻ và số tiền tiết kiệm.", 3)
    scroll(page, -420, 0.6)

    tap(page, page.get_by_role("button", name="Massage - Vật lý trị liệu").first)
    caption(page, "Trong một nhóm", "Gói ưu đãi của nhóm ở trên, dịch vụ lẻ (thời gian, giá) ở dưới.", 3.5)
    tap(page, page.get_by_role("button", name="Gói 10 buổi").first)
    caption(page, "Chi tiết gói", "Giá gói, số buổi, thời hạn. Gói mua tại quầy, sau đó hiện trong app.", 3.5)
    page.go_back()
    page.wait_for_timeout(900)
    page.go_back()
    page.wait_for_timeout(900)

    tap(page, page.get_by_role("button", name="Thẩm mỹ").first)
    tap(page, page.get_by_role("button", name="Chăm sóc da chuyên sâu").first)
    caption(page, "Chi tiết dịch vụ", "Thời gian, giá, giới thiệu. Bấm “Đặt lịch ngay” để đặt.", 3.2)
    tap(page, page.get_by_role("button", name="Đặt lịch ngay"))

    caption(page, "Đăng nhập bằng số điện thoại", "Không cần mật khẩu: cơ sở gửi mã 6 số qua SMS.", 2.6)
    type_slow(page, page.get_by_placeholder("09xx xxx xxx"), CUSTOMER_PHONE)
    tap(page, page.get_by_role("button", name="Nhận mã qua SMS"))
    code = page.locator("text=/mã là \\d{6}/").inner_text().split()[-1]
    caption(page, "Nhập mã nhận được trong tin nhắn", "(Bản chạy thử hiện mã trên màn hình; bản thật gửi SMS.)", 2.4)
    type_slow(page, page.get_by_label("Mã xác nhận"), code)
    tap(page, page.get_by_role("button", name="Xác nhận"), 1.5)

    if page.get_by_text("Hoàn tất hồ sơ").count():
        caption(page, "Lần đầu: xác nhận tên và đồng ý điều khoản", "Bắt buộc theo luật bảo vệ dữ liệu cá nhân. Thông tin sức khỏe đồng ý riêng.", 4)
        tap(page, page.locator("input[type=checkbox]").first, 0.6)
        tap(page, page.get_by_role("button", name="Bắt đầu"), 1.5)

    page.wait_for_selector("text=Chọn giờ")
    caption(page, "Chọn ngày và giờ trống", "Chỉ hiện giờ còn nhân viên trong ca và còn phòng: không bao giờ trùng lịch.", 3.5)
    days = page.locator("button:has(span.text-lg)")
    tap(page, days.nth(1), 1.5)
    tap(page, page.locator("div.grid.grid-cols-4 button").first, 1)
    caption(page, "Chọn nhân viên hoặc “Ai cũng được”", "Ai cũng được: hệ thống tự xếp người phù hợp, ít lịch nhất.", 3)
    select = page.locator("select").last
    names = [o for o in select.locator("option").all_inner_texts() if o != "Ai cũng được"]
    if names:
        select.select_option(label=names[0])
        page.wait_for_timeout(1000)
    type_slow(page, page.locator("textarea"), "Da hơi nhạy cảm")
    token = page.evaluate("localStorage.getItem('spa.customer.token')")
    before = {b["id"] for b in api("/app/me/bookings", token=token)}
    caption(page, "Bấm đặt", "Khách tự hủy hoặc đổi giờ được đến trước giờ hẹn 3 tiếng.", 2.4)
    tap(page, page.get_by_role("button", name="Đặt lúc"), 2)

    caption(page, "Đặt xong: lịch hiện ngay trong “Lịch hẹn”", "Và cùng lúc hiện trong hệ thống quản lý của cơ sở.", 4)
    tap(page, page.get_by_role("button", name="Gói của tôi"), 1)
    caption(page, "Gói của tôi", "Khách xem gói đã mua: còn bao nhiêu buổi, hạn dùng đến khi nào.", 3)
    tap(page, page.get_by_role("button", name="Tài khoản"), 1)
    caption(page, "Tài khoản", "Sửa thông tin, rút lại đồng ý, đăng xuất, đóng tài khoản.", 3)
    hide_caption(page)
    page.wait_for_timeout(500)
    video = page.video.path()
    ctx.close()
    return Path(video), token, before


# ------------------------------------------------------------------ 2. what staff see


def staff_login(page: Page, email: str) -> None:
    page.goto(f"{WEB}/#/calendar")
    page.evaluate("localStorage.removeItem('spa.token')")
    page.reload()
    page.wait_for_selector("input[type=email]")
    type_slow(page, page.locator("input[type=email]"), email)
    page.locator("input[type=password]").fill(STAFF_PASSWORD)
    tap(page, page.get_by_role("button", name="Đăng nhập"), 2)


def staff_video(browser, booking: dict) -> Path:
    ctx = browser.new_context(viewport={"width": 1280, "height": 800}, locale="vi-VN",
                              record_video_dir=str(OUT / "_raw"), record_video_size={"width": 1280, "height": 800})
    page = ctx.new_page()
    page.goto(f"{WEB}/")
    caption(page, "Phía cơ sở: lịch khách đặt trên app", "Lễ tân, kỹ thuật viên, quản lý thấy ngay, không cần nhập lại.", 3.5)

    staff_login(page, "letan@spa.demo")
    page.goto(f"{WEB}/#/calendar?day={booking['day']}")
    page.reload()
    page.wait_for_timeout(2000)
    caption(page, "Lễ tân: màn Lịch hẹn", f"Lịch của khách {booking['customer']} nằm đúng giờ, đúng nhân viên, đúng phòng.", 3.5)
    card = page.get_by_text(booking["customer"]).first
    if card.count():
        tap(page, card, 2)
        caption(page, "Chi tiết lịch hẹn", "Kênh “App khách”, ghi chú của khách, nút Check-in / Hoàn thành như lịch thường.", 4.5)
        page.keyboard.press("Escape")
        page.wait_for_timeout(600)

    if booking.get("staff_email"):
        staff_login(page, booking["staff_email"])
        page.goto(f"{WEB}/#/my-week")
        page.reload()
        page.wait_for_timeout(2000)
        caption(page, f"Kỹ thuật viên {booking['staff']}: màn Lịch của tôi", "Nhân viên thấy ca làm và các khách mình phụ trách trong tuần.", 4.5)

    staff_login(page, "owner@spa.demo")
    page.goto(f"{WEB}/#/settings/customer-app")
    page.reload()
    page.wait_for_timeout(2000)
    caption(page, "Chủ cơ sở: Cấu hình → App khách hàng", "Bật / tắt app, quy định giờ hủy, link và mã QR để in đặt ở quầy.", 5)
    hide_caption(page)
    page.wait_for_timeout(500)
    video = page.video.path()
    ctx.close()
    return Path(video)


def to_mp4(raw: Path, name: str) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        target = OUT / f"{name}.webm"
        shutil.move(raw, target)
        return target
    target = OUT / f"{name}.mp4"
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(raw), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", "-crf", "23", str(target)], check=True)
    raw.unlink()
    return target


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    owner = api("/auth/login", body={"email": "owner@spa.demo", "password": STAFF_PASSWORD})["access_token"]
    org_id = api("/customer-app/settings", token=owner)["organization_id"]
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        raw, token, before = customer_video(browser, org_id)
        app_video = to_mp4(raw, "1-app-khach-hang")
        booking = None
        if token:
            rows = api("/app/me/bookings", token=token)
            new = next(b for b in rows if b["id"] not in before)  # the booking made in the video
            staff = {"Hoa": "hoa@spa.demo"}
            me = api("/app/me", token=token)
            local = datetime.fromisoformat(new["start_at"].replace("Z", "+00:00")).astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
            booking = {"id": new["id"], "day": local.date().isoformat(), "customer": me["full_name"],
                       "staff": new["staff_name"], "staff_email": staff.get(new["staff_name"])}
        if booking:
            staff_raw = staff_video(browser, booking)
            staff_file = to_mp4(staff_raw, "2-phia-nhan-vien")
            api(f"/app/me/bookings/{booking['id']}/cancel", token=token, body={"reason": "Lịch quay video demo"})
        browser.close()
    shutil.rmtree(OUT / "_raw", ignore_errors=True)
    print(app_video)
    if booking:
        print(staff_file)


if __name__ == "__main__":
    sys.exit(main())
