// Booking (or moving a booking): branch, day, free time, staff ("ai cũng được" by default), note.
import { useEffect, useMemo, useState } from 'react'

import { addDays, fmtTime, todayIn, zonedParts } from '../lib/time.js'
import { call, errorText } from './api.js'

const WEEKDAY = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']

export function Sheet({ title, onClose, children }) {
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/40" onClick={onClose}>
      <div className="max-h-[92vh] w-full max-w-md overflow-y-auto rounded-t-3xl bg-white p-5 pb-8 shadow-xl"
           onClick={(e) => e.stopPropagation()} role="dialog" aria-label={title}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button type="button" onClick={onClose} className="rounded-full px-3 py-1 text-2xl leading-none text-stone-400" aria-label="Đóng">×</button>
        </div>
        {children}
      </div>
    </div>
  )
}

export default function BookSheet({ info, service, booking, packages, cutoff, onClose, onDone }) {
  const [branchId, setBranchId] = useState(booking?.branch_id || info.branches[0]?.id)
  const branch = info.branches.find((b) => b.id === branchId) || info.branches[0]
  const tz = branch?.timezone || 'Asia/Ho_Chi_Minh'
  const today = todayIn(tz)
  const days = useMemo(() => Array.from({ length: 14 }, (_, i) => addDays(today, i)), [today])
  const [day, setDay] = useState(today)
  const [slots, setSlots] = useState(null)
  const [pick, setPick] = useState(null)
  const [staffId, setStaffId] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [key] = useState(() => crypto.randomUUID())
  const serviceId = booking?.service_id || service.id
  const pkg = packages?.find((p) => p.service_id === serviceId && p.left > 0 && !p.expired)

  useEffect(() => {
    let live = true
    setSlots(null)
    setPick(null)
    call('/app/me/availability', { params: { branch_id: branchId, service_id: serviceId, day } })
      .then((rows) => live && setSlots(rows))
      .catch((e) => live && (setSlots([]), setError(errorText(e))))
    return () => { live = false }
  }, [branchId, serviceId, day])

  async function submit() {
    setBusy(true)
    setError('')
    try {
      const body = { start_at: pick.start_at, employee_id: staffId || null }
      const result = booking
        ? await call(`/app/me/bookings/${booking.id}/reschedule`, { method: 'POST', body })
        : await call('/app/me/bookings', { method: 'POST', body: { ...body, branch_id: branchId, service_id: serviceId, note: note || null, idempotency_key: key } })
      onDone(result)
    } catch (e) {
      setError(errorText(e))
      setBusy(false)
    }
  }

  const groups = slots ? [['Sáng', slots.filter((s) => zonedParts(s.start_at, tz).hour < 12)],
    ['Chiều', slots.filter((s) => { const h = zonedParts(s.start_at, tz).hour; return h >= 12 && h < 17 })],
    ['Tối', slots.filter((s) => zonedParts(s.start_at, tz).hour >= 17)]].filter(([, l]) => l.length) : []

  return (
    <Sheet title={booking ? 'Đổi giờ hẹn' : 'Đặt lịch'} onClose={onClose}>
      <p className="font-medium">{booking?.service_name || service.name}</p>
      {!booking && <p className="text-sm text-stone-500">{service.duration_minutes} phút · {service.price_varies ? 'giá theo tư vấn' : `${Number(service.price_vnd).toLocaleString('vi-VN')}đ`}</p>}
      {pkg && (
        <p className="mt-2 rounded-xl bg-teal-50 px-3 py-2 text-sm text-teal-800">
          Bạn còn {pkg.left}/{pkg.total} buổi trong “{pkg.title}”. Buổi này được trừ vào gói khi làm xong.
        </p>
      )}

      {info.branches.length > 1 && !booking && (
        <label className="mt-4 block text-sm">
          <span className="text-stone-500">Chi nhánh</span>
          <select value={branchId} onChange={(e) => setBranchId(e.target.value)} className="mt-1 w-full rounded-xl border border-stone-200 px-3 py-2.5">
            {info.branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
        </label>
      )}

      <div className="-mx-5 mt-4 flex gap-2 overflow-x-auto px-5 pb-1">
        {days.map((d) => {
          const date = new Date(`${d}T00:00:00Z`)
          const on = d === day
          return (
            <button key={d} type="button" onClick={() => setDay(d)}
                    className={`flex min-w-14 flex-col items-center rounded-2xl border px-2 py-2 ${on ? 'border-teal-700 bg-teal-700 text-white' : 'border-stone-200 bg-white'}`}>
              <span className={`text-xs ${on ? 'text-teal-100' : 'text-stone-500'}`}>{d === today ? 'Nay' : WEEKDAY[date.getUTCDay()]}</span>
              <span className="text-lg font-semibold">{date.getUTCDate()}</span>
            </button>
          )
        })}
      </div>

      <div className="mt-4 min-h-24">
        {slots === null && <p className="text-sm text-stone-500">Đang tìm giờ trống…</p>}
        {slots?.length === 0 && <p className="text-sm text-stone-500">Ngày này đã kín lịch, hãy chọn ngày khác.</p>}
        {groups.map(([label, list]) => (
          <div key={label} className="mb-3">
            <p className="mb-1.5 text-xs font-medium uppercase tracking-wide text-stone-400">{label}</p>
            <div className="grid grid-cols-4 gap-2">
              {list.map((s) => (
                <button key={s.start_at} type="button" onClick={() => { setPick(s); setStaffId('') }}
                        className={`rounded-xl border py-2 text-sm font-medium ${pick?.start_at === s.start_at ? 'border-teal-700 bg-teal-700 text-white' : 'border-stone-200 bg-white'}`}>
                  {fmtTime(s.start_at, tz)}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>

      {pick && (
        <div className="mt-2 space-y-3">
          <label className="block text-sm">
            <span className="text-stone-500">Nhân viên</span>
            <select value={staffId} onChange={(e) => setStaffId(e.target.value)} className="mt-1 w-full rounded-xl border border-stone-200 px-3 py-2.5">
              <option value="">Ai cũng được</option>
              {pick.staff.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}
            </select>
          </label>
          {!booking && (
            <label className="block text-sm">
              <span className="text-stone-500">Ghi chú cho spa (không bắt buộc)</span>
              <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} rows={2}
                        className="mt-1 w-full rounded-xl border border-stone-200 px-3 py-2" placeholder="Ví dụ: da nhạy cảm, muốn phòng yên tĩnh" />
            </label>
          )}
          <p className="text-xs text-stone-500">Bạn có thể tự hủy hoặc đổi giờ trên app trước giờ hẹn {cutoff} tiếng.</p>
        </div>
      )}

      {error && <p className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>}
      <button type="button" disabled={!pick || busy} onClick={submit}
              className="mt-4 w-full rounded-2xl bg-teal-700 py-3.5 font-semibold text-white disabled:opacity-40">
        {busy ? 'Đang gửi…' : pick ? `${booking ? 'Đổi sang' : 'Đặt lúc'} ${fmtTime(pick.start_at, tz)}, ${day.split('-').reverse().slice(0, 2).join('/')}` : 'Chọn giờ'}
      </button>
    </Sheet>
  )
}
