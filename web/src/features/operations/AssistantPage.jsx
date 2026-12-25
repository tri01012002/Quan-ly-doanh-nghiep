import { useState } from 'react'

import { api, openFile } from '../../lib/api.js'
import { fmtDateTime } from '../../lib/time.js'
import { Button, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, useAction, useLoad } from '../settings/common.jsx'

const EXAMPLES = ['Báo cáo doanh thu hôm nay', 'Quy định đổi ca của nhân viên', 'Khách hủy lịch thì xử lý thế nào?']

/** Questions to the spa's own documents, each answer with the document it comes from. */
export default function AssistantPage({ branch }) {
  const [history, error, reload] = useLoad(() => api('/assistant'), [])
  const [question, setQuestion] = useState('')
  const { busy, error: actError, setError, run } = useAction()
  const ask = (text) => run(async () => {
    await api('/assistant', { method: 'POST', body: { question: text } })
    setQuestion('')
    await reload()
  })
  const forget = (id) => run(async () => { await api(`/assistant/${id}`, { method: 'DELETE' }); await reload() })
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-3xl space-y-4 p-4 sm:p-6">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Trợ lý nội bộ</h1>
          <p className="text-sm text-slate-500">Trả lời từ tài liệu và quy định mà bạn được xem, luôn kèm nguồn. Không có căn cứ thì sẽ nói là không có.</p>
        </div>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (question.trim().length >= 3) ask(question) }}>
          <input className={inputClass} value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={1000} placeholder="Hỏi về quy định, quy trình, tài liệu…" aria-label="Câu hỏi" />
          <Button type="submit" variant="primary" className="whitespace-nowrap" disabled={busy || question.trim().length < 3}>{busy ? 'Đang tìm…' : 'Hỏi'}</Button>
        </form>
        <ErrorBanner error={error || actError} onClose={actError ? () => setError(null) : undefined} />
        {history?.length === 0 && (
          <div className="flex flex-wrap gap-2">{EXAMPLES.map((x) => <Button key={x} disabled={busy} onClick={() => ask(x)}>{x}</Button>)}</div>
        )}
        {(history || []).map((h) => (
          <Card key={h.id} className="space-y-3 p-4 text-sm">
            <div className="flex items-start justify-between gap-3">
              <h2 className="font-medium text-slate-900">{h.question}</h2>
              <button type="button" className="shrink-0 text-xs text-slate-400 hover:text-slate-700" onClick={() => forget(h.id)}>Xóa</button>
            </div>
            <p className={`whitespace-pre-wrap leading-relaxed ${h.found ? 'text-slate-800' : 'text-slate-500'}`}>{h.answer}</p>
            {h.sources.length > 0 && (
              <ul className="space-y-1 border-t border-slate-100 pt-2 text-xs text-slate-600">
                {h.sources.map((s, i) => (
                  <li key={i}>Nguồn: {s.type === 'file'
                    ? <button type="button" className="text-indigo-700 hover:underline" onClick={() => run(() => openFile({ id: s.id, name: s.title }))}>{s.title}</button>
                    : <b className="font-medium">{s.title}</b>}
                    {s.version && `, bản ${s.version}`}{s.effective_from && `, hiệu lực từ ${s.effective_from.split('-').reverse().join('/')}`}</li>
                ))}
              </ul>
            )}
            <div className="text-xs text-slate-400">{fmtDateTime(h.created_at, branch.timezone)}</div>
          </Card>
        ))}
      </div>
    </div>
  )
}
