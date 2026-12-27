import { useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, LIVE, useAction, useLoad } from '../settings/common.jsx'
import { AssignDialog } from './BriefView.jsx'

/** Work handed out from the brief: mine to do, and what I gave to others. */
export default function TasksView({ branch }) {
  const [data, error, reload] = useLoad(() => api('/ai/tasks'), [], LIVE)
  const [closing, setClosing] = useState(null)
  const [giving, setGiving] = useState(false)
  const list = (title, rows, mine) => (
    <section>
      <h2 className="mb-2 text-sm font-semibold text-slate-900">{title}</h2>
      {rows.length === 0 ? <Card className="p-4 text-sm text-slate-600">{mine ? 'Chưa có việc nào giao cho bạn.' : 'Chưa giao việc cho ai.'}</Card> : (
        <Card className="divide-y divide-slate-100">
          {rows.map((t) => (
            <div key={t.id} className="flex flex-col gap-2 p-4 text-sm sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><span className={`font-medium ${t.done_at ? 'text-slate-500 line-through' : 'text-slate-900'}`}>{t.title}</span>{t.late && <Badge className="bg-rose-50 text-rose-700">Quá hạn</Badge>}</div>
                {t.detail && <p className="mt-0.5 text-slate-600">{t.detail}</p>}
                <p className="mt-0.5 text-slate-500">{mine ? `${t.created_by} giao` : `Giao cho ${t.assigned_name}`} · hạn {t.due_on.split('-').reverse().join('/')}{t.done_at && ` · xong ${fmtDateTime(t.done_at, branch.timezone)}`}</p>
                {t.done_note && <p className="mt-0.5 text-slate-800">Kết quả: {t.done_note}</p>}
              </div>
              {!t.done_at && <div className="flex shrink-0 gap-2">{t.link && <a className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 hover:bg-slate-50" href={`#/${t.link}`}>Mở</a>}<Button variant={mine ? 'primary' : 'secondary'} onClick={() => setClosing(t)}>Đã xong</Button></div>}
            </div>
          ))}
        </Card>
      )}
    </section>
  )
  return (
    <div className="space-y-5">
      <ErrorBanner error={error} />
      {data?.can_assign && <Button variant="primary" onClick={() => setGiving(true)}>Giao việc mới</Button>}
      {data && list('Việc của tôi', data.mine, true)}
      {data?.can_assign && list('Việc đã giao', data.given, false)}
      {closing && <DoneDialog task={closing} onClose={() => setClosing(null)} onSaved={() => { setClosing(null); reload() }} />}
      {giving && <AssignDialog tz={branch.timezone} onClose={() => setGiving(false)} onSaved={() => { setGiving(false); reload() }} />}
    </div>
  )
}

function DoneDialog({ task, onClose, onSaved }) {
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => { await api(`/ai/tasks/${task.id}/done`, { method: 'POST', body: { note: note.trim() || null } }); onSaved() })
  return (
    <Modal title={task.title} onClose={onClose} footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy} onClick={save}>Đánh dấu xong</Button></>}>
      <Field label="Kết quả" hint="Người giao việc sẽ nhận được thông báo kèm dòng này."><textarea className={inputClass} rows={3} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}
