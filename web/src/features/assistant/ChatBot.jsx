import { useEffect, useRef, useState } from 'react'

import ChatThread from './ChatThread.jsx'

const PLACE = 'spa.bot.place'   // { side: 'left' | 'right', up: pixels from the bottom }
const HIDDEN = 'spa.bot.hidden'
// A message is typed at the bottom right of these screens: the bubble would sit on the send button. The toolbar still opens it.
const NO_BUBBLE = ['chat', 'inbox', 'ask']

export const BotIcon = ({ className = 'h-6 w-6' }) => (
  <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M12 3v3M6 6h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-6l-4 4v-4H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z" /><path d="M9 11v1.500M15 11v1.500" strokeWidth="2.2" />
  </svg>
)

const read = () => { try { return JSON.parse(localStorage.getItem(PLACE)) || {} } catch { return {} } }

/** The bubble in the corner and its window. The bubble can be dragged out of the way, or put away altogether: the button in the
 *  toolbar opens the same conversation. */
export default function ChatBot({ chat, page, open, setOpen, noCopy }) {
  const [place, setPlace] = useState(() => ({ side: 'right', up: 24, ...read() }))
  const [hidden, setHidden] = useState(() => localStorage.getItem(HIDDEN) === '1')
  const drag = useRef(null)
  const bubble = useRef(null)
  const wasOpen = useRef(false)
  useEffect(() => {
    if (!open) { if (wasOpen.current) bubble.current?.focus({ preventScroll: true }); wasOpen.current = false; return undefined }
    wasOpen.current = true
    const onKey = (e) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, setOpen])

  const down = (e) => { drag.current = { x: e.clientX, y: e.clientY, up: place.up, moved: false }; e.currentTarget.setPointerCapture?.(e.pointerId) }
  const move = (e) => {
    const d = drag.current
    if (!d || (!d.moved && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 8)) return
    d.moved = true
    setPlace({ side: e.clientX < window.innerWidth / 2 ? 'left' : 'right', up: Math.min(Math.max(d.up + d.y - e.clientY, 16), window.innerHeight - 200) })
  }
  const up = () => { if (drag.current?.moved) localStorage.setItem(PLACE, JSON.stringify(place)) }
  const click = () => { const moved = drag.current?.moved; drag.current = null; if (!moved) setOpen(true) }
  const toggleHidden = () => { localStorage.setItem(HIDDEN, hidden ? '' : '1'); setHidden(!hidden) }
  const left = place.side === 'left'
  return (
    <>
      {!open && !hidden && !NO_BUBBLE.includes(page) && (
        <button ref={bubble} type="button" aria-label="Hỏi trợ lý" title="Hỏi trợ lý. Kéo để dời chỗ." onPointerDown={down} onPointerMove={move} onPointerUp={up} onClick={click}
                style={{ '--up': `${place.up}px` }}
                className={`fixed z-30 flex h-14 w-14 touch-none items-center justify-center rounded-full bg-indigo-600 text-white shadow-lg hover:bg-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-600 print:hidden ${left ? 'left-4' : 'right-4'} bottom-[calc(var(--up)+3.75rem+env(safe-area-inset-bottom))] md:bottom-[var(--up)] ${left ? 'lg:left-56' : ''}`}>
          <BotIcon className="h-7 w-7" />
        </button>
      )}
      {open && (
        <section role="dialog" aria-label="Trợ lý" onCopy={noCopy} onCut={noCopy} className={`${noCopy ? 'no-copy' : ''} fixed inset-x-0 bottom-0 top-[max(3rem,env(safe-area-inset-top))] z-40 flex flex-col overflow-hidden rounded-t-2xl border border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl sm:inset-x-auto sm:bottom-4 sm:top-auto sm:h-[min(38rem,calc(100dvh-5.5rem))] sm:w-96 sm:rounded-2xl sm:pb-0 print:hidden ${left ? 'sm:left-4 lg:left-56' : 'sm:right-4'}`}>
          <header className="flex items-center gap-3 border-b border-slate-200 px-4 py-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-600 text-white"><BotIcon className="h-5 w-5" /></span>
            <h2 className="mr-auto font-semibold text-slate-900">Trợ lý</h2>
            {chat.messages.length > 0 && <button type="button" onClick={chat.clear} className="rounded-lg px-2 py-1.5 text-sm text-slate-600 hover:bg-slate-100">Xóa màn hình</button>}
            <button type="button" onClick={() => setOpen(false)} aria-label="Đóng trợ lý" className="-mr-2 rounded-lg p-2 text-slate-500 hover:bg-slate-100">✕</button>
          </header>
          <ChatThread chat={chat} page={page} autoFocus className="flex-1" onLink={() => { if (window.innerWidth < 640) setOpen(false) }} />
          <button type="button" onClick={toggleHidden} className="border-t border-slate-100 px-4 py-2 text-left text-xs text-slate-500 hover:text-slate-800">{hidden ? 'Hiện lại bong bóng ở góc màn hình' : 'Ẩn bong bóng, chỉ dùng nút trên thanh công cụ'}</button>
        </section>
      )}
    </>
  )
}
