import { useMemo, useState } from 'react'

import { api } from '../../lib/api.js'
import { can, DEPARTMENTS } from '../../lib/labels.js'
import { addDays, fmtTime, hhmm, minutesInDay, todayIn, zonedIso, zonedParts } from '../../lib/time.js'
import { Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, useAction, useLoad } from './common.jsx'

const SHORT_DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']
const PRESETS = [
  { label: 'Ca sáng', start: '08:00', end: '14:00' },
  { label: 'Ca chiều', start: '14:00', end: '20:00' },
  { label: 'Hành chính', start: '09:00', end: '18:00' },
]
// Front-of-house first, then performers, then the rest.
const DEPARTMENT_ORDER = ['reception', 'telesale', 'technician', 'doctor', 'management', 'marketing', 'accounting']

export function mondayOf(day) {
  const weekday = (new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7
  return addDays(day, -weekday)
}

const toMinutes = (value) => {
  const [h, m] = value.split(':').map(Number)
  return h * 60 + m
}

/** ISO time for `minutes` after local midnight of `day`; minutes past 24:00 roll into the next day. */
function isoAt(day, minutes, tz) {
  return zonedIso(addDays(day, Math.floor(minutes / 1440)), minutes % 1440, tz)
}

const fmtDate = (day) => day.slice(8, 10) + '/' + day.slice(5, 7)

export default function ShiftsSection({ me, branch, branches }) {
  // Shifts are the one settings screen managers change too (their branch's staff).
  const canEdit = can(me, 'shifts.add')
  const tz = branch.timezone
  const [week, setWeek] = useState(() => mondayOf(todayIn(tz)))
  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(week, i)), [week])
  const [data, error, reload] = useLoad(async () => {
    const [employees, shifts] = await Promise.all([
      api('/employees', { params: { branch_id: branch.id, visiting: true } }),
      api('/shifts', { params: { branch_id: branch.id, start_day: week, end_day: addDays(week, 6), elsewhere: true } }),
    ])
    return { employees, shifts }
  }, [branch.id, week])
  const [adding, setAdding] = useState(null) // { employeeId, day }
  const { busy, error: actionError, setError, run } = useAction()
  const [notice, setNotice] = useState(null)

  const employees = useMemo(() => [...(data?.employees || [])].sort((a, b) =>
    DEPARTMENT_ORDER.indexOf(a.department) - DEPARTMENT_ORDER.indexOf(b.department) || a.full_name.localeCompare(b.full_name, 'vi')),
  [data])

  const cell = (employeeId, day) => (data?.shifts || []).filter((s) =>
    s.employee_id === employeeId && zonedParts(s.start_at, tz).day === day)
  const weekHours = (employeeId) => (data?.shifts || []).filter((s) => s.employee_id === employeeId && s.branch_id === branch.id)
    .reduce((sum, s) => sum + (Date.parse(s.end_at) - Date.parse(s.start_at)) / 3600000, 0)

  const placeOf = (shift) => (shift.branch_id === branch.id ? null : (branches || []).find((b) => b.id === shift.branch_id)?.name || 'Cơ sở khác')

  const cancel = (shift, employee) => run(async () => {
    const when = `${fmtTime(shift.start_at, tz)}–${fmtTime(shift.end_at, tz)} ngày ${fmtDate(zonedParts(shift.start_at, tz).day)}`
    if (!window.confirm(`Hủy ca ${when} của ${employee.full_name}?`)) return
    await api(`/shifts/${shift.id}/cancel`, { method: 'POST' })
    await reload()
  })

  /** Repeat last week's shifts into this week, skipping any that would overlap a shift already here. */
  const copyLastWeek = () => run(async () => {
    setNotice(null)
    const previous = await api('/shifts', { params: { branch_id: branch.id, start_day: addDays(week, -7), end_day: addDays(week, -1) } })
    const existing = data?.shifts || []
    const items = []
    let skipped = 0
    for (const s of previous) {
      const startDay = zonedParts(s.start_at, tz).day
      const newDay = addDays(startDay, 7)
      const start = isoAt(newDay, minutesInDay(s.start_at, startDay, tz), tz)
      const end = isoAt(newDay, minutesInDay(s.end_at, startDay, tz), tz)
      const clash = existing.some((e) => e.employee_id === s.employee_id
        && Date.parse(e.start_at) < Date.parse(end) && Date.parse(e.end_at) > Date.parse(start))
      if (clash) skipped += 1
      else items.push({ employee_id: s.employee_id, branch_id: branch.id, start_at: start, end_at: end, note: s.note })
    }
    if (items.length) await api('/shifts', { method: 'POST', body: { shifts: items } })
    setNotice(previous.length === 0 ? 'Tuần trước chưa có ca nào để chép.'
      : `Đã chép ${items.length} ca${skipped ? `, bỏ qua ${skipped} ca trùng với ca đã có` : ''}.`)
    await reload()
  })

  const today = todayIn(tz)
  return (
    <>
      <SectionHeader
        title={`Xếp ca · ${branch.name}`}
        description="Khách chỉ đặt được giờ nằm trong ca của kỹ thuật viên/bác sĩ. Không hủy được ca còn lịch hẹn: chuyển lịch sang người khác trước."
      >
        {canEdit && <Button disabled={busy || !data} onClick={copyLastWeek}>Chép ca tuần trước</Button>}
      </SectionHeader>
      <div className="mb-3 flex items-center gap-2">
        <Button className="!px-2" onClick={() => setWeek(addDays(week, -7))} aria-label="Tuần trước">‹</Button>
        <Button onClick={() => setWeek(mondayOf(today))}>Tuần này</Button>
        <Button className="!px-2" onClick={() => setWeek(addDays(week, 7))} aria-label="Tuần sau">›</Button>
        <span className="ml-2 text-sm font-medium text-slate-800">
          {fmtDate(days[0])} – {fmtDate(days[6])}/{days[6].slice(0, 4)}
        </span>
      </div>
      {notice && <div className="mb-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{notice}</div>}
      <ErrorBanner error={error || actionError} onClose={actionError ? () => setError(null) : undefined} />
      <Card className="overflow-x-auto">
        <table className="w-full min-w-[900px] table-fixed text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <th className="w-48 px-3 py-2 text-left text-xs font-medium text-slate-500">Nhân viên</th>
              {days.map((d, i) => (
                <th key={d} className={`px-2 py-2 text-left text-xs font-medium ${d === today ? 'text-indigo-700' : 'text-slate-500'}`}>
                  {SHORT_DAYS[i]} <span className="font-normal">{fmtDate(d)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!data && <tr><td className="px-3 py-3 text-slate-500" colSpan={8}>Đang tải…</td></tr>}
            {employees.map((e) => (
              <tr key={e.id}>
                <td className="px-3 py-2 align-top">
                  <div className="font-medium text-slate-900">{e.full_name}</div>
                  <div className="text-xs text-slate-500">{DEPARTMENTS[e.department] || e.department} · {Math.round(weekHours(e.id) * 10) / 10} giờ</div>
                </td>
                {days.map((d) => (
                  <td key={d} className={`group px-1.5 py-1.5 align-top ${d === today ? 'bg-indigo-50/40' : ''}`}>
                    <div className="space-y-1">
                      {cell(e.id, d).map((s) => (
                        <div key={s.id} className={`flex items-center justify-between rounded-md px-1.5 py-1 text-xs ${placeOf(s) ? 'border border-dashed border-amber-300 bg-amber-50 text-amber-900' : Date.parse(s.end_at) <= Date.now() ? 'bg-slate-100 text-slate-500' : 'bg-indigo-100 text-indigo-900'}`} title={s.note || undefined}>
                          <span>{placeOf(s) && <span className="block font-medium">{placeOf(s)}</span>}{fmtTime(s.start_at, tz)}–{fmtTime(s.end_at, tz)}</span>
                          {can(me, 'shifts.cancel') && Date.parse(s.end_at) > Date.now() && <button
                            type="button"
                            className="text-indigo-400 hover:text-rose-600"
                            aria-label={`Hủy ca ${e.full_name} ${fmtDate(d)} ${fmtTime(s.start_at, tz)}`}
                            disabled={busy}
                            onClick={() => cancel(s, e)}
                          >
                            ✕
                          </button>}
                        </div>
                      ))}
                      {canEdit && <button
                        type="button"
                        onClick={() => setAdding({ employeeId: e.id, day: d })}
                        className="w-full rounded-md border border-dashed border-slate-200 py-0.5 text-xs text-slate-400 opacity-60 hover:border-indigo-300 hover:text-indigo-600 group-hover:opacity-100"
                        aria-label={`Thêm ca ${e.full_name} ${fmtDate(d)}`}
                      >
                        +
                      </button>}
                    </div>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {adding && (
        <AddShiftDialog
          branch={branch}
          tz={tz}
          days={days}
          employees={employees}
          initial={adding}
          onClose={() => setAdding(null)}
          onSaved={() => { setAdding(null); reload() }}
        />
      )}
    </>
  )
}

function AddShiftDialog({ branch, tz, days, employees, initial, onClose, onSaved }) {
  const [employeeId, setEmployeeId] = useState(initial.employeeId)
  const [picked, setPicked] = useState([initial.day])
  const [start, setStart] = useState('09:00')
  const [end, setEnd] = useState('18:00')
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()

  const startMin = toMinutes(start)
  let endMin = toMinutes(end)
  if (endMin <= startMin) endMin += 1440 // overnight shift
  const hours = (endMin - startMin) / 60

  const toggleDay = (d) => setPicked((p) => (p.includes(d) ? p.filter((x) => x !== d) : [...p, d].sort()))
  const save = () => run(async () => {
    await api('/shifts', {
      method: 'POST',
      body: { shifts: picked.map((d) => ({ employee_id: employeeId, branch_id: branch.id, start_at: isoAt(d, startMin, tz), end_at: isoAt(d, endMin, tz), note: note.trim() || null })) },
    })
    onSaved()
  })

  return (
    <Modal
      title={`Thêm ca · ${branch.name}`}
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || picked.length === 0 || hours > 16} onClick={save}>
          Thêm {picked.length > 1 ? `${picked.length} ca` : 'ca'}
        </Button>
      </>}
    >
      <Field label="Nhân viên">
        <select className={inputClass} value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}>
          {employees.map((e) => <option key={e.id} value={e.id}>{e.full_name} · {DEPARTMENTS[e.department] || e.department}</option>)}
        </select>
      </Field>
      <div>
        <div className="mb-1 text-sm font-medium text-slate-700">Ngày</div>
        <div className="flex flex-wrap gap-1.5">
          {days.map((d, i) => (
            <button
              key={d}
              type="button"
              aria-pressed={picked.includes(d)}
              onClick={() => toggleDay(d)}
              className={`rounded-lg border px-2.5 py-1 text-xs ${picked.includes(d) ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300 text-slate-700 hover:bg-slate-50'}`}
            >
              {SHORT_DAYS[i]} {fmtDate(d)}
            </button>
          ))}
        </div>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {PRESETS.map((p) => (
          <Button key={p.label} className="!py-1 text-xs" onClick={() => { setStart(p.start); setEnd(p.end) }}>
            {p.label} {p.start}–{p.end}
          </Button>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Bắt đầu"><input className={inputClass} type="time" step="900" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
        <Field label="Kết thúc" hint={endMin > 1440 ? `Qua đêm, ${hours} giờ` : `${hours} giờ`}>
          <input className={inputClass} type="time" step="900" value={end} onChange={(e) => setEnd(e.target.value)} />
        </Field>
      </div>
      {hours > 16 && <p className="text-sm text-rose-700">Một ca dài tối đa 16 giờ.</p>}
      <Field label="Ghi chú"><input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Không bắt buộc" /></Field>
      <ErrorBanner error={error} />
      <p className="text-xs text-slate-500">Giờ theo múi giờ chi nhánh ({tz}). {hhmm(startMin)} → {hhmm(endMin % 1440)}.</p>
    </Modal>
  )
}
