import { useCallback, useEffect, useState } from 'react'

import { errorText } from '../../lib/api.js'

/** For a list people keep open: fetched again every minute, so new visits, payments and punches show up by themselves. */
export const LIVE = { every: 60000 }

/** Loads once (and again whenever deps change); returns [data, error, reload]. */
export function useLoad(load, deps, { every = 0 } = {}) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(load, deps)
  const reload = useCallback(() => run().then((value) => { setData(value); setError(null) })
    .catch((err) => setError(errorText(err))), [run])
  useEffect(() => { setData(null); reload() }, [reload])
  useEffect(() => {
    if (!every) return undefined
    let alive = true
    const timer = setInterval(() => {
      if (document.hidden || document.querySelector('[role="dialog"]')) return // nobody looking, or a form open over the list
      run().then((value) => {
        if (!alive) return
        setData((shown) => (JSON.stringify(shown) === JSON.stringify(value) ? shown : value)) // nothing new: nothing redrawn
        setError(null)
      }).catch((err) => { if (alive) setError(errorText(err)) })
    }, every)
    return () => { alive = false; clearInterval(timer) }
  }, [run, every])
  return [data, error, reload]
}

/** Runs an async action with a busy flag and a Vietnamese error message. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const run = async (fn) => {
    setBusy(true)
    setError(null)
    try {
      return await fn()
    } catch (err) {
      setError(errorText(err))
      return undefined
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, setError, run }
}

export function SectionHeader({ title, description, children }) {
  return (
    <div className="mb-4 flex items-start justify-between gap-4">
      <div>
        <h1 className="text-lg font-semibold text-slate-900">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-slate-500">{description}</p>}
      </div>
      <div className="flex shrink-0 gap-2">{children}</div>
    </div>
  )
}

export function Card({ children, className = '' }) {
  return <div className={`rounded-xl border border-slate-200 bg-white ${className}`}>{children}</div>
}

export function Th({ children, className = '' }) {
  return <th className={`px-3 py-2 text-left text-xs font-medium uppercase tracking-wide text-slate-500 ${className}`}>{children}</th>
}

export function Td({ children, className = '', colSpan }) {
  return <td colSpan={colSpan} className={`px-3 py-2.5 align-middle ${className}`}>{children}</td>
}

export function StatusBadge({ active, on = 'Đang dùng', off = 'Đã tắt' }) {
  return (
    <span className={`inline-flex items-center gap-1 text-xs ${active ? 'text-emerald-700' : 'text-slate-400'}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${active ? 'bg-emerald-500' : 'bg-slate-300'}`} />
      {active ? on : off}
    </span>
  )
}

export function Toggle({ checked, onChange, label, disabled }) {
  return (
    <label className={`inline-flex items-center gap-2 text-sm ${disabled ? 'opacity-50' : 'cursor-pointer'}`}>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        aria-label={label}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className={`relative h-5 w-9 shrink-0 rounded-full transition ${checked ? 'bg-indigo-600' : 'bg-slate-300'}`}
      >
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition ${checked ? 'left-4' : 'left-0.5'}`} />
      </button>
      <span className="whitespace-nowrap text-slate-700">{label}</span>
    </label>
  )
}

/** Only the spa owner changes settings (the server enforces it); everyone else who can open them only looks. */
export const canEditSettings = (me) => me.role === 'owner'

// A manager the owner gave "staff.manage" adds staff and logins below their own role.
export const canManageStaff = (me) => me.role === 'owner' || (me.role === 'manager' && (me.permissions || []).includes('staff.manage'))
export const SUBORDINATE_ROLES = ['receptionist', 'telesale', 'technician', 'doctor', 'marketing', 'assistant', 'cashier']

export const toInt = (value) => (value === '' || value == null ? null : Number.parseInt(value, 10))
