import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, SERVICE_CATEGORIES } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ConfirmDialog, Empty, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, SectionHeader, useAction, useLoad } from './common.jsx'

/** Call scripts, questions and objections: written by managers, seen by staff once approved (contract 5.2). */
export default function GuidesSection({ me, branch }) {
  const [data, error, reload] = useLoad(() => api('/call-guides', { params: { manage: true } }), [])
  const [editing, setEditing] = useState(null)
  const [removing, setRemoving] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  const act = (path, method = 'POST') => run(async () => { await api(path, { method }); setRemoving(null); await reload() })
  return (
    <>
      <SectionHeader title="Kịch bản cuộc gọi" description="Nhân viên chỉ thấy kịch bản đã duyệt. Chỗ trong ngoặc vuông là để nhân viên thay khi gọi. Sửa nội dung thì phải duyệt lại. Không viết cam kết kết quả điều trị.">
        {can(me, 'guides.edit') && <Button variant="primary" onClick={() => setEditing({ kind: 'stage', stage: 'opening', language: 'vi' })}>Thêm kịch bản</Button>}
      </SectionHeader>
      <ErrorBanner error={error || actionError} onClose={actionError ? () => setError(null) : undefined} />
      {data && !data.guides.length && (
        <Card className="p-8"><Empty>
          <div><p>Chưa có kịch bản nào.</p><p className="mb-4 mt-1">Có thể bắt đầu từ bộ mẫu trung tính, sửa theo cách nói của cơ sở rồi duyệt.</p>
            {can(me, 'guides.edit') && <Button disabled={busy} onClick={() => act('/call-guides/starters')}>Thêm bộ kịch bản mẫu</Button>}</div>
        </Empty></Card>
      )}
      <div className="space-y-2">
        {data?.guides.map((g) => (
          <Card key={g.id} className={`p-4 ${g.is_active ? '' : 'opacity-60'}`}>
            <div className="flex flex-wrap items-start gap-3">
              <div className="min-w-0 flex-1 basis-72">
                <div className="flex flex-wrap items-center gap-2"><span className="font-medium text-slate-900">{g.title}</span>
                  <Badge className={g.approved ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}>{g.approved ? 'Đã duyệt' : 'Chờ duyệt'}</Badge>
                  {!g.is_active && <Badge>Đã tắt</Badge>}</div>
                <div className="text-xs text-slate-500">{[g.kind_label, g.stage_label, SERVICE_CATEGORIES[g.category], data.languages[g.language]].filter(Boolean).join(' · ')}{g.approved_at && ` · ${g.approved_by} duyệt ${fmtDateTime(g.approved_at, branch.timezone)}`}</div>
                <p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">{g.body}</p>
              </div>
              <div className="flex gap-2">
                {!g.approved && can(me, 'guides.approve') && <Button variant="primary" disabled={busy} onClick={() => act(`/call-guides/${g.id}/approve`)}>Duyệt</Button>}
                {can(me, 'guides.edit') && <Button onClick={() => setEditing(g)}>Sửa</Button>}
                {can(me, 'guides.delete') && <Button variant="ghost" onClick={() => setRemoving(g)}>Xóa</Button>}
              </div>
            </div>
          </Card>
        ))}
      </div>
      {editing && <GuideDialog guide={editing} options={data} onClose={() => setEditing(null)} onSaved={async () => { setEditing(null); await reload() }} />}
      {removing && <ConfirmDialog title="Xóa kịch bản" confirmLabel="Xóa" variant="danger" busy={busy} onCancel={() => setRemoving(null)} onConfirm={() => act(`/call-guides/${removing.id}`, 'DELETE')}>Xóa “{removing.title}”? Không lấy lại được. Nếu chỉ tạm ngừng dùng, hãy bấm Sửa rồi tắt.</ConfirmDialog>}
    </>
  )
}

function GuideDialog({ guide, options, onClose, onSaved }) {
  const [form, setForm] = useState({ kind: guide.kind, stage: guide.stage || '', category: guide.category || '', language: guide.language, title: guide.title || '', body: guide.body || '', is_active: guide.is_active ?? true })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = () => run(async () => {
    const { is_active: active, ...rest } = form
    const body = { ...rest, stage: form.kind === 'stage' ? form.stage || 'opening' : null, category: form.category || null, title: form.title.trim(), body: form.body.trim() }
    await api(guide.id ? `/call-guides/${guide.id}` : '/call-guides', { method: guide.id ? 'PATCH' : 'POST', body: guide.id ? { ...body, is_active: active } : body })
    await onSaved()
  })
  const select = (key, label, values, empty) => (
    <Field label={label}><select className={inputClass} value={form[key]} onChange={set(key)}>{empty && <option value="">{empty}</option>}{Object.entries(values).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
  )
  return (
    <Modal wide title={guide.id ? 'Sửa kịch bản' : 'Thêm kịch bản'} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.title.trim() || !form.body.trim()} onClick={save}>Lưu</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        {select('kind', 'Loại', options.kinds)}
        {form.kind === 'stage' && select('stage', 'Giai đoạn', options.stages)}
        {select('category', 'Nhóm dịch vụ', SERVICE_CATEGORIES, 'Mọi nhóm')}
        {select('language', 'Ngôn ngữ', options.languages)}
      </div>
      <Field label={['faq', 'objection'].includes(form.kind) ? 'Khách nói / hỏi' : 'Tiêu đề'}><input className={inputClass} value={form.title} maxLength={300} onChange={set('title')} /></Field>
      <Field label="Nội dung"><textarea className={inputClass} rows={9} value={form.body} maxLength={8000} onChange={set('body')} /></Field>
      {guide.id && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm((f) => ({ ...f, is_active: e.target.checked }))} />Đang dùng</label>}
      <ErrorBanner error={error} />
    </Modal>
  )
}
