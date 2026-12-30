import { useCallback, useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { CHANNELS, DEPARTMENTS, ROLES, SERVICE_CATEGORIES, resourceTypeLabel } from '../../lib/labels.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner } from '../../components/ui.jsx'
import { Card, SectionHeader } from './common.jsx'

const TYPES = {
  drive_file: 'Tệp tài liệu chung',
  service: 'Dịch vụ & giá',
  employee: 'Nhân viên',
  certification: 'Chứng chỉ',
  shift: 'Ca làm',
  resource: 'Phòng & máy',
  account: 'Tài khoản',
  channel: 'Kênh chat',
  knowledge: 'Tri thức AI',
  commission_rule: 'Mức hoa hồng',
  call_account: 'Tổng đài',
  call_agent: 'Mã tổng đài',
  attendance_device: 'Máy chấm công',
  attendance_device_user: 'Mã máy chấm công',
  branch: 'Chi nhánh',
  organization: 'Tên spa',
  permission: 'Phân quyền',
  customer: 'Hồ sơ khách',
  quote: 'Báo giá / kế hoạch',
  refund_request: 'Hoàn tiền',
  business_model: 'Mô hình kinh doanh',
  customer_merge: 'Gộp hồ sơ khách',
  accounting_connection: 'Kết nối kế toán',
  invoice_settings: 'Hóa đơn & thuế',
  recall_rule: 'Nhắc tái khám',
  payment: 'Phiếu thu / chi',
  booking_charged: 'Thành tiền dịch vụ',
  booking_staff: 'Nhân viên tham gia',
  booking_recorded: 'Ghi nhận dịch vụ',
  timesheet: 'Bảng công',
  commission_month: 'Chốt / duyệt hoa hồng tháng',
  commission_payout: 'Thanh toán hoa hồng',
  commission_adjustment: 'Điều chỉnh hoa hồng',
  collaborator: 'Cộng tác viên',
  company: 'Công ty',
  discount_request: 'Duyệt giảm giá',
  kpi_target: 'Chỉ tiêu KPI',
  metric_approval: 'Duyệt cách tính chỉ số',
  care_settings: 'Chăm sóc tự động',
  assignment_rule: 'Quy tắc chia khách',
  call_guide: 'Kịch bản cuộc gọi',
  security_settings: 'Cảnh báo truy cập', ai_settings: 'Trợ lý AI', ai_campaign: 'Đợt AI gọi',
  campaign: 'Chiến dịch',
  landing_page: 'Trang đăng ký',
}
const ACTIONS = {
  create: { label: 'Thêm', badge: 'bg-emerald-50 text-emerald-700' },
  update: { label: 'Sửa', badge: 'bg-indigo-50 text-indigo-700' },
  delete: { label: 'Xóa', badge: 'bg-rose-50 text-rose-700' },
}
const FIELDS = {
  downloaded: 'Tải xuống', deleted: 'Đã xóa', brand: 'Thương hiệu', opening_hours: 'Giờ mở cửa', country: 'Quốc gia', language: 'Ngôn ngữ', campaign: 'Chiến dịch',
  auto_issue: 'Tự xuất hóa đơn', auto_summary: 'Hóa đơn tổng mỗi tối', auto_summary_time: 'Giờ xuất hóa đơn tổng', api_url: 'Địa chỉ gửi hóa đơn',
  audience: 'Ai được dùng', roles: 'Vai trò được xem', effective_from: 'Hiệu lực từ', effective_to: 'Hiệu lực đến',
  name: 'Tên', code: 'Mã', category: 'Nhóm', description: 'Mô tả', duration_minutes: 'Thời lượng',
  buffer_minutes: 'Dọn phòng', price_vnd: 'Giá', is_active: 'Đang dùng', resource_types: 'Cần phòng/máy',
  resource_type: 'Loại', full_name: 'Họ tên', other_branches: 'Cơ sở luân phiên', phone: 'Điện thoại', department: 'Bộ phận', job_title: 'Chức danh',
  hired_on: 'Ngày vào làm', annual_leave_days: 'Phép năm', leave_request_id: 'Đơn nghỉ phép', skills: 'Dịch vụ được làm', number: 'Số', issued_on: 'Ngày cấp', expires_on: 'Hết hạn',
  start_at: 'Bắt đầu', end_at: 'Kết thúc', status: 'Trạng thái', note: 'Ghi chú', role: 'Vai trò',
  branch_id: 'Chi nhánh', password: 'Mật khẩu', email: 'Email', channel: 'Kênh', external_id: 'Mã trang / OA',
  display_name: 'Tên hiển thị', access_token: 'Token', config_json: 'Cài đặt', ai_enabled: 'AI trả lời',
  title: 'Tiêu đề', body: 'Nội dung', tags: 'Thẻ', address: 'Địa chỉ', google_review_url: 'Link đánh giá Google', timezone: 'Múi giờ',
  serial_number: 'Số serial', allowed_ips: 'Chỉ nhận từ IP', pin: 'Mã trên máy', agent_ref: 'Mã trên tổng đài',
  permission: 'Quyền', allowed: 'Được phép', lead_status: 'Trạng thái khách', tier: 'Phân loại', interest: 'Nhu cầu',
  assigned_user_id: 'Người phụ trách', next_follow_up_on: 'Ngày gọi lại', source: 'Nguồn', gender: 'Giới tính',
  assistant_employee_id: 'Bác sĩ phụ', sales_by_stage: 'Doanh số theo giai đoạn',
  date_of_birth: 'Ngày sinh', marketing_consent: 'Đồng ý nhận tin', do_not_contact: 'Không liên hệ', notes: 'Ghi chú',
  consent_updated_at: 'Lúc đổi đồng ý',
  amount_vnd: 'Số tiền', method: 'Hình thức', reason: 'Lý do', decision_note: 'Ghi chú duyệt', reference: 'Mã giao dịch',
  requested_at: 'Lúc đề nghị', decided_at: 'Lúc xử lý', version: 'Bản', sent_at: 'Lúc gửi', valid_until: 'Hiệu lực đến',
  accepted_version: 'Bản được chốt', accepted_at: 'Lúc chốt', closed_at: 'Lúc đóng', cancel_reason: 'Lý do dừng',
  business_models: 'Mô hình kinh doanh', fields_json: 'Trường hồ sơ', model: 'Mô hình',
  code: 'Mã', deleted_at: 'Xóa (ẩn) lúc', delete_reason: 'Lý do xóa', merged_into_id: 'Gộp vào hồ sơ', keep_id: 'Hồ sơ giữ',
  merge_id: 'Hồ sơ gộp', moved_json: 'Dữ liệu đã chuyển', books_locked_through: 'Khóa sổ đến hết',
  simulate_outage: 'Mô phỏng mất kết nối', field_map_json: 'Ánh xạ trường kế toán', enabled: 'Bật đồng bộ',
  legal_name: 'Tên công ty', tax_code: 'Mã số thuế', bank_account: 'Số tài khoản', bank_name: 'Ngân hàng',
  series_letters: 'Ký hiệu', prices_include_vat: 'Giá đã gồm thuế', vat_rate: 'Thuế GTGT', vat_dental: 'Thuế GTGT nha khoa',
  vat_spa: 'Thuế GTGT spa', vat_aesthetic: 'Thuế GTGT thẩm mỹ', vat_other: 'Thuế GTGT khác', cit_rate: 'Thuế TNDN (%)',
  interval_days: 'Chu kỳ (ngày)', suggest_service_id: 'Dịch vụ mời làm', auto_send: 'Tự gửi ZNS', days_before: 'Nhắc trước (ngày)',
  follow_up_days: 'Nhắc lại sau (ngày)', gateway: 'Gửi cơ quan thuế', start_day: 'Bắt đầu lập hóa đơn', certificate_p12: 'Chứng thư số',
  certificate_password: 'Mật khẩu chứng thư', certificate_subject: 'Chủ chứng thư', certificate_serial: 'Số chứng thư',
  certificate_issuer: 'Nơi cấp chứng thư', certificate_not_after: 'Chứng thư hết hạn', certificate_is_test: 'Chứng thư thử',
  commission_group: 'Nhóm hoa hồng', probation_until: 'Thử việc đến hết', commission_basis: 'Tính hoa hồng khi',
  service_group: 'Nhóm dịch vụ', staff_status: 'Áp dụng cho', base: 'Tính trên', tiers: 'Bậc thang', kind: 'Cách tính',
  rate_bp: 'Tỷ lệ (phần vạn)', effective_from: 'Hiệu lực từ',
  standard_workdays: 'Số công chuẩn', day_kind: 'Ngày công', staff: 'Người tham gia', referrer_employee_id: 'Nhân viên giới thiệu', collaborator_id: 'Mã CTV',
  service_id: 'Dịch vụ', approval_note: 'Ghi chú duyệt', voided_at: 'Hủy lúc', void_reason: 'Lý do hủy',
  paid_on: 'Ngày chi', month: 'Tháng', total_vnd: 'Tổng', charged_vnd: 'Thực thu',
  company_id: 'Công ty', opening_hours: 'Giờ mở cửa', brand: 'Thương hiệu', website: 'Website',
  gross_vnd: 'Giá trị dòng', discount_vnd: 'Giảm', metric: 'Chỉ số', target_value: 'Mục tiêu', approved_at: 'Lúc duyệt',
  auto_assign: 'Tự chia khách', auto_tasks: 'Tự tạo nhiệm vụ', alerts: 'Báo quá hạn', reassign: 'Chuyển người khi quá hạn',
  first_contact_minutes: 'Gọi khách mới trong (phút)', escalate_after_minutes: 'Báo quản lý sau (phút)', retry_hours: 'Gọi lại sau (giờ)',
  max_attempts: 'Số lần gọi', no_reply_days: 'Nhắc báo giá sau (ngày)', after_visit_days: 'Hỏi thăm sau (ngày)', at_risk_days: 'Nguy cơ bỏ sót sau (ngày)',
  scoring_json: 'Thang điểm', scoring_approved_at: 'Duyệt thang điểm lúc', priority: 'Thứ tự', interest_words: 'Từ khóa nhu cầu', user_ids: 'Giao cho',
  stage: 'Giai đoạn', language: 'Ngôn ngữ', sort_order: 'Thứ tự hiện', alerts_enabled: 'Bật cảnh báo',
  max_customers_per_hour: 'Số khách mở mỗi giờ', hide_phones: 'Che số trong danh sách', watermark: 'Chữ chìm tên người dùng', block_copy: 'Chặn chép ở màn hình khách', lock_minutes: 'Tự khóa màn hình (phút)', max_export_rows: 'Số dòng xuất tệp', max_failed_logins: 'Số lần đăng nhập sai',
  work_start_hour: 'Giờ làm bắt đầu', work_end_hour: 'Giờ làm kết thúc',
  objective: 'Mục tiêu', audience: 'Khách hướng tới', positioning: 'Định vị', message: 'Thông điệp', platforms: 'Kênh', end_day: 'Kết thúc',
  budget_vnd: 'Ngân sách', resources: 'Nguồn lực', target_leads: 'Mục tiêu khách mới', target_bookings: 'Mục tiêu lịch hẹn',
  target_revenue_vnd: 'Mục tiêu doanh thu', owner_user_id: 'Người phụ trách',
  slug: 'Địa chỉ trang', intro: 'Lời giới thiệu', theme: 'Màu trang', is_published: 'Đang mở', service_ids: 'Dịch vụ trên trang',
  show_prices: 'Hiện giá', show_team: 'Hiện đội ngũ', legal_text: 'Thông tin pháp lý', privacy_text: 'Thông báo về dữ liệu', button_label: 'Chữ trên nút',
  thank_you: 'Lời cảm ơn',
}
// Internal links between records: not useful to read in the log.
const HIDDEN = new Set(['employee_id', 'user_id', 'device_id', 'account_id', 'customer_id', 'plan_id', 'payment_id',
  'requested_by_user_id', 'decided_by_user_id', 'sent_by_user_id', 'created_by_user_id', 'doctor_employee_id', 'updated_by_user_id',
  'deleted_by_user_id', 'approved_by_user_id', 'scoring_approved_by_user_id', 'item_id', 'campaign_id', 'definitions_hash', 'snapshot_json'])
// Only the fact that these changed is logged, never the value.
const SECRETS = new Set(['password', 'access_token', 'certificate_p12', 'certificate_password', 'scoring_json'])
const STATUS = { planned: 'Đã xếp', cancelled: 'Đã hủy', active: 'Đang hoạt động', disabled: 'Đã khóa' }
const PAGE = 50

function useBranchNames() {
  const [names, setNames] = useState({})
  useEffect(() => {
    api('/branches', { params: { include_inactive: true } })
      .then((list) => setNames(Object.fromEntries(list.map((b) => [b.id, b.name])))).catch(() => {})
  }, [])
  return names
}

function show(key, value, ctx) {
  if (value === null || value === undefined || value === '') return <span className="text-slate-400">(trống)</span>
  if (typeof value === 'boolean') return value ? 'Có' : 'Không'
  if (key === 'price_vnd') return vnd(value)
  if (key === 'duration_minutes' || key === 'buffer_minutes') return `${value} phút`
  if (key === 'category') return SERVICE_CATEGORIES[value] || value
  if (key === 'department') return DEPARTMENTS[value] || value
  if (key === 'role') return ROLES[value] || value
  if (key === 'channel') return CHANNELS[value]?.label || value
  if (key === 'status') return STATUS[value] || value
  if (key === 'resource_type') return resourceTypeLabel(value)
  if (key === 'branch_id') return ctx.branches[value] || 'Chi nhánh khác'
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-slate-400">(không có)</span>
    return (key === 'resource_types' ? value.map(resourceTypeLabel) : value).join(', ')
  }
  if (typeof value === 'object') return <code className="text-xs">{clip(JSON.stringify(value), 160)}</code>
  if (typeof value === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d/.test(value)) return fmtDateTime(value, ctx.tz)
  if (typeof value === 'string' && /^\d{4}-\d\d-\d\d$/.test(value)) return value.split('-').reverse().join('/')
  return clip(String(value), 160)
}

const clip = (text, n) => (text.length > n ? `${text.slice(0, n)}…` : text)

function Change({ field, before, after, ctx, created }) {
  return (
    <li className="flex flex-wrap gap-x-2 text-sm">
      <span className="text-slate-500">{FIELDS[field] || field}:</span>
      {SECRETS.has(field) ? <span className="font-medium text-slate-900">đã đổi (không lưu giá trị)</span>
        : created ? <span className="text-slate-800">{show(field, after, ctx)}</span> : (
        <>
          <span className="text-slate-500 line-through decoration-slate-300">{show(field, before, ctx)}</span>
          <span className="text-slate-400" aria-hidden="true">→</span>
          <span className="font-medium text-slate-900">{show(field, after, ctx)}</span>
        </>
      )}
    </li>
  )
}

function Row({ row, ctx }) {
  const [open, setOpen] = useState(false)
  const action = ACTIONS[row.action] || { label: row.action }
  const entries = Object.entries(row.changes).filter(([k]) => !HIDDEN.has(k))
  const created = row.action !== 'update'
  // A new record lists every field: show a few, the rest on demand.
  const visible = created && !open ? entries.slice(0, 3) : entries
  return (
    <li className="flex gap-4 px-4 py-3">
      <div className="w-32 shrink-0 text-xs text-slate-500">
        <div>{fmtDateTime(row.created_at, ctx.tz)}</div>
        <div className="mt-0.5 font-medium text-slate-700">{row.actor_name || 'Hệ thống'}</div>
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <Badge className={action.badge}>{action.label}</Badge>
          <span className="text-xs text-slate-500">{TYPES[row.entity_type] || row.entity_type}</span>
          <span className="font-medium text-slate-900">{row.entity_label}</span>
        </div>
        {visible.length > 0 && (
          <ul className="mt-1.5 space-y-0.5">
            {visible.map(([field, [before, after]]) => (
              <Change key={field} field={field} before={before} after={after} ctx={ctx} created={created} />
            ))}
          </ul>
        )}
        {created && entries.length > 3 && (
          <button type="button" className="mt-1 text-xs text-indigo-600 hover:underline" onClick={() => setOpen((o) => !o)}>
            {open ? 'Thu gọn' : `Xem đủ ${entries.length} mục`}
          </button>
        )}
      </div>
    </li>
  )
}

export default function ChangesSection({ branch }) {
  const branches = useBranchNames()
  const [type, setType] = useState('')
  const [rows, setRows] = useState(null)
  const [more, setMore] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const load = useCallback(async (beforeId) => {
    setBusy(true)
    setError(null)
    try {
      const page = await api('/config-changes', { params: { entity_type: type || undefined, before_id: beforeId, limit: PAGE } })
      setRows((prev) => (beforeId ? [...(prev || []), ...page] : page))
      setMore(page.length === PAGE)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }, [type])

  useEffect(() => { setRows(null); load() }, [load])

  const ctx = { tz: branch.timezone, branches }
  const chip = (key, label) => (
    <button
      key={key}
      type="button"
      aria-pressed={type === key}
      onClick={() => setType(key)}
      className={`rounded-full px-3 py-1 text-xs font-medium ring-1 ${type === key ? 'bg-indigo-600 text-white ring-indigo-600' : 'bg-white text-slate-700 ring-slate-300 hover:ring-indigo-400'}`}
    >
      {label}
    </button>
  )

  return (
    <>
      <SectionHeader
        title="Nhật ký thay đổi"
        description="Ai đã đổi giá, dịch vụ, nhân viên, ca làm, tài khoản, kênh chat hay tri thức AI, lúc nào, từ gì sang gì. Mật khẩu và token không bao giờ được ghi, chỉ ghi là đã đổi."
      >
        <Button onClick={() => load()} disabled={busy}>Tải lại</Button>
      </SectionHeader>
      <div className="mb-4 flex flex-wrap gap-1.5" role="group" aria-label="Lọc theo loại">
        {chip('', 'Tất cả')}
        {Object.entries(TYPES).map(([k, v]) => chip(k, v))}
      </div>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      {!rows && !error && <div className="text-sm text-slate-500">Đang tải…</div>}
      {rows && rows.length === 0 && <div className="text-sm text-slate-500">Chưa có thay đổi nào.</div>}
      {rows && rows.length > 0 && (
        <Card className="overflow-hidden">
          <ul className="divide-y divide-slate-100">
            {rows.map((row) => <Row key={row.id} row={row} ctx={ctx} />)}
          </ul>
        </Card>
      )}
      {more && (
        <div className="mt-3 text-center">
          <Button disabled={busy} onClick={() => load(rows[rows.length - 1].id)}>Xem cũ hơn</Button>
        </div>
      )}
    </>
  )
}
