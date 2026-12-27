// Thin fetch wrapper for the spa API (/api/v1). Errors come back as ApiError with the server's code.

const TOKEN_KEY = 'spa.token'

export class ApiError extends Error {
  constructor(status, code, message, details) {
    super(message)
    this.status = status
    this.code = code
    this.details = details || {}
  }
}

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (token) => localStorage.setItem(TOKEN_KEY, token)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

export async function api(path, { method = 'GET', body, params, token: explicitToken, reason } = {}) {
  const url = new URL(`/api/v1${path}`, window.location.origin)
  for (const [key, value] of Object.entries(params || {})) {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, value)
  }
  const headers = {}
  // explicitToken: the short-lived token between the password and the 2FA code (not a session)
  const token = explicitToken || getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (reason) headers['X-Export-Reason'] = encodeURIComponent(reason)
  // A file (Blob) goes as it is, e.g. the attlog file copied off a time clock; anything else as JSON.
  const raw = body instanceof Blob
  if (body !== undefined) headers['Content-Type'] = raw ? 'application/octet-stream' : 'application/json'

  let res
  try {
    res = await fetch(url, { method, headers, body: body === undefined || raw ? body : JSON.stringify(body) })
  } catch {
    throw new ApiError(0, 'network', 'Không kết nối được máy chủ')
  }
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (res.status === 401 && token && !explicitToken) {
    clearToken()
    window.dispatchEvent(new Event('spa:logout'))
  }
  if (!res.ok) {
    const err = data?.error
    // The owner may have changed this account's permissions a moment ago: the menu and the buttons catch up at once.
    if (res.status === 403) window.dispatchEvent(new Event('spa:forbidden'))
    const message = err?.message || (Array.isArray(data?.detail) ? data.detail.map((d) => d.msg).join('; ') : res.statusText)
    throw new ApiError(res.status, err?.code || `http_${res.status}`, message, err?.details)
  }
  return data
}

const WEAK_PASSWORD = {
  too_short: 'Mật khẩu cần ít nhất 10 ký tự',
  too_long: 'Mật khẩu quá dài (tối đa 200 ký tự)',
  common: 'Mật khẩu này quá phổ biến, dễ bị đoán: chọn mật khẩu khác',
  repetitive: 'Mật khẩu lặp lại cùng ký tự',
  sequence: 'Mật khẩu là dãy số liên tiếp, dễ bị đoán',
  personal: 'Mật khẩu quá giống tên hoặc email',
}

/** The Vietnamese names of what the server says is missing. */
const missing = (d, names) => (d.missing || []).map((k) => names[k] || k).join(', ')

const MESSAGES = {
  network: 'Không kết nối được máy chủ',
  chat_not_found: 'Không tìm thấy cuộc trò chuyện, hoặc bạn không còn trong nhóm',
  chat_self: 'Không nhắn cho chính mình được',
  chat_group_name: 'Đặt tên nhóm (tối đa 100 ký tự)',
  chat_group_empty: 'Chọn ít nhất một người vào nhóm',
  chat_group_too_big: 'Nhóm tối đa 200 người',
  chat_admin_only: 'Chỉ quản trị viên của nhóm mới sửa được nhóm',
  chat_not_group: 'Đây là trò chuyện riêng, không phải nhóm',
  chat_empty: 'Nhập nội dung hoặc đính kèm tệp',
  chat_too_long: 'Tin nhắn quá dài (tối đa 4.000 ký tự)',
  message_not_yours: 'Chỉ thu hồi được tin của chính mình',
  customer_not_yours: 'Khách này không thuộc danh sách của bạn, hoặc chưa có lịch hẹn, phiếu thu nào ở cơ sở của bạn',
  person_not_found: 'Không tìm thấy người này, hoặc tài khoản đã bị khóa',
  folder_not_found: 'Không tìm thấy thư mục, hoặc bạn không có quyền xem',
  file_not_found: 'Không tìm thấy tệp, hoặc bạn không có quyền xem',
  file_missing: 'Tệp không còn trên máy chủ',
  folder_view_only: 'Bạn chỉ có quyền xem thư mục này',
  file_view_only: 'Bạn không có quyền sửa hay xóa tệp này',
  drive_top_forbidden: 'Chỉ chủ spa, quản lý và kế toán tạo được thư mục chung cấp trên cùng',
  drive_access_forbidden: 'Chỉ chủ spa hoặc người tạo thư mục mới đổi được ai được xem',
  drive_folder_required: 'Mở một thư mục chung rồi mới tải tệp lên',
  drive_name: 'Tên cần từ 1 đến 200 ký tự',
  folder_not_empty: 'Thư mục còn tệp hoặc thư mục con: xóa chúng trước',
  file_type_blocked: (d) => `Không lưu được loại tệp ${d?.extension || 'này'} (tệp chạy được hoặc trang web có thể chứa mã độc)`,
  file_too_large: (d) => `Tệp quá lớn, tối đa ${d?.max_mb ?? 25} MB`,
  file_empty: 'Tệp rỗng',
  drive_quota_full: 'Dung lượng lưu trữ của spa đã đầy: xóa bớt tệp hoặc tăng DRIVE_QUOTA_MB',
  too_many_attempts: (d) => `Nhập sai quá nhiều lần. Thử lại sau ${d?.minutes ?? 15} phút, hoặc nhờ chủ spa mở khóa`,
  weak_password: (d) => WEAK_PASSWORD[d?.reason] || 'Mật khẩu chưa đủ mạnh',
  wrong_password: 'Mật khẩu hiện tại không đúng',
  same_password: 'Mật khẩu mới phải khác mật khẩu hiện tại',
  invalid_mfa_code: 'Mã không đúng hoặc đã dùng. Xem mã mới trên ứng dụng (kiểm tra giờ điện thoại)',
  mfa_setup_required: 'Cần bật xác thực hai lớp trước khi dùng hệ thống',
  mfa_required: 'Vai trò của bạn bắt buộc dùng xác thực hai lớp, không tắt được',
  mfa_already_enabled: 'Xác thực hai lớp đã bật',
  mfa_not_started: 'Bấm bắt đầu cài đặt trước',
  mfa_not_enabled: 'Xác thực hai lớp chưa bật',
  session_ended: 'Phiên đăng nhập đã kết thúc (đổi mật khẩu hoặc đăng xuất mọi thiết bị). Đăng nhập lại',
  invalid_credentials: 'Sai email hoặc mật khẩu',
  role_forbidden: 'Tài khoản của bạn không có quyền làm việc này',
  permission_denied: (d) => `Bạn không có quyền này${d?.label ? `: ${d.label}` : ''}. Chủ spa cấp ở Cấu hình → Phân quyền`,
  role_above_yours: 'Bạn chỉ quản lý được nhân viên và tài khoản cấp dưới của mình',
  own_record: 'Không tự sửa hồ sơ nhân sự của chính mình',
  own_attendance: 'Không tự sửa, tự duyệt chấm công của chính mình',
  service_other_model: (d) => `Dịch vụ ${d?.model_label || 'này'} không thuộc mô hình của bạn`,
  service_shared: (d) => `Cơ sở ${d?.branch || 'khác'} cũng dùng dịch vụ này nên chỉ chủ spa sửa được`,
  service_needs_confirmation: 'Khách đã đồng ý kế hoạch này: thay đổi làm đổi tiền phải do lễ tân, bác sĩ hoặc quản lý xác nhận',
  performer_required: 'Chọn người thực hiện dịch vụ',
  not_started: 'Buổi này chưa bắt đầu',
  branch_required: 'Chọn cơ sở',
  owner_permissions_fixed: 'Quyền của chủ doanh nghiệp không đổi được',
  role_name_taken: 'Đã có vai trò trùng tên',
  role_name_required: 'Nhập tên vai trò',
  role_source: 'Chọn vai trò làm nền',
  role_in_use: (d) => `Vai trò đang có ${d?.accounts ?? ''} tài khoản dùng: chuyển họ sang vai trò khác trước`,
  role_built_in: 'Không ngừng được vai trò có sẵn',
  role_other_base: 'Vai trò này không cùng nhóm với vai trò nền của tài khoản',
  reason_required: 'Ghi lý do thay đổi (ít nhất 3 ký tự)',
  scope_too_wide: 'Chỉ chủ và kế toán được xem toàn hệ thống, doanh nghiệp, thương hiệu; vai trò này chỉ xem phần của mình hoặc cơ sở được giao',
  org_scope_too_wide: 'Chỉ tài khoản kế toán được xem toàn hệ thống, doanh nghiệp, thương hiệu. Hãy chọn đích danh cơ sở cho tài khoản này',
  scope_not_available: 'Phạm vi này không áp dụng cho loại dữ liệu đó',
  scope_branches_required: 'Chọn ít nhất một cơ sở',
  scope_beyond_organization: 'Không vượt được phạm vi tổ chức của tài khoản: cơ sở này chưa được giao',
  scope_ref_required: 'Chọn doanh nghiệp hoặc thương hiệu',
  team_name_taken: 'Cơ sở đã có nhóm trùng tên',
  team_member: 'Người này không vào nhóm của cơ sở được',
  model_not_yours: 'Bạn không làm mô hình này',
  branch_forbidden: 'Tài khoản của bạn thuộc chi nhánh khác',
  employee_busy: 'Nhân viên đã có lịch vào giờ này',
  customer_busy: 'Khách đã có lịch khác trùng giờ',
  resource_unavailable: 'Hết phòng / máy / ghế trống vào giờ này',
  employee_not_on_shift: 'Nhân viên không có ca vào giờ này',
  employee_not_qualified: 'Nhân viên chưa được giao làm dịch vụ này',
  start_too_soon: 'Giờ này đã qua hoặc quá sát giờ',
  start_too_far: 'Ngày quá xa, chưa mở lịch',
  version_mismatch: 'Lịch vừa được người khác sửa, hãy tải lại',
  hold_expired: 'Giữ chỗ đã hết hạn',
  invalid_transition: 'Không đổi được trạng thái này',
  plan_not_found: 'Không tìm thấy kế hoạch điều trị',
  plan_item_not_found: 'Không tìm thấy dòng kế hoạch',
  plan_items: 'Kế hoạch cần ít nhất một dòng còn phải làm (tối đa 50 dòng)',
  plan_title: 'Kế hoạch cần có tên',
  plan_closed: 'Kế hoạch đã xong hoặc đã hủy',
  plan_not_draft: 'Chỉ báo giá mới chuyển sang "khách đồng ý" được',
  quote_already_sent: 'Bản này đã gửi rồi. Sửa báo giá sẽ thành bản mới để gửi lại',
  invalid_valid_until: 'Ngày hết hiệu lực không được ở quá khứ',
  version_not_found: 'Không tìm thấy bản báo giá này',
  refund_reason_required: 'Ghi lý do hoàn tiền',
  refund_self_approval: 'Không tự duyệt đề nghị của mình: cần kế toán trưởng khác hoặc chủ spa duyệt',
  refund_already_decided: 'Đề nghị này đã được xử lý rồi',
  refund_reject_reason_required: 'Ghi lý do từ chối',
  refund_needs_approval: 'Hoàn tiền phải qua đề nghị và có người duyệt',
  refund_request_not_found: 'Không tìm thấy đề nghị hoàn tiền',
  invalid_range: 'Ngày kết thúc trước ngày bắt đầu',
  range_too_long: 'Xem tối đa một năm mỗi lần',
  plan_not_accepted: 'Khách chưa đồng ý kế hoạch này: bấm "Khách đồng ý" trước',
  plan_item_locked: 'Dòng này đã làm hoặc đã bỏ, không sửa được',
  plan_item_not_done: 'Dòng này chưa làm',
  plan_other_customer: 'Kế hoạch này của khách khác',
  booking_already_linked: 'Lượt hẹn này đã gắn với một dòng kế hoạch khác',
  discount_needs_manager: (d) => `Giảm trên ${d?.max_pct ?? 10}% cần chủ spa hoặc quản lý`,
  invalid_discount: 'Số giảm phải từ 0 đến thành tiền của dòng',
  invalid_quantity: 'Số lượng từ 1 đến 100',
  installments_total: (d) => `Tổng các kỳ trả góp phải bằng giá trị kế hoạch${d ? ` (${Number(d.plan_vnd).toLocaleString('vi-VN')}đ, đang là ${Number(d.schedule_vnd).toLocaleString('vi-VN')}đ)` : ''}`,
  installment_days: 'Hai kỳ trả góp trùng ngày',
  cancel_reason_required: 'Cần ghi lý do dừng điều trị',
  // Nghiệp vụ kế toán (Excel): phân quyền, thu tiền, hoa hồng, CTV.
  permission_never_allowed: 'Không cấp được quyền này cho vai trò đó (giới hạn chuyên môn, tổ chức)',
  payment_exceeds_due: (d) => `Số thu vượt số khách còn phải trả${d?.due_vnd != null ? ` (${Number(d.due_vnd).toLocaleString('vi-VN')}đ)` : ''}. Nếu khách gửi trước, chọn loại khoản thu Tạm ứng hoặc Đặt cọc.`,
  payment_duplicate: (d) => `Vừa có phiếu thu giống hệt cho khách này${d?.receipt_no ? ` (${d.receipt_no})` : ''}. Kiểm tra lại để không thu trùng.`,
  deposit_needs_service: 'Tiền đặt cọc phải gắn với một lịch hẹn hoặc kế hoạch điều trị',
  deposit_after_service: 'Dịch vụ đã làm xong: đây là thu tiền dịch vụ, không phải đặt cọc',
  advance_unlinked: 'Tiền tạm ứng không gắn với lịch hẹn hay kế hoạch cụ thể; muốn gắn thì chọn Đặt cọc',
  service_not_done: 'Dịch vụ chưa làm xong: thu trước thì chọn loại khoản thu Đặt cọc',
  invalid_purpose: 'Loại khoản thu không hợp lệ',
  collaborator_not_found: 'Không tìm thấy mã CTV này',
  not_a_collaborator: 'Mã này là nhân viên, không phải cộng tác viên',
  collaborator_inactive: 'Cộng tác viên này đã ngừng hoạt động',
  collaborator_role_mismatch: 'Vai trò CTV chỉ dành cho cộng tác viên; nhân viên chọn vai trò khác',
  staff_duplicate: 'Một người được ghi hai lần trong cùng một vai trò',
  invalid_share: 'Tỷ lệ / số phần phải lớn hơn 0',
  booking_not_done: 'Lịch đã hủy hoặc khách không đến: không ghi nhận nhân viên tham gia',
  invalid_effective_from: 'Ngày hiệu lực không hợp lệ',
  invalid_group: 'Chỉ xem theo ngày hoặc theo tháng',
  refund_exceeds_paid: (d) => `Không hoàn quá số khách đã trả${d ? ` (${Number(d.paid_vnd).toLocaleString('vi-VN')}đ)` : ''}`,
  invalid_method: 'Hình thức thanh toán không hợp lệ',
  payment_not_found: 'Không tìm thấy phiếu',
  payment_voided: 'Phiếu này đã hủy',
  payment_in_closed_drawer: 'Két chứa phiếu này đã chốt: làm phiếu hoàn tiền thay vì hủy',
  void_reason_required: 'Cần ghi lý do hủy phiếu',
  cash_not_confirmed: 'Tiền mặt được kiểm khi chốt két',
  kept_more_than_counted: 'Không để lại két nhiều hơn số đếm được',
  drawer_changed: 'Vừa có phiếu mới trong lúc đếm: xem lại số két phải có rồi chốt lại',
  // Phase 2: suppliers, expenses, stock, lab orders.
  supplier_not_found: 'Không tìm thấy nhà cung cấp',
  supplier_name: 'Cần tên nhà cung cấp',
  supplier_exists: 'Đã có nhà cung cấp tên này',
  invalid_supplier_kind: 'Loại nhà cung cấp không hợp lệ',
  invalid_category: 'Khoản chi không hợp lệ',
  expense_description: 'Cần ghi nội dung chi',
  supplier_required: 'Chọn nhà cung cấp / labo được trả',
  recurring_not_found: 'Không tìm thấy khoản chi cố định',
  expense_future: 'Không ghi khoản chi ở ngày tương lai',
  cash_expense_today: 'Tiền mặt chỉ chi trong ngày hôm nay (đã lệch két thì ghi lý do khi chốt)',
  invalid_period: 'Kỳ không hợp lệ (tháng 2026-12 hoặc quý 2026-Q4)',
  petty_cash_only: (d) => `Lễ tân chỉ chi tiền mặt việc nhỏ${d ? ` (tối đa ${Number(d.limit_vnd).toLocaleString('vi-VN')}đ)` : ''}; khoản khác nhờ chủ hoặc kế toán`,
  expense_not_found: 'Không tìm thấy phiếu chi',
  expense_voided: 'Phiếu chi đã hủy rồi',
  expense_in_closed_drawer: 'Két có khoản chi này đã chốt, không hủy được nữa',
  invalid_day_of_month: 'Ngày trả từ 1 đến 28',
  invalid_quantity: 'Số lượng phải lớn hơn 0, tối đa 3 số lẻ',
  material_not_found: 'Không tìm thấy vật tư',
  invalid_material_category: 'Nhóm vật tư không hợp lệ',
  material_fields: 'Cần mã, tên và đơn vị',
  material_exists: 'Đã có vật tư mã này',
  norm_duplicate: 'Một vật tư bị chọn hai lần',
  receipt_lines: 'Phiếu nhập cần từ 1 đến 100 dòng',
  lot_required: (d) => `${d?.material || 'Vật tư này'}: cần nhập số lô / số seri`,
  expired_goods: (d) => `${d?.material || 'Hàng'} đã hết hạn, không nhập kho`,
  goods_receipt_not_found: 'Không tìm thấy phiếu nhập',
  goods_receipt_voided: 'Phiếu nhập đã hủy rồi',
  receipt_stock_used: 'Hàng của phiếu này đã được dùng: không hủy được, hãy kiểm kê',
  lot_insufficient: (d) => `Lô này không đủ${d ? ` (còn ${d.left})` : ''}`,
  lot_not_found: 'Không tìm thấy lô hàng',
  invalid_reason: 'Lý do không hợp lệ',
  lab_order_not_found: 'Không tìm thấy đơn labo',
  supplier_not_lab: 'Nhà cung cấp này không phải labo',
  lab_due_past: 'Ngày hẹn trả đã qua',
  lab_description: 'Cần ghi làm gì',
  lab_not_sent: 'Chỉ đơn còn ở labo mới làm được việc này',
  lab_not_received: 'Hàng labo chưa về',
  remake_reason_required: 'Cần ghi lý do làm lại',
  closing_note_required: 'Két lệch: cần ghi lý do',
  no_follow_up_needed: 'Đánh giá này không cần gọi lại',
  already_followed_up: 'Đã có người gọi lại khách này',
  invalid_review_url: 'Link đánh giá Google phải bắt đầu bằng https://',
  not_started: 'Lịch chưa tới giờ bắt đầu',
  not_your_booking: 'Đây không phải lịch của bạn',
  customer_exists: (d) => d.full_name ? `Số điện thoại này đã có khách: ${d.code ? `${d.code} ` : ''}${d.full_name} (${d.phone})${d.hidden ? ', hồ sơ đang bị xóa (ẩn)' : ''}` : 'Số điện thoại này đã có khách',
  merge_same_customer: 'Chọn hai hồ sơ khác nhau',
  merge_reason_required: 'Ghi lý do vì sao hai hồ sơ là một người',
  merge_pending: 'Một trong hai hồ sơ đang chờ duyệt gộp',
  merge_request_not_found: 'Không tìm thấy đề nghị gộp',
  merge_decided: 'Đề nghị này đã được xử lý',
  merge_self_approval: 'Người khác phải duyệt đề nghị gộp do bạn tạo',
  merge_reject_reason_required: 'Ghi lý do từ chối gộp',
  customer_hidden: 'Hồ sơ khách này đã bị xóa (ẩn): phục hồi trước',
  customer_not_hidden: 'Hồ sơ này không bị xóa',
  customer_merged: 'Hồ sơ đã gộp vào hồ sơ khác, không phục hồi riêng được: xem hồ sơ được giữ',
  delete_reason_required: 'Ghi lý do xóa hồ sơ',
  customer_has_bookings: (d) => `Khách còn ${d.count} lịch hẹn sắp tới: hủy hoặc hoàn thành trước khi xóa hồ sơ`,
  customer_has_balance: (d) => `Khách còn ${d.balance_vnd > 0 ? 'nợ' : 'tiền gửi'} ${Math.abs(d.balance_vnd).toLocaleString('vi-VN')} đ: thu hoặc hoàn trước khi xóa hồ sơ`,
  period_locked: (d) => `Sổ đã khóa đến hết ${d.locked_through.split('-').reverse().join('/')}: không sửa, hủy, hoàn được giao dịch ngày ${d.day.split('-').reverse().join('/')}. Điều chỉnh bằng chứng từ hôm nay (đề nghị hoàn tiền, hóa đơn điều chỉnh) hoặc nhờ người có quyền khóa sổ mở khóa có lý do.`,
  period_lock_future: 'Chỉ khóa sổ đến hết hôm qua',
  period_unlock_reason_required: 'Mở lại kỳ đã khóa cần ghi lý do',
  permission_denied: 'Vai trò của bạn chưa được cấp quyền này (chủ spa cấp trong Cấu hình > Phân quyền)',
  branch_name_exists: (d) => `Đã có chi nhánh tên "${d.name}"${d.is_active === false ? ' (đang tắt: bật lại thay vì tạo mới)' : ''}`,
  branch_address_exists: (d) => `Địa chỉ này đã là của chi nhánh "${d.name}"${d.is_active === false ? ' (đang tắt)' : ''}`,
  invalid_email: 'Email không đúng định dạng',
  invalid_date_of_birth: 'Ngày sinh không hợp lệ',
  name_required: 'Chưa nhập tên',
  contact_hidden: 'Vai trò của bạn không sửa được thông tin liên hệ của khách',
  invalid_assignee: 'Tài khoản này không nhận khách được (đã khóa hoặc không thuộc spa)',
  invalid_branch: 'Chi nhánh không tồn tại hoặc đang tắt',
  note_required: 'Hãy ghi nội dung',
  owner_permissions_fixed: 'Chủ spa luôn có mọi quyền, không sửa được',
  not_category_lead: 'Bạn không phụ trách hạng mục này',
  payroll_month_closed: 'Bảng lương tháng này đã chốt: chủ spa cần mở lại trước khi sửa',
  payroll_month_open: 'Bảng lương tháng này chưa chốt',
  commission_not_closed: 'Chốt hoa hồng tháng này trước khi chốt bảng lương',
  pay_terms_missing: (d) => `Chưa nhập mức lương cho: ${(d.employees || []).join(', ')}`,
  salary_voucher_exists: (d) => `Tháng này đã có phiếu chi lương ghi tay ${(d.vouchers || []).join(', ')} (${Number(d.amount_vnd || 0).toLocaleString('vi-VN')}đ). Ghi thêm thì Lãi lỗ tính lương hai lần`,
  salary_already_recorded: (d) => `Lương tháng này đã ghi bằng phiếu ${d.voucher_no} từ bảng lương. Ghi thêm thì Lãi lỗ tính lương hai lần`,
  payroll_expense_recorded: (d) => `Đã ghi phiếu chi lương${d.voucher_no ? ` ${d.voucher_no}` : ''}: hủy phiếu chi đó trước`,
  payroll_nothing_to_record: 'Không có khoản lương nào để ghi chi',
  salary_required: 'Nhập lương tháng',
  hourly_rate_required: 'Nhập lương một giờ',
  invalid_workdays: 'Số công chuẩn từ 20 đến 27',
  invalid_hours_per_day: 'Số giờ một ngày từ 1 đến 10',
  invalid_holiday: 'Ngày lễ phải có dạng 2027-01-01',
  invalid_dependents: 'Số người phụ thuộc từ 0 đến 20',
  adjustment_note_required: 'Ghi rõ khoản này là gì',
  employee_other_branch: 'Nhân viên thuộc chi nhánh khác',
  lead_not_member: 'Tài khoản này không còn hoạt động trong spa',
  invalid_phone: 'Số điện thoại không hợp lệ',
  messaging_window_closed: 'Đã quá 24 giờ từ tin cuối của khách, Messenger không cho gửi. Hãy gọi điện cho khách.',
  ai_disabled: 'Kênh này đang tắt AI',
  shift_overlap: 'Ca này trùng với ca khác của nhân viên',
  network_not_allowed: 'Hãy kết nối Wi-Fi công ty để chấm công',
  week_has_bookings: (d) => `Ngày ${d.day.split('-').reverse().join('/')} nhân viên còn lịch hẹn với khách ngoài giờ đã đăng ký, hãy chuyển lịch hẹn trước`,
  invalid_month_workdays: 'Số công chuẩn của tháng từ 1 đến 31',
  week_out_of_range: 'Chỉ đăng ký được từ tuần này đến 4 tuần tới',
  shift_has_bookings: 'Ca này còn lịch hẹn, hãy chuyển hoặc hủy lịch trước',
  employee_on_leave: (d) => `Nhân viên nghỉ phép ngày ${d.day ? d.day.split('-').reverse().join('/') : 'này'} (đã duyệt): không xếp ca được`,
  leave_has_bookings: (d) => {
    const p = (n) => String(n).padStart(2, '0')
    const when = (iso) => { const t = new Date(iso); return `${p(t.getHours())}:${p(t.getMinutes())} ngày ${p(t.getDate())}/${p(t.getMonth() + 1)}` }
    const list = (d.bookings || []).slice(0, 3).map((b) => `${b.customer} · ${b.service} · ${when(b.start_at)}`)
    const more = (d.bookings?.length || 0) > 3 ? ` và ${d.bookings.length - 3} lịch khác` : ''
    return `Còn lịch hẹn với nhân viên trong những ngày này: ${list.join('; ')}${more}. Chuyển cho người khác hoặc đổi ngày ở trang Lịch hẹn rồi duyệt lại`
  },
  leave_day_attended: (d) => `Nhân viên đã chấm công ngày ${(d.days || []).map((x) => x.split('-').reverse().join('/')).join(', ')}: bỏ ngày đã đi làm ra khỏi đơn (từ chối đơn này, tạo đơn mới)`,
  leave_balance_exceeded: (d) => `Không đủ ngày phép năm ${d.year || ''}: còn ${d.remaining ?? 0} ngày (tính cả đơn đang chờ). Phần còn lại chọn nghỉ không lương`,
  leave_overlap: 'Trùng ngày với một đơn nghỉ khác (đang chờ hoặc đã duyệt)',
  leave_dates: 'Ngày kết thúc phải từ ngày bắt đầu trở đi',
  leave_too_long: 'Mỗi đơn tối đa 60 ngày',
  leave_out_of_range: 'Đơn phải bắt đầu trong vòng 1 tháng trước đến 1 năm tới',
  leave_started: 'Đơn đã bắt đầu nghỉ, không rút lại được',
  own_leave: 'Đơn của chính bạn do chủ spa hoặc quản lý khác duyệt',
  not_own_leave: 'Bạn chỉ xem và gửi đơn nghỉ của mình',
  no_employee_record: 'Tài khoản của bạn chưa gắn với hồ sơ nhân viên: nhờ chủ spa gắn ở Cấu hình → Tài khoản',
  shift_ended: 'Ca đã kết thúc, không hủy được (đã tính vào chấm công)',
  shift_already_attended: 'Nhân viên đã chấm công ca này, không hủy được',
  service_code_taken: 'Mã dịch vụ đã tồn tại',
  employee_code_taken: 'Mã nhân viên đã tồn tại',
  employee_has_account: 'Nhân viên này đã có tài khoản',
  email_taken: 'Email đã được dùng',
  weak_password: 'Mật khẩu cần ít nhất 8 ký tự',
  cannot_change_self: 'Không tự sửa tài khoản của chính mình ở đây',
  owner_only: 'Tài khoản chủ spa không sửa được ở đây',
  settings_owner_only: 'Chỉ chủ spa được sửa cấu hình',
  invalid_serial: 'Số serial chỉ gồm chữ và số, đúng như trên máy (Thông tin hệ thống → Số serial)',
  device_exists: 'Máy chấm công này đã được thêm',
  invalid_ip: 'Địa chỉ IP chưa đúng: nhập IP hoặc dải IP, cách nhau bằng dấu phẩy',
  invalid_pin: 'Mã trên máy chỉ gồm chữ và số',
  file_too_large: 'File quá lớn (tối đa 5 MB)',
  no_punches: 'Không thấy lần chấm nào: hãy chọn file attlog.dat lấy từ máy chấm công',
  single_owner: 'Hệ thống chỉ có một tài khoản chủ spa: tài khoản đã cài đặt hệ thống',
  channel_account_exists: 'Kênh này đã được kết nối',
  widget_config_invalid: 'Cài đặt khung chat chưa hợp lệ: kiểm tra mã màu, link chính sách và địa chỉ website (dạng https://spa.vn, không có đường dẫn phía sau)',
  membership_missing: 'Tài khoản đã bị khóa hoặc chưa được cấp quyền',
  name_required: 'Cần nhập tên',
  last_branch: 'Đây là chi nhánh cuối cùng đang hoạt động, không tắt được',
  branch_has_bookings: (d) => `Chi nhánh còn ${d.count ?? ''} lịch hẹn sắp tới: hãy chuyển hoặc hủy trước khi tắt`,
  branch_has_channels: (d) => `Chi nhánh còn ${d.count ?? ''} kênh chat đang bật: hãy tắt hoặc chuyển kênh sang chi nhánh khác trước`,
  charged_by_front_desk: 'Số tiền khách trả do lễ tân / quản lý nhập',
  assistant_is_performer: 'Phụ tá phải là người khác với người làm dịch vụ',
  not_completed: 'Lịch chưa hoàn thành',
  invalid_amount: 'Số tiền không hợp lệ',
  invalid_percent: 'Phần trăm từ 0 đến 100, tối đa 2 số lẻ',
  invalid_month: 'Tháng không hợp lệ',
  month_not_over: 'Tháng này chưa kết thúc, chưa chốt được',
  month_has_open_bookings: (d) => `Còn ${d.count ?? ''} lịch trong tháng chưa xử lý (giữ chỗ / đã xác nhận / đang làm): hãy đánh dấu hoàn thành, không đến hoặc hủy trước khi chốt`,
  commission_month_closed: (d) => `Hoa hồng tháng ${d.month ? d.month.split('-').reverse().join('/') : 'này'} đã chốt: chủ spa hoặc kế toán trưởng mở lại (ghi lý do) trước khi sửa`,
  commission_month_open: 'Tháng này chưa chốt',
  no_employee: 'Tài khoản chưa gắn với hồ sơ nhân viên',
  call_script_all_branches_only: 'Kịch bản dùng chung mọi chi nhánh: chỉ chủ spa hoặc quản lý toàn hệ thống sửa được',
  invalid_call_script: 'Kịch bản chưa hợp lệ: mỗi tiêu chí cần tên, mô tả và trọng số 1-5 (tối đa 15 tiêu chí)',
  invalid_recording_prefix: 'Địa chỉ ghi âm phải bắt đầu bằng https://',
  nothing_to_score: 'Cuộc gọi này không có ghi âm hay bản ghi lời nói để chấm',
  invalid_range: 'Chọn khoảng tối đa 3 tháng',
  invalid_profit_range: 'Chọn khoảng tối đa 1 năm, ngày bắt đầu không sau ngày kết thúc',
  report_all_branches_only: 'Báo cáo gồm mọi chi nhánh: chỉ chủ spa hoặc quản lý toàn hệ thống dùng được',
  zalo_oa_missing: 'Cần kết nối Zalo OA của spa trước (Cấu hình → Kênh chat & ZNS)',
  no_report_recipients: 'Chưa ai liên kết Zalo để nhận báo cáo',
  invalid_time: 'Giờ không hợp lệ',
  record_not_found: 'Không tìm thấy hồ sơ, hoặc hồ sơ thuộc chi nhánh / mô hình bạn không phụ trách',
  accounting_whole_company_only: 'Kế toán tính cho cả công ty: cần tài khoản không giới hạn chi nhánh',
  accounting_start_future: 'Ngày bắt đầu đồng bộ không được sau hôm nay',
  outage_test_only: 'Chỉ kết nối thử mới mô phỏng mất kết nối được',
  mapping_entity: 'Loại bản ghi không hợp lệ',
  mapping_source: 'Trường CRM không hợp lệ',
  mapping_target: 'Tên trường bên kế toán: chữ, số, gạch dưới, tối đa 40 ký tự',
  mapping_target_duplicate: (d) => `Hai trường CRM cùng ghi vào "${d.target || ''}"`,
  mapping_identity_required: 'Mã định danh CRM phải luôn được ánh xạ (để truy xuất và chống trùng)',
  preview_empty: 'Chưa có bản ghi nào để xem thử',
  sync_item_not_found: 'Không tìm thấy bản ghi đồng bộ',
  sync_source_missing: 'Giao dịch CRM gốc không còn',
  sync_already_queued: 'Bản ghi này đang chờ gửi',
  ledger_entry_not_found: 'Không có bút toán này bên phần mềm kế toán',
  sandbox_only: 'Chỉ làm được trên phần mềm kế toán thử',
  sandbox_field: 'Bút toán không có trường này',
  tax_period_approved: 'Số liệu kỳ này đã duyệt và khóa: chủ spa mở lại kỳ (có lý do) trước khi lập lại',
  tax_period_checked: 'Số liệu đã kiểm tra: mở lại kỳ trước khi lập lại',
  tax_period_not_prepared: 'Chưa lập số liệu để kiểm tra',
  tax_period_not_checked: 'Số liệu cần được kiểm tra trước khi duyệt',
  tax_self_check: 'Người khác phải kiểm tra số liệu do bạn lập',
  tax_self_approval: 'Người duyệt phải khác người lập và người kiểm tra',
  tax_reopen_reason_required: 'Ghi lý do mở lại kỳ',
  tax_period_open: 'Kỳ này đang mở',
  service_not_offered_at_branch: (d) => `Chi nhánh ${d.branch || 'này'} không có mô hình ${d.model_label || 'của dịch vụ này'} (Cấu hình → Mô hình kinh doanh)`,
  model_not_at_branch: (d) => `Chi nhánh ${d.branch || 'này'} không chạy mô hình ${d.model_label || (d.models || []).join(', ')}`,
  model_not_yours: (d) => `Bạn không phụ trách mô hình ${d.model_label || 'này'}`,
  business_model_in_use: (d) => `Còn ${d.bookings} lịch hẹn sắp tới thuộc ${(d.models || []).join(', ')}: dời hoặc hủy trước khi tắt mô hình`,
  business_models_required: 'Mỗi chi nhánh phải chạy ít nhất một mô hình',
  invalid_business_model: 'Mô hình không hợp lệ',
  skill_outside_model: (d) => `Nhân viên không làm mô hình ${d.model_label || ''} nên không giao được dịch vụ ${d.service || ''}`,
  record_field_required: (d) => `Trường "${d.label || ''}" là bắt buộc`,
  record_fields_missing: (d) => `Cần điền trước khi đóng hồ sơ: ${(d.fields || []).join(', ')}`,
  field_label_required: 'Trường nào cũng cần có tên',
  field_label_duplicate: (d) => `Hai trường trùng tên "${d.label || ''}"`,
  field_hidden_required: (d) => `Trường "${d.label || ''}" đang ẩn thì không bắt buộc được`,
  field_options_required: (d) => `Trường "${d.label || ''}" cần ít nhất hai lựa chọn`,
  invalid_field_range: (d) => `Trường "${d.label || ''}": số nhỏ nhất lớn hơn số lớn nhất`,
  invalid_field_type: 'Loại trường không hợp lệ',
  record_closed: 'Hồ sơ đã đóng; người có thẩm quyền chuyên môn mở lại trước khi ghi thêm',
  record_title_required: 'Nhập tên hồ sơ',
  invalid_record_model: 'Chọn mô hình: nha khoa, thẩm mỹ hoặc vật lý trị liệu',
  unknown_record_field: 'Trường này không thuộc mô hình của hồ sơ',
  invalid_record_field: (d) => (d.min != null || d.max != null
    ? `"${d.label || 'Trường'}" phải từ ${d.min ?? '…'} đến ${d.max ?? '…'}` : `Giá trị của "${d.label || 'trường'}" không hợp lệ`),
  entry_body_required: 'Ghi nội dung buổi làm hoặc ghi chú',
  invalid_file_type: 'Chỉ nhận ảnh JPEG, PNG, WebP hoặc PDF (nội dung tệp phải đúng loại)',
  file_too_large: 'Tệp quá lớn',
  empty_file: 'Tệp rỗng',
  file_not_found: 'Không tìm thấy tệp (đã gỡ hoặc bạn không có quyền)',
  remove_reason_required: 'Ghi lý do gỡ tệp',
  follow_up_in_past: 'Ngày tái khám đã qua',
  follow_up_closed: 'Lịch tái khám này đã xong hoặc đã hủy',
  follow_up_not_found: 'Không tìm thấy lịch tái khám',
  invoice_settings_missing: 'Chưa khai báo thông tin hóa đơn: vào Cấu hình → Hóa đơn & thuế',
  invoice_seller_required: 'Cần tên công ty, mã số thuế và địa chỉ để lập hóa đơn',
  invalid_tax_code: 'Mã số thuế gồm 10 số, 10 số-3 số (chi nhánh) hoặc 12 số',
  invalid_series: 'Ký hiệu hóa đơn là 2 chữ in hoa, ví dụ AA',
  invalid_gateway: 'Cách gửi cơ quan thuế không hợp lệ',
  invalid_cit_rate: 'Thuế suất TNDN từ 0 đến 50%',
  invalid_vat_rate: 'Thuế suất GTGT không hợp lệ',
  invalid_vat_amount: 'Tiền thuế GTGT không được âm hay lớn hơn số tiền',
  vat_on_receipt: 'Thuế GTGT của hàng nhập ghi ở phiếu nhập kho, không ghi lại khi trả tiền nhà cung cấp',
  certificate_unreadable: 'Không đọc được chứng thư số: kiểm tra tệp .p12 / .pfx và mật khẩu',
  certificate_expired: 'Chứng thư số đã hết hạn',
  certificate_other_company: 'Chứng thư số không mang mã số thuế của công ty',
  certificate_missing: 'Chưa có chứng thư số để ký: vào Cấu hình → Hóa đơn & thuế',
  work_already_billed: 'Có dịch vụ đã nằm trong hóa đơn khác: tải lại rồi chọn lại',
  invoice_no_work: 'Chọn ít nhất một dịch vụ để lập hóa đơn',
  summary_nothing: 'Ngày này không còn dịch vụ nào chưa lập hóa đơn',
  summary_future_day: 'Chưa đến ngày này',
  summary_no_buyer: 'Hóa đơn tổng cuối ngày không ghi người mua',
  invoice_not_draft: 'Hóa đơn đã ký, không sửa được: dùng Thay thế hoặc Điều chỉnh',
  invoice_not_issued: 'Hóa đơn chưa ký',
  invoice_already_issued: 'Hóa đơn đã ký rồi',
  invoice_not_waiting: 'Hóa đơn không ở trạng thái chờ mã cơ quan thuế',
  invoice_amount_fixed: 'Chỉ hóa đơn thay thế / điều chỉnh mới sửa được số tiền',
  correction_pending: 'Đã có một bản thay thế / điều chỉnh đang soạn cho hóa đơn này',
  correction_reason_required: 'Ghi lý do thay thế / điều chỉnh',
  agreement_required: 'Người mua là doanh nghiệp: ghi văn bản thỏa thuận với người mua',
  adjustment_not_replaceable: 'Hóa đơn điều chỉnh không thay thế được: lập điều chỉnh mới cho hóa đơn gốc',
  invalid_adjustment_line: 'Mỗi dòng điều chỉnh cần nội dung và số tiền khác 0',
  invalid_authority_code: 'Mã cơ quan thuế gồm 10-64 chữ in hoa, số hoặc gạch ngang',
  buyer_company_required: 'Có mã số thuế người mua thì cần tên đơn vị',
  buyer_address_required: 'Người mua là đơn vị thì cần địa chỉ',
  invalid_id_number: 'Số CCCD gồm 12 số',
  tax_whole_company_only: 'Thuế tính cho cả công ty: chỉ chủ spa, quản lý hoặc kế toán toàn hệ thống xem được',
  recall_name_required: 'Đặt tên cho quy tắc nhắc',
  invalid_recall_days: 'Số ngày không hợp lệ (chu kỳ 7-1095 ngày, nhắc trước 0-60, nhắc lại sau 0-90)',
  recall_services_required: 'Chọn ít nhất một dịch vụ tính chu kỳ',
  recall_rule_exists: 'Đã có quy tắc trùng tên',
  recall_not_due: 'Khách này không còn trong danh sách đến hạn (có thể vừa quay lại)',
  invalid_recall_result: 'Kết quả liên hệ không hợp lệ',
  invalid_recall_method: 'Cách liên hệ không hợp lệ',
  recall_no_consent: 'Khách chưa đồng ý nhận liên hệ: không gửi tin hay gọi mời được (Nghị định 91/2020). Hỏi khách khi họ đến hoặc nhắn tới',
  recall_outside_hours: (d) => `Chỉ liên hệ từ ${d.hours?.[0] ?? 8}:00 đến ${d.hours?.[1] ?? 20}:00`,
  recall_call_back_day: 'Chọn ngày gọi lại (từ hôm nay)',
  recall_zns_not_configured: 'Chưa có mẫu ZNS "Nhắc tái khám": vào Cấu hình → Kênh chat & ZNS',
  recall_scheduled: 'Khách đã có lịch hẹn sắp tới',
  recall_stopped: 'Khách đã từ chối hoặc yêu cầu không liên hệ',
  recall_message_limit: 'Đã gửi đủ 3 tin nhắc cho lần đến hạn này',
  recall_sent_today: 'Hôm nay khách đã nhận một tin nhắc',
  invalid_view: 'Chế độ xem không hợp lệ',
  customer_not_found: 'Không tìm thấy khách, hoặc bạn không có quyền xem khách này',
  lead_stage: 'Giai đoạn không hợp lệ',
  lead_assignee: 'Người này không nhận được khách tiềm năng (chỉ lễ tân, telesale, marketing, quản lý, chủ)',
  lost_reason_required: 'Ghi lý do khách không thành',
  note_kind: 'Loại ghi chú không hợp lệ',
  note_body: 'Nhập nội dung ghi chú (tối đa 4000 ký tự)',
  records_forbidden: 'Chỉ bác sĩ, kỹ thuật viên đã làm cho khách và chủ được ghi hoặc xem hồ sơ dịch vụ',
  health_consent_required: 'Khách chưa đồng ý lưu thông tin sức khỏe: ghi nhận đồng ý trước (Nghị định 13/2023)',
  record_title: 'Nhập tiêu đề (tối đa 200 ký tự)',
  record_category: 'Loại hồ sơ không hợp lệ',
  record_too_long: 'Nội dung quá dài',
  record_locked: 'Hồ sơ đã khóa (chỉ người ghi sửa được trong 24 giờ). Ghi hồ sơ mới để đính chính',
  record_file_type: 'Chỉ nhận ảnh (JPG, PNG, WEBP, HEIC) hoặc PDF',
  record_chart: 'Phiếu chưa hợp lệ: kiểm tra lại răng, thang đau hoặc mức độ đã chọn',
  report_range: 'Chọn khoảng tối đa 1 năm, ngày bắt đầu trước ngày kết thúc',
  timezone_locked: 'Chi nhánh đã có ca làm hoặc lịch hẹn nên không đổi được múi giờ (giờ đã nhập sẽ bị lệch)',
  outside_opening_hours: 'Ngoài giờ mở cửa của cơ sở. Đổi giờ hẹn, hoặc sửa giờ mở cửa ở Cấu hình → Spa & chi nhánh',
  branch_has_staff: (d) => `Còn ${d?.employees ?? 0} nhân viên và ${d?.accounts ?? 0} tài khoản ở cơ sở này: chuyển sang cơ sở khác hoặc khóa trước`,
  branch_name_mismatch: 'Tên gõ vào chưa khớp tên cơ sở',
  role_above_yours: 'Bạn chỉ quản lý được tài khoản có vai trò thấp hơn mình',
  transcript_too_short: 'Bản ghi quá ngắn',
  automation_left_to_care: 'Việc này đang do “Chăm sóc tự động” làm: chỉnh ở Cấu hình → Chăm sóc tự động',
  automation_paused: 'Quy trình đang tạm dừng: bật lại rồi mới chạy được',
  automation_roles: 'Chọn ít nhất một vai trò',
  message_not_failed: 'Tin này không ở trạng thái lỗi',
  backup_key_missing: 'Máy chủ chưa đặt khóa mã hóa bản sao lưu',
  too_many_questions: 'Bạn đã hỏi quá nhiều trong giờ này, thử lại sau',
  buyer_tax_code_required: 'Hóa đơn công ty cần mã số thuế',
  invalid_api_url: 'Địa chỉ kết nối phải bắt đầu bằng https://',
  invalid_time: 'Giờ chưa đúng, ví dụ 21:30',
  content_plan_missing: 'Cần người phụ trách, hạn và yêu cầu trước khi lên kế hoạch',
  content_empty: 'Chưa có nội dung để duyệt',
  content_license: 'Ghi công cụ AI, giấy phép và sự đồng ý trước khi gửi duyệt',
  content_self_approval: 'Không tự duyệt nội dung của mình: cần người khác duyệt',
  content_same_approver: 'Duyệt cấp 2 phải là người khác với người duyệt cấp 1',
  content_medical_missing: 'Nội dung y tế cần bác sĩ duyệt đúng bản này trước khi đăng',
  content_translation_outdated: 'Bản gốc đã đổi: rà soát lại bản dịch trước',
  content_translation_exists: 'Đã có bản dịch ngôn ngữ này',
  content_note_required: 'Ghi cần sửa gì',
  content_stage: 'Không làm được bước này ở trạng thái hiện tại',
  ticket_severity: 'Chọn mức độ',
  ticket_note_required: 'Ghi kết quả hoặc lý do',
  ticket_transition: (d) => `Từ “${d?.from}” chỉ chuyển được sang: ${(d?.allowed || []).join(', ') || 'không bước nào'}`,
  ticket_change_incomplete: 'Cần đủ lý do, phần bị ảnh hưởng, tiến độ và chi phí trước khi gửi duyệt',
  ticket_self_approval: 'Không tự duyệt yêu cầu của mình',
  ticket_evidence: 'Thêm bằng chứng trước khi ghi Đạt',
  ticket_locked: 'Yêu cầu đã duyệt không sửa được: lập yêu cầu mới',
  // Công & hoa hồng, CTV, hoàn tiền theo giao dịch
  referrer_is_collaborator: 'CTV được gắn bằng mã CTV, không chọn làm nhân viên giới thiệu',
  employee_inactive: 'Nhân viên này đã nghỉ việc',
  performer_not_listed: 'Người thực hiện đã chọn phải có trong danh sách người thực hiện',
  timesheet_reason_required: 'Nhập lý do sửa ngày công',
  day_in_future: 'Chưa sửa được ngày tương lai: hãy ghi đơn nghỉ cho những ngày đó',
  timesheet_not_adjusted: 'Ngày này chưa sửa tay',
  period_too_long: 'Khoảng thời gian quá dài: bảng công theo ngày tối đa 62 ngày, tổng hợp theo kỳ tối đa 1 năm',
  invalid_department: 'Chức danh không hợp lệ',
  invalid_rate_scope: 'Một mức chỉ cho một dịch vụ hoặc một nhóm, một nhân viên hoặc một chức danh (không chọn cả hai)',
  commission_already_approved: 'Tháng này đã được duyệt',
  self_approval: 'Người chốt bảng không tự duyệt: cần Kế toán trưởng / Quản lý / Chủ spa duyệt',
  return_reason_required: 'Nhập nội dung cần kiểm tra lại',
  reopen_reason_required: 'Nhập lý do mở lại tháng đã chốt',
  commission_paid: 'Tháng này đã chi hoa hồng: hủy các lần chi trước khi mở lại',
  commission_not_approved: 'Bảng hoa hồng tháng này chưa được duyệt',
  payout_exceeds_remaining: (d) => `Vượt số còn phải trả${d.remaining_vnd != null ? ` (${Number(d.remaining_vnd).toLocaleString('vi-VN')}đ)` : ''}`,
  paid_on_in_future: 'Ngày chi không được sau hôm nay',
  payroll_not_closed: 'Trả cùng lương: cần chốt bảng lương tháng này trước',
  payout_voided: 'Lần chi này đã hủy',
  adjustment_reason_required: 'Nhập lý do điều chỉnh',
  invalid_referral_code: 'Mã giới thiệu gồm 2–32 chữ, số, dấu - hoặc _',
  lock_reason_required: 'Nhập lý do khóa CTV',
  refund_exceeds_transaction: (d) => `Không hoàn quá số còn hoàn được của giao dịch này${d.refundable_vnd != null ? ` (${Number(d.refundable_vnd).toLocaleString('vi-VN')}đ)` : ''}`,
  // Công ty, giảm giá, điều hành, KPI
  company_not_found: 'Không tìm thấy công ty',
  company_field: 'Có ô nhập quá dài, rút ngắn lại',
  company_exists: 'Đã có công ty trùng tên',
  company_has_branches: 'Chuyển các chi nhánh sang công ty khác trước khi tắt',
  invalid_tax_code: 'Mã số thuế gồm 10 hoặc 13 số',
  invalid_website: 'Địa chỉ website bắt đầu bằng https://',
  invalid_url: 'Đường dẫn bắt đầu bằng https://',
  invalid_opening_hours: 'Giờ mở cửa phải trước giờ đóng cửa, các ca trong ngày không chồng nhau',
  discount_reason_required: 'Nhập lý do giảm giá',
  discount_request_pending: 'Dòng này đang có một yêu cầu giảm giá chờ duyệt',
  discount_request_not_found: 'Không tìm thấy yêu cầu giảm giá',
  discount_already_decided: 'Yêu cầu này đã được xử lý',
  discount_reject_reason_required: 'Nhập lý do không duyệt',
  discount_line_changed: 'Dòng báo giá đã đổi giá hoặc số lượng sau khi xin giảm: từ chối và xin lại',
  unknown_metric: 'Chỉ số này không có trong báo cáo, hoặc không đặt mục tiêu được',
  invalid_group: 'Cách nhóm không hợp lệ',
  invalid_month: 'Tháng không hợp lệ',
  invalid_target: 'Mục tiêu phải lớn hơn 0 (tỷ lệ tối đa 100%)',
  target_scope: 'Chỉ số này chỉ đặt được theo phạm vi khác: chọn lại chi nhánh, bộ phận hoặc nhân viên',
  target_not_found: 'Không tìm thấy chỉ tiêu',
  target_decided: 'Chỉ tiêu này đã được duyệt hoặc từ chối',
  decision_note_required: 'Nhập nội dung cần sửa hoặc lý do không duyệt',
  export_view: 'Báo cáo này không tải ra được',
  // Chăm sóc, kịch bản, trợ lý
  care_setting_range: 'Số ngoài khoảng cho phép',
  scoring_points: 'Điểm từ -100 đến 100',
  scoring_levels: 'Mức Nóng phải cao hơn mức Ấm, mức Ấm lớn hơn 0',
  rule_not_found: 'Không tìm thấy quy tắc',
  rule_users: 'Chọn ít nhất một người đang làm telesale, lễ tân, marketing hoặc quản lý',
  care_task_not_found: 'Không tìm thấy việc này',
  care_task_kind: 'Loại việc không hợp lệ',
  care_task_title: 'Nhập nội dung cần làm',
  care_task_user: 'Người này không nhận được việc chăm sóc ở chi nhánh của khách',
  care_task_closed: 'Việc này đã xong hoặc đã hủy',
  care_task_result: 'Chọn kết quả',
  care_next_past: 'Giờ hẹn phải ở tương lai',
  cancel_reason_required: 'Nhập lý do',
  contact_not_allowed: 'Khách đã yêu cầu không liên hệ, hoặc chưa đồng ý nhận tin quảng cáo',
  guide_kind: 'Chọn lại loại, giai đoạn hoặc ngôn ngữ',
  guide_stage: 'Chọn giai đoạn cuộc gọi',
  guide_text: 'Nhập tiêu đề và nội dung',
  guide_not_found: 'Không tìm thấy kịch bản',
  guide_approved: 'Kịch bản này đã được duyệt',
  guide_placeholder: 'Còn phần trong ngoặc vuông chưa điền: sửa lại rồi duyệt',
  assistant_question: 'Nhập câu hỏi (tối đa 1.000 ký tự)',
  assistant_limit: 'Đã hỏi quá nhiều trong một giờ, chờ một lúc rồi hỏi tiếp',
  // Marketing
  campaign_not_found: 'Không tìm thấy chiến dịch',
  campaign_fields: 'Nhập tên chiến dịch, ngày bắt đầu và ngày kết thúc',
  campaign_closed: 'Chiến dịch đã kết thúc hoặc đã hủy, không sửa được',
  campaign_status: 'Chiến dịch đã chuyển trạng thái: tải lại trang',
  campaign_incomplete: (d) => `Kế hoạch còn thiếu: ${missing(d, { objective: 'mục tiêu', audience: 'khách hướng tới', message: 'thông điệp', platforms: 'kênh', owner_user_id: 'người phụ trách' })}`,
  campaign_not_approved: 'Kế hoạch của chiến dịch này chưa được duyệt nên chưa đăng được',
  owner_not_found: 'Người này không còn tài khoản hoạt động',
  unknown_platform: 'Nội dung này không đăng trên kênh đã chọn',
  content_not_found: 'Không tìm thấy nội dung',
  content_kind: 'Chọn lại loại nội dung',
  content_title: 'Nhập tiêu đề',
  content_incomplete: (d) => `Còn thiếu: ${missing(d, { body: 'nội dung, kịch bản hoặc tệp', platforms: 'kênh đăng', patient_consent_ref: 'văn bản đồng ý của khách', licence_note: 'thông tin bản quyền' })}`,
  content_status: (d) => `Nội dung đã chuyển sang ${d.status ? `“${d.status}”` : 'trạng thái khác'}: tải lại trang`,
  content_needs_review: 'Nội dung y khoa phải qua bác sĩ kiểm duyệt trước',
  content_not_approved: 'Chỉ đăng nội dung đã duyệt đủ cấp',
  content_url_required: 'Dán đường dẫn bài đăng',
  content_step_output: 'Ghi kết quả của bước này trước khi đánh dấu xong',
  content_step_auto: 'Bước này tự xong khi nội dung được kiểm duyệt, duyệt hoặc đăng',
  content_not_published: 'Chỉ nhập số liệu sau khi đã đăng',
  metric_day: 'Chọn ngày từ lúc đăng đến hôm nay',
  comment_not_found: 'Không tìm thấy bình luận',
  comment_note_required: 'Nhập lý do không cần trả lời',
  landing_not_found: 'Không tìm thấy trang',
  landing_field: 'Có ô nhập quá dài, rút ngắn lại',
  landing_slug: 'Địa chỉ trang chỉ gồm chữ thường không dấu, số và dấu gạch ngang (ít nhất 3 ký tự)',
  landing_slug_taken: 'Địa chỉ này đã có trang khác dùng',
  landing_title: 'Nhập tiêu đề và địa chỉ trang',
  landing_privacy: 'Nhập thông báo về dữ liệu cá nhân',
  landing_owner: 'Chọn chi nhánh hoặc công ty của trang trước khi mở',
  landing_published: 'Trang này đang mở',
  // Truy cập dữ liệu
  security_setting_range: 'Số ngoài khoảng cho phép',
  security_hours: 'Giờ kết thúc phải sau giờ bắt đầu',
  alert_not_found: 'Không tìm thấy cảnh báo',
  alert_resolved: 'Cảnh báo này đã được xử lý',
  alert_note_required: 'Ghi kết quả kiểm tra',
  expiry_needs_manager: 'Chỉ chủ spa hoặc quản lý đổi được hạn dùng của gói',
  package_expired: 'Gói này đã hết hạn dùng',
  export_reason_required: 'Ghi lý do tải tệp (ít nhất 5 ký tự)',
  phone_limit: (d) => `Bạn đã xem ${d.limit} số trong một giờ. Chờ ít phút, hoặc nhờ chủ spa nâng ngưỡng ở Cấu hình → Truy cập dữ liệu`,
}

export function errorText(error) {
  if (error instanceof ApiError) {
    const text = MESSAGES[error.code]
    return (typeof text === 'function' ? text(error.details || {}) : text) || error.message
  }
  return String(error?.message || error)
}

/** A text document from the API (signed XML, printable invoice page) with the login token. */
export async function apiText(path) {
  const res = await fetch(new URL(`/api/v1${path}`, window.location.origin), {
    headers: { Authorization: `Bearer ${getToken()}` },
  })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    throw new ApiError(res.status, data?.error?.code || `http_${res.status}`, data?.error?.message || res.statusText)
  }
  return res.text()
}

/** A file from the API (a document, a chat attachment) with the login token, as a Blob. */
/** ``reason``: why a file is taken out, asked before every download (components/guard.jsx). */
export async function apiBlob(path, { reason } = {}) {
  const res = await fetch(new URL(`/api/v1${path}`, window.location.origin), {
    headers: { Authorization: `Bearer ${getToken()}`, ...(reason ? { 'X-Export-Reason': encodeURIComponent(reason) } : {}) },
  })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    throw new ApiError(res.status, data?.error?.code || `http_${res.status}`, data?.error?.message || res.statusText)
  }
  return res.blob()
}

/** Downloads a stored file under its own name (`preview`: open images and PDFs in a new tab instead). */
export async function openFile(file, { preview = false } = {}) {
  const blob = await apiBlob(`/drive/files/${file.id}/content`)
  const url = URL.createObjectURL(blob.type ? blob : new Blob([blob], { type: file.content_type }))
  if (preview) {
    window.open(url, '_blank', 'noopener')
  } else {
    const link = document.createElement('a')
    link.href = url
    link.download = file.name
    link.click()
  }
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}

export const fileSize = (bytes) => bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1).replace('.', ',')} MB`
  : bytes >= 1024 ? `${Math.round(bytes / 1024)} KB` : `${bytes} B`

/** Saves text as a file in the browser's downloads. */
export const saveText = (text, name, type = 'application/xml') => saveBlob(new Blob([text], { type }), name)

export function saveBlob(blob, name) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const newIdempotencyKey = (prefix = 'ui') => `${prefix}-${crypto.randomUUID()}`
