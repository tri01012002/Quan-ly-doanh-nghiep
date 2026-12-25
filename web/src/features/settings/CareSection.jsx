import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { CUSTOMER_SOURCES, sourceLabel } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Button, ConfirmDialog, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { canEditSettings, Card, SectionHeader, StatusBadge, Td, Th, Toggle, toInt, useAction, useLoad } from './common.jsx'

const SWITCHES = [
  ['auto_assign', 'Tự chia khách mới', 'Khách mới từ mọi kênh được giao theo quy tắc chia khách bên dưới.'],
  ['auto_tasks', 'Tự tạo nhiệm vụ', 'Gọi khách mới, gọi lại đúng hẹn, nhắc xác nhận lịch, hỏi khách chưa trả lời báo giá, hỏi thăm sau dịch vụ.'],
  ['alerts', 'Báo khi quá hạn', 'Báo người phụ trách khi việc quá hạn, rồi báo quản lý nếu vẫn chưa làm.'],
  ['reassign', 'Chuyển người khi quá hạn', 'Khách mới để quá hạn lâu được giao cho người kế tiếp trong quy tắc.'],
]
const NUMBERS = [
  ['first_contact_minutes', 'Gọi khách mới trong vòng', 'phút'], ['escalate_after_minutes', 'Báo quản lý sau khi quá hạn', 'phút'],
  ['retry_hours', 'Không nghe máy thì gọi lại sau', 'giờ'], ['max_attempts', 'Số lần gọi tối đa', 'lần'],
  ['no_reply_days', 'Nhắc báo giá chưa trả lời sau', 'ngày'], ['after_visit_days', 'Hỏi thăm sau dịch vụ', 'ngày'],
  ['at_risk_days', 'Coi là có nguy cơ bỏ sót sau', 'ngày'],
]

/** Automatic care: who gets new customers, what tasks the system makes, when it warns, how leads are scored (contract 4.3, 5.1). */
export default function CareSection({ me, branch, branches }) {
  const canEdit = canEditSettings(me)
  const [data, error, reload] = useLoad(() => api('/care/settings'), [])
  const [form, setForm] = useState(null)
  const [saved, setSaved] = useState(false)
  const { busy, error: saveError, setError, run } = useAction()
  useEffect(() => { if (data) setForm(data) }, [data])
  const patch = (body) => run(async () => { await api('/care/settings', { method: 'PATCH', body }); await reload(); setSaved(true); setTimeout(() => setSaved(false), 2500) })
  const numbersChanged = form && NUMBERS.some(([k]) => Number(form[k]) !== data[k])
  return (
    <>
      <SectionHeader title="Chăm sóc tự động" description="Mỗi mục chỉ chạy khi chủ spa bật. Khách đã có trước lúc bật không bị tạo việc hàng loạt." />
      <ErrorBanner error={error || saveError} onClose={saveError ? () => setError(null) : undefined} />
      {form && (
        <>
          <Card className="divide-y divide-slate-100">
            {SWITCHES.map(([key, label, hint]) => (
              <div key={key} className="flex items-center justify-between gap-4 p-4">
                <div><div className="text-sm font-medium text-slate-900">{label}</div><div className="text-sm text-slate-500">{hint}</div></div>
                <Toggle checked={data[key]} label="" disabled={!canEdit || busy} onChange={(v) => patch({ [key]: v })} />
              </div>
            ))}
          </Card>
          <Card className="mt-4 p-4">
            <h2 className="mb-3 text-sm font-semibold text-slate-900">Thời hạn</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {NUMBERS.map(([key, label, unit]) => (
                <Field key={key} label={label}>
                  <span className="flex items-center gap-2"><input type="number" min={1} className={inputClass} disabled={!canEdit} value={form[key] ?? ''} onChange={(e) => setForm({ ...form, [key]: e.target.value })} /><span className="text-slate-500">{unit}</span></span>
                </Field>
              ))}
            </div>
            {canEdit && <div className="mt-3 flex items-center gap-3"><Button variant="primary" disabled={busy || !numbersChanged || NUMBERS.some(([k]) => !toInt(form[k]))} onClick={() => patch(Object.fromEntries(NUMBERS.map(([k]) => [k, toInt(form[k])])))}>Lưu thời hạn</Button>{saved && <span className="text-sm text-emerald-700">Đã lưu</span>}</div>}
          </Card>
          <Rules canEdit={canEdit} branches={branches} autoAssign={data.auto_assign} />
          <Scoring canEdit={canEdit} scoring={data.scoring} tz={branch.timezone} onSaved={reload} />
        </>
      )}
    </>
  )
}

const METHOD = { round_robin: 'Lần lượt từng người', least_loaded: 'Người đang ít khách nhất' }

function Rules({ canEdit, branches, autoAssign }) {
  const [data, error, reload] = useLoad(() => api('/care/rules'), [])
  const [editing, setEditing] = useState(null)
  const [removing, setRemoving] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  const names = Object.fromEntries(branches.map((b) => [b.id, b.name]))
  const applies = (r) => [r.branch_id && names[r.branch_id], r.source && `nguồn ${sourceLabel(r.source)}`, r.interest_words && `nhu cầu có “${r.interest_words}”`].filter(Boolean).join(', ') || 'mọi khách mới'
  return (
    <>
      <div className="mb-2 mt-8 flex items-end justify-between gap-3">
        <div><h2 className="font-semibold text-slate-900">Quy tắc chia khách</h2>
          <p className="text-sm text-slate-500">Xét từ trên xuống, dùng quy tắc đầu tiên khớp với khách.{!autoAssign && ' Chỉ có tác dụng khi bật Tự chia khách mới.'}</p></div>
        {canEdit && <Button className="shrink-0 whitespace-nowrap" onClick={() => setEditing({})}>Thêm quy tắc</Button>}
      </div>
      <ErrorBanner error={error || actionError} onClose={actionError ? () => setError(null) : undefined} />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50"><tr><Th>Thứ tự</Th><Th>Quy tắc</Th><Th>Giao cho</Th><Th>Trạng thái</Th><Th /></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data && !data.rules.length && <tr><Td colSpan={5} className="text-center text-slate-500">Chưa có quy tắc nào: khách mới chưa được giao cho ai.</Td></tr>}
            {data?.rules.map((r) => (
              <tr key={r.id}>
                <Td className="tabular-nums">{r.priority}</Td>
                <Td><div className="font-medium">{r.name}</div><div className="text-xs text-slate-500">Áp dụng cho {applies(r)}</div></Td>
                <Td>{r.users.map((u) => u.full_name).join(', ') || <span className="text-rose-700">Không còn ai nhận được khách</span>}<div className="text-xs text-slate-500">{METHOD[r.method]}{r.missing_users > 0 && ` · ${r.missing_users} người đã nghỉ hoặc đổi vai trò`}</div></Td>
                <Td><StatusBadge active={r.is_active} /></Td>
                <Td className="whitespace-nowrap text-right">{canEdit && <><Button onClick={() => setEditing(r)}>Sửa</Button><Button variant="ghost" className="ml-1" onClick={() => setRemoving(r)}>Xóa</Button></>}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {editing && <RuleDialog rule={editing} people={data?.people || []} branches={branches} next={Math.max(0, ...(data?.rules || []).map((r) => r.priority)) + 1} onClose={() => setEditing(null)} onSaved={async () => { setEditing(null); await reload() }} />}
      {removing && <ConfirmDialog title={`Xóa quy tắc ${removing.name}`} confirmLabel="Xóa" variant="danger" busy={busy} onCancel={() => setRemoving(null)}
                                  onConfirm={() => run(async () => { await api(`/care/rules/${removing.id}`, { method: 'DELETE' }); setRemoving(null); await reload() })}>
        Khách đã giao theo quy tắc này vẫn giữ người phụ trách.</ConfirmDialog>}
    </>
  )
}

function RuleDialog({ rule, people, branches, next, onClose, onSaved }) {
  const [form, setForm] = useState({
    name: rule.name || '', priority: rule.priority || next, branch_id: rule.branch_id || '', source: rule.source || '', interest_words: rule.interest_words || '',
    method: rule.method || 'round_robin', user_ids: (rule.user_ids || []).filter((id) => people.some((p) => p.user_id === id)), is_active: rule.is_active ?? true,
  })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = () => run(async () => {
    await api(rule.id ? `/care/rules/${rule.id}` : '/care/rules', { method: rule.id ? 'PATCH' : 'POST', body: {
      ...form, name: form.name.trim(), priority: Number(form.priority) || 1, branch_id: form.branch_id || null, source: form.source || null, interest_words: form.interest_words.trim() || null } })
    await onSaved()
  })
  return (
    <Modal title={rule.id ? 'Sửa quy tắc' : 'Thêm quy tắc'} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.name.trim() || !form.user_ids.length} onClick={save}>Lưu</Button></>}>
      <div className="grid grid-cols-[1fr_6rem] gap-3">
        <Field label="Tên quy tắc"><input className={inputClass} value={form.name} maxLength={200} onChange={set('name')} placeholder="VD: Khách niềng răng" /></Field>
        <Field label="Thứ tự"><input type="number" min={1} className={inputClass} value={form.priority} onChange={set('priority')} /></Field>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Chi nhánh"><select className={inputClass} value={form.branch_id} onChange={set('branch_id')}><option value="">Mọi chi nhánh</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></Field>
        <Field label="Nguồn khách"><select className={inputClass} value={form.source} onChange={set('source')}><option value="">Mọi nguồn</option>{CUSTOMER_SOURCES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
      </div>
      <Field label="Nhu cầu của khách có một trong các từ" hint="Cách nhau bằng dấu phẩy, không phân biệt dấu. Để trống nếu áp dụng cho mọi nhu cầu.">
        <input className={inputClass} value={form.interest_words} maxLength={500} onChange={set('interest_words')} placeholder="niềng, implant, răng" /></Field>
      <fieldset>
        <legend className="mb-1 text-sm font-medium text-slate-700">Giao cho</legend>
        <div className="grid max-h-48 grid-cols-1 gap-1 overflow-y-auto rounded-lg border border-slate-300 p-2 sm:grid-cols-2">
          {!people.length && <span className="text-sm text-slate-500">Chưa có tài khoản telesale, lễ tân, marketing hay quản lý.</span>}
          {people.map((p) => (
            <label key={p.user_id} className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.user_ids.includes(p.user_id)} onChange={(e) => setForm((f) => ({ ...f, user_ids: e.target.checked ? [...f.user_ids, p.user_id] : f.user_ids.filter((x) => x !== p.user_id) }))} />{p.full_name}
            </label>
          ))}
        </div>
      </fieldset>
      <Field label="Cách chia"><select className={inputClass} value={form.method} onChange={set('method')}>{Object.entries(METHOD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
      {rule.id && <Toggle checked={form.is_active} label="Đang dùng" onChange={(v) => setForm((f) => ({ ...f, is_active: v }))} />}
      <ErrorBanner error={error} />
    </Modal>
  )
}

function Scoring({ canEdit, scoring, tz, onSaved }) {
  const start = () => ({ points: Object.fromEntries(scoring.signals.map((s) => [s.key, s.points])), levels: { ...scoring.levels } })
  const [form, setForm] = useState(start)
  const { busy, error, run } = useAction()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => setForm(start()), [scoring])
  const changed = JSON.stringify(form) !== JSON.stringify(start())
  const number = (value, onChange, label) => <input type="number" className={`${inputClass} !w-24 text-right`} disabled={!canEdit} value={value} aria-label={label} onChange={(e) => onChange(e.target.value === '' ? '' : Number(e.target.value))} />
  const valid = [...Object.values(form.points), ...Object.values(form.levels)].every((v) => v !== '')
  const save = () => run(async () => { await api('/care/settings', { method: 'PATCH', body: { scoring: form } }); await onSaved() })
  return (
    <>
      <div className="mb-2 mt-8"><h2 className="font-semibold text-slate-900">Chấm điểm khách tiềm năng</h2>
        <p className="text-sm text-slate-500">Cộng điểm các dấu hiệu dưới đây, đủ mức thì khách là Nóng hoặc Ấm.{' '}
          {scoring.approved_at ? `${scoring.approved_by} duyệt lúc ${fmtDateTime(scoring.approved_at, tz)}.` : 'Đang dùng thang điểm mặc định, chủ spa chưa duyệt.'}</p></div>
      <Card className="p-4">
        <ul className="grid gap-x-8 gap-y-2 md:grid-cols-2">
          {scoring.signals.map((s) => (
            <li key={s.key} className="flex items-center justify-between gap-3 text-sm"><span>{s.label}</span>{number(form.points[s.key], (v) => setForm((f) => ({ ...f, points: { ...f.points, [s.key]: v } })), s.label)}</li>
          ))}
        </ul>
        <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-slate-100 pt-4 text-sm">
          <label className="flex items-center gap-2">Nóng từ {number(form.levels.hot, (v) => setForm((f) => ({ ...f, levels: { ...f.levels, hot: v } })), 'Điểm khách nóng')} điểm</label>
          <label className="flex items-center gap-2">Ấm từ {number(form.levels.warm, (v) => setForm((f) => ({ ...f, levels: { ...f.levels, warm: v } })), 'Điểm khách ấm')} điểm</label>
          {canEdit && <Button variant="primary" className="ml-auto" disabled={busy || !valid || (!changed && Boolean(scoring.approved_at))} onClick={save}>{changed ? 'Lưu và duyệt' : 'Duyệt thang điểm này'}</Button>}
        </div>
        <ErrorBanner error={error} />
      </Card>
    </>
  )
}
