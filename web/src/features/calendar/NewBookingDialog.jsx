import { CUSTOMER_SOURCES, servicesByCategory } from '../../lib/labels.js'
import { useEffect, useRef, useState } from 'react'

import { api, ApiError, errorText, newIdempotencyKey } from '../../lib/api.js'
import { fmtTime, hhmm, vnd, zonedIso } from '../../lib/time.js'
import { Button, ConfirmDialog, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'

const CHANNEL_OPTIONS = [
  ['phone', 'Điện thoại'], ['walk_in', 'Khách vãng lai'], ['messenger', 'Messenger'], ['zalo', 'Zalo'],
  ['website', 'Website'], ['tiktok', 'TikTok'], ['instagram', 'Instagram'], ['other', 'Khác'],
]
const SOURCES = CUSTOMER_SOURCES

export function CustomerPicker({ value, onChange }) {
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({ full_name: '', phone: '', source: 'phone' })
  const [error, setError] = useState(null)
  const [existing, setExisting] = useState(null) // phone already belongs to this customer: ask before using it

  useEffect(() => {
    if (value || creating || q.trim().length < 2) { setResults([]); return }
    const timer = setTimeout(() => {
      api('/customers', { params: { q, limit: 8 } }).then(setResults).catch((err) => setError(errorText(err)))
    }, 250)
    return () => clearTimeout(timer)
  }, [q, value, creating])

  if (value) {
    return (
      <div className="flex items-center justify-between rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm">
        <span><span className="font-medium">{value.full_name}</span> · {value.phone}</span>
        <button type="button" className="text-indigo-600 hover:underline" onClick={() => onChange(null)}>Đổi</button>
      </div>
    )
  }

  const create = async () => {
    setError(null)
    try {
      onChange(await api('/customers', { method: 'POST', body: form }))
    } catch (err) {
      if (err instanceof ApiError && err.code === 'customer_exists') {
        setExisting(err.details)
      } else {
        setError(errorText(err))
      }
    }
  }

  const useExisting = async () => {
    // Name and masked phone come with the warning: enough to book without opening a record this account may not see.
    // A removed (hidden) record is restored, with this contact noted as a new lead, instead of a second record.
    if (existing.hidden) {
      try {
        await api(`/customers/${existing.customer_id}/lead`, { method: 'POST', body: { full_name: form.full_name || null, source: form.source || null } })
      } catch (err) {
        setError(errorText(err))
        return
      }
    }
    onChange({ id: existing.customer_id, full_name: existing.full_name, phone: existing.phone })
    setExisting(null)
    setCreating(false)
  }

  if (creating) {
    return (
      <div className="space-y-2 rounded-lg border border-slate-200 p-3">
        {existing && (
          <ConfirmDialog title="Khách cũ" confirmLabel="Dùng hồ sơ này" cancelLabel="Sửa số điện thoại"
                         onConfirm={useExisting} onCancel={() => setExisting(null)}>
            Số điện thoại này đã có hồ sơ khách <b>{existing.full_name}</b> ({existing.phone}). Đặt lịch cho khách này?
          </ConfirmDialog>
        )}
        <input className={inputClass} placeholder="Họ tên" value={form.full_name} aria-label="Họ tên khách"
               onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
        <input className={inputClass} placeholder="Số điện thoại" value={form.phone} inputMode="tel" aria-label="Số điện thoại"
               onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        <select className={inputClass} value={form.source} aria-label="Nguồn khách"
                onChange={(e) => setForm({ ...form, source: e.target.value })}>
          {SOURCES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <ErrorBanner error={error} />
        <div className="flex gap-2">
          <Button variant="primary" onClick={create} disabled={!form.full_name.trim() || !form.phone.trim()}>Lưu khách</Button>
          <Button variant="ghost" onClick={() => setCreating(false)}>Thôi</Button>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-1">
      <input className={inputClass} placeholder="Tìm theo tên hoặc số điện thoại" value={q}
             onChange={(e) => setQ(e.target.value)} aria-label="Tìm khách" />
      <ErrorBanner error={error} />
      {results.length > 0 && (
        <ul className="max-h-48 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
          {results.map((c) => (
            <li key={c.id}>
              <button type="button" className="w-full px-3 py-1.5 text-left text-sm hover:bg-slate-50" onClick={() => onChange(c)}>
                <span className="font-medium">{c.full_name}</span> · {c.phone}
              </button>
            </li>
          ))}
        </ul>
      )}
      <button type="button" className="text-sm text-indigo-600 hover:underline"
              onClick={() => { setCreating(true); setForm((f) => ({ ...f, phone: /\d{3,}/.test(q) ? q : f.phone, full_name: /\d/.test(q) ? f.full_name : q })) }}>
        + Khách mới
      </button>
    </div>
  )
}

export default function NewBookingDialog({ data, day, tz, branch, initial, onClose, onCreated }) {
  const [services, setServices] = useState([])
  const [serviceId, setServiceId] = useState('')
  const [customer, setCustomer] = useState(null)
  const [time, setTime] = useState(initial.minutes != null ? hhmm(initial.minutes) : '')
  const [employeeId, setEmployeeId] = useState(initial.employeeId || '')
  const [channel, setChannel] = useState('phone')
  const [hold, setHold] = useState(false)
  const [note, setNote] = useState('')
  const [slots, setSlots] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const lastAttempt = useRef({ payload: null, key: null })

  useEffect(() => {
    // Only what this branch sells (its business models).
    api('/services', { params: { branch_id: branch.id } }).then((list) => setServices(list.filter((s) => s.is_active)))
      .catch((err) => setError(errorText(err)))
  }, [branch.id])

  useEffect(() => {
    setSlots(null)
    if (!serviceId) return
    api('/availability', { params: { branch_id: branch.id, service_id: serviceId, day, customer_id: customer?.id } })
      .then(setSlots).catch(() => setSlots([]))
  }, [serviceId, day, branch.id, customer?.id])

  const [sessions, setSessions] = useState([])
  useEffect(() => {
    setSessions([])
    if (!serviceId || !customer?.id) return
    api(`/finance/customers/${customer.id}/sessions`, { params: { branch_id: branch.id, service_id: serviceId } })
      .then(setSessions).catch(() => setSessions([]))
  }, [serviceId, customer?.id, branch.id])

  const service = services.find((s) => s.id === serviceId)
  const suggestions = (slots || []).filter((s) => !employeeId || s.employees.some((e) => e.id === employeeId))

  const submit = async () => {
    const [h, m] = time.split(':').map(Number)
    const payload = {
      branch_id: branch.id, customer_id: customer.id, service_id: serviceId, start_at: zonedIso(day, h * 60 + m, tz),
      employee_id: employeeId || null, hold, channel, note: note.trim() || null,
    }
    // Same request again (e.g. after a network error) reuses its key, so it can never book twice.
    const serialized = JSON.stringify(payload)
    if (lastAttempt.current.payload !== serialized) lastAttempt.current = { payload: serialized, key: newIdempotencyKey() }
    setBusy(true)
    setError(null)
    try {
      onCreated(await api('/bookings', { method: 'POST', body: { ...payload, idempotency_key: lastAttempt.current.key } }))
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const ready = serviceId && customer && /^\d{2}:\d{2}$/.test(time)

  return (
    <Modal
      title="Đặt lịch mới"
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Đóng</Button>
        <Button variant="primary" onClick={submit} disabled={!ready || busy}>{busy ? 'Đang đặt…' : hold ? 'Giữ chỗ' : 'Đặt lịch'}</Button>
      </>}
    >
      <Field label="Dịch vụ">
        <select className={inputClass} value={serviceId} onChange={(e) => setServiceId(e.target.value)}>
          <option value="">— Chọn dịch vụ —</option>
          {servicesByCategory(services).map(([label, list]) => (
            <optgroup key={label} label={label}>
              {list.map((s) => (
                <option key={s.id} value={s.id}>{s.name} · {s.duration_minutes} phút · {vnd(s.price_vnd)}</option>
              ))}
            </optgroup>
          ))}
        </select>
      </Field>
      <Field label="Khách hàng"><CustomerPicker value={customer} onChange={setCustomer} /></Field>
      {sessions.length > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {sessions.map((s) => (
            <div key={s.plan_id}>
              Khách còn <span className="font-semibold">{s.left}/{s.total} buổi</span> trong {s.is_package ? 'gói' : 'kế hoạch'} “{s.title}”
              {s.expires_on && <span className={s.expired ? 'text-rose-700' : ''}> · {s.expired ? 'đã hết hạn' : 'hạn'} {s.expires_on.split('-').reverse().join('/')}</span>}
            </div>
          ))}
          <div className="text-xs">Khi hoàn thành lịch sẽ trừ một buổi, khách không trả thêm.</div>
        </div>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Giờ bắt đầu">
          <input type="time" step={900} className={inputClass} value={time} onChange={(e) => setTime(e.target.value)} />
        </Field>
        <Field label="Nhân viên">
          <select className={inputClass} value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}>
            <option value="">Tự chọn (người ít lịch nhất)</option>
            {data.employees.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
          </select>
        </Field>
      </div>
      {serviceId && (
        <div>
          <div className="mb-1 text-sm font-medium text-slate-700">Giờ còn trống {service && `(${service.duration_minutes} phút)`}</div>
          {slots === null ? <p className="text-sm text-slate-500">Đang tìm…</p>
            : suggestions.length === 0 ? <p className="text-sm text-slate-500">Không còn giờ trống trong ngày cho lựa chọn này.</p>
              : (
                <div className="flex max-h-28 flex-wrap gap-1.5 overflow-y-auto">
                  {suggestions.map((s) => {
                    const label = fmtTime(s.start_at, tz)
                    return (
                      <button key={s.start_at} type="button" onClick={() => setTime(label)}
                              title={s.employees.map((e) => e.full_name).join(', ')}
                              className={`rounded-md px-2 py-1 text-xs ring-1 ${time === label ? 'bg-indigo-600 text-white ring-indigo-600' : 'bg-white text-slate-700 ring-slate-300 hover:bg-slate-50'}`}>
                        {label}
                      </button>
                    )
                  })}
                </div>
              )}
        </div>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Nguồn">
          <select className={inputClass} value={channel} onChange={(e) => setChannel(e.target.value)}>
            {CHANNEL_OPTIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
        <Field label="Kiểu">
          <label className="flex h-[38px] items-center gap-2 text-sm">
            <input type="checkbox" checked={hold} onChange={(e) => setHold(e.target.checked)} />
            Chỉ giữ chỗ 10 phút
          </label>
        </Field>
      </div>
      <Field label="Ghi chú">
        <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Không bắt buộc" />
      </Field>
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </Modal>
  )
}
