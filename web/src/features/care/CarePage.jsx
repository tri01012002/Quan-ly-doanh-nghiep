import { useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { can, LEAD_STATUS } from '../../lib/labels.js'
import { addDays, fmtDateTime, fromLocalInput, toLocalInput, todayIn } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal, usePolling } from '../../components/ui.jsx'
import { Phone } from '../../components/guard.jsx'
import { Card, useAction, useLoad } from '../settings/common.jsx'
import { canSeeDashboard, presets } from '../dashboard/common.jsx'
import TelesalesView from '../dashboard/TelesalesView.jsx'
import GuidePanel from './GuidePanel.jsx'
import { RESULTS, TASK_KINDS } from './common.jsx'

const VIEWS = [['open', 'Tất cả việc'], ['today', 'Đến hạn hôm nay'], ['late', 'Quá hạn'], ['done', 'Đã xong']]

export default function CarePage({ me, branch, params }) {
  const view = [...VIEWS.map(([k]) => k), 'guides', 'results'].includes(params.view) ? params.view : 'open'
  const isTasks = VIEWS.some(([k]) => k === view)
  const [mine, setMine] = useState(false)
  const [data, error, reload] = usePolling(() => (isTasks ? api('/care/tasks', { params: { view, mine: mine || undefined } }) : Promise.resolve(null)), 60000, [view, mine])
  const [finishing, setFinishing] = useState(null)
  const [moving, setMoving] = useState(null)
  const tz = branch.timezone
  const all = can(me, 'care.assign')
  const tab = (key, label, badge) => (
    <a key={key} href={`#/care?view=${key}`} aria-current={view === key ? 'page' : undefined}
       className={`whitespace-nowrap rounded-md px-3 py-1.5 text-sm ${view === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
      {label}{badge > 0 && <span className={`ml-1.5 tabular-nums ${view === key ? 'text-indigo-100' : key === 'late' ? 'font-semibold text-rose-700' : 'text-slate-400'}`}>{badge}</span>}
    </a>
  )
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-5xl space-y-4 p-3 sm:p-6">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold text-slate-900">Chăm sóc khách</h1>
          {isTasks && all && (
            <label className="ml-auto flex items-center gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Chỉ việc của tôi
            </label>
          )}
        </div>
        <div className="flex gap-1 overflow-x-auto rounded-lg border border-slate-200 bg-white p-1">
          {VIEWS.map(([k, l]) => tab(k, l, data?.counts[k]))}
          {tab('guides', 'Kịch bản cuộc gọi')}
          {!can(me, 'dashboard.view') && Boolean(me.employee_id) && tab('results', 'Kết quả của tôi')}
          {canSeeDashboard(me) && <a href="#/dashboard?view=telesales" className="whitespace-nowrap rounded-md px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100">Hiệu quả telesales</a>}
        </div>
        {view === 'guides' && <GuidePanel me={me} />}
        {view === 'results' && <MyResults today={todayIn(tz)} />}
        {isTasks && (
          <>
            <ErrorBanner error={error && errorText(error)} />
            {data && !data.automatic && can(me, 'care.configure') && (
              <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
                Hệ thống chưa tự tạo nhiệm vụ. <a className="font-medium underline" href="#/settings/care">Bật ở Cấu hình, mục Chăm sóc tự động</a>.
              </p>
            )}
            {!data && !error && <p className="text-sm text-slate-500">Đang tải…</p>}
            {data && !data.tasks.length && (
              <Card className="p-8 text-center text-sm text-slate-500">
                {view === 'done' ? 'Chưa có việc nào xong trong 30 ngày qua.' : view === 'late' ? 'Không có việc nào quá hạn.' : 'Không còn việc nào đang chờ.'}
              </Card>
            )}
            <ul className="space-y-2">
              {data?.tasks.map((t) => <Task key={t.id} t={t} tz={tz} all={all} onFinish={setFinishing} onMove={setMoving} />)}
            </ul>
          </>
        )}
      </div>
      {finishing && <FinishDialog me={me} task={finishing} tz={tz} onClose={() => setFinishing(null)} onSaved={() => { setFinishing(null); reload() }} />}
      {moving && <MoveDialog task={moving} tz={tz} all={all} onClose={() => setMoving(null)} onSaved={() => { setMoving(null); reload() }} />}
    </div>
  )
}

function MyResults({ today }) {
  const options = presets(today)
  const [range, setRange] = useState({ start: options[2][2], end: today })
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {options.map(([key, label, start, end]) => (
          <button key={key} type="button" aria-pressed={range.start === start && range.end === end} onClick={() => setRange({ start, end })}
                  className={`rounded-lg border px-2.5 py-1 text-sm ${range.start === start && range.end === end ? 'border-indigo-600 bg-indigo-50 text-indigo-800' : 'border-slate-300 bg-white text-slate-600'}`}>{label}</button>
        ))}
      </div>
      <TelesalesView query={range} />
    </div>
  )
}

/** One thing to do for one customer. */
export function Task({ t, tz, all, onFinish, onMove, showCustomer = true }) {
  const open = t.status === 'open'
  return (
    <li className={`rounded-xl border bg-white p-3 ${t.late ? 'border-rose-300' : 'border-slate-200'}`}>
      <div className="flex flex-wrap items-start gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-64">
          <div className="font-medium text-slate-900">{t.title}</div>
          <div className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600">
            {showCustomer && <a className="font-medium text-indigo-700 hover:underline" href={`#/crm/${t.customer_id}`}>{t.customer_name}</a>}
            {showCustomer && <Phone id={t.customer_id} phone={t.customer_phone} />}
            {showCustomer && t.interest && <span>Quan tâm: {t.interest}</span>}
            <span>{t.kind_label}{t.attempt > 1 && ` · lần ${t.attempt}`}</span>
            {showCustomer && LEAD_STATUS[t.lead_status] && <Badge className={LEAD_STATUS[t.lead_status].badge}>{LEAD_STATUS[t.lead_status].label}</Badge>}
          </div>
        </div>
        <div className="text-sm">
          {open ? (
            <div className={t.late ? 'font-medium text-rose-700' : 'text-slate-700'}>{t.late ? 'Quá hạn từ ' : 'Hạn '}{fmtDateTime(t.due_at, tz)}</div>
          ) : (
            <div className="text-slate-700">{t.result_label || 'Đã hủy'} · {fmtDateTime(t.done_at, tz)}</div>
          )}
          <div className="text-xs text-slate-500">
            {open ? (t.assigned_name ? `${t.assigned_name} phụ trách` : 'Chưa giao cho ai') : t.done_by}
            {t.escalated && open && ' · đã báo quản lý'}
          </div>
        </div>
        {open && (
          <div className="flex gap-2">
            <Button variant="primary" onClick={() => onFinish(t)}>Ghi kết quả</Button>
            <Button onClick={() => onMove(t)}>{all ? 'Giao, dời hạn' : 'Dời hạn'}</Button>
          </div>
        )}
      </div>
      {t.result_note && <p className="mt-2 text-sm text-slate-600">{t.result_note}</p>}
    </li>
  )
}

export function FinishDialog({ me, task, tz, onClose, onSaved }) {
  const [result, setResult] = useState('')
  const [note, setNote] = useState('')
  const [next, setNext] = useState('')
  const [guide, setGuide] = useState(false)
  const [made, setMade] = useState(null)
  const [heard, setHeard] = useState(null)
  const { busy, error, run } = useAction()
  const today = todayIn(tz)
  const readNote = () => run(async () => {
    const r = await api('/ai/sales/read-note', { method: 'POST', body: { text: note.trim() } })
    setHeard(r)
    if (r.sure) { setResult(r.result); setNext(r.next_at ? toLocalInput(r.next_at, tz) : '') }
  })
  const canNext = ['reached', 'other', 'no_answer'].includes(result)
  const save = () => run(async () => {
    const out = await api(`/care/tasks/${task.id}/done`, { method: 'POST', body: { result, note: note.trim() || null, next_at: canNext ? fromLocalInput(next, tz) : null } })
    if (out.next) setMade(out.next)
    else onSaved(out)
  })
  if (made) {
    return (
      <Modal title="Đã ghi kết quả" onClose={onSaved} footer={<Button variant="primary" onClick={onSaved}>Xong</Button>}>
        <p className="text-sm text-slate-700">Việc tiếp theo đã được tạo: <b>{made.title}</b>, hạn {fmtDateTime(made.due_at, tz)}{made.attempt > 1 && ` (gọi lần ${made.attempt})`}.</p>
      </Modal>
    )
  }
  return (
    <Modal wide={guide} title={task.title} onClose={onClose}
           footer={<><button type="button" className="mr-auto text-sm text-indigo-700 hover:underline" onClick={() => setGuide((v) => !v)}>{guide ? 'Ẩn kịch bản' : 'Xem kịch bản'}</button>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant={result === 'stop' ? 'danger' : 'primary'} disabled={busy || !result} onClick={save}>Lưu kết quả</Button></>}>
      <p className="text-sm text-slate-600">
        <a className="font-medium text-indigo-700 hover:underline" href={`#/crm/${task.customer_id}`}>{task.customer_name}</a>
        {' · '}<Phone id={task.customer_id} phone={task.customer_phone} />
        {task.interest && ` · quan tâm ${task.interest}`}
      </p>
      {guide && <GuidePanel me={me} compact />}
      <fieldset>
        <legend className="mb-1 text-sm font-medium text-slate-700">Kết quả</legend>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {RESULTS.map(([key, label]) => (
            <label key={key} className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm ${result === key ? 'border-indigo-600 bg-indigo-50' : 'border-slate-300'}`}>
              <input type="radio" name="result" value={key} checked={result === key} onChange={() => setResult(key)} />{label}
            </label>
          ))}
        </div>
      </fieldset>
      {result === 'stop' && (
        <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-900">Khách sẽ được đánh dấu không liên hệ: hủy mọi việc đang chờ, không gọi tiếp thị và không gửi tin nữa.</p>
      )}
      {result === 'no_answer' && !next && <p className="text-sm text-slate-600">Để trống giờ gọi lại thì hệ thống tự hẹn lần sau, đến khi đủ số lần gọi trong cấu hình.</p>}
      {result === 'booked' && <p className="text-sm text-slate-600">Nhớ tạo lịch ở <a className="text-indigo-700 underline" href="#/calendar">Lịch hẹn</a> để giữ chỗ cho khách.</p>}
      {canNext && (
        <Field label="Hẹn liên hệ lại lúc (nếu có)">
          <input type="datetime-local" className={inputClass} value={next} onChange={(e) => setNext(e.target.value)} />
          <span className="mt-1 flex gap-2">
            {[[1, 'Ngày mai'], [3, '3 ngày nữa'], [7, 'Tuần sau']].map(([d, l]) => (
              <button key={d} type="button" className="text-xs text-indigo-700 hover:underline" onClick={() => setNext(`${addDays(today, d)}T09:00`)}>{l}</button>
            ))}
          </span>
        </Field>
      )}
      <Field label={result === 'refused' ? 'Lý do khách từ chối' : 'Ghi chú'}>
        <textarea className={inputClass} rows={3} maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); setHeard(null) }}
                  placeholder={can(me, 'ai.sales') ? 'VD: chị bận họp, hẹn gọi lại 3h chiều mai' : ''} />
      </Field>
      {can(me, 'ai.sales') && note.trim().length > 2 && (
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          <button type="button" className="font-medium text-indigo-700 hover:underline" disabled={busy} onClick={readNote}>Tự điền kết quả từ ghi chú</button>
          {heard && <span className="text-slate-600">{heard.sure ? `Đã điền: ${heard.summary} Xem lại trước khi lưu.` : 'Chưa rõ kết quả từ ghi chú này, chọn giúp ở trên.'}</span>}
        </p>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}

function MoveDialog({ task, tz, all, onClose, onSaved }) {
  const [people] = useLoad(() => (all ? api('/crm/assignees') : Promise.resolve([])), [all])
  const [form, setForm] = useState({ user: task.assigned_user_id || '', due: toLocalInput(task.due_at, tz), reason: '' })
  const { busy, error, run } = useAction()
  const send = (body) => run(async () => { await api(`/care/tasks/${task.id}`, { method: 'PATCH', body }); onSaved() })
  const save = () => {
    const body = {}
    if (form.user !== (task.assigned_user_id || '') && form.user) body.assigned_user_id = form.user
    if (form.due !== toLocalInput(task.due_at, tz)) body.due_at = fromLocalInput(form.due, tz)
    if (Object.keys(body).length) send(body)
    else onClose()
  }
  return (
    <Modal title={task.title} onClose={onClose}
           footer={<><Button variant="danger" className="mr-auto" disabled={busy || !form.reason.trim()} onClick={() => send({ cancel_reason: form.reason.trim() })}>Hủy việc này</Button>
             <Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.due} onClick={save}>Lưu</Button></>}>
      {all && (
        <Field label="Người phụ trách">
          <select className={inputClass} value={form.user} onChange={(e) => setForm({ ...form, user: e.target.value })}>
            <option value="">Chưa giao cho ai</option>
            {(people || []).map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}</option>)}
          </select>
        </Field>
      )}
      <Field label="Hạn"><input type="datetime-local" className={inputClass} value={form.due} onChange={(e) => setForm({ ...form, due: e.target.value })} /></Field>
      <Field label="Lý do hủy" hint="Chỉ điền khi muốn hủy việc này."><input className={inputClass} maxLength={1000} value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** The customer's care tasks, on the customer page, with a form for a new one. */
export function CustomerTasks({ me, customer, tz, onChanged }) {
  const [data, error, reload] = useLoad(() => api('/care/tasks', { params: { customer_id: customer.id } }), [customer.id])
  const [adding, setAdding] = useState(false)
  const [finishing, setFinishing] = useState(null)
  const [moving, setMoving] = useState(null)
  const done = () => { setAdding(false); setFinishing(null); setMoving(null); reload(); onChanged?.() }
  return (
    <Card className="p-4">
      <div className="mb-2 flex items-center justify-between gap-3">
        <h2 className="text-sm font-semibold text-slate-900">Việc cần làm với khách</h2>
        {!customer.do_not_contact && <Button onClick={() => setAdding(true)}>Thêm việc</Button>}
      </div>
      <ErrorBanner error={error} />
      {data && !data.tasks.length && <p className="text-sm text-slate-500">Không có việc nào đang chờ.</p>}
      <ul className="space-y-2">
        {data?.tasks.map((t) => <Task key={t.id} t={t} tz={tz} all={can(me, 'care.assign')} showCustomer={false} onFinish={setFinishing} onMove={setMoving} />)}
      </ul>
      {adding && <NewTaskDialog me={me} customer={customer} tz={tz} onClose={() => setAdding(false)} onSaved={done} />}
      {finishing && <FinishDialog me={me} task={finishing} tz={tz} onClose={() => setFinishing(null)} onSaved={done} />}
      {moving && <MoveDialog task={moving} tz={tz} all={can(me, 'care.assign')} onClose={() => setMoving(null)} onSaved={done} />}
    </Card>
  )
}

function NewTaskDialog({ me, customer, tz, onClose, onSaved }) {
  const [people] = useLoad(() => (can(me, 'care.assign') ? api('/crm/assignees') : Promise.resolve([])), [])
  const nextHour = toLocalInput(Date.now() + 3600000, tz).replace(/:\d\d$/, ':00')
  const [form, setForm] = useState({ kind: 'call_back', title: `Gọi lại ${customer.full_name}`, due: nextHour, user: customer.assigned_user_id || '' })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = () => run(async () => {
    await api('/care/tasks', { method: 'POST', body: { customer_id: customer.id, kind: form.kind, title: form.title.trim(), due_at: fromLocalInput(form.due, tz), assigned_user_id: form.user || null } })
    onSaved()
  })
  return (
    <Modal title="Thêm việc chăm sóc" onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.title.trim() || !form.due} onClick={save}>Lưu</Button></>}>
      <Field label="Loại việc"><select className={inputClass} value={form.kind} onChange={set('kind')}>{Object.entries(TASK_KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
      <Field label="Nội dung"><input className={inputClass} maxLength={300} value={form.title} onChange={set('title')} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Hạn"><input type="datetime-local" className={inputClass} value={form.due} onChange={set('due')} /></Field>
        {can(me, 'care.assign') && (
          <Field label="Giao cho"><select className={inputClass} value={form.user} onChange={set('user')}><option value="">Người phụ trách khách, hoặc tôi</option>{(people || []).map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}</option>)}</select></Field>
        )}
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}
