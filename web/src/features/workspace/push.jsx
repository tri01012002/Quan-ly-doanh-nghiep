import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'

// Push notifications for new chat messages (Web Push): they arrive even when the management page is closed, as long
// as the browser runs (on a phone: the app added to the home screen). Needs HTTPS, or localhost for the demo.
export const pushSupported = () => typeof window !== 'undefined' && window.isSecureContext &&
  'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window

const toKey = (b64) => {
  const raw = atob((b64 + '='.repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/'))
  return Uint8Array.from(raw, (c) => c.charCodeAt(0))
}

async function registration() {
  return navigator.serviceWorker.register('/staff-sw.js', { scope: '/' })
}

export async function currentSubscription() {
  if (!pushSupported()) return null
  const reg = await navigator.serviceWorker.getRegistration('/')
  return reg ? reg.pushManager.getSubscription() : null
}

export async function enablePush() {
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') throw new Error(permission === 'denied'
    ? 'Trình duyệt đang chặn thông báo của trang này. Bấm biểu tượng ổ khóa cạnh địa chỉ trang → Thông báo → Cho phép, rồi thử lại.'
    : 'Bạn chưa cho phép thông báo.')
  const { public_key: key } = await api('/push')
  const reg = await registration()
  await navigator.serviceWorker.ready
  let sub = await reg.pushManager.getSubscription()
  // A subscription made with another server key (the key was changed) cannot be used: replace it.
  if (sub && sub.options?.applicationServerKey) {
    const old = btoa(String.fromCharCode(...new Uint8Array(sub.options.applicationServerKey))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
    if (old !== key) { await sub.unsubscribe(); sub = null }
  }
  sub = sub || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: toKey(key) })
  const json = sub.toJSON()
  await api('/push/subscriptions', { method: 'POST', body: { endpoint: json.endpoint, p256dh: json.keys.p256dh, auth: json.keys.auth } })
}

export async function disablePush({ local = true } = {}) {
  const sub = await currentSubscription().catch(() => null)
  if (!sub) return
  await api('/push/unsubscribe', { method: 'POST', body: { endpoint: sub.endpoint } }).catch(() => {})
  if (local) await sub.unsubscribe().catch(() => {})
}

/** "Thông báo tin nhắn trên máy này": switch on / off, send a test. */
export function PushToggle({ compact = false }) {
  const [state, setState] = useState('loading')   // loading | unsupported | off | on | busy
  const [error, setError] = useState(null)
  const [note, setNote] = useState(null)

  const refresh = async () => {
    if (!pushSupported()) { setState('unsupported'); return }
    const sub = await currentSubscription().catch(() => null)
    if (!sub || Notification.permission !== 'granted') { setState('off'); return }
    const s = await api('/push', { params: { endpoint: sub.endpoint } }).catch(() => null)
    // The browser still has a subscription the server does not count for this account (another person used this
    // browser, or the push service dropped it): off until this person switches it on themself.
    setState(s && s.this_device ? 'on' : 'off')
  }
  useEffect(() => { refresh() }, [])

  const turnOn = async () => {
    setState('busy'); setError(null); setNote(null)
    try { await enablePush(); setState('on'); setNote('Đã bật. Bấm “Gửi thử” để xem thông báo.') } catch (err) { setError(err.message || errorText(err)); setState('off') }
  }
  const turnOff = async () => { setState('busy'); await disablePush(); setState('off'); setNote(null) }
  const test = async () => {
    setError(null)
    try {
      const r = await api('/push/test', { method: 'POST' })
      setNote(r.sent ? 'Đã gửi thông báo thử. Nếu không thấy, kiểm tra chế độ Không làm phiền của máy.' : 'Không gửi được: tắt rồi bật lại thông báo.')
    } catch (err) { setError(errorText(err)) }
  }

  if (state === 'unsupported') {
    return compact ? null : (
      <p className="text-[11px] text-slate-400">
        Trình duyệt này không nhận được thông báo đẩy (cần HTTPS; trên iPhone cần thêm trang vào Màn hình chính).
      </p>
    )
  }
  return (
    <div className="space-y-1 text-[12px]">
      <div className="flex items-center gap-2">
        <span className="flex-1 text-slate-600">
          🔔 Thông báo tin nhắn trên máy này: <b className={state === 'on' ? 'text-emerald-700' : 'text-slate-700'}>{state === 'on' ? 'Đang bật' : state === 'off' ? 'Đang tắt' : '…'}</b>
        </span>
        {state === 'off' && <button type="button" className="font-medium text-indigo-700 hover:underline" onClick={turnOn}>Bật</button>}
        {state === 'on' && (
          <>
            <button type="button" className="text-slate-500 hover:underline" onClick={test}>Gửi thử</button>
            <button type="button" className="text-slate-500 hover:underline" onClick={turnOff}>Tắt</button>
          </>
        )}
      </div>
      {note && <p className="text-emerald-700">{note}</p>}
      {error && <p className="text-rose-700">{error}</p>}
    </div>
  )
}
