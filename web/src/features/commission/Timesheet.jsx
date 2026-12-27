import { Fragment, useMemo, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { can, DEPARTMENTS } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, LIVE, useLoad } from '../settings/common.jsx'
import { monthBounds, saveCsv } from './shared.jsx'

const COLORS = {
  work: 'bg-emerald-100 text-emerald-800', half: 'bg-lime-100 text-lime-800', absent: 'bg-rose-100 text-rose-700',
  annual: 'bg-sky-100 text-sky-800', personal: 'bg-sky-100 text-sky-800', sick: 'bg-amber-100 text-amber-800',
  unpaid: 'bg-slate-200 text-slate-700', holiday: 'bg-violet-100 text-violet-800',
}
const SOURCES = { attendance: 'chấm công', leave: 'đơn nghỉ đã duyệt', holiday: 'ngày lễ', shift: 'có ca nhưng không chấm công', adjustment: 'sửa tay' }
const WEEKDAYS = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']
const num = (v) => String(v).replace('.', ',')

/** Bảng công tháng: mỗi nhân viên một dòng, mỗi ngày một ô; kế toán sửa ngày (bắt buộc lý do, có lịch sử). */
export default function Timesheet({ me, branch, month, onChanged }) {
  const [first, last] = monthBounds(month)
  const [data, error, reload] = useLoad(() => api('/timesheet', { params: { branch_id: branch.id, start_day: first, end_day: last } }), [branch.id, month], LIVE)
  const [cell, setCell] = useState(null) // {row, day, entry}
  const [onlyIssues, setOnlyIssues] = useState(false)
  const days = useMemo(() => {
    const out = []
    for (let d = new Date(`${first}T00:00:00Z`); d <= new Date(`${last}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + 1)) {
      out.push({ iso: d.toISOString().slice(0, 10), dom: d.getUTCDate(), dow: d.getUTCDay() })
    }
    return out
  }, [first, last])

  if (error) return <ErrorBanner error={error} />
  if (!data) return <p className="text-sm text-slate-500">Đang tải…</p>
  const std = data.work_month.workdays
  const issues = (r) => r.totals.absent_days + r.totals.missing_checkout + r.totals.adjusted_days > 0
    || Object.values(r.days).some((d) => d.check_in && !d.shift)
  const rows = onlyIssues ? data.employees.filter(issues) : data.employees

  const download = () => {
    const head = ['Mã NV', 'Họ tên', 'Bộ phận', ...days.map((d) => d.dom), 'Đi làm', 'Nghỉ có lương', 'Nghỉ lễ', 'Nghỉ ốm',
      'Không lương', 'Vắng', 'Tổng công', 'Công chuẩn', 'Đi muộn (phút)', 'Thiếu giờ ra', 'Ngày sửa tay']
    const body = data.employees.map((r) => [r.code, r.full_name, DEPARTMENTS[r.department] || r.department,
      ...days.map((d) => r.days[d.iso]?.short || ''), r.totals.worked_units, r.totals.paid_leave_days, r.totals.holiday_days,
      r.totals.sick_days, r.totals.unpaid_days, r.totals.absent_days, r.totals.paid_units, std, r.totals.late_minutes,
      r.totals.missing_checkout, r.totals.adjusted_days])
    saveCsv([head, ...body, [], ['Ký hiệu', ...data.codes.map((c) => `${c.short} = ${c.label}`)]], `bang-cong-${branch.name}-${month}.csv`, `Bảng công ${month}`)
  }

  return (
    <div className="space-y-3">
      <WorkMonth key={month} branch={branch} info={data.work_month} onSaved={() => { reload(); onChanged?.() }} />
      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
        {data.codes.map((c) => <span key={c.code} className="flex items-center gap-1"><span className={`inline-block min-w-5 rounded px-1 text-center font-semibold ${COLORS[c.code]}`}>{c.short}</span>{c.label}</span>)}
        <span className="flex items-center gap-1"><span className="inline-block h-3 w-3 rounded-full border-2 border-indigo-500" />sửa tay</span>
        <label className="ml-auto flex items-center gap-1.5"><input type="checkbox" checked={onlyIssues} onChange={(e) => setOnlyIssues(e.target.checked)} />Chỉ người cần đối chiếu</label>
        {can(me, 'reports.export') && <Button onClick={download}>Tải CSV</Button>}
      </div>
      <Card className="overflow-x-auto">
        <table className="text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
            <tr>
              <th className="sticky left-0 z-10 bg-slate-50 px-2 py-1.5 text-left font-medium">Nhân viên</th>
              {days.map((d) => <th key={d.iso} className={`w-7 px-0.5 py-1 text-center font-medium ${d.dow === 0 ? 'text-rose-500' : ''}`}>{d.dom}<span className="block text-[10px] font-normal">{WEEKDAYS[d.dow]}</span></th>)}
              <th className="px-2 text-right font-medium">Đi làm</th><th className="px-2 text-right font-medium">Nghỉ CL</th>
              <th className="px-2 text-right font-medium">Lễ</th><th className="px-2 text-right font-medium">Vắng</th>
              <th className="px-2 text-right font-medium">Tổng công</th><th className="px-2 text-right font-medium">Thiếu / dư</th><th className="px-2 text-right font-medium">Muộn</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.length === 0 && <tr><td colSpan={days.length + 8} className="px-3 py-3 text-slate-500">{onlyIssues ? 'Không có ai cần đối chiếu.' : 'Chi nhánh chưa có nhân viên.'}</td></tr>}
            {rows.map((r) => (
              <Fragment key={r.employee_id}>
                <tr>
                  <td className="sticky left-0 z-10 whitespace-nowrap bg-white px-2 py-1">
                    <span className="font-medium text-slate-900">{r.full_name}</span>
                    <span className="ml-1 text-slate-400">{r.code}</span>
                    {!r.is_active && <span className="ml-1 text-rose-500">(nghỉ việc)</span>}
                  </td>
                  {days.map((d) => {
                    const e = r.days[d.iso]
                    const title = e ? [e.label || 'Không có dữ liệu', e.source && `(${SOURCES[e.source]})`, e.check_in && `vào ${fmtDateTime(e.check_in, branch.timezone)}`,
                      e.check_out ? `ra ${fmtDateTime(e.check_out, branch.timezone)}` : e.check_in ? 'chưa chấm ra' : '', e.late_minutes ? `muộn ${e.late_minutes} phút` : '',
                      e.reason && `Lý do sửa: ${e.reason}`, e.shift ? 'có ca' : ''].filter(Boolean).join(' · ') : 'Không có ca, không chấm công'
                    return (
                      <td key={d.iso} className="px-0.5 py-0.5 text-center">
                        <button type="button" title={title} disabled={!data.can_edit || e?.future}
                                onClick={() => setCell({ row: r, day: d.iso, entry: e })}
                                className={`h-6 w-6 rounded text-[11px] font-semibold ${e?.code ? COLORS[e.code] : 'text-slate-300'} ${e?.source === 'adjustment' ? 'ring-2 ring-indigo-500' : ''} ${e?.missing_checkout ? 'underline decoration-rose-500 decoration-2' : ''} ${data.can_edit && !e?.future ? 'hover:ring-2 hover:ring-slate-400' : 'cursor-default'}`}>
                          {e?.short || (e?.shift ? '·' : '')}
                        </button>
                      </td>
                    )
                  })}
                  <td className="px-2 text-right">{num(r.totals.worked_units)}</td>
                  <td className="px-2 text-right">{r.totals.paid_leave_days || '–'}</td>
                  <td className="px-2 text-right">{r.totals.holiday_days || '–'}</td>
                  <td className={`px-2 text-right ${r.totals.absent_days ? 'text-rose-600' : ''}`}>{r.totals.absent_days || '–'}</td>
                  <td className="px-2 text-right font-semibold text-slate-900">{num(r.totals.paid_units)}/{std}</td>
                  <td className={`px-2 text-right ${r.totals.paid_units < std ? 'text-amber-700' : 'text-emerald-700'}`}>{r.totals.paid_units === std ? 'đủ' : `${r.totals.paid_units > std ? '+' : '−'}${num(Math.abs(r.totals.paid_units - std))}`}</td>
                  <td className="px-2 text-right">{r.totals.late_minutes ? `${r.totals.late_minutes}′` : '–'}</td>
                </tr>
              </Fragment>
            ))}
          </tbody>
        </table>
      </Card>
      <WeekTotals rows={rows} />
      <PeriodTotals me={me} branch={branch} month={month} />
      <p className="text-xs text-slate-500">
        Mỗi ngày lấy theo thứ tự: sửa tay → đơn nghỉ đã duyệt → có chấm công vào (1 công; ngày chỉ xếp ca sáng hoặc chiều là nửa công) → ngày lễ → có ca nhưng không chấm công (vắng) → trống.
        Bảng lương tính đúng số ngày này (nửa công tính nửa ngày). Đối chiếu: ô gạch đỏ là chưa chấm ra; “·” là có ca chưa tới / chưa có dữ liệu.
        {data.can_edit ? ' Bấm vào ô để sửa (bắt buộc lý do, lưu lịch sử). Tháng đã chốt lương thì không sửa được.' : ' Bạn chỉ có quyền xem; quyền sửa là "Kiểm tra, sửa bảng công".'}
      </p>
      {cell && <DayDialog cell={cell} codes={data.codes} branch={branch} onClose={() => setCell(null)}
                          onSaved={() => { setCell(null); reload(); onChanged?.() }} />}
    </div>
  )
}

/** Số công của một tháng đủ, quản lý nhập riêng từng tháng; bảng công và bảng lương tính theo số này. */
function WorkMonth({ branch, info, onSaved }) {
  const [value, setValue] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const save = async (workdays) => {
    setBusy(true)
    setError(null)
    try {
      await api('/work-month', { method: 'PUT', body: { branch_id: branch.id, month: info.month, workdays } })
      setValue(null)
      onSaved()
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  return (
    <Card className="space-y-2 p-3 text-sm">
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex items-center gap-2 font-medium text-slate-900">
          Số công chuẩn tháng {info.month.slice(5)}/{info.month.slice(0, 4)}
          <span className="w-20"><input type="number" min={1} max={31} className={inputClass} value={value ?? info.workdays} disabled={!info.can_set || busy} onChange={(e) => setValue(e.target.value)} /></span>
        </label>
        {info.can_set && <Button variant="primary" disabled={busy || value === null || !Number.isInteger(Number(value)) || Number(value) < 1} onClick={() => save(Number(value))}>Lưu</Button>}
        {info.can_set && info.set_by_hand && <Button disabled={busy} onClick={() => save(null)}>Dùng mức chung</Button>}
        <span className="text-xs text-slate-500">
          {info.closed ? 'Tháng đã chốt lương, không đổi được.' : info.set_by_hand ? 'Đã nhập riêng cho tháng này.' : 'Đang dùng mức chung.'} Lương tháng = lương cơ bản × tổng công ÷ số này.
        </span>
      </div>
    </Card>
  )
}

const quarterOf = (month) => {
  const [y, m] = month.split('-').map(Number)
  const q = Math.floor((m - 1) / 3)
  const start = `${y}-${String(q * 3 + 1).padStart(2, '0')}-01`
  const endMonth = q * 3 + 3
  const end = new Date(Date.UTC(y, endMonth, 0)).toISOString().slice(0, 10)
  return [start, end, `Quý ${q + 1}/${y}`]
}

/** Tổng hợp số công theo kỳ kế toán: quý, năm hoặc khoảng tùy chọn (tối đa 1 năm), tổng và từng tháng. */
function PeriodTotals({ me, branch, month }) {
  const year = month.slice(0, 4)
  const [kind, setKind] = useState('quarter')
  const [custom, setCustom] = useState({ start: `${year}-01-01`, end: monthBounds(month)[1] })
  const [qStart, qEnd, qLabel] = quarterOf(month)
  const [start, end, label] = kind === 'quarter' ? [qStart, qEnd, qLabel]
    : kind === 'year' ? [`${year}-01-01`, `${year}-12-31`, `Năm ${year}`]
      : [custom.start, custom.end, `${custom.start.split('-').reverse().join('/')} – ${custom.end.split('-').reverse().join('/')}`]
  const [data, error] = useLoad(() => api('/timesheet/period', { params: { branch_id: branch.id, start_day: start, end_day: end } }),
    [branch.id, start, end])
  const download = () => {
    const head = ['Mã NV', 'Họ tên', 'Bộ phận', ...data.months.map((m) => `Công ${m.slice(5)}/${m.slice(0, 4)}`), 'Đi làm', 'Nghỉ có lương',
      'Nghỉ lễ', 'Nghỉ ốm', 'Không lương', 'Vắng', 'Sửa tay', 'Tổng công']
    saveCsv([head, ...data.rows.map((r) => [r.code, r.full_name, DEPARTMENTS[r.department] || r.department,
      ...data.months.map((m) => r.months[m]), r.totals.worked_units, r.totals.paid_leave_days, r.totals.holiday_days, r.totals.sick_days,
      r.totals.unpaid_days, r.totals.absent_days, r.totals.adjusted_days, r.totals.paid_units])], `bang-cong-ky-${start}-${end}.csv`, 'Bảng công theo kỳ')
  }
  return (
    <Card className="overflow-x-auto">
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 px-3 py-2 text-sm">
        <h3 className="mr-2 font-semibold text-slate-900">Tổng hợp công theo kỳ kế toán · {label}</h3>
        <div className="w-40">
          <select className={inputClass} value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Kỳ kế toán">
            <option value="quarter">Theo quý</option>
            <option value="year">Theo năm</option>
            <option value="custom">Khoảng tùy chọn</option>
          </select>
        </div>
        {kind === 'custom' && <>
          <div className="w-40"><input type="date" className={inputClass} value={custom.start} onChange={(e) => setCustom({ ...custom, start: e.target.value })} aria-label="Từ ngày" /></div>
          <div className="w-40"><input type="date" className={inputClass} value={custom.end} onChange={(e) => setCustom({ ...custom, end: e.target.value })} aria-label="Đến ngày" /></div>
        </>}
        {data && data.rows.length > 0 && can(me, 'reports.export') && <Button className="ml-auto px-3 py-1 text-xs" onClick={download}>Tải CSV</Button>}
      </div>
      {error && <div className="p-3"><ErrorBanner error={error} /></div>}
      {!data && !error && <p className="p-3 text-sm text-slate-500">Đang tải…</p>}
      {data && (
        <table className="w-full text-xs">
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
            <tr><th className="px-2 py-1.5 text-left font-medium">Nhân viên</th>
              {data.months.map((m) => <th key={m} className="px-2 py-1.5 text-right font-medium">Tháng {m.slice(5)}/{m.slice(0, 4)}</th>)}
              <th className="px-2 py-1.5 text-right font-medium">Đi làm</th><th className="px-2 py-1.5 text-right font-medium">Nghỉ CL</th>
              <th className="px-2 py-1.5 text-right font-medium">Lễ</th><th className="px-2 py-1.5 text-right font-medium">Vắng</th>
              <th className="px-2 py-1.5 text-right font-medium">Tổng công</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.rows.map((r) => (
              <tr key={r.employee_id}>
                <td className="px-2 py-1">{r.full_name} <span className="text-slate-400">{r.code}</span></td>
                {data.months.map((m) => <td key={m} className="px-2 py-1 text-right">{r.months[m] ? num(r.months[m]) : '–'}</td>)}
                <td className="px-2 py-1 text-right">{num(r.totals.worked_units)}</td>
                <td className="px-2 py-1 text-right">{r.totals.paid_leave_days || '–'}</td>
                <td className="px-2 py-1 text-right">{r.totals.holiday_days || '–'}</td>
                <td className="px-2 py-1 text-right">{r.totals.absent_days || '–'}</td>
                <td className="px-2 py-1 text-right font-semibold">{num(r.totals.paid_units)}</td>
              </tr>
            ))}
            <tr className="bg-slate-50 font-semibold">
              <td className="px-2 py-1">Tổng cộng</td>
              {data.months.map((m) => <td key={m} className="px-2 py-1 text-right">{num(data.month_totals[m])}</td>)}
              <td className="px-2 py-1 text-right">{num(data.totals.worked_units)}</td>
              <td className="px-2 py-1 text-right">{data.totals.paid_leave_days}</td>
              <td className="px-2 py-1 text-right">{data.totals.holiday_days}</td>
              <td className="px-2 py-1 text-right">{data.totals.absent_days}</td>
              <td className="px-2 py-1 text-right">{num(data.totals.paid_units)}</td>
            </tr>
          </tbody>
        </table>
      )}
    </Card>
  )
}

function WeekTotals({ rows }) {
  const weeks = [...new Set(rows.flatMap((r) => r.weeks.map((w) => w.week_start)))].sort()
  if (!weeks.length) return null
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-xs">
        <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
          <tr><th className="px-2 py-1.5 text-left font-medium">Tổng công theo tuần</th>
            {weeks.map((w) => <th key={w} className="px-2 py-1.5 text-right font-medium">Tuần từ {w.slice(8)}/{w.slice(5, 7)}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r) => (
            <tr key={r.employee_id}>
              <td className="px-2 py-1">{r.full_name}</td>
              {weeks.map((w) => {
                const x = r.weeks.find((y) => y.week_start === w)
                return <td key={w} className="px-2 py-1 text-right">{x ? `${num(x.paid_units)}${x.absent_days ? ` (vắng ${x.absent_days})` : ''}` : '–'}</td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

function DayDialog({ cell, codes, branch, onClose, onSaved }) {
  const { row, day, entry } = cell
  const [code, setCode] = useState(entry?.code || 'work')
  const [reason, setReason] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const save = async (value) => {
    setBusy(true)
    setError(null)
    try {
      await api('/timesheet/day', { method: 'PUT', body: { branch_id: branch.id, employee_id: row.employee_id, day, code: value, reason: reason.trim() } })
      onSaved()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  const ok = reason.trim().length >= 3
  return (
    <Modal title={`Sửa công ${row.full_name} · ${day.split('-').reverse().join('/')}`} onClose={onClose}
           footer={<>
             {entry?.source === 'adjustment' && <Button disabled={busy || !ok} onClick={() => save(null)}>Bỏ sửa tay (về số liệu hệ thống)</Button>}
             <Button onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !ok} onClick={() => save(code)}>Lưu</Button>
           </>}>
      {error && <p className="rounded bg-rose-50 px-3 py-2 text-sm text-rose-700">{errorText(error)}</p>}
      <p className="text-sm text-slate-600">
        Hiện tại: <b>{entry?.label || 'trống'}</b>{entry?.source ? ` (${SOURCES[entry.source]})` : ''}
        {entry?.source === 'adjustment' && entry.auto_code ? `; hệ thống ghi nhận: ${codes.find((c) => c.code === entry.auto_code)?.label}` : ''}
        {entry?.check_in ? ` · vào ${fmtDateTime(entry.check_in, branch.timezone)}${entry.check_out ? `, ra ${fmtDateTime(entry.check_out, branch.timezone)}` : ', chưa chấm ra'}` : ''}
      </p>
      <Field label="Loại ngày công">
        <select className={inputClass} value={code} onChange={(e) => setCode(e.target.value)}>
          {codes.map((c) => <option key={c.code} value={c.code}>{c.short} · {c.label}</option>)}
        </select>
      </Field>
      <Field label="Lý do" hint="Bắt buộc, được lưu vào lịch sử (người sửa, thời điểm, trước / sau)">
        <textarea className={inputClass} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
    </Modal>
  )
}
