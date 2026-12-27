import { can } from '../../lib/labels.js'
import { useEffect, useMemo, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { addDays, fmtDay, minutesInDay, todayIn, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, usePolling } from '../../components/ui.jsx'
import BookingPanel from './BookingPanel.jsx'
import DayGrid from './DayGrid.jsx'
import NewBookingDialog from './NewBookingDialog.jsx'
import RescheduleDialog from './RescheduleDialog.jsx'

const OCCUPYING = ['held', 'confirmed', 'checked_in', 'completed']

/** Booked minutes (service + cleanup) inside each employee's shifts, as a share of shift minutes. */
export function fillRates(data, day, tz) {
  const rates = {}
  for (const employee of data.employees) {
    const shifts = data.shifts.filter((s) => s.employee_id === employee.id)
      .map((s) => [minutesInDay(s.start_at, day, tz), minutesInDay(s.end_at, day, tz)])
    const capacity = shifts.reduce((sum, [a, b]) => sum + (b - a), 0)
    let booked = 0
    for (const b of data.bookings) {
      if (b.employee_id !== employee.id || !OCCUPYING.includes(b.status)) continue
      const start = minutesInDay(b.start_at, day, tz)
      const end = minutesInDay(b.block_end_at, day, tz)
      for (const [a, z] of shifts) booked += Math.max(0, Math.min(end, z) - Math.max(start, a))
    }
    rates[employee.id] = { capacity, booked, pct: capacity ? Math.round((100 * booked) / capacity) : null }
  }
  return rates
}

export default function CalendarPage({ me, branch, branches = [], initialDay, initialBooking }) {
  const tz = branch.timezone
  const [day, setDay] = useState(initialDay || todayIn(tz))
  const [selectedId, setSelectedId] = useState(initialBooking || null)
  const [creating, setCreating] = useState(null)
  const [moving, setMoving] = useState(null)
  const [notice, setNotice] = useState(null)
  useEffect(() => {
    if (!notice) return undefined
    const timer = setTimeout(() => setNotice(null), 6000)
    return () => clearTimeout(timer)
  }, [notice])
  const [showCancelled, setShowCancelled] = useState(false)
  const [data, error, reload] = usePolling(
    () => api('/calendar/day', { params: { branch_id: branch.id, day } }), 30000, [branch.id, day])

  useEffect(() => { if (initialDay) setDay(initialDay) }, [initialDay])
  useEffect(() => { if (initialBooking) setSelectedId(initialBooking) }, [initialBooking])

  const view = data && data.day === day ? data : null
  const rates = useMemo(() => (view ? fillRates(view, day, tz) : {}), [view, day, tz])
  const selected = view?.bookings.find((b) => b.id === selectedId) || null
  const canBook = can(me, 'bookings.add')

  const stats = useMemo(() => {
    if (!view) return null
    const live = view.bookings.filter((b) => !['cancelled', 'expired'].includes(b.status))
    const capacity = Object.values(rates).reduce((s, r) => s + r.capacity, 0)
    const booked = Object.values(rates).reduce((s, r) => s + r.booked, 0)
    return {
      total: live.length,
      arrived: live.filter((b) => ['checked_in', 'completed'].includes(b.status)).length,
      held: live.filter((b) => b.status === 'held').length,
      noShow: live.filter((b) => b.status === 'no_show').length,
      revenue: live.filter((b) => b.status !== 'no_show').reduce((s, b) => s + b.price_vnd, 0),
      fill: capacity ? Math.round((100 * booked) / capacity) : null,
    }
  }, [view, rates])

  const Stat = ({ label, value }) => (
    <div className="shrink-0 whitespace-nowrap rounded-lg bg-slate-50 px-3 py-1.5 ring-1 ring-slate-200 max-sm:px-2 max-sm:py-1">
      <div className="text-[11px] text-slate-500">{label}</div>
      <div className="text-sm font-semibold text-slate-900">{value}</div>
    </div>
  )

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-4 py-2.5">
        <div className="flex items-center gap-1">
          <Button onClick={() => setDay(addDays(day, -1))} aria-label="Ngày trước">‹</Button>
          <Button onClick={() => setDay(todayIn(tz))}>Hôm nay</Button>
          <Button onClick={() => setDay(addDays(day, 1))} aria-label="Ngày sau">›</Button>
        </div>
        <input type="date" className="rounded-lg border border-slate-300 px-2 py-1 text-sm" value={day}
               onChange={(e) => e.target.value && setDay(e.target.value)} aria-label="Chọn ngày" />
        <h2 className="font-semibold text-slate-900">{fmtDay(day)}</h2>
        {stats && (
          <div className="flex gap-2 max-sm:w-full max-sm:overflow-x-auto max-sm:p-px sm:flex-wrap">
            <Stat label="Lịch hẹn" value={stats.total} />
            <Stat label="Đã đến" value={stats.arrived} />
            {stats.held > 0 && <Stat label="Đang giữ chỗ" value={stats.held} />}
            {stats.noShow > 0 && <Stat label="Không đến" value={stats.noShow} />}
            <Stat label="Doanh thu dự kiến" value={vnd(stats.revenue)} />
            <Stat label="Lấp lịch" value={stats.fill == null ? '—' : `${stats.fill}%`} />
          </div>
        )}
        <div className="ml-auto flex items-center gap-3">
          <label className="flex items-center gap-1.5 text-sm text-slate-600">
            <input type="checkbox" checked={showCancelled} onChange={(e) => setShowCancelled(e.target.checked)} />
            Hiện lịch đã hủy
          </label>
          {canBook && <Button variant="primary" onClick={() => setCreating({})}>+ Đặt lịch</Button>}
        </div>
      </div>
      {error && <div className="px-4 pt-3"><ErrorBanner error={errorText(error)} /></div>}
      {notice && <div className="px-4 pt-3"><ErrorBanner error={notice} onClose={() => setNotice(null)} /></div>}
      <div className="relative min-h-0 flex-1">
        <div className="absolute inset-0 overflow-auto">
        {view ? (
          <DayGrid
            data={view}
            day={day}
            tz={tz}
            rates={rates}
            showCancelled={showCancelled}
            selectedId={selectedId}
            onSelect={setSelectedId}
            onCreate={canBook ? (slot) => setCreating(slot) : null}
            onMove={can(me, 'bookings.edit') ? ({ booking, employeeId, minutes, problem }) => {
              if (problem) setNotice(`Không chuyển được lịch của ${booking.customer_name} tới đó: ${problem.toLowerCase()}.`)
              else setMoving({ booking, initial: { day, employeeId, minutes } })
            } : null}
          />
        ) : (
          <div className="p-8 text-sm text-slate-500">Đang tải lịch…</div>
        )}
        </div>
        {selected && (
          <BookingPanel booking={selected} tz={tz} me={me} branchId={branch.id} onClose={() => setSelectedId(null)} onChanged={reload}
            onReschedule={() => setMoving({ booking: selected, initial: {} })} />
        )}
      </div>
      {moving && view && (
        <RescheduleDialog
          booking={moving.booking}
          data={view}
          branch={branch}
          branches={branches}
          tz={tz}
          initial={moving.initial}
          onClose={() => { setMoving(null); reload() }}
          onDone={(booking, newDay) => {
            setMoving(null)
            setDay(newDay)
            setSelectedId(booking.branch_id === branch.id ? booking.id : null)
            reload()
          }}
        />
      )}
      {creating && view && (
        <NewBookingDialog
          data={view}
          day={day}
          tz={tz}
          branch={branch}
          initial={creating}
          onClose={() => setCreating(null)}
          onCreated={(booking, bookedDay) => { setCreating(null); setDay(bookedDay); reload(); setSelectedId(booking.id) }}
        />
      )}
    </div>
  )
}
