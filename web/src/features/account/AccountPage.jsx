import { useEffect, useState } from 'react'

import { api, clearToken, errorText, setToken } from '../../lib/api.js'
import { Badge, Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import MfaSetup, { BackupCodes } from './MfaSetup.jsx'
import PhoneSection from './PhoneSection.jsx'

const fmt = (iso) => (iso ? new Date(iso).toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' }) : null)

/** Own account: password, two-step login, backup codes, sign out of every device. */
export default function AccountPage({ onLoggedOut, onChanged }) {
  const [status, setStatus] = useState(null)
  const [error, setError] = useState(null)
  const [dialog, setDialog] = useState(null) // 'setup' | 'codes' | 'disable' | 'logout'
  const [notice, setNotice] = useState(null)

  const load = () => api('/auth/security').then(setStatus).catch((err) => setError(errorText(err)))
  useEffect(() => { load() }, [])

  const close = (message) => { setDialog(null); if (message) { setNotice(message); onChanged?.() } load() }

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-2xl space-y-5 p-4 sm:p-6">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Tài khoản của tôi</h1>
          {status && <p className="text-sm text-slate-500">{status.full_name} · {status.email}</p>}
        </div>
        <ErrorBanner error={error} />
        {notice && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{notice}</div>}

        <PhoneSection />

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="font-medium text-slate-900">Đổi mật khẩu</h2>
          <p className="mb-3 text-sm text-slate-500">
            Ít nhất 10 ký tự, không dùng mật khẩu phổ biến hay giống tên. Đổi xong, các máy khác đang đăng nhập sẽ bị đăng xuất.
            {status?.password_changed_at && <> Lần đổi gần nhất: {fmt(status.password_changed_at)}.</>}
          </p>
          <PasswordForm onChanged={() => { setNotice('Đã đổi mật khẩu. Các máy khác đã bị đăng xuất.'); load() }} />
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <div className="flex items-center gap-2">
            <h2 className="font-medium text-slate-900">Xác thực hai lớp</h2>
            {status && (status.mfa_enabled
              ? <Badge className="bg-emerald-100 text-emerald-800">Đang bật</Badge>
              : <Badge className="bg-slate-100 text-slate-600">Chưa bật</Badge>)}
            {status?.mfa_required && <Badge className="bg-amber-100 text-amber-800">Bắt buộc với vai trò của bạn</Badge>}
          </div>
          <p className="mb-3 mt-1 text-sm text-slate-500">
            Ngoài mật khẩu, mỗi lần đăng nhập cần thêm mã 6 số trên điện thoại: người khác biết mật khẩu cũng không vào được.
          </p>
          {status && !status.mfa_enabled && <Button variant="primary" onClick={() => setDialog('setup')}>Bật xác thực hai lớp</Button>}
          {status?.mfa_enabled && (
            <div className="flex flex-wrap items-center gap-2">
              <span className={`text-sm ${status.backup_codes_left <= 2 ? 'text-rose-700' : 'text-slate-600'}`}>
                Còn {status.backup_codes_left} mã dự phòng
              </span>
              <Button onClick={() => setDialog('codes')}>Tạo mã dự phòng mới</Button>
              {!status.mfa_required && <Button variant="danger" onClick={() => setDialog('disable')}>Tắt</Button>}
            </div>
          )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="font-medium text-slate-900">Đăng xuất mọi thiết bị</h2>
          <p className="mb-3 text-sm text-slate-500">
            Dùng khi quên đăng xuất ở máy lạ, mất điện thoại hay nghi ai đó biết mật khẩu (nên đổi mật khẩu luôn).
          </p>
          <Button variant="danger" onClick={() => setDialog('logout')}>Đăng xuất mọi thiết bị</Button>
        </section>
      </div>

      {dialog === 'setup' && (
        <Modal title="Bật xác thực hai lớp" onClose={() => close()}>
          <MfaSetup onDone={() => close('Đã bật xác thực hai lớp.')} onCancel={() => close()} />
        </Modal>
      )}
      {dialog === 'codes' && <NewCodesDialog onClose={close} />}
      {dialog === 'disable' && <DisableDialog onClose={close} />}
      {dialog === 'logout' && (
        <LogoutAllDialog onClose={() => setDialog(null)} onDone={() => { clearToken(); onLoggedOut() }} />
      )}
    </div>
  )
}

function PasswordForm({ onChanged }) {
  const [form, setForm] = useState({ current: '', next: '', again: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const mismatch = form.again && form.next !== form.again
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const result = await api('/auth/password', { method: 'POST', body: { current_password: form.current, new_password: form.next } })
      setToken(result.access_token) // this device stays signed in
      setForm({ current: '', next: '', again: '' })
      onChanged()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={submit} className="space-y-3">
      <Field label="Mật khẩu hiện tại">
        <input className={inputClass} type="password" autoComplete="current-password" value={form.current} onChange={set('current')} required />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Mật khẩu mới" hint={form.next && form.next.length < 10 ? `Còn thiếu ${10 - form.next.length} ký tự` : null}>
          <input className={inputClass} type="password" autoComplete="new-password" value={form.next} onChange={set('next')} required />
        </Field>
        <Field label="Nhập lại mật khẩu mới" hint={mismatch ? 'Chưa khớp' : null}>
          <input className={inputClass} type="password" autoComplete="new-password" value={form.again} onChange={set('again')} required />
        </Field>
      </div>
      <ErrorBanner error={error} />
      <Button variant="primary" type="submit" disabled={busy || form.next.length < 10 || form.next !== form.again}>Đổi mật khẩu</Button>
    </form>
  )
}

function CodeInput({ value, onChange }) {
  return (
    <input className={`${inputClass} w-40 text-center font-mono text-lg tracking-widest`} inputMode="numeric"
           autoComplete="one-time-code" maxLength={6} value={value} onChange={(e) => onChange(e.target.value)} />
  )
}

function NewCodesDialog({ onClose }) {
  const [code, setCode] = useState('')
  const [codes, setCodes] = useState(null)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState(null)
  const make = async () => {
    setError(null)
    try {
      setCodes((await api('/auth/mfa/backup-codes', { method: 'POST', body: { code: code.trim() } })).backup_codes)
    } catch (err) {
      setError(errorText(err))
    }
  }
  return (
    <Modal title="Mã dự phòng mới" onClose={() => onClose(codes ? 'Đã tạo mã dự phòng mới; mã cũ không dùng được nữa.' : null)}>
      {codes ? <BackupCodes codes={codes} saved={saved} setSaved={setSaved}
                            onDone={() => onClose('Đã tạo mã dự phòng mới; mã cũ không dùng được nữa.')} /> : (
        <>
          <p className="text-sm text-slate-600">Các mã dự phòng cũ sẽ không dùng được nữa. Nhập mã 6 số trong ứng dụng để tiếp tục.</p>
          <Field label="Mã trong ứng dụng"><CodeInput value={code} onChange={setCode} /></Field>
          <ErrorBanner error={error} />
          <Button variant="primary" disabled={code.trim().length !== 6} onClick={make}>Tạo mã mới</Button>
        </>
      )}
    </Modal>
  )
}

function DisableDialog({ onClose }) {
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [error, setError] = useState(null)
  const submit = async () => {
    setError(null)
    try {
      await api('/auth/mfa/disable', { method: 'POST', body: { password, code: code.trim() } })
      onClose('Đã tắt xác thực hai lớp.')
    } catch (err) {
      setError(errorText(err))
    }
  }
  return (
    <Modal title="Tắt xác thực hai lớp" onClose={() => onClose()}
           footer={<><Button variant="ghost" onClick={() => onClose()}>Hủy</Button>
             <Button variant="danger" disabled={!password || code.trim().length < 6} onClick={submit}>Tắt</Button></>}>
      <p className="text-sm text-slate-600">Tắt đi thì chỉ cần mật khẩu là đăng nhập được, kém an toàn hơn.</p>
      <Field label="Mật khẩu"><input className={inputClass} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
      <Field label="Mã trong ứng dụng"><CodeInput value={code} onChange={setCode} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

function LogoutAllDialog({ onClose, onDone }) {
  const [error, setError] = useState(null)
  const submit = async () => {
    try {
      await api('/auth/logout-all', { method: 'POST' })
      onDone()
    } catch (err) {
      setError(errorText(err))
    }
  }
  return (
    <Modal title="Đăng xuất mọi thiết bị" onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Hủy</Button><Button variant="danger" onClick={submit}>Đăng xuất tất cả</Button></>}>
      <p className="text-sm text-slate-600">Mọi máy đang đăng nhập tài khoản này, kể cả máy này, sẽ phải đăng nhập lại.</p>
      <ErrorBanner error={error} />
    </Modal>
  )
}
