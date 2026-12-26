import { useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { CHANNELS, conversationName, HANDOFF_REASONS } from '../../lib/labels.js'
import { relative } from '../../lib/time.js'
import { BackToList, Badge, Empty, ErrorBanner, usePolling } from '../../components/ui.jsx'
import ConversationView from './ConversationView.jsx'

const FILTERS = [
  { key: 'waiting', label: 'Cần xử lý', params: { status: 'open', needs_human: true } },
  { key: 'open', label: 'Đang mở', params: { status: 'open' } },
  { key: 'closed', label: 'Đã đóng', params: { status: 'closed' } },
]

export default function InboxPage({ me, branch, selectedId }) {
  const [filter, setFilter] = useState('open')
  const [channel, setChannel] = useState('')
  const params = { ...FILTERS.find((f) => f.key === filter).params, channel }
  const [items, error, reload] = usePolling(() => api('/conversations', { params }), 5000, [filter, channel])
  const [waiting] = usePolling(() => api('/conversations', { params: { status: 'open', needs_human: true } }), 5000, [])

  return (
    <div className="flex h-full">
      <aside className={`${selectedId ? 'hidden md:flex' : 'flex'} w-full shrink-0 flex-col border-r border-slate-200 bg-white md:w-[360px]`}>
        <div className="space-y-2 border-b border-slate-200 p-3">
          <div className="flex gap-1" role="tablist">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                type="button"
                role="tab"
                aria-selected={filter === f.key}
                onClick={() => setFilter(f.key)}
                className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-sm ${filter === f.key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}
              >
                {f.label}
                {f.key === 'waiting' && waiting?.length > 0 && (
                  <span className="rounded-full bg-rose-500 px-1.5 text-[11px] font-semibold text-white">{waiting.length}</span>
                )}
              </button>
            ))}
          </div>
          <select className="w-full rounded-lg border border-slate-300 px-2 py-1 text-sm" value={channel}
                  onChange={(e) => setChannel(e.target.value)} aria-label="Kênh">
            <option value="">Tất cả kênh</option>
            <option value="messenger">Messenger</option>
            <option value="zalo_oa">Zalo OA</option>
            <option value="webchat">Web chat</option>
          </select>
        </div>
        {error && <div className="p-3"><ErrorBanner error={errorText(error)} /></div>}
        <ul className="min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto">
          {items?.length === 0 && <li><Empty>Không có hội thoại nào.</Empty></li>}
          {items?.map((c) => (
            <li key={c.id}>
              <a
                href={`#/inbox/${c.id}`}
                className={`block px-3 py-2.5 hover:bg-slate-50 ${c.id === selectedId ? 'bg-indigo-50 hover:bg-indigo-50' : ''}`}
              >
                <div className="flex items-center gap-2">
                  <span className="truncate font-medium text-slate-900">{conversationName(c)}</span>
                  <Badge className={CHANNELS[c.channel]?.className}>{CHANNELS[c.channel]?.label || c.channel}</Badge>
                  <span className="ml-auto shrink-0 text-xs text-slate-400">{relative(c.last_message_at)}</span>
                </div>
                <div className="mt-0.5 truncate text-sm text-slate-500">
                  {c.last_message_sender === 'ai' && 'AI: '}
                  {c.last_message_sender === 'staff' && 'NV: '}
                  {c.last_message_text}
                </div>
                <div className="mt-1 flex gap-1.5">
                  {c.needs_human && (
                    <Badge className="bg-rose-100 text-rose-700">{HANDOFF_REASONS[c.handoff_reason] || 'Cần nhân viên'}</Badge>
                  )}
                  {c.mode === 'ai'
                    ? <Badge className="bg-indigo-50 text-indigo-700">AI đang trả lời</Badge>
                    : <Badge className="bg-amber-50 text-amber-700">Nhân viên xử lý</Badge>}
                </div>
              </a>
            </li>
          ))}
        </ul>
      </aside>
      <section className={`${selectedId ? 'flex' : 'hidden md:flex'} min-w-0 flex-1 flex-col`}>
        {selectedId && <BackToList href="#/inbox" className="md:hidden" />}
        {selectedId
          ? <div className="min-h-0 flex-1"><ConversationView key={selectedId} id={selectedId} me={me} branch={branch} onChanged={reload} /></div>
          : <Empty>Chọn một hội thoại để xem.</Empty>}
      </section>
    </div>
  )
}
