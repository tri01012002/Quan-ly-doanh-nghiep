"""Write docs/tham-chieu/*.md (API, tables, permissions, metrics) from the code itself.

    python scripts/make_reference_docs.py            # write
    python scripts/make_reference_docs.py --check    # exit 1 when the files no longer match the code
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from spa.db import Base  # noqa: E402
from spa.main import app  # noqa: E402
from spa.services import dashboard, permissions  # noqa: E402

OUT = ROOT / "docs" / "tham-chieu"
NOTE = "> Tệp này do `python scripts/make_reference_docs.py` tạo từ mã nguồn. Không sửa tay: chạy lại lệnh sau khi đổi mã.\n"
ROLE_NAMES = {"manager": "Quản lý", "receptionist": "Lễ tân", "telesale": "Telesale", "technician": "KTV", "doctor": "Bác sĩ",
              "marketing": "Marketing", "accountant": "Kế toán", "chief_accountant": "Kế toán trưởng", "cashier": "Thu ngân",
              "assistant": "Phụ tá"}
UNITS = {"count": "Số lượng", "pct": "Phần trăm", "vnd": "Tiền (đ)"}


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|").replace("<", "&lt;")


def _inputs(op: dict, path_item: dict, schemas: dict) -> str:
    """The query parameters and the fields of the body (``*`` required)."""
    out = []
    query = [p for p in [*path_item.get("parameters", []), *op.get("parameters", [])] if p["in"] == "query"]
    if query:
        out.append("tham số: " + ", ".join(f"`{p['name']}`{'*' if p.get('required') else ''}" for p in query))
    for content in op.get("requestBody", {}).get("content", {}).values():
        schema = content.get("schema", {})
        schema = schemas.get(schema.get("$ref", "").rsplit("/", 1)[-1], schema)
        fields = [f"`{n}`{'*' if n in schema.get('required', []) else ''}" for n in schema.get("properties", {})]
        out.append("gửi: " + (", ".join(fields) or "danh sách"))
    return "; ".join(out)


def api() -> str:
    spec = app.openapi()
    schemas = spec.get("components", {}).get("schemas", {})
    groups: dict[str, list[tuple[str, str, str, str, bool]]] = defaultdict(list)
    for path, operations in spec["paths"].items():
        parts = [p for p in path.removeprefix("/api/v1").split("/") if p]
        for method, op in operations.items():
            text = (op.get("description") or op.get("summary") or "").strip().split("\n\n")[0]
            groups[parts[0] if parts else "/"].append((method.upper(), path, _cell(text)[:220],
                                                             _inputs(op, operations, schemas), bool(op.get("security"))))
    total = sum(len(rows) for rows in groups.values())
    lines = ["# Tài liệu API", "", NOTE, f"{total} thao tác trên {len(spec['paths'])} đường dẫn.", "",
             "- Địa chỉ gốc: `https://<tên miền>/api/v1`. Dữ liệu vào và ra là JSON (UTF-8), thời gian ISO 8601 có múi giờ, tiền là số "
             "nguyên đồng.",
             "- Đăng nhập: `POST /api/v1/auth/login` trả `access_token`; các lệnh sau gửi `Authorization: Bearer <token>`. Tài khoản bật "
             "hai lớp phải gọi thêm `POST /api/v1/auth/login/code`.",
             "- Chi nhánh đang xem gửi trong tham số `branch_id`; máy chủ tự kiểm quyền và phạm vi chi nhánh ở từng lệnh.",
             "- Lỗi: `{\"error\": {\"code\", \"message\", \"details\"}}`. 401 chưa đăng nhập, 403 không có quyền, 404 không có hoặc không được "
             "thấy, 409 trái trạng thái hiện tại, 422 dữ liệu vào sai (thiếu trường: `{\"detail\": [...]}`), 429 quá nhiều lần.",
             "- Bản tương tác (tham số, kiểu dữ liệu từng lệnh): mở `/docs` trên máy phát triển. Máy chạy thật tắt `/docs` để không lộ "
             "bản đồ API.", "- Cột 🔒: phải đăng nhập. Cột Dữ liệu vào: `*` là bắt buộc. Mô tả lấy nguyên từ mã nên bằng tiếng Anh.", ""]
    for name in sorted(groups):
        lines += [f"## {name}", "", "| Lệnh | Đường dẫn | 🔒 | Việc | Dữ liệu vào |", "|---|---|---|---|---|"]
        lines += [f"| {m} | `{p}` | {'🔒' if secure else ''} | {text} | {given} |"
                  for m, p, text, given, secure in sorted(groups[name], key=lambda r: (r[1], r[0]))]
        lines.append("")
    return "\n".join(lines)


def tables() -> str:
    metadata = Base.metadata.tables
    docs = {m.class_.__tablename__: (m.class_.__doc__ or "", m.class_.__module__.rsplit(".", 1)[-1]) for m in Base.registry.mappers}
    by_module: dict[str, list[str]] = defaultdict(list)
    for name in metadata:
        by_module[docs.get(name, ("", "khác"))[1]].append(name)
    lines = ["# Cấu trúc cơ sở dữ liệu", "", NOTE, f"{len(metadata)} bảng. PostgreSQL khi chạy thật, SQLite khi phát triển. "
             "Mọi thay đổi cấu trúc đi qua Alembic (`alembic/versions/`).", "",
             "Quy ước: khóa chính `id` là UUID; `organization_id` tách dữ liệu từng doanh nghiệp; `branch_id` là cơ sở; tiền là số nguyên "
             "đồng (`*_vnd`); thời điểm lưu giờ UTC. `*` = bắt buộc, `→` = khóa ngoại.", ""]
    for module in sorted(by_module):
        lines += [f"## {module}", ""]
        for name in sorted(by_module[module]):
            columns = []
            for c in metadata[name].columns:
                target = next((f" → {f.column.table.name}" for f in c.foreign_keys), "")
                columns.append(f"`{c.name}`{'' if c.nullable else '*'} {str(c.type).lower()}{target}")
            about = _cell(docs.get(name, ("",))[0].split("\n\n")[0])
            lines += [f"### {name}", ""] + ([about, ""] if about and not about.startswith(name) and "(" not in about[:12] else [])
            lines += [", ".join(columns), ""]
    return "\n".join(lines)


def rights() -> str:
    roles = list(ROLE_NAMES)
    lines = ["# Quyền mặc định theo vai trò", "", NOTE,
             "- `✓` có sẵn; `–` không có nhưng chủ spa cấp được; `✕` không cấp được cho vai trò này.",
             "- Chủ spa có mọi quyền, trừ hai quyền chuyên môn y khoa: `records.clinical`, `marketing.review`.",
             "- Quyền đang áp dụng thật xem ở **Cấu hình → Phân quyền** (chủ spa có thể đã đổi). Máy chủ kiểm quyền ở từng lệnh API, "
             "không chỉ ẩn nút.", ""]
    groups: dict[str, list[str]] = defaultdict(list)
    for key, (_label, group, _roles) in permissions.PERMISSIONS.items():
        groups[group].append(key)
    for group, keys in groups.items():
        lines += [f"## {group}", "", "| Quyền | " + " | ".join(ROLE_NAMES.values()) + " |", "|---|" + ":-:|" * len(roles)]
        for key in keys:
            label, _group, given = permissions.PERMISSIONS[key]
            never = permissions.NEVER.get(key, ())
            marks = ["✓" if r in given else "✕" if r in never else "–" for r in roles]
            lines.append(f"| {_cell(label)} (`{key}`) | " + " | ".join(marks) + " |")
        lines.append("")
    return "\n".join(lines)


def metrics() -> str:
    lines = ["# Định nghĩa chỉ số điều hành", "", NOTE,
             "Đây là cách tính đang chạy trong phần mềm (Điều 2.9). Chủ spa duyệt ở **Điều hành → Cách tính chỉ số**; khi công thức trong "
             "mã đổi, phần mềm báo phải duyệt lại. Bấm vào một con số để xem danh sách tạo ra nó.", "",
             "| Chỉ số | Cách tính | Lấy từ | Đơn vị |", "|---|---|---|---|"]
    lines += [f"| {_cell(label)} | {_cell(how)} | {_cell(source)} | {UNITS.get(unit, unit)} |"
              for label, unit, how, source in dashboard.METRICS.values()]
    return "\n".join(lines) + "\n"


FILES = {"API.md": api, "CO_SO_DU_LIEU.md": tables, "PHAN_QUYEN.md": rights, "CHI_SO.md": metrics}


def main() -> int:
    check, stale = "--check" in sys.argv, []
    OUT.mkdir(parents=True, exist_ok=True)
    for name, build in FILES.items():
        text, path = build().rstrip("\n") + "\n", OUT / name
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
    if stale:
        print("Out of date: " + ", ".join(stale))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
