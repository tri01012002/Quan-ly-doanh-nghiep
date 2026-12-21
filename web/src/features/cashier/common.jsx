import { useEffect, useState } from 'react'

import { inputClass } from '../../components/ui.jsx'
import { can } from '../../lib/labels.js'

// Thu tiền / phiếu thu: quyền "payments.collect" (Excel phân quyền: thu ngân, kế toán, kế toán trưởng, chủ spa;
// lễ tân / quản lý khi được cấp).
export const isCashier = (me) => can(me, 'payments.collect')
export const PLANNER_ROLES = ['owner', 'manager', 'receptionist', 'doctor', 'technician']
export const MANAGER_ROLES = ['owner', 'manager']
// Báo giá / kế hoạch (dịch vụ, đơn giá, giảm giá, trả góp): người lập kế hoạch, và ai có quyền "revenue.record"
// (Excel KT-003: kế toán ghi nhận dịch vụ, giá, giảm giá). Ghi nhận dịch vụ đã làm: quyền "revenue.record".
export const canPlan = (me) => PLANNER_ROLES.includes(me.role) || can(me, 'revenue.record')
export const recordsRevenue = (me) => can(me, 'revenue.record')
export const canSeeCashier = (me) => isCashier(me) || PLANNER_ROLES.includes(me.role) || can(me, 'reports.accounting')

export const METHODS = { cash: 'Tiền mặt', bank_transfer: 'Chuyển khoản', card: 'Quẹt thẻ', ewallet: 'Ví điện tử' }
export const PLAN_STATUS = {
  draft: { label: 'Báo giá', badge: 'bg-slate-100 text-slate-700' },
  accepted: { label: 'Đang điều trị', badge: 'bg-indigo-50 text-indigo-700' },
  completed: { label: 'Đã xong', badge: 'bg-emerald-50 text-emerald-700' },
  cancelled: { label: 'Đã hủy', badge: 'bg-rose-50 text-rose-700' },
}
export const ITEM_STATUS = { planned: 'Chưa làm', done: 'Đã làm', cancelled: 'Đã hủy' }

export const toVnd = (text) => Number(String(text ?? '').replace(/\D/g, '')) || 0
export const fmtNumber = (n) => (n ? Number(n).toLocaleString('vi-VN') : '')
export const dmy = (day) => (day ? day.split('-').reverse().join('/') : '')

/** Money input: digits only, shown with thousand separators. */
export function MoneyInput({ value, onChange, id, placeholder, ...rest }) {
  const [text, setText] = useState(fmtNumber(value))
  // Follow a value set from outside (a "fill in" button), not the one being typed.
  useEffect(() => { setText((t) => (toVnd(t) === (value || 0) ? t : fmtNumber(value))) }, [value])
  return (
    <div className="flex items-center gap-2">
      <input id={id} className={inputClass} inputMode="numeric" value={text} placeholder={placeholder} {...rest}
             onChange={(e) => { setText(e.target.value); onChange(toVnd(e.target.value)) }}
             onBlur={() => setText(fmtNumber(toVnd(text)))} />
      <span className="text-slate-500">đ</span>
    </div>
  )
}

export function Tile({ label, value, sub, tone = '' }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-1 text-xl font-semibold tabular-nums ${tone || 'text-slate-900'}`}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
    </div>
  )
}
