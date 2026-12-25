import { useState } from 'react'

import { api } from '../../lib/api.js'
import { DEPARTMENTS } from '../../lib/labels.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { MoneyInput } from '../cashier/common.jsx'
import { metricText, pctText } from './common.jsx'

const STATUS = {
  pending: ['Chờ duyệt', 'bg-amber-50 text-amber-800'], approved: ['Đã duyệt', 'bg-emerald-50 text-emerald-700'],
  rejected: ['Từ chối', 'bg-rose-50 text-rose-700'],
}

/** Monthly targets: proposed by a manager, valid once the owner approves, compared with the result so far. */
export default function KpiView({ branches, today }) {
  const [month, setMonth] = useState(today.slice(0, 7))
  const [data, error, reload] = useLoad(() => api(`/kpi/${month}`), [month])
  const [adding, setAdding] = useState(false)
  const [rejecting, setRejecting] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  const act = (path, body) => run(async () => { await api(path, { method: body ? 'POST' : 'DELETE', body }); setRejecting(null); await reload() })
  const elapsed = data && !data.month_over && month === today.slice(0, 7)
    ? Math.round((100 * Number(today.slice(8))) / new Date(Number(month.slice(0, 4)), Number(month.slice(5)), 0).getDate()) : null
  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <input type="month" className={`${inputClass} !w-auto`} value={month} aria-label="Tháng" onChange={(e) => e.target.value && setMonth(e.target.value)} />
        {elapsed != null && <span className="text-sm text-slate-600">Đã qua {elapsed}% tháng.</span>}
        {data?.can_propose && <Button variant="primary" className="ml-auto" onClick={() => setAdding(true)}>{data.can_decide ? 'Đặt chỉ tiêu' : 'Đề xuất chỉ tiêu'}</Button>}
      </div>
      <ErrorBanner error={error || (!rejecting && actionError)} onClose={actionError ? () => setError(null) : undefined} />
      {data && (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><Th>Chỉ tiêu</Th><Th className="text-right">Mục tiêu</Th><Th className="text-right">Đạt được</Th><Th>Tiến độ</Th><Th>Trạng thái</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {!data.targets.length && <tr><Td colSpan={6} className="text-center text-slate-500">Tháng này chưa đặt chỉ tiêu nào.</Td></tr>}
              {data.targets.map((t) => (
                <tr key={t.id} className={t.in_force || t.status === 'pending' ? '' : 'text-slate-400'}>
                  <Td><div className="font-medium">{t.label}</div><div className="text-xs text-slate-500">{t.scope}{t.note && ` · ${t.note}`}</div></Td>
                  <Td className="whitespace-nowrap text-right tabular-nums">{metricText(t.unit, t.target_value)}</Td>
                  <Td className="whitespace-nowrap text-right tabular-nums">{t.in_force ? metricText(t.unit, t.actual) : '–'}</Td>
                  <Td>{t.achieved_pct != null && (
                    <div className="w-32">
                      <div className="text-xs tabular-nums text-slate-600">{pctText(t.achieved_pct)}</div>
                      <div className="mt-1 h-1.5 rounded-full bg-indigo-100"><div className="h-1.5 rounded-full bg-indigo-600" style={{ width: `${Math.min(t.achieved_pct, 100)}%` }} /></div>
                    </div>
                  )}</Td>
                  <Td>
                    <Badge className={t.status === 'approved' && !t.in_force ? 'bg-slate-100 text-slate-600' : STATUS[t.status][1]}>{t.status === 'approved' && !t.in_force ? 'Đã thay' : STATUS[t.status][0]}</Badge>
                    <div className="text-xs text-slate-500">{t.decided_by ? `${t.decided_by} quyết định` : `${t.created_by} đề xuất`}{t.decision_note && `: ${t.decision_note}`}</div>
                  </Td>
                  <Td className="whitespace-nowrap text-right">
                    {t.status === 'pending' && data.can_decide && <>
                      <Button variant="primary" className="!px-2 !py-0.5 text-xs" disabled={busy} onClick={() => act(`/kpi/${t.id}/approve`, { note: null })}>Duyệt</Button>
                      <Button className="ml-1 !px-2 !py-0.5 text-xs" onClick={() => setRejecting({ id: t.id, note: '' })}>Từ chối</Button></>}
                    {t.status === 'pending' && t.own && !data.can_decide && <Button className="!px-2 !py-0.5 text-xs" disabled={busy} onClick={() => act(`/kpi/${t.id}`)}>Rút lại</Button>}
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      <p className="text-xs text-slate-500">Chỉ tiêu chỉ có hiệu lực khi chủ spa duyệt. Đặt lại chỉ tiêu đã duyệt sẽ tạo bản mới, bản cũ vẫn được giữ.</p>
      {adding && <TargetDialog month={month} branches={branches} onClose={() => setAdding(false)} onSaved={async () => { setAdding(false); await reload() }} />}
      {rejecting && (
        <Modal title="Từ chối chỉ tiêu" onClose={() => setRejecting(null)}
               footer={<><Button variant="ghost" onClick={() => setRejecting(null)}>Thôi</Button>
                 <Button variant="danger" disabled={busy || !rejecting.note.trim()} onClick={() => act(`/kpi/${rejecting.id}/reject`, { note: rejecting.note.trim() })}>Từ chối</Button></>}>
          <Field label="Lý do"><input className={inputClass} maxLength={500} value={rejecting.note} onChange={(e) => setRejecting({ ...rejecting, note: e.target.value })} /></Field>
          <ErrorBanner error={actionError} />
        </Modal>
      )}
    </>
  )
}

function TargetDialog({ month, branches, onClose, onSaved }) {
  const [definitions] = useLoad(() => api('/dashboard/definitions'), [])
  const metrics = (definitions?.metrics || []).filter((m) => m.can_target)
  const [form, setForm] = useState({ metric: 'revenue', branch_id: '', department: '', employee_id: '', target_value: 0, note: '' })
  const [people] = useLoad(() => api('/employees', { params: { branch_id: form.branch_id } }), [form.branch_id])
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const metric = metrics.find((m) => m.key === form.metric)
  const wholeBranch = form.metric === 'collected' // money in belongs to the customer, not to one person
  const save = () => run(async () => {
    await api('/kpi', { method: 'POST', body: {
      month, metric: form.metric, target_value: Number(form.target_value) || 0, branch_id: form.branch_id || null,
      department: (!wholeBranch && !form.employee_id && form.department) || null, employee_id: (!wholeBranch && form.employee_id) || null, note: form.note.trim() || null,
    } })
    await onSaved()
  })
  return (
    <Modal title={`Chỉ tiêu tháng ${month.split('-').reverse().join('/')}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !Number(form.target_value)} onClick={save}>Lưu</Button></>}>
      <Field label="Chỉ số" hint={metric?.formula}>
        <select className={inputClass} value={form.metric} onChange={(e) => setForm((f) => ({ ...f, metric: e.target.value, target_value: 0 }))}>
          {metrics.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}
        </select>
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Cơ sở"><select className={inputClass} value={form.branch_id} onChange={(e) => setForm((f) => ({ ...f, branch_id: e.target.value, employee_id: '' }))}>
          <option value="">Toàn hệ thống</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></Field>
        {!wholeBranch && <Field label="Phòng ban"><select className={inputClass} value={form.department} disabled={Boolean(form.employee_id)} onChange={set('department')}>
          <option value="">Tất cả</option>{Object.entries(DEPARTMENTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>}
        {!wholeBranch && <Field label="Nhân viên"><select className={inputClass} value={form.employee_id} onChange={set('employee_id')}>
          <option value="">Tất cả</option>{(people || []).map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}</select></Field>}
        <Field label={metric?.unit === 'pct' ? 'Mục tiêu (%)' : 'Mục tiêu'}>
          {metric?.unit === 'vnd' ? <MoneyInput value={form.target_value} onChange={(v) => setForm((f) => ({ ...f, target_value: v }))} />
            : <input className={inputClass} type="number" min={1} max={metric?.unit === 'pct' ? 100 : undefined} value={form.target_value || ''} onChange={set('target_value')} />}
        </Field>
      </div>
      <Field label="Ghi chú (không bắt buộc)"><input className={inputClass} value={form.note} maxLength={500} onChange={set('note')} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}
