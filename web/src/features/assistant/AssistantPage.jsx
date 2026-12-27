import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, canAny } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, useAction, useLoad } from '../settings/common.jsx'
import AiCallsView from './AiCallsView.jsx'
import BooksView from './BooksView.jsx'
import BriefView from './BriefView.jsx'
import SalesView from './SalesView.jsx'
import StatementView from './StatementView.jsx'
import TasksView from './TasksView.jsx'

// Each part has a permission of its own, on top of the screens its data comes from (spa/services/permission_catalog.py).
const VIEWS = [
  ['brief', 'Bản tin', (me) => can(me, 'ai.brief') && can(me, 'dashboard.view'), BriefView],
  ['sales', 'Nên gọi ai', (me) => can(me, 'ai.sales') && can(me, 'care.view'), SalesView],
  ['ai-calls', 'AI tự gọi', (me) => can(me, 'ai.calls_view'), AiCallsView],
  ['books', 'Rà sổ', (me) => can(me, 'ai.accounting'), BooksView],
  ['statement', 'Đối chiếu sao kê', (me) => can(me, 'ai.accounting') && can(me, 'payments.confirm'), StatementView],
  ['ask', 'Hỏi đáp', (me) => can(me, 'assistant.use'), AskView],
  ['tasks', 'Việc được giao', () => true, TasksView],
]
const allowed = (me) => VIEWS.filter(([, , ok]) => ok(me))

export const canUseAssistant = (me) => canAny(me, 'assistant.use', 'ai.brief', 'ai.sales', 'ai.calls_view', 'ai.accounting')

/** Everything the AI does for staff, one tab each; whoever may see a single part gets only that. */
export default function AssistantPage({ me, branch, params }) {
  const views = allowed(me)
  const [key, , , View] = views.find(([k]) => k === params.view) || views[0]
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-5xl space-y-4 p-3 sm:p-6">
        <h1 className="hidden text-lg font-semibold text-slate-900 sm:block">Trợ lý AI</h1>
        <nav className="-mx-3 overflow-x-auto px-3 sm:mx-0 sm:px-0" aria-label="Phần của trợ lý">
          <div className="flex w-max gap-0.5 rounded-lg border border-slate-300 bg-white p-0.5 text-sm">
            {views.map(([k, label]) => (
              <a key={k} href={`#/assistant?view=${k}`} aria-current={k === key ? 'page' : undefined}
                 className={`whitespace-nowrap rounded-md px-3 py-1.5 ${k === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>{label}</a>
            ))}
          </div>
        </nav>
        <View key={`${key}:${branch.id}`} me={me} branch={branch} params={params} />
      </div>
    </div>
  )
}

const STATUS = { refused: ['Không trả lời được', 'bg-rose-50 text-rose-700'], no_data: ['Chưa có dữ liệu', 'bg-amber-50 text-amber-800'] }

/** Questions about the spa's own figures and documents. Every answer says where it comes from (contract 4.2). */
function AskView({ branch }) {
  const [home, error, reload] = useLoad(() => api('/assistant'), [])
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState(null)
  const { busy, error: askError, run } = useAction()
  const ask = (text) => run(async () => {
    const q = text.trim()
    if (q.length < 2) return
    setQuestion(q)
    setAnswer(await api('/assistant', { method: 'POST', body: { question: q } }))
    await reload()
  })
  const older = (home?.history || []).filter((h) => h.id !== answer?.id)
  return (
    <div className="max-w-3xl space-y-4">
      <p className="text-sm text-slate-600">Hỏi về số liệu và tài liệu của cơ sở. Hỏi nối tiếp được, ví dụ «còn tháng trước thì sao?».</p>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(question) }}>
        <input className={inputClass} value={question} maxLength={1000} onChange={(e) => setQuestion(e.target.value)} placeholder="VD: Doanh thu tháng này bao nhiêu?" aria-label="Câu hỏi" />
        <Button type="submit" variant="primary" className="shrink-0" disabled={busy || question.trim().length < 2}>{busy ? 'Đang tìm…' : 'Hỏi'}</Button>
      </form>
      <ErrorBanner error={askError || error} />
      {home?.examples.length > 0 && !answer && (
        <div className="flex flex-wrap gap-2">
          {home.examples.map((e) => <button key={e} type="button" disabled={busy} onClick={() => ask(e)} className="rounded-full border border-slate-300 bg-white px-3 py-1 text-left text-sm text-slate-700 hover:bg-slate-50">{e}</button>)}
        </div>
      )}
      {answer && <Card className="p-4" aria-live="polite"><Answer a={answer} /></Card>}
      {older.length > 0 && (
        <Card className="divide-y divide-slate-100">
          <h2 className="px-4 py-3 text-sm font-semibold text-slate-900">Câu đã hỏi</h2>
          {older.map((h) => (
            <details key={h.id} className="px-4 py-3">
              <summary className="cursor-pointer text-sm text-slate-800">{h.question}<span className="text-slate-500"> · {fmtDateTime(h.created_at, branch.timezone)}</span></summary>
              <div className="mt-2"><Answer a={h} /></div>
            </details>
          ))}
        </Card>
      )}
      {home && <p className="text-xs text-slate-500">{home.ai_enabled ? 'AI bên ngoài chỉ giúp hiểu câu hỏi và nhận xét trên số tổng; tên, số điện thoại và hồ sơ khách không được gửi đi.' : 'Đang trả lời bằng dữ liệu trong hệ thống, không gửi gì ra dịch vụ AI bên ngoài.'}</p>}
    </div>
  )
}

function Answer({ a }) {
  return (
    <div className="space-y-3 text-sm">
      {STATUS[a.status] && <Badge className={STATUS[a.status][1]}>{STATUS[a.status][0]}</Badge>}
      <p className="whitespace-pre-wrap text-slate-900">{a.answer}</p>
      {a.rows?.length > 0 && (
        <dl className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {a.rows.map((r, i) => <div key={i} className="flex flex-wrap justify-between gap-x-4 px-3 py-1.5"><dt className="text-slate-600">{r.label}</dt><dd className="font-medium tabular-nums text-slate-900">{r.value}</dd></div>)}
        </dl>
      )}
      {a.sources.length > 0 && (
        <div className="text-xs text-slate-500">
          <div className="font-medium text-slate-600">Nguồn</div>
          <ul className="mt-0.5 space-y-0.5">{a.sources.map((s, i) => <li key={i}>{s.link ? <a className="text-indigo-700 hover:underline" href={`#/${s.link}`}>{s.title}</a> : <span className="text-slate-700">{s.title}</span>}{s.detail && `: ${s.detail}`}</li>)}</ul>
        </div>
      )}
    </div>
  )
}
