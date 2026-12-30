import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { can, BOOKING_STATUS, DEPARTMENTS } from '../../lib/labels.js'
import { addDays, fmtTime, todayIn } from '../../lib/time.js'
import { Badge, Button, ErrorBanner } from '../../components/ui.jsx'
import { mondayOf } from '../settings/ShiftsSection.jsx'
import { LEAVE_TYPES } from '../leave/LeavePage.jsx'
import TeamSchedule from './TeamSchedule.jsx'

const DAY_NAMES = ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'Chủ nhật']

const hours = (minutes) => {
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return m ? `${h} giờ ${m} phút` : `${h} giờ`
}
const dm = (day) => `${day.slice(8, 10)}/${day.slice(5, 7)}`

const TEAM = 'team'
const monthDays = (day) => new Date(Date.UTC(Number(day.slice(0, 4)), Number(day.slice(5, 7)), 0)).getUTCDate()

/** "Lịch của tôi" / "Lịch nhân viên": shifts, appointments and days off, for any week or month, past or to come.
 *  Staff see their own; owners and managers see the whole branch or pick one person. */
export default function MySchedulePage({ me, branch }) {
  const tz = branch.timezone
  const today = todayIn(tz)
  const manager = can(me, 'schedule.team_view')
  const [range, setRange] = useState('week') // week | month
  const [anchor, setAnchor] = useState(today) // any day of the week / month shown
  const start = range === 'week' ? mondayOf(anchor) : `${anchor.slice(0, 7)}-01`
  const count = range === 'week' ? 7 : monthDays(anchor)
  const move = (step) => setAnchor(range === 'week' ? addDays(anchor, 7 * step)
    : `${(step > 0 ? addDays(start, count) : addDays(start, -1)).slice(0, 7)}-01`)
  const [employeeId, setEmployeeId] = useState(me.employee_id || (manager ? TEAM : ''))
  const team = manager && employeeId === TEAM
  const [staff, setStaff] = useState([])
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!manager) return
    api('/employees', { params: { branch_id: branch.id } })
      .then((list) => {
        const people = list.filter((e) => e.is_active && !['collaborator'].includes(e.department))
        setStaff(people)
      })
      .catch((err) => setError(errorText(err)))
  }, [manager, branch.id])

  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!employeeId || team) { setData(null); return undefined }
    let alive = true
    setError(null)
    api('/my-week', { params: { start_day: start, days: count, employee_id: employeeId === me.employee_id ? undefined : employeeId } })
      .then((value) => alive && setData(value)).catch((err) => alive && setError(errorText(err)))
    return () => { alive = false }
  }, [start, count, employeeId, team, me.employee_id, tick])
  useEffect(() => { setData(null) }, [start, count, employeeId])

  // "Đã nhận việc": tells the category lead and the front desk that the person has seen it.
  const [accepting, setAccepting] = useState(null)
  const accept = async (bookingId) => {
    setAccepting(bookingId)
    try {
      await api(`/bookings/${bookingId}/accept`, { method: 'POST' })
      setTick((t) => t + 1)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setAccepting(null)
    }
  }

  if (!me.employee_id && !manager) {
    return (
      <div className="p-8 text-sm text-slate-600">
        Tài khoản này chưa gắn với hồ sơ nhân viên nên chưa có lịch làm. Nhờ chủ spa gắn ở Cấu hình → Tài khoản đăng nhập.
      </div>
    )
  }

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className={`mx-auto space-y-4 p-4 ${team ? 'max-w-7xl' : 'max-w-5xl'}`}>
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">
            {employeeId === me.employee_id ? 'Lịch làm của tôi' : 'Lịch nhân viên'}
          </h1>
          {can(me, 'shifts.add') && <a href="#/settings/shifts" className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">Xếp ca</a>}
          {manager && (
            <select className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={employeeId}
                    onChange={(e) => setEmployeeId(e.target.value)} aria-label="Nhân viên">
              <option value={TEAM}>Cả cơ sở</option>
              {staff.map((e) => (
                <option key={e.id} value={e.id}>{e.full_name} · {DEPARTMENTS[e.department] || e.department}{e.id === me.employee_id ? ' (tôi)' : ''}</option>
              ))}
            </select>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg bg-white p-0.5 ring-1 ring-slate-200">
            {[['week', 'Tuần'], ['month', 'Tháng']].map(([key, label]) => (
              <button key={key} type="button" aria-pressed={range === key} onClick={() => setRange(key)}
                      className={`rounded-md px-3 py-1 text-sm ${range === key ? 'bg-indigo-600 text-white' : 'text-slate-600'}`}>{label}</button>
            ))}
          </div>
          <Button className="!px-2" onClick={() => move(-1)} aria-label={range === 'week' ? 'Tuần trước' : 'Tháng trước'}>‹</Button>
          <Button onClick={() => setAnchor(today)}>{range === 'week' ? 'Tuần này' : 'Tháng này'}</Button>
          <Button className="!px-2" onClick={() => move(1)} aria-label={range === 'week' ? 'Tuần sau' : 'Tháng sau'}>›</Button>
          <input type="date" className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm" value={anchor}
                 onChange={(e) => e.target.value && setAnchor(e.target.value)} aria-label="Tới ngày" title="Chọn ngày bất kỳ, đã qua hoặc sắp tới" />
          <span className="text-sm font-medium text-slate-700">
            {range === 'week' ? `${dm(start)} – ${dm(addDays(start, 6))}/${addDays(start, 6).slice(0, 4)}` : `Tháng ${Number(start.slice(5, 7))}/${start.slice(0, 4)}`}
          </span>
          {start > today && <Badge className="bg-sky-100 text-sky-800">Sắp tới</Badge>}
          {addDays(start, count - 1) < today && <Badge>Đã qua</Badge>}
        </div>
        <ErrorBanner error={error} />
        {data && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Stat label="Giờ trong ca" value={hours(data.shift_minutes)} />
            <Stat label="Giờ có khách" value={hours(data.booked_minutes)} />
            <Stat label="Kín lịch" value={data.shift_minutes ? `${Math.round((data.booked_minutes * 100) / data.shift_minutes)}%` : '–'} />
          </div>
        )}
        {team && <TeamSchedule branch={branch} start={start} days={count} today={today} onPick={setEmployeeId} />}
        {!team && !data && !error && <p className="text-sm text-slate-500">Đang tải…</p>}
        {data && !data.days.some((d) => d.shifts.length || d.bookings.length || d.leave) && (
          <p className="text-sm text-slate-600">Chưa có ca hay lịch hẹn nào trong {range === 'week' ? 'tuần' : 'tháng'} này.</p>
        )}
        {data && (
          <div className="space-y-2">
            {data.days.filter((d) => range === 'week' || d.shifts.length || d.bookings.length || d.leave || d.day === today).map((d) => {
              const i = (new Date(`${d.day}T00:00:00Z`).getUTCDay() + 6) % 7
              const isToday = d.day === today
              const free = !d.leave && d.shifts.length === 0
              return (
                <section key={d.day} aria-label={`${DAY_NAMES[i]} ${dm(d.day)}`}
                         className={`rounded-xl border bg-white ${isToday ? 'border-indigo-300 ring-1 ring-indigo-200' : 'border-slate-200'}`}>
                  <div className="flex flex-wrap items-center gap-2 px-4 py-2.5">
                    <div className="w-28">
                      <div className={`text-sm font-semibold ${isToday ? 'text-indigo-700' : 'text-slate-900'}`}>{DAY_NAMES[i]}</div>
                      <div className="text-xs text-slate-500">{dm(d.day)}{isToday && ' · hôm nay'}</div>
                    </div>
                    {d.leave && <Badge className="bg-amber-100 text-amber-800">Nghỉ · {LEAVE_TYPES[d.leave]?.[0] || d.leave}</Badge>}
                    {d.shifts.map((s) => (
                      <Badge key={s.id} className="bg-indigo-100 text-indigo-900" title={s.note || undefined}>
                        {s.branch_name ? `${s.branch_name} · ` : ''}Ca {fmtTime(s.start_at, tz)}–{fmtTime(s.end_at, tz)}
                      </Badge>
                    ))}
                    {free && <span className="text-sm text-slate-400">Không có ca</span>}
                    {d.shift_minutes > 0 && (
                      <span className="ml-auto text-xs text-slate-500">{hours(d.shift_minutes)} · {d.bookings.length} lịch hẹn</span>
                    )}
                  </div>
                  {d.bookings.length > 0 && (
                    <ul className="divide-y divide-slate-100 border-t border-slate-100">
                      {d.bookings.map((b) => {
                        const status = BOOKING_STATUS[b.status] || { label: b.status, badge: 'bg-slate-100' }
                        const mine = employeeId === me.employee_id
                        const canAccept = mine && !b.helping && !b.accepted_at && ['held', 'confirmed', 'checked_in'].includes(b.status)
                        return (
                          <li key={b.id} className="flex flex-wrap items-center gap-3 px-4 py-2 text-sm hover:bg-slate-50">
                            <a href={`#/calendar?day=${d.day}&booking=${b.id}`} className="flex min-w-0 flex-1 flex-wrap items-center gap-3">
                              <span className="w-24 font-medium tabular-nums text-slate-900">{fmtTime(b.start_at, tz)}–{fmtTime(b.end_at, tz)}</span>
                              <span className="min-w-0 flex-1">
                                <span className="text-slate-900">{b.service_name}</span>
                                <span className="text-slate-500"> · {b.customer_name}</span>
                                {b.branch_name && <span className="ml-1.5 rounded bg-amber-100 px-1.5 text-xs text-amber-900">{b.branch_name}</span>}
                                {b.helping && <span className="ml-1.5 rounded bg-slate-200 px-1.5 text-xs text-slate-700">Cùng làm</span>}
                                {b.note && <span className="block truncate text-xs text-slate-500">Ghi chú: {b.note}</span>}
                              </span>
                              <Badge className={status.badge}>{status.label}</Badge>
                            </a>
                            {canAccept && (
                              <Button variant="success" className="!py-1" disabled={accepting === b.id} onClick={() => accept(b.id)}>Đã nhận việc</Button>
                            )}
                            {b.accepted_at && ['confirmed', 'checked_in'].includes(b.status) && (
                              <span className="text-xs font-medium text-emerald-700">✓ Đã nhận</span>
                            )}
                          </li>
                        )
                      })}
                    </ul>
                  )}
                </section>
              )
            })}
          </div>
        )}
        <p className="text-xs text-slate-500">
          Ca làm do chủ spa hoặc quản lý xếp ở nút Xếp ca (Cấu hình → Xếp ca). Cần nghỉ thì gửi đơn ở mục Nghỉ phép; khi được duyệt, ca ngày đó tự hủy để không ai đặt lịch vào. Có lịch mới, đổi giờ hay hủy, chuông 🔔 trên cùng sẽ báo; xem xong bấm “Đã nhận việc” để lễ tân và trưởng hạng mục biết bạn đã nắm.
        </p>
      </div>
    </div>
  )
}

function Stat({ label, value }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 text-lg font-semibold tabular-nums text-slate-900">{value}</div>
    </div>
  )
}
