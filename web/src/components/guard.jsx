import { useEffect, useState } from 'react'

import { api, apiBlob, errorText, saveBlob } from '../lib/api.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from './ui.jsx'

/* Keeping customer data on the screen it belongs to. A browser cannot forbid a screenshot: lists hide the numbers, every
   look and every download is written down under the person's name, and that name is drawn over the page. */

// ---------------------------------------------------------------- one phone number at a time

/** A masked number with "Hiện số". Asking is logged; the number hides itself again after two minutes. */
export function Phone({ id, phone, className = '' }) {
  const [shown, setShown] = useState(null)
  const [error, setError] = useState(null)
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (!shown) return undefined
    const timer = setTimeout(() => setShown(null), 120000)
    return () => clearTimeout(timer)
  }, [shown])
  if (!phone) return null
  const ask = (use) => api(`/customers/${id}/phone`, { method: 'POST', params: { use } })
  const reveal = async (e) => {
    e.preventDefault(); e.stopPropagation()
    setError(null)
    try { setShown((await ask('view')).phone) } catch (err) { setError(err.status === 404 || err.status === 403 ? 'Bạn không có quyền xem số này' : errorText(err)) }
  }
  const copy = async (e) => {
    e.preventDefault(); e.stopPropagation()
    copyText(shown || phone)
    setCopied(true); setTimeout(() => setCopied(false), 1500)
    if (id) ask('copy').catch(() => {})
  }
  const number = shown || phone
  if (number.includes('*')) {
    return (
      <span className={`inline-flex flex-wrap items-center gap-x-2 ${className}`}>
        <span className="tabular-nums">{number}</span>
        {id && !error && <button type="button" onClick={reveal} className="text-indigo-700 underline-offset-2 hover:underline pointer-coarse:-my-2 pointer-coarse:py-2">Hiện số</button>}
        {error && <span className="text-rose-700">{error}</span>}
      </span>
    )
  }
  return (
    <span className={`inline-flex flex-wrap items-center gap-x-2 ${className}`}>
      <a className="tabular-nums text-indigo-700 hover:underline" href={`tel:${number}`} onClick={(e) => { e.stopPropagation(); if (id) ask('call').catch(() => {}) }}>{number}</a>
      <button type="button" onClick={copy} className="text-slate-500 hover:text-slate-800 pointer-coarse:-my-2 pointer-coarse:py-2">{copied ? 'Đã chép' : 'Chép'}</button>
    </span>
  )
}

/** navigator.clipboard is missing on a plain http address (the office network): the old way works there. */
function copyText(text) {
  if (navigator.clipboard) { navigator.clipboard.writeText(text).catch(() => {}); return }
  const box = document.createElement('textarea')
  box.value = text
  box.style.cssText = 'position:fixed;opacity:0'
  document.body.append(box)
  box.select()
  document.execCommand('copy')
  box.remove()
}

// ---------------------------------------------------------------- files taken out

let openReason = null
const askReason = (label) => new Promise((resolve) => { if (openReason) openReason({ label, resolve }); else resolve(null) })
const COMMON = ['Báo cáo cho ban điều hành', 'Gửi kế toán', 'Đối chiếu số liệu', 'Lưu trữ nội bộ']

/** Mounted once: the question every download starts with. */
export function ReasonHost() {
  const [asking, setAsking] = useState(null)
  const [text, setText] = useState('')
  useEffect(() => { openReason = (q) => { setText(''); setAsking(q) }; return () => { openReason = null } }, [])
  if (!asking) return null
  const close = (value) => { asking.resolve(value); setAsking(null) }
  const ready = text.trim().length >= 5
  return (
    <Modal title={`Tải về: ${asking.label}`} onClose={() => close(null)}
           footer={<><Button variant="ghost" onClick={() => close(null)}>Thôi</Button><Button variant="primary" disabled={!ready} onClick={() => close(text.trim())}>Tải về</Button></>}>
      <Field label="Tải tệp này để làm gì?" hint="Tên bạn, thời gian và lý do được ghi vào nhật ký, chủ spa xem được.">
        <input className={inputClass} value={text} maxLength={200} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && ready && close(text.trim())} />
      </Field>
      <div className="flex flex-wrap gap-2">
        {COMMON.map((t) => <button key={t} type="button" onClick={() => setText(t)} className="rounded-full border border-slate-300 px-3 py-1.5 text-xs text-slate-700 hover:bg-slate-50">{t}</button>)}
      </div>
    </Modal>
  )
}

/** A file the server makes: asks what for, then saves it. Does nothing when the person changes their mind. */
export async function download(path, name, label) {
  const reason = await askReason(label)
  if (reason) saveBlob(await apiBlob(path, { reason }), name)
}

/** A file made here from what is on the screen: asked for and logged just the same. */
export async function downloadHere(text, name, label, rows) {
  const reason = await askReason(label)
  if (!reason) return
  await api('/security/exports', { method: 'POST', body: { label: label.slice(0, 80), rows }, reason })
  saveBlob(new Blob([text], { type: 'text/csv;charset=utf-8' }), name)
}

// ---------------------------------------------------------------- whose screen this is

/** The person's name and the time, faint, across the whole page: a leaked picture says where it came from. */
export function Watermark({ name }) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => { const timer = setInterval(() => setNow(new Date()), 60000); return () => clearInterval(timer) }, [])
  const safe = (s) => s.replace(/[<>&"']/g, '')
  const time = now.toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', year: 'numeric' })
  const [w, h] = window.innerWidth < 700 ? [190, 130] : [300, 190]  // closer together on a phone, so a cropped picture still has one
  const tile = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="${150 - w / 2} ${100 - h / 2} ${w} ${h}"><g transform="rotate(-22 150 100)" font-family="system-ui,sans-serif" font-size="15" text-anchor="middle" fill="#0f172a" fill-opacity=".085"><text x="150" y="90">${safe(name)}</text><text x="150" y="110">${safe(time)}</text></g></svg>`
  return <div aria-hidden="true" data-watermark={name} className="pointer-events-none fixed inset-0 z-[70] print:hidden" style={{ backgroundImage: `url("data:image/svg+xml,${encodeURIComponent(tile)}")` }} />
}

// ---------------------------------------------------------------- nobody at the screen

const ACTIVE = 'spa.active'
const LOCKED = 'spa.locked'
export const freshStart = () => { localStorage.setItem(ACTIVE, String(Date.now())); localStorage.removeItem(LOCKED) }

/** True once nobody has touched any tab of the system for `minutes`. Kept in the browser: a reload does not open it. */
export function useIdleLock(minutes) {
  const [locked, setLocked] = useState(() => localStorage.getItem(LOCKED) === '1')
  useEffect(() => {
    if (!minutes) { localStorage.removeItem(LOCKED); setLocked(false); return undefined }
    if (!localStorage.getItem(ACTIVE)) freshStart()
    let last = 0
    const check = () => {
      if (Date.now() - Number(localStorage.getItem(ACTIVE)) > minutes * 60000) localStorage.setItem(LOCKED, '1')
      setLocked(localStorage.getItem(LOCKED) === '1')
    }
    const touch = () => { if (Date.now() - last < 5000 || localStorage.getItem(LOCKED) === '1') return; check(); if (localStorage.getItem(LOCKED) !== '1') { last = Date.now(); localStorage.setItem(ACTIVE, String(last)) } }
    check()
    const events = ['pointerdown', 'keydown', 'wheel', 'touchmove']
    events.forEach((e) => window.addEventListener(e, touch, { passive: true, capture: true }))
    const others = ['focus', 'storage', 'visibilitychange']
    others.forEach((e) => (e === 'visibilitychange' ? document : window).addEventListener(e, check))
    const timer = setInterval(check, 10000)
    return () => {
      events.forEach((e) => window.removeEventListener(e, touch, { capture: true }))
      others.forEach((e) => (e === 'visibilitychange' ? document : window).removeEventListener(e, check))
      clearInterval(timer)
    }
  }, [minutes])
  return [locked, () => { freshStart(); setLocked(false) }]
}

export function LockScreen({ name, minutes, onUnlock, onLogout }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError(null)
    try { await api('/auth/unlock', { method: 'POST', body: { password } }); onUnlock() } catch (err) { setError(err.code === 'wrong_password' ? 'Mật khẩu chưa đúng' : errorText(err)) } finally { setBusy(false) }
  }
  return (
    <div role="dialog" aria-modal="true" aria-label="Màn hình đã khóa" className="fixed inset-0 z-[60] flex items-start justify-center bg-slate-100 p-4 pt-[12vh] sm:items-center sm:pt-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Màn hình đã khóa</h1>
          <p className="text-sm text-slate-500">Không ai dùng trong {minutes} phút. Việc đang làm dở vẫn còn. {name && <>Nhập mật khẩu của <b>{name}</b> để mở lại.</>}</p>
        </div>
        <Field label="Mật khẩu"><input className={inputClass} type="password" autoComplete="current-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <ErrorBanner error={error} />
        <Button type="submit" variant="primary" className="w-full" disabled={busy || !password}>Mở lại</Button>
        <button type="button" onClick={onLogout} className="w-full text-center text-sm text-slate-500 hover:text-slate-800">Đăng nhập tài khoản khác</button>
      </form>
    </div>
  )
}
