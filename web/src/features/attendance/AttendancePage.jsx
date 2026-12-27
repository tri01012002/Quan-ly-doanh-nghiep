import { useRef, useState } from 'react'

import { can } from '../../lib/labels.js'
import { api } from '../../lib/api.js'
import { addDays, fmtDay, fmtTime, todayIn } from '../../lib/time.js'
import { Badge, Button, ErrorBanner } from '../../components/ui.jsx'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { deviceHealth } from '../settings/TimeClockSection.jsx'


// What became of each punch (spa/models/devices.py PUNCH_RESULTS).
const RESULTS = {
  check_in: ['Vào', 'bg-emerald-100 text-emerald-800', ''],
  check_out: ['Ra', 'bg-indigo-100 text-indigo-800', ''],
  unmapped: ['Chưa gán', 'bg-amber-100 text-amber-800', 'Mã này chưa gán cho ai: gán ở Cấu hình → Máy chấm công, lần chấm sẽ được tính.'],
  duplicate: ['Bấm trùng', 'bg-slate-100 text-slate-500', 'Cách lần chấm trước dưới 2 phút: bỏ qua.'],
  overlap: ['Trùng giờ đã ghi', 'bg-slate-100 text-slate-500', 'Nằm giữa giờ vào và giờ ra đã ghi: bỏ qua.'],
  out_of_order: ['Cần xem', 'bg-rose-100 text-rose-700', 'Gửi về muộn, sớm hơn một lần vào đã ghi: chưa tính, cần quản lý kiểm tra.'],
  inactive: ['NV đã nghỉ', 'bg-slate-100 text-slate-500', 'Nhân viên đã tắt: không tính.'],
  clock_ahead: ['Giờ máy sai', 'bg-rose-100 text-rose-700', 'Giờ trên máy đi nhanh hơn giờ thật: chỉnh lại giờ máy.'],
}
const IMPORT_RESULTS = { ...Object.fromEntries(Object.entries(RESULTS).map(([k, v]) => [k, v[0]])), already_received: 'Đã có', too_old: 'Quá cũ' }

const mondayOf = (day) => {
  const weekday = new Date(`${day}T00:00:00Z`).getUTCDay()
  return addDays(day, -((weekday + 6) % 7))
}
const hours = (minutes) => (minutes ? `${Math.floor(minutes / 60)}g${String(minutes % 60).padStart(2, '0')}` : '–')
const dm = (day) => day.slice(8, 10) + '/' + day.slice(5, 7)

export default function AttendancePage({ me, branch }) {
  const tz = branch.timezone
  const today = todayIn(tz)
  const [week, setWeek] = useState(() => mondayOf(today))
  const [day, setDay] = useState(today)
  const [summary, sumError] = useLoad(
    () => api('/attendance/summary', { params: { branch_id: branch.id, start_day: week, end_day: addDays(week, 6) } }),
    [branch.id, week], LIVE)
  const [punches, punchError, reloadPunches] = useLoad(
    () => api('/attendance/punches', { params: { branch_id: branch.id, day } }), [branch.id, day], LIVE)
  const [status, statusError, reloadStatus] = useLoad(() => api('/attendance/devices-status'), [])
  const devices = (status?.devices || []).filter((d) => d.branch_id === branch.id)
  const rows = (summary || []).filter((r) => r.planned_shifts || r.worked_minutes || r.off_shift_checkins || r.leave_days)

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl space-y-6 p-6">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold text-slate-900">Chấm công · {branch.name}</h1>
          <div className="ml-auto flex items-center gap-2">
            <Button className="!px-2" onClick={() => setWeek(addDays(week, -7))} aria-label="Tuần trước">‹</Button>
            <Button onClick={() => setWeek(mondayOf(today))}>Tuần này</Button>
            <Button className="!px-2" onClick={() => setWeek(addDays(week, 7))} aria-label="Tuần sau">›</Button>
            <span className="text-sm text-slate-600">{dm(week)} – {dm(addDays(week, 6))}</span>
          </div>
        </div>

        <Devices me={me} devices={devices} error={statusError} onImported={() => { reloadStatus(); reloadPunches() }} />

        <section>
          <h2 className="mb-2 font-medium text-slate-900">Tổng hợp tuần</h2>
          <ErrorBanner error={sumError} />
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200 bg-slate-50">
                <tr>
                  <Th>Nhân viên</Th><Th className="text-right">Ca xếp</Th><Th className="text-right">Có mặt</Th>
                  <Th className="text-right">Vắng</Th><Th className="text-right">Nghỉ phép</Th><Th className="text-right">Đi trễ</Th><Th className="text-right">Về sớm</Th>
                  <Th className="text-right">Quên chấm ra</Th><Th className="text-right">Ngoài ca</Th><Th className="text-right">Giờ làm</Th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!summary && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
                {summary && rows.length === 0 && <tr><Td className="text-slate-500">Tuần này chưa có ca hay lần chấm nào.</Td></tr>}
                {rows.map((r) => (
                  <tr key={r.employee_id}>
                    <Td className="font-medium text-slate-900">{r.full_name}</Td>
                    <Td className="text-right">{r.planned_shifts}</Td>
                    <Td className="text-right">{r.attended_shifts}</Td>
                    <Td className={`text-right ${r.absent_shifts ? 'font-medium text-rose-700' : ''}`}>{r.absent_shifts}</Td>
                    <Td className="text-right">{r.leave_days ? `${r.leave_days} ngày` : '–'}</Td>
                    <Td className={`whitespace-nowrap text-right ${r.late_count ? 'text-amber-700' : ''}`}>{r.late_count ? `${r.late_count} lần · ${r.late_minutes}′` : '–'}</Td>
                    <Td className={`whitespace-nowrap text-right ${r.early_leave_count ? 'text-amber-700' : ''}`}>{r.early_leave_count ? `${r.early_leave_count} lần · ${r.early_leave_minutes}′` : '–'}</Td>
                    <Td className={`text-right ${r.missing_checkout ? 'font-medium text-rose-700' : ''}`}>{r.missing_checkout || '–'}</Td>
                    <Td className="text-right">{r.off_shift_checkins || '–'}</Td>
                    <Td className="text-right">{hours(r.worked_minutes)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <p className="mt-1 text-xs text-slate-500">Đi trễ / về sớm tính sau thời gian châm chước. Ngày nghỉ phép đã duyệt không tính là vắng (ca những ngày đó đã hủy khi duyệt). "Ngoài ca": chấm vào khi không có ca xếp (hoặc lần vào thứ hai trong cùng ca, ví dụ sau giờ nghỉ trưa).</p>
        </section>

        <section>
          <div className="mb-2 flex items-center gap-3">
            <h2 className="font-medium text-slate-900">Lần chấm từ máy</h2>
            <input type="date" className="rounded-lg border border-slate-300 px-2 py-1 text-sm" value={day} max={today}
                   onChange={(e) => e.target.value && setDay(e.target.value)} aria-label="Ngày" />
            <span className="text-sm text-slate-500">{fmtDay(day)}</span>
          </div>
          <ErrorBanner error={punchError} />
          <Card className="overflow-hidden">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200 bg-slate-50">
                <tr><Th>Giờ</Th><Th>Nhân viên</Th><Th>Mã trên máy</Th><Th>Máy</Th><Th>Kết quả</Th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {!punches && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
                {punches && punches.length === 0 && <tr><Td className="text-slate-500">Không có lần chấm nào trong ngày.</Td></tr>}
                {punches?.map((p) => {
                  const [label, style, why] = RESULTS[p.result] || [p.result, 'bg-slate-100 text-slate-600', '']
                  return (
                    <tr key={p.id}>
                      <Td className="whitespace-nowrap font-mono text-xs">{fmtTime(p.punched_at, tz)}</Td>
                      <Td>{p.employee_name || <span className="text-slate-400">—</span>}</Td>
                      <Td className="font-mono text-xs">{p.pin}</Td>
                      <Td className="text-slate-600">{p.device_name}{p.source === 'file' && <span className="text-xs text-slate-400"> · từ file</span>}</Td>
                      <Td><Badge className={style}>{label}</Badge>{why && <span className="ml-2 text-xs text-slate-500">{why}</span>}</Td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </Card>
        </section>
      </div>
    </div>
  )
}

function Devices({ me, devices, error, onImported }) {
  if (error) return <ErrorBanner error={error} />
  if (devices.length === 0) {
    return (
      <Card className="p-4 text-sm text-slate-600">
        Chi nhánh chưa có máy chấm công: nhân viên chấm trên ứng dụng hoặc quản lý ghi tay.
        Chủ spa thêm máy ở <a className="text-indigo-700 underline" href="#/settings/time-clock">Cấu hình → Máy chấm công</a>.
      </Card>
    )
  }
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {devices.map((d) => <DeviceRow me={me} key={d.id} device={d} onImported={onImported} />)}
    </div>
  )
}

function DeviceRow({ me, device, onImported }) {
  const input = useRef(null)
  const action = useAction()
  const [result, setResult] = useState(null)
  const [health, style] = deviceHealth(device)
  const upload = (file) => action.run(async () => {
    setResult(await api(`/attendance-devices/${device.id}/import`, { method: 'POST', body: file }))
    onImported()
  })
  return (
    <Card className="space-y-2 p-3 text-sm">
      <div className="flex items-center gap-2">
        <span className="font-medium text-slate-900">{device.display_name}</span>
        <Badge className={style}>{health}</Badge>
        {device.unmapped_punches > 0 && (
          <a href="#/settings/time-clock" className="text-xs text-amber-700 underline">{device.unmapped_punches} lần chấm chưa gán nhân viên</a>
        )}
        {can(me, 'attendance.import') && <Button className="ml-auto !py-1 text-xs" disabled={action.busy} onClick={() => input.current?.click()}>Tải file từ máy (USB)</Button>}
        <input ref={input} type="file" accept=".dat,.txt,.log" className="hidden" aria-label={`File chấm công ${device.display_name}`}
               onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) upload(f) }} />
      </div>
      <ErrorBanner error={action.error} onClose={() => action.setError(null)} />
      {result && (
        <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700">
          Đọc {result.lines} dòng{result.unreadable ? ` (${result.unreadable} dòng không đọc được)` : ''}:{' '}
          {Object.entries(result.results).map(([k, n]) => `${IMPORT_RESULTS[k] || k} ${n}`).join(' · ') || 'không có gì mới'}
        </div>
      )}
    </Card>
  )
}
