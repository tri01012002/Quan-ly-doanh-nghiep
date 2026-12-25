import { useEffect, useRef, useState } from 'react'

import { api } from '../../lib/api.js'
import { relative } from '../../lib/time.js'
import { usePolling } from '../../components/ui.jsx'

const KIND_DOT = {
  new_booking: 'bg-indigo-500', assigned: 'bg-emerald-500', changed: 'bg-amber-500', taken_away: 'bg-slate-400',
  cancelled: 'bg-rose-500', to_assign: 'bg-violet-500', customer_change: 'bg-amber-500', automation: 'bg-sky-500',
  lead_assigned: 'bg-emerald-500', care_due: 'bg-amber-500', care_escalated: 'bg-rose-500', approval: 'bg-violet-500',
  content: 'bg-indigo-500', comment: 'bg-sky-500', security: 'bg-rose-500',
}

const ago = (value) => { const r = relative(value); return r === 'vừa xong' ? r : `${r} trước` }

/** The bell in the header: bookings, work to assign, care tasks, things to approve, alerts. Checks every 30 seconds;
 *  with the browser's permission, also pops a notification on the computer or phone. */
export default function NotificationBell() {
  const [open, setOpen] = useState(false)
  const [data, , reload] = usePolling(() => api('/notifications'), 30000, [])
  const seen = useRef(null)
  const box = useRef(null)
  const [permission, setPermission] = useState(() => (typeof Notification === 'undefined' ? 'unsupported' : Notification.permission))

  // Pop a system notification for what arrived since the last check (not for what was there on load).
  useEffect(() => {
    if (!data) return
    const ids = new Set(data.items.map((n) => n.id))
    if (seen.current && permission === 'granted') {
      data.items.filter((n) => !n.read_at && !seen.current.has(n.id)).slice(0, 3).forEach((n) => {
        try { new Notification(n.title, { body: n.body || '', tag: n.id, icon: '/app-icon-192.png' }) } catch { /* not allowed here */ }
      })
    }
    seen.current = ids
  }, [data, permission])

  useEffect(() => {
    if (!open) return undefined
    reload()  // fresh when opened, not up to 30 seconds old
    const onDown = (e) => { if (!box.current?.contains(e.target)) setOpen(false) }
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('mousedown', onDown)
    window.addEventListener('keydown', onKey)
    return () => { window.removeEventListener('mousedown', onDown); window.removeEventListener('keydown', onKey) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open])

  const markRead = async (ids) => { await api('/notifications/read', { method: 'POST', body: { ids } }).catch(() => {}); reload() }
  const openItem = (n) => {
    if (!n.read_at) markRead([n.id])
    setOpen(false)
    if (n.booking_day) window.location.hash = `#/calendar?day=${n.booking_day}&booking=${n.booking_id}`
    else if (n.link) window.location.hash = `#/${n.link}`
  }
  const askPermission = async () => setPermission(await Notification.requestPermission())
  const unread = data?.unread || 0

  return (
    <div className="relative" ref={box}>
      <button type="button" onClick={() => setOpen((v) => !v)} aria-label={`Thông báo${unread ? `, ${unread} chưa đọc` : ''}`}
              className="relative rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 min-w-[18px] rounded-full bg-rose-600 px-1 text-center text-[11px] font-semibold leading-[18px] text-white">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 top-10 z-50 w-96 max-w-[calc(100vw-1rem)] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl" role="dialog" aria-label="Thông báo">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
            <span className="font-semibold text-slate-900">Thông báo</span>
            {unread > 0 && <button type="button" className="text-xs text-indigo-600 hover:underline" onClick={() => markRead(null)}>Đánh dấu đã đọc hết</button>}
          </div>
          {permission === 'default' && (
            <button type="button" onClick={askPermission} className="block w-full bg-indigo-50 px-4 py-2 text-left text-xs text-indigo-800 hover:bg-indigo-100">
              Bật thông báo trên máy này: có lịch mới là máy báo ngay, kể cả khi đang mở trang khác →
            </button>
          )}
          <ul className="max-h-[60vh] divide-y divide-slate-100 overflow-y-auto">
            {!data?.items.length && <li className="px-4 py-6 text-center text-sm text-slate-500">Chưa có thông báo nào.</li>}
            {data?.items.map((n) => (
              <li key={n.id}>
                <button type="button" onClick={() => openItem(n)} className={`flex w-full gap-3 px-4 py-2.5 text-left hover:bg-slate-50 ${n.read_at ? '' : 'bg-indigo-50/40'}`}>
                  <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${n.read_at ? 'bg-slate-200' : KIND_DOT[n.kind] || 'bg-indigo-500'}`} />
                  <span className="min-w-0 flex-1">
                    <span className={`block text-sm ${n.read_at ? 'text-slate-600' : 'font-medium text-slate-900'}`}>{n.title}</span>
                    {n.body && <span className="block truncate text-xs text-slate-500" title={n.body}>{n.body}</span>}
                    <span className="block text-[11px] text-slate-400">{ago(n.created_at)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
