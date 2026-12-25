import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { LANGUAGES } from './site.js'

const KINDS = { article: 'Bài viết', image: 'Ảnh', banner: 'Banner', infographic: 'Infographic', video: 'Video', translation: 'Bản dịch' }
const TONE = { review1: 'bg-amber-50 text-amber-800', review2: 'bg-amber-50 text-amber-800', approved: 'bg-sky-50 text-sky-800', published: 'bg-emerald-50 text-emerald-700' }
const ACTIONS = {
  created: 'Tạo', edited: 'Sửa', changed: 'Sửa, lên bản mới', plan: 'Lên kế hoạch', produce: 'Bắt đầu sản xuất', submit: 'Gửi duyệt', approved_1: 'Duyệt cấp 1', approved_2: 'Duyệt cấp 2',
  approve_medical: 'Bác sĩ duyệt chuyên môn', return: 'Trả lại', publish: 'Xuất bản', unpublish: 'Gỡ xuống', reviewed_source: 'Rà soát theo bản gốc', archive: 'Lưu trữ',
}
const dmy = (d) => (d ? d.split('-').reverse().join('/') : '')
const go = (id) => { window.location.hash = id ? `#/marketing/${id}?view=site` : '#/marketing?view=site' }

export default function SiteArticles({ me, branch, itemId }) {
  const [stage, setStage] = useState('')
  const [q, setQ] = useState('')
  const [data, error, reload] = useLoad(() => api('/site-articles', { params: { stage, q } }), [stage, q])
  const [creating, setCreating] = useState(false)
  if (itemId) return <ContentDetail key={itemId} me={me} branch={branch} id={itemId} people={data?.people || []} />
  const total = Object.values(data?.counts || {}).reduce((a, b) => a + b, 0)
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-56"><input className={inputClass} placeholder="Tìm mã, tiêu đề" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Tìm nội dung" /></div>
        <div className="w-56"><select className={inputClass} value={stage} onChange={(e) => setStage(e.target.value)} aria-label="Trạng thái">
          <option value="">Mọi trạng thái ({total})</option>{Object.entries(data?.stages || {}).map(([k, l]) => <option key={k} value={k}>{l} ({data.counts[k]})</option>)}</select></div>
        {can(me, 'marketing.manage') && <Button className="ml-auto" variant="primary" onClick={() => setCreating(true)}>+ Nội dung mới</Button>}
      </div>
      <ErrorBanner error={error} />
      <Card className="overflow-x-auto">
        {data?.items.length === 0 ? <p className="p-6 text-center text-sm text-slate-500">Chưa có nội dung nào.</p> : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50"><tr><Th>Mã</Th><Th>Tiêu đề</Th><Th>Phụ trách</Th><Th>Hạn</Th><Th>Trạng thái</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.items || []).map((i) => (
                <tr key={i.id} className="cursor-pointer hover:bg-slate-50" onClick={() => go(i.id)}>
                  <Td className="whitespace-nowrap"><a className="font-mono text-xs text-indigo-700 hover:underline" href={`#/marketing/${i.id}?view=site`}>{i.code}</a></Td>
                  <Td><div className="font-medium text-slate-900">{i.title}</div><div className="text-xs text-slate-500">{KINDS[i.kind]} · {LANGUAGES[i.language]} · bản {i.version}{i.is_medical && ' · nội dung y tế'}
                    {i.outdated && <span className="font-medium text-rose-700"> · bản gốc đã đổi, cần rà soát</span>}</div></Td>
                  <Td>{i.owner_name || '—'}</Td><Td className={`whitespace-nowrap ${i.late ? 'font-medium text-rose-700' : ''}`}>{dmy(i.deadline) || '—'}</Td>
                  <Td className="whitespace-nowrap"><Badge className={TONE[i.stage]}>{i.stage_label}</Badge></Td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      {creating && <ContentForm me={me} people={data.people} onClose={() => setCreating(false)} onSaved={(i) => { setCreating(false); reload(); go(i.id) }} />}
    </div>
  )
}

function Inputs({ form, setForm, people }) {
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  return (
    <>
      <Field label="Tiêu đề"><input className={inputClass} value={form.title} onChange={set('title')} maxLength={300} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        {form.kind !== 'translation' && <Field label="Loại"><select className={inputClass} value={form.kind} onChange={set('kind')}>{Object.entries(KINDS).filter(([k]) => k !== 'translation').map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>}
        <Field label="Kênh đăng"><input className={inputClass} value={form.channel || ''} onChange={set('channel')} maxLength={32} placeholder="Website, Fanpage, TikTok…" list="content-channels" /></Field>
        <datalist id="content-channels">{['Website', 'Fanpage', 'TikTok', 'Zalo OA', 'Chính sách'].map((x) => <option key={x} value={x} />)}</datalist>
        <Field label="Người phụ trách"><select className={inputClass} value={form.owner_user_id || ''} onChange={set('owner_user_id')}>{people.map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}</option>)}</select></Field>
        <Field label="Hạn"><input type="date" className={inputClass} value={form.deadline || ''} onChange={set('deadline')} /></Field>
      </div>
      <Field label="Yêu cầu (brief)"><textarea className={inputClass} rows={2} value={form.brief || ''} onChange={set('brief')} /></Field>
      <Field label="Mục tiêu đo được" hint="Ví dụ: 20 khách để lại số. Không chỉ tính lượt xem, lượt thích."><input className={inputClass} value={form.kpi || ''} onChange={set('kpi')} maxLength={500} /></Field>
      <Field label="Nội dung"><textarea className={inputClass} rows={8} value={form.body || ''} onChange={set('body')} /></Field>
      <div className="space-y-2 text-sm">
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.is_medical} onChange={set('is_medical')} />Nội dung y tế (bác sĩ phải duyệt trước khi đăng)</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.uses_ai} onChange={set('uses_ai')} />Có dùng ảnh, giọng hoặc hình người từ AI</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.show_on_site} onChange={set('show_on_site')} />Hiện trên trang web khi xuất bản</label>
      </div>
      {form.uses_ai && <Field label="Công cụ, giấy phép và sự đồng ý" hint="Công cụ nào, giấy phép nào, người trong ảnh hoặc giọng nói đã đồng ý chưa"><textarea className={inputClass} rows={2} value={form.license_note || ''} onChange={set('license_note')} /></Field>}
    </>
  )
}
const KEYS = ['title', 'channel', 'brief', 'kpi', 'body', 'owner_user_id', 'deadline', 'is_medical', 'uses_ai', 'license_note', 'show_on_site']
const bodyOf = (f) => ({ ...Object.fromEntries(KEYS.map((k) => [k, f[k] === '' && k !== 'body' ? null : f[k]])), ...(f.kind !== 'translation' && { kind: f.kind }) })

function ContentForm({ me, people, onClose, onSaved }) {
  const [form, setForm] = useState({ title: '', kind: 'article', channel: 'Website', brief: '', kpi: '', body: '', owner_user_id: me.user_id, deadline: '', is_medical: false, uses_ai: false, license_note: '', show_on_site: true })
  const { busy, error, run } = useAction()
  return (
    <Modal wide title="Nội dung mới" onClose={onClose} footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
      <Button variant="primary" disabled={busy || !form.title.trim()} onClick={() => run(async () => onSaved(await api('/site-articles', { method: 'POST', body: bodyOf(form) })))}>Lưu</Button></>}>
      <Inputs form={form} setForm={setForm} people={people} /><ErrorBanner error={error} />
    </Modal>
  )
}

function ContentDetail({ me, branch, id, people }) {
  const [item, error, reload] = useLoad(() => api(`/site-articles/${id}`), [id])
  const [form, setForm] = useState(null)
  const [note, setNote] = useState('')
  const [language, setLanguage] = useState('en')
  const [shown, setShown] = useState(null)
  const { busy, error: actError, setError, run } = useAction()
  useEffect(() => { setForm(null) }, [item])
  if (error) return <ErrorBanner error={error} />
  if (!item) return <p className="text-sm text-slate-500">Đang tải…</p>
  const act = (action) => run(async () => { await api(`/site-articles/${id}/actions`, { method: 'POST', body: { action, note: note.trim() || null } }); setNote(''); await reload() })
  const save = () => run(async () => { await api(`/site-articles/${id}`, { method: 'PATCH', body: { ...bodyOf(form), expected_version: item.version } }); await reload() })
  const translate = () => run(async () => go((await api(`/site-articles/${id}/translations`, { method: 'POST', body: { language } })).id))
  const { stage } = item
  const edit = item.can_edit && stage !== 'archived'
  const reviewing = ['review1', 'review2'].includes(stage)
  const steps = [
    edit && stage === 'idea' && ['plan', 'Đưa vào kế hoạch', 'primary'],
    edit && stage === 'planned' && ['produce', 'Bắt đầu sản xuất', 'primary'],
    edit && item.outdated && ['reviewed_source', 'Đã rà soát theo bản gốc mới', 'primary'],
    edit && stage === 'producing' && !item.outdated && ['submit', 'Gửi duyệt', 'primary'],
    item.can_approve && reviewing && ['approve', stage === 'review1' ? 'Duyệt cấp 1' : 'Duyệt cấp 2', 'primary'],
    item.can_approve_medical && item.is_medical && item.medical_version !== item.version && (reviewing || stage === 'approved') && ['approve_medical', 'Duyệt chuyên môn', 'primary'],
    (item.can_approve || item.can_approve_medical) && (reviewing || stage === 'approved') && ['return', 'Trả lại (ghi lý do)', 'danger'],
    item.can_approve && stage === 'approved' && ['publish', 'Xuất bản', 'success'],
    item.can_approve && item.published_version && ['unpublish', 'Gỡ xuống', 'danger'],
    edit && stage !== 'published' && ['archive', 'Lưu trữ', 'ghost'],
  ].filter(Boolean)
  return (
    <div className="space-y-3">
      <a href="#/marketing?view=site" className="text-sm text-indigo-700 hover:underline">← Danh sách bài trên web</a>
      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <Card className="space-y-4 p-5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="mr-auto text-lg font-semibold text-slate-900">{item.title}</h2>
            <Badge className={TONE[stage]}>{item.stage_label}</Badge>
            {edit && !form && <Button onClick={() => setForm({ ...item })}>Sửa</Button>}
          </div>
          {item.outdated && <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">Bản gốc {item.source.code} đã lên bản {item.source.version}; bản dịch này làm theo bản {item.source_version}. Rà soát lại rồi mới đăng được.</p>}
          {item.published_version && item.published_version !== item.version && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Trang web vẫn đang hiện bản {item.published_version} đã duyệt. Bản {item.version} phải duyệt lại mới thay thế.</p>}
          {form ? (
            <>
              <Inputs form={form} setForm={setForm} people={people} />
              {!['idea', 'planned', 'producing'].includes(stage) && <p className="text-sm text-amber-800">Sửa tiêu đề hoặc nội dung sẽ thành bản mới và phải duyệt lại từ đầu.</p>}
              <div className="flex justify-end gap-2"><Button variant="ghost" onClick={() => setForm(null)}>Thôi</Button><Button variant="primary" disabled={busy || !form.title.trim()} onClick={save}>Lưu</Button></div>
            </>
          ) : (
            <>
              {item.source && <details className="text-sm"><summary className="cursor-pointer text-indigo-700">Xem bản gốc {item.source.code}</summary><p className="mt-2 whitespace-pre-wrap rounded-lg bg-slate-50 p-3">{item.source.body}</p></details>}
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{item.body || 'Chưa có nội dung.'}</p>
            </>
          )}
          <ErrorBanner error={actError} onClose={() => setError(null)} />
          {!form && steps.length > 0 && (
            <div className="space-y-2 border-t border-slate-100 pt-3">
              <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="Ghi chú (bắt buộc khi trả lại)" aria-label="Ghi chú" />
              <div className="flex flex-wrap gap-2">{steps.map(([a, l, v]) => <Button key={a} variant={v} disabled={busy || (a === 'return' && !note.trim())} onClick={() => act(a)}>{l}</Button>)}</div>
            </div>
          )}
        </Card>
        <div className="space-y-4">
          <Card className="p-4 text-sm">
            <dl className="grid grid-cols-[6.5rem_1fr] gap-x-2 gap-y-1.5">
              <dt className="text-slate-500">Mã</dt><dd className="font-mono text-xs">{item.code}</dd>
              <dt className="text-slate-500">Loại</dt><dd>{KINDS[item.kind]} · {LANGUAGES[item.language]}</dd>
              <dt className="text-slate-500">Bản</dt><dd>{item.version}{item.approved_version && ` (đã duyệt bản ${item.approved_version})`}</dd>
              <dt className="text-slate-500">Phụ trách</dt><dd>{item.owner_name || '—'}{item.deadline && `, hạn ${dmy(item.deadline)}`}</dd>
              {item.brief && <><dt className="text-slate-500">Yêu cầu</dt><dd>{item.brief}</dd></>}
              {item.kpi && <><dt className="text-slate-500">Mục tiêu</dt><dd>{item.kpi}</dd></>}
              <dt className="text-slate-500">Duyệt cấp 1</dt><dd>{item.first_approver || '—'}</dd>
              <dt className="text-slate-500">Duyệt cấp 2</dt><dd>{item.final_approver || '—'}</dd>
              {item.is_medical && <><dt className="text-slate-500">Bác sĩ duyệt</dt><dd>{item.medical_version === item.version ? item.medical_approver : 'Chưa duyệt bản này'}</dd></>}
              {item.uses_ai && <><dt className="text-slate-500">Dùng AI</dt><dd className="whitespace-pre-wrap">{item.license_note || 'Chưa ghi giấy phép'}</dd></>}
            </dl>
          </Card>
          {!item.source_item_id && (
            <Card className="space-y-2 p-4 text-sm">
              <h3 className="font-semibold text-slate-900">Bản dịch</h3>
              {item.translations.map((t) => <div key={t.id}><a className="text-indigo-700 hover:underline" href={`#/marketing/${t.id}?view=site`}>{LANGUAGES[t.language]}</a> <span className="text-slate-500">{t.stage_label}</span>{t.outdated && <span className="text-rose-700"> cần rà soát</span>}</div>)}
              {edit && (item.approved_version ? (
                <div className="flex gap-2"><select className={inputClass} value={language} onChange={(e) => setLanguage(e.target.value)} aria-label="Ngôn ngữ dịch">{Object.entries(LANGUAGES).filter(([k]) => k !== item.language && !item.translations.some((t) => t.language === k)).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
                  <Button className="whitespace-nowrap" disabled={busy} onClick={translate}>Tạo bản dịch</Button></div>
              ) : <p className="text-xs text-slate-500">Duyệt bản gốc trước rồi mới dịch.</p>)}
            </Card>
          )}
          <Card className="p-4 text-sm">
            <h3 className="mb-2 font-semibold text-slate-900">Lịch sử</h3>
            <ol className="space-y-2">{item.events.map((e, i) => (
              <li key={i}><div>{ACTIONS[e.action] || e.action} <span className="text-xs text-slate-500">bản {e.version}</span>{e.body != null && <button type="button" className="ml-1 text-xs text-indigo-700 hover:underline" onClick={() => setShown(e)}>xem</button>}</div>
                {e.note && <div className="text-slate-600">{e.note}</div>}<div className="text-xs text-slate-500">{e.by || 'Hệ thống'} · {fmtDateTime(e.at, branch.timezone)}</div></li>))}</ol>
          </Card>
        </div>
      </div>
      {shown && <Modal wide title={`${shown.title} · bản ${shown.version}`} onClose={() => setShown(null)}><p className="whitespace-pre-wrap text-sm">{shown.body || '(trống)'}</p></Modal>}
    </div>
  )
}
