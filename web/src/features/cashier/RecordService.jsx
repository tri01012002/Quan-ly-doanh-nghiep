import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { servicePrice, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { BookingStaff } from '../calendar/BookingStaff.jsx'
import { DEPARTMENTS } from '../../lib/labels.js'
import { COMMISSION_ROLES } from '../settings/CommissionSection.jsx'
import { MoneyInput } from './common.jsx'

/** "YYYY-MM-DDTHH:MM" of now, local to the browser (the datetime-local field). */
const nowLocal = () => {
  const d = new Date()
  d.setSeconds(0, 0)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

/**
 * Ghi nhận dịch vụ đã làm (Excel nghiệp vụ kế toán KT-003, quyền "revenue.record"): dịch vụ, giá, giảm giá, người
 * thực hiện, lúc làm, và những người tham gia khác (tư vấn, giới thiệu, phụ tá, CTV; nhiều người một vai trò, một người
 * nhiều vai trò) lưu cùng lúc: doanh thu, công nợ, hoa hồng và báo cáo tính theo đây. ``item``: dòng kế hoạch / báo giá.
 */
export function RecordServiceDialog({ branch, customer, item = null, onClose, onSaved }) {
  const [services, setServices] = useState([])
  const [staff, setStaff] = useState([])
  const [loadError, setLoadError] = useState(null)
  const [form, setForm] = useState({ service_id: item?.service_id || '', employee_id: '', done_at: nowLocal(), price_vnd: 0, discount_vnd: 0, note: '' })
  const [booking, setBooking] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [key] = useState(() => crypto.randomUUID())
  const [extra, setExtra] = useState([{ role: 'seller', employee_id: '', share: '' }]) // người tham gia khác
  const setRow = (i, field, value) => setExtra((rows) => rows.map((r, j) => (j === i ? { ...r, [field]: value } : r)))
  const people = (role) => staff.filter((e) => (role === 'collaborator' ? e.department === 'collaborator' : e.department !== 'collaborator'))
  useEffect(() => {
    Promise.all([api('/services', { params: { branch_id: branch.id } }), api('/employees')])
      .then(([s, e]) => { setServices(s.filter((x) => x.is_active)); setStaff(e.filter((x) => x.is_active)) })
      .catch((err) => setLoadError(errorText(err)))
  }, [branch.id])
  const set = (field, value) => setForm((f) => ({ ...f, [field]: value }))
  const service = services.find((s) => s.id === form.service_id)
  const price = item ? item.amount_vnd : (service?.price_varies ? form.price_vnd : service?.price_vnd) || 0
  const charged = item ? item.amount_vnd : Math.max(price - (form.discount_vnd || 0), 0)
  const performers = staff.filter((e) => e.department !== 'collaborator')

  const filled = extra.filter((r) => r.employee_id)
  const share = (r) => (r.share.trim() ? { share: Number(r.share.replace(',', '.')) } : {})
  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      const sharedPerformer = filled.some((r) => r.role === 'performer')
      const staffBody = filled.length ? [
        { role: 'performer', employee_id: form.employee_id, ...(sharedPerformer ? share({ share: form.performer_share || '' }) : {}) },
        ...filled.map((r) => ({ role: r.role, employee_id: r.employee_id, ...share(r) })),
      ] : null
      const out = await api('/bookings/record', {
        method: 'POST',
        body: {
          branch_id: branch.id, customer_id: customer.id, employee_id: form.employee_id,
          service_id: item ? null : form.service_id, price_vnd: !item && service?.price_varies ? form.price_vnd || null : null, plan_item_id: item?.id || null,
          done_at: new Date(form.done_at).toISOString(), discount_vnd: item ? 0 : form.discount_vnd || 0,
          note: form.note.trim() || null, idempotency_key: key, staff: staffBody,
        },
      })
      setBooking(out)
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  if (booking) {
    return (
      <Modal title={`Đã ghi nhận · ${service?.name || item?.service_name || ''}`} onClose={() => onSaved(booking)}
             footer={<Button variant="primary" onClick={() => onSaved(booking)}>Xong</Button>}>
        <p className="text-sm text-slate-600">
          Doanh thu {vnd(booking.charged_vnd ?? booking.price_vnd)} đã vào công nợ của khách. Những người tham gia (tính hoa hồng)
          như dưới đây; bấm Sửa nếu cần thêm hoặc đổi tỷ lệ.
        </p>
        <BookingStaff booking={booking} staff={staff} canEdit onChanged={() => {}} />
      </Modal>
    )
  }
  return (
    <Modal title={`Ghi nhận dịch vụ đã làm · ${customer.full_name}`} onClose={onClose}
           footer={<>
             <span className="mr-auto text-sm">Doanh thu <span className="font-semibold">{vnd(charged)}</span></span>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !form.employee_id || (!item && !form.service_id) || !form.done_at}
                     onClick={save}>Lưu</Button>
           </>}>
      <ErrorBanner error={loadError} />
      {item ? (
        <p className="rounded-lg bg-slate-50 p-2 text-sm text-slate-700">
          Dòng kế hoạch: <span className="font-medium">{item.service_name}</span>{item.tooth && ` · răng ${item.tooth}`} ·{' '}
          {vnd(item.unit_price_vnd)} × {item.quantity}{item.discount_vnd ? ` − giảm ${vnd(item.discount_vnd)}` : ''} ={' '}
          <span className="font-medium">{vnd(item.amount_vnd)}</span>
        </p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Dịch vụ">
            <select className={inputClass} value={form.service_id} onChange={(e) => set('service_id', e.target.value)}>
              <option value="">Chọn dịch vụ…</option>
              {services.map((s) => <option key={s.id} value={s.id}>{s.name} · {servicePrice(s)}</option>)}
            </select>
          </Field>
          {service?.price_varies && (
            <Field label="Giá cho lần này" hint={service.price_note ? `Tham khảo: ${service.price_note}` : undefined}>
              <MoneyInput value={form.price_vnd} aria-label="Giá cho lần này" placeholder="0" onChange={(v) => set('price_vnd', v)} />
            </Field>
          )}
          <Field label="Giảm giá" hint={service && !service.price_varies ? `Giá niêm yết ${vnd(service.price_vnd)}` : undefined}>
            <MoneyInput value={form.discount_vnd} aria-label="Giảm giá" placeholder="0" onChange={(v) => set('discount_vnd', v)} />
          </Field>
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Người thực hiện">
          <select className={inputClass} value={form.employee_id} onChange={(e) => set('employee_id', e.target.value)}>
            <option value="">Chọn nhân viên…</option>
            {performers.map((e) => <option key={e.id} value={e.id}>{e.code ? `${e.code} · ` : ''}{e.full_name}</option>)}
          </select>
        </Field>
        <Field label="Làm lúc">
          <input type="datetime-local" className={inputClass} value={form.done_at} max={nowLocal()}
                 onChange={(e) => set('done_at', e.target.value)} />
        </Field>
      </div>
      <div className="space-y-2 rounded-lg border border-slate-200 p-3">
        <div className="text-sm font-medium text-slate-800">Người tham gia khác (tính hoa hồng)</div>
        {filled.some((r) => r.role === 'performer') && (
          <div className="flex items-center gap-1.5 text-sm text-slate-600">
            Phần của người thực hiện chính:
            <input className={`${inputClass} w-20`} inputMode="decimal" placeholder="%" value={form.performer_share || ''}
                   aria-label="Phần của người thực hiện chính" onChange={(e) => set('performer_share', e.target.value)} />
          </div>
        )}
        {extra.map((r, i) => (
          <div key={i} className="flex gap-1.5">
            <select className={`${inputClass} w-40`} value={r.role} aria-label="Vai trò" onChange={(e) => setRow(i, 'role', e.target.value)}>
              {Object.entries(COMMISSION_ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select className={inputClass} value={r.employee_id} aria-label="Nhân viên" onChange={(e) => setRow(i, 'employee_id', e.target.value)}>
              <option value="">Chọn…</option>
              {people(r.role).map((e) => <option key={e.id} value={e.id}>{e.code ? `${e.code} · ` : ''}{e.full_name} · {DEPARTMENTS[e.department] || e.department}</option>)}
            </select>
            <input className={`${inputClass} w-20`} inputMode="decimal" value={r.share} placeholder="%" aria-label="Tỷ lệ hoặc số phần"
                   onChange={(e) => setRow(i, 'share', e.target.value)} />
            <button type="button" className="px-1 text-slate-400 hover:text-rose-600" aria-label="Bỏ dòng"
                    onClick={() => setExtra(extra.filter((_, j) => j !== i))}>×</button>
          </div>
        ))}
        <button type="button" className="text-sm text-indigo-600 hover:underline"
                onClick={() => setExtra([...extra, { role: 'referrer', employee_id: '', share: '' }])}>+ Thêm người</button>
        <p className="text-xs text-slate-500">
          Tư vấn, thực hiện, giới thiệu, phụ tá, CTV được ghi riêng từng vai trò. Một người giữ hai vai trò thì thêm hai dòng; nhiều người một
          vai trò thì nhập tỷ lệ (60 và 40) hoặc số phần.
          {customer.referrer_name ? ` Nhân viên giới thiệu của khách (${customer.referrer_name}) được tính tự động nếu không chọn người giới thiệu ở đây.` : ''}
          {customer.collaborator_code ? ` CTV ${customer.collaborator_code} được tính tự động.` : ''}
        </p>
      </div>
      <Field label="Ghi chú">
        <input className={inputClass} value={form.note} maxLength={2000} onChange={(e) => set('note', e.target.value)} />
      </Field>
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </Modal>
  )
}
