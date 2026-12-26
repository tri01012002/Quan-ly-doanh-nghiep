import { useState } from 'react'

import { api } from '../../lib/api.js'
import { DEPARTMENTS } from '../../lib/labels.js'
import { addDays, todayIn } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'

const MANAGERS = ['owner', 'manager']
export const canSeeLeave = (me) => MANAGERS.includes(me.role) || Boolean(me.employee_id)

// spa/models/hr.py LEAVE_TYPES
export const LEAVE_TYPES = {
  annual: ['Phép năm', 'Có lương, trừ vào số ngày phép năm.'],
  sick: ['Nghỉ ốm', 'Không trừ phép năm; bảo hiểm xã hội trả theo giấy của cơ sở y tế.'],
  personal: ['Việc riêng có lương', 'Bản thân kết hôn (3 ngày), con kết hôn (1 ngày), bố mẹ / vợ chồng / con mất (3 ngày). Không trừ phép năm.'],
  unpaid: ['Không lương', 'Không trừ phép năm, không tính lương những ngày này.'],
}
const STATUS = {
  pending: ['Chờ duyệt', 'bg-amber-100 text-amber-800'],
  approved: ['Đã duyệt', 'bg-emerald-100 text-emerald-800'],
  rejected: ['Từ chối', 'bg-rose-100 text-rose-700'],
  cancelled: ['Đã rút', 'bg-slate-100 text-slate-500'],
}

const dmy = (day) => day.split('-').reverse().join('/')
const span = (r) => (r.start_day === r.end_day ? dmy(r.start_day) : `${dmy(r.start_day)} – ${dmy(r.end_day)}`)
const daysBetween = (a, b) => Math.round((new Date(`${b}T00:00:00Z`) - new Date(`${a}T00:00:00Z`)) / 86400000) + 1

export default function LeavePage({ branch, me }) {
  const today = todayIn(branch.timezone)
  const [year, setYear] = useState(Number(today.slice(0, 4)))
  const manager = MANAGERS.includes(me.role)
  const params = { branch_id: branch.id, year }
  const [requests, reqError, reloadRequests] = useLoad(() => api('/leave/requests', { params }), [branch.id, year], LIVE)
  const [balances, balError, reloadBalances] = useLoad(() => api('/leave/balances', { params }), [branch.id, year], LIVE)
  const [creating, setCreating] = useState(false)
  const [notice, setNotice] = useState(null)
  const reload = () => { reloadRequests(); reloadBalances() }
  const done = (text) => { setNotice(text); reload() }

  const pending = (requests || []).filter((r) => r.status === 'pending')
  const own = (balances || []).find((b) => b.employee_id === me.employee_id)

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-8 p-6">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold text-slate-900">Nghỉ phép · {branch.name}</h1>
          <div className="ml-auto flex items-center gap-2">
            <Button className="!px-2" onClick={() => setYear(year - 1)} aria-label="Năm trước">‹</Button>
            <span className="w-12 text-center text-sm font-medium text-slate-700">{year}</span>
            <Button className="!px-2" onClick={() => setYear(year + 1)} aria-label="Năm sau">›</Button>
            {(manager || me.employee_id) && <Button variant="primary" onClick={() => setCreating(true)}>Tạo đơn nghỉ</Button>}
          </div>
        </div>

        {notice && (
          <div role="status" className="flex items-start justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice(null)} aria-label="Đóng" className="text-emerald-600">✕</button>
          </div>
        )}
        <ErrorBanner error={reqError || balError} />

        {!manager && own && <OwnBalance row={own} year={year} />}

        {manager && (
          <section>
            <h2 className="font-medium text-slate-900">Chờ duyệt {pending.length > 0 && <span className="text-amber-700">({pending.length})</span>}</h2>
            <p className="mb-3 mt-0.5 max-w-3xl text-sm text-slate-500">
              Duyệt thì ca của nhân viên trong những ngày đó bị hủy, AI và lễ tân không đặt lịch cho họ được nữa. Còn lịch hẹn thì phải
              chuyển lịch trước. Đơn của chính quản lý do chủ spa duyệt.
            </p>
            {pending.length === 0
              ? <Card className="p-4 text-sm text-slate-500">Không có đơn nào đang chờ.</Card>
              : <Pending rows={pending} me={me} balances={balances || []} onDone={done} />}
          </section>
        )}

        {manager && balances && <Balances rows={balances} year={year} />}

        <section>
          <h2 className="mb-3 font-medium text-slate-900">{manager ? `Tất cả đơn năm ${year}` : `Đơn của bạn năm ${year}`}</h2>
          <History rows={(requests || []).filter((r) => !manager || r.status !== 'pending')} me={me} today={today} onDone={done} />
        </section>
      </div>
      {creating && (
        <RequestDialog me={me} manager={manager} balances={balances || []} today={today} year={year}
                       onClose={() => setCreating(false)}
                       onSaved={(r) => { setCreating(false); done(`Đã gửi đơn ${LEAVE_TYPES[r.leave_type][0].toLowerCase()} ${span(r)} (${r.days} ngày) cho ${r.employee_name}${manager ? '' : '; chờ quản lý duyệt'}.`) }} />
      )}
    </div>
  )
}

function Tile({ label, value, sub }) {
  return (
    <Card className="p-4">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{value}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
    </Card>
  )
}

function allowanceNote(row, year) {
  const extra = row.allowance - row.annual_leave_days
  if (row.hired_on && Number(row.hired_on.slice(0, 4)) === year) return `tính theo số tháng làm việc từ ${dmy(row.hired_on)}`
  if (extra > 0) return `${row.annual_leave_days} ngày + ${extra} ngày thâm niên`
  return `${row.annual_leave_days} ngày mỗi năm`
}

function OwnBalance({ row, year }) {
  return (
    <section>
      <h2 className="mb-3 font-medium text-slate-900">Phép năm {year} của bạn</h2>
      <div className="grid gap-3 sm:grid-cols-4">
        <Tile label="Được nghỉ" value={row.allowance} sub={allowanceNote(row, year)} />
        <Tile label="Đã duyệt" value={row.used} />
        <Tile label="Đang chờ duyệt" value={row.pending} />
        <Tile label="Còn lại" value={row.remaining} sub="sau khi trừ cả đơn đang chờ" />
      </div>
    </section>
  )
}

function Pending({ rows, me, balances, onDone }) {
  const { busy, error, setError, run } = useAction()
  const [rejecting, setRejecting] = useState(null)
  const left = Object.fromEntries(balances.map((b) => [b.employee_id, b]))
  const approve = (r) => run(async () => {
    const out = await api(`/leave/requests/${r.id}/approve`, { method: 'POST', body: {} })
    onDone(`Đã duyệt đơn của ${r.employee_name} (${span(r)}).${out.cancelled_shifts ? ` Đã hủy ${out.cancelled_shifts} ca của ${r.employee_name} trong những ngày này.` : ' Chưa có ca nào xếp trong những ngày này; khi xếp ca, hệ thống sẽ không cho xếp vào ngày nghỉ.'}`)
  })
  return (
    <div className="space-y-2">
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <Card className="divide-y divide-slate-100">
        {rows.map((r) => {
          const own = r.employee_id === me.employee_id && me.role !== 'owner'
          const b = left[r.employee_id]
          return (
            <div key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 text-sm">
              <div className="min-w-[10rem]">
                <div className="font-medium text-slate-900">{r.employee_name}</div>
                <div className="text-xs text-slate-500">{DEPARTMENTS[r.department] || r.department}</div>
              </div>
              <div className="min-w-[12rem]">
                <div className="text-slate-900">{span(r)} · <span className="font-medium">{r.days} ngày</span></div>
                <div className="text-xs text-slate-500">
                  {LEAVE_TYPES[r.leave_type][0]}
                  {r.leave_type === 'annual' && b && ` · còn ${b.remaining + r.days} ngày phép trước đơn này`}
                </div>
              </div>
              <div className="min-w-0 flex-1 text-slate-600">
                {r.reason || <span className="text-slate-400">Không ghi lý do</span>}
                {!r.requested_by_self && r.requested_by && <div className="text-xs text-slate-400">Tạo hộ bởi {r.requested_by}</div>}
              </div>
              {own ? (
                <span className="text-xs text-slate-500">Chờ chủ spa duyệt</span>
              ) : (
                <div className="flex gap-2">
                  <Button variant="success" disabled={busy} onClick={() => approve(r)}>Duyệt</Button>
                  <Button variant="danger" disabled={busy} onClick={() => setRejecting(r)}>Từ chối</Button>
                </div>
              )}
            </div>
          )
        })}
      </Card>
      {rejecting && <RejectDialog request={rejecting} onClose={() => setRejecting(null)}
                                  onDone={(text) => { setRejecting(null); onDone(text) }} />}
    </div>
  )
}

function RejectDialog({ request, onClose, onDone }) {
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()
  const submit = () => run(async () => {
    await api(`/leave/requests/${request.id}/reject`, { method: 'POST', body: { note: note || null } })
    onDone(`Đã từ chối đơn của ${request.employee_name} (${span(request)}).`)
  })
  return (
    <Modal title={`Từ chối đơn của ${request.employee_name}`} onClose={onClose}
           footer={<><Button onClick={onClose}>Thôi</Button><Button variant="danger" disabled={busy} onClick={submit}>Từ chối</Button></>}>
      <ErrorBanner error={error} />
      <Field label="Lý do (nhân viên sẽ thấy)">
        <textarea className={inputClass} rows={3} value={note} onChange={(e) => setNote(e.target.value)}
                  placeholder="Ví dụ: ngày đó thiếu KTV, đổi sang tuần sau được không?" />
      </Field>
    </Modal>
  )
}

function Balances({ rows, year }) {
  const R = 'text-right'
  return (
    <section>
      <h2 className="font-medium text-slate-900">Ngày phép năm {year}</h2>
      <p className="mb-3 mt-0.5 max-w-3xl text-sm text-slate-500">
        Theo Bộ luật Lao động 2019: số ngày phép năm đặt riêng từng người ở Cấu hình → Nhân viên (tối thiểu 12), cộng 1 ngày mỗi đủ 5 năm
        làm việc; năm vào làm tính theo số tháng. Ngày nghỉ tính theo lịch, gồm cả ngày không có ca. Còn lại đã trừ đơn đang chờ.
      </p>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Nhân viên</Th><Th className={R}>Được nghỉ</Th><Th className={R}>Đã duyệt</Th><Th className={R}>Đang chờ</Th>
              <Th className={R}>Còn lại</Th><Th className={R}>Ốm</Th><Th className={R}>Việc riêng</Th><Th className={R}>Không lương</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => (
              <tr key={r.employee_id}>
                <Td><div className="font-medium text-slate-900">{r.full_name}</div><div className="text-xs text-slate-500">{DEPARTMENTS[r.department] || r.department}</div></Td>
                <Td className={R}><span title={allowanceNote(r, year)}>{r.allowance}</span></Td>
                <Td className={R}>{r.used || '–'}</Td>
                <Td className={R}>{r.pending || '–'}</Td>
                <Td className={`${R} font-medium ${r.remaining <= 0 ? 'text-rose-700' : 'text-slate-900'}`}>{r.remaining}</Td>
                <Td className={R}>{r.sick || '–'}</Td>
                <Td className={R}>{r.personal || '–'}</Td>
                <Td className={R}>{r.unpaid || '–'}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </section>
  )
}

function History({ rows, me, today, onDone }) {
  const { busy, error, setError, run } = useAction()
  const manager = MANAGERS.includes(me.role)
  const withdraw = (r) => run(async () => {
    const out = await api(`/leave/requests/${r.id}/cancel`, { method: 'POST' })
    onDone(`Đã rút đơn ${span(r)} của ${r.employee_name}.${out.restored_shifts ? ` Đã xếp lại ${out.restored_shifts} ca đã hủy khi duyệt.` : ''}`)
  })
  const canWithdraw = (r) => r.status === 'pending'
    || (r.status === 'approved' && manager && r.start_day > today && (r.employee_id !== me.employee_id || me.role === 'owner'))
  if (!rows.length) return <Card className="p-4 text-sm text-slate-500">Chưa có đơn nào.</Card>
  return (
    <div className="space-y-2">
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>{manager && <Th>Nhân viên</Th>}<Th>Ngày nghỉ</Th><Th>Loại</Th><Th>Lý do</Th><Th>Trạng thái</Th><Th className="w-24" /></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => (
              <tr key={r.id}>
                {manager && <Td className="font-medium text-slate-900">{r.employee_name}</Td>}
                <Td>{span(r)} <span className="text-slate-500">· {r.days} ngày</span></Td>
                <Td>{LEAVE_TYPES[r.leave_type][0]}</Td>
                <Td className="max-w-xs text-slate-600">{r.reason || '–'}</Td>
                <Td>
                  <Badge className={STATUS[r.status][1]}>{STATUS[r.status][0]}</Badge>
                  {r.decided_by && r.status !== 'pending' && <div className="mt-0.5 text-xs text-slate-500">{r.decided_by}{r.decision_note ? `: ${r.decision_note}` : ''}</div>}
                </Td>
                <Td className="text-right">
                  {canWithdraw(r) && <Button variant="ghost" className="whitespace-nowrap" disabled={busy} onClick={() => withdraw(r)}>Rút đơn</Button>}
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

function RequestDialog({ me, manager, balances, today, year, onClose, onSaved }) {
  const [form, setForm] = useState({
    employee_id: manager ? (balances.find((b) => b.employee_id !== me.employee_id) || balances[0])?.employee_id || '' : me.employee_id,
    leave_type: 'annual', start_day: addDays(today, 1), end_day: addDays(today, 1), reason: '',
  })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => {
    const next = { ...f, [key]: e.target.value }
    if (key === 'start_day' && next.end_day < next.start_day) next.end_day = next.start_day
    return next
  })
  const days = form.start_day && form.end_day && form.end_day >= form.start_day ? daysBetween(form.start_day, form.end_day) : 0
  // Balances on screen are for the year shown; a request in another year is checked by the server.
  const balance = form.start_day.slice(0, 4) === String(year) ? balances.find((b) => b.employee_id === form.employee_id) : null
  const over = form.leave_type === 'annual' && balance && days > balance.remaining
  const submit = () => run(async () => {
    const saved = await api('/leave/requests', {
      method: 'POST',
      body: { ...form, employee_id: manager ? form.employee_id : null, reason: form.reason || null },
    })
    onSaved(saved)
  })
  return (
    <Modal title="Đơn xin nghỉ" onClose={onClose}
           footer={<><Button onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !days || !form.employee_id} onClick={submit}>Gửi đơn</Button></>}>
      <ErrorBanner error={error} />
      {manager && (
        <Field label="Nhân viên" hint="Ghi hộ khi nhân viên báo nghỉ qua điện thoại, hoặc nghỉ ốm đã qua.">
          <select className={inputClass} value={form.employee_id} onChange={set('employee_id')}>
            {balances.map((b) => <option key={b.employee_id} value={b.employee_id}>{b.full_name} · {DEPARTMENTS[b.department] || b.department}</option>)}
          </select>
        </Field>
      )}
      <Field label="Loại nghỉ" hint={LEAVE_TYPES[form.leave_type][1]}>
        <select className={inputClass} value={form.leave_type} onChange={set('leave_type')}>
          {Object.entries(LEAVE_TYPES).map(([key, [label]]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Từ ngày"><input type="date" className={inputClass} value={form.start_day} onChange={set('start_day')} /></Field>
        <Field label="Đến hết ngày"><input type="date" className={inputClass} value={form.end_day} min={form.start_day} onChange={set('end_day')} /></Field>
      </div>
      <div className={`rounded-lg px-3 py-2 text-sm ${over ? 'bg-amber-50 text-amber-800' : 'bg-slate-50 text-slate-700'}`}>
        {days ? `${days} ngày nghỉ` : 'Chọn ngày kết thúc từ ngày bắt đầu trở đi'}
        {form.leave_type === 'annual' && balance && ` · còn ${balance.remaining} ngày phép năm ${year}`}
        {over && '. Không đủ: chia phần dư sang nghỉ không lương.'}
      </div>
      <Field label="Lý do (không bắt buộc)">
        <textarea className={inputClass} rows={2} value={form.reason} onChange={set('reason')} maxLength={1000} />
      </Field>
    </Modal>
  )
}
