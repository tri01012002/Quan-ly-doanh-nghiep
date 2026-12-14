import { useState } from 'react'

import { api, ApiError, errorText, setToken } from '../../lib/api.js'
import { Button, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'

export default function LoginPage({ onLoggedIn, error: initialError }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(initialError)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const { access_token: token } = await api('/auth/login', { method: 'POST', body: { email, password } })
      setToken(token)
      await onLoggedIn()
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? 'Sai email hoặc mật khẩu' : errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex h-full items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Đăng nhập</h1>
          <p className="text-sm text-slate-500">Hệ thống quản lý spa</p>
        </div>
        <ErrorBanner error={error} />
        <Field label="Email">
          <input className={inputClass} type="email" autoComplete="username" value={email}
                 onChange={(e) => setEmail(e.target.value)} required />
        </Field>
        <Field label="Mật khẩu">
          <input className={inputClass} type="password" autoComplete="current-password" value={password}
                 onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        <Button variant="primary" type="submit" className="w-full py-2" disabled={busy}>
          {busy ? 'Đang đăng nhập…' : 'Đăng nhập'}
        </Button>
      </form>
    </div>
  )
}
