import { DEPARTMENTS } from '../../lib/labels.js'
import { fmtTime, zonedParts } from '../../lib/time.js'
import { ErrorBanner } from '../../components/ui.jsx'
import { api } from '../../lib/api.js'
import { useLoad } from '../settings/common.jsx'
import { LEAVE_TYPES } from '../leave/LeavePage.jsx'

const SHORT_DAYS = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']
const weekday = (day) => new Date(`${day}T00:00:00Z`).getUTCDay()

/** "8", "8:30": the hour as short as it can be, for the narrow columns. */
const short = (value, tz) => { const p = zonedParts(value, tz); return p.minute ? `${p.hour}:${String(p.minute).padStart(2, '0')}` : `${p.hour}` }

/** Everyone of the branch, one column a day: shifts, leave and how many customers. Any week or month, past or to come. */
export default function TeamSchedule({ branch, start, days, today, onPick }) {
  const tz = branch.timezone
  const [data, error] = useLoad(() => api('/team-schedule', { params: { branch_id: branch.id, start_day: start, days } }), [branch.id, start, days])
  const month = days > 7
  if (error) return <ErrorBanner error={error} />
  if (!data) return <p className="text-sm text-slate-500">Đang tải…</p>
  const cells = data.employees.flatMap((e) => e.days)
  return (
    <div className="space-y-2">
      {!cells.some((c) => c.shifts.length || c.leave) && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Chưa có ca nào trong khoảng này. <a className="font-medium underline" href="#/settings/shifts">Xếp ca</a> để nhân viên hiện trong lịch và nhận được khách.
        </p>
      )}
      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-xs text-slate-500">
              <th className="sticky left-0 z-10 bg-slate-50 px-3 py-2 text-left font-medium">Nhân viên</th>
              {data.days.map((d) => (
                <th key={d} className={`px-1 py-2 text-center font-medium ${d === today ? 'bg-indigo-50 text-indigo-800' : ''}`}>
                  <a href={`#/calendar?day=${d}`} className="hover:underline" title="Mở lịch hẹn ngày này">
                    <span className="block">{SHORT_DAYS[weekday(d)]}</span>
                    <span className="block tabular-nums">{month ? Number(d.slice(8)) : `${d.slice(8)}/${d.slice(5, 7)}`}</span>
                  </a>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.employees.map((e) => (
              <tr key={e.id} className="border-b border-slate-100 last:border-0">
                <th scope="row" className="sticky left-0 z-10 bg-white px-3 py-2 text-left font-normal">
                  <button type="button" onClick={() => onPick(e.id)} className="whitespace-nowrap text-left font-medium text-slate-900 hover:text-indigo-700 hover:underline" title="Xem riêng người này">{e.full_name}</button>
                  <span className="block text-xs text-slate-500">{DEPARTMENTS[e.department] || e.department}</span>
                </th>
                {e.days.map((c) => {
                  const leaveName = c.leave ? LEAVE_TYPES[c.leave]?.[0] || c.leave : null
                  const times = c.shifts.map((s) => `${s.branch_name ? `${s.branch_name} ` : ''}${fmtTime(s.start_at, tz)}–${fmtTime(s.end_at, tz)}`)
                  return (
                    <td key={c.day} title={[leaveName && `Nghỉ: ${leaveName}`, ...times, c.bookings && `${c.bookings} lịch hẹn`].filter(Boolean).join(' · ') || 'Không có ca'}
                        className={`px-1 py-1.5 text-center align-top ${c.day === today ? 'bg-indigo-50/50' : ''}`}>
                      {c.leave && <span className="mb-0.5 block rounded bg-amber-100 px-1 text-xs text-amber-900">{month ? 'Nghỉ' : `Nghỉ · ${leaveName}`}</span>}
                      {c.shifts.map((s, i) => (
                        <span key={s.start_at} className={`mb-0.5 block whitespace-nowrap rounded px-1 tabular-nums ${s.branch_name ? 'bg-amber-50 text-amber-900 ring-1 ring-amber-200' : 'bg-indigo-100 text-indigo-900'} ${month ? 'text-[11px]' : 'text-xs'}`}>
                          {month ? `${short(s.start_at, tz)}–${short(s.end_at, tz)}` : times[i]}
                        </span>
                      ))}
                      {c.bookings > 0 && <span className="block text-[11px] text-slate-600">{c.bookings}{month ? ' lịch' : ' lịch hẹn'}</span>}
                      {!c.leave && !c.shifts.length && !c.bookings && <span className="text-slate-300">–</span>}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-500">Bấm tên để xem riêng một người, bấm ngày để mở lịch hẹn ngày đó.</p>
    </div>
  )
}
