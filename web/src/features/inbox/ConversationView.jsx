import { useEffect, useRef, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { BOOKING_STATUS, CHANNELS, conversationName, HANDOFF_REASONS } from '../../lib/labels.js'
import { fmtDateTime, fmtTime, vnd, zonedParts } from '../../lib/time.js'
import { Badge, Button, Empty, ErrorBanner, usePolling } from '../../components/ui.jsx'
import MessageList from './MessageList.jsx'
import ReplyBox from './ReplyBox.jsx'

export default function ConversationView({ id, branch, onChanged }) {
  const [conversation, loadError, reload] = usePolling(() => api(`/conversations/${id}`), 3000, [id])
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const scroller = useRef(null)
  const count = conversation?.messages.length

  useEffect(() => {
    if (scroller.current) scroller.current.scrollTop = scroller.current.scrollHeight
  }, [count])

  const act = async (path, body) => {
    setBusy(true)
    setError(null)
    try {
      await api(`/conversations/${id}/${path}`, { method: 'POST', body })
      reload()
      onChanged()
      return true
    } catch (err) {
      setError(errorText(err))
      return false
    } finally {
      setBusy(false)
    }
  }

  if (!conversation) {
    return loadError ? <div className="p-4"><ErrorBanner error={errorText(loadError)} /></div> : <Empty>Đang tải…</Empty>
  }
  const tz = branch.timezone
  const human = conversation.mode === 'human'

  return (
    <div className="flex h-full">
      <div className="flex min-w-0 flex-1 flex-col bg-slate-50">
        <div className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-2.5">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h2 className="truncate font-semibold text-slate-900">{conversationName(conversation)}</h2>
              <Badge className={CHANNELS[conversation.channel]?.className}>{CHANNELS[conversation.channel]?.label}</Badge>
              {conversation.status === 'closed' && <Badge>Đã đóng</Badge>}
            </div>
            <div className="text-xs text-slate-500">
              {human ? 'Nhân viên đang xử lý, AI im lặng' : 'AI đang tự trả lời'}
              {conversation.needs_human && (
                <span className="ml-2 font-medium text-rose-600">
                  · Cần nhân viên: {HANDOFF_REASONS[conversation.handoff_reason] || 'khách đang chờ'}
                </span>
              )}
            </div>
          </div>
          <div className="ml-auto flex shrink-0 gap-2">
            {human
              ? <Button onClick={() => act('hand-back')} disabled={busy}>Trả lại cho AI</Button>
              : <Button variant="primary" onClick={() => act('take-over')} disabled={busy}>Nhận xử lý</Button>}
            {conversation.status === 'open' && <Button variant="ghost" onClick={() => act('close')} disabled={busy}>Đóng</Button>}
          </div>
        </div>
        {error && <div className="px-4 pt-3"><ErrorBanner error={error} onClose={() => setError(null)} /></div>}
        <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
          <MessageList messages={conversation.messages} tz={tz} />
        </div>
        <ReplyBox
          disabled={busy}
          hint={human ? null : 'Gửi tin sẽ chuyển hội thoại sang nhân viên xử lý (AI ngừng trả lời).'}
          onSend={(text) => act('reply', { text })}
        />
      </div>
      <aside className="hidden w-72 shrink-0 space-y-4 overflow-y-auto border-l border-slate-200 bg-white p-4 text-sm xl:block">
        <section>
          <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Khách hàng</h3>
          {conversation.customer_name
            ? <p className="text-slate-800">{conversation.customer_name}</p>
            : <p className="text-slate-500">Chưa có tên + SĐT. AI sẽ hỏi khi khách muốn đặt lịch.</p>}
        </section>
        <section>
          <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Lịch AI đã đặt</h3>
          {conversation.bookings.length === 0 && <p className="text-slate-500">Chưa có.</p>}
          <ul className="space-y-2">
            {conversation.bookings.map((b) => (
              <li key={b.id} className="rounded-lg border border-slate-200 p-2">
                <div className="font-medium text-slate-800">{b.service_name}</div>
                <div className="text-slate-600">{fmtDateTime(b.start_at, tz)} · {vnd(b.price_vnd)}</div>
                <div className="mt-1 flex items-center justify-between">
                  <Badge className={BOOKING_STATUS[b.status]?.badge}>{BOOKING_STATUS[b.status]?.label || b.status}</Badge>
                  <a className="text-xs text-indigo-600 hover:underline" href={`#/calendar?day=${zonedParts(b.start_at, tz).day}`}>
                    Xem trên lịch
                  </a>
                </div>
              </li>
            ))}
          </ul>
        </section>
        <section>
          <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Hoạt động</h3>
          <p className="text-slate-600">Tin đầu: {conversation.messages[0] && fmtDateTime(conversation.messages[0].created_at, tz)}</p>
          {conversation.last_inbound_at && <p className="text-slate-600">Khách nhắn cuối: {fmtTime(conversation.last_inbound_at, tz)}</p>}
        </section>
      </aside>
    </div>
  )
}
