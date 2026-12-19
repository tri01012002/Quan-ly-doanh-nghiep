import { useEffect, useState } from 'react'

import { api, errorText, setToken } from '../../lib/api.js'
import { Button, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'

/** Scan a QR code, confirm one code, then show the backup codes once. Calls onDone() after the user saved them. */
export default function MfaSetup({ onDone, onCancel }) {
  const [setup, setSetup] = useState(null)
  const [code, setCode] = useState('')
  const [codes, setCodes] = useState(null)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    api('/auth/mfa/setup', { method: 'POST' }).then(setSetup).catch((err) => setError(errorText(err)))
  }, [])

  const confirm = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const result = await api('/auth/mfa/enable', { method: 'POST', body: { code: code.trim() } })
      setToken(result.access_token) // a full session from now on
      setCodes(result.backup_codes)
    } catch (err) {
      setError(errorText(err))
      setCode('')
    } finally {
      setBusy(false)
    }
  }

  if (codes) return <BackupCodes codes={codes} saved={saved} setSaved={setSaved} onDone={onDone} />

  return (
    <form onSubmit={confirm} className="space-y-4">
      <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-600">
        <li>Cài ứng dụng xác thực trên điện thoại: Google Authenticator, Microsoft Authenticator hoặc ứng dụng tương tự.</li>
        <li>Trong ứng dụng, bấm thêm tài khoản và quét mã QR dưới đây.</li>
        <li>Nhập mã 6 số ứng dụng hiện ra để xác nhận.</li>
      </ol>
      <ErrorBanner error={error} />
      {setup ? (
        <div className="flex flex-wrap items-center gap-4">
          <img alt="Mã QR để thêm tài khoản vào ứng dụng xác thực" className="h-44 w-44 rounded-lg ring-1 ring-slate-200"
               src={`data:image/svg+xml;utf8,${encodeURIComponent(setup.qr_svg)}`} />
          <div className="min-w-0 flex-1 text-sm">
            <div className="text-slate-500">Không quét được? Nhập khóa này vào ứng dụng:</div>
            <code className="mt-1 block break-all rounded bg-slate-100 px-2 py-1 font-mono text-xs text-slate-800">
              {setup.secret.match(/.{1,4}/g).join(' ')}
            </code>
            <div className="mt-2 text-xs text-slate-500">Không chụp màn hình hay gửi khóa này cho ai.</div>
          </div>
        </div>
      ) : !error && <div className="text-sm text-slate-500">Đang tạo mã…</div>}
      <Field label="Mã 6 số trong ứng dụng">
        <input className={`${inputClass} w-40 text-center font-mono text-lg tracking-widest`} inputMode="numeric"
               autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} required />
      </Field>
      <div className="flex gap-2">
        <Button variant="primary" type="submit" disabled={busy || !setup || code.trim().length !== 6}>Bật xác thực hai lớp</Button>
        {onCancel && <Button variant="ghost" onClick={onCancel}>Để sau</Button>}
      </div>
    </form>
  )
}

export function BackupCodes({ codes, saved, setSaved, onDone }) {
  const copy = () => navigator.clipboard?.writeText(codes.join('\n'))
  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
        Đây là <b>mã dự phòng</b>, chỉ hiện <b>một lần</b>. Dùng khi mất điện thoại; mỗi mã dùng được một lần. In ra hoặc
        lưu trong trình quản lý mật khẩu, không lưu cùng điện thoại.
      </div>
      <ul className="grid grid-cols-2 gap-2 font-mono text-sm">
        {codes.map((c) => <li key={c} className="rounded bg-slate-100 px-2 py-1 text-center">{c}</li>)}
      </ul>
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={copy}>Chép</Button>
        <Button onClick={() => window.print()}>In</Button>
        <label className="ml-2 flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} /> Tôi đã cất các mã này
        </label>
        <Button variant="primary" className="ml-auto" disabled={!saved} onClick={onDone}>Xong</Button>
      </div>
    </div>
  )
}
