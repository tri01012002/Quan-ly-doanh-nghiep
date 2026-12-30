import { useEffect, useRef, useState } from 'react'

import { BOOKING_STATUS, CHANNELS, DEPARTMENTS } from '../../lib/labels.js'
import { hhmm, minutesInDay, todayIn, zonedParts } from '../../lib/time.js'

const PX = 1.2 // pixels per minute: one hour = 72px
const STEP = 15
const MOVABLE = ['held', 'confirmed']

function useNowMinutes(day, tz) {
  const read = () => (todayIn(tz) === day ? (() => { const p = zonedParts(Date.now(), tz); return p.hour * 60 + p.minute })() : null)
  const [now, setNow] = useState(read)
  useEffect(() => {
    setNow(read())
    const timer = setInterval(() => setNow(read()), 60000)
    return () => clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [day, tz])
  return now
}

export default function DayGrid({ data, day, tz, rates, showCancelled, selectedId, onSelect, onCreate, onMove }) {
  const now = useNowMinutes(day, tz)
  const columns = useRef({})
  const dragRef = useRef(null)
  const suppressClick = useRef(false)
  const [drag, setDrag] = useState(null)
  const shiftsBy = {}
  for (const s of data.shifts) {
    (shiftsBy[s.employee_id] ||= []).push([
      Math.max(0, minutesInDay(s.start_at, day, tz)), Math.min(1440, minutesInDay(s.end_at, day, tz)),
    ])
  }
  const edges = data.shifts.length ? Object.values(shiftsBy).flat() : []
  const start = Math.min(8 * 60, ...edges.map(([a]) => Math.floor(a / 60) * 60))
  const end = Math.max(21 * 60, ...edges.map(([, b]) => Math.ceil(b / 60) * 60))
  const height = (end - start) * PX
  const y = (minutes) => (Math.min(Math.max(minutes, start), end) - start) * PX
  const hours = []
  for (let m = start; m <= end; m += 60) hours.push(m)

  if (data.employees.length === 0) {
    return <div className="p-8 text-sm text-slate-500">Chi nhánh chưa có kỹ thuật viên / bác sĩ nào.</div>
  }

  const visible = data.bookings.filter((b) => showCancelled || b.status !== 'cancelled')

  // ---------------------------------------------------------------- drag to move
  // Pointer events (mouse, pen and touch). A press that moves less than 5px is a click.
  const canMove = (b) => onMove && MOVABLE.includes(b.status) && Date.parse(b.start_at) > Date.now()

  const checkDrop = (b, employeeId, minutes, length) => {
    const qualified = data.qualified?.[b.service_id]
    if (qualified && !qualified.includes(employeeId)) return 'Chưa được giao dịch vụ này'
    if (!(shiftsBy[employeeId] || []).some(([a, z]) => minutes >= a && minutes + length <= z)) return 'Ngoài ca làm'
    if (now != null && minutes < now) return 'Giờ đã qua'
    return null
  }

  const startDrag = (ev, b, s, e) => {
    if (!canMove(b) || ev.button !== 0) return
    const rect = columns.current[b.employee_id]?.getBoundingClientRect()
    if (!rect) return
    dragRef.current = {
      booking: b, x0: ev.clientX, y0: ev.clientY, moved: false, from: s, length: e - s,
      grab: start + (ev.clientY - rect.top) / PX - s, target: null,
    }
    try { ev.currentTarget.setPointerCapture(ev.pointerId) } catch { /* keeps working without capture */ }
  }

  const moveDrag = (ev) => {
    const d = dragRef.current
    if (!d) return
    if (!d.moved && Math.hypot(ev.clientX - d.x0, ev.clientY - d.y0) < 5) return
    d.moved = true
    let employeeId = d.target?.employeeId || d.booking.employee_id
    let rect = columns.current[employeeId].getBoundingClientRect()
    for (const [id, el] of Object.entries(columns.current)) {
      const r = el?.getBoundingClientRect()
      if (r && ev.clientX >= r.left && ev.clientX < r.right) { employeeId = id; rect = r; break }
    }
    const raw = start + (ev.clientY - rect.top) / PX - d.grab
    const minutes = Math.min(Math.max(Math.round(raw / STEP) * STEP, start), end - d.length)
    d.target = { employeeId, minutes, problem: checkDrop(d.booking, employeeId, minutes, d.length) }
    setDrag({ id: d.booking.id, ...d.target, length: d.length })
    // Scroll the grid when dragging near its top or bottom edge.
    const scroller = ev.currentTarget.closest('.overflow-auto')
    if (scroller) {
      const box = scroller.getBoundingClientRect()
      if (ev.clientY > box.bottom - 40) scroller.scrollTop += 16
      else if (ev.clientY < box.top + 80) scroller.scrollTop -= 16
    }
  }

  const endDrag = (cancelled) => {
    const d = dragRef.current
    dragRef.current = null
    setDrag(null)
    if (!d?.moved) return
    suppressClick.current = true
    const t = d.target
    if (cancelled || !t) return
    if (t.employeeId === d.booking.employee_id && t.minutes === d.from) return
    onMove({ booking: d.booking, employeeId: t.employeeId, minutes: t.minutes, problem: t.problem })
  }

  return (
    <div className="inline-flex min-w-full bg-white">
      {/* time gutter */}
      <div className="sticky left-0 z-20 w-14 shrink-0 border-r border-slate-200 bg-white">
        <div className="sticky top-0 z-10 h-14 border-b border-slate-200 bg-white" />
        <div className="relative" style={{ height }}>
          {hours.map((m) => (
            <div key={m} className="absolute right-2 -translate-y-1/2 text-[11px] text-slate-400" style={{ top: y(m) }}>
              {hhmm(m % 1440)}
            </div>
          ))}
        </div>
      </div>

      {data.employees.map((employee) => {
        const shifts = shiftsBy[employee.id] || []
        const rate = rates[employee.id]
        const onShift = (minutes) => shifts.some(([a, b]) => minutes >= a && minutes < b)
        const handleClick = (e) => {
          if (!onCreate) return
          const offset = e.clientY - e.currentTarget.getBoundingClientRect().top
          const minutes = Math.floor((start + offset / PX) / STEP) * STEP
          if (onShift(minutes)) onCreate({ employeeId: employee.id, minutes })
        }
        return (
          <div key={employee.id} className="min-w-[180px] flex-1 border-r border-slate-200">
            <div className="sticky top-0 z-10 flex h-14 flex-col justify-center border-b border-slate-200 bg-white px-3">
              <div className="truncate text-sm font-semibold text-slate-900">{employee.full_name}</div>
              <div className="flex items-center gap-2 text-[11px] text-slate-500">
                <span>{DEPARTMENTS[employee.department] || employee.department}</span>
                {rate?.pct != null ? (
                  <span className="flex items-center gap-1">
                    <span className="h-1.5 w-12 overflow-hidden rounded-full bg-slate-200">
                      <span className={`block h-full ${rate.pct >= 80 ? 'bg-emerald-500' : rate.pct >= 40 ? 'bg-indigo-500' : 'bg-amber-500'}`}
                            style={{ width: `${Math.min(100, rate.pct)}%` }} />
                    </span>
                    lấp {rate.pct}%
                  </span>
                ) : <span>nghỉ</span>}
              </div>
            </div>
            <div
              ref={(el) => { columns.current[employee.id] = el }}
              className={`off-shift relative ${onCreate ? 'cursor-pointer' : ''}`}
              style={{ height }}
              onClick={handleClick}
              title={onCreate ? 'Bấm vào giờ trống trong ca để đặt lịch' : undefined}
            >
              {shifts.map(([a, b], i) => (
                <div key={i} className="absolute inset-x-0 bg-white" style={{ top: y(a), height: y(b) - y(a) }} />
              ))}
              {hours.map((m) => (
                <div key={m} className="pointer-events-none absolute inset-x-0 border-t border-slate-200" style={{ top: y(m) }} />
              ))}
              {hours.slice(0, -1).map((m) => (
                <div key={`h${m}`} className="pointer-events-none absolute inset-x-0 border-t border-dashed border-slate-100"
                     style={{ top: y(m + 30) }} />
              ))}
              {visible.filter((b) => b.employee_id === employee.id).map((b) => {
                const s = minutesInDay(b.start_at, day, tz)
                const e = minutesInDay(b.end_at, day, tz)
                const be = minutesInDay(b.block_end_at, day, tz)
                const status = BOOKING_STATUS[b.status] || BOOKING_STATUS.confirmed
                const top = y(s)
                const main = Math.max(18, y(e) - top)
                const movable = canMove(b)
                const dragging = drag?.id === b.id
                return (
                  <button
                    key={b.id}
                    type="button"
                    onClick={(ev) => {
                      ev.stopPropagation()
                      if (suppressClick.current) { suppressClick.current = false; return }
                      onSelect(b.id)
                    }}
                    onPointerDown={(ev) => startDrag(ev, b, s, e)}
                    onPointerMove={moveDrag}
                    onPointerUp={() => endDrag(false)}
                    onPointerCancel={() => endDrag(true)}
                    onKeyDown={(ev) => { if (ev.key === 'Escape' && dragRef.current) endDrag(true) }}
                    className={`absolute left-1 right-1 overflow-hidden rounded-md text-left ${b.status === 'cancelled' ? 'z-0 opacity-70' : 'z-[1]'} ${selectedId === b.id ? 'ring-2 ring-indigo-500 ring-offset-1' : ''} ${movable ? 'cursor-grab touch-none active:cursor-grabbing' : ''} ${dragging ? 'opacity-40' : ''}`}
                    style={{ top, height: main + Math.max(0, y(be) - y(e)) }}
                    title={movable ? 'Bấm để xem, kéo để đổi giờ / đổi người' : undefined}
                    aria-label={`${hhmm(s)} ${b.customer_name}, ${b.service_name}, ${status.label}${b.needs_assignment ? ', chờ chốt người' : ''}${b.accepted_at ? ', đã nhận việc' : ''}`}
                  >
                    <div className={`border-l-4 px-1.5 py-1 text-[11px] leading-tight ${status.block}`} style={{ height: main }}>
                      <div className="flex items-center justify-between gap-1 font-semibold">
                        <span>{hhmm(s)}–{hhmm(e)}</span>
                        <span className="flex gap-0.5">
                          {b.needs_assignment && <span className="rounded bg-violet-600 px-1 text-[9px] font-bold text-white" title="Chờ trưởng hạng mục chốt người">Chờ chốt</span>}
                          {b.accepted_at && ['confirmed', 'checked_in'].includes(b.status) && <span className="text-emerald-700" title="Người làm đã nhận việc">✓</span>}
                          {b.conversation_id && <span className="rounded bg-indigo-600 px-1 text-[9px] font-bold text-white">AI</span>}
                        </span>
                      </div>
                      <div className="truncate font-medium">{b.customer_name}</div>
                      {main > 40 && <div className="truncate opacity-80">{b.service_name}</div>}
                      {main > 58 && <div className="truncate opacity-60">{CHANNELS[b.channel]?.label || b.channel}</div>}
                    </div>
                    {be > e && <div className="buffer" style={{ height: y(be) - y(e) }} title="Dọn phòng" />}
                  </button>
                )
              })}
              {visible.filter((b) => b.employee_id !== employee.id && b.team?.some((p) => p.id === employee.id)).map((b) => {
                // The same visit in the column of whoever helps with it: to look at, not to drag.
                const s = minutesInDay(b.start_at, day, tz)
                const e = minutesInDay(b.end_at, day, tz)
                const lead = data.employees.find((x) => x.id === b.employee_id)?.full_name
                const role = b.team.find((p) => p.id === employee.id).role === 'assistant' ? 'Phụ tá' : 'Cùng làm'
                return (
                  <button key={`team-${b.id}`} type="button" onClick={(ev) => { ev.stopPropagation(); onSelect(b.id) }}
                          className={`absolute left-1 right-1 overflow-hidden rounded-md border border-dashed border-slate-400 bg-slate-50 px-1.5 py-1 text-left text-[11px] leading-tight text-slate-700 ${b.status === 'cancelled' ? 'z-0 opacity-70' : 'z-[1]'} ${selectedId === b.id ? 'ring-2 ring-indigo-500 ring-offset-1' : ''}`}
                          style={{ top: y(s), height: Math.max(18, y(e) - y(s)) }}
                          aria-label={`${hhmm(s)} ${b.customer_name}, ${b.service_name}, ${role}${lead ? ` với ${lead}` : ''}`}>
                    <div className="font-semibold">{hhmm(s)}–{hhmm(e)} · {role}</div>
                    <div className="truncate font-medium">{b.customer_name}</div>
                    {lead && <div className="truncate opacity-80">Làm chính: {lead}</div>}
                  </button>
                )
              })}
              {drag?.employeeId === employee.id && (
                <div
                  className={`pointer-events-none absolute left-1 right-1 z-[3] rounded-md border-2 border-dashed px-1.5 py-1 text-[11px] font-semibold ${drag.problem ? 'border-rose-500 bg-rose-50/90 text-rose-700' : 'border-emerald-600 bg-emerald-50/90 text-emerald-800'}`}
                  style={{ top: y(drag.minutes), height: Math.max(18, drag.length * PX) }}
                >
                  {hhmm(drag.minutes)}–{hhmm(drag.minutes + drag.length)}
                  {drag.problem && <div className="font-normal">{drag.problem}</div>}
                </div>
              )}
              {now != null && now >= start && now <= end && (
                <div className="pointer-events-none absolute inset-x-0 z-[2] border-t-2 border-rose-500" style={{ top: y(now) }} />
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
