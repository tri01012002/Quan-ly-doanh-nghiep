import { CUSTOMER_SOURCES, servicesByCategory } from '../../lib/labels.js'
import { useEffect, useRef, useState } from 'react'

import { api, ApiError, errorText, newIdempotencyKey } from '../../lib/api.js'
import { addDays, fmtDay, fmtTime, todayIn, vnd } from '../../lib/time.js'
import { Button, ConfirmDialog, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'

const CHANNEL_OPTIONS = [
  ['phone', 'Điện thoại'], ['walk_in', 'Khách vãng lai'], ['messenger', 'Messenger'], ['zalo', 'Zalo'],
  ['website', 'Website'], ['tiktok', 'TikTok'], ['instagram', 'Instagram'], ['other', 'Khác'],
]
const SOURCES = CUSTOMER_SOURCES

/** ``desk``: booking a visit or taking money also finds a colleague's customer, by the whole phone number only. */
export function CustomerPicker({ value, onChange, desk = true }) {
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [searched, setSearched] = useState(false)
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({ full_name: '', phone: '', source: 'phone' })
  const [error, setError] = useState(null)
  const [existing, setExisting] = useState(null) // phone already belongs to this customer: ask before using it

  useEffect(() => {
    setSearched(false)
    if (value || creating || q.trim().length < 2) { setResults([]); return }
    const timer = setTimeout(() => {
      api('/customers', { params: { q, limit: 8, desk: desk || undefined } })
        .then((found) => { setResults(found); setSearched(true) }).catch((err) => setError(errorText(err)))
    }, 250)
    return () => clearTimeout(timer)
  }, [q, value, creating, desk])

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
      {searched && results.length === 0 && (
        <p className="text-xs text-slate-500">Không có khách nào của bạn khớp.{desk && ' Khách của người khác: gõ đủ số điện thoại.'}</p>
      )}
      <button type="button" className="text-sm text-indigo-600 hover:underline"
              onClick={() => { setCreating(true); setForm((f) => ({ ...f, phone: /\d{3,}/.test(q) ? q : f.phone, full_name: /\d/.test(q) ? f.full_name : q })) }}>
        + Khách mới
      </button>
    </div>
  )
}

// Why an hour cannot be chosen: a short text in the box, the full reason when pointing at it.
const CLOSED = {
  booked: ['Đã có lịch', 'Nhân viên này đã có khách trong giờ này'],
  past: ['Đã qua', 'Giờ này đã qua'],
  off_shift: ['Không có ca', 'Nhân viên này không có ca làm vào giờ này'],
  closed: ['Đóng cửa', 'Ngoài giờ mở cửa của cơ sở'],
  no_room: ['Hết phòng', 'Hết phòng / máy / ghế trống cho dịch vụ này'],
  customer_busy: ['Khách bận', 'Khách đã có lịch khác trùng giờ này'],
  too_short: ['Không đủ giờ', 'Không đủ thời gian làm xong dịch vụ trước lịch sau hoặc trước khi hết ca'],
  too_far: ['Chưa mở lịch', 'Ngày quá xa, chưa mở lịch'],
}

/** The day in one-hour boxes for one person: free ones can be chosen, the others are faded and say why. */
function HourBoxes({ boxes, value, onChange, tz }) {
  return (
    <div role="group" aria-label="Giờ làm" className="grid grid-cols-3 gap-2 sm:grid-cols-4">
      {boxes.map((b) => {
        const free = b.state === 'free'
        const selected = free && b.hour === value
        const start = free ? fmtTime(b.start_at, tz) : null
        const [short, reason] = free ? [b.back_to_back ? 'Trống, sát giờ' : 'Còn trống', `Bắt đầu ${start}`] : CLOSED[b.state] || ['Không chọn được', '']
        return (
          <button key={b.hour} type="button" disabled={!free} aria-pressed={selected} onClick={() => onChange(b.hour)} title={reason}
                  className={`rounded-lg border px-2 py-1.5 text-center ${selected ? 'border-indigo-600 bg-indigo-600 text-white'
                    : free ? 'border-indigo-300 bg-white text-slate-900 hover:border-indigo-500 hover:bg-indigo-50'
                      : 'cursor-not-allowed border-slate-200 bg-slate-50 text-slate-400'}`}>
            <span className="block text-sm font-semibold tabular-nums">{b.hour}–{b.hour + 1}h</span>
            <span className={`block text-[11px] ${selected ? 'text-indigo-100' : free ? 'text-emerald-700' : ''}`}>
              {free && !start.endsWith(':00') ? `từ ${start}` : short}
            </span>
          </button>
        )
      })}
    </div>
  )
}

export default function NewBookingDialog({ data, day: shownDay, tz, branch, initial, onClose, onCreated }) {
  const today = todayIn(tz)
  const [services, setServices] = useState([])
  const [serviceId, setServiceId] = useState('')
  const [customer, setCustomer] = useState(null)
  const [day, setDay] = useState(shownDay < today ? today : shownDay)
  const [employeeId, setEmployeeId] = useState(initial.employeeId || '')
  const [hour, setHour] = useState(initial.minutes != null ? Math.floor(initial.minutes / 60) : null)
  const [channel, setChannel] = useState('phone')
  const [note, setNote] = useState('')
  const [plan, setPlan] = useState(null) // /availability/hours: the people trained for the service and their day
  const [tick, setTick] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const lastAttempt = useRef({ payload: null, key: null })

  useEffect(() => {
    // Only what this branch sells (its business models).
    api('/services', { params: { branch_id: branch.id } }).then((list) => setServices(list.filter((s) => s.is_active)))
      .catch((err) => setError(errorText(err)))
  }, [branch.id])

  useEffect(() => {
    setPlan(null)
    if (!serviceId || !day) return undefined
    let alive = true
    api('/availability/hours', { params: { branch_id: branch.id, service_id: serviceId, day, customer_id: customer?.id } })
      .then((value) => alive && setPlan(value)).catch((err) => alive && setError(errorText(err)))
    return () => { alive = false }
  }, [serviceId, day, branch.id, customer?.id, tick])

  const [sessions, setSessions] = useState([])
  useEffect(() => {
    setSessions([])
    if (!serviceId || !customer?.id) return
    api(`/finance/customers/${customer.id}/sessions`, { params: { branch_id: branch.id, service_id: serviceId } })
      .then(setSessions).catch(() => setSessions([]))
  }, [serviceId, customer?.id, branch.id])

  const service = services.find((s) => s.id === serviceId)
  const people = plan ? plan.employees : data.employees
  const person = people.find((e) => e.id === employeeId)
  const untrained = plan && employeeId && !person ? data.employees.find((e) => e.id === employeeId)?.full_name || 'Nhân viên đã chọn' : null
  const boxes = plan && person ? plan.hours.map((h) => ({ hour: h.hour, ...h.people[person.id] })) : null
  const chosen = boxes?.find((b) => b.hour === hour && b.state === 'free') || null
  // Someone else with room that day, when the person asked for has none.
  const others = boxes && !boxes.some((b) => b.state === 'free')
    ? plan.employees.filter((e) => plan.hours.some((h) => h.people[e.id].state === 'free')) : []

  const submit = async () => {
    const payload = {
      branch_id: branch.id, customer_id: customer.id, service_id: serviceId, start_at: chosen.start_at,
      employee_id: employeeId, channel, note: note.trim() || null, back_to_back: chosen.back_to_back,
    }
    // Same request again (e.g. after a network error) reuses its key, so it can never book twice.
    const serialized = JSON.stringify(payload)
    if (lastAttempt.current.payload !== serialized) lastAttempt.current = { payload: serialized, key: newIdempotencyKey() }
    setBusy(true)
    setError(null)
    try {
      onCreated(await api('/bookings', { method: 'POST', body: { ...payload, idempotency_key: lastAttempt.current.key } }), day)
    } catch (err) {
      setError(errorText(err))
      setTick((t) => t + 1) // someone may have taken the hour meanwhile: show the day as it is now
    } finally {
      setBusy(false)
    }
  }

  const ready = serviceId && customer && person && chosen

  return (
    <Modal
      title="Đặt lịch mới"
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Đóng</Button>
        <Button variant="primary" onClick={submit} disabled={!ready || busy}>{busy ? 'Đang đặt…' : 'Đặt lịch'}</Button>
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
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Nhân viên">
          <select className={inputClass} value={person ? employeeId : ''} onChange={(e) => setEmployeeId(e.target.value)}>
            <option value="">— Chọn nhân viên —</option>
            {people.map((e) => <option key={e.id} value={e.id}>{e.full_name}{plan && !e.on_shift ? ' (không có ca)' : ''}</option>)}
          </select>
        </Field>
        <Field label="Ngày làm">
          <input type="date" className={inputClass} value={day} min={today} max={addDays(today, 90)}
                 onChange={(e) => e.target.value && setDay(e.target.value)} />
        </Field>
      </div>
      <div className="space-y-2">
        <div className="text-sm font-medium text-slate-700">Giờ làm {service && <span className="font-normal text-slate-500">({service.duration_minutes} phút)</span>}</div>
        {!serviceId ? <p className="text-sm text-slate-500">Chọn dịch vụ và nhân viên để xem các giờ trong ngày.</p>
          : untrained ? <p className="text-sm text-amber-700">{untrained} không làm dịch vụ này. Chọn nhân viên khác trong danh sách.</p>
            : plan && plan.employees.length === 0 ? <p className="text-sm text-amber-700">Chưa có nhân viên nào làm dịch vụ này ở cơ sở. Thêm kỹ năng ở mục Nhân viên.</p>
              : !person ? <p className="text-sm text-slate-500">Chọn nhân viên để xem các giờ trong ngày.</p>
                : !boxes ? <p className="text-sm text-slate-500">Đang xem lịch…</p>
                  : <HourBoxes boxes={boxes} value={hour} onChange={setHour} tz={tz} />}
        {boxes && !boxes.some((b) => b.state === 'free') && (
          <p className="text-sm text-amber-700">
            {person.on_shift ? `${person.full_name} không còn giờ nào trong ngày này.` : `${person.full_name} không có ca ngày này.`}
            {others.length > 0 ? ` Còn giờ trống: ${others.map((e) => e.full_name).join(', ')}.` : ' Chọn ngày khác.'}
          </p>
        )}
        {chosen && (
          <p className="rounded-lg bg-indigo-50 px-3 py-2 text-sm text-indigo-900">
            {person.full_name} · {fmtDay(day)} · <span className="font-semibold tabular-nums">{fmtTime(chosen.start_at, tz)}–{fmtTime(chosen.end_at, tz)}</span>
            {chosen.back_to_back && <span className="block text-xs text-amber-800">Sát giờ khách trước hoặc sau: không đủ {plan.buffer_minutes} phút dọn dẹp giữa hai khách.</span>}
          </p>
        )}
      </div>
      <Field label="Nguồn">
        <select className={inputClass} value={channel} onChange={(e) => setChannel(e.target.value)}>
          {CHANNEL_OPTIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </Field>
      <Field label="Ghi chú">
        <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Không bắt buộc" />
      </Field>
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </Modal>
  )
}
