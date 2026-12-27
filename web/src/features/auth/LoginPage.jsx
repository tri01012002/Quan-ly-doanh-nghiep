import { useState } from 'react'

import { api, ApiError, errorText, setToken } from '../../lib/api.js'
import { Button, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'

export default function LoginPage({ onLoggedIn, error: initialError }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [mfaToken, setMfaToken] = useState(null) // password accepted, waiting for the 2FA code
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(initialError)

  const finish = async (result) => {
    if (result.mfa_required) {
      setMfaToken(result.mfa_token)
      setPassword('')
      return
    }
    setToken(result.access_token)
    await onLoggedIn()
  }

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (mfaToken) {
        await finish(await api('/auth/login/code', { method: 'POST', body: { code: code.trim() }, token: mfaToken }))
      } else {
        await finish(await api('/auth/login', { method: 'POST', body: { email, password } }))
      }
    } catch (err) {
      if (mfaToken && err instanceof ApiError && err.status === 401 && err.code !== 'invalid_mfa_code') {
        setMfaToken(null) // the 5-minute step expired: start again
        setError('Hết thời gian nhập mã, đăng nhập lại')
      } else {
        setError(err instanceof ApiError && err.status === 401 && !mfaToken ? 'Sai email hoặc mật khẩu' : errorText(err))
      }
      setCode('')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex h-full items-start justify-center p-4 pt-[10vh] sm:items-center sm:pt-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">{mfaToken ? 'Xác thực hai lớp' : 'Đăng nhập'}</h1>
          <p className="text-sm text-slate-500">
            {mfaToken ? 'Nhập mã 6 số trong ứng dụng xác thực trên điện thoại.' : 'Hệ thống quản lý spa'}
          </p>
        </div>
        <ErrorBanner error={error} />
        {mfaToken ? (
          <Field label="Mã xác thực" hint="Mất điện thoại? Nhập một mã dự phòng (dạng abcd-efgh); mỗi mã dùng được một lần.">
            <input className={`${inputClass} text-center font-mono text-lg tracking-widest`} inputMode="numeric"
                   autoComplete="one-time-code" autoFocus value={code} onChange={(e) => setCode(e.target.value)}
                   maxLength={20} required />
          </Field>
        ) : (
          <>
            <Field label="Email">
              <input className={inputClass} type="email" autoComplete="username" value={email}
                     onChange={(e) => setEmail(e.target.value)} required />
            </Field>
            <Field label="Mật khẩu">
              <input className={inputClass} type="password" autoComplete="current-password" value={password}
                     onChange={(e) => setPassword(e.target.value)} required />
            </Field>
          </>
        )}
        <Button variant="primary" type="submit" className="w-full py-2" disabled={busy}>
          {busy ? 'Đang kiểm tra…' : mfaToken ? 'Xác nhận' : 'Đăng nhập'}
        </Button>
        {mfaToken && (
          <button type="button" className="w-full text-center text-xs text-slate-500 hover:text-slate-700"
                  onClick={() => { setMfaToken(null); setCode(''); setError(null) }}>
            Đăng nhập bằng tài khoản khác
          </button>
        )}
      </form>
    </div>
  )
}
