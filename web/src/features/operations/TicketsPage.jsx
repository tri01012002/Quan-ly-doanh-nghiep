import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'

export const canSeeTickets = (me) => can(me, 'tickets.manage')
const KINDS = [['acceptance', 'Nghiệm thu'], ['bug', 'Lỗi'], ['change', 'Yêu cầu thay đổi'], ['handover', 'Bàn giao'], ['incident', 'Sự cố']]
const SEVERITY = { blocker: ['Nghiêm trọng', 'bg-rose-100 text-rose-800'], major: ['Lớn', 'bg-amber-100 text-amber-800'], minor: ['Nhỏ', 'bg-slate-100 text-slate-600'] }
const GOOD = ['passed', 'closed', 'verified', 'done', 'approved']
const BAD = ['failed', 'rejected', 'open']
const DETAILS = {
  steps: 'Các bước gây lỗi', expected: 'Kết quả mong đợi', found_in: 'Thấy ở bản', fixed_in: 'Sửa ở bản', reason: 'Lý do', impact: 'Phần bị ảnh hưởng',
  schedule: 'Ảnh hưởng tiến độ', cost_vnd: 'Chi phí (đồng)', version: 'Phiên bản', category: 'Loại (mã nguồn, tên miền, tài khoản…)', location: 'Nơi lưu / địa chỉ',
  holder: 'Người đang giữ', expires: 'Ngày hết hạn', data_affected: 'Dữ liệu bị ảnh hưởng', action: 'Cách xử lý', cause: 'Nguyên nhân', criteria: 'Tiêu chí kiểm tra', evidence: 'Bằng chứng / link',
}
const LONG = ['steps', 'expected', 'reason', 'impact', 'action', 'cause', 'criteria', 'evidence', 'data_affected']
const dmy = (d) => (d ? d.split('-').reverse().join('/') : '')
const tone = (s) => (GOOD.includes(s) ? 'bg-emerald-50 text-emerald-700' : BAD.includes(s) ? 'bg-rose-50 text-rose-700' : 'bg-amber-50 text-amber-800')

export default function TicketsPage({ branch, view, ticketId }) {
  const kind = KINDS.some(([k]) => k === view) ? view : 'acceptance'
  const [data, error, reload] = useLoad(() => api('/tickets', { params: { kind } }), [kind])
  const [creating, setCreating] = useState(false)
  const label = Object.fromEntries(KINDS)[kind]
  const open = (id) => { window.location.hash = `#/tickets/${id}?view=${kind}` }
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">Nghiệm thu & bàn giao</h1>
          <Button variant="primary" onClick={() => setCreating(true)}>+ {label}</Button>
        </div>
        <nav className="flex flex-wrap gap-1 border-b border-slate-200 text-sm" aria-label="Loại">
          {KINDS.map(([k, text]) => (
            <a key={k} href={`#/tickets?view=${k}`} aria-current={k === kind ? 'page' : undefined}
               className={`-mb-px border-b-2 px-3 py-2 ${k === kind ? 'border-indigo-600 font-medium text-indigo-700' : 'border-transparent text-slate-600 hover:text-slate-900'}`}>
              {text}{data?.kinds[k].open > 0 && <span className="ml-1 text-xs text-slate-500">{data.kinds[k].open}</span>}</a>
          ))}
        </nav>
        <ErrorBanner error={error} />
        {data && (
          <Card className="overflow-x-auto">
            {data.items.length === 0 ? <p className="p-6 text-center text-sm text-slate-500">Chưa có mục nào.</p> : (
              <table className="w-full text-sm">
                <thead className="bg-slate-50"><tr><Th>Mã</Th><Th>Nội dung</Th><Th>Phụ trách</Th><Th>Hạn</Th><Th>Trạng thái</Th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {data.items.map((t) => (
                    <tr key={t.id} className="cursor-pointer hover:bg-slate-50" onClick={() => open(t.id)}>
                      <Td className="whitespace-nowrap"><a className="font-mono text-xs text-indigo-700 hover:underline" href={`#/tickets/${t.id}?view=${kind}`}>{t.code}</a></Td>
                      <Td><div className="font-medium text-slate-900">{t.title}</div>
                        <div className="text-xs text-slate-500">{[t.module, t.clause && `Điều ${t.clause}`].filter(Boolean).join(' · ')}
                          {t.severity && <Badge className={`ml-1 ${SEVERITY[t.severity][1]}`}>{SEVERITY[t.severity][0]}</Badge>}
                          {t.reopened > 0 && <span className="ml-1 text-rose-700">Mở lại {t.reopened} lần</span>}</div></Td>
                      <Td>{t.owner_name || '—'}</Td>
                      <Td className={`whitespace-nowrap ${t.late ? 'font-medium text-rose-700' : ''}`}>{dmy(t.deadline) || '—'}</Td>
                      <Td className="whitespace-nowrap"><Badge className={tone(t.status)}>{t.status_label}</Badge></Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        )}
      </div>
      {creating && <TicketForm kind={kind} label={label} meta={data} onClose={() => setCreating(false)} onSaved={(t) => { setCreating(false); reload(); open(t.id) }} />}
      {ticketId && data && <TicketDialog key={ticketId} id={ticketId} tz={branch.timezone} meta={data}
                                         onClose={() => { window.location.hash = `#/tickets?view=${kind}` }} onChanged={reload} />}
    </div>
  )
}

function Fields({ kind, meta, form, setForm }) {
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const setDetail = (k) => (e) => setForm({ ...form, details: { ...form.details, [k]: e.target.value } })
  return (
    <>
      <Field label="Nội dung"><input className={inputClass} value={form.title} onChange={set('title')} maxLength={300} /></Field>
      <Field label="Mô tả"><textarea className={inputClass} rows={2} value={form.description || ''} onChange={set('description')} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Phân hệ"><input className={inputClass} value={form.module || ''} onChange={set('module')} maxLength={100} /></Field>
        <Field label="Điều khoản"><input className={inputClass} value={form.clause || ''} onChange={set('clause')} maxLength={32} /></Field>
        {['bug', 'incident'].includes(kind) && (
          <Field label="Mức độ"><select className={inputClass} value={form.severity || ''} onChange={set('severity')}>
            <option value="">Chọn mức độ</option>{Object.entries(SEVERITY).map(([k, [t]]) => <option key={k} value={k}>{t}</option>)}</select></Field>
        )}
        <Field label="Người phụ trách"><select className={inputClass} value={form.owner_user_id || ''} onChange={set('owner_user_id')}>
          <option value="">Chưa giao</option>{meta.people.map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}</option>)}</select></Field>
        <Field label="Hạn"><input type="date" className={inputClass} value={form.deadline || ''} onChange={set('deadline')} /></Field>
      </div>
      {meta.kinds[kind].details.map((k) => (
        <Field key={k} label={DETAILS[k]}>
          {LONG.includes(k) ? <textarea className={inputClass} rows={2} value={form.details[k] ?? ''} onChange={setDetail(k)} />
            : <input className={inputClass} type={k === 'cost_vnd' ? 'number' : k === 'expires' ? 'date' : 'text'} min={0} value={form.details[k] ?? ''} onChange={setDetail(k)} />}
        </Field>
      ))}
    </>
  )
}

const bodyOf = (f) => ({ title: f.title, description: f.description || '', module: f.module || null, clause: f.clause || null, severity: f.severity || null,
  owner_user_id: f.owner_user_id || null, deadline: f.deadline || null, details: f.details })

function TicketForm({ kind, label, meta, onClose, onSaved }) {
  const [form, setForm] = useState({ title: '', details: {} })
  const { busy, error, run } = useAction()
  return (
    <Modal wide title={`Thêm: ${label}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !form.title.trim()} onClick={() => run(async () => onSaved(await api('/tickets', { method: 'POST', body: { kind, ...bodyOf(form) } })))}>Lưu</Button></>}>
      <Fields kind={kind} meta={meta} form={form} setForm={setForm} />
      <ErrorBanner error={error} />
    </Modal>
  )
}

function TicketDialog({ id, tz, meta, onClose, onChanged }) {
  const [t, error, reload] = useLoad(() => api(`/tickets/${id}`), [id])
  const [form, setForm] = useState(null)
  const [note, setNote] = useState('')
  const { busy, error: actError, run } = useAction()
  const done = async () => { setForm(null); setNote(''); await reload(); onChanged() }
  const move = (status) => run(async () => { await api(`/tickets/${id}/move`, { method: 'POST', body: { status, note: note.trim() || null } }); await done() })
  const save = () => run(async () => { await api(`/tickets/${id}`, { method: 'PATCH', body: bodyOf(form) }); await done() })
  if (error) return <Modal title="Không mở được" onClose={onClose}><ErrorBanner error={error} /></Modal>
  if (!t) return null
  return (
    <Modal wide title={`${t.code} · ${t.title}`} onClose={onClose}
           footer={form ? <><Button variant="ghost" onClick={() => setForm(null)}>Thôi</Button><Button variant="primary" disabled={busy} onClick={save}>Lưu</Button></>
             : <Button onClick={() => setForm({ ...t, details: { ...t.details } })}>Sửa nội dung</Button>}>
      {form ? <Fields kind={t.kind} meta={meta} form={form} setForm={setForm} /> : (
        <>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge className={tone(t.status)}>{t.status_label}</Badge>
            {t.severity && <Badge className={SEVERITY[t.severity][1]}>{SEVERITY[t.severity][0]}</Badge>}
            <span className="text-slate-600">{t.owner_name ? `Phụ trách: ${t.owner_name}` : 'Chưa giao ai'}{t.deadline && ` · hạn ${dmy(t.deadline)}`}</span>
            {t.approved_by && <span className="text-slate-600">· Duyệt: {t.approved_by}, {fmtDateTime(t.approved_at, tz)}</span>}
          </div>
          {t.description && <p className="whitespace-pre-wrap text-sm text-slate-800">{t.description}</p>}
          {Object.keys(t.details).length > 0 && (
            <dl className="divide-y divide-slate-100 text-sm">
              {Object.entries(t.details).map(([k, v]) => <div key={k} className="grid grid-cols-[11rem_1fr] gap-3 py-1.5"><dt className="text-slate-500">{DETAILS[k]}</dt>
                <dd className="whitespace-pre-wrap break-words">{k === 'cost_vnd' ? vnd(v) : v}</dd></div>)}
            </dl>
          )}
          {t.next.length > 0 && (
            <div className="space-y-2 rounded-lg bg-slate-50 p-3">
              <Field label="Ghi chú cho bước tiếp theo" hint={t.next.some((n) => n.note_required) ? 'Bắt buộc với các bước có dấu *' : undefined}>
                <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} /></Field>
              <div className="flex flex-wrap gap-2">
                {t.next.map((n) => <Button key={n.status} variant={GOOD.includes(n.status) ? 'primary' : 'secondary'} disabled={busy || (n.note_required && !note.trim())} onClick={() => move(n.status)}>
                  Chuyển sang: {n.label}{n.note_required && ' *'}</Button>)}
              </div>
            </div>
          )}
          <ol className="space-y-1.5 text-sm">
            {t.events.map((e, i) => (
              <li key={i}><span className="text-xs text-slate-500">{fmtDateTime(e.at, tz)} · {e.by || 'Hệ thống'}</span>
                <div>{e.to ? (e.from ? `${e.from} → ${e.to}` : `Tạo mới (${e.to})`) : ''}{e.note && <span className="text-slate-700">{e.to ? ': ' : ''}{e.note}</span>}</div></li>
            ))}
          </ol>
        </>
      )}
      <ErrorBanner error={actError} />
    </Modal>
  )
}
