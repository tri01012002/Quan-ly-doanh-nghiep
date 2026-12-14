import { useState } from 'react'

import { api } from '../../lib/api.js'
import { Button, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'
import { fmtDateTime } from '../../lib/time.js'
import { Card, SectionHeader, StatusBadge, canEditSettings, useAction, useLoad } from './common.jsx'

const EMPTY = { id: null, title: '', tags: '', body: '', is_active: true }

export default function KnowledgeSection({ me, branch }) {
  const canEdit = canEditSettings(me)
  const [articles, error, reload] = useLoad(() => api('/knowledge-articles'), [])
  const [draft, setDraft] = useState(null)
  const [query, setQuery] = useState('')
  const [saved, setSaved] = useState(false)
  const { busy, error: saveError, run } = useAction()

  const q = query.trim().toLowerCase()
  const shown = (articles || []).filter((a) => !q || `${a.title} ${a.tags}`.toLowerCase().includes(q))
  const open = (a) => { setSaved(false); setDraft({ id: a.id, title: a.title, tags: a.tags, body: a.body, is_active: a.is_active }) }
  const set = (key) => (e) => { setSaved(false); setDraft((d) => ({ ...d, [key]: e.target.value })) }

  const save = () => run(async () => {
    const body = { title: draft.title.trim(), tags: draft.tags.trim(), body: draft.body.trim() }
    const article = draft.id
      ? await api(`/knowledge-articles/${draft.id}`, { method: 'PATCH', body: { ...body, is_active: draft.is_active } })
      : await api('/knowledge-articles', { method: 'POST', body })
    setDraft((d) => ({ ...d, id: article.id }))
    setSaved(true)
    await reload()
  })

  return (
    <>
      <SectionHeader
        title="Tri thức cho AI"
        description="AI tra cứu các bài này để trả lời về chính sách, giờ mở cửa, chăm sóc sau điều trị, ưu đãi đang chạy. Giá luôn lấy từ bảng giá dịch vụ, không ghi giá ở đây. Không viết cam kết kết quả điều trị."
      >
        {canEdit && <Button variant="primary" onClick={() => { setSaved(false); setDraft(EMPTY) }}>+ Bài mới</Button>}
      </SectionHeader>
      <ErrorBanner error={error} />
      <div className="grid grid-cols-[300px_1fr] gap-4">
        <Card className="overflow-hidden">
          <div className="border-b border-slate-200 p-2">
            <input className={inputClass} placeholder="Tìm bài…" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Tìm bài" />
          </div>
          <ul className="max-h-[60vh] divide-y divide-slate-100 overflow-y-auto">
            {!articles && <li className="p-3 text-sm text-slate-500">Đang tải…</li>}
            {articles && shown.length === 0 && <li className="p-3 text-sm text-slate-500">Không có bài nào.</li>}
            {shown.map((a) => (
              <li key={a.id}>
                <button
                  type="button"
                  onClick={() => open(a)}
                  className={`block w-full px-3 py-2 text-left hover:bg-slate-50 ${draft?.id === a.id ? 'bg-indigo-50' : ''}`}
                >
                  <div className={`text-sm font-medium ${a.is_active ? 'text-slate-900' : 'text-slate-400 line-through'}`}>{a.title}</div>
                  <div className="truncate text-xs text-slate-500">{a.tags || 'chưa gắn thẻ'} · sửa {fmtDateTime(a.updated_at, branch.timezone)}</div>
                </button>
              </li>
            ))}
          </ul>
        </Card>
        <Card className="p-4">
          {!draft ? (
            <div className="py-16 text-center text-sm text-slate-500">{canEdit ? 'Chọn một bài để sửa, hoặc tạo bài mới.' : 'Chọn một bài để xem.'}</div>
          ) : (
            <fieldset disabled={!canEdit} className="min-w-0 space-y-3">
              <Field label="Tiêu đề"><input className={inputClass} value={draft.title} onChange={set('title')} placeholder="VD: Chăm sóc da sau khi triệt lông laser" /></Field>
              <Field label="Từ khóa" hint="Cách nhau bằng dấu phẩy. Giúp AI tìm đúng bài khi khách hỏi.">
                <input className={inputClass} value={draft.tags} onChange={set('tags')} placeholder="laser, sau triệt, kiêng nắng" />
              </Field>
              <Field label="Nội dung">
                <textarea className={`${inputClass} font-[inherit] leading-relaxed`} rows={14} value={draft.body} onChange={set('body')} />
              </Field>
              <div className="flex items-center justify-between">
                {draft.id ? (
                  <label className="flex items-center gap-2 text-sm">
                    <input type="checkbox" checked={draft.is_active} onChange={(e) => { setSaved(false); setDraft((d) => ({ ...d, is_active: e.target.checked })) }} />
                    AI được dùng bài này
                  </label>
                ) : <StatusBadge active on="Bài mới" />}
                <div className="flex items-center gap-2">
                  {saved && <span className="text-xs text-emerald-700">Đã lưu</span>}
                  <span className="text-xs text-slate-400">{draft.body.length}/20000</span>
                  <Button variant="primary" disabled={busy || !draft.title.trim() || !draft.body.trim()} onClick={save}>Lưu</Button>
                </div>
              </div>
              <ErrorBanner error={saveError} />
            </fieldset>
          )}
        </Card>
      </div>
    </>
  )
}
