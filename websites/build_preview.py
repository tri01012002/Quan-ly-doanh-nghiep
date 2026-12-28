"""Gộp mỗi website thành một file HTML duy nhất trong preview/ để gửi xem trước: python3 websites/build_preview.py"""

import base64
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build(site: str) -> Path:
    folder = ROOT / site
    page = (folder / "index.html").read_text("utf-8")
    page = re.sub(r"<!-- include (\S+) -->", lambda m: (folder / m[1]).read_text("utf-8"), page)
    page = re.sub(r'<link rel="stylesheet" href="(?!https:)([^"]+)">',
                  lambda m: f"<style>\n{(folder / m[1]).read_text('utf-8')}</style>", page)
    page = re.sub(r'<script src="(?!https:)([^"]+)"></script>',
                  lambda m: f"<script>\n{(folder / m[1]).read_text('utf-8')}</script>", page)
    def picture(m: re.Match) -> str:
        file = folder / m[1]
        if not file.is_file():  # an example in noi-dung.js
            return m[0]
        return f'"data:image/{"jpeg" if m[2] == "jpg" else "png"};base64,{base64.b64encode(file.read_bytes()).decode()}"'

    page = re.sub(r'"([^"\s:]+\.(png|jpg))"', picture, page)
    # Chỉ cho bản xem trước trên claude.ai: giữ chữ đang gõ khi trang được cập nhật.
    if "claude?.hot" not in page:
        page = page.replace("</body>", (ROOT / "shared" / "keep-fields.html").read_text("utf-8") + "</body>")
    out = ROOT / "preview" / f"{site}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, "utf-8")
    return out


if __name__ == "__main__":
    for name in ("danama", "danama-v2", "apec", "apec-v2"):
        if (ROOT / name / "index.html").is_file():
            print(build(name))
