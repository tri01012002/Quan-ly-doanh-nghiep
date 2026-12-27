import { can, canAny } from '../../lib/labels.js'
import { Card } from '../settings/common.jsx'
import AiCallsView from './AiCallsView.jsx'
import BooksView from './BooksView.jsx'
import BriefView from './BriefView.jsx'
import ChatThread from './ChatThread.jsx'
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
export default function AssistantPage({ me, branch, params, chat }) {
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
        <View key={`${key}:${branch.id}`} me={me} branch={branch} params={params} chat={chat} />
      </div>
    </div>
  )
}

/** The same conversation as the bubble, with more room. */
function AskView({ chat }) {
  return <Card className="flex h-[calc(100dvh-13rem)] min-h-96 max-w-3xl flex-col overflow-hidden"><ChatThread chat={chat} page="assistant" autoFocus className="flex-1" /></Card>
}
