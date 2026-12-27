import { useEffect, useRef, useState } from 'react'

import { api } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ConfirmDialog, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, LIVE, Td, Th, Toggle, useAction, useLoad } from '../settings/common.jsx'

const STATUS = { draft: ['Nháp', 'bg-slate-100 text-slate-700'], running: ['Đang gọi', 'bg-emerald-50 text-emerald-700'], paused: ['Tạm dừng', 'bg-amber-50 text-amber-800'], done: ['Đã xong', 'bg-slate-100 text-slate-600'] }
const CALL = { queued: 'Chờ gọi', dialing: 'Đang gọi', answered: 'Đã nghe', no_answer: 'Không nghe máy', failed: 'Lỗi gọi', skipped: 'Không gọi' }
const NEEDS_PERSON = ['reschedule', 'problem', 'interested', 'staff']

/** Calls the system makes by itself: what it says is written and approved by a person, the customer answers with a key. */
export default function AiCallsView({ me, branch }) {
  const [data, error, reload] = useLoad(() => api('/ai/calls'), [], LIVE)
  const [editing, setEditing] = useState(null)
  const [opened, setOpened] = useState(null)
  const manage = data?.can_manage
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start gap-3">
        <p className="min-w-0 flex-1 text-sm text-slate-600">Hệ thống gọi, đọc lời nhắn, khách trả lời bằng phím bấm. Ai cần gặp người thì có việc gọi lại ngay trong mục Chăm sóc.</p>
        {manage && <Button variant="primary" onClick={() => setEditing({})}>Lập đợt gọi</Button>}
      </div>
      <ErrorBanner error={error} />
      {data && !data.ready && (
        <Card className="border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <p className="font-medium">Chưa gọi thật được. Soạn và nghe thử thì được ngay.</p>
          <ul className="mt-1 space-y-0.5">{data.parts.map((p) => <li key={p.key}>{p.ok ? '✓' : '○'} {p.label}</li>)}</ul>
          {can(me, 'ai.settings') && <a className="mt-2 inline-block font-medium underline" href="#/settings/ai">Mở cài đặt</a>}
        </Card>
      )}
      {data?.campaigns.length === 0 && <Card className="p-6 text-center text-sm text-slate-600">Chưa có đợt gọi nào.{manage && ' Bắt đầu bằng đợt xác nhận lịch hẹn ngày mai: dễ làm và giảm khách quên lịch.'}</Card>}
      {data?.campaigns.map((c) => (
        <Card key={c.id} className="p-4">
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="text-left font-medium text-slate-900 hover:underline" onClick={() => setOpened(c.id)}>{c.name}</button>
            <Badge className={STATUS[c.status][1]}>{STATUS[c.status][0]}</Badge>
            {c.daily && <Badge>Hằng ngày</Badge>}
            <span className="ml-auto text-sm text-slate-500">{c.purpose_label} · {c.branch_name} · {c.start_hour}h–{c.end_hour}h</span>
          </div>
          <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-600">
            {Object.entries(CALL).filter(([k]) => c.counts[k]).map(([k, label]) => <span key={k}>{label} <b className="font-medium tabular-nums text-slate-900">{c.counts[k]}</b></span>)}
            {c.results.map((r) => <span key={r.key} className={NEEDS_PERSON.includes(r.key) ? 'text-amber-800' : ''}>{r.label} <b className="font-medium tabular-nums">{r.count}</b></span>)}
            {Object.keys(c.counts).length === 0 && <span>Chưa gọi ai.</span>}
          </div>
        </Card>
      ))}
      {editing && <Editor branch={branch} purposes={data.purposes} campaign={editing.id ? editing : null} onClose={() => setEditing(null)} onSaved={(c) => { setEditing(null); reload(); setOpened(c.id) }} />}
      {opened && <Detail id={opened} tz={branch.timezone} manage={manage} ready={data?.ready} onClose={() => { setOpened(null); reload() }} onEdit={(c) => { setOpened(null); setEditing(c) }} />}
    </div>
  )
}

function Editor({ branch, purposes, campaign, onClose, onSaved }) {
  const first = purposes[0]
  const [form, setForm] = useState(campaign ? { name: campaign.name, purpose: campaign.purpose, message: campaign.message, daily: campaign.daily, start_hour: campaign.start_hour, end_hour: campaign.end_hour, max_attempts: campaign.max_attempts }
    : { name: first.label, purpose: first.key, message: first.message, daily: true, start_hour: 9, end_hour: 17, max_attempts: 2 })
  const [trial, setTrial] = useState(null)
  const { busy, error, run } = useAction()
  const kind = purposes.find((p) => p.key === form.purpose)
  const put = (patch) => setForm((f) => ({ ...f, ...patch }))
  const choose = (key) => {
    const p = purposes.find((x) => x.key === key)
    put({ purpose: key, message: p.message, name: purposes.some((x) => x.label === form.name) ? p.label : form.name, start_hour: Math.max(form.start_hour, p.hours[0]), end_hour: Math.min(form.end_hour, p.hours[1]) })
  }
  const branchId = campaign?.branch_id || branch.id
  const save = () => run(async () => onSaved(await api(campaign ? `/ai/calls/${campaign.id}` : '/ai/calls', { method: campaign ? 'PUT' : 'POST', body: { ...form, branch_id: branchId } })))
  const listen = () => run(async () => setTrial(await api('/ai/calls/rehearse', { method: 'POST', body: { purpose: form.purpose, message: form.message, branch_id: branchId } })))
  const hours = Array.from({ length: kind.hours[1] - kind.hours[0] + 1 }, (_, i) => kind.hours[0] + i)
  if (trial) return <Rehearsal trial={trial} onClose={() => setTrial(null)} />
  return (
    <Modal wide title={campaign ? 'Sửa đợt gọi' : 'Lập đợt gọi'} onClose={onClose}
           footer={<><Button className="mr-auto" disabled={busy} onClick={listen}>Nghe thử</Button><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || form.name.trim().length < 3} onClick={save}>Lưu nháp</Button></>}>
      <Field label="Gọi để làm gì">
        <select className={inputClass} value={form.purpose} onChange={(e) => choose(e.target.value)}>{purposes.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}</select>
      </Field>
      {kind.marketing && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Đây là cuộc gọi quảng cáo: chỉ gọi khách đã đồng ý nhận, từ 8h đến 17h, mỗi khách một lần trong 24 giờ.</p>}
      <Field label="Tên đợt gọi"><input className={inputClass} maxLength={200} value={form.name} onChange={(e) => put({ name: e.target.value })} /></Field>
      <Field label="Lời nhắn" hint={`Phải nói phím 1 và phím 2 để làm gì. Chèn được: {ten}, {co_so}${form.purpose === 'confirm_booking' ? ', {gio}, {ngay}' : ''}. Câu chào "trợ lý tự động", phím 0 gặp nhân viên và phím 9 ngừng gọi luôn được thêm sẵn.`}>
        <textarea className={inputClass} rows={4} maxLength={500} value={form.message} onChange={(e) => put({ message: e.target.value })} />
      </Field>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Gọi từ"><select className={inputClass} value={form.start_hour} onChange={(e) => put({ start_hour: Number(e.target.value) })}>{hours.slice(0, -1).map((h) => <option key={h} value={h}>{h}h</option>)}</select></Field>
        <Field label="Đến"><select className={inputClass} value={form.end_hour} onChange={(e) => put({ end_hour: Number(e.target.value) })}>{hours.slice(1).map((h) => <option key={h} value={h}>{h}h</option>)}</select></Field>
        <Field label="Gọi tối đa"><select className={inputClass} value={form.max_attempts} onChange={(e) => put({ max_attempts: Number(e.target.value) })}>{[1, 2, 3].map((n) => <option key={n} value={n}>{n} lần</option>)}</select></Field>
      </div>
      <Toggle checked={form.daily} onChange={(v) => put({ daily: v })} label="Mỗi ngày tự tìm khách mới để gọi" />
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** The dialogue on screen: the browser reads it aloud, the keys answer as they would on the phone. Nobody is called. */
function Rehearsal({ trial, onClose }) {
  const [lines, setLines] = useState([{ who: 'ai', text: trial.text }])
  const [ended, setEnded] = useState(false)
  const voice = 'speechSynthesis' in window
  const say = useRef((text) => {
    if (!voice) return
    window.speechSynthesis.cancel()
    const line = new SpeechSynthesisUtterance(text)
    line.lang = 'vi-VN'
    const vi = window.speechSynthesis.getVoices().find((v) => v.lang.replace('_', '-').startsWith('vi'))
    if (vi) line.voice = vi
    window.speechSynthesis.speak(line)
  })
  useEffect(() => { say.current(trial.text); return () => { if (voice) window.speechSynthesis.cancel() } }, [trial.text, voice])
  const press = (k) => { setLines((l) => [...l, { who: 'khach', text: `Bấm phím ${k.key} (${k.label.toLowerCase()})` }, { who: 'ai', text: k.answer }]); setEnded(true); say.current(k.answer) }
  const again = () => { setLines([{ who: 'ai', text: trial.text }]); setEnded(false); say.current(trial.text) }
  return (
    <Modal title="Nghe thử cuộc gọi" onClose={onClose} footer={<><Button onClick={again}>Nghe lại từ đầu</Button><Button variant="primary" onClick={onClose}>Quay lại sửa</Button></>}>
      <div className="space-y-2 text-sm" aria-live="polite">
        {lines.map((l, i) => <p key={i} className={`w-fit max-w-[90%] rounded-2xl px-3 py-2 ${l.who === 'ai' ? 'bg-slate-100 text-slate-900' : 'ml-auto bg-indigo-600 text-white'}`}>{l.text}</p>)}
      </div>
      <div className="grid grid-cols-2 gap-2">
        {trial.keys.map((k) => <button key={k.key} type="button" disabled={ended} onClick={() => press(k)} className="flex items-center gap-3 rounded-xl border border-slate-300 px-3 py-3 text-left text-sm hover:bg-slate-50 disabled:opacity-50"><span className="text-xl font-semibold tabular-nums">{k.key}</span>{k.label}</button>)}
      </div>
      <p className="text-xs text-slate-500">Không gọi cho ai. Giọng đọc là giọng của máy này; cuộc gọi thật dùng giọng của tổng đài.</p>
    </Modal>
  )
}

function Detail({ id, tz, manage, ready, onClose, onEdit }) {
  const [c, error, reload] = useLoad(() => api(`/ai/calls/${id}`), [id], LIVE)
  const [plan, planError] = useLoad(() => (manage ? api(`/ai/calls/${id}/preview`) : Promise.resolve(null)), [id, manage])
  const [asking, setAsking] = useState(null)
  const { busy, error: actError, run } = useAction()
  const set = (status) => run(async () => { await api(`/ai/calls/${id}/status`, { method: 'POST', body: { status } }); setAsking(null); reload() })
  return (
    <>
      <Modal wide title={c?.name || 'Đợt gọi'} onClose={onClose}
             footer={manage && c && (
               <>
                 {c.status !== 'done' && <Button variant="danger" className="mr-auto" disabled={busy} onClick={() => setAsking('done')}>Kết thúc</Button>}
                 {['draft', 'paused'].includes(c.status) && <Button onClick={() => onEdit(c)}>Sửa</Button>}
                 {c.status === 'running' && <Button disabled={busy} onClick={() => set('paused')}>Tạm dừng</Button>}
                 {['draft', 'paused'].includes(c.status) && <Button variant="primary" disabled={busy || !ready} onClick={() => setAsking('running')}>Bắt đầu gọi</Button>}
               </>)}>
        <ErrorBanner error={error || planError || actError} />
        {c && (
          <>
            {plan && c.status !== 'done' && (
              <div className="rounded-xl bg-slate-50 p-3 text-sm text-slate-700">
                <p><b className="font-medium text-slate-900">{plan.people} khách</b> sẽ được gọi nếu chạy bây giờ.{plan.skipped.map((s) => ` ${s.reason}: ${s.count}.`).join('')}</p>
                <p className="mt-2 text-slate-600">“{plan.text}”</p>
              </div>
            )}
            {manage && !ready && c.status !== 'done' && <p className="text-sm text-amber-800">Chưa bắt đầu được: tổng đài chưa cài xong.</p>}
            {c.calls.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr><Th>Khách</Th><Th>Tình trạng</Th><Th>Trả lời</Th><Th>Lúc</Th></tr></thead>
                  <tbody className="divide-y divide-slate-100">
                    {c.calls.map((a) => (
                      <tr key={a.id}>
                        <Td><a className="text-indigo-700 hover:underline" href={`#/customers/${a.customer_id}`}>{a.customer_name}</a><div className="text-xs text-slate-500">{a.customer_phone}</div></Td>
                        <Td>{CALL[a.status]}{a.reason && <div className="text-xs text-slate-500">{a.reason}</div>}</Td>
                        <Td>{a.result_label && <span className={NEEDS_PERSON.includes(a.result) ? 'font-medium text-amber-800' : ''}>{a.result_label}</span>}</Td>
                        <Td className="whitespace-nowrap text-slate-600">{a.dialed_at ? fmtDateTime(a.dialed_at, tz) : ''}</Td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </Modal>
      {asking === 'running' && <ConfirmDialog title="Bắt đầu gọi khách?" confirmLabel="Bắt đầu gọi" busy={busy} onConfirm={() => set('running')} onCancel={() => setAsking(null)}>Hệ thống sẽ gọi thật cho {plan?.people ?? 0} khách, từ {c.start_hour}h đến {c.end_hour}h{c.daily ? ', và tự tìm khách mới mỗi ngày' : ''}. Tổng đài tính cước từng cuộc.</ConfirmDialog>}
      {asking === 'done' && <ConfirmDialog title="Kết thúc đợt gọi?" confirmLabel="Kết thúc" variant="danger" busy={busy} onConfirm={() => set('done')} onCancel={() => setAsking(null)}>Những khách chưa gọi sẽ không được gọi nữa. Kết quả đã có vẫn giữ.</ConfirmDialog>}
    </>
  )
}
