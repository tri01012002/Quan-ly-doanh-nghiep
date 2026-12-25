import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { addDays, fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, Empty, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { dmy, MoneyInput } from '../cashier/common.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { CONTENT_BADGE, go, KINDS, num, PersonSelect, PlatformPicker, PLATFORMS, platformText, TextBlock } from './common.jsx'

const selectClass = 'min-w-0 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm'

export function ContentTable({ rows, empty }) {
  return (
    <Card className="overflow-x-auto">
      <table className="w-full min-w-[44rem] text-sm">
        <thead className="bg-slate-50"><tr><Th>Nội dung</Th><Th>Trạng thái</Th><Th>Phụ trách</Th><Th>Hạn / ngày đăng</Th><Th className="text-right">Tiếp cận</Th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {!rows.length && <tr><Td colSpan={5} className="text-center text-slate-500">{empty}</Td></tr>}
          {rows.map((c) => (
            <tr key={c.id}>
              <Td><a className="font-medium text-indigo-700 hover:underline" href={`#/marketing/${c.id}?view=contents`}>{c.title}</a>
                <div className="text-xs text-slate-500">{[c.code, KINDS[c.kind], platformText(c.platforms), c.campaign_name].filter(Boolean).join(' · ')}</div></Td>
              <Td className="whitespace-nowrap"><Badge className={CONTENT_BADGE[c.status]}>{c.status_label}</Badge>{c.late && <div className="text-xs font-medium text-rose-700">Trễ hạn</div>}</Td>
              <Td>{c.owner_name || '–'}</Td>
              <Td className="whitespace-nowrap">{c.published_at ? dmy(c.published_at.slice(0, 10)) : [c.due_on && `hạn ${dmy(c.due_on)}`, c.publish_on && `đăng ${dmy(c.publish_on)}`].filter(Boolean).join(', ') || '–'}</Td>
              <Td className="text-right tabular-nums">{c.published_at ? num(c.totals.reach) : '–'}</Td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

/** The content store with its seven states (contract 10.3, 10.4). */
export default function Contents({ options, branches, branch, params }) {
  const [filter, setFilter] = useState({ state: params.state || '', kind: '', platform: '', campaign_id: '', reusable: false })
  const [typed, setTyped] = useState('')
  const [q, setQ] = useState('')
  useEffect(() => { const timer = setTimeout(() => setQ(typed.trim()), 300); return () => clearTimeout(timer) }, [typed])
  const [data, error] = useLoad(() => api('/marketing/contents', { params: { ...filter, reusable: filter.reusable || undefined, q: q || undefined } }), [JSON.stringify(filter), q])
  const [campaigns] = useLoad(() => api('/marketing/campaigns'), [])
  const [counts, setCounts] = useState({})
  useEffect(() => { if (data) setCounts(data.counts) }, [data])
  const [creating, setCreating] = useState(false)
  const set = (key, value) => setFilter((f) => ({ ...f, [key]: value }))
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {[['', 'Tất cả'], ...Object.entries(options.content_statuses)].map(([key, label]) => (
          <button key={key} type="button" aria-pressed={filter.state === key} onClick={() => set('state', key)}
                  className={`rounded-full border px-3 py-1 text-sm ${filter.state === key ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'}`}>
            {label}{key && counts[key] ? ` ${counts[key]}` : ''}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <input className={`${selectClass} w-56`} value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Tìm theo mã, tiêu đề, nội dung" aria-label="Tìm nội dung" />
        <select className={selectClass} value={filter.kind} onChange={(e) => set('kind', e.target.value)} aria-label="Loại"><option value="">Mọi loại</option>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={selectClass} value={filter.platform} onChange={(e) => set('platform', e.target.value)} aria-label="Kênh"><option value="">Mọi kênh</option>{Object.entries(PLATFORMS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={`${selectClass} max-w-[14rem]`} value={filter.campaign_id} onChange={(e) => set('campaign_id', e.target.value)} aria-label="Chiến dịch"><option value="">Mọi chiến dịch</option>{campaigns?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={filter.reusable} onChange={(e) => set('reusable', e.target.checked)} />Dùng lại được</label>
        {options.can.manage && <Button variant="primary" className="ml-auto" onClick={() => setCreating(true)}>Thêm nội dung</Button>}
      </div>
      <ErrorBanner error={error} />
      {data ? <ContentTable rows={data.items} empty="Không có nội dung nào khớp." /> : !error && <p className="text-sm text-slate-500">Đang tải…</p>}
      {creating && <ContentDialog options={options} branches={branches} branch={branch} campaigns={campaigns} onClose={() => setCreating(false)} onSaved={(c) => go(`#/marketing/${c.id}?view=contents`)} />}
    </div>
  )
}

const LONG = [['idea', 'Ý tưởng', 2, 10000], ['script', 'Kịch bản', 5, 50000], ['body', 'Nội dung đăng', 6, 50000], ['visual_brief', 'Yêu cầu hình ảnh', 2, 10000], ['files', 'Đường dẫn tệp', 2, 5000]]
const SHORT = [['file_format', 'Định dạng tệp', 'VD: MP4 1080×1920, 30 giây', 200], ['ai_tools', 'Công cụ AI đã dùng', 'Để trống nếu không dùng', 300],
  ['licence_note', 'Bản quyền hình, nhạc, giọng đọc', 'VD: tự quay; nhạc mua ở…', 500]]
const FLAGS = ['is_medical', 'shows_patient', 'reusable']

export function ContentDialog({ content, initial, options, branches, branch, campaigns: given, onClose, onSaved }) {
  const [loaded] = useLoad(() => (given ? Promise.resolve(given) : api('/marketing/campaigns')), [])
  const [form, setForm] = useState(() => {
    const from = content || initial || {}
    return {
      title: from.title || '', kind: from.kind || 'article', campaign_id: from.campaign_id || '', branch_id: content || initial ? from.branch_id || '' : branch.id,
      platforms: from.platforms || [], owner_user_id: from.owner_user_id || null, due_on: from.due_on || '', publish_on: from.publish_on || '', patient_consent_ref: from.patient_consent_ref || '',
      ...Object.fromEntries([...LONG, ...SHORT].map(([k]) => [k, from[k] || ''])), ...Object.fromEntries(FLAGS.map((k) => [k, Boolean(from[k])])),
    }
  })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))
  const save = () => run(async () => {
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, typeof v === 'string' ? v.trim() || null : v]))
    if (!body.owner_user_id) delete body.owner_user_id
    onSaved(await api(content ? `/marketing/contents/${content.id}` : '/marketing/contents', { method: content ? 'PATCH' : 'POST', body }))
  })
  const locked = content && ['review', 'approval', 'approved', 'published'].includes(content.status)
  return (
    <Modal wide title={content ? `Sửa ${content.code}` : 'Thêm nội dung'} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.title.trim()} onClick={save}>Lưu</Button></>}>
      {locked && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Nội dung đã gửi duyệt. Sửa phần chữ, tệp hoặc bản quyền thì phải duyệt lại; bản cũ được giữ trong lịch sử.</p>}
      <Field label="Tiêu đề"><input className={inputClass} value={form.title} maxLength={300} onChange={set('title')} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Loại"><select className={inputClass} value={form.kind} onChange={set('kind')}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label="Chiến dịch"><select className={inputClass} value={form.campaign_id} onChange={set('campaign_id')}><option value="">Không thuộc chiến dịch</option>{loaded?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
        <Field label="Chi nhánh"><select className={inputClass} value={form.branch_id} onChange={set('branch_id')}><option value="">Mọi chi nhánh</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></Field>
        <Field label="Người phụ trách"><PersonSelect people={options.people} value={form.owner_user_id} onChange={(v) => setForm((f) => ({ ...f, owner_user_id: v }))} empty="Tôi" /></Field>
        <Field label="Hạn hoàn thành"><input type="date" className={inputClass} value={form.due_on} onChange={set('due_on')} /></Field>
        <Field label="Ngày dự kiến đăng"><input type="date" className={inputClass} value={form.publish_on} onChange={set('publish_on')} /></Field>
      </div>
      <PlatformPicker value={form.platforms} onChange={(v) => setForm((f) => ({ ...f, platforms: v }))} />
      {LONG.map(([key, label, rows, max]) => <Field key={key} label={label}><textarea rows={rows} className={inputClass} maxLength={max} value={form[key]} onChange={set(key)} /></Field>)}
      {SHORT.map(([key, label, placeholder, max]) => <Field key={key} label={label}><input className={inputClass} maxLength={max} placeholder={placeholder} value={form[key]} onChange={set(key)} /></Field>)}
      <div className="space-y-1.5 text-sm">
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.is_medical} onChange={set('is_medical')} />Có thông tin y khoa (phải qua bác sĩ kiểm duyệt)</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.shows_patient} onChange={set('shows_patient')} />Có hình ảnh hoặc câu chuyện của khách</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.reusable} onChange={set('reusable')} />Dùng lại được cho lần sau</label>
      </div>
      {form.shows_patient && <Field label="Văn bản đồng ý của khách" hint="Số hoặc nơi lưu văn bản khách đã ký. Không có thì không gửi duyệt được."><input className={inputClass} maxLength={300} value={form.patient_consent_ref} onChange={set('patient_consent_ref')} /></Field>}
      <ErrorBanner error={error} />
    </Modal>
  )
}

const EVENTS = { created: 'Tạo nội dung', edited: 'Sửa nội dung', start: 'Bắt đầu làm', submit: 'Gửi duyệt', pass_review: 'Kiểm duyệt đạt', approve: 'Duyệt', send_back: 'Yêu cầu sửa', publish: 'Đã đăng' }
const FIELD_NAMES = { ...Object.fromEntries([...LONG, ...SHORT].map(([k, l]) => [k, l])), title: 'Tiêu đề', kind: 'Loại', campaign_id: 'Chiến dịch', branch_id: 'Chi nhánh', platforms: 'Kênh', owner_user_id: 'Người phụ trách',
  due_on: 'Hạn', publish_on: 'Ngày đăng', is_medical: 'Thông tin y khoa', shows_patient: 'Hình ảnh khách', patient_consent_ref: 'Văn bản đồng ý', reusable: 'Dùng lại' }
const TEXTS_KEPT = new Set([...LONG, ...SHORT].map(([k]) => k).concat('title', 'patient_consent_ref'))

export function ContentDetail({ id, options, branches, branch, tz }) {
  const [c, error, reload] = useLoad(() => api(`/marketing/contents/${id}`), [id])
  const [dialog, setDialog] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  if (!c) return <><ErrorBanner error={error} />{!error && <p className="text-sm text-slate-500">Đang tải…</p>}</>
  const move = (action, extra = {}) => run(async () => { await api(`/marketing/contents/${id}/move`, { method: 'POST', body: { action, ...extra } }); setDialog(null); await reload() })
  const { manage, approve, review } = c.can
  const sendBack = (c.status === 'review' && review) || (['approval', 'approved'].includes(c.status) && approve)
  const totals = [['Tiếp cận', c.totals.reach], ['Lượt hiển thị', c.totals.impressions], ['Tương tác', c.totals.interactions], ['Lượt xem video', c.totals.video_views], ['Lượt truy cập', c.totals.visits]]
  return (
    <div className="space-y-4">
      <a className="text-sm text-indigo-700 hover:underline" href="#/marketing?view=contents">Kho nội dung</a>
      <ErrorBanner error={!dialog && actionError} onClose={() => setError(null)} />
      <Card className="p-4">
        <div className="flex flex-wrap items-start gap-3">
          <div className="min-w-0 flex-1 basis-72">
            <div className="flex flex-wrap items-center gap-2"><h2 className="font-semibold text-slate-900">{c.title}</h2><Badge className={CONTENT_BADGE[c.status]}>{c.status_label}</Badge>{c.late && <Badge className="bg-rose-50 text-rose-700">Trễ hạn</Badge>}</div>
            <p className="text-sm text-slate-500">{[c.code, `bản ${c.version}`, KINDS[c.kind], platformText(c.platforms) || 'chưa chọn kênh', `phụ trách ${c.owner_name || 'chưa giao'}`].join(' · ')}</p>
            {c.campaign_name && <p className="text-sm text-slate-500">Chiến dịch <a className="text-indigo-700 hover:underline" href={`#/marketing/${c.campaign_id}?view=campaigns`}>{c.campaign_name}</a></p>}
            {c.reviewed_by && <p className="text-sm text-slate-500">Kiểm duyệt chuyên môn: {c.reviewed_by}, {fmtDateTime(c.reviewed_at, tz)}</p>}
            {c.approved_by && <p className="text-sm text-slate-500">Người duyệt: {c.approved_by}, {fmtDateTime(c.approved_at, tz)}</p>}
            {c.published_at && <p className="text-sm text-slate-500">Đăng {fmtDateTime(c.published_at, tz)}{c.published_url && <> · <a className="text-indigo-700 hover:underline" href={c.published_url} target="_blank" rel="noreferrer">Mở bài đăng</a></>}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            {manage && ['idea', 'revise'].includes(c.status) && <Button disabled={busy} onClick={() => move('start')}>Bắt đầu làm</Button>}
            {manage && ['idea', 'in_progress', 'revise'].includes(c.status) && <Button variant="primary" disabled={busy} onClick={() => move('submit')}>{c.is_medical ? 'Gửi bác sĩ kiểm duyệt' : 'Gửi duyệt'}</Button>}
            {review && c.status === 'review' && <Button variant="primary" disabled={busy} onClick={() => move('pass_review')}>Đạt chuyên môn</Button>}
            {approve && c.status === 'approval' && <Button variant="primary" disabled={busy} onClick={() => move('approve')}>Duyệt</Button>}
            {sendBack && <Button onClick={() => setDialog({ type: 'back', note: '' })}>Yêu cầu sửa</Button>}
            {manage && c.status === 'approved' && <Button variant="primary" onClick={() => setDialog({ type: 'publish', url: '' })}>Ghi nhận đã đăng</Button>}
            {manage && <Button onClick={() => setDialog({ type: 'edit' })}>Sửa</Button>}
          </div>
        </div>
      </Card>
      <Card className="p-4">
        <dl className="space-y-4">
          {[...LONG, ...SHORT].map(([key, label]) => <TextBlock key={key} label={label}>{c[key]}</TextBlock>)}
          <TextBlock label="Văn bản đồng ý của khách">{c.shows_patient ? c.patient_consent_ref || 'Chưa có, phải bổ sung trước khi gửi duyệt' : null}</TextBlock>
          {!LONG.some(([k]) => c[k]) && <p className="text-sm text-slate-500">Chưa viết nội dung.</p>}
        </dl>
      </Card>
      <Steps c={c} manage={manage} people={options.people} onChanged={reload} />
      {c.published_at && (
        <Card className="overflow-x-auto">
          <div className="flex items-center justify-between gap-3 p-4 pb-2"><h3 className="text-sm font-semibold text-slate-900">Kết quả</h3>{manage && <Button onClick={() => setDialog({ type: 'metrics' })}>Nhập số liệu</Button>}</div>
          <dl className="grid grid-cols-2 gap-4 px-4 pb-4 sm:grid-cols-3 lg:grid-cols-6">
            {totals.map(([label, value]) => <div key={label}><dt className="text-xs text-slate-500">{label}</dt><dd className="font-medium tabular-nums">{num(value)}</dd></div>)}
            <div><dt className="text-xs text-slate-500">Chi phí</dt><dd className="font-medium tabular-nums">{vnd(c.totals.cost_vnd)}</dd></div>
          </dl>
          {c.metrics.length > 0 && (
            <table className="w-full min-w-[44rem] border-t border-slate-100 text-sm">
              <thead><tr><Th>Ngày</Th><Th>Kênh</Th><Th className="text-right">Tiếp cận</Th><Th className="text-right">Hiển thị</Th><Th className="text-right">Tương tác</Th><Th className="text-right">Xem video</Th><Th className="text-right">Truy cập</Th><Th className="text-right">Chi phí</Th><Th>Người nhập</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {c.metrics.map((m) => <tr key={`${m.platform}${m.day}`}><Td>{dmy(m.day)}</Td><Td>{PLATFORMS[m.platform]}</Td>{['reach', 'impressions', 'interactions', 'video_views', 'visits'].map((k) => <Td key={k} className="text-right tabular-nums">{num(m[k])}</Td>)}<Td className="text-right tabular-nums">{vnd(m.cost_vnd)}</Td><Td className="text-slate-500">{m.entered_by}</Td></tr>)}
              </tbody>
            </table>
          )}
        </Card>
      )}
      <Card className="p-4">
        <h3 className="mb-2 text-sm font-semibold text-slate-900">Lịch sử</h3>
        <ul className="space-y-3 text-sm">
          {c.events.map((e) => (
            <li key={e.id}><span className="font-medium">{EVENTS[e.action] || e.action}</span><span className="text-slate-500"> · {e.user || 'Hệ thống'} · {fmtDateTime(e.at, tz)}</span>
              {e.note && <div className="text-slate-700">{e.note}</div>}
              {e.before && <div className="text-xs text-slate-500">Đã đổi: {Object.keys(e.before).map((k) => FIELD_NAMES[k] || k).join(', ')}</div>}
              {e.before && Object.keys(e.before).some((k) => TEXTS_KEPT.has(k) && e.before[k]) && (
                <details className="mt-1"><summary className="cursor-pointer text-xs text-indigo-700">Xem bản trước khi sửa</summary>
                  <dl className="mt-1 space-y-2 border-l-2 border-slate-200 pl-3">{Object.entries(e.before).filter(([k, v]) => TEXTS_KEPT.has(k) && v).map(([k, v]) => <TextBlock key={k} label={FIELD_NAMES[k]}>{v}</TextBlock>)}</dl></details>
              )}
            </li>
          ))}
        </ul>
      </Card>
      {dialog?.type === 'edit' && <ContentDialog content={c} options={options} branches={branches} branch={branch} onClose={() => setDialog(null)} onSaved={() => { setDialog(null); reload() }} />}
      {dialog?.type === 'metrics' && <MetricsDialog c={c} tz={tz} onClose={() => setDialog(null)} onSaved={() => { setDialog(null); reload() }} />}
      {dialog?.type === 'back' && (
        <Modal title="Yêu cầu sửa" onClose={() => setDialog(null)} footer={<><Button variant="ghost" onClick={() => setDialog(null)}>Thôi</Button><Button variant="primary" disabled={busy || !dialog.note.trim()} onClick={() => move('send_back', { note: dialog.note.trim() })}>Gửi</Button></>}>
          <Field label="Cần sửa gì"><textarea rows={3} className={inputClass} maxLength={1000} value={dialog.note} onChange={(e) => setDialog({ ...dialog, note: e.target.value })} /></Field><ErrorBanner error={actionError} />
        </Modal>
      )}
      {dialog?.type === 'publish' && (
        <Modal title="Ghi nhận đã đăng" onClose={() => setDialog(null)} footer={<><Button variant="ghost" onClick={() => setDialog(null)}>Thôi</Button><Button variant="primary" disabled={busy || (!dialog.url.trim() && c.platforms.some((p) => p !== 'print'))} onClick={() => move('publish', { url: dialog.url.trim() || null })}>Lưu</Button></>}>
          <p className="text-sm text-slate-600">Đăng bài trên {platformText(c.platforms)} trước, rồi dán đường dẫn vào đây.</p>
          <Field label="Đường dẫn bài đăng"><input className={inputClass} type="url" maxLength={500} placeholder="https://…" value={dialog.url} onChange={(e) => setDialog({ ...dialog, url: e.target.value })} /></Field><ErrorBanner error={actionError} />
        </Modal>
      )}
    </div>
  )
}

const AUTO = ['review', 'approval', 'publish']

/** The twelve stages of a piece of content, with who does each and what came out (contract 10.1). */
function Steps({ c, manage, people, onChanged }) {
  const [editing, setEditing] = useState(null)
  const { busy, error, run } = useAction()
  const done = c.steps.filter((s) => s.done_at).length
  const save = () => run(async () => {
    const { step, owner_user_id: owner, due_on: due, output, done: finished } = editing
    await api(`/marketing/contents/${c.id}/steps`, { method: 'PUT', body: { step, owner_user_id: owner, due_on: due || null, output: output.trim() || null, done: AUTO.includes(step) ? null : finished } })
    setEditing(null)
    await onChanged()
  })
  return (
    <Card className="overflow-x-auto">
      <h3 className="px-4 pt-3 text-sm font-semibold text-slate-900">Các bước thực hiện ({done}/{c.steps.length} xong)</h3>
      <table className="w-full min-w-[40rem] text-sm">
        <thead><tr><Th>Bước</Th><Th>Phụ trách</Th><Th>Hạn</Th><Th>Kết quả</Th><Th>Xong</Th><Th /></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {c.steps.map((s, i) => (
            <tr key={s.step}><Td><span className="tabular-nums text-slate-400">{i + 1}.</span> {s.label}</Td><Td>{s.owner_name || '–'}</Td><Td className="whitespace-nowrap">{s.due_on ? dmy(s.due_on) : '–'}</Td>
              <Td className="max-w-xs whitespace-pre-wrap break-words">{s.output || <span className="text-slate-400">{AUTO.includes(s.step) ? 'Tự ghi khi duyệt / đăng' : '–'}</span>}</Td>
              <Td className="whitespace-nowrap">{s.done_at ? <span className="text-emerald-700">Xong{s.done_by && ` · ${s.done_by}`}</span> : <span className="text-slate-500">Chưa</span>}</Td>
              <Td className="text-right">{manage && <Button className="!px-2 !py-0.5 text-xs" onClick={() => setEditing({ ...s, output: s.output || '', due_on: s.due_on || '', done: Boolean(s.done_at) })}>Sửa</Button>}</Td></tr>
          ))}
        </tbody>
      </table>
      {editing && (
        <Modal title={editing.label} onClose={() => setEditing(null)} footer={<><Button variant="ghost" onClick={() => setEditing(null)}>Thôi</Button><Button variant="primary" disabled={busy || (editing.done && !AUTO.includes(editing.step) && !editing.output.trim())} onClick={save}>Lưu</Button></>}>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Phụ trách"><PersonSelect people={people} value={editing.owner_user_id} onChange={(v) => setEditing({ ...editing, owner_user_id: v })} /></Field>
            <Field label="Hạn"><input type="date" className={inputClass} value={editing.due_on} onChange={(e) => setEditing({ ...editing, due_on: e.target.value })} /></Field>
          </div>
          <Field label="Kết quả của bước này" hint="Phải ghi trước khi đánh dấu xong."><textarea rows={3} className={inputClass} maxLength={1000} value={editing.output} onChange={(e) => setEditing({ ...editing, output: e.target.value })} /></Field>
          {AUTO.includes(editing.step) ? <p className="text-sm text-slate-500">Bước này tự xong khi nội dung được kiểm duyệt, duyệt hoặc đăng.</p>
            : <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={editing.done} onChange={(e) => setEditing({ ...editing, done: e.target.checked })} />Đã xong</label>}
          <ErrorBanner error={error} />
        </Modal>
      )}
    </Card>
  )
}

const FIGURES = [['reach', 'Tiếp cận'], ['impressions', 'Lượt hiển thị'], ['interactions', 'Tương tác'], ['video_views', 'Lượt xem video'], ['visits', 'Lượt truy cập']]

function MetricsDialog({ c, tz, onClose, onSaved }) {
  const [form, setForm] = useState({ platform: c.platforms[0], day: todayIn(tz) })
  const { busy, error, run } = useAction()
  const known = c.metrics.find((m) => m.platform === form.platform && m.day === form.day)
  const value = (key) => form[key] ?? known?.[key] ?? 0
  const pick = (patch) => setForm((f) => ({ platform: f.platform, day: f.day, ...patch }))
  const save = () => run(async () => { await api(`/marketing/contents/${c.id}/metrics`, { method: 'PUT', body: { platform: form.platform, day: form.day, cost_vnd: value('cost_vnd'), ...Object.fromEntries(FIGURES.map(([k]) => [k, Number(value(k)) || 0])) } }); onSaved() })
  return (
    <Modal title="Nhập số liệu của một ngày" onClose={onClose} footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.day} onClick={save}>Lưu</Button></>}>
      <p className="text-sm text-slate-600">Lấy từ trang thống kê của từng kênh. Nhập lại cùng ngày và kênh thì số mới thay số cũ.</p>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Kênh"><select className={inputClass} value={form.platform} onChange={(e) => pick({ platform: e.target.value })}>{c.platforms.map((p) => <option key={p} value={p}>{PLATFORMS[p]}</option>)}</select></Field>
        <Field label="Ngày"><input type="date" className={inputClass} max={todayIn(tz)} value={form.day} onChange={(e) => pick({ day: e.target.value })} /></Field>
        {FIGURES.map(([key, label]) => <Field key={key} label={label}><input type="number" min={0} className={inputClass} value={value(key)} onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))} /></Field>)}
        <Field label="Chi phí"><MoneyInput value={value('cost_vnd')} onChange={(v) => setForm((f) => ({ ...f, cost_vnd: v }))} /></Field>
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}

const WEEKDAYS = ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'Chủ nhật']

/** What goes out on which day of a month (contract 6.3). */
export function ContentCalendar({ options, branches, branch, tz }) {
  const today = todayIn(tz)
  const [month, setMonth] = useState(today.slice(0, 7))
  const [adding, setAdding] = useState(null)
  const start = `${month}-01`
  const next = `${addDays(start, 31).slice(0, 7)}-01`
  const end = addDays(next, -1)
  const [data, error] = useLoad(() => api('/marketing/contents', { params: { start, end } }), [start])
  const offset = (new Date(`${start}T00:00:00Z`).getUTCDay() + 6) % 7
  const days = []
  for (let d = start; d <= end; d = addDays(d, 1)) days.push(d)
  const byDay = {}
  data?.items.forEach((c) => { const day = c.published_at ? new Date(c.published_at).toLocaleDateString('en-CA', { timeZone: tz }) : c.publish_on; (byDay[day] ||= []).push(c) })
  const item = (c) => <a key={c.id} href={`#/marketing/${c.id}?view=contents`} title={`${c.title} · ${c.status_label}`} className={`block truncate rounded px-1.5 py-0.5 text-xs hover:underline ${CONTENT_BADGE[c.status]}`}>{c.late ? 'Trễ: ' : ''}{c.title}</a>
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button aria-label="Tháng trước" onClick={() => setMonth(addDays(start, -1).slice(0, 7))}>‹</Button>
        <h2 className="min-w-32 text-center text-sm font-semibold text-slate-900">Tháng {Number(month.slice(5))}/{month.slice(0, 4)}</h2>
        <Button aria-label="Tháng sau" onClick={() => setMonth(next.slice(0, 7))}>›</Button>
        {month !== today.slice(0, 7) && <Button variant="ghost" onClick={() => setMonth(today.slice(0, 7))}>Tháng này</Button>}
        {options.can.manage && <Button variant="primary" className="ml-auto" onClick={() => setAdding(month === today.slice(0, 7) ? today : start)}>Thêm nội dung</Button>}
      </div>
      <ErrorBanner error={error} />
      <Card className="hidden overflow-hidden md:block">
        <div className="grid grid-cols-7 border-b border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">{WEEKDAYS.map((d) => <div key={d} className="px-2 py-1.5">{d}</div>)}</div>
        <div className="grid grid-cols-7">
          {Array.from({ length: offset }, (_, i) => <div key={`x${i}`} className="min-h-24 border-b border-r border-slate-100 bg-slate-50" />)}
          {days.map((d) => (
            <div key={d} className="min-h-24 min-w-0 space-y-1 border-b border-r border-slate-100 p-1.5">
              <div className={`text-xs tabular-nums ${d === today ? 'font-bold text-indigo-700' : 'text-slate-500'}`}>{Number(d.slice(8))}{d === today && ' · hôm nay'}</div>
              {(byDay[d] || []).map(item)}
            </div>
          ))}
        </div>
      </Card>
      <Card className="divide-y divide-slate-100 md:hidden">
        {days.filter((d) => byDay[d]).map((d) => <div key={d} className="space-y-1 p-3"><div className="text-xs font-medium text-slate-500">{WEEKDAYS[(new Date(`${d}T00:00:00Z`).getUTCDay() + 6) % 7]}, {dmy(d)}</div>{byDay[d].map(item)}</div>)}
        {data && !data.items.length && <div className="p-6"><Empty>Tháng này chưa có nội dung nào được xếp ngày đăng.</Empty></div>}
      </Card>
      {adding && <ContentDialog initial={{ publish_on: adding, branch_id: branch.id }} options={options} branches={branches} branch={branch} onClose={() => setAdding(null)} onSaved={(c) => go(`#/marketing/${c.id}?view=contents`)} />}
    </div>
  )
}
