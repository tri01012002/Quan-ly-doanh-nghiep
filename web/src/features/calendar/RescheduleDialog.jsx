import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { fmtDay, fmtTime, hhmm, minutesInDay, zonedIso, zonedParts } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'

/**
 * Move a booking to another time, employee and/or branch (TC-002-22). Opened by dragging a block on the day grid
 * (prefilled with the drop position) or from the booking panel (prefilled with the current time).
 * The server re-checks everything: shift, skills, rooms/machines, the customer's other bookings,
 * and that nobody changed the booking meanwhile (version).
 */
export default function RescheduleDialog({ booking: b, data, branch, branches = [], tz, initial, onClose, onDone }) {
  const current = zonedParts(b.start_at, tz)
  const [day, setDay] = useState(initial.day || current.day)
  const [time, setTime] = useState(hhmm(initial.minutes ?? minutesInDay(b.start_at, current.day, tz)))
  const [employeeId, setEmployeeId] = useState(initial.employeeId ?? b.employee_id ?? '')
  const [targetId, setTargetId] = useState(branch.id)
  const [reason, setReason] = useState('')
  const [slots, setSlots] = useState(null)
  const elsewhere = targetId !== branch.id
  const target = branches.find((x) => x.id === targetId) || branch
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const qualified = data.qualified?.[b.service_id]
  // Another branch: its people come from its free slots (only those trained for the service).
  const remote = new Map()
  for (const s of (elsewhere ? slots || [] : [])) for (const e of s.employees) remote.set(e.id, e)
  const employees = elsewhere ? [...remote.values()]
    : data.employees.filter((e) => !qualified || qualified.includes(e.id) || e.id === b.employee_id)
  const nameOf = (id) => data.employees.find((e) => e.id === id)?.full_name || remote.get(id)?.full_name || 'Nhân viên khác'

  useEffect(() => {
    setSlots(null)
    api('/availability', {
      params: { branch_id: targetId, service_id: b.service_id, day, customer_id: b.customer_id, exclude_booking_id: b.id },
    }).then(setSlots).catch(() => setSlots([]))
  }, [targetId, b.service_id, b.customer_id, b.id, day])

  const suggestions = (slots || []).filter((s) => !employeeId || s.employees.some((e) => e.id === employeeId))
  const [h, m] = time.split(':').map(Number)
  const minutes = h * 60 + m
  const unchanged = !elsewhere && day === current.day && minutes === minutesInDay(b.start_at, current.day, tz)
    && (employeeId || null) === b.employee_id

  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      const moved = await api(`/bookings/${b.id}/reschedule`, {
        method: 'POST',
        body: {
          expected_version: b.version, start_at: zonedIso(day, minutes, tz), employee_id: employeeId || null,
          branch_id: elsewhere ? targetId : null, reason: reason.trim() || null,
        },
      })
      onDone(moved, day)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      title={`Đổi lịch · ${b.customer_name}`}
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Thôi</Button>
        <Button variant="primary" disabled={busy || !time || unchanged} onClick={save}>Đổi lịch</Button>
      </>}
    >
      <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
        <div className="text-slate-500">{b.service_name}</div>
        <div>
          <span className="text-slate-500">Đang là: </span>
          <span className="font-medium">{fmtTime(b.start_at, tz)} {fmtDay(current.day)} · {nameOf(b.employee_id)}</span>
        </div>
        {b.team?.length > 0 && (
          <div><span className="text-slate-500">Cùng làm: </span>{b.team.map((p) => p.full_name).join(', ')} <span className="text-slate-500">(vẫn đi cùng sang giờ mới)</span></div>
        )}
        {!unchanged && (
          <div>
            <span className="text-slate-500">Đổi sang: </span>
            <span className="font-medium text-indigo-700">
              {time} {fmtDay(day)} · {employeeId ? nameOf(employeeId) : 'người rảnh'}{elsewhere ? ` · ${target.name}` : ''}
            </span>
          </div>
        )}
      </div>
      {branches.length > 1 && (
        <Field label="Chi nhánh" hint={elsewhere ? 'Chuyển khách sang chi nhánh này: kiểm tra lại người làm, phòng / máy và dịch vụ ở đó' : undefined}>
          <select className={inputClass} value={targetId} onChange={(e) => { setTargetId(e.target.value); setEmployeeId('') }}>
            {branches.map((x) => <option key={x.id} value={x.id}>{x.name}{x.id === branch.id ? ' (hiện tại)' : ''}</option>)}
          </select>
        </Field>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Ngày">
          <input type="date" className={inputClass} value={day} onChange={(e) => e.target.value && setDay(e.target.value)} />
        </Field>
        <Field label="Giờ bắt đầu">
          <input type="time" step={900} className={inputClass} value={time} onChange={(e) => setTime(e.target.value)} />
        </Field>
      </div>
      <Field label="Người làm">
        <select className={inputClass} value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}>
          <option value="">Ai rảnh cũng được</option>
          {employees.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
        </select>
      </Field>
      <div>
        <div className="mb-1 text-sm font-medium text-slate-700">Giờ còn trống {employeeId ? `của ${nameOf(employeeId)}` : ''}</div>
        {slots === null ? <p className="text-sm text-slate-500">Đang tìm…</p>
          : suggestions.length === 0 ? <p className="text-sm text-slate-500">Không còn giờ trống trong ngày này.</p>
            : (
              <div className="flex max-h-28 flex-wrap gap-1.5 overflow-y-auto">
                {suggestions.map((s) => {
                  const label = fmtTime(s.start_at, tz)
                  return (
                    <button key={s.start_at} type="button" onClick={() => setTime(label)}
                      className={`rounded-md px-2 py-1 text-xs ring-1 ${label === time ? 'bg-indigo-600 text-white ring-indigo-600' : 'bg-white text-slate-700 ring-slate-300 hover:ring-indigo-400'}`}>
                      {label}
                    </button>
                  )
                })}
              </div>
            )}
      </div>
      <Field label="Lý do đổi (lưu vào lịch sử lịch hẹn)">
        <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500}
          placeholder={elsewhere ? 'Ví dụ: khách ở gần chi nhánh này hơn' : 'Ví dụ: khách bận đột xuất'} />
      </Field>
      <p className="text-xs text-slate-500">
        Hệ thống không tự nhắn khách khi đổi lịch: hãy báo khách giờ mới. Tin nhắc lịch qua ZNS sẽ gửi theo giờ mới.
      </p>
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </Modal>
  )
}
