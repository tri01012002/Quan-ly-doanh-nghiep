// Adapted from the interview UI's transcript MessageList. Messages are rendered as plain text:
// customer messages come from the internet and must never be injected as HTML.
import { useState } from 'react'

import { HANDOFF_REASONS } from '../../lib/labels.js'
import { fmtTime } from '../../lib/time.js'

const ACTION_LABELS = {
  search_services: 'Tra bảng giá',
  search_knowledge: 'Tra tri thức',
  find_slots: 'Tìm giờ trống',
  save_contact: 'Lưu liên hệ',
  hold_slot: 'Giữ chỗ',
  confirm_booking: 'Xác nhận lịch',
  cancel_hold: 'Bỏ giữ chỗ',
  handoff: 'Chuyển nhân viên',
  reply: 'Trả lời',
}

function AiTrace({ meta }) {
  const [open, setOpen] = useState(false)
  const trace = meta?.trace || []
  if (!trace.length && !meta?.handoff) return null
  return (
    <div className="mt-1 text-[11px] text-slate-500">
      <button type="button" className="hover:text-slate-700" onClick={() => setOpen(!open)}>
        {open ? '▾' : '▸'} AI đã làm gì
      </button>
      {open && (
        <ol className="mt-1 space-y-0.5 rounded-md bg-white/70 p-2 ring-1 ring-slate-200">
          {trace.map((step, i) => (
            <li key={i}>
              {ACTION_LABELS[step.action] || step.action || step.error}
              {step.ok === false && <span className="text-rose-600"> · lỗi</span>}
              {step.problems?.length > 0 && <span className="text-rose-600"> · bị chặn: {step.problems.join('; ')}</span>}
            </li>
          ))}
          {meta?.handoff && <li className="text-rose-600">→ Chuyển nhân viên: {HANDOFF_REASONS[meta.handoff] || meta.handoff}</li>}
        </ol>
      )}
    </div>
  )
}

const DELIVERY = { pending: 'Đang gửi…', failed: 'Gửi lỗi' }

export default function MessageList({ messages, tz }) {
  return (
    <div className="space-y-3">
      {messages.map((m) => {
        const customer = m.direction === 'in'
        const who = customer ? 'Khách' : m.sender_type === 'ai' ? 'AI' : m.sender_type === 'staff' ? 'Nhân viên' : 'Hệ thống'
        return (
          <div key={m.id} className={`flex items-start gap-2 ${customer ? '' : 'flex-row-reverse'}`}>
            <div
              className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[11px] font-bold text-white ${customer ? 'bg-slate-400' : m.sender_type === 'ai' ? 'bg-indigo-600' : 'bg-emerald-600'}`}
              aria-hidden="true"
            >
              {customer ? 'KH' : m.sender_type === 'ai' ? 'AI' : 'NV'}
            </div>
            <div className={`max-w-[75%] ${customer ? '' : 'text-right'}`}>
              <div
                className={`inline-block whitespace-pre-wrap break-words rounded-2xl px-3 py-2 text-left text-sm leading-relaxed ${customer ? 'rounded-tl-sm bg-white ring-1 ring-slate-200' : m.sender_type === 'ai' ? 'rounded-tr-sm bg-indigo-50 ring-1 ring-indigo-100' : 'rounded-tr-sm bg-emerald-50 ring-1 ring-emerald-100'}`}
              >
                {m.text}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-400">
                {who} · {fmtTime(m.created_at, tz)}
                {DELIVERY[m.delivery_status] && (
                  <span className={m.delivery_status === 'failed' ? 'text-rose-600' : ''}> · {DELIVERY[m.delivery_status]}</span>
                )}
              </div>
              {m.sender_type === 'ai' && <AiTrace meta={m.meta} />}
            </div>
          </div>
        )
      })}
    </div>
  )
}
