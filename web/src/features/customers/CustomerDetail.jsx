import { COUNTRY_NAMES, LANGUAGES, TIMEZONES } from '../marketing/site.js'
import { useCallback, useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { ACTIVITY_KINDS, can, canAny, CUSTOMER_SOURCES, LEAD_STATUS, TIERS } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { customerFieldErrors, FieldError } from './NewCustomerDialog.jsx'
import { canSeeCashier, PLAN_STATUS } from '../cashier/common.jsx'
import { QUOTE_STATE } from '../cashier/QuoteViews.jsx'
import { dmy, MODEL_BADGE, RECORD_STATUS } from '../records/common.js'
import { HandedOver } from './scope.jsx'
import { DeleteCustomerButton, DuplicatesCard } from './CustomerLifecycle.jsx'

const TZ = 'Asia/Ho_Chi_Minh'
const KIND_STYLE = {
  note: 'bg-slate-100 text-slate-700', call: 'bg-indigo-100 text-indigo-800', message: 'bg-sky-100 text-sky-800',
  visit: 'bg-emerald-100 text-emerald-800', status: 'bg-amber-100 text-amber-800', assign: 'bg-violet-100 text-violet-800',
  tier: 'bg-teal-100 text-teal-800', branch: 'bg-slate-100 text-slate-700', merge: 'bg-slate-100 text-slate-700',
}

function Card({ title, children, actions }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
        <h2 className="text-sm font-semibold text-slate-800">{title}</h2>
        {actions}
      </div>
      <div className="space-y-3 p-4">{children}</div>
    </section>
  )
}

/** The customer's quotes and plans with where each stands; made and sent from the cashier screen. */
function RecordsCard({ me, customerId }) {
  const [rows, setRows] = useState(null)
  useEffect(() => {
    if (!can(me, 'records.view')) return undefined
    let live = true
    api('/records', { params: { customer_id: customerId } }).then((r) => live && setRows(r)).catch(() => live && setRows([]))
    return () => { live = false }
  }, [me, customerId])
  if (rows === null) return null
  return (
    <Card title="Hồ sơ dịch vụ" actions={<a className="text-sm text-indigo-600 hover:underline" href="#/records">Mở trang hồ sơ →</a>}>
      {rows.length === 0 ? <p className="text-sm text-slate-500">Chưa có hồ sơ nào.</p> : (
        <ul className="divide-y divide-slate-100 text-sm">
          {rows.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-2 py-2">
              <a className="mr-auto text-indigo-700 hover:underline" href={`#/records/${r.id}`}>{r.title}</a>
              <Badge className={MODEL_BADGE[r.model]}>{r.model_label}</Badge>
              <Badge className={RECORD_STATUS[r.status].badge}>{RECORD_STATUS[r.status].label}</Badge>
              {r.next_follow_up_on && <span className="text-xs text-indigo-700">Tái khám {dmy(r.next_follow_up_on)}</span>}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function QuotesCard({ me, customerId }) {
  const [plans, setPlans] = useState(null)
  const [balance, setBalance] = useState(null)
  const [history, setHistory] = useState([])
  useEffect(() => {
    let live = true
    api(`/finance/customers/${customerId}`).then((a) => { if (live) { setPlans(a.plans); setBalance(a.balance_vnd); setHistory(a.history || []) } })
      .catch(() => live && setPlans([]))
    return () => { live = false }
  }, [customerId])
  if (!canSeeCashier(me) || plans === null) return null
  const money = (n) => `${Number(n || 0).toLocaleString('vi-VN')}đ`
  return (
    <Card title="Giao dịch, báo giá & công nợ"
          actions={<a className="text-sm text-indigo-600 hover:underline" href={`#/cashier/${customerId}`}>Lập giao dịch, thu tiền →</a>}>
      {balance !== null && balance !== 0 && (
        <p className={`text-sm ${balance > 0 ? 'text-rose-700' : 'text-slate-600'}`}>{balance > 0 ? 'Còn nợ' : 'Trả trước'} {money(Math.abs(balance))}</p>
      )}
      {plans.length === 0 ? <p className="text-sm text-slate-500">Chưa có báo giá nào.</p> : (
        <ul className="divide-y divide-slate-100 text-sm">
          {plans.map((p) => {
            const st = p.status === 'draft' || p.quote_state === 'declined' ? QUOTE_STATE[p.quote_state] : PLAN_STATUS[p.status]
            return (
              <li key={p.id} className="flex flex-wrap items-center gap-2 py-2">
                <span className="mr-auto">{p.title} <span className="text-xs text-slate-500">bản {p.version}</span></span>
                <Badge className={st.badge}>{st.label}</Badge>
                <span className="w-28 text-right font-medium tabular-nums">{money(p.value_vnd)}</span>
              </li>
            )
          })}
        </ul>
      )}
      {history.length > 0 && (
        <div>
          <div className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">Lịch sử giao dịch gần đây</div>
          <ul className="divide-y divide-slate-100 text-sm">
            {history.slice(0, 8).map((h, i) => {
              const cash = h.type === 'payment' || h.type === 'refund'
              return (
                <li key={i} className={`flex flex-wrap gap-2 py-1.5 ${h.voided_at ? 'text-slate-400 line-through' : ''}`}>
                  <span className="w-32 shrink-0 text-slate-500">{fmtDateTime(h.at, TZ)}</span>
                  <span className="mr-auto">{cash ? `${h.type === 'refund' ? 'Hoàn tiền' : 'Thu tiền'} · ${h.receipt_no}` : h.description}</span>
                  <span className={`tabular-nums ${h.type === 'refund' ? 'text-rose-700' : cash ? 'text-emerald-700' : ''}`}>
                    {h.type === 'refund' ? '−' : cash ? '+' : ''}{money(h.amount_vnd)}
                  </span>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </Card>
  )
}

/** Mã CTV của khách (Excel KT-002): cộng tác viên giới thiệu khách, được hoa hồng CTV trên các dịch vụ khách làm. */
function CollaboratorCard({ me, customer, onSaved }) {
  const [editing, setEditing] = useState(false)
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const canSet = can(me, 'customers.collaborator')
  const save = async (value) => {
    setBusy(true)
    setError(null)
    try {
      await api(`/customers/${customer.id}/collaborator`, { method: 'PUT', body: { code: value } })
      setEditing(false)
      onSaved()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Card title="Mã CTV (cộng tác viên giới thiệu)"
          actions={canSet && !editing && (
            <Button className="!py-0.5 text-xs" onClick={() => { setCode(customer.collaborator_code || ''); setEditing(true) }}>
              {customer.collaborator_code ? 'Đổi' : 'Gắn mã CTV'}
            </Button>
          )}>
      {!editing && (customer.collaborator_code
        ? <p className="text-sm"><span className="font-medium">{customer.collaborator_code}</span> · {customer.collaborator_name}</p>
        : <p className="text-sm text-slate-500">Chưa gắn CTV.</p>)}
      {editing && (
        <div className="flex flex-wrap items-center gap-2">
          <input className={`${inputClass} w-40`} value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
                 placeholder="VD: CTV001" aria-label="Mã CTV" maxLength={32} autoFocus />
          <Button disabled={busy || !code.trim()} onClick={() => save(code.trim())}>Lưu</Button>
          {customer.collaborator_code && <Button variant="ghost" disabled={busy} onClick={() => save(null)}>Bỏ mã</Button>}
          <Button variant="ghost" onClick={() => { setEditing(false); setError(null) }}>Thôi</Button>
        </div>
      )}
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </Card>
  )
}

/**
 * Nhân viên giới thiệu (Excel KT-006, TC-KT-006): nhân viên của spa dẫn khách tới, khác CTV (mã CTV) và khác người
 * tư vấn / thực hiện. Được hoa hồng "Giới thiệu" trên các dịch vụ của khách không ghi người giới thiệu riêng; một người
 * vẫn có thể vừa giới thiệu vừa tư vấn trong cùng giao dịch.
 */
function ReferrerCard({ me, customer, onSaved }) {
  const [staff, setStaff] = useState(null)
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const canSet = can(me, 'customers.collaborator')
  const start = () => {
    setValue(customer.referrer_employee_id || '')
    api('/employees').then((list) => setStaff(list.filter((e) => e.is_active && e.department !== 'collaborator')))
      .catch((err) => setError(errorText(err)))
  }
  const save = async (employeeId) => {
    setBusy(true)
    setError(null)
    try {
      await api(`/customers/${customer.id}/referrer`, { method: 'PUT', body: { employee_id: employeeId || null } })
      setStaff(null)
      onSaved()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Card title="Nhân viên giới thiệu"
          actions={canSet && !staff && (
            <Button className="!py-0.5 text-xs" onClick={start}>{customer.referrer_employee_id ? 'Đổi' : 'Chọn nhân viên'}</Button>
          )}>
      {!staff && (customer.referrer_employee_id
        ? <p className="text-sm"><span className="font-medium">{customer.referrer_name}</span>{customer.referrer_code ? ` · ${customer.referrer_code}` : ''}
            <span className="block text-xs text-slate-500">Được hoa hồng “Giới thiệu” trên dịch vụ của khách (nếu giao dịch không ghi người giới thiệu khác).</span></p>
        : <p className="text-sm text-slate-500">Chưa có nhân viên giới thiệu.</p>)}
      {staff && (
        <div className="flex flex-wrap items-center gap-2">
          <select className={`${inputClass} w-72`} value={value} onChange={(e) => setValue(e.target.value)} aria-label="Nhân viên giới thiệu" autoFocus>
            <option value="">Chọn nhân viên…</option>
            {staff.map((e) => <option key={e.id} value={e.id}>{e.code ? `${e.code} · ` : ''}{e.full_name}</option>)}
          </select>
          <Button disabled={busy || !value} onClick={() => save(value)}>Lưu</Button>
          {customer.referrer_employee_id && <Button variant="ghost" disabled={busy} onClick={() => save(null)}>Bỏ</Button>}
          <Button variant="ghost" onClick={() => { setStaff(null); setError(null) }}>Thôi</Button>
        </div>
      )}
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </Card>
  )
}

const pick = (c) => ({
  full_name: c.full_name, phone: c.phone, email: c.email || '', gender: c.gender || '', date_of_birth: c.date_of_birth || '',
  address: c.address || '', code: c.code || '',
  source: c.source, interest: c.interest || '', lead_status: c.lead_status, tier: c.tier,
  assigned_user_id: c.assigned_user_id || '', branch_id: c.branch_id || '', next_follow_up_on: c.next_follow_up_on || '',
  marketing_consent: c.marketing_consent, do_not_contact: c.do_not_contact,
  country: c.country || 'VN', language: c.language || 'vi', timezone: c.timezone || '',
})

export default function CustomerDetail({ me, branches, customerId, assignees, onChanged }) {
  const [customer, setCustomer] = useState(null)
  const [form, setForm] = useState(null)
  const [history, setHistory] = useState([])
  const [changes, setChanges] = useState(null)
  const [showChanges, setShowChanges] = useState(false)
  const [correcting, setCorrecting] = useState(null)
  const [note, setNote] = useState({ kind: 'call', body: '', lead_status: '', next_follow_up_on: '' })
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)
  const [handedOver, setHandedOver] = useState(false)

  const canEdit = can(me, 'customers.edit')
  const canAssign = can(me, 'customers.assign')

  const load = useCallback(async () => {
    try {
      const [c, h] = await Promise.all([api(`/customers/${customerId}`), api(`/customers/${customerId}/activities`)])
      setCustomer(c)
      setForm(pick(c))
      setHistory(h)
      setError(null)
    } catch (err) {
      setError(err.status === 404 ? 'Không tìm thấy khách, hoặc khách không thuộc danh sách của bạn.' : errorText(err))
    }
  }, [customerId])

  useEffect(() => { load() }, [load])
  useEffect(() => {
    if (showChanges) api(`/customers/${customerId}/changes`).then(setChanges).catch((err) => setError(errorText(err)))
  }, [showChanges, customerId, customer])

  if (handedOver) return <div className="p-6"><HandedOver name={customer.full_name} href="#/customers" /></div>
  if (error && !customer) return <div className="p-6"><ErrorBanner error={error} /></div>
  if (!customer || !form) return <div className="p-6 text-sm text-slate-500">Đang tải…</div>

  const set = (key) => (e) => { setSaved(false); setForm({ ...form, [key]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }) }
  const original = pick(customer)
  const dirty = Object.keys(form).filter((k) => form[k] !== original[k])
  const contactLocked = customer.contact_hidden
  const fieldErrors = contactLocked ? {} : customerFieldErrors(form)
  if (!dirty.includes('phone')) delete fieldErrors.phone

  const save = async () => {
    if (Object.keys(fieldErrors).length) return
    setBusy(true)
    setError(null)
    try {
      const body = {}
      for (const k of dirty) body[k] = form[k] === '' ? null : form[k]
      const out = await api(`/customers/${customerId}`, { method: 'PATCH', body })
      if (body.assigned_user_id !== undefined && out.contact_hidden && !customer.contact_hidden) {
        setHandedOver(true)
        onChanged()
        return
      }
      setSaved(true)
      await load()
      onChanged()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const saveCorrection = async () => {
    setBusy(true)
    setError(null)
    try {
      await api(`/customers/${customerId}/activities/${correcting.id}`, { method: 'PATCH', body: { body: correcting.body.trim() } })
      setCorrecting(null)
      await load()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  const addNote = async () => {
    setBusy(true)
    setError(null)
    try {
      await api(`/customers/${customerId}/activities`, { method: 'POST', body: {
        kind: note.kind, body: note.body, lead_status: note.lead_status || null, next_follow_up_on: note.next_follow_up_on || null,
      } })
      setNote({ kind: note.kind, body: '', lead_status: '', next_follow_up_on: '' })
      await load()
      onChanged()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const assigneeOptions = assignees.filter((a) => canAssign || a.user_id === me.user_id || a.user_id === customer.assigned_user_id)

  return (
    <div className="mx-auto max-w-4xl space-y-4 p-3 sm:p-6">
      <header className="flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold text-slate-900">{customer.full_name}</h1>
        {customer.code && <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-600">{customer.code}</span>}
        <Badge className={LEAD_STATUS[customer.lead_status]?.badge}>{LEAD_STATUS[customer.lead_status]?.label}</Badge>
        <Badge className={TIERS[customer.tier]?.badge}>{TIERS[customer.tier]?.label}</Badge>
        {customer.do_not_contact && <Badge className="bg-rose-100 text-rose-800">Không liên hệ</Badge>}
        {customer.campaign && <span className="text-xs text-slate-500">Chiến dịch: {customer.campaign}</span>}
        <span className="ml-auto text-sm text-slate-500">
          {customer.phone}{customer.branch_name && ` · ${customer.branch_name}`}
        </span>
        {can(me, 'customers.delete') && (
          <DeleteCustomerButton customer={customer} onDone={() => { onChanged(); window.location.hash = '#/customers' }} />
        )}
      </header>
      <DuplicatesCard me={me} customer={customer} onChanged={onChanged} />
      {contactLocked && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Vai trò của bạn không xem được số điện thoại, email, ngày sinh và ghi chú của khách.
        </p>
      )}
      {error && <ErrorBanner error={error} onClose={() => setError(null)} />}

      <Card
        title="Phân loại & người phụ trách"
        actions={(canEdit || canAny(me, 'customers.status', 'customers.assign', 'customers.transfer')) && (
          <div className="flex items-center gap-2">
            {saved && !dirty.length && <span className="text-xs text-emerald-700">Đã lưu</span>}
            <Button variant="primary" onClick={save} disabled={busy || !dirty.length || Object.keys(fieldErrors).length > 0}>Lưu thay đổi</Button>
          </div>
        )}
      >
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <Field label="Trạng thái">
            <select className={inputClass} value={form.lead_status} onChange={set('lead_status')} disabled={!can(me, 'customers.status')}>
              {Object.entries(LEAD_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
          </Field>
          <Field label="Phân loại">
            <select className={inputClass} value={form.tier} onChange={set('tier')} disabled={!can(me, 'customers.status')}>
              {Object.entries(TIERS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
          </Field>
          <Field label="Ngày gọi lại">
            <input type="date" className={inputClass} value={form.next_follow_up_on} onChange={set('next_follow_up_on')} disabled={!canEdit} />
          </Field>
          {(canAssign || !customer.assigned_user_id || customer.assigned_user_id === me.user_id) && <Field label="Người phụ trách">
            <select className={inputClass} value={form.assigned_user_id} onChange={set('assigned_user_id')} disabled={!canEdit && !canAssign}>
              <option value="">Chưa giao</option>
              {assigneeOptions.map((a) => <option key={a.user_id} value={a.user_id}>{a.full_name}</option>)}
            </select>
          </Field>}
          <Field label="Chi nhánh">
            <select className={inputClass} value={form.branch_id} onChange={set('branch_id')} disabled={!can(me, 'customers.transfer')}>
              <option value="">Chưa có</option>
              {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </Field>
          <Field label="Nhu cầu">
            <input className={inputClass} value={form.interest} onChange={set('interest')} disabled={!canEdit} maxLength={200} />
          </Field>
        </div>
      </Card>

      <Card title="Thông tin khách">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <Field label="Họ tên">
            <input className={inputClass} value={form.full_name} onChange={set('full_name')} disabled={!canEdit} maxLength={200} />
            <FieldError>{fieldErrors.full_name}</FieldError>
          </Field>
          <Field label="Số điện thoại">
            <input className={inputClass} value={form.phone} onChange={set('phone')} disabled={!canEdit || contactLocked} inputMode="tel" />
            <FieldError>{fieldErrors.phone}</FieldError>
          </Field>
          <Field label="Email">
            <input className={inputClass} value={form.email} onChange={set('email')} disabled={!canEdit || contactLocked} />
            <FieldError>{fieldErrors.email}</FieldError>
          </Field>
          <Field label="Ngày sinh">
            <input type="date" className={inputClass} value={form.date_of_birth} onChange={set('date_of_birth')} disabled={!canEdit || contactLocked} />
            <FieldError>{fieldErrors.date_of_birth}</FieldError>
          </Field>
          <Field label="Địa chỉ">
            <input className={inputClass} value={form.address} onChange={set('address')} disabled={!canEdit || contactLocked} maxLength={300} />
          </Field>
          <Field label="Mã khách" hint="Đổi được sang mã trong sổ cũ, VD: Sa674">
            <input className={inputClass} value={form.code} onChange={set('code')} disabled={!canEdit} maxLength={16} />
          </Field>
          <Field label="Giới tính">
            <select className={inputClass} value={form.gender} onChange={set('gender')} disabled={!canEdit}>
              <option value="">Không ghi</option><option value="female">Nữ</option><option value="male">Nam</option><option value="other">Khác</option>
            </select>
          </Field>
          <Field label="Nguồn">
            <select className={inputClass} value={form.source} onChange={set('source')} disabled={!canEdit}>
              {CUSTOMER_SOURCES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </Field>
          <Field label="Quốc gia">
          <select className={inputClass} value={form.country} onChange={set('country')} disabled={!canEdit}>
            {Object.entries(COUNTRY_NAMES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
          <Field label="Ngôn ngữ trao đổi">
          <select className={inputClass} value={form.language} onChange={set('language')} disabled={!canEdit}>
            {Object.entries(LANGUAGES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
          <Field label="Múi giờ của khách" hint="Để báo giờ hẹn theo giờ nơi khách ở">
          <select className={inputClass} value={form.timezone} onChange={set('timezone')} disabled={!canEdit}>
            {TIMEZONES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </Field>
        </div>
        <div className="flex flex-wrap gap-6 text-sm">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={form.marketing_consent} onChange={set('marketing_consent')} disabled={!canEdit} />
            Đồng ý nhận tin ưu đãi, chăm sóc
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={form.do_not_contact} onChange={set('do_not_contact')} disabled={!canEdit} />
            Khách yêu cầu không liên hệ
          </label>
        </div>
        <p className="text-xs text-slate-500">
          Tạo lúc {fmtDateTime(customer.created_at, TZ)}{customer.consent_updated_at && ` · đổi đồng ý nhận tin lúc ${fmtDateTime(customer.consent_updated_at, TZ)}`}
        </p>
      </Card>

      <CollaboratorCard me={me} customer={customer} onSaved={load} />
      <ReferrerCard me={me} customer={customer} onSaved={load} />
      <RecordsCard me={me} customerId={customerId} />
      <QuotesCard me={me} customerId={customerId} />

      <Card title="Lịch sử chăm sóc">
        {can(me, 'customers.notes_add') && (
          <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="flex flex-wrap gap-2">
              <select className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={note.kind}
                      onChange={(e) => setNote({ ...note, kind: e.target.value })} aria-label="Loại">
                {['call', 'message', 'visit', 'note'].map((k) => <option key={k} value={k}>{ACTIVITY_KINDS[k]}</option>)}
              </select>
              <select className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={note.lead_status}
                      onChange={(e) => setNote({ ...note, lead_status: e.target.value })} aria-label="Chuyển trạng thái">
                <option value="">Giữ trạng thái</option>
                {can(me, 'customers.status') && Object.entries(LEAD_STATUS).map(([k, v]) => <option key={k} value={k}>→ {v.label}</option>)}
              </select>
              {(note.lead_status === 'follow_up' || note.next_follow_up_on) && (
                <input type="date" className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={note.next_follow_up_on}
                       onChange={(e) => setNote({ ...note, next_follow_up_on: e.target.value })} aria-label="Ngày gọi lại" />
              )}
            </div>
            <textarea className={inputClass} rows={2} placeholder="Nội dung trao đổi, kết quả cuộc gọi…" value={note.body}
                      onChange={(e) => setNote({ ...note, body: e.target.value })} aria-label="Nội dung" />
            <div className="flex justify-end">
              <Button variant="primary" onClick={addNote} disabled={busy || !note.body.trim()}>Lưu vào lịch sử</Button>
            </div>
          </div>
        )}
        {history.length === 0 && <p className="text-sm text-slate-500">Chưa có ghi chú hay thay đổi nào.</p>}
        <ol className="space-y-2">
          {history.map((h) => (
            <li key={h.id} className="flex gap-3 text-sm">
              <Badge className={`h-fit shrink-0 ${KIND_STYLE[h.kind] || KIND_STYLE.note}`}>{ACTIVITY_KINDS[h.kind] || h.kind}</Badge>
              <div className="min-w-0 flex-1">
                <p className="whitespace-pre-wrap text-slate-800">{h.body}</p>
                <p className="text-xs text-slate-500">
                  {h.actor_name || 'Hệ thống'} · {fmtDateTime(h.created_at, TZ)}{h.edited_at && ' · đã sửa'}
                  {h.can_edit && <button type="button" className="ml-2 text-indigo-600 hover:underline" onClick={() => setCorrecting({ id: h.id, body: h.body })}>Sửa</button>}
                </p>
              </div>
            </li>
          ))}
        </ol>
      </Card>

      {correcting && (
        <Modal title="Sửa ghi chú" onClose={() => setCorrecting(null)} footer={<><Button variant="ghost" onClick={() => setCorrecting(null)}>Thôi</Button>
          <Button variant="primary" disabled={busy || !correcting.body.trim()} onClick={saveCorrection}>Lưu</Button></>}>
          <textarea className={inputClass} rows={4} maxLength={4000} value={correcting.body} aria-label="Nội dung ghi chú"
                    onChange={(e) => setCorrecting({ ...correcting, body: e.target.value })} />
          <p className="text-xs text-slate-500">Nội dung cũ được giữ trong nhật ký thay đổi.</p>
        </Modal>
      )}

      <Card
        title="Lịch sử sửa hồ sơ"
        actions={<Button variant="ghost" onClick={() => setShowChanges((v) => !v)}>{showChanges ? 'Ẩn' : 'Xem'}</Button>}
      >
        {!showChanges ? (
          <p className="text-sm text-slate-500">Ai sửa trường nào, lúc nào, từ giá trị gì sang giá trị gì.</p>
        ) : changes === null ? (
          <p className="text-sm text-slate-500">Đang tải…</p>
        ) : changes.length === 0 ? (
          <p className="text-sm text-slate-500">Chưa có lần sửa nào.</p>
        ) : (
          <ul className="space-y-2 text-sm">
            {changes.map((c) => (
              <li key={c.id}>
                <p className="text-xs text-slate-500">
                  {c.actor_name || 'Hệ thống'} · {fmtDateTime(c.created_at, TZ)} · {c.action === 'create' ? 'tạo hồ sơ' : 'sửa'}
                </p>
                <ul className="ml-3 list-disc text-slate-700">
                  {c.fields.map((f) => (
                    <li key={f.field}>
                      {f.label}: {c.action === 'create' ? <b>{String(f.after ?? '—')}</b> : <>{String(f.before ?? '—')} → <b>{String(f.after ?? '—')}</b></>}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
