import { useState } from 'react'

import { api, ApiError, getToken } from '../../lib/api.js'
import { can, DEPARTMENTS } from '../../lib/labels.js'
import { addDays, fmtDateTime, todayIn } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import WeekRequests from './WeekRequests.jsx'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'

export const canSeeLeave = (me) => can(me, 'leave.view') || (Boolean(me.employee_id) && can(me, 'leave.own_view'))

// spa/models/hr.py LEAVE_TYPES
export const LEAVE_TYPES = {
  annual: ['Phép năm', 'Có lương, trừ vào số ngày phép năm.'],
  sick: ['Nghỉ ốm', 'Không trừ phép năm; bảo hiểm xã hội trả theo giấy của cơ sở y tế.'],
  personal: ['Việc riêng có lương', 'Bản thân kết hôn (3 ngày), con kết hôn (1 ngày), bố mẹ / vợ chồng / con mất (3 ngày). Không trừ phép năm.'],
  unpaid: ['Không lương', 'Không trừ phép năm, không tính lương những ngày này.'],
}
const STATUS = {
  draft: ['Nháp', 'bg-slate-100 text-slate-700'],
  returned: ['Trả lại để sửa', 'bg-orange-100 text-orange-800'],
  pending: ['Chờ duyệt', 'bg-amber-100 text-amber-800'],
  approved: ['Đã duyệt', 'bg-emerald-100 text-emerald-800'],
  rejected: ['Từ chối', 'bg-rose-100 text-rose-700'],
  cancelled: ['Đã hủy', 'bg-slate-100 text-slate-500'],
}

const dmy = (day) => day.split('-').reverse().join('/')
const PARTS = { am: 'nghỉ buổi sáng', pm: 'nghỉ buổi chiều' }
const span = (r) => (r.start_day === r.end_day ? dmy(r.start_day) + (r.day_part ? ` (${PARTS[r.day_part]})` : '') : `${dmy(r.start_day)} – ${dmy(r.end_day)}`)
const num = (n) => String(n).replace('.', ',')
const daysBetween = (a, b) => Math.round((new Date(`${b}T00:00:00Z`) - new Date(`${a}T00:00:00Z`)) / 86400000) + 1

export default function LeavePage({ branch, me }) {
  const today = todayIn(branch.timezone)
  const [year, setYear] = useState(Number(today.slice(0, 4)))
  const manager = can(me, 'leave.view')
  const fileFor = can(me, 'leave.staff_add') // enters a leave for somebody else
  const mayOwn = Boolean(me.employee_id) && can(me, 'leave.own_add')
  const params = { branch_id: branch.id, year }
  const [requests, reqError, reloadRequests] = useLoad(() => api('/leave/requests', { params }), [branch.id, year], LIVE)
  const [balances, balError, reloadBalances] = useLoad(() => api('/leave/balances', { params }), [branch.id, year], LIVE)
  const [creating, setCreating] = useState(false)
  const [open, setOpen] = useState(null) // the request whose detail is open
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
            {(fileFor || mayOwn) && <Button variant="primary" onClick={() => setCreating(true)}>Tạo đơn nghỉ</Button>}
          </div>
        </div>

        {notice && (
          <div role="status" className="flex items-start justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice(null)} aria-label="Đóng" className="text-emerald-600">✕</button>
          </div>
        )}
        <ErrorBanner error={reqError || balError} />
        {!me.employee_id && can(me, 'leave.own_add') && me.role !== 'owner' && (
          <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
            Tài khoản của bạn chưa gắn hồ sơ nhân viên nên chưa tự tạo đơn nghỉ được. Nhờ chủ spa gắn ở Cấu hình → Tài khoản đăng nhập.
          </p>
        )}

        {own && <OwnBalance row={own} year={year} />}

        {manager && (
          <section>
            <h2 className="font-medium text-slate-900">Chờ duyệt {pending.length > 0 && <span className="text-amber-700">({pending.length})</span>}</h2>
            <p className="mb-3 mt-0.5 max-w-3xl text-sm text-slate-500">
              Duyệt thì ca của nhân viên trong những ngày đó bị hủy, AI và lễ tân không đặt lịch cho họ được nữa. Còn lịch hẹn thì phải
              chuyển lịch trước. Không ai tự duyệt đơn của mình; đơn của quản lý do chủ spa duyệt.
            </p>
            {pending.length === 0
              ? <Card className="p-4 text-sm text-slate-500">Không có đơn nào đang chờ.</Card>
              : <Pending rows={pending} balances={balances || []} onDone={done} onOpen={setOpen} />}
          </section>
        )}

        {can(me, 'shifts.week_approve') && <WeekRequests branch={branch} me={me} onDone={done} />}

        {manager && balances && <Balances rows={balances} year={year} />}

        <section>
          <h2 className="mb-3 font-medium text-slate-900">{manager ? `Tất cả đơn năm ${year}` : `Đơn của bạn năm ${year}`}</h2>
          <History onOpen={setOpen} manager={manager} rows={(requests || []).filter((r) => !manager || r.status !== 'pending')} onDone={done} />
        </section>
      </div>
      {creating && (
        <RequestDialog me={me} fileFor={fileFor} mayOwn={mayOwn} balances={balances || []} today={today} year={year}
                       onClose={() => setCreating(false)}
                       onSaved={(r) => { setCreating(false); done(`${r.status === 'draft' ? 'Đã lưu nháp' : 'Đã gửi'} đơn ${LEAVE_TYPES[r.leave_type][0].toLowerCase()} ${span(r)} (${num(r.days)} ngày) của ${r.employee_name}${r.status === 'draft' ? '' : '; chờ duyệt'}.`) }} />
      )}
      {open && <DetailDialog id={open} balances={balances || []} year={year} tz={branch.timezone}
                             onClose={() => setOpen(null)} onChanged={(text) => done(text)} />}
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

function Pending({ rows, balances, onDone, onOpen }) {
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
          const b = left[r.employee_id]
          return (
            <div key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 text-sm">
              <div className="min-w-[10rem]">
                <button type="button" className="font-medium text-indigo-700 hover:underline" onClick={() => onOpen(r.id)}>{r.employee_name}</button>
                <div className="text-xs text-slate-500">{DEPARTMENTS[r.department] || r.department}</div>
              </div>
              <div className="min-w-[12rem]">
                <div className="text-slate-900">{span(r)} · <span className="font-medium">{num(r.days)} ngày</span></div>
                <div className="text-xs text-slate-500">
                  {LEAVE_TYPES[r.leave_type][0]}
                  {r.leave_type === 'annual' && b && ` · còn ${num(b.remaining + r.days)} ngày phép trước đơn này`}
                </div>
              </div>
              <div className="min-w-0 flex-1 text-slate-600">
                {r.reason || <span className="text-slate-400">Không ghi lý do</span>}
                {r.files.length > 0 && <span className="ml-2 text-xs text-slate-500">{r.files.length} tệp</span>}
                {!r.requested_by_self && r.requested_by && <div className="text-xs text-slate-400">Tạo hộ bởi {r.requested_by}</div>}
              </div>
              <div className="flex gap-2">
                {r.can.approve && <Button variant="success" disabled={busy} onClick={() => approve(r)}>Duyệt</Button>}
                {r.can.reject && <Button disabled={busy} onClick={() => setRejecting({ request: r, back: true })}>Trả lại</Button>}
                {r.can.reject && <Button variant="danger" disabled={busy} onClick={() => setRejecting({ request: r })}>Từ chối</Button>}
                {!r.can.approve && !r.can.reject && <span className="text-xs text-slate-500">{r.own ? 'Đơn của bạn: ' : ''}{r.owner_decides ? 'Chờ chủ spa duyệt' : 'Chờ người có quyền duyệt'}</span>}
              </div>
            </div>
          )
        })}
      </Card>
      {rejecting && <RejectDialog {...rejecting} onClose={() => setRejecting(null)}
                                  onDone={(text) => { setRejecting(null); onDone(text) }} />}
    </div>
  )
}

function RejectDialog({ request, back = false, onClose, onDone }) {
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()
  const submit = () => run(async () => {
    await api(`/leave/requests/${request.id}/${back ? 'return' : 'reject'}`, { method: 'POST', body: { note: note || null } })
    onDone(`Đã ${back ? 'trả lại' : 'từ chối'} đơn của ${request.employee_name} (${span(request)}).`)
  })
  return (
    <Modal title={`${back ? 'Trả lại để sửa' : 'Từ chối'} đơn của ${request.employee_name}`} onClose={onClose}
           footer={<><Button onClick={onClose}>Thôi</Button><Button variant={back ? 'primary' : 'danger'} disabled={busy || !note.trim()} onClick={submit}>{back ? 'Trả lại' : 'Từ chối'}</Button></>}>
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

function History({ rows, manager, onDone, onOpen }) {
  const { busy, error, setError, run } = useAction()
  const withdraw = (r) => run(async () => {
    if (!window.confirm(`${r.can.withdraw ? 'Rút' : 'Hủy'} đơn nghỉ ${span(r)} của ${r.employee_name}?`)) return
    const out = await api(`/leave/requests/${r.id}/cancel`, { method: 'POST' })
    onDone(`Đã hủy đơn ${span(r)} của ${r.employee_name}.${out.restored_shifts ? ` Đã xếp lại ${out.restored_shifts} ca đã hủy khi duyệt.` : ''}`)
  })
  const send = (r) => run(async () => { await api(`/leave/requests/${r.id}/send`, { method: 'POST' }); onDone(`Đã gửi đơn ${span(r)}; chờ duyệt.`) })
  if (!rows.length) return <Card className="p-4 text-sm text-slate-500">Chưa có đơn nào.</Card>
  return (
    <div className="space-y-2">
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>{manager && <Th>Nhân viên</Th>}<Th>Ngày nghỉ</Th><Th>Loại</Th><Th>Lý do</Th><Th>Trạng thái</Th><Th /></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => (
              <tr key={r.id}>
                {manager && <Td className="font-medium text-slate-900">{r.employee_name}</Td>}
                <Td>{span(r)} <span className="text-slate-500">· {num(r.days)} ngày</span></Td>
                <Td>{LEAVE_TYPES[r.leave_type][0]}</Td>
                <Td className="max-w-xs text-slate-600">{r.reason || '–'}</Td>
                <Td>
                  <Badge className={STATUS[r.status][1]}>{STATUS[r.status][0]}</Badge>
                  {r.decided_by && r.status !== 'pending' && <div className="mt-0.5 text-xs text-slate-500">{r.decided_by}{r.decision_note ? `: ${r.decision_note}` : ''}</div>}
                </Td>
                <Td>
                  <div className="flex justify-end gap-1 whitespace-nowrap">
                    {r.can.send && <Button variant="primary" className="!px-2 !py-0.5 text-xs" disabled={busy} onClick={() => send(r)}>Gửi</Button>}
                    <Button className="!px-2 !py-0.5 text-xs" onClick={() => onOpen(r.id)}>{r.can.edit ? 'Sửa' : 'Xem'}</Button>
                    {(r.can.withdraw || r.can.cancel) && <Button variant="ghost" className="!px-2 !py-0.5 text-xs" disabled={busy} onClick={() => withdraw(r)}>{r.can.withdraw ? 'Rút đơn' : 'Hủy đơn'}</Button>}
                  </div>
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

const lengthOf = (form) => (!form.start_day || !form.end_day || form.end_day < form.start_day ? 0
  : form.day_part && form.start_day === form.end_day ? 0.5 : daysBetween(form.start_day, form.end_day))

/** The fields of a request, shared by entering, correcting and adjusting one. ``extra``: days this request already takes. */
function LeaveFields({ form, setForm, balance, year, extra = 0 }) {
  const set = (key) => (e) => setForm((f) => {
    const next = { ...f, [key]: e.target.value }
    if (key === 'start_day' && next.end_day < next.start_day) next.end_day = next.start_day
    if (next.start_day !== next.end_day) next.day_part = ''
    return next
  })
  const days = lengthOf(form)
  const remaining = balance && balance.remaining + extra
  const over = form.leave_type === 'annual' && balance && days > remaining
  return (
    <>
      <Field label="Loại nghỉ" hint={LEAVE_TYPES[form.leave_type][1]}>
        <select className={inputClass} value={form.leave_type} onChange={set('leave_type')}>
          {Object.entries(LEAVE_TYPES).map(([key, [label]]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Từ ngày"><input type="date" className={inputClass} value={form.start_day} onChange={set('start_day')} /></Field>
        <Field label="Đến hết ngày"><input type="date" className={inputClass} value={form.end_day} min={form.start_day} onChange={set('end_day')} /></Field>
      </div>
      {form.start_day === form.end_day && (
        <Field label="Nghỉ">
          <select className={inputClass} value={form.day_part} onChange={set('day_part')}>
            <option value="">Cả ngày</option><option value="am">Nửa ngày, buổi sáng</option><option value="pm">Nửa ngày, buổi chiều</option>
          </select>
        </Field>
      )}
      <div className={`rounded-lg px-3 py-2 text-sm ${over ? 'bg-amber-50 text-amber-800' : 'bg-slate-50 text-slate-700'}`}>
        {days ? `${num(days)} ngày nghỉ` : 'Chọn ngày kết thúc từ ngày bắt đầu trở đi'}
        {form.leave_type === 'annual' && balance && ` · còn ${num(remaining)} ngày phép năm ${year}`}
        {over && '. Không đủ: chia phần dư sang nghỉ không lương.'}
      </div>
      <Field label="Lý do (không bắt buộc)">
        <textarea className={inputClass} rows={2} value={form.reason} onChange={set('reason')} maxLength={1000} />
      </Field>
    </>
  )
}

const bodyOf = (form) => ({ leave_type: form.leave_type, start_day: form.start_day, end_day: form.end_day,
  day_part: form.start_day === form.end_day ? form.day_part || null : null, reason: form.reason.trim() || null })
const addFiles = async (id, files) => {
  for (const f of files) await api(`/leave/requests/${id}/files`, { method: 'POST', params: { filename: f.name }, body: f })
}

function FilePicker({ files, onChange }) {
  return (
    <Field label="Giấy tờ kèm theo (không bắt buộc)" hint="Ảnh hoặc PDF, ví dụ giấy khám bệnh. Tối đa 5 tệp.">
      <input type="file" multiple accept="image/jpeg,image/png,image/webp,application/pdf" className="text-sm" onChange={(e) => onChange([...e.target.files])} />
      {files.length > 0 && <span className="mt-1 block text-xs text-slate-500">{files.map((f) => f.name).join(', ')}</span>}
    </Field>
  )
}

function RequestDialog({ me, fileFor, mayOwn, balances, today, year, onClose, onSaved }) {
  const others = balances.filter((b) => b.employee_id !== me.employee_id)
  const [form, setForm] = useState({
    employee_id: mayOwn ? me.employee_id : others[0]?.employee_id || '',
    leave_type: 'annual', start_day: addDays(today, 1), end_day: addDays(today, 1), day_part: '', reason: '',
  })
  const [files, setFiles] = useState([])
  const { busy, error, run } = useAction()
  // Balances on screen are for the year shown; a request in another year is checked by the server.
  const balance = form.start_day.slice(0, 4) === String(year) ? balances.find((b) => b.employee_id === form.employee_id) : null
  const own = form.employee_id === me.employee_id
  const submit = (draft) => run(async () => {
    // With papers: kept as a draft until they are in, so the manager gets the whole request at once.
    const saved = await api('/leave/requests', { method: 'POST',
      body: { ...bodyOf(form), employee_id: own ? null : form.employee_id, draft: draft || files.length > 0 } })
    if (files.length) await addFiles(saved.id, files)
    onSaved(!draft && files.length ? await api(`/leave/requests/${saved.id}/send`, { method: 'POST' }) : saved)
  })
  const off = busy || !lengthOf(form) || !form.employee_id
  return (
    <Modal title="Đơn xin nghỉ" onClose={onClose}
           footer={<><Button onClick={onClose}>Thôi</Button><Button disabled={off} onClick={() => submit(true)}>Lưu nháp</Button>
             <Button variant="primary" disabled={off} onClick={() => submit(false)}>Gửi đơn</Button></>}>
      <ErrorBanner error={error} />
      {fileFor && (
        <Field label="Nhân viên" hint="Ghi hộ khi nhân viên báo nghỉ qua điện thoại, hoặc nghỉ ốm đã qua.">
          <select className={inputClass} value={form.employee_id} onChange={(e) => setForm((f) => ({ ...f, employee_id: e.target.value }))}>
            {mayOwn && <option value={me.employee_id}>Của tôi</option>}
            {others.map((b) => <option key={b.employee_id} value={b.employee_id}>{b.full_name} · {DEPARTMENTS[b.department] || b.department}</option>)}
          </select>
        </Field>
      )}
      <LeaveFields form={form} setForm={setForm} balance={balance} year={year} />
      <FilePicker files={files} onChange={setFiles} />
    </Modal>
  )
}

const ACTIONS = { created: 'Tạo đơn', edited: 'Sửa đơn', sent: 'Gửi đơn', approved: 'Duyệt', rejected: 'Từ chối', returned: 'Trả lại để sửa',
  cancelled: 'Hủy đơn', adjusted: 'Điều chỉnh đơn đã duyệt', file: 'Thêm tệp' }

/** One request: correct it while it may be, change an approved one, its papers and its whole history. */
function DetailDialog({ id, balances, year, tz, onClose, onChanged }) {
  const [r, loadError, reload] = useLoad(() => api(`/leave/requests/${id}`), [id])
  const { busy, error, setError, run } = useAction()
  const [form, setForm] = useState(null)
  const [adjusting, setAdjusting] = useState(false)
  const [note, setNote] = useState('')
  if (!r) return <Modal title="Đơn nghỉ" onClose={onClose}>{loadError ? <ErrorBanner error={loadError} /> : <p className="text-sm text-slate-500">Đang tải…</p>}</Modal>
  const values = form || { leave_type: r.leave_type, start_day: r.start_day, end_day: r.end_day, day_part: r.day_part || '', reason: r.reason || '' }
  const balance = values.start_day.slice(0, 4) === String(year) ? balances.find((b) => b.employee_id === r.employee_id) : null
  const editing = r.can.edit || adjusting
  const save = () => run(async () => {
    if (adjusting) {
      await api(`/leave/requests/${id}/adjust`, { method: 'POST', body: { ...bodyOf(values), note: note.trim() } })
      onChanged(`Đã điều chỉnh đơn của ${r.employee_name}; đơn mới chờ duyệt.`)
      onClose()
      return
    }
    await api(`/leave/requests/${id}`, { method: 'PATCH', body: bodyOf(values) })
    setForm(null)
    await reload()
    onChanged(`Đã sửa đơn của ${r.employee_name}.`)
  })
  const send = () => run(async () => { await api(`/leave/requests/${id}/send`, { method: 'POST' }); onChanged('Đã gửi đơn; chờ duyệt.'); onClose() })
  const attach = (files) => files.length && run(async () => { await addFiles(id, files); await reload(); onChanged('Đã thêm tệp.') })
  const openFile = (f) => run(async () => {
    const res = await fetch(`/api/v1/leave/files/${f.id}`, { headers: { Authorization: `Bearer ${getToken()}` } })
    if (!res.ok) throw new ApiError(res.status, 'file_not_found', 'Không mở được tệp')
    const url = URL.createObjectURL(await res.blob())
    window.open(url, '_blank')
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  })
  return (
    <Modal title={`Đơn nghỉ của ${r.employee_name}`} onClose={onClose} footer={<>
      {r.can.cancel && !adjusting && <Button className="mr-auto" onClick={() => setAdjusting(true)}>Điều chỉnh ngày nghỉ</Button>}
      <Button onClick={onClose}>Đóng</Button>
      {editing && <Button variant={r.can.send && !form ? 'secondary' : 'primary'} disabled={busy || !form || !lengthOf(values) || (adjusting && !note.trim())} onClick={save}>{adjusting ? 'Lưu điều chỉnh' : 'Lưu'}</Button>}
      {r.can.send && !form && <Button variant="primary" disabled={busy} onClick={send}>Gửi duyệt</Button>}
    </>}>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <div className="flex items-center gap-2 text-sm"><Badge className={STATUS[r.status][1]}>{STATUS[r.status][0]}</Badge>
        {r.decision_note && <span className="text-slate-600">{r.decided_by}: {r.decision_note}</span>}</div>
      {editing ? <LeaveFields form={values} setForm={(fn) => setForm(fn(values))} balance={balance} year={year}
                              extra={r.leave_type === 'annual' && ['pending', 'approved'].includes(r.status) ? r.days : 0} /> : (
        <p className="text-sm text-slate-700">{LEAVE_TYPES[r.leave_type][0]} · {span(r)} · {num(r.days)} ngày{r.reason && <><br />Lý do: {r.reason}</>}</p>
      )}
      {adjusting && <Field label="Lý do điều chỉnh" hint="Đơn cũ được hủy, đơn mới chờ duyệt lại."><input className={inputClass} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} /></Field>}
      {(r.files.length > 0 || r.can.attach) && (
        <div className="text-sm">
          <div className="mb-1 font-medium text-slate-700">Giấy tờ kèm theo</div>
          {r.files.map((f) => <button key={f.id} type="button" className="mr-3 text-indigo-700 hover:underline" onClick={() => openFile(f)}>{f.filename}</button>)}
          {r.can.attach && <input type="file" multiple accept="image/jpeg,image/png,image/webp,application/pdf" className="mt-1 block text-xs" disabled={busy}
                                  aria-label="Thêm giấy tờ" onChange={(e) => { attach([...e.target.files]); e.target.value = '' }} />}
        </div>
      )}
      <div className="text-sm">
        <div className="mb-1 font-medium text-slate-700">Lịch sử</div>
        <ul className="space-y-2">
          {r.events.map((e) => (
            <li key={e.seq}>
              <span className="text-slate-800">{ACTIONS[e.action] || e.action}</span> <span className="text-xs text-slate-500">{e.actor || 'Hệ thống'} · {fmtDateTime(e.at, tz)}</span>
              {e.changes.filter((c) => c.label !== 'Trạng thái').map((c) => <div key={c.label} className="text-xs text-slate-600">{c.label}: {c.before ?? '—'} → <b>{c.after ?? '—'}</b></div>)}
              {e.note && <div className="text-xs text-slate-600">{e.note}</div>}
            </li>
          ))}
          {r.events.length === 0 && <li className="text-xs text-slate-500">Đơn tạo trước khi có lịch sử.</li>}
        </ul>
      </div>
    </Modal>
  )
}
