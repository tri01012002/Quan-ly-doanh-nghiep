import { useEffect, useMemo, useRef, useState } from 'react'

import { api, errorText, fileSize, openFile } from '../../lib/api.js'
import { ROLES } from '../../lib/labels.js'
import { PushToggle } from './push.jsx'
import { BackToList, Badge, Button, Empty, ErrorBanner, Field, inputClass, Modal, usePolling } from '../../components/ui.jsx'

const pad = (n) => String(n).padStart(2, '0')
function stamp(value) {
  const d = new Date(value)
  const now = new Date()
  const time = `${pad(d.getHours())}:${pad(d.getMinutes())}`
  if (d.toDateString() === now.toDateString()) return time
  const y = new Date(now); y.setDate(now.getDate() - 1)
  if (d.toDateString() === y.toDateString()) return `Hôm qua ${time}`
  return `${pad(d.getDate())}/${pad(d.getMonth() + 1)} ${time}`
}
const initials = (name = '') => name.split(/\s+/).filter(Boolean).slice(-2).map((w) => w[0]).join('').toUpperCase()
const PALETTE = ['bg-indigo-100 text-indigo-700', 'bg-emerald-100 text-emerald-700', 'bg-amber-100 text-amber-800',
  'bg-rose-100 text-rose-700', 'bg-sky-100 text-sky-700', 'bg-violet-100 text-violet-700']
const colorOf = (id = '') => PALETTE[[...id].reduce((a, c) => a + c.charCodeAt(0), 0) % PALETTE.length]

function Avatar({ id, name, group = false, size = 'h-9 w-9 text-xs' }) {
  return (
    <span className={`inline-flex shrink-0 items-center justify-center rounded-full font-semibold ${size} ${group ? 'bg-slate-200 text-slate-700' : colorOf(id)}`}>
      {group ? '👥' : initials(name)}
    </span>
  )
}

/** Internal chat: one-to-one and group conversations between staff accounts, with files. */
export default function ChatPage({ me, roomId }) {
  const [rooms, roomsError, reloadRooms] = usePolling(() => api('/chat/rooms'), 10000, [])
  const [filter, setFilter] = useState('')
  const [dialog, setDialog] = useState(null)   // 'direct' | 'group'
  const [error, setError] = useState(null)

  const go = (id) => { window.location.hash = `#/chat/${id}` }
  const shown = (rooms || []).filter((r) => !filter || r.title.toLowerCase().includes(filter.toLowerCase()))
  const current = rooms?.find((r) => r.id === roomId)

  return (
    <div className="flex h-full">
      <aside className={`${roomId ? 'hidden md:flex' : 'flex'} w-full shrink-0 flex-col border-r border-slate-200 bg-white md:w-80`}>
        <div className="space-y-2 border-b border-slate-200 p-3">
          <div className="flex gap-2">
            <Button variant="primary" className="flex-1" onClick={() => setDialog('direct')}>+ Nhắn tin</Button>
            <Button className="flex-1" onClick={() => setDialog('group')}>+ Nhóm mới</Button>
          </div>
          <input className={inputClass} placeholder="Tìm cuộc trò chuyện" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {roomsError && <div className="p-3"><ErrorBanner error={errorText(roomsError)} /></div>}
          {rooms && shown.length === 0 && (
            <p className="p-4 text-sm text-slate-500">
              {rooms.length ? 'Không có cuộc trò chuyện nào khớp.' : 'Chưa có cuộc trò chuyện nào. Bấm “+ Nhắn tin” để bắt đầu.'}
            </p>
          )}
          {shown.map((r) => (
            <button key={r.id} type="button" onClick={() => go(r.id)}
                    className={`flex w-full items-center gap-3 border-b border-slate-100 px-3 py-2.5 text-left hover:bg-slate-50 ${r.id === roomId ? 'bg-indigo-50' : ''}`}>
              <Avatar id={r.other_user_id || r.id} name={r.title} group={r.kind === 'group'} />
              <span className="min-w-0 flex-1">
                <span className="flex items-baseline justify-between gap-2">
                  <span className={`truncate text-sm ${r.unread ? 'font-semibold text-slate-900' : 'font-medium text-slate-800'}`}>{r.title}</span>
                  {r.last_message_at && <span className="shrink-0 text-[11px] text-slate-400">{stamp(r.last_message_at)}</span>}
                </span>
                <span className="flex items-center justify-between gap-2">
                  <span className={`truncate text-xs ${r.unread ? 'text-slate-800' : 'text-slate-500'}`}>
                    {r.preview || (r.kind === 'group' ? `${r.members.length} thành viên` : 'Chưa có tin nhắn')}
                  </span>
                  {r.unread > 0 && <span className="shrink-0 rounded-full bg-indigo-600 px-1.5 text-[11px] font-semibold text-white">{r.unread}</span>}
                </span>
              </span>
            </button>
          ))}
        </div>
        <div className="border-t border-slate-200 px-3 pt-3"><PushToggle /></div>
        <p className="p-3 text-[11px] leading-relaxed text-slate-400">
          Chỉ người trong cuộc trò chuyện đọc được tin nhắn, kể cả chủ spa cũng không xem được chat của người khác.
          Không gửi thông tin sức khỏe của khách qua chat khi không cần thiết.
        </p>
      </aside>

      <section className={`${roomId ? 'flex' : 'hidden md:flex'} min-w-0 flex-1 flex-col bg-slate-50`}>
        {roomId && <BackToList href="#/chat" className="md:hidden">Tin nhắn</BackToList>}
        <div className="min-h-0 flex-1">
        {error && <div className="p-3"><ErrorBanner error={error} onClose={() => setError(null)} /></div>}
        {roomId && current ? (
          <Conversation key={roomId} me={me} room={current} onChanged={reloadRooms} />
        ) : roomId && rooms ? (
          <Empty>Không tìm thấy cuộc trò chuyện này, hoặc bạn không còn trong nhóm.</Empty>
        ) : (
          <Empty>Chọn một cuộc trò chuyện bên trái, hoặc bấm “+ Nhắn tin”.</Empty>
        )}
        </div>
      </section>

      {dialog && (
        <NewChatDialog group={dialog === 'group'} onClose={() => setDialog(null)}
                       onDone={(room) => { setDialog(null); reloadRooms(); go(room.id) }} onError={setError} />
      )}
    </div>
  )
}

function usePeople() {
  const [people, setPeople] = useState(null)
  useEffect(() => { api('/chat/people').then(setPeople).catch(() => setPeople([])) }, [])
  return people
}

function PersonLabel({ p }) {
  return (
    <span className="min-w-0">
      <span className="block truncate text-sm font-medium text-slate-800">{p.full_name}</span>
      <span className="block truncate text-xs text-slate-500">{p.job_title || ROLES[p.role] || p.role}</span>
    </span>
  )
}

function NewChatDialog({ group, onClose, onDone, onError, exclude = [], title, submitLabel, onPick }) {
  const people = usePeople()
  const [q, setQ] = useState('')
  const [name, setName] = useState('')
  const [picked, setPicked] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const list = (people || []).filter((p) => !exclude.includes(p.user_id))
    .filter((p) => !q || `${p.full_name} ${p.job_title || ''} ${ROLES[p.role] || ''}`.toLowerCase().includes(q.toLowerCase()))

  const direct = async (p) => {
    setBusy(true)
    try { onDone(await api(`/chat/direct/${p.user_id}`, { method: 'POST' })) } catch (err) { onError(errorText(err)); onClose() }
  }
  const submit = async () => {
    setBusy(true); setError(null)
    try {
      onDone(onPick ? await onPick(picked) : await api('/chat/groups', { method: 'POST', body: { name, user_ids: picked } }))
    } catch (err) { setError(errorText(err)); setBusy(false) }
  }
  const toggle = (id) => setPicked((v) => (v.includes(id) ? v.filter((x) => x !== id) : [...v, id]))

  return (
    <Modal title={title || (group ? 'Tạo nhóm' : 'Nhắn tin cho')} onClose={onClose}
           footer={group && (
             <>
               <Button onClick={onClose}>Hủy</Button>
               <Button variant="primary" disabled={busy || !picked.length || (!onPick && !name.trim())} onClick={submit}>
                 {submitLabel || `Tạo nhóm (${picked.length + 1} người)`}
               </Button>
             </>
           )}>
      {error && <ErrorBanner error={error} />}
      {group && !onPick && (
        <Field label="Tên nhóm"><input className={inputClass} value={name} maxLength={100} placeholder="Ví dụ: Nhóm massage – trị liệu" onChange={(e) => setName(e.target.value)} /></Field>
      )}
      <input className={inputClass} placeholder="Tìm theo tên, chức vụ" value={q} onChange={(e) => setQ(e.target.value)} />
      <div className="max-h-80 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
        {people === null && <p className="p-3 text-sm text-slate-500">Đang tải…</p>}
        {people && list.length === 0 && <p className="p-3 text-sm text-slate-500">Không có ai khớp.</p>}
        {list.map((p) => (group ? (
          <label key={p.user_id} className="flex cursor-pointer items-center gap-3 px-3 py-2 hover:bg-slate-50">
            <input type="checkbox" checked={picked.includes(p.user_id)} onChange={() => toggle(p.user_id)} />
            <Avatar id={p.user_id} name={p.full_name} size="h-8 w-8 text-[11px]" />
            <PersonLabel p={p} />
          </label>
        ) : (
          <button key={p.user_id} type="button" disabled={busy} onClick={() => direct(p)}
                  className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-slate-50">
            <Avatar id={p.user_id} name={p.full_name} size="h-8 w-8 text-[11px]" />
            <PersonLabel p={p} />
          </button>
        )))}
      </div>
    </Modal>
  )
}

function Conversation({ me, room, onChanged }) {
  const [messages, setMessages] = useState(null)
  const [hasMore, setHasMore] = useState(false)
  const [otherRead, setOtherRead] = useState(null)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [settings, setSettings] = useState(false)
  const [dragging, setDragging] = useState(false)
  const list = useRef(null)
  const fileInput = useRef(null)
  const lastAt = useRef(null)
  const stick = useRef(true)

  const merge = (incoming, { prepend = false } = {}) => setMessages((old) => {
    const byId = new Map((old || []).map((m) => [m.id, m]))
    incoming.forEach((m) => byId.set(m.id, m))
    const all = [...byId.values()].sort((a, b) => Date.parse(a.created_at) - Date.parse(b.created_at))
    if (!prepend && all.length) lastAt.current = all[all.length - 1].created_at
    return all
  })

  useEffect(() => {
    let alive = true
    api(`/chat/rooms/${room.id}/messages`).then((page) => {
      if (!alive) return
      setHasMore(page.has_more); setOtherRead(page.other_read_at); merge(page.messages)
      onChanged()
    }).catch((err) => alive && setError(errorText(err)))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [room.id])

  // New messages every 4 seconds while the conversation is open.
  useEffect(() => {
    const timer = setInterval(async () => {
      if (document.hidden || !lastAt.current) return
      try {
        const page = await api(`/chat/rooms/${room.id}/messages`, { params: { after: lastAt.current } })
        setOtherRead(page.other_read_at)
        if (page.messages.length) { merge(page.messages); onChanged() }
      } catch { /* next tick */ }
    }, 4000)
    return () => clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [room.id])

  useEffect(() => {
    if (stick.current && list.current) list.current.scrollTop = list.current.scrollHeight
  }, [messages])

  const older = async () => {
    const first = messages?.[0]
    if (!first) return
    const el = list.current
    const before = el.scrollHeight
    stick.current = false
    const page = await api(`/chat/rooms/${room.id}/messages`, { params: { before: first.created_at } })
    setHasMore(page.has_more); merge(page.messages, { prepend: true })
    requestAnimationFrame(() => { el.scrollTop = el.scrollHeight - before })
  }

  const sendText = async () => {
    const body = text.trim()
    if (!body || busy) return
    setBusy(true); setError(null); stick.current = true
    try {
      merge([await api(`/chat/rooms/${room.id}/messages`, { method: 'POST', body: { body } })])
      setText(''); onChanged()
    } catch (err) { setError(errorText(err)) } finally { setBusy(false) }
  }
  const sendFiles = async (files) => {
    setBusy(true); setError(null); stick.current = true
    try {
      for (const file of files) {
        merge([await api(`/chat/rooms/${room.id}/files`, { method: 'POST', body: file, params: { name: file.name } })])
      }
      onChanged()
    } catch (err) { setError(errorText(err)) } finally { setBusy(false) }
  }
  const unsend = async (m) => {
    if (!window.confirm('Thu hồi tin nhắn này? Mọi người trong cuộc trò chuyện sẽ thấy “Tin nhắn đã thu hồi”.')) return
    try {
      await api(`/chat/messages/${m.id}`, { method: 'DELETE' })
      merge([{ ...m, deleted: true, body: null, file: null }])
    } catch (err) { setError(errorText(err)) }
  }
  const open = (file) => openFile(file, { preview: file.content_type?.startsWith('image/') || file.content_type === 'application/pdf' })
    .catch((err) => setError(errorText(err)))

  const lastMine = useMemo(() => [...(messages || [])].reverse().find((m) => m.sender_user_id === me.user_id && !m.deleted), [messages, me.user_id])
  const seen = room.kind === 'direct' && lastMine && otherRead && Date.parse(otherRead) >= Date.parse(lastMine.created_at)

  return (
    <div className="flex h-full flex-col"
         onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
         onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false) }}
         onDrop={(e) => { e.preventDefault(); setDragging(false); if (e.dataTransfer.files.length) sendFiles([...e.dataTransfer.files]) }}>
      <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-2.5">
        <Avatar id={room.other_user_id || room.id} name={room.title} group={room.kind === 'group'} />
        <div className="min-w-0 flex-1">
          <div className="truncate font-semibold text-slate-900">{room.title}</div>
          <div className="truncate text-xs text-slate-500">
            {room.kind === 'group' ? room.members.map((m) => m.full_name).join(', ') : 'Trò chuyện riêng'}
          </div>
        </div>
        {room.kind === 'group' && <Button variant="ghost" onClick={() => setSettings(true)}>Thành viên ({room.members.length})</Button>}
      </header>

      <div ref={list} className="relative min-h-0 flex-1 space-y-1 overflow-y-auto px-4 py-3"
           onScroll={(e) => { const el = e.currentTarget; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80 }}>
        {hasMore && <div className="text-center"><Button variant="ghost" onClick={older}>Xem tin cũ hơn</Button></div>}
        {messages === null && <p className="text-center text-sm text-slate-500">Đang tải…</p>}
        {messages?.length === 0 && <p className="pt-10 text-center text-sm text-slate-500">Chưa có tin nhắn. Gửi lời chào đầu tiên!</p>}
        {(messages || []).map((m, i) => {
          if (m.system) return <p key={m.id} className="py-1 text-center text-[11px] text-slate-400">{m.body} · {stamp(m.created_at)}</p>
          const mine = m.sender_user_id === me.user_id
          const prev = messages[i - 1]
          const firstOfRun = !prev || prev.system || prev.sender_user_id !== m.sender_user_id ||
            Date.parse(m.created_at) - Date.parse(prev.created_at) > 5 * 60000
          return (
            <div key={m.id} className={`group flex ${mine ? 'justify-end' : 'justify-start'} ${firstOfRun ? 'pt-2' : ''}`}>
              <div className={`max-w-[85%] sm:max-w-[70%] ${mine ? 'items-end' : 'items-start'} flex flex-col`}>
                {firstOfRun && (
                  <span className="mb-0.5 px-1 text-[11px] text-slate-400">
                    {!mine && room.kind === 'group' && <b className="font-medium text-slate-600">{m.sender_name} · </b>}{stamp(m.created_at)}
                  </span>
                )}
                <div className="flex items-center gap-1">
                  {mine && !m.deleted && (
                    <button type="button" onClick={() => unsend(m)} title="Thu hồi"
                            className="invisible text-xs text-slate-400 hover:text-rose-600 group-hover:visible pointer-coarse:visible">Thu hồi</button>
                  )}
                  <div className={`whitespace-pre-wrap break-words rounded-2xl px-3 py-2 text-sm ${m.deleted ? 'border border-dashed border-slate-300 bg-transparent italic text-slate-400'
                    : mine ? 'bg-indigo-600 text-white' : 'bg-white text-slate-800 shadow-sm ring-1 ring-slate-200'}`}>
                    {m.deleted ? 'Tin nhắn đã thu hồi' : (
                      <>
                        {m.file && (
                          <button type="button" onClick={() => open(m.file)}
                                  className={`flex items-center gap-2 rounded-lg px-2 py-1.5 text-left ${mine ? 'bg-indigo-500 hover:bg-indigo-400' : 'bg-slate-100 hover:bg-slate-200'}`}>
                            <span aria-hidden="true">📎</span>
                            <span className="min-w-0">
                              <span className="block max-w-[16rem] truncate font-medium underline-offset-2 hover:underline">{m.file.name}</span>
                              <span className={`block text-[11px] ${mine ? 'text-indigo-100' : 'text-slate-500'}`}>{fileSize(m.file.size_bytes)}</span>
                            </span>
                          </button>
                        )}
                        {m.body}
                      </>
                    )}
                  </div>
                </div>
                {seen && lastMine?.id === m.id && <span className="px-1 text-[11px] text-slate-400">Đã xem</span>}
              </div>
            </div>
          )
        })}
        {dragging && (
          <div className="pointer-events-none absolute inset-2 flex items-center justify-center rounded-xl border-2 border-dashed border-indigo-400 bg-indigo-50/80 text-sm font-medium text-indigo-700">
            Thả tệp vào đây để gửi
          </div>
        )}
      </div>

      <footer className="border-t border-slate-200 bg-white p-3">
        {error && <div className="mb-2"><ErrorBanner error={error} onClose={() => setError(null)} /></div>}
        <div className="flex items-end gap-2">
          <input ref={fileInput} type="file" multiple className="hidden"
                 onChange={(e) => { const files = [...e.target.files]; e.target.value = ''; if (files.length) sendFiles(files) }} />
          <Button variant="ghost" disabled={busy} onClick={() => fileInput.current.click()} title="Đính kèm tệp (tối đa 25 MB)" aria-label="Đính kèm tệp">📎</Button>
          <textarea rows={1} value={text} maxLength={4000} placeholder="Nhập tin nhắn · Enter để gửi, Shift+Enter xuống dòng"
                    className={`${inputClass} max-h-40 min-h-[40px] resize-none`}
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); sendText() } }} />
          <Button variant="primary" disabled={busy || !text.trim()} onClick={sendText}>Gửi</Button>
        </div>
      </footer>

      {settings && <GroupDialog me={me} room={room} onClose={() => setSettings(false)} onChanged={onChanged} />}
    </div>
  )
}

function GroupDialog({ me, room, onClose, onChanged }) {
  const admin = room.my_role === 'admin'
  const [name, setName] = useState(room.title)
  const [adding, setAdding] = useState(false)
  const [error, setError] = useState(null)
  const patch = async (body) => {
    setError(null)
    try { await api(`/chat/rooms/${room.id}`, { method: 'PATCH', body }); onChanged() } catch (err) { setError(errorText(err)) }
  }
  const leave = async () => {
    if (!window.confirm(`Rời nhóm “${room.title}”? Bạn sẽ không đọc được tin nhắn của nhóm nữa.`)) return
    try { await api(`/chat/rooms/${room.id}/leave`, { method: 'POST' }); onChanged(); window.location.hash = '#/chat' } catch (err) { setError(errorText(err)) }
  }
  return (
    <Modal title="Thành viên nhóm" onClose={onClose}
           footer={<><Button variant="danger" onClick={leave}>Rời nhóm</Button><Button onClick={onClose}>Đóng</Button></>}>
      {error && <ErrorBanner error={error} />}
      {admin && (
        <div className="flex items-end gap-2">
          <div className="flex-1"><Field label="Tên nhóm"><input className={inputClass} value={name} maxLength={100} onChange={(e) => setName(e.target.value)} /></Field></div>
          <Button disabled={!name.trim() || name === room.title} onClick={() => patch({ name })}>Đổi tên</Button>
        </div>
      )}
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
        {room.members.map((m) => (
          <li key={m.user_id} className="flex items-center gap-3 px-3 py-2">
            <Avatar id={m.user_id} name={m.full_name} size="h-8 w-8 text-[11px]" />
            <span className="flex-1 text-sm text-slate-800">{m.full_name}{m.user_id === me.user_id && ' (bạn)'}</span>
            {m.role === 'admin' && <Badge className="bg-indigo-50 text-indigo-700">Quản trị</Badge>}
            {admin && m.user_id !== me.user_id && (
              <span className="flex gap-1">
                {m.role !== 'admin' && <Button variant="ghost" className="text-xs" onClick={() => patch({ admin_user_ids: [m.user_id] })}>Cho làm quản trị</Button>}
                <Button variant="ghost" className="text-xs text-rose-600" onClick={() => patch({ remove_user_ids: [m.user_id] })}>Mời ra</Button>
              </span>
            )}
          </li>
        ))}
      </ul>
      {admin ? <Button onClick={() => setAdding(true)}>+ Thêm người</Button>
        : <p className="text-xs text-slate-500">Chỉ quản trị viên nhóm mới thêm, mời ra hay đổi tên nhóm.</p>}
      {adding && (
        <NewChatDialog group title="Thêm người vào nhóm" submitLabel="Thêm" exclude={room.members.map((m) => m.user_id)}
                       onClose={() => setAdding(false)} onError={setError}
                       onPick={(ids) => api(`/chat/rooms/${room.id}`, { method: 'PATCH', body: { add_user_ids: ids } })}
                       onDone={() => { setAdding(false); onChanged() }} />
      )}
    </Modal>
  )
}
