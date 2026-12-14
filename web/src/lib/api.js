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

export async function api(path, { method = 'GET', body, params } = {}) {
  const url = new URL(`/api/v1${path}`, window.location.origin)
  for (const [key, value] of Object.entries(params || {})) {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, value)
  }
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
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
  if (res.status === 401 && token) {
    clearToken()
    window.dispatchEvent(new Event('spa:logout'))
  }
  if (!res.ok) {
    const err = data?.error
    const message = err?.message || (Array.isArray(data?.detail) ? data.detail.map((d) => d.msg).join('; ') : res.statusText)
    throw new ApiError(res.status, err?.code || `http_${res.status}`, message, err?.details)
  }
  return data
}

const MESSAGES = {
  network: 'Không kết nối được máy chủ',
  invalid_credentials: 'Sai email hoặc mật khẩu',
  role_forbidden: 'Tài khoản của bạn không có quyền làm việc này',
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
  invalid_period: 'Tháng không hợp lệ',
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
  customer_exists: 'Số điện thoại này đã có khách',
  invalid_phone: 'Số điện thoại không hợp lệ',
  messaging_window_closed: 'Đã quá 24 giờ từ tin cuối của khách, Messenger không cho gửi. Hãy gọi điện cho khách.',
  ai_disabled: 'Kênh này đang tắt AI',
  shift_overlap: 'Ca này trùng với ca khác của nhân viên',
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
  not_completed: 'Lịch chưa hoàn thành',
  invalid_amount: 'Số tiền không hợp lệ',
  invalid_percent: 'Phần trăm từ 0 đến 100, tối đa 2 số lẻ',
  invalid_month: 'Tháng không hợp lệ',
  month_not_over: 'Tháng này chưa kết thúc, chưa chốt được',
  month_has_open_bookings: (d) => `Còn ${d.count ?? ''} lịch trong tháng chưa xử lý (giữ chỗ / đã xác nhận / đang làm): hãy đánh dấu hoàn thành, không đến hoặc hủy trước khi chốt`,
  commission_month_closed: (d) => `Hoa hồng tháng ${d.month ? d.month.split('-').reverse().join('/') : 'này'} đã chốt: chủ spa cần mở lại trước khi sửa`,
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
  timezone_locked: 'Chi nhánh đã có ca làm hoặc lịch hẹn nên không đổi được múi giờ (giờ đã nhập sẽ bị lệch)',
}

export function errorText(error) {
  if (error instanceof ApiError) {
    const text = MESSAGES[error.code]
    return (typeof text === 'function' ? text(error.details || {}) : text) || error.message
  }
  return String(error?.message || error)
}

export const newIdempotencyKey = (prefix = 'ui') => `${prefix}-${crypto.randomUUID()}`
