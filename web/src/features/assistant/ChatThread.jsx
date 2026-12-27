import { useCallback, useEffect, useRef, useState } from 'react'

import { api, errorText } from '../../lib/api.js'

/** One conversation with the bot, shared by the bubble and the page, so both show the same thing. The server keeps every
 *  question (AssistantQuery); what is on screen starts from those of the last hours. */
export function useAssistantChat(userId, on) {
  const cleared = `spa.bot.cleared.${userId}`
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [ai, setAi] = useState(false)
  const sending = useRef(false)
  const who = useRef(userId)

  // On a shared computer the next person must not find this one's conversation.
  useEffect(() => { who.current = userId; sending.current = false; setMessages([]); setBusy(false); setLoaded(false); setAi(false) }, [userId])

  useEffect(() => {
    if (!on || !userId || loaded) return undefined
    let live = true
    api('/assistant').then((home) => {
      if (!live) return
      const since = Math.max(Date.now() - 6 * 3600000, Number(localStorage.getItem(cleared)) || 0)
      const past = home.history.filter((h) => Date.parse(h.created_at) > since).slice(0, 10).reverse()
      setMessages((now) => [...past.flatMap((h) => [{ id: `${h.id}q`, who: 'me', text: h.question }, { id: h.id, who: 'bot', ...h }]), ...now])
      setAi(home.ai_enabled)
      setLoaded(true)
    }, () => live && setLoaded(true))
    return () => { live = false }
  }, [on, userId, loaded, cleared])

  const ask = useCallback(async (text) => {
    const question = text.trim()
    if (question.length < 2 || sending.current) return
    sending.current = true
    setBusy(true)
    const id = `m${Date.now()}`
    const asker = who.current
    setMessages((m) => [...m, { id, who: 'me', text: question }])
    try {
      const answer = await api('/assistant', { method: 'POST', body: { question } })
      if (who.current === asker) setMessages((m) => [...m, { ...answer, who: 'bot', id: answer.id }])
    } catch (err) {
      if (who.current === asker) setMessages((m) => [...m, { id: `${id}e`, who: 'bot', failed: question, answer: errorText(err), sources: [], rows: [] }])
    } finally {
      if (who.current === asker) { sending.current = false; setBusy(false) }
    }
  }, [])
  const clear = () => { localStorage.setItem(cleared, String(Date.now())); setMessages([]) }
  return { messages, busy, loaded, ai, ask, clear }
}

/** «Tên nút» in an answer stands out the way the button does on the screen. */
function Text({ children }) {
  return String(children).split(/(«[^»]+»)/).map((part, i) => (part.startsWith('«') ? <b key={i} className="font-semibold">{part.slice(1, -1)}</b> : part))
}

export default function ChatThread({ chat, page, onLink, autoFocus = false, className = '' }) {
  const { messages, busy, loaded, ai, ask } = chat
  const [text, setText] = useState('')
  const [here, setHere] = useState({ here: [], examples: [] })
  const list = useRef(null)
  const field = useRef(null)
  useEffect(() => {
    let live = true
    api('/assistant', { params: { page } }).then((h) => live && setHere(h), () => {})
    return () => { live = false }
  }, [page])
  // To the end, but never past the question just asked: a long answer is read from its first line.
  useEffect(() => {
    const box = list.current
    const asked = [...(box?.querySelectorAll('[data-me]') || [])].pop()
    if (box) box.scrollTo({ top: Math.min(box.scrollHeight, asked ? asked.offsetTop - box.offsetTop - 12 : box.scrollHeight) })
  }, [messages, busy, loaded])
  // On a phone the keyboard would cover the suggestions before anyone has read them.
  useEffect(() => { if (autoFocus && !window.matchMedia('(pointer: coarse)').matches) field.current?.focus() }, [autoFocus])
  const send = (q) => { setText(''); ask(q) }
  const onKey = (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); if (!busy) send(text) } }
  const last = messages[messages.length - 1]
  const start = [...new Set([...here.here, ...here.examples])].slice(0, 5)
  const next = messages.length === 0 ? start : last?.who === 'bot' && !busy ? last.suggestions || here.here : []
  return (
    <div className={`flex min-h-0 flex-col ${className}`}>
      <div ref={list} className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain px-4 py-4 text-sm" aria-live="polite">
        {messages.length === 0 && loaded && (
          <div className="text-slate-700">
            <p className="font-medium text-slate-900">Anh/chị cần biết gì?</p>
            <p className="mt-1">Hỏi số liệu, cách làm một việc trong phần mềm, hoặc quy định của cơ sở. Trợ lý chỉ trả lời trong phạm vi anh/chị được xem.</p>
          </div>
        )}
        {messages.map((m) => (m.who === 'me' ? (
          <p key={m.id} data-me="" className="ml-auto w-fit max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-indigo-600 px-3 py-2 text-white">{m.text}</p>
        ) : <Reply key={m.id} m={m} onLink={onLink} onRetry={() => ask(m.failed)} />))}
        {busy && <p className="w-fit rounded-2xl rounded-bl-md bg-slate-100 px-3 py-2 text-slate-600">Đang tìm…</p>}
        {next.length > 0 && (
          <div className="flex flex-wrap gap-2 pt-1">
            {next.map((q) => <button key={q} type="button" onClick={() => send(q)} className="rounded-2xl border border-indigo-200 bg-white px-3 py-1.5 text-left text-indigo-700 hover:bg-indigo-50">{q}</button>)}
          </div>
        )}
      </div>
      <form className="border-t border-slate-200 p-3" onSubmit={(e) => { e.preventDefault(); send(text) }}>
        <div className="flex items-end gap-2">
          <textarea ref={field} rows={1} value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} onKeyDown={onKey} aria-label="Câu hỏi" placeholder="Nhập câu hỏi"
                    className="max-h-28 min-h-10 w-full resize-none rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm [field-sizing:content] focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20" />
          <button type="submit" disabled={busy || text.trim().length < 2} aria-label="Gửi câu hỏi" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white hover:bg-indigo-700 disabled:bg-slate-200 disabled:text-slate-500">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
          </button>
        </div>
        <p className="mt-1.5 text-xs text-slate-500">{ai ? 'AI giúp hiểu câu hỏi; không gửi tên, số điện thoại khách ra ngoài.' : 'Trả lời từ dữ liệu trong hệ thống, không gửi ra ngoài.'} Câu hỏi được lưu lại.</p>
      </form>
    </div>
  )
}

function Reply({ m, onLink, onRetry }) {
  const rows = (m.rows || []).filter((r) => !m.answer.includes(r.value))
  return (
    <div className="w-fit max-w-[92%] space-y-2 rounded-2xl rounded-bl-md bg-slate-100 px-3 py-2 text-slate-900">
      <p className="whitespace-pre-wrap break-words"><Text>{m.answer}</Text></p>
      {rows.length > 0 && (
        <dl className="divide-y divide-slate-200 border-t border-slate-200">
          {rows.map((r, i) => <div key={i} className="flex justify-between gap-4 py-1.5"><dt className="min-w-0 text-slate-700">{r.label}</dt><dd className="text-right font-medium tabular-nums">{r.value}</dd></div>)}
        </dl>
      )}
      {m.failed && <button type="button" onClick={onRetry} className="font-medium text-indigo-700 hover:underline">Hỏi lại</button>}
      {m.sources?.some((s) => s.link) && (
        <div className="flex flex-wrap gap-x-4 gap-y-1">{m.sources.filter((s) => s.link).map((s, i) => <a key={i} href={`#/${s.link}`} onClick={onLink} className="font-medium text-indigo-700 hover:underline" title={s.detail || undefined}>{s.title}</a>)}</div>
      )}
      {m.sources?.some((s) => !s.link) && <p className="text-xs text-slate-600">Nguồn: {m.sources.filter((s) => !s.link).map((s) => s.title).join('; ')}</p>}
    </div>
  )
}
