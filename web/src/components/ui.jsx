import { useEffect, useRef, useState } from 'react'

const BUTTON = {
  primary: 'bg-indigo-600 text-white hover:bg-indigo-700 disabled:bg-indigo-300',
  secondary: 'bg-white text-slate-700 border border-slate-300 hover:bg-slate-50 disabled:text-slate-400',
  danger: 'bg-white text-rose-700 border border-rose-300 hover:bg-rose-50 disabled:text-rose-300',
  success: 'bg-emerald-600 text-white hover:bg-emerald-700 disabled:bg-emerald-300',
  ghost: 'text-slate-600 hover:bg-slate-100',
}

export function Button({ variant = 'secondary', className = '', ...props }) {
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition pointer-coarse:min-h-10 active:scale-[.98] disabled:cursor-not-allowed ${BUTTON[variant]} ${className}`}
      {...props}
    />
  )
}

export function Badge({ className = 'bg-slate-100 text-slate-700', children }) {
  return <span className={`inline-flex items-center rounded-md px-1.5 py-0.5 text-[11px] font-medium ${className}`}>{children}</span>
}

export function ErrorBanner({ error, onClose }) {
  if (!error) return null
  return (
    <div role="alert" className="flex items-start justify-between gap-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
      <span>{error}</span>
      {onClose && <button type="button" onClick={onClose} className="text-rose-500 hover:text-rose-700" aria-label="Đóng">✕</button>}
    </div>
  )
}

export function Field({ label, children, hint }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-slate-700">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  )
}

export const inputClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-100 disabled:text-slate-500'

export function Empty({ children }) {
  return <div className="flex h-full items-center justify-center p-8 text-center text-sm text-slate-500">{children}</div>
}

export function Modal({ title, onClose, children, footer, wide = false }) {
  const ref = useRef(null)
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && close.current()
    window.addEventListener('keydown', onKey)
    // On a phone this would throw the keyboard over the dialog before anyone has read it.
    if (!window.matchMedia('(pointer: coarse)').matches) ref.current?.querySelector('input,select,textarea')?.focus()
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-slate-900/40 sm:items-center sm:p-4" onMouseDown={onClose}>
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`flex max-h-[92dvh] w-full ${wide ? 'sm:max-w-3xl' : 'sm:max-w-lg'} flex-col rounded-t-2xl bg-white pb-[env(safe-area-inset-bottom)] shadow-xl sm:max-h-[90vh] sm:rounded-xl sm:pb-0`}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3">
          <h2 className="text-base font-semibold text-slate-900">{title}</h2>
          <button type="button" onClick={onClose} className="-m-2 p-2 text-slate-400 hover:text-slate-600" aria-label="Đóng">✕</button>
        </div>
        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">{children}</div>
        {footer && <div className="flex flex-wrap justify-end gap-2 border-t border-slate-200 px-5 py-3">{footer}</div>}
      </div>
    </div>
  )
}

/** Calls `load` now and every `ms`, pausing while the tab is hidden. Returns [data, error, reload]. */
export function usePolling(load, ms, deps) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let alive = true
    const run = () => {
      if (document.hidden) return
      load().then((value) => { if (alive) { setData(value); setError(null) } })
        .catch((err) => { if (alive) setError(err) })
    }
    run()
    const timer = setInterval(run, ms)
    return () => { alive = false; clearInterval(timer) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  return [data, error, () => setTick((t) => t + 1), setData]
}

/** A standard yes / no question in a dialog (instead of window.confirm or an inline note). */
export function ConfirmDialog({ title, children, confirmLabel = 'Đồng ý', cancelLabel = 'Thôi', variant = 'primary', busy = false, onConfirm, onCancel }) {
  return (
    <Modal
      title={title}
      onClose={onCancel}
      footer={(
        <>
          <Button variant="ghost" onClick={onCancel} disabled={busy}>{cancelLabel}</Button>
          <Button variant={variant} onClick={onConfirm} disabled={busy}>{confirmLabel}</Button>
        </>
      )}
    >
      <div className="text-sm text-slate-700">{children}</div>
    </Modal>
  )
}

/** In a list-and-detail page on a phone only one of them shows: this goes from the detail back to the list. */
export function BackToList({ href, className = 'lg:hidden', children = 'Danh sách' }) {
  return <a href={href} className={`block border-b border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-indigo-700 ${className}`}>← {children}</a>
}
