import { useEffect, useState } from 'react'

import { api, getToken } from '../../lib/api.js'
import { addDays, fmtDateTime, todayIn } from '../../lib/time.js'
import { Badge, Button, Empty, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'

const MANAGERS = ['owner', 'manager']
export const canSeeCalls = (me) => MANAGERS.includes(me.role) || (['telesale', 'receptionist'].includes(me.role) && Boolean(me.employee_id))

const OUTCOMES = { answered: 'Nghe máy', no_answer: 'Không nghe', busy: 'Máy bận', failed: 'Lỗi gọi' }
const OUTCOME_STYLE = {
  answered: 'bg-emerald-100 text-emerald-800', no_answer: 'bg-slate-100 text-slate-600',
  busy: 'bg-amber-100 text-amber-800', failed: 'bg-rose-100 text-rose-700',
}
const CONSENT = { no_consent: 'Khách chưa đồng ý nhận liên hệ', do_not_contact: 'Khách đã yêu cầu không liên hệ' }
const RESULT = {
  met: ['Đạt', 'bg-emerald-100 text-emerald-800'], partly: ['Một phần', 'bg-amber-100 text-amber-800'],
  missed: ['Chưa làm', 'bg-rose-100 text-rose-700'], not_applicable: ['Không áp dụng', 'bg-slate-100 text-slate-500'],
  unverified: ['Không có trích dẫn', 'bg-slate-100 text-slate-500'],
}
const CALL_RESULT = { booked: 'Đã đặt lịch', callback: 'Hẹn gọi lại', not_interested: 'Không quan tâm', no_decision: 'Chưa quyết định', other: 'Khác' }
const RANGES = [['Hôm nay', 0], ['7 ngày', 6], ['30 ngày', 29]]

const secs = (s) => (s == null ? '–' : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`)
const pct = (v) => (v == null ? '–' : `${v}%`)
const scoreStyle = (v) => (v >= 80 ? 'text-emerald-700' : v >= 60 ? 'text-amber-700' : 'text-rose-700')

export default function CallsPage({ me, branch, selectedId }) {
  const today = todayIn(branch.timezone)
  const [days, setDays] = useState(6)
  const [employee, setEmployee] = useState('')
  const [outcome, setOutcome] = useState('')
  const range = { branch_id: branch.id, start_day: addDays(today, -days), end_day: today }
  const key = [branch.id, days]
  const [summary, sumError] = useLoad(() => api('/calls/summary', { params: range }), key)
  const [list, listError, reload] = useLoad(() => api('/calls', { params: { ...range, employee_id: employee, outcome } }),
    [...key, employee, outcome])
  const [setup] = useLoad(() => api('/calls/setup-status'), [])
  const manager = MANAGERS.includes(me.role)

  const open = (id) => { window.location.hash = id ? `#/calls/${id}` : '#/calls' }
  const people = summary?.employees || []

  return (
    <div className="flex h-full">
      <div className="min-w-0 flex-1 overflow-y-auto p-6">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold text-slate-900">Cuộc gọi{manager ? '' : ' của tôi'}</h1>
          <div className="flex rounded-lg border border-slate-300 bg-white p-0.5">
            {RANGES.map(([label, n]) => (
              <button key={n} type="button" onClick={() => setDays(n)}
                      className={`rounded-md px-2.5 py-1 text-sm ${days === n ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
                {label}
              </button>
            ))}
          </div>
          {setup && (!setup.stt_provider || !setup.ai_configured) && (
            <span className="text-xs text-slate-500">
              Chấm điểm đang chờ: {[!setup.stt_provider && 'chưa cấu hình chuyển giọng nói', !setup.ai_configured && 'chưa cấu hình AI'].filter(Boolean).join(', ')}.
              Cuộc gọi vẫn được thống kê; sẽ chấm khi cấu hình xong.
            </span>
          )}
        </div>
        <ErrorBanner error={sumError || listError} />

        <Card className="mb-6 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50">
              <tr>
                <Th>Nhân viên</Th><Th className="text-right">Gọi ra</Th><Th className="text-right">Nghe máy</Th>
                <Th className="text-right">Gọi đến</Th><Th className="text-right">TB nói</Th>
                <Th className="text-right">Lịch từ cuộc gọi</Th><Th className="text-right">Khách đến</Th>
                <Th className="text-right">Điểm TB</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {summary && people.length === 0 && (
                <tr><td colSpan={8} className="px-3 py-4 text-center text-slate-500">Chưa có cuộc gọi trong khoảng này.</td></tr>
              )}
              {people.map((r) => (
                <tr key={r.employee_id || 'none'} className={`cursor-pointer hover:bg-slate-50 ${employee === (r.employee_id || '') ? 'bg-indigo-50' : ''}`}
                    onClick={() => r.employee_id && setEmployee(employee === r.employee_id ? '' : r.employee_id)}>
                  <Td>
                    {r.employee_name || <span className="text-slate-500">Chưa gán nhân viên</span>}
                    {r.consent_warnings > 0 && <Badge className="ml-2 bg-amber-100 text-amber-800">{r.consent_warnings} chưa đồng ý</Badge>}
                  </Td>
                  <Td className="text-right">{r.outbound}</Td>
                  <Td className="text-right">{r.outbound_answered} <span className="text-slate-400">({pct(r.answer_rate_pct)})</span></Td>
                  <Td className="text-right">{r.inbound}</Td>
                  <Td className="text-right">{secs(r.avg_talk_seconds)}</Td>
                  <Td className="text-right font-medium">{r.bookings}</Td>
                  <Td className="text-right">{r.showed_up}</Td>
                  <Td className={`text-right font-medium ${r.avg_score_pct != null ? scoreStyle(r.avg_score_pct) : ''}`}>
                    {pct(r.avg_score_pct)}{r.scored > 0 && <span className="font-normal text-slate-400"> · {r.scored} cuộc</span>}
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <p className="-mt-4 mb-6 text-xs text-slate-500">
          "Lịch từ cuộc gọi": khách được gọi đặt lịch trong lúc gọi hoặc trong 24 giờ sau đó (không tính lịch người khác bán).
          Bấm một dòng để lọc cuộc gọi của người đó.
        </p>

        <div className="mb-2 flex items-center gap-3">
          <h2 className="font-medium text-slate-900">Danh sách</h2>
          <select className="rounded-lg border border-slate-300 px-2 py-1 text-sm" value={outcome} onChange={(e) => setOutcome(e.target.value)}
                  aria-label="Lọc kết quả">
            <option value="">Mọi kết quả</option>
            {Object.entries(OUTCOMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          {employee && <Button variant="ghost" onClick={() => setEmployee('')}>Bỏ lọc nhân viên ✕</Button>}
        </div>
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50">
              <tr><Th>Lúc</Th><Th>Chiều</Th><Th>Khách</Th><Th>Nhân viên</Th><Th>Kết quả</Th><Th className="text-right">Nói</Th><Th>Lịch</Th><Th>Điểm</Th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {list && list.length === 0 && <tr><td colSpan={8} className="px-3 py-4 text-center text-slate-500">Không có cuộc gọi.</td></tr>}
              {list?.map((c) => (
                <tr key={c.id} onClick={() => open(c.id)}
                    className={`cursor-pointer hover:bg-slate-50 ${selectedId === c.id ? 'bg-indigo-50' : ''}`}>
                  <Td className="whitespace-nowrap">{fmtDateTime(c.started_at, branch.timezone)}</Td>
                  <Td>{c.direction === 'outbound' ? '↗ Gọi ra' : '↙ Gọi đến'}</Td>
                  <Td>
                    {c.customer_name || <span className="text-slate-500">{c.customer_phone || '?'}</span>}
                    {c.consent_warning && <span className="ml-1 text-amber-600" title={CONSENT[c.consent_warning]}>⚠</span>}
                  </Td>
                  <Td>{c.employee_name || <span className="text-slate-400">{c.agent_ref || '–'}</span>}</Td>
                  <Td><Badge className={OUTCOME_STYLE[c.outcome]}>{OUTCOMES[c.outcome] || c.outcome}</Badge></Td>
                  <Td className="text-right tabular-nums">{secs(c.talk_seconds)}</Td>
                  <Td>{c.booking ? <Badge className="bg-indigo-100 text-indigo-800">Đã đặt</Badge> : ''}</Td>
                  <Td>
                    {c.score_pct != null ? <span className={`font-medium ${scoreStyle(c.score_pct)}`}>{c.score_pct}%</span>
                      : <span className="text-xs text-slate-400">{c.status_note || ''}</span>}
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
      {selectedId && (
        <aside className="w-[28rem] shrink-0 overflow-y-auto border-l border-slate-200 bg-white">
          <CallDetail key={selectedId} id={selectedId} tz={branch.timezone} manager={manager} onClose={() => open(null)} onChanged={reload} />
        </aside>
      )}
    </div>
  )
}

function CallDetail({ id, tz, manager, onClose, onChanged }) {
  const [call, error, reload] = useLoad(() => api(`/calls/${id}`), [id])
  const action = useAction()
  const rescore = () => action.run(async () => {
    await api(`/calls/${id}/rescore`, { method: 'POST' })
    reload()
    onChanged()
  })
  if (error) return <div className="p-4"><ErrorBanner error={error} /></div>
  if (!call) return <Empty>Đang tải…</Empty>
  const review = call.review
  const flags = call.flags
  return (
    <div className="space-y-5 p-5 text-sm">
      <div className="flex items-start justify-between">
        <div>
          <div className="font-semibold text-slate-900">
            {call.direction === 'outbound' ? 'Gọi ra' : 'Gọi đến'} · {call.customer_name || call.customer_phone || 'Không rõ số'}
          </div>
          <div className="text-xs text-slate-500">
            {fmtDateTime(call.started_at, tz)} · {call.employee_name || `mã ${call.agent_ref || '?'} (chưa gán nhân viên)`} · nói {secs(call.talk_seconds)}
          </div>
        </div>
        <button type="button" className="text-slate-400 hover:text-slate-600" onClick={onClose} aria-label="Đóng">✕</button>
      </div>
      {call.consent_warning && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-amber-800">
          ⚠ {CONSENT[call.consent_warning]}. Gọi tiếp thị khi khách chưa đồng ý có thể vi phạm Nghị định 91/2020.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Badge className={OUTCOME_STYLE[call.outcome]}>{OUTCOMES[call.outcome] || call.outcome}</Badge>
        {call.end_cause && <Badge>{call.end_cause}</Badge>}
        {call.booking && <Badge className="bg-indigo-100 text-indigo-800">Đặt lịch {fmtDateTime(call.booking.start_at, tz)}</Badge>}
      </div>

      {call.has_recording ? <Recording id={id} /> : call.recording_status === 'deleted' && (
        <p className="text-xs text-slate-500">Ghi âm đã xóa theo thời hạn lưu.</p>
      )}

      {flags && (
        <div className="space-y-1">
          <h3 className="font-medium text-slate-900">Kiểm tra tự động</h3>
          <Check ok={flags.recording_notice} text={flags.recording_notice ? 'Có báo cuộc gọi được ghi âm' : 'Không nghe thấy báo ghi âm'} />
          <Check ok={flags.unlisted_prices.length === 0}
                 text={flags.unlisted_prices.length ? `Giá không có trong bảng giá: ${flags.unlisted_prices.map((p) => p.toLocaleString('vi-VN') + 'đ').join(', ')}` : 'Giá nói ra đều có trong bảng giá'} />
          <Check ok={flags.promises.length === 0} text={flags.promises.length ? `Có câu hứa kết quả: "${flags.promises.join('", "')}"` : 'Không hứa kết quả điều trị'} />
        </div>
      )}

      {review ? (
        <div className="space-y-3">
          <div className="flex items-baseline justify-between">
            <h3 className="font-medium text-slate-900">Chấm theo kịch bản</h3>
            <span className={`text-2xl font-semibold ${scoreStyle(call.score_pct)}`}>{call.score_pct ?? '–'}%</span>
          </div>
          <p className="text-xs text-slate-500">
            Khách cần: {review.customer_need} · Kết quả: {CALL_RESULT[review.call_result] || review.call_result}
          </p>
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
            {review.criteria.map((c) => (
              <li key={c.key} className="px-3 py-2">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-slate-800">{c.label}</span>
                  <span className="text-xs text-slate-400">×{c.weight}</span>
                  <Badge className={`ml-auto ${RESULT[c.result]?.[1] || ''}`}>{RESULT[c.result]?.[0] || c.result}</Badge>
                </div>
                {c.evidence && c.result !== 'unverified' && <p className="mt-1 border-l-2 border-slate-300 pl-2 italic text-slate-600">"{c.evidence}"</p>}
                <p className="mt-0.5 text-xs text-slate-500">{c.comment}</p>
              </li>
            ))}
          </ul>
          {review.strengths.length > 0 && <Bullets title="Làm tốt" items={review.strengths} />}
          {review.improvements.length > 0 && <Bullets title="Nên cải thiện" items={review.improvements} />}
          <p className="text-xs text-slate-400">Chấm bởi {call.score_model} lúc {fmtDateTime(call.scored_at, tz)}. Điểm AI để tham khảo, không thay người nghe lại.</p>
        </div>
      ) : (
        <p className="rounded-lg bg-slate-50 px-3 py-2 text-slate-600">
          {call.status_note || (call.score_status === 'pending' ? 'Đang chờ chấm' : 'Chưa chấm')}
          {call.processing_note && !call.status_note && <span className="block text-xs text-slate-500">{call.processing_note}</span>}
        </p>
      )}
      <CallSummary call={call} onSaved={() => { reload(); onChanged() }} />
      {manager && (call.has_recording || call.transcript) && (
        <Button disabled={action.busy} onClick={rescore}>Chấm lại</Button>
      )}
      <ErrorBanner error={action.error} onClose={() => action.setError(null)} />

      {manager && <TranscriptBox call={call} onSaved={() => { reload(); onChanged() }} />}
      {call.transcript && (
        <details>
          <summary className="cursor-pointer font-medium text-slate-900">Bản ghi lời nói</summary>
          <p className="mt-2 whitespace-pre-wrap leading-relaxed text-slate-700">{call.transcript}</p>
          <p className="mt-1 text-xs text-slate-400">Máy chuyển giọng nói thành chữ, có thể sai từ.</p>
        </details>
      )}
    </div>
  )
}

const SUMMARY_FROM = { quotes: 'Trích nguyên câu trong bản ghi lời nói, không thêm gì. Kiểm tra và sửa lại nếu cần', ai: 'AI tóm tắt từ bản ghi, có thể sai: hãy đối chiếu và sửa', edited: 'Đã sửa lại', manual: 'Ghi tay' }

function CallSummary({ call, onSaved }) {
  const [text, setText] = useState(null)
  const { busy, error, run } = useAction()
  const save = () => run(async () => { await api(`/calls/${call.id}/summary`, { method: 'PUT', body: { summary: text } }); setText(null); onSaved() })
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between"><h3 className="font-medium text-slate-900">Tóm tắt cuộc gọi</h3>
        {text === null && <button type="button" className="text-xs text-indigo-700 hover:underline" onClick={() => setText(call.summary || '')}>{call.summary ? 'Sửa' : 'Ghi tóm tắt'}</button>}</div>
      {text === null ? <p className="whitespace-pre-wrap text-slate-700">{call.summary || 'Chưa có.'}</p> : (
        <><textarea className={inputClass} rows={4} value={text} onChange={(e) => setText(e.target.value)} maxLength={5000} aria-label="Tóm tắt" />
          <div className="flex justify-end gap-2"><Button variant="ghost" onClick={() => setText(null)}>Thôi</Button><Button variant="primary" disabled={busy} onClick={save}>Lưu</Button></div></>
      )}
      {call.summary_source && text === null && <p className="text-xs text-slate-500">{SUMMARY_FROM[call.summary_source]}{call.summary_by && `: ${call.summary_by}`}</p>}
      <ErrorBanner error={error} />
    </div>
  )
}

function TranscriptBox({ call, onSaved }) {
  const [text, setText] = useState(null)
  const { busy, error, run } = useAction()
  if (text === null) return <Button onClick={() => setText(call.transcript || '')}>{call.transcript ? 'Sửa bản ghi lời nói' : 'Nhập bản ghi lời nói'}</Button>
  return (
    <div className="space-y-1.5">
      <textarea className={inputClass} rows={8} value={text} onChange={(e) => setText(e.target.value)} maxLength={50000} aria-label="Bản ghi lời nói"
                placeholder="Gõ hoặc dán nội dung cuộc gọi" />
      <p className="text-xs text-slate-500">Lưu lại thì kết quả chấm và tóm tắt cũ bị thay bằng kết quả từ bản mới.</p>
      <div className="flex justify-end gap-2"><Button variant="ghost" onClick={() => setText(null)}>Thôi</Button>
        <Button variant="primary" disabled={busy || text.trim().length < 20} onClick={() => run(async () => { await api(`/calls/${call.id}/transcript`, { method: 'PUT', body: { transcript: text } }); setText(null); onSaved() })}>Lưu bản ghi</Button></div>
      <ErrorBanner error={error} />
    </div>
  )
}

function Check({ ok, text }) {
  return <div className={ok ? 'text-emerald-700' : 'text-rose-700'}>{ok ? '✓' : '✗'} {text}</div>
}

function Bullets({ title, items }) {
  return (
    <div>
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{title}</div>
      <ul className="ml-4 list-disc text-slate-700">{items.map((t) => <li key={t}>{t}</li>)}</ul>
    </div>
  )
}

/** The recording needs the login token, so it is fetched as a blob rather than linked. */
function Recording({ id }) {
  const [src, setSrc] = useState(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let url
    fetch(`/api/v1/calls/${id}/recording`, { headers: { Authorization: `Bearer ${getToken()}` } })
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
      .then((blob) => { url = URL.createObjectURL(blob); setSrc(url) })
      .catch(() => setFailed(true))
    return () => url && URL.revokeObjectURL(url)
  }, [id])
  if (failed) return <p className="text-xs text-rose-600">Không tải được ghi âm.</p>
  return src ? <audio controls src={src} className="w-full" aria-label="Ghi âm cuộc gọi" /> : <p className="text-xs text-slate-400">Đang tải ghi âm…</p>
}
