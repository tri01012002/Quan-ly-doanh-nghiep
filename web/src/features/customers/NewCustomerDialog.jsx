import { useState } from 'react'

import { api, ApiError, errorText } from '../../lib/api.js'
import { can, CUSTOMER_SOURCES, LEAD_STATUS, TIERS } from '../../lib/labels.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { COUNTRY_NAMES, LANGUAGES, TIMEZONES } from '../marketing/site.js'
import { ExistingCustomerDialog } from './CustomerLifecycle.jsx'

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/

/** Checks done before sending, so mistakes show next to the field (the server checks the same again). */
export function customerFieldErrors(form) {
  const errors = {}
  if (!form.full_name?.trim()) errors.full_name = 'Nhập họ tên'
  const digits = (form.phone || '').replace(/[^\d+]/g, '').replace(/^\+84/, '0').replace(/^84(?=\d{9}$)/, '0')
  const foreign = /^(\+|00)(?!84)[1-9]\d{7,14}$/.test((form.phone || '').replace(/[^\d+]/g, ''))
    || (form.country && form.country !== 'VN' && /^\d{6,14}$/.test(digits))
  if (!foreign && !/^0\d{9,10}$/.test(digits)) errors.phone = 'Số điện thoại gồm 10-11 chữ số, bắt đầu bằng 0 (hoặc +84). Số nước ngoài: thêm + và mã nước'
  if (form.email && !EMAIL.test(form.email.trim())) errors.email = 'Email không đúng định dạng'
  if (form.date_of_birth) {
    const dob = new Date(form.date_of_birth)
    if (Number.isNaN(dob.getTime()) || dob > new Date() || dob.getFullYear() < 1900) errors.date_of_birth = 'Ngày sinh không hợp lệ'
  }
  return errors
}

export function FieldError({ children }) {
  return children ? <span className="mt-1 block text-xs text-rose-600">{children}</span> : null
}

export default function NewCustomerDialog({ me, branch, assignees, onClose, onCreated, onOpenExisting, onLeadRecorded }) {
  const [form, setForm] = useState({
    full_name: '', phone: '', email: '', gender: '', date_of_birth: '', address: '', code: '', source: 'phone', interest: '',
    lead_status: 'new', tier: 'normal', assigned_user_id: me.user_id, marketing_consent: false, notes: '',
    country: 'VN', language: 'vi', timezone: '',
  })
  const [touched, setTouched] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [existing, setExisting] = useState(null)
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const errors = customerFieldErrors(form)
  const canAssign = can(me, 'customers.assign')

  const save = async () => {
    setTouched(true)
    if (Object.keys(errors).length) return
    setBusy(true)
    setError(null)
    try {
      const body = { ...form, branch_id: branch.id }
      for (const k of ['email', 'gender', 'date_of_birth', 'address', 'code', 'interest', 'notes', 'timezone']) if (!body[k]) body[k] = null
      if (!body.assigned_user_id) body.assigned_user_id = null
      onCreated(await api('/customers', { method: 'POST', body }))
    } catch (err) {
      if (err instanceof ApiError && err.code === 'customer_exists') setExisting(err.details)
      else setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const show = (key) => touched && errors[key]

  return (
    <Modal
      title="Thêm khách hàng"
      onClose={onClose}
      wide
      footer={(
        <>
          <Button variant="ghost" onClick={onClose}>Thôi</Button>
          <Button variant="primary" onClick={save} disabled={busy}>Lưu khách</Button>
        </>
      )}
    >
      {existing && (
        <ExistingCustomerDialog
          existing={existing}
          lead={form}
          onClose={() => setExisting(null)}
          onOpen={onOpenExisting}
          onRecorded={(customer, info) => onLeadRecorded(customer, info)}
        />
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Họ tên *">
          <input className={inputClass} value={form.full_name} onChange={set('full_name')} maxLength={200} />
          <FieldError>{show('full_name')}</FieldError>
        </Field>
        <Field label="Số điện thoại *">
          <input className={inputClass} value={form.phone} onChange={set('phone')} inputMode="tel" />
          <FieldError>{show('phone')}</FieldError>
        </Field>
        <Field label="Email">
          <input className={inputClass} value={form.email} onChange={set('email')} type="email" />
          <FieldError>{show('email')}</FieldError>
        </Field>
        <Field label="Ngày sinh">
          <input className={inputClass} value={form.date_of_birth} onChange={set('date_of_birth')} type="date" />
          <FieldError>{show('date_of_birth')}</FieldError>
        </Field>
        <Field label="Địa chỉ">
          <input className={inputClass} value={form.address} onChange={set('address')} maxLength={300} />
        </Field>
        <Field label="Mã khách cũ" hint="Khách đã có mã trong sổ cũ (VD: Sa674). Bỏ trống: hệ thống tự cấp mã">
          <input className={inputClass} value={form.code} onChange={set('code')} maxLength={16} />
        </Field>
        <Field label="Giới tính">
          <select className={inputClass} value={form.gender} onChange={set('gender')}>
            <option value="">Không ghi</option><option value="female">Nữ</option><option value="male">Nam</option><option value="other">Khác</option>
          </select>
        </Field>
        <Field label="Nguồn">
          <select className={inputClass} value={form.source} onChange={set('source')}>
            {CUSTOMER_SOURCES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
        <Field label="Nhu cầu" hint="Ví dụ: massage cổ vai gáy, niềng răng, triệt lông">
          <input className={inputClass} value={form.interest} onChange={set('interest')} maxLength={200} />
        </Field>
        <Field label="Trạng thái">
          <select className={inputClass} value={form.lead_status} onChange={set('lead_status')}>
            {Object.entries(LEAD_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select>
        </Field>
        <Field label="Phân loại">
          <select className={inputClass} value={form.tier} onChange={set('tier')}>
            {Object.entries(TIERS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select>
        </Field>
        <Field label="Người phụ trách" hint={canAssign ? undefined : 'Giao cho người khác: cần quyền "giao khách"'}>
          <select className={inputClass} value={form.assigned_user_id || ''} onChange={set('assigned_user_id')}>
            <option value="">Chưa giao</option>
            {assignees.filter((a) => canAssign || a.user_id === me.user_id).map((a) => <option key={a.user_id} value={a.user_id}>{a.full_name}</option>)}
          </select>
        </Field>
        <Field label="Quốc gia">
          <select className={inputClass} value={form.country} onChange={set('country')}>
            {Object.entries(COUNTRY_NAMES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
        <Field label="Ngôn ngữ trao đổi">
          <select className={inputClass} value={form.language} onChange={set('language')}>
            {Object.entries(LANGUAGES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
        <Field label="Múi giờ của khách" hint="Để báo giờ hẹn theo giờ nơi khách ở">
          <select className={inputClass} value={form.timezone} onChange={set('timezone')}>
            {TIMEZONES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
      </div>
      <Field label="Ghi chú đầu tiên" hint="Lưu vào lịch sử chăm sóc của khách">
        <textarea className={inputClass} rows={2} value={form.notes} onChange={set('notes')} />
      </Field>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.marketing_consent} onChange={set('marketing_consent')} />
        Khách đồng ý nhận tin ưu đãi, chăm sóc (bắt buộc trước khi gọi / nhắn tiếp thị)
      </label>
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </Modal>
  )
}
