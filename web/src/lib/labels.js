export const conversationName = (c) => c.display_name || c.customer_name || 'Khách chưa rõ tên'

export const CHANNELS = {
  messenger: { label: 'Messenger', className: 'bg-blue-100 text-blue-700' },
  zalo_oa: { label: 'Zalo', className: 'bg-sky-100 text-sky-700' },
  zalo: { label: 'Zalo', className: 'bg-sky-100 text-sky-700' },
  webchat: { label: 'Web', className: 'bg-violet-100 text-violet-700' },
  website: { label: 'Web', className: 'bg-violet-100 text-violet-700' },
  phone: { label: 'Điện thoại', className: 'bg-slate-100 text-slate-700' },
  walk_in: { label: 'Vãng lai', className: 'bg-slate-100 text-slate-700' },
  tiktok: { label: 'TikTok', className: 'bg-pink-100 text-pink-700' },
  instagram: { label: 'Instagram', className: 'bg-fuchsia-100 text-fuchsia-700' },
  ai_agent: { label: 'AI', className: 'bg-orange-100 text-orange-800' },
  app: { label: 'App khách', className: 'bg-teal-100 text-teal-700' },
  other: { label: 'Khác', className: 'bg-slate-100 text-slate-700' },
}

export const HANDOFF_REASONS = {
  customer_requested_human: 'Khách muốn gặp nhân viên',
  medical_question: 'Câu hỏi y khoa / sức khỏe',
  complaint: 'Khiếu nại',
  existing_booking_change: 'Đổi / hủy lịch cũ',
  out_of_scope: 'Ngoài phạm vi AI',
  guardrail_blocked: 'AI trả lời sai quy tắc',
  too_many_steps: 'AI không xử lý được',
  ai_error: 'AI gặp lỗi',
  ai_unavailable: 'Chưa bật AI',
  delivery_failed: 'Gửi tin thất bại',
  comment: 'Bình luận trên Fanpage',
}

export const BOOKING_STATUS = {
  held: { label: 'Đang giữ chỗ', block: 'bg-amber-50 border-amber-400 border-dashed text-amber-900', badge: 'bg-amber-100 text-amber-800' },
  confirmed: { label: 'Đã xác nhận', block: 'bg-indigo-50 border-indigo-500 text-indigo-950', badge: 'bg-indigo-100 text-indigo-800' },
  checked_in: { label: 'Đang phục vụ', block: 'bg-emerald-50 border-emerald-500 text-emerald-950', badge: 'bg-emerald-100 text-emerald-800' },
  completed: { label: 'Hoàn thành', block: 'bg-slate-100 border-slate-400 text-slate-600', badge: 'bg-slate-200 text-slate-700' },
  no_show: { label: 'Không đến', block: 'bg-rose-50 border-rose-400 text-rose-800 line-through', badge: 'bg-rose-100 text-rose-800' },
  cancelled: { label: 'Đã hủy', block: 'bg-white border-slate-300 text-slate-400 line-through', badge: 'bg-slate-100 text-slate-500' },
  expired: { label: 'Hết hạn giữ', block: 'bg-white border-slate-300 text-slate-400', badge: 'bg-slate-100 text-slate-500' },
}

export const ROLES = {
  owner: 'Chủ spa', manager: 'Quản lý', receptionist: 'Lễ tân', telesale: 'Telesale', technician: 'Kỹ thuật viên',
  doctor: 'Bác sĩ', marketing: 'Marketing', accountant: 'Kế toán', assistant: 'Phụ tá',
  cashier: 'Thu ngân', chief_accountant: 'Kế toán trưởng',
}

export const LEAD_STATUS = {
  new: { label: 'Mới', badge: 'bg-sky-100 text-sky-800' },
  contacted: { label: 'Đã liên hệ', badge: 'bg-indigo-100 text-indigo-800' },
  follow_up: { label: 'Cần gọi lại', badge: 'bg-amber-100 text-amber-800' },
  booked: { label: 'Đã hẹn', badge: 'bg-violet-100 text-violet-800' },
  customer: { label: 'Đã sử dụng dịch vụ', badge: 'bg-emerald-100 text-emerald-800' },
  declined: { label: 'Từ chối', badge: 'bg-slate-200 text-slate-600' },
}

export const TIERS = {
  normal: { label: 'Thường', badge: 'bg-slate-100 text-slate-600' },
  potential: { label: 'Tiềm năng', badge: 'bg-teal-100 text-teal-800' },
  vip: { label: 'VIP', badge: 'bg-amber-100 text-amber-900' },
}

export const ACTIVITY_KINDS = {
  note: 'Ghi chú', call: 'Cuộc gọi', message: 'Nhắn tin', visit: 'Khách đến', status: 'Trạng thái',
  assign: 'Người phụ trách', tier: 'Phân loại', branch: 'Chi nhánh', merge: 'Gộp hồ sơ', quote: 'Báo giá',
}

/** The signed-in account has this permission (owner-editable, see Cấu hình > Phân quyền). */
// The server sends the full list, the owner's too (professional decisions only when the owner's account is a doctor's).
export const can = (me, permission) => (me?.permissions || []).includes(permission)
export const canAny = (me, ...keys) => keys.some((k) => can(me, k))
/** What to call the account: its business role (Quản lý Spa, Trưởng nhóm Massage...). */
export const roleName = (me) => me?.profile_name || ROLES[me?.role] || me?.role

export const DEPARTMENTS = {
  technician: 'KTV', doctor: 'Bác sĩ', reception: 'Lễ tân', telesale: 'Telesale', management: 'Quản lý',
  marketing: 'Marketing', accounting: 'Kế toán', assistant: 'Phụ tá', collaborator: 'Cộng tác viên',
}

export const CUSTOMER_SOURCES = [
  ['phone', 'Điện thoại'], ['walk_in', 'Vãng lai'], ['facebook', 'Facebook'], ['zalo', 'Zalo'], ['tiktok', 'TikTok'],
  ['instagram', 'Instagram'], ['google', 'Google'], ['website', 'Website'], ['referral', 'Người quen giới thiệu'],
  ['other', 'Khác'],
]
export const sourceLabel = (s) => Object.fromEntries(CUSTOMER_SOURCES)[s] || CHANNELS[s]?.label || s

export const SERVICE_CATEGORIES = {
  massage: 'Massage', therapy: 'Trị liệu', medical: 'Khám bệnh', spa: 'Chăm sóc da / Spa', aesthetic: 'Thẩm mỹ',
  dental: 'Nha khoa', other: 'Khác',
}

/** Services grouped by category, in the order above, for <optgroup> lists. */
export function servicesByCategory(services) {
  return Object.entries(SERVICE_CATEGORIES)
    .map(([key, label]) => [label, services.filter((s) => s.category === key)])
    .concat([['Khác', services.filter((s) => !(s.category in SERVICE_CATEGORIES))]])
    .filter(([, list]) => list.length)
}

export const RESOURCE_TYPES = {
  room: 'Phòng', bed: 'Giường', massage_bed: 'Giường massage', treatment_room: 'Phòng trị liệu', exam_room: 'Phòng khám',
  dental_chair: 'Ghế nha', laser_machine: 'Máy laser',
}

export const resourceTypeLabel = (t) => RESOURCE_TYPES[t] || t

// Business models (TC-002-01): which a branch runs, which a person works in, which a service belongs to.
export const BUSINESS_MODELS = { dental: 'Nha khoa', aesthetic: 'Thẩm mỹ', therapy: 'Massage / Vật lý trị liệu' }
export const CATEGORY_MODEL = { dental: 'dental', aesthetic: 'aesthetic', spa: 'therapy', other: 'therapy' }
export const branchModels = (branch) => (branch?.business_models || 'dental,aesthetic,therapy').split(',').filter(Boolean)
export const employeeModels = (employee, branch) => {
  const own = (employee?.business_models || '').split(',').filter(Boolean)
  return branchModels(branch).filter((m) => !own.length || own.includes(m))
}
