"""What can be granted: business roles, functions, actions and data scopes (Cấu hình > Phân quyền).

Three parts decide what an account may do:

- **Role** (``PROFILES``): every account has a base role (``memberships.role``, what the code reasons about) and a
  business role made from it. Built-in ones are found from the data, never from an email or a branch's name: a manager
  whose branch only runs dentistry is "Quản lý Nha khoa", one whose branch runs massage or aesthetics "Quản lý Spa"; a
  technician who leads a team is "Trưởng nhóm". The owner may add roles of their own on top of a base role.
- **Permission** (``ROWS``): one key per function and action, one checkbox each. A key's default is the business roles
  it is given to; the owner's changes are stored per role (``role_permissions``) and per account (``user_permissions``).
- **Data scope** (``RESOURCES``): whose records those permissions reach. It only ever narrows the branches given to the
  account.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# --------------------------------------------------------------------------- roles

# One letter per business role, to keep the table below readable.
CODES = {
    "M": "manager", "S": "manager_spa", "D": "manager_dental", "R": "receptionist", "T": "telesale", "L": "team_lead",
    "K": "technician", "B": "doctor", "P": "assistant", "G": "marketing", "C": "cashier", "A": "accountant",
    "H": "chief_accountant",
}
EVERY = "".join(CODES)


@dataclass(frozen=True)
class Profile:
    key: str
    name: str
    base_role: str
    description: str
    business_model: str | None = None  # spa (massage, therapy, aesthetics) or dental


PROFILES: dict[str, Profile] = {p.key: p for p in (
    Profile("owner", "Chủ doanh nghiệp", "owner",
            "Toàn quyền quản trị mọi cơ sở. Không tự ra quyết định chuyên môn y khoa, không sửa dữ liệu đã khóa."),
    Profile("manager", "Quản lý nhiều cơ sở", "manager",
            "Tài khoản quản lý được giao từ hai cơ sở trở lên."),
    Profile("manager_spa", "Quản lý Spa", "manager",
            "Điều hành cơ sở Spa: khách, lịch, dịch vụ, nhân viên cấp dưới, nghỉ phép của cơ sở mình.", "spa"),
    Profile("manager_dental", "Quản lý Nha khoa", "manager",
            "Điều hành cơ sở nha khoa. Quyền cấu hình riêng, không tự nhận quyền mới của Quản lý Spa.", "dental"),
    Profile("receptionist", "Lễ tân", "receptionist", "Tiếp khách, đặt và sửa lịch, thông tin hành chính của khách cơ sở mình."),
    Profile("telesale", "Telesale", "telesale", "Gọi và chăm sóc khách được giao."),
    Profile("team_lead", "Trưởng nhóm", "technician",
            "Kỹ thuật viên phụ trách một nhóm: xem và phân việc trong nhóm, làm dịch vụ như kỹ thuật viên.", "spa"),
    Profile("technician", "Kỹ thuật viên", "technician",
            "Khách được giao, dịch vụ mình trực tiếp làm và dữ liệu cá nhân.", "spa"),
    Profile("doctor", "Bác sĩ", "doctor", "Bệnh nhân được giao, hồ sơ chuyên môn, chỉ định và phác đồ."),
    Profile("assistant", "Phụ tá", "assistant", "Hỗ trợ bác sĩ: ghi chú, hình ảnh. Không chẩn đoán, không đóng hồ sơ."),
    Profile("marketing", "Marketing", "marketing", "Kế hoạch, nội dung, chiến dịch và nguồn khách."),
    Profile("cashier", "Thu ngân", "cashier", "Thu tiền, in phiếu thu, chốt két tại cơ sở."),
    Profile("accountant", "Kế toán viên", "accountant", "Doanh thu, thu chi, công nợ, bảng công, lương; không tự duyệt."),
    Profile("chief_accountant", "Kế toán trưởng", "chief_accountant", "Kiểm soát kế toán, duyệt hoàn tiền, khóa sổ."),
)}
BUILT_IN = tuple(PROFILES)
# Business roles made from another base role: on upgrade they start from what the owner had set for the base role.
SPLIT_FROM = {"manager": ("manager", "manager_spa", "manager_dental"), "technician": ("technician", "team_lead")}

# --------------------------------------------------------------------------- actions (columns)

ACTIONS: dict[str, str] = {
    "view": "Xem", "add": "Thêm", "edit": "Sửa", "hide": "Xóa / ẩn", "restore": "Khôi phục", "assign": "Phân công",
    "confirm": "Xác nhận", "approve": "Phê duyệt", "reject": "Từ chối", "cancel": "Hủy", "import": "Import",
    "export": "Export", "print": "In", "lock": "Khóa", "unlock": "Mở khóa", "configure": "Cấu hình",
}


@dataclass(frozen=True)
class Cell:
    key: str
    label: str
    default: tuple[str, ...]


@dataclass(frozen=True)
class Row:
    id: str
    group: str
    label: str
    cells: dict[str, Cell]
    scope: str | None = None  # the resource whose data scope applies
    own: bool = False  # only ever the account's own records
    note: str | None = None


ROWS: list[Row] = []
_group = ""


def _codes(codes: str) -> tuple[str, ...]:
    if codes == "*":
        codes = EVERY
    return tuple(CODES[c] for c in codes.replace(" ", ""))


def _g(name: str) -> None:
    global _group  # noqa: PLW0603
    _group = name


def _r(row_id: str, label: str, scope: str | None = None, note: str | None = None, own: bool = False,
       **cells: tuple[str, str, str]) -> None:
    built = {}
    for action, (key, text, codes) in cells.items():
        action = action.rstrip("_")
        assert action in ACTIONS, action
        built[action] = Cell(key, text, _codes(codes))
    ROWS.append(Row(row_id, _group, label, built, scope, own, note))


_g("Tổng quan")
_r("dashboard", "Bảng điều hành", "reports",
   view=("dashboard.view", "Xem bảng điều hành", "MSD G AH"),
   export=("dashboard.export", "Tải bảng điều hành ra file", "M D AH"))
_r("reports", "Báo cáo tổng hợp, thống kê", "reports",
   view=("reports.view", "Xem báo cáo tổng hợp", "MSD G AH"),
   export=("reports.export", "Tải báo cáo (hoa hồng, chấm công, công nợ…) ra file", "M D AH"))
_r("kpi", "Chỉ tiêu KPI", "reports",
   view=("kpi.view", "Xem chỉ tiêu và kết quả KPI", "MSD G AH"),
   add=("kpi.propose", "Lập, sửa chỉ tiêu KPI theo tháng (chủ spa duyệt mới có hiệu lực)", "MSD"),
   approve=("kpi.approve", "Duyệt chỉ tiêu KPI", ""),
   reject=("kpi.reject", "Từ chối chỉ tiêu KPI", ""),
   cancel=("kpi.withdraw", "Thu hồi chỉ tiêu đã duyệt", ""))
_r("metrics", "Công thức chỉ số",
   view=("metrics.view", "Xem công thức các chỉ số", "MSD G AH"),
   approve=("metrics.approve", "Duyệt công thức các chỉ số", ""))
_r("daily_report", "Báo cáo hằng ngày của chủ spa",
   view=("daily_report.view", "Xem báo cáo hằng ngày toàn hệ thống", "M D"),
   configure=("daily_report.configure", "Cấu hình giờ gửi, người nhận báo cáo", ""))

_g("Khách hàng")
_r("customers", "Danh sách, hồ sơ khách hàng", "customers",
   view=("customers.view", "Xem khách hàng", "*"),
   add=("customers.add", "Thêm khách hàng", "MSD RT AH"),
   edit=("customers.edit", "Sửa thông tin khách hàng", "MSD RT AH"),
   hide=("customers.delete", "Xóa (ẩn) hồ sơ khách, từng người một (chỉ chủ)", ""),
   restore=("customers.restore", "Phục hồi hồ sơ khách đã ẩn", "M D"),
   assign=("customers.assign", "Giao khách cho người phụ trách", "MSD R"),
   export=("customers.export", "Tải danh sách khách hàng ra file", "M D"))
_r("customer_contact", "Số điện thoại, email, ngày sinh, ghi chú của khách",
   note="Không có: chỉ thấy số đã che.",
   view=("customers.contact", "Xem thông tin liên hệ của khách", "MSD RT B C AH"))
_r("customer_notes", "Ghi chú chăm sóc",
   add=("customers.notes_add", "Thêm ghi chú chăm sóc", "MSD RT LK BP G AH"),
   edit=("customers.notes_edit", "Sửa ghi chú do mình tạo", "MSD RT LK BP G AH"))
_r("customer_status", "Trạng thái, phân loại khách",
   edit=("customers.status", "Đổi trạng thái, hạng, nhu cầu của khách", "MSD RT G AH"))
_r("customer_transfer", "Chuyển khách giữa các cơ sở",
   assign=("customers.transfer", "Đổi cơ sở phụ trách khách", "MSD R"))
_r("customer_duplicates", "Khách trùng, gộp hồ sơ",
   view=("customers.merge", "Xem danh sách nghi trùng", "MSD"),
   add=("customers.merge_request", "Đề nghị gộp hồ sơ khách", "MSD RT AH"),
   approve=("customers.merge_approve", "Duyệt gộp hồ sơ khách", "MSD"),
   reject=("customers.merge_reject", "Từ chối gộp hồ sơ khách", "MSD"))
_r("customer_referrer", "Người giới thiệu của khách (CTV, nhân viên)",
   edit=("customers.collaborator", "Gắn, đổi người giới thiệu khách", "MSD R AH"))
_r("collaborators", "Cộng tác viên",
   view=("collaborators.view", "Xem danh sách cộng tác viên", "MSD AH"),
   add=("collaborators.add", "Thêm cộng tác viên", "MSD AH"),
   edit=("collaborators.edit", "Sửa cộng tác viên, mức hoa hồng của CTV", "MSD AH"),
   lock=("collaborators.lock", "Khóa cộng tác viên", "MSD AH"),
   unlock=("collaborators.unlock", "Mở khóa cộng tác viên", "MSD AH"))
_r("crm", "Khách 360, lịch sử chăm sóc", "customers",
   view=("crm.view", "Mở Khách 360, phễu khách, lịch sử chăm sóc", "MSD RT G B"),
   confirm=("crm.consent", "Ghi nhận khách đồng ý xử lý dữ liệu sức khỏe", "MSD R B LK"))
_r("charts", "Phiếu phục vụ và ảnh trong Khách 360", "customers",
   view=("crm.charts", "Xem phiếu phục vụ, ảnh của khách", "MSD B LK"),
   add=("crm.charts_add", "Ghi phiếu phục vụ, thêm ảnh", "B LK"))
_r("web_leads", "Khách để lại thông tin trên website", "customers",
   view=("leads.view", "Xem khách đăng ký từ website, trang đăng ký", "MSD RT AH"),
   edit=("leads.handle", "Xử lý, bỏ đánh dấu rác", "MSD RT AH"))
_r("customer_app", "App khách hàng",
   view=("customer_app.view", "Xem cấu hình, mã QR và số liệu app khách", "M D"),
   configure=("customer_app.configure", "Cấu hình app khách hàng", ""))

_g("Lịch hẹn")
_r("bookings", "Lịch hẹn (ngày, tuần, tháng)", "bookings",
   view=("bookings.view", "Xem lịch hẹn", "*"),
   add=("bookings.add", "Đặt lịch", "MSD RT"),
   edit=("bookings.edit", "Sửa, đổi lịch, đổi người làm", "MSD RT"),
   assign=("bookings.assign", "Phân công người thực hiện (Phân việc)", "MSD R L B"),
   confirm=("bookings.confirm", "Xác nhận lịch", "MSD RT"),
   cancel=("bookings.cancel", "Hủy lịch", "MSD RT"))
_r("reception", "Đón khách tại quầy",
   confirm=("bookings.check_in", "Ghi khách đã đến, khách không đến", "MSD R"))
_r("resources", "Phòng, giường, ghế, máy",
   view=("resources.view", "Xem phòng, giường, ghế, máy", "*"),
   add=("resources.add", "Thêm phòng, giường, ghế, máy", "SD"),
   lock=("resources.lock", "Ngừng dùng phòng, giường, ghế, máy", "SD"),
   unlock=("resources.unlock", "Dùng lại phòng, giường, ghế, máy", "SD"))

_g("Dịch vụ")
_r("services", "Danh mục dịch vụ", "services",
   view=("services.view", "Xem danh mục dịch vụ", "*"),
   add=("services.add", "Thêm dịch vụ vào danh mục", "S"),
   edit=("services.edit", "Sửa thông tin dịch vụ (tên, mô tả, thời lượng, phòng máy)", "S"),
   hide=("services.deactivate", "Ngừng hoạt động dịch vụ", ""),
   restore=("services.restore", "Cho dịch vụ hoạt động lại", ""))
_r("service_price", "Giá bán của dịch vụ", "services",
   edit=("services.price", "Đổi giá bán, thuế suất trong bảng giá và gói", ""))
_r("service_commission", "Nhóm hoa hồng của dịch vụ", "services",
   edit=("services.commission", "Đổi nhóm, tỷ lệ hoa hồng gắn với dịch vụ", "H"))
_r("service_cost", "Giá vốn, định mức vật tư",
   view=("stock.value", "Xem giá vốn, giá trị tồn kho", "M D AH"),
   edit=("services.materials", "Sửa định mức vật tư của dịch vụ", ""))
_r("packages", "Liệu trình, gói dịch vụ", "services",
   view=("packages.view", "Xem gói, liệu trình", "MSD RT B LK AH C"),
   add=("packages.add", "Thêm gói, liệu trình", "S"),
   edit=("packages.edit", "Sửa, ngừng bán gói, liệu trình", "S"))
_r("package_sales", "Bán gói cho khách",
   add=("packages.sell", "Bán gói, liệu trình cho khách", "MSD R"))
_r("customer_services", "Dịch vụ khách hàng sử dụng", "customer_services",
   note="Kỹ thuật viên: chỉ khách và dịch vụ mình phụ trách; giá lấy từ bảng giá.",
   view=("customer_services.view", "Xem dịch vụ, kế hoạch của khách", "MSD R B LK C AH"),
   add=("customer_services.add", "Thêm dịch vụ cho khách", "MSD R B LK AH"),
   edit=("customer_services.edit", "Sửa dịch vụ của khách", "MSD R B LK AH"),
   assign=("customer_services.performer", "Đổi người thực hiện dịch vụ của khách", "MSD R AH"),
   confirm=("customer_services.confirm", "Xác nhận khách đồng ý dịch vụ phát sinh tiền", "MSD R B AH"),
   cancel=("customer_services.cancel", "Hủy dịch vụ của khách", "MSD R B AH"))
_r("customer_service_price", "Giá trên dịch vụ của khách",
   edit=("customer_services.price", "Đổi đơn giá, giảm giá trên dịch vụ của khách", "MSD R AH"))
_r("sessions", "Buổi thực hiện dịch vụ", "customer_services",
   add=("sessions.add", "Ghi nhận buổi thực hiện", "MSD R B LK P AH"),
   edit=("sessions.edit", "Sửa ghi chú, kết quả buổi thực hiện", "MSD B LK P"),
   confirm=("sessions.complete", "Xác nhận hoàn thành dịch vụ", "MSD R B LK AH"),
   cancel=("sessions.undo", "Bỏ xác nhận hoàn thành (ghi nhầm)", "MSD"))
_r("discounts", "Giảm giá vượt mức",
   add=("discounts.request", "Xin giảm giá vượt mức cho phép", "MSD R B AH"),
   approve=("discounts.approve", "Duyệt giảm giá vượt mức", "MSD"),
   reject=("discounts.reject", "Từ chối giảm giá vượt mức", "MSD"))
_r("revenue", "Doanh thu của lần làm dịch vụ",
   edit=("revenue.record", "Ghi nhận doanh thu: tiền thu, giảm giá, người tham gia và tỷ lệ chia", "MSD R AH"))
_r("commission_policy", "Chính sách hoa hồng",
   view=("commissions.policy_view", "Xem chính sách hoa hồng", "MSD AH"),
   configure=("commissions.configure", "Cấu hình chính sách hoa hồng (tỷ lệ, cách tính, ngày hiệu lực)", "H"))

_g("Hồ sơ dịch vụ")
_r("records", "Hồ sơ dịch vụ, điều trị", "records",
   view=("records.view", "Xem hồ sơ dịch vụ, điều trị", "MSD R LK BP"),
   add=("records.add", "Mở hồ sơ mới", "MSD R LK BP"),
   edit=("records.edit", "Sửa thông tin hồ sơ", "MSD R LK BP"),
   assign=("records.assign", "Chuyển người phụ trách hồ sơ", "MSD R B"))
_r("records_therapy", "Hồ sơ massage, vật lý trị liệu", "records",
   view=("records.therapy", "Xem hồ sơ massage, vật lý trị liệu", "MSD R LK BP"))
_r("records_aesthetic", "Hồ sơ thẩm mỹ", "records",
   view=("records.aesthetic", "Xem hồ sơ thẩm mỹ", "MSD R LK BP"))
_r("records_dental", "Hồ sơ nha khoa", "records",
   view=("records.dental", "Xem hồ sơ nha khoa", "M D R BP"))
_r("records_notes", "Ghi chú trong hồ sơ",
   add=("records.notes_add", "Thêm ghi chú vào hồ sơ", "MSD R LK BP"))
_r("records_files", "Hình ảnh, tài liệu đính kèm hồ sơ", "records",
   view=("records.files", "Xem tệp đính kèm hồ sơ (phim, ảnh trước/sau, cam kết)", "MSD LK BP"),
   add=("records.files_add", "Tải tệp lên hồ sơ", "MSD LK BP"),
   hide=("records.files_delete", "Gỡ tệp khỏi hồ sơ (vẫn lưu lịch sử)", "MSD LK BP"))
_r("records_clinical", "Chẩn đoán, chỉ định, phác đồ",
   note="Quyết định chuyên môn: chỉ bác sĩ được ghi.",
   view=("records.clinical_view", "Xem chẩn đoán, chỉ định, phác đồ", "MSD LK BP"),
   edit=("records.clinical", "Ghi chẩn đoán, chỉ định, chống chỉ định, phác đồ", "B"),
   lock=("records.close", "Đóng hồ sơ (quyết định chuyên môn)", "B"),
   unlock=("records.reopen", "Mở lại hồ sơ đã đóng", "B"))
_r("follow_ups", "Hẹn tái khám", "records",
   view=("follow_ups.view", "Xem lịch tái khám", "MSD R LK BP"),
   add=("follow_ups.add", "Hẹn tái khám", "MSD R LK BP"),
   edit=("follow_ups.edit", "Dời, hoãn, hủy, ghi đã tái khám", "MSD R LK BP"))

_g("Chăm sóc khách hàng")
_r("care", "Việc chăm sóc, telesale", "care",
   view=("care.view", "Xem việc chăm sóc", "MSD RT B G"),
   add=("care.add", "Tạo việc chăm sóc", "MSD RT"),
   edit=("care.work", "Ghi kết quả chăm sóc, hẹn gọi lại", "MSD RT B G"),
   assign=("care.assign", "Giao lại, đổi việc chăm sóc của người khác", "MSD"))
_r("care_auto", "Chăm sóc tự động",
   view=("care.settings_view", "Xem cấu hình chăm sóc tự động", "MSD"),
   configure=("care.configure", "Cấu hình chia khách, tạo việc tự động", ""))
_r("inbox", "Hộp thư Messenger, Zalo, web",
   view=("inbox.view", "Xem hộp thư", "MSD RT"),
   edit=("inbox.reply", "Trả lời, nhận xử lý hội thoại", "MSD RT"))
_r("calls", "Tổng đài, cuộc gọi, ghi âm", "calls",
   view=("calls.view", "Xem cuộc gọi, nghe ghi âm", "MSD RT"),
   edit=("calls.score", "Sửa bản chép lời, chấm lại cuộc gọi", "MSD"),
   configure=("calls.configure", "Cấu hình tổng đài, kịch bản chấm", ""))
_r("calls_settings", "Cấu hình tổng đài (xem)",
   view=("calls.settings_view", "Xem cấu hình tổng đài", "MSD"))
_r("guides", "Kịch bản cuộc gọi",
   view=("guides.view", "Xem kịch bản cuộc gọi", "MSD RT B G LK P"),
   edit=("guides.edit", "Thêm, sửa kịch bản", "MSD"),
   hide=("guides.delete", "Xóa kịch bản", "MSD"),
   approve=("guides.approve", "Duyệt kịch bản để dùng", "MSD"))
_r("recalls", "Nhắc tái khám",
   view=("recalls.view", "Xem danh sách khách cần nhắc", "MSD RT"),
   edit=("recalls.contact", "Ghi kết quả nhắc, gửi tin nhắc", "MSD RT"),
   configure=("recalls.configure", "Cấu hình chu kỳ nhắc", ""))
_r("recall_results", "Kết quả nhắc tái khám",
   view=("recalls.results", "Xem kết quả nhắc tái khám", "MSD RT G AH"))
_r("feedback", "Đánh giá của khách",
   view=("feedback.view", "Xem đánh giá của khách", "MSD G AH"),
   edit=("feedback.handle", "Ghi xử lý đánh giá thấp", "MSD"))

_g("Tiền và hàng")
_r("cashier", "Thu ngân, phiếu thu, đặt cọc", "payments",
   view=("payments.view", "Xem tiền thu trong ngày, két", "C AH"),
   add=("payments.collect", "Thu tiền (tiền mặt, chuyển khoản, thẻ, đặt cọc, tạm ứng)", "C AH"),
   confirm=("payments.confirm", "Xác nhận tiền chuyển khoản, thẻ đã về", "C AH"),
   cancel=("payments.void", "Hủy phiếu thu ghi nhầm", "MSD H"),
   print_=("payments.print", "In phiếu thu", "C AH"),
   lock=("payments.close_drawer", "Chốt két", "C AH"))
_r("refunds", "Hoàn tiền", "payments",
   add=("refunds.request", "Lập phiếu hoàn tiền (chờ phê duyệt)", "AH"),
   approve=("refunds.approve", "Phê duyệt hoàn tiền", "H"),
   reject=("refunds.reject", "Từ chối hoàn tiền", "H"))
_r("expenses", "Phiếu chi", "payments",
   view=("expenses.view", "Xem phiếu chi", "MSD R AH"),
   add=("expenses.add", "Lập phiếu chi", "MSD R AH"),
   approve=("expenses.large", "Chi khoản lớn, chuyển khoản, mọi loại chi (không có: chỉ khoản nhỏ tiền mặt)", "MSD AH"),
   cancel=("expenses.void", "Hủy phiếu chi", "MSD AH"),
   configure=("expenses.recurring", "Khai chi phí định kỳ", "MSD AH"))
_r("suppliers", "Nhà cung cấp",
   view=("suppliers.view", "Xem nhà cung cấp", "MSD R AH B LK"),
   add=("suppliers.add", "Thêm nhà cung cấp", "MSD AH"),
   edit=("suppliers.edit", "Sửa nhà cung cấp", "MSD AH"))
_r("invoices", "Hóa đơn điện tử", "payments",
   view=("invoices.view", "Xem hóa đơn", "MSD R AH"),
   add=("invoices.create", "Lập hóa đơn nháp", "MSD R AH"),
   edit=("invoices.edit", "Sửa, bỏ hóa đơn nháp", "MSD R AH"),
   confirm=("invoices.issue", "Phát hành hóa đơn", "MSD R AH"),
   cancel=("invoices.correct", "Hủy, thay thế, điều chỉnh hóa đơn đã phát hành", "MSD AH"),
   configure=("invoices.configure", "Cấu hình hóa đơn, chữ ký số, thuế suất", ""))
_r("materials", "Danh mục vật tư",
   add=("materials.add", "Thêm vật tư", "MSD AH"),
   edit=("materials.edit", "Sửa vật tư", "MSD AH"))
_r("stock", "Kho", "stock",
   view=("stock.view", "Xem tồn kho", "MSD R AH B LK"),
   add=("stock.receive", "Nhập kho", "MSD R AH"),
   edit=("stock.use", "Xuất dùng vật tư", "MSD R AH B LK"),
   confirm=("stock.count", "Kiểm kê, điều chỉnh tồn", "MSD AH"),
   hide=("stock.write_off", "Xuất hủy", "MSD AH"),
   cancel=("stock.void", "Hủy phiếu nhập", "MSD AH"))
_r("labo", "Đơn labo", "stock",
   view=("labo.view", "Xem đơn labo", "MSD R AH B LK"),
   add=("labo.add", "Đặt labo", "MSD R AH B LK"),
   edit=("labo.edit", "Nhận, gắn, làm lại labo", "MSD R AH B LK"),
   cancel=("labo.cancel", "Hủy đơn labo", "MSD R AH B LK"))
_r("accounting", "Kế toán: chứng từ, kết nối phần mềm, đối soát",
   view=("accounting.view", "Xem chứng từ, đồng bộ, đối soát", "M D AH"),
   edit=("accounting.operate", "Đồng bộ, đối soát, xử lý lỗi", "AH"),
   configure=("accounting.sandbox", "Sửa môi trường thử của phần mềm kế toán", ""))
_r("accounting_reports", "Báo cáo doanh thu, kế toán", "reports",
   view=("reports.accounting", "Xem doanh thu ngày, tháng, theo nhân viên, theo CTV", "MSD AH"))
_r("debts", "Công nợ", "reports",
   view=("debts.view", "Xem công nợ khách hàng", "MSD AH"))
_r("profit", "Lãi lỗ, lợi nhuận", "reports",
   view=("profit.view", "Xem lãi lỗ, lợi nhuận", "M D AH"))
_r("books", "Khóa sổ kế toán",
   view=("books.view", "Xem trạng thái khóa sổ", "MSD AH"),
   lock=("books.lock", "Khóa sổ: không sửa được tiền và hàng của các ngày đã chốt", "AH"),
   unlock=("books.unlock", "Mở lại ngày đã khóa sổ", "H"))
_r("tax", "Số liệu thuế",
   view=("tax.view", "Xem số liệu thuế", "M D AH"),
   add=("tax.prepare", "Lập số liệu thuế của kỳ", "AH"),
   confirm=("tax.check", "Kiểm tra số liệu thuế", "M D AH"),
   approve=("tax.approve", "Duyệt số liệu thuế", "AH"),
   unlock=("tax.reopen", "Mở lại kỳ thuế đã duyệt", ""))

_g("Nhân sự")
_r("staff", "Danh sách, hồ sơ nhân viên", "staff",
   view=("staff.view", "Xem hồ sơ nhân viên", "MSD L AH"),
   add=("staff.add", "Thêm nhân viên", "S"),
   edit=("staff.edit", "Sửa thông tin nhân viên", "S"),
   lock=("staff.lock", "Cho nhân viên nghỉ việc (khóa)", ""),
   unlock=("staff.unlock", "Cho nhân viên làm lại (mở khóa)", ""))
_r("staff_title", "Chức danh", "staff",
   edit=("staff.title", "Gán, đổi chức danh", "S"))
_r("staff_department", "Phòng ban", "staff",
   edit=("staff.department", "Gán, đổi phòng ban", "S"))
_r("staff_transfer", "Chuyển nhân viên giữa các cơ sở", "staff",
   assign=("staff.transfer", "Chuyển nhân viên sang cơ sở khác", ""))
_r("staff_skills", "Kỹ năng, chứng chỉ", "staff",
   edit=("staff.skills", "Sửa kỹ năng, chứng chỉ của nhân viên", "S"))
_r("teams", "Nhóm nhân viên", "staff",
   view=("teams.view", "Xem nhóm nhân viên", "MSD L"),
   add=("teams.add", "Thêm nhóm", "S"),
   edit=("teams.edit", "Đổi tên, ngừng dùng nhóm", "S"),
   assign=("teams.assign", "Phân nhân viên vào nhóm, chọn trưởng nhóm", "S"))
_r("accounts", "Tài khoản đăng nhập", "staff",
   view=("accounts.view", "Xem tài khoản đăng nhập", "MSD"),
   add=("accounts.create", "Tạo tài khoản cho nhân viên cấp dưới", ""),
   edit=("accounts.edit", "Sửa tài khoản cấp dưới (nhân viên gắn với tài khoản)", ""),
   lock=("accounts.lock", "Khóa tài khoản cấp dưới", ""),
   unlock=("accounts.unlock", "Mở khóa tài khoản cấp dưới", ""),
   configure=("accounts.password", "Đặt lại mật khẩu, xác thực hai lớp cho cấp dưới", ""))
_r("accounts_role", "Vai trò và cơ sở của tài khoản", "staff",
   assign=("accounts.role", "Đổi vai trò, cơ sở của tài khoản cấp dưới", ""))
_r("shifts", "Ca làm việc", "staff",
   view=("shifts.view", "Xem ca làm việc", "*"),
   add=("shifts.add", "Xếp ca", "MSD"),
   cancel=("shifts.cancel", "Hủy ca", "MSD"),
   approve=("shifts.week_approve", "Duyệt đăng ký lịch tuần", "MSD"),
   reject=("shifts.week_reject", "Từ chối đăng ký lịch tuần", "MSD"))
_r("team_schedule", "Lịch làm việc của nhân viên", "staff",
   view=("schedule.team_view", "Xem lịch làm việc của người khác", "MSD R L"))
_r("attendance", "Chấm công", "attendance",
   view=("attendance.view", "Xem chấm công của nhân viên", "MSD AH"),
   add=("attendance.self", "Tự check-in, check-out", "*"),
   edit=("attendance.manual", "Ghi, sửa giờ chấm công cho người khác", "M D"),
   import_=("attendance.import", "Nhập dữ liệu từ máy chấm công", "MSD"),
   configure=("attendance.configure", "Cấu hình máy chấm công, Wi-Fi chấm công", ""))
_r("timesheet", "Bảng công", "attendance",
   view=("timesheet.view", "Xem bảng công", "MSD AH"),
   edit=("timesheet.manage", "Sửa bảng công (bắt buộc ghi lý do)", "AH"),
   configure=("timesheet.standard", "Nhập số công chuẩn của tháng", "MSD AH"))
_r("leave_own", "Nghỉ phép của mình", own=True,
   view=("leave.own_view", "Xem đơn nghỉ phép, phép còn lại của mình", "*"),
   add=("leave.own_add", "Thêm đơn nghỉ phép của mình", "*"),
   edit=("leave.own_edit", "Sửa đơn của mình (nháp, chờ duyệt, bị trả lại)", "*"),
   confirm=("leave.own_send", "Gửi đơn nghỉ phép của mình", "*"),
   cancel=("leave.own_withdraw", "Thu hồi đơn của mình khi chưa duyệt", "*"))
_r("leave_staff", "Nghỉ phép của nhân viên", "leave",
   note="Không ai tự duyệt đơn của mình; đơn của quản lý do chủ spa duyệt.",
   view=("leave.view", "Xem đơn nghỉ phép của nhân viên", "MSD AH"),
   add=("leave.staff_add", "Thêm đơn nghỉ phép cho nhân viên", "MSD"),
   edit=("leave.staff_edit", "Sửa đơn nghỉ phép của nhân viên khi chưa duyệt", "S"),
   approve=("leave.approve", "Duyệt nghỉ phép", "MSD"),
   reject=("leave.reject", "Từ chối, trả lại đơn nghỉ phép", "MSD"),
   cancel=("leave.cancel_approved", "Hủy, điều chỉnh đơn đã duyệt", "MSD"),
   configure=("leave.configure", "Cấu hình chính sách, số ngày phép", ""))
_r("payroll", "Bảng lương", "payroll",
   view=("payroll.view", "Xem bảng lương", "AH"),
   edit=("payroll.salary", "Nhập, sửa lương cơ bản, phụ cấp", "AH"),
   lock=("payroll.close", "Chốt bảng lương", "AH"),
   unlock=("payroll.reopen", "Mở lại bảng lương đã chốt", ""),
   confirm=("payroll.pay", "Ghi nhận đã chi lương", "AH"),
   configure=("payroll.configure", "Cài đặt cách tính lương, bảo hiểm, ngày lễ", "AH"))
_r("payroll_adjust", "Thưởng, phạt", "payroll",
   add=("payroll.adjust", "Thêm khoản thưởng, phạt", "AH"),
   cancel=("payroll.adjust_delete", "Bỏ khoản thưởng, phạt", "AH"))
_r("payslips", "Phiếu lương của mình", own=True,
   view=("payroll.own", "Xem phiếu lương của mình", "*"))
_r("commissions", "Công và hoa hồng", "commissions",
   view=("commissions.view_all", "Xem hoa hồng của nhân viên", "MSD AH"),
   edit=("commissions.adjust", "Điều chỉnh hoa hồng tháng chưa chốt (bắt buộc lý do)", "AH"),
   confirm=("commissions.pay", "Ghi nhận đã trả hoa hồng", "AH"),
   approve=("commissions.approve", "Duyệt bảng hoa hồng đã chốt", "MSD H"),
   reject=("commissions.reject", "Trả lại bảng hoa hồng đã chốt", "MSD H"),
   lock=("commissions.close", "Chốt bảng hoa hồng tháng", "MSD AH"),
   unlock=("commissions.reopen", "Mở lại tháng hoa hồng đã chốt", "H"))
_r("commissions_own", "Hoa hồng của mình", own=True,
   view=("commissions.own", "Xem hoa hồng của mình", "*"))

_g("Nội bộ")
_r("chat", "Tin nhắn nội bộ", note="Chỉ đọc được cuộc trò chuyện mình tham gia, kể cả chủ spa.",
   view=("chat.use", "Nhắn tin nội bộ", "*"))
_r("drive", "Tài liệu nội bộ",
   view=("drive.use", "Mở tài liệu được chia sẻ, tài liệu của mình", "*"),
   add=("drive.folders", "Tạo thư mục dùng chung", "MSD AH"))
_r("assistant", "Trợ lý AI nội bộ",
   view=("assistant.use", "Hỏi trợ lý AI (chỉ trả lời trong phạm vi được xem)", "*"))
_r("ai_sales", "AI gợi ý gọi khách", "care",
   view=("ai.sales", "Xem AI gợi ý gọi ai, nói gì", "MSD RT"))
_r("ai_calls", "AI tự gọi điện cho khách",
   view=("ai.calls_view", "Xem các đợt AI gọi và kết quả", "MSD RT"),
   configure=("ai.calls_manage", "Lập, bật, dừng đợt AI gọi", "MSD"))
_r("ai_accounting", "AI rà sổ, đọc hóa đơn, đối chiếu sao kê",
   view=("ai.accounting", "Dùng AI hỗ trợ kế toán (thêm quyền xem của từng phần)", "AH"))
_r("ai_owner", "Bản tin điều hành",
   view=("ai.brief", "Xem bản tin điều hành và dự báo", "MSD"),
   assign=("ai.assign", "Giao việc từ bản tin", "MSD"))
_r("ai_settings", "Cài đặt trợ lý AI",
   configure=("ai.settings", "Nhập khóa AI, bật tắt từng phần", ""))
_r("tickets", "Nghiệm thu, yêu cầu thay đổi",
   view=("tickets.view", "Xem lỗi, yêu cầu thay đổi, bàn giao", "MSD"),
   edit=("tickets.manage", "Ghi, cập nhật lỗi và yêu cầu thay đổi", "MSD"),
   approve=("tickets.approve", "Duyệt yêu cầu thay đổi, xác nhận nghiệm thu", ""))

_g("Marketing")
_r("marketing", "Kế hoạch, chiến dịch, nội dung", "marketing",
   view=("marketing.view", "Xem kế hoạch, chiến dịch, nội dung", "MSD G B"),
   add=("marketing.add", "Lập kế hoạch, soạn nội dung mới", "MSD G"),
   edit=("marketing.manage", "Sửa kế hoạch, nội dung, nhập kết quả", "MSD G"),
   confirm=("marketing.publish", "Đánh dấu đã đăng nội dung đã duyệt", "MSD G"),
   approve=("marketing.approve", "Phê duyệt kế hoạch và nội dung", "MSD"),
   reject=("marketing.reject", "Trả lại kế hoạch và nội dung", "MSD"))
_r("marketing_review", "Kiểm duyệt chuyên môn nội dung y khoa",
   approve=("marketing.review", "Kiểm duyệt chuyên môn nội dung y khoa", "B"))
_r("landing", "Landing page, bài trên website", "marketing",
   edit=("landing.edit", "Soạn landing page, bài website", "MSD G"),
   confirm=("landing.publish", "Đưa landing page lên mạng", "MSD"))
_r("comments", "Bình luận mạng xã hội", "marketing",
   view=("comments.view", "Xem bình luận", "MSD RT G"),
   edit=("comments.handle", "Xử lý bình luận", "MSD RT G"))
_r("sources", "Nguồn khách, chi phí quảng cáo", "reports",
   view=("sources.view", "Xem hiệu quả nguồn khách, quảng cáo", "MSD RT G AH"),
   edit=("sources.edit", "Nhập chi phí, số liệu quảng cáo", "MSD G"))

_g("Cấu hình")
_r("companies", "Doanh nghiệp, thương hiệu",
   view=("companies.view", "Xem doanh nghiệp, thương hiệu", "*"),
   add=("companies.add", "Thêm doanh nghiệp", ""),
   edit=("companies.edit", "Sửa doanh nghiệp, thương hiệu", ""))
_r("branches", "Cơ sở, chi nhánh",
   view=("branches.view", "Xem cơ sở", "*"),
   add=("branches.add", "Thêm cơ sở", ""),
   edit=("branches.edit", "Sửa cơ sở, giờ mở cửa, loại hình", ""),
   hide=("branches.delete", "Xóa (ẩn) cơ sở", ""),
   restore=("branches.restore", "Phục hồi cơ sở đã xóa", ""))
_r("business_models", "Mô hình kinh doanh, trường hồ sơ",
   view=("business_models.view", "Xem tổng quan theo mô hình", "MSD AH"),
   configure=("business_models.configure", "Sửa trường hồ sơ theo mô hình", ""))
_r("category_leads", "Trưởng hạng mục",
   view=("category_leads.view", "Xem trưởng hạng mục", "MSD"),
   assign=("category_leads.assign", "Chọn trưởng hạng mục", ""))
_r("permissions", "Phân quyền",
   note="Chỉ chủ doanh nghiệp đổi được, không cấp cho vai trò khác.",
   view=("permissions.view", "Xem bảng phân quyền", "M D H"),
   configure=("permissions.configure", "Đổi vai trò, quyền, phạm vi dữ liệu", ""))
_r("channels", "Kênh chat, ZNS",
   view=("channels.view", "Xem kênh chat, ZNS", "M D"),
   configure=("channels.configure", "Cấu hình kênh chat, ZNS", ""))
_r("knowledge", "Tri thức cho AI",
   view=("knowledge.view", "Xem tri thức, chính sách", "*"),
   configure=("knowledge.configure", "Thêm, sửa tri thức cho AI", ""))
_r("automation", "Tự động hóa",
   view=("automation.view", "Xem quy trình tự động và nhật ký", "MSD"),
   edit=("automation.manage", "Tạm dừng, chạy lại quy trình tự động", "MSD"))
_r("system", "Tình trạng hệ thống",
   view=("system.view", "Xem tình trạng hệ thống", "M D"),
   configure=("system.backup", "Chạy sao lưu", ""))

_g("Bảo mật")
_r("audit", "Nhật ký thay đổi dữ liệu",
   view=("audit.view", "Xem lịch sử thao tác (ai sửa gì, lúc nào)", "AH"))
_r("access_log", "Nhật ký truy cập dữ liệu khách, cảnh báo",
   view=("security.view", "Xem ai mở dữ liệu khách, cảnh báo bảo mật", ""),
   configure=("security.configure", "Cấu hình cảnh báo bảo mật", ""))
_r("logins", "Nhật ký đăng nhập",
   view=("logins.view", "Xem nhật ký đăng nhập", "M"),
   unlock=("logins.unlock", "Mở khóa đăng nhập sớm", ""))


@dataclass(frozen=True)
class Permission:
    key: str
    label: str
    group: str
    row: str
    action: str
    default: tuple[str, ...]


PERMISSIONS: dict[str, Permission] = {}
for _row in ROWS:
    for _action, _cell in _row.cells.items():
        assert _cell.key not in PERMISSIONS, _cell.key
        PERMISSIONS[_cell.key] = Permission(_cell.key, _cell.label, _row.group, _row.id, _action, _cell.default)

# --------------------------------------------------------------------------- limits nobody can grant past

# Professional decisions are not the owner's by right: an owner who is not a doctor does not sign a diagnosis, nor check
# medical content. They have these only when their account is linked to an employee in the doctors' department.
NOT_IMPLICIT_FOR_OWNER = {"records.clinical", "records.close", "records.reopen", "marketing.review"}
_CLINICAL_NEVER = tuple(r for r in ("manager", "receptionist", "telesale", "technician", "marketing", "accountant",
                                    "assistant", "cashier", "chief_accountant"))
_EVERY_BASE = (*_CLINICAL_NEVER, "doctor")
# Base roles that can never be given a permission, whoever asks (also not as an exception for one account).
NEVER: dict[str, tuple[str, ...]] = {
    "refunds.request": ("cashier", "manager", "receptionist"),
    "refunds.approve": ("cashier", "manager", "receptionist"),
    "refunds.reject": ("cashier", "manager", "receptionist"),
    "commissions.configure": ("cashier", "receptionist"),
    "books.lock": ("cashier", "manager", "receptionist"),
    "books.unlock": ("cashier", "manager", "receptionist"),
    "audit.view": ("receptionist",),
    # Who handles money at the desk or books customers does not approve or adjust commission.
    "commissions.approve": ("cashier", "receptionist"),
    "commissions.reject": ("cashier", "receptionist"),
    "commissions.adjust": ("cashier", "receptionist"),
    "commissions.reopen": ("cashier", "receptionist"),
    # Professional qualification.
    "marketing.review": _CLINICAL_NEVER,
    "records.clinical": _CLINICAL_NEVER,
    "records.close": _CLINICAL_NEVER,
    "records.reopen": _CLINICAL_NEVER,
    # Nobody but the owner decides who may do what: no way to raise one's own rights.
    "permissions.configure": _EVERY_BASE,
    # Removing a customer is the owner's alone, one at a time; whoever may restore still can.
    "customers.delete": _EVERY_BASE,
    "ai.settings": _EVERY_BASE,  # the key costs money and decides what leaves the spa
}

# --------------------------------------------------------------------------- permissions that used to be one checkbox

# Old key -> what it covered. The migration copies the owner's stored choices to each of them; the old rows stay.
SPLIT: dict[str, tuple[str, ...]] = {
    "customers.edit": ("customers.add", "customers.edit", "customers.notes_add", "customers.notes_edit", "customers.status",
                       "customers.merge_request", "leads.view", "leads.handle", "care.add"),
    "customers.assign": ("customers.assign", "customers.transfer"),
    "customers.merge": ("customers.merge", "customers.merge_approve", "customers.merge_reject"),
    "customers.delete": ("customers.delete", "customers.restore"),
    "reports.export": ("reports.export", "dashboard.export"),
    "payments.collect": ("payments.collect", "payments.view", "payments.confirm", "payments.print", "payments.close_drawer"),
    "refunds.approve": ("refunds.approve", "refunds.reject"),
    "reports.accounting": ("reports.accounting", "debts.view", "profit.view", "commissions.view_all",
                           "commissions.policy_view", "timesheet.view"),
    "books.lock": ("books.lock", "books.unlock"),
    "commissions.approve": ("commissions.approve", "commissions.reject"),
    "timesheet.manage": ("timesheet.manage", "timesheet.view"),
    "collaborators.manage": ("collaborators.view", "collaborators.add", "collaborators.edit", "collaborators.lock",
                             "collaborators.unlock"),
    "staff.manage": ("staff.view", "staff.add", "staff.edit", "staff.lock", "staff.unlock", "staff.title",
                     "staff.department", "staff.skills", "accounts.view", "accounts.create", "accounts.edit",
                     "accounts.lock", "accounts.unlock", "accounts.password", "accounts.role"),
    "automation.manage": ("automation.manage", "automation.view"),
    "tickets.manage": ("tickets.manage", "tickets.view"),
    "care.view_all": ("care.assign",),
    "marketing.manage": ("marketing.manage", "marketing.view", "marketing.add", "marketing.publish", "landing.edit",
                         "comments.handle", "sources.edit"),
    "marketing.approve": ("marketing.approve", "marketing.reject", "landing.publish"),
    "records.view": ("records.view", "follow_ups.view"),
    "records.edit": ("records.edit", "records.add", "records.assign", "records.notes_add", "sessions.add", "follow_ups.add",
                     "follow_ups.edit"),
    "records.files": ("records.files", "records.files_add", "records.files_delete"),
}
# Old keys that said whose data, not which action: they are data scopes now. key -> (resource, scope when granted,
# scope when withdrawn).
SPLIT_SCOPES: dict[str, tuple[tuple[str, str, str], ...]] = {
    "customers.everyone": (("customers", "branch", "assigned"), ("records", "branch", "assigned")),
    "customers.money": (("customers", "financial", "assigned"),),
    "care.view_all": (("care", "branch", "assigned"),),
}
# What spas that existed before migration 0031 could already do (kept for them as stored choices).
LEGACY_GRANTS: tuple[tuple[str, str], ...] = (
    ("manager", "payments.collect"), ("receptionist", "payments.collect"),
    ("manager", "audit.view"), ("accountant", "refunds.approve"),
)

# --------------------------------------------------------------------------- data scopes

SCOPES: dict[str, str] = {
    "all": "Toàn hệ thống", "company": "Theo doanh nghiệp", "brand": "Theo thương hiệu", "branch": "Cơ sở được giao",
    "selected": "Chọn cơ sở cụ thể", "department": "Phòng ban của mình", "team": "Nhóm mình phụ trách",
    "assigned": "Của mình (được giao hoặc trực tiếp làm)", "performed": "Chỉ phần mình trực tiếp làm",
    "financial": "Của mình và khách đến, trả tiền ở cơ sở", "self": "Chỉ của mình", "none": "Không xem",
}
SCOPE_NAMES = {"all": "ALL_SYSTEM", "company": "COMPANY", "brand": "BRAND", "branch": "BRANCH", "selected": "SELECTED_BRANCHES",
               "department": "DEPARTMENT", "team": "TEAM", "assigned": "ASSIGNED", "performed": "PERFORMED", "self": "SELF",
               "financial": "FINANCIAL_RELATED", "none": "NONE"}
_PLACES = ("all", "company", "brand", "branch", "selected")
BRANCH_KINDS = _PLACES
# The whole system, a company, a brand, a list of branches: only the owner and the accountants. Managers and the desk
# work in the branches given to their account; every other role on its own customers and its own records.
WIDE_ROLES = frozenset({"owner", "accountant", "chief_accountant"})
DESK_ROLES = frozenset({"manager", "manager_spa", "manager_dental", "receptionist", "cashier"})
# What belongs to the branch, not to a person: the price list, the stock, the figures, the campaigns.
SHARED_RESOURCES = frozenset({"services", "payments", "stock", "reports", "marketing"})


@dataclass(frozen=True)
class Resource:
    key: str
    label: str
    kinds: tuple[str, ...]
    defaults: dict[str, str]
    # Actions that may reach less than what can be seen (a manager sees the timesheet of the branch but approves less).
    actions: dict[str, str] = field(default_factory=dict)
    action_defaults: dict[str, dict[str, str]] = field(default_factory=dict)


def _defaults(other: str, **by_scope: str) -> dict[str, str]:
    out = {key: other for key in CODES.values()}
    for scope, codes in by_scope.items():
        for role in _codes(codes):
            out[role] = scope
    return out


RESOURCES: dict[str, Resource] = {r.key: r for r in (
    Resource("customers", "Khách hàng", (*_PLACES, "department", "team", "assigned", "performed", "financial", "self", "none"),
             _defaults("assigned", branch="MSD R", team="L", financial="C AH")),
    Resource("bookings", "Lịch hẹn", (*_PLACES, "department", "team", "assigned", "performed", "self", "none"),
             _defaults("branch", performed="K B P", assigned="G", team="L")),
    Resource("services", "Danh mục dịch vụ", ("all", "branch", "none"), _defaults("branch"),
             {"edit": "Thêm, sửa danh mục"}, {"edit": _defaults("branch")}),
    Resource("customer_services", "Dịch vụ khách hàng, buổi thực hiện",
             (*_PLACES, "department", "team", "assigned", "performed", "financial", "none"),
             _defaults("branch", assigned="K B P T G", team="L", financial="C AH"),
             {"edit": "Thêm, sửa, xác nhận hoàn thành"},
             {"edit": _defaults("branch", performed="K L P", assigned="B T G", financial="C AH")}),
    Resource("records", "Hồ sơ dịch vụ, điều trị", (*_PLACES, "team", "assigned", "performed", "none"),
             _defaults("assigned", branch="MSD R", team="L")),
    Resource("care", "Việc chăm sóc, telesale", (*_PLACES, "team", "assigned", "none"),
             _defaults("assigned", branch="MSD")),
    Resource("calls", "Cuộc gọi, ghi âm", (*_PLACES, "team", "self", "none"), _defaults("self", branch="MSD")),
    Resource("staff", "Nhân viên, tài khoản, lịch làm việc", (*_PLACES, "department", "team", "self", "none"),
             _defaults("branch", team="L", self="K B P G"),
             {"edit": "Thêm, sửa nhân viên"}, {"edit": _defaults("branch", team="L", self="K B P G T")}),
    Resource("attendance", "Chấm công, bảng công", (*_PLACES, "department", "team", "self", "none"),
             _defaults("branch", team="L", self="K B P G T")),
    Resource("leave", "Nghỉ phép", (*_PLACES, "department", "team", "self", "none"),
             _defaults("branch", team="L", self="K B P G T"),
             {"edit": "Thêm, sửa đơn", "approve": "Duyệt, từ chối đơn"},
             {"edit": _defaults("branch", team="L", self="K B P G T"),
              "approve": _defaults("branch", team="L", self="K B P G T")}),
    Resource("payroll", "Lương", (*_PLACES, "self", "none"), _defaults("branch", self="L K B P G T")),
    Resource("commissions", "Hoa hồng", (*_PLACES, "department", "team", "self", "none"),
             _defaults("branch", team="L", self="K B P G T")),
    Resource("payments", "Thu chi, hóa đơn", (*_PLACES, "none"), _defaults("branch")),
    Resource("stock", "Kho, labo", (*_PLACES, "none"), _defaults("branch")),
    Resource("reports", "Doanh thu, báo cáo", (*_PLACES, "none"), _defaults("branch")),
    Resource("marketing", "Marketing", (*_PLACES, "none"), _defaults("branch")),
)}


def _staff_kinds(resource: Resource, defaults_from: str) -> tuple[str, ...]:
    if resource.key in SHARED_RESOURCES:
        return ("branch", "none")
    kinds = ["team"] if defaults_from == "team_lead" else []
    if defaults_from == "telesale" and resource.key in ("bookings", "staff"):
        kinds.append("branch")  # the free hours, to book a visit: a colleague's customer shows without a name
    return tuple(k for k in resource.kinds if k in (*kinds, "assigned", "performed", "self", "none"))


def works(resource: Resource, defaults_from: str) -> tuple[str, ...]:
    """The kinds a stored choice may have for this role; any other one gives way to the role's default."""
    if defaults_from in WIDE_ROLES or defaults_from in DESK_ROLES:
        return resource.kinds  # always inside the account's branches
    return _staff_kinds(resource, defaults_from)


def offered(resource: Resource, defaults_from: str) -> tuple[str, ...]:
    """The kinds the owner may choose for this role."""
    if defaults_from in WIDE_ROLES:
        keep = (*_PLACES, "assigned", "financial", "self", "none")
    elif defaults_from in DESK_ROLES:
        keep = ("branch", "assigned", "self", "none", "financial" if defaults_from == "cashier" else "team")
        if defaults_from == "receptionist":
            keep = ("branch", "assigned", "self", "none")
    else:
        keep = _staff_kinds(resource, defaults_from)
    kinds = [k for k in resource.kinds if k in keep]
    if "assigned" in kinds or "performed" in kinds:
        kinds = [k for k in kinds if k != "self"]  # the same records under two names
    if defaults_from in ("telesale", "marketing"):
        kinds = [k for k in kinds if k != "performed"]  # they do no service themselves
    return tuple(kinds)
