import { useState } from 'react'

import { apiBlob } from '../../lib/api.js'
import { Badge, Button, Field, inputClass, Modal } from '../../components/ui.jsx'

export const shiftMonth = (month, n) => {
  const [y, m] = month.split('-').map(Number)
  const d = new Date(Date.UTC(y, m - 1 + n, 1))
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`
}
export const monthLabel = (month) => `Tháng ${month.slice(5)}/${month.slice(0, 4)}`
export const monthBounds = (month) => {
  const [y, m] = month.split('-').map(Number)
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate()
  return [`${month}-01`, `${month}-${String(last).padStart(2, '0')}`]
}

// Trạng thái bảng tổng hợp: chưa chốt -> chờ duyệt (kế toán đã chốt) -> đã duyệt -> đã thanh toán.
const STATE_COLORS = {
  open: 'bg-slate-100 text-slate-700', pending: 'bg-amber-100 text-amber-800', approved: 'bg-sky-100 text-sky-800',
  partly_paid: 'bg-violet-100 text-violet-800', paid: 'bg-emerald-100 text-emerald-800',
}
export function StateBadge({ state, label, className = '' }) {
  return <Badge className={`${STATE_COLORS[state] || STATE_COLORS.open} ${className}`}>{label}</Badge>
}

/** Asks for a reason (or a note) before an action that needs one; `optional` lets it be empty. */
export function ReasonDialog({ title, label = 'Lý do', confirmLabel = 'Xác nhận', optional = false, children, busy, onSubmit, onClose }) {
  const [reason, setReason] = useState('')
  const ok = optional || reason.trim().length >= 3
  return (
    <Modal title={title} onClose={onClose}
           footer={<><Button onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={!ok || busy} onClick={() => onSubmit(reason.trim())}>{confirmLabel}</Button></>}>
      {children}
      <Field label={label} hint={optional ? undefined : 'Bắt buộc, được lưu vào lịch sử thao tác'}>
        <textarea className={inputClass} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
    </Modal>
  )
}

export async function downloadFile(path, name) {
  const blob = await apiBlob(path)
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function Stat({ label, value, strong, hint }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-4 py-3">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`mt-1 text-xl ${strong ? 'font-semibold text-indigo-700' : 'font-medium text-slate-900'}`}>{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-500">{hint}</div>}
    </div>
  )
}

export const toCsv = (rows) => `﻿${rows.map((r) => r.map((v) => `"${String(v ?? '').replaceAll('"', '""')}"`).join(',')).join('\r\n')}`
export function saveCsv(rows, name) {
  const url = URL.createObjectURL(new Blob([toCsv(rows)], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
