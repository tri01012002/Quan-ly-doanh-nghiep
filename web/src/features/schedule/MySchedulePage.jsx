import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { BOOKING_STATUS, DEPARTMENTS } from '../../lib/labels.js'
import { addDays, fmtTime, todayIn } from '../../lib/time.js'
import { Badge, Button, ErrorBanner } from '../../components/ui.jsx'
import { mondayOf } from '../settings/ShiftsSection.jsx'
import { LEAVE_TYPES } from '../leave/LeavePage.jsx'

const DAY_NAMES = ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'Chủ nhật']
const MANAGERS = ['owner', 'manager']

const hours = (minutes) => {
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return m ? `${h} giờ ${m} phút` : `${h} giờ`
}
const dm = (day) => `${day.slice(8, 10)}/${day.slice(5, 7)}`

/** "Lịch làm của tôi": the week's shifts, appointments and days off of the signed-in employee
 *  (owners and managers can pick anyone). */
export default function MySchedulePage({ me, branch }) {
  const tz = branch.timezone
  const today = todayIn(tz)
  const manager = MANAGERS.includes(me.role)
  const [week, setWeek] = useState(() => mondayOf(today))
  const [employeeId, setEmployeeId] = useState(me.employee_id || '')
  const [staff, setStaff] = useState([])
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!manager) return
    api('/employees', { params: { branch_id: branch.id } })
      .then((list) => {
        const people = list.filter((e) => e.is_active && !['collaborator'].includes(e.department))
        setStaff(people)
        setEmployeeId((id) => id || people[0]?.id || '')
      })
      .catch((err) => setError(errorText(err)))
  }, [manager, branch.id])

  const [tick, setTick] = useState(0)
  useEffect(() => {
    if (!employeeId) { setData(null); return }
    setError(null)
    api('/my-week', { params: { start_day: week, employee_id: employeeId === me.employee_id ? undefined : employeeId } })
      .then(setData).catch((err) => setError(errorText(err)))
  }, [week, employeeId, me.employee_id, tick])
  useEffect(() => { setData(null) }, [week, employeeId])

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
      <div className="mx-auto max-w-5xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">
            {employeeId === me.employee_id ? 'Lịch làm của tôi' : 'Lịch làm nhân viên'}
          </h1>
          {manager && (
            <select className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={employeeId}
                    onChange={(e) => setEmployeeId(e.target.value)} aria-label="Nhân viên">
              {staff.map((e) => (
                <option key={e.id} value={e.id}>{e.full_name} · {DEPARTMENTS[e.department] || e.department}{e.id === me.employee_id ? ' (tôi)' : ''}</option>
              ))}
            </select>
          )}
          <Button className="!px-2" onClick={() => setWeek(addDays(week, -7))} aria-label="Tuần trước">‹</Button>
          <Button onClick={() => setWeek(mondayOf(today))}>Tuần này</Button>
          <Button className="!px-2" onClick={() => setWeek(addDays(week, 7))} aria-label="Tuần sau">›</Button>
          <span className="text-sm font-medium text-slate-700">{dm(week)} – {dm(addDays(week, 6))}</span>
        </div>
        <ErrorBanner error={error} />
        {data && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Stat label="Giờ trong ca" value={hours(data.shift_minutes)} />
            <Stat label="Giờ có khách" value={hours(data.booked_minutes)} />
            <Stat label="Kín lịch" value={data.shift_minutes ? `${Math.round((data.booked_minutes * 100) / data.shift_minutes)}%` : '–'} />
          </div>
        )}
        {!data && !error && <p className="text-sm text-slate-500">Đang tải…</p>}
        {data && (
          <div className="space-y-2">
            {data.days.map((d, i) => {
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
                        Ca {fmtTime(s.start_at, tz)}–{fmtTime(s.end_at, tz)}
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
                        const canAccept = mine && !b.accepted_at && ['held', 'confirmed', 'checked_in'].includes(b.status)
                        return (
                          <li key={b.id} className="flex flex-wrap items-center gap-3 px-4 py-2 text-sm hover:bg-slate-50">
                            <a href={`#/calendar?day=${d.day}&booking=${b.id}`} className="flex min-w-0 flex-1 flex-wrap items-center gap-3">
                              <span className="w-24 font-medium tabular-nums text-slate-900">{fmtTime(b.start_at, tz)}–{fmtTime(b.end_at, tz)}</span>
                              <span className="min-w-0 flex-1">
                                <span className="text-slate-900">{b.service_name}</span>
                                <span className="text-slate-500"> · {b.customer_name}</span>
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
          Ca làm do chủ spa hoặc quản lý xếp ở Cấu hình → Xếp ca. Cần nghỉ thì gửi đơn ở mục Nghỉ phép; khi được duyệt, ca ngày đó tự hủy để không ai đặt lịch vào. Có lịch mới, đổi giờ hay hủy, chuông 🔔 trên cùng sẽ báo; xem xong bấm “Đã nhận việc” để lễ tân và trưởng hạng mục biết bạn đã nắm.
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
