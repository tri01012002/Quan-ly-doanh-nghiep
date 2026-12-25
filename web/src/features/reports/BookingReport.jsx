import { useState } from 'react'

import { api, apiBlob } from '../../lib/api.js'
import { BOOKING_STATUS, can } from '../../lib/labels.js'
import { addDays, fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'

const STATUSES = ['confirmed', 'checked_in', 'completed', 'no_show', 'cancelled']

/** Bookings by period, branch, service, person and status together, with the same rows as a file. */
export default function BookingReport({ me, branch }) {
  const today = todayIn(branch.timezone)
  const empty = { start_day: addDays(today, -29), end_day: today, branch_id: branch.id, service_id: '', employee_id: '', status: '' }
  const [f, setF] = useState(empty)
  const [branches] = useLoad(() => api('/branches'), [])
  const [services] = useLoad(() => api('/services'), [])
  const [people] = useLoad(() => api('/employees'), [])
  const [data, error] = useLoad(() => api('/reports/bookings', { params: f }), Object.values(f))
  const { busy, error: actError, run } = useAction()
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const download = () => run(async () => {
    const query = new URLSearchParams(Object.entries(f).filter(([, v]) => v))
    const url = URL.createObjectURL(await apiBlob(`/reports/bookings/export?${query}`))
    const link = document.createElement('a')
    link.href = url
    link.download = `lich-hen-${f.start_day}-${f.end_day}.csv`
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  })
  const select = (k, label, options) => (
    <select className={inputClass} value={f[k]} onChange={set(k)} aria-label={label}>
      <option value="">{label}</option>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  )
  return (
    <div className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <input type="date" className={inputClass} value={f.start_day} max={f.end_day} onChange={(e) => e.target.value && set('start_day')(e)} aria-label="Từ ngày" />
        <input type="date" className={inputClass} value={f.end_day} min={f.start_day} onChange={(e) => e.target.value && set('end_day')(e)} aria-label="Đến ngày" />
        {select('branch_id', 'Mọi cơ sở', (branches || []).map((b) => [b.id, b.name]))}
        {select('service_id', 'Mọi dịch vụ', (services || []).map((s) => [s.id, s.name]))}
        {select('employee_id', 'Mọi người làm', (people || []).filter((p) => p.department !== 'collaborator').map((p) => [p.id, p.full_name]))}
        {select('status', 'Mọi trạng thái', STATUSES.map((s) => [s, BOOKING_STATUS[s].label]))}
      </div>
      <ErrorBanner error={error || actError} />
      {data && (
        <>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
            <span><b className="tabular-nums">{data.count}</b> lịch hẹn</span><span>Thành tiền <b className="tabular-nums">{vnd(data.amount_vnd)}</b></span>
            {STATUSES.filter((s) => data.by_status[s]).map((s) => <span key={s} className="text-slate-600">{BOOKING_STATUS[s].label} {data.by_status[s]}</span>)}
            <span className="ml-auto flex gap-2"><Button variant="ghost" onClick={() => setF(empty)}>Bỏ lọc</Button>
              {can(me, 'reports.export') && <Button disabled={busy || !data.count} onClick={download}>Tải CSV</Button>}</span>
          </div>
          <Card className="max-h-[28rem] overflow-auto">
            {data.count === 0 ? <p className="p-4 text-sm text-slate-500">Không có lịch hẹn nào khớp bộ lọc.</p> : (
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-slate-50"><tr><Th>Lúc</Th><Th>Cơ sở</Th><Th>Khách</Th><Th>Dịch vụ</Th><Th>Người làm</Th><Th>Trạng thái</Th><Th className="text-right">Thành tiền</Th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {data.rows.map((r) => (
                    <tr key={r.id}><Td className="whitespace-nowrap tabular-nums">{fmtDateTime(r.start_at, r.timezone)}</Td><Td>{r.branch_name}</Td>
                      <Td><a className="text-indigo-700 hover:underline" href={`#/customers/${r.customer_id}`}>{r.customer_name}</a></Td><Td>{r.service_name}</Td><Td>{r.employee_name}</Td>
                      <Td><Badge className={BOOKING_STATUS[r.status].badge}>{r.status_label}</Badge></Td><Td className="text-right tabular-nums">{r.amount_vnd ? vnd(r.amount_vnd) : '—'}</Td></tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
          {data.count > data.rows.length && <p className="text-xs text-slate-500">Đang hiện {data.rows.length} dòng mới nhất; tệp tải về có đủ {data.count} dòng.</p>}
        </>
      )}
    </div>
  )
}
