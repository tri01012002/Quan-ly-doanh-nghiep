import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Modal } from '../../components/ui.jsx'
import { Phone } from '../../components/guard.jsx'
import { FinishDialog } from '../care/CarePage.jsx'
import { Card, LIVE, useAction, useLoad } from '../settings/common.jsx'

const LEVEL = { hot: ['Nóng', 'bg-rose-50 text-rose-700'], warm: ['Ấm', 'bg-amber-50 text-amber-800'] }
const TASK_KIND = { missed_call: 'call_back', quote: 'consult' }

/** Whom to call first and why; one press opens what to say, another records what came of it. */
export default function SalesView({ me, branch }) {
  const [data, error, reload] = useLoad(() => api('/ai/sales/queue'), [], LIVE)
  const [open, setOpen] = useState(null)
  const [finishing, setFinishing] = useState(null)
  const { busy, error: actError, run } = useAction()
  const finish = (r) => run(async () => {
    // The result is written on a care task; a new lead or a missed call has none yet.
    const task = r.task_id ? { id: r.task_id, title: r.why[0] } : await api('/care/tasks', { method: 'POST', body: {
      customer_id: r.customer_id, kind: TASK_KIND[r.kind] || r.kind, title: `Gọi ${r.full_name}`, due_at: new Date().toISOString() } })
    setOpen(null)
    setFinishing({ ...task, customer_id: r.customer_id, customer_name: r.full_name, customer_phone: r.phone, interest: r.interest })
  })
  const canFinish = can(me, 'care.work')
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">
        Xếp theo mức gấp: gọi nhỡ, khách mới, hẹn gọi lại, báo giá chưa trả lời.
        {data?.best_time && <> Khách nghe máy nhiều nhất lúc <b className="font-medium text-slate-900">{data.best_time}</b>.</>}
      </p>
      <ErrorBanner error={error || actError} />
      {data && data.rows.length === 0 && <Card className="p-6 text-center text-sm text-slate-600">Hôm nay không còn khách nào cần gọi trước.</Card>}
      {data?.rows.length > 0 && (
        <Card className="divide-y divide-slate-100">
          {data.rows.map((r, i) => (
            <div key={r.customer_id} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center">
              <span className="hidden w-6 shrink-0 text-right text-sm tabular-nums text-slate-400 sm:block">{i + 1}</span>
              <div className="min-w-0 flex-1 text-sm">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <a className="font-medium text-slate-900 hover:underline" href={`#/${can(me, 'crm.view') ? 'crm' : 'customers'}/${r.customer_id}`}>{r.full_name}</a>
                  {LEVEL[r.level] && <Badge className={LEVEL[r.level][1]}>{LEVEL[r.level][0]}</Badge>}
                  <Phone id={r.customer_id} phone={r.phone} className="text-slate-600" />
                </div>
                <div className="mt-0.5 text-slate-600">{r.why.join(' · ')}{r.best_time && ` · hay nghe máy ${r.best_time}`}{can(me, 'care.assign') && r.assigned_name && ` · ${r.assigned_name} phụ trách`}</div>
              </div>
              <div className="flex shrink-0 gap-2">
                <Button onClick={() => setOpen(r)}>Nói gì?</Button>
                {canFinish && <Button variant="primary" disabled={busy} onClick={() => finish(r)}>Ghi kết quả</Button>}
              </div>
            </div>
          ))}
        </Card>
      )}
      {data && data.total > data.rows.length && <p className="text-xs text-slate-500">Đang hiện {data.rows.length} trong {data.total} khách.</p>}
      {open && <Script row={open} tz={branch.timezone} onClose={() => setOpen(null)} onFinish={canFinish ? () => finish(open) : null} />}
      {finishing && <FinishDialog me={me} task={finishing} tz={branch.timezone} onClose={() => { setFinishing(null); reload() }} onSaved={() => { setFinishing(null); reload() }} />}
    </div>
  )
}

function Part({ title, children }) {
  return <section><h3 className="mb-1 text-sm font-semibold text-slate-900">{title}</h3><div className="space-y-1 text-sm text-slate-800">{children}</div></section>
}

function Script({ row, tz, onClose, onFinish }) {
  const [b, error] = useLoad(() => api(`/ai/sales/customers/${row.customer_id}`, { params: { kind: row.kind } }), [row.customer_id])
  return (
    <Modal wide title={`Gọi ${row.full_name}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Đóng</Button>{onFinish && <Button variant="primary" onClick={onFinish}>Gọi xong, ghi kết quả</Button>}</>}>
      <ErrorBanner error={error} />
      {!b && !error && <p className="text-sm text-slate-500">Đang soạn…</p>}
      {b && (
        <>
          {b.stop.map((s) => <p key={s} className="rounded-lg bg-rose-50 px-3 py-2 text-sm font-medium text-rose-800">{s}</p>)}
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm"><Phone id={b.customer_id} phone={b.phone} className="text-base font-medium" />{b.facts.map((f) => <span key={f} className="text-slate-600">{f}</span>)}</div>
          {b.notes.length > 0 && <Part title="Lần trước đã nói">{b.notes.map((n, i) => <p key={i}><span className="text-slate-500">{fmtDateTime(n.at, tz)}{n.who && ` · ${n.who}`}:</span> {n.body}</p>)}</Part>}
          <div className="space-y-4 rounded-xl border border-indigo-100 bg-indigo-50/50 p-4">
            {b.notice && <Part title="Báo ghi âm"><p>{b.notice}</p></Part>}
            <Part title="Mở đầu"><p>{b.opening}</p></Part>
            <Part title="Hỏi"><ul className="list-disc space-y-1 pl-5">{b.questions.map((q) => <li key={q}>{q}</li>)}</ul></Part>
            <Part title="Mời đặt lịch"><p>{b.close}</p>
              {b.times.length > 0 && <div className="flex flex-wrap gap-2 pt-1">{b.times.map((t) => <Badge key={t.label} className="bg-white text-slate-800 ring-1 ring-slate-200">{t.label}</Badge>)}<span className="text-xs text-slate-500">còn trống cho {b.times_for}</span></div>}
            </Part>
          </div>
          {b.prices.length > 0 && <Part title="Giá đang áp dụng">{b.prices.map((p) => <p key={p.name} className="flex justify-between gap-4"><span>{p.name}</span><span className="shrink-0 tabular-nums">{p.price_varies ? 'Báo sau khi khám' : vnd(p.price_vnd)} · {p.minutes} phút</span></p>)}</Part>}
          {b.objections.length > 0 && <Part title="Khi khách từ chối">{b.objections.map((o) => <details key={o.title}><summary className="cursor-pointer">{o.title}</summary><p className="mt-1 whitespace-pre-wrap pl-4 text-slate-600">{o.body}</p></details>)}</Part>}
          <p className="text-xs text-slate-500">{b.used_ai ? 'AI viết phần mở đầu và câu hỏi từ nhu cầu của khách, không nhận tên hay số điện thoại.' : 'Soạn từ hồ sơ khách và kịch bản đã duyệt.'} Không hứa kết quả điều trị với khách.</p>
        </>
      )}
    </Modal>
  )
}
