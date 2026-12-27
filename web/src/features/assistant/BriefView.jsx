import { useState } from 'react'

import { api } from '../../lib/api.js'
import { ROLES } from '../../lib/labels.js'
import { addDays, fmtDay, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { metricText } from '../dashboard/common.jsx'
import { Card, useAction, useLoad } from '../settings/common.jsx'
import { AiComment } from './common.jsx'

const day = (d) => d.split('-').reverse().slice(0, 2).join('/')

function Change({ f }) {
  const n = f.unit === 'pct' ? f.change_points : f.change_pct
  if (n == null) return <span className="text-slate-500">tháng trước chưa đủ số liệu</span>
  if (n === 0) return <span className="text-slate-500">bằng tháng trước</span>
  return <span className={n > 0 ? 'text-emerald-700' : 'text-rose-700'}>{n > 0 ? '▲' : '▼'} {String(Math.abs(n)).replace('.', ',')}{f.unit === 'pct' ? ' điểm' : '%'}</span>
}

/** The owner's morning page: how it stands, where the month is heading, what waits for a decision, what to look at. */
export default function BriefView({ branch }) {
  const [b, error] = useLoad(() => api('/ai/brief'), [], { every: 300000 })
  const [giving, setGiving] = useState(null)
  const [given, setGiven] = useState(null)
  if (!b) return error ? <ErrorBanner error={error} /> : <p className="text-sm text-slate-500">Đang tổng hợp…</p>
  const f = b.forecast
  return (
    <div className="space-y-5">
      <p className="text-sm text-slate-700"><b className="font-medium">{b.scope}.</b> Hôm qua ({day(b.yesterday.day)}): doanh thu <b className="font-medium">{vnd(b.yesterday.revenue_vnd)}</b>, thực thu <b className="font-medium">{vnd(b.yesterday.collected_vnd)}</b>, {b.yesterday.served} khách đến, {b.yesterday.new_customers} khách mới.</p>
      <AiComment text={b.comment} />
      <section>
        <h2 className="mb-2 text-sm font-semibold text-slate-900">Tháng này so với {day(b.compared_with.start)}–{day(b.compared_with.end)}</h2>
        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-slate-200 bg-slate-200 lg:grid-cols-3">
          {b.figures.map((x) => (
            <a key={x.metric} href={`#/dashboard?metric=${x.metric}`} className="bg-white p-4 hover:bg-slate-50">
              <div className="text-sm text-slate-600">{x.label}</div>
              <div className="mt-1 text-lg font-semibold tabular-nums text-slate-900 sm:text-xl">{metricText(x.unit, x.value)}</div>
              <div className="mt-0.5 text-sm"><Change f={x} /></div>
            </a>
          ))}
        </div>
      </section>
      <Card className="p-4">
        <h2 className="text-sm font-semibold text-slate-900">Dự báo cuối tháng</h2>
        {f ? (
          <>
            <p className="mt-1 text-xl font-semibold tabular-nums text-slate-900">Khoảng {vnd(f.expected_vnd)}</p>
            <p className="mt-0.5 text-sm text-slate-600">Nhiều khả năng từ {vnd(f.low_vnd)} đến {vnd(f.high_vnd)}. Đã có {vnd(f.so_far_vnd)}, còn {f.days_left} ngày.</p>
            {f.target_vnd && <p className={`mt-2 text-sm font-medium ${f.gap_vnd ? 'text-rose-700' : 'text-emerald-700'}`}>{f.gap_vnd ? `Thiếu ${vnd(f.gap_vnd)} so với chỉ tiêu ${vnd(f.target_vnd)}: cần ${vnd(f.needed_per_day_vnd)} mỗi ngày.` : `Đạt chỉ tiêu ${vnd(f.target_vnd)}.`}</p>}
            <p className="mt-2 text-xs text-slate-500">Doanh thu đã có, cộng trung bình 8 tuần gần nhất của từng thứ trong tuần cho những ngày còn lại.</p>
          </>
        ) : <p className="mt-1 text-sm text-slate-600">Cần ít nhất hai tuần có doanh thu mới dự báo được.</p>}
      </Card>
      {b.decisions.length > 0 && (
        <section>
          <h2 className="mb-2 text-sm font-semibold text-slate-900">Chờ quyết định</h2>
          <div className="flex flex-wrap gap-2">{b.decisions.map((d) => <a key={d.title} href={`#/${d.link}`} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 hover:bg-slate-50">{d.title} <b className="font-semibold tabular-nums">{d.count}</b></a>)}</div>
        </section>
      )}
      <section>
        <h2 className="mb-2 text-sm font-semibold text-slate-900">Cần để ý</h2>
        {b.watch.length === 0 ? <Card className="p-4 text-sm text-slate-600">Không có điểm nào vượt ngưỡng.</Card> : (
          <Card className="divide-y divide-slate-100">
            {b.watch.map((w, i) => (
              <div key={i} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center">
                <div className="min-w-0 flex-1 text-sm">
                  <div className="flex flex-wrap items-center gap-2"><a className="font-medium text-slate-900 hover:underline" href={`#/${w.link}`}>{w.title}</a>{w.severity === 'high' && <Badge className="bg-rose-50 text-rose-700">Gấp</Badge>}</div>
                  <p className="mt-0.5 text-slate-600">{w.detail}</p>
                  <p className="mt-0.5 text-slate-800">Nên làm: {w.action}.</p>
                </div>
                {b.can_assign && (given === w.title ? <span className="shrink-0 text-sm text-emerald-700">Đã giao</span> : <Button className="shrink-0 self-start" onClick={() => setGiving(w)}>Giao việc</Button>)}
              </div>
            ))}
          </Card>
        )}
      </section>
      {giving && <AssignDialog tz={branch.timezone} preset={{ title: giving.action, detail: `${giving.title}. ${giving.detail}`, link: giving.link }} onClose={() => setGiving(null)} onSaved={() => { setGiven(giving.title); setGiving(null) }} />}
    </div>
  )
}

export function AssignDialog({ tz, preset = {}, onClose, onSaved }) {
  const [people] = useLoad(() => api('/ai/tasks/people'), [])
  const today = todayIn(tz)
  const [form, setForm] = useState({ title: preset.title || '', detail: preset.detail || '', user: '', due: addDays(today, 1) })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = () => run(async () => {
    await api('/ai/tasks', { method: 'POST', body: { title: form.title.trim(), detail: form.detail.trim() || null, link: preset.link || null, assigned_user_id: form.user, due_on: form.due } })
    onSaved()
  })
  return (
    <Modal title="Giao việc" onClose={onClose} footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.user || form.title.trim().length < 3 || !form.due} onClick={save}>Giao</Button></>}>
      <Field label="Việc cần làm"><input className={inputClass} maxLength={300} value={form.title} onChange={set('title')} /></Field>
      <Field label="Chi tiết"><textarea className={inputClass} rows={3} maxLength={1000} value={form.detail} onChange={set('detail')} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Giao cho"><select className={inputClass} value={form.user} onChange={set('user')}><option value="">Chọn người</option>{(people || []).map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name} · {ROLES[p.role] || p.role}</option>)}</select></Field>
        <Field label="Hạn" hint={form.due ? fmtDay(form.due) : ''}><input type="date" className={inputClass} min={today} value={form.due} onChange={set('due')} /></Field>
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}
