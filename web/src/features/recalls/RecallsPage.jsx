import { can } from '../../lib/labels.js'
import { useState } from 'react'

import { api } from '../../lib/api.js'
import { addDays, fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Phone } from '../../components/guard.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { dmy, Tile } from '../cashier/common.jsx'


const VIEWS = [
  ['todo', 'Cần liên hệ'], ['scheduled', 'Đã có lịch'], ['no_consent', 'Chưa đồng ý nhận liên hệ'], ['stopped', 'Ngừng liên hệ'],
]
const CALL_RESULTS = [
  ['booked', 'Khách hẹn lịch'], ['call_back', 'Hẹn gọi lại'], ['no_answer', 'Không nghe máy'],
  ['declined', 'Khách không muốn'], ['wrong_number', 'Sai số'], ['opted_out', 'Khách yêu cầu không liên hệ nữa'],
]
const DESK_RESULTS = [['told', 'Đã nhắc'], ['booked', 'Khách hẹn lịch'], ['declined', 'Khách không muốn'], ['opted_out', 'Khách yêu cầu không liên hệ nữa']]
const METHOD = { zns: 'ZNS', call: 'Gọi', desk: 'Tại quầy' }

function dueText(days) {
  if (days === 0) return 'Đến hạn hôm nay'
  return days > 0 ? `Quá hạn ${days} ngày` : `Còn ${-days} ngày`
}

export default function RecallsPage({ me, branch }) {
  const [view, setView] = useState('todo')
  const [data, error, reload] = useLoad(() => api('/recalls', { params: { branch_id: branch.id, view } }), [branch.id, view])
  const [dialog, setDialog] = useState(null)
  const [notice, setNotice] = useState(null)
  const { busy, error: actError, setError, run } = useAction()
  const tz = branch.timezone

  const send = (row) => run(async () => {
    await api('/recalls/message', { method: 'POST', body: { customer_id: row.customer_id, rule_id: row.rule_id } })
    setNotice(`Đã xếp tin ZNS nhắc ${row.full_name}.`)
    reload()
  })
  const consent = (row) => run(async () => {
    if (!window.confirm(`Ghi nhận ${row.full_name} đã đồng ý nhận tin nhắn và cuộc gọi từ phòng khám? Chỉ bấm khi chính khách đã đồng ý.`)) return
    await api(`/customers/${row.customer_id}`, { method: 'PATCH', body: { marketing_consent: true } })
    reload()
  })
  const saved = () => { setDialog(null); reload() }

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">Nhắc tái khám</h1>
          {can(me, 'recalls.configure') && <a href="#/settings/recalls" className="text-sm text-indigo-700 hover:underline">Quy tắc nhắc →</a>}
        </div>
        <Results branch={branch} />
        {data && data.rules === 0 && (
          <Card className="p-4 text-sm text-slate-700">
            Chưa có quy tắc nhắc nào (ví dụ "khám định kỳ và lấy cao răng 6 tháng").{' '}
            {can(me, 'recalls.configure') ? <a className="text-indigo-700 hover:underline" href="#/settings/recalls">Tạo ở Cấu hình → Nhắc tái khám</a> : 'Nhờ chủ phòng khám tạo ở Cấu hình.'}
          </Card>
        )}
        {data && data.rules > 0 && !data.zns_ready && (
          <p role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
            ▲ Chưa có mẫu ZNS "Nhắc tái khám" (Cấu hình → Kênh chat & ZNS): hiện chỉ gọi điện hoặc nhắc tại quầy được.
          </p>
        )}
        <div className="flex flex-wrap rounded-lg border border-slate-200 bg-white p-0.5 text-sm" role="tablist" aria-label="Danh sách">
          {VIEWS.map(([key, label]) => (
            <button key={key} type="button" role="tab" aria-selected={view === key} onClick={() => setView(key)}
                    className={`rounded-md px-3 py-1 ${view === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
              {label}{data && <span className="ml-1 tabular-nums opacity-80">({data.counts[key]})</span>}
            </button>
          ))}
        </div>
        {view === 'no_consent' && (
          <p className="text-sm text-slate-600">
            Những khách này chưa đồng ý nhận tin nhắn / cuộc gọi, nên phòng khám không chủ động liên hệ được (Nghị định 91/2020).
            Khi khách đến hoặc tự nhắn tới, hỏi khách có muốn được nhắc lịch khám định kỳ không, rồi bấm "Khách đã đồng ý".
          </p>
        )}
        <ErrorBanner error={error || actError} onClose={() => setError(null)} />
        {notice && <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{notice}</p>}
        <Card className="overflow-x-auto">
          {data?.rows.length === 0 ? (
            <p className="p-6 text-center text-sm text-slate-500">Không có khách nào trong mục này.</p>
          ) : (
            <table className="w-full text-sm">
              <thead className="bg-slate-50"><tr><Th>Khách</Th><Th>Lần trước</Th><Th>Đến hạn</Th><Th>Liên hệ gần nhất</Th><Th /></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {(data?.rows || []).map((r) => (
                  <tr key={`${r.customer_id}:${r.rule_id}`} className="align-top">
                    <Td>
                      <a className="font-medium text-indigo-700 hover:underline" href={`#/cashier/${r.customer_id}`}>{r.full_name}</a>
                      <div className="text-xs text-slate-500"><Phone id={r.customer_id} phone={r.phone} /></div>
                    </Td>
                    <Td>{r.last_service}<span className="block text-xs text-slate-500">{dmy(r.last_day)}</span></Td>
                    <Td>
                      <span className="tabular-nums">{dmy(r.due_day)}</span>
                      <span className={`block text-xs ${r.days_overdue > 0 ? 'text-rose-700' : 'text-slate-500'}`}>{dueText(r.days_overdue)}</span>
                      <span className="block text-xs text-slate-500">{r.rule_name}</span>
                    </Td>
                    <Td>
                      {r.upcoming_at ? <span className="text-emerald-700">Có lịch {fmtDateTime(r.upcoming_at, tz)}</span>
                        : r.last_contact ? (
                          <>
                            <Badge>{METHOD[r.last_contact.method]}</Badge> {r.last_contact.result_text}
                            {r.last_contact.call_back_day && <span className="text-xs"> · gọi lại {dmy(r.last_contact.call_back_day)}</span>}
                            <span className="block text-xs text-slate-500">{fmtDateTime(r.last_contact.at, tz)} · {r.last_contact.by}{r.contacts.length > 1 && ` · ${r.contacts.length} lần`}</span>
                            {r.last_contact.note && <span className="block text-xs text-slate-600">{r.last_contact.note}</span>}
                          </>
                        ) : <span className="text-slate-400">Chưa liên hệ</span>}
                    </Td>
                    <Td className="text-right">
                      <div className="flex flex-wrap justify-end gap-1">
                        {['due', 'contacted'].includes(r.state) && (
                          <>
                            {data.zns_ready && <Button className="!px-2 !py-0.5 text-xs" disabled={busy || r.sent_today || r.messages >= 3} onClick={() => send(r)}
                                                       title={r.sent_today ? 'Hôm nay đã gửi' : undefined}>Gửi ZNS</Button>}
                            <Button className="!px-2 !py-0.5 text-xs" onClick={() => setDialog({ row: r, method: 'call' })}>Ghi cuộc gọi</Button>
                          </>
                        )}
                        {r.state === 'no_consent' && <Button className="!px-2 !py-0.5 text-xs" disabled={busy} onClick={() => consent(r)}>Khách đã đồng ý</Button>}
                        {r.state !== 'scheduled' && <Button variant="ghost" className="!px-2 !py-0.5 text-xs" onClick={() => setDialog({ row: r, method: 'desk' })}>Nhắc tại quầy</Button>}
                        {r.state !== 'scheduled' && <a className="rounded-lg px-2 py-0.5 text-xs text-indigo-700 hover:bg-indigo-50" href="#/calendar">Đặt lịch</a>}
                      </div>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
        <p className="text-xs text-slate-500">
          Ngày đến hạn tính từ lần cuối khách làm dịch vụ của quy tắc; khách quay lại làm thì tự ra khỏi danh sách.
          Chỉ liên hệ khách đã đồng ý, từ {data?.send_hours?.[0] ?? 8}:00 đến {data?.send_hours?.[1] ?? 20}:00, tối đa một tin mỗi ngày.
        </p>
      </div>
      {dialog && <ContactDialog {...dialog} today={todayIn(tz)} onClose={() => setDialog(null)} onSaved={saved} />}
    </div>
  )
}

function ContactDialog({ row, method, today, onClose, onSaved }) {
  const choices = method === 'call' ? CALL_RESULTS : DESK_RESULTS
  const [result, setResult] = useState(choices[0][0])
  const [note, setNote] = useState('')
  const [day, setDay] = useState(addDays(today, 3))
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api('/recalls/contacts', { method: 'POST', body: {
      customer_id: row.customer_id, rule_id: row.rule_id, method, result, note: note.trim() || null,
      call_back_day: result === 'call_back' ? day : null,
    } })
    onSaved()
  })
  return (
    <Modal title={`${method === 'call' ? 'Cuộc gọi' : 'Nhắc tại quầy'} · ${row.full_name}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy} onClick={save}>Lưu</Button></>}>
      {method === 'call' && (
        <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
          Gọi <Phone id={row.customer_id} phone={row.phone} className="font-medium" />: nhắc {row.last_service?.toLowerCase()} lần trước ngày {dmy(row.last_day)}
          {row.suggest_service && <>, mời {row.suggest_service.toLowerCase()}</>}. Nếu khách hẹn, đặt lịch ở tab Lịch hẹn.
        </p>
      )}
      <fieldset className="space-y-1.5 text-sm">
        <legend className="mb-1 font-medium text-slate-700">Kết quả</legend>
        {choices.map(([k, label]) => (
          <label key={k} className="flex items-center gap-2"><input type="radio" name="recall-result" checked={result === k} onChange={() => setResult(k)} />{label}</label>
        ))}
      </fieldset>
      {result === 'call_back' && <Field label="Gọi lại ngày"><input type="date" className={inputClass} min={today} value={day} onChange={(e) => setDay(e.target.value)} /></Field>}
      {result === 'opted_out' && <p className="text-xs text-rose-700">Khách sẽ được đánh dấu "không liên hệ": không nhận tin nhắc, tin mời hay cuộc gọi nữa.</p>}
      <Field label="Ghi chú"><input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

function Results({ branch }) {
  const today = todayIn(branch.timezone)
  const [range, setRange] = useState('month')
  const start = range === 'month' ? `${today.slice(0, 8)}01` : addDays(today, -89)
  const [data] = useLoad(() => api('/recalls/results', { params: { branch_id: branch.id, start, end: today } }), [branch.id, start, today])
  if (!data) return null
  const pct = (v) => (v == null ? '—' : `${String(v).replace('.', ',')}%`)
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 text-sm">
        <span className="text-slate-500">Kết quả</span>
        <select className="rounded-lg border border-slate-300 px-2 py-1" value={range} onChange={(e) => setRange(e.target.value)} aria-label="Kỳ">
          <option value="month">Tháng này</option><option value="90d">90 ngày</option>
        </select>
      </div>
      <div className="grid gap-3 sm:grid-cols-4">
        <Tile label="Đến hạn 30 ngày tới" value={data.due_next_30} sub="Chưa có lịch, liên hệ được" />
        <Tile label="Đã liên hệ" value={data.reached} sub={data.by_method.map((m) => `${METHOD[m.method]} ${m.reached}`).join(' · ') || 'Chưa có'} />
        <Tile label="Đặt lịch lại" value={data.booked} sub={`${pct(data.booked_pct)} số đã liên hệ`} tone={data.booked ? 'text-emerald-700' : ''} />
        <Tile label="Đã quay lại làm" value={data.came} sub={`Doanh thu ${vnd(data.revenue_vnd)}`} />
      </div>
    </div>
  )
}
