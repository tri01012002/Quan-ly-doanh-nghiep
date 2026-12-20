export const STOCK_ROLES = ['owner', 'manager', 'accountant', 'chief_accountant', 'receptionist']
export const STOCK_ADMIN_ROLES = ['owner', 'manager', 'accountant', 'chief_accountant']
export const SPENDER_ROLES = ['owner', 'manager', 'accountant', 'chief_accountant']
export const canSeeStock = (me) => [...STOCK_ROLES, 'doctor', 'technician'].includes(me.role)

export const EXPENSE_CATEGORIES = {
  rent: 'Thuê mặt bằng',
  salary: 'Lương, thưởng',
  utilities: 'Điện, nước, internet',
  marketing: 'Quảng cáo, marketing',
  supplies: 'Văn phòng phẩm, lặt vặt',
  equipment: 'Mua thiết bị',
  maintenance: 'Sửa chữa, bảo trì',
  tax: 'Thuế, phí',
  bank_fee: 'Phí ngân hàng, cà thẻ',
  supplier: 'Trả nhà cung cấp / labo',
  other: 'Khác',
}
// What the front desk may pay in cash from the drawer (limit checked by the server).
export const PETTY_CATEGORIES = ['supplies', 'utilities', 'maintenance', 'other']
export const PETTY_LIMIT_VND = 1_000_000

export const SUPPLIER_KINDS = { material: 'Vật tư', lab: 'Labo', other: 'Khác' }
export const MATERIAL_CATEGORIES = {
  consumable: 'Vật tư tiêu hao', drug: 'Thuốc', implant: 'Implant', orthodontic: 'Chỉnh nha', prosthetic: 'Phục hình',
  other: 'Khác',
}
export const LAB_STATUS = {
  sent: { label: 'Đang ở labo', badge: 'bg-indigo-50 text-indigo-700' },
  received: { label: 'Đã về, chờ lắp', badge: 'bg-amber-50 text-amber-800' },
  fitted: { label: 'Đã lắp', badge: 'bg-emerald-50 text-emerald-700' },
  remake: { label: 'Làm lại', badge: 'bg-rose-50 text-rose-700' },
  cancelled: { label: 'Đã hủy', badge: 'bg-slate-100 text-slate-600' },
}
export const MOVEMENT_KINDS = {
  receive: 'Nhập', use: 'Dùng', return: 'Trả lại kho', adjust: 'Kiểm kê / hủy', void: 'Hủy phiếu nhập',
}
export const WRITE_OFF_REASONS = { expired: 'Hết hạn', damaged: 'Hỏng, vỡ', lost: 'Mất', other: 'Khác' }

export const qty = (n) => (n == null ? '' : Number(n).toLocaleString('vi-VN', { maximumFractionDigits: 3 }))
export const monthStart = (day) => `${day.slice(0, 8)}01`
