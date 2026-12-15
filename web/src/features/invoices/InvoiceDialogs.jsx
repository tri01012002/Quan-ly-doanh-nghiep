import { useState } from 'react'

import { api } from '../../lib/api.js'
import { vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { useAction, useLoad } from '../settings/common.jsx'
import { dmy, MoneyInput } from '../cashier/common.jsx'
import { rateText, VAT_RATES } from './common.js'

const PAYMENT_METHODS = ['TM/CK', 'TM', 'CK', 'Thẻ']
const BUYER_KEYS = ['buyer_name', 'buyer_company', 'buyer_tax_code', 'buyer_id_number', 'buyer_address',
  'buyer_email', 'buyer_phone', 'payment_method', 'note']

const buyerForm = (from = {}) => Object.fromEntries(BUYER_KEYS.map((k) => [k, from[k] || (k === 'payment_method' ? 'TM/CK' : '')]))
const buyerBody = (form) => Object.fromEntries(BUYER_KEYS.map((k) => [k, form[k].trim() || null]))

/** Who the invoice is for. A business buyer needs its name, tax code and address on the invoice. */
function BuyerFields({ form, setForm }) {
  const [business, setBusiness] = useState(Boolean(form.buyer_company || form.buyer_tax_code))
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  return (
    <div className="space-y-3">
      <div className="flex gap-4 text-sm">
        <label className="flex items-center gap-1.5"><input type="radio" checked={!business} onChange={() => setBusiness(false)} /> Cá nhân</label>
        <label className="flex items-center gap-1.5"><input type="radio" checked={business} onChange={() => setBusiness(true)} /> Công ty / đơn vị</label>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Họ tên người mua"><input className={inputClass} value={form.buyer_name} onChange={set('buyer_name')} maxLength={200} /></Field>
        {business ? (
          <Field label="Mã số thuế đơn vị"><input className={inputClass} value={form.buyer_tax_code} onChange={set('buyer_tax_code')} maxLength={14} inputMode="numeric" /></Field>
        ) : (
          <Field label="Số CCCD" hint="Không bắt buộc"><input className={inputClass} value={form.buyer_id_number} onChange={set('buyer_id_number')} maxLength={12} inputMode="numeric" /></Field>
        )}
        {business && (
          <div className="sm:col-span-2"><Field label="Tên đơn vị"><input className={inputClass} value={form.buyer_company} onChange={set('buyer_company')} maxLength={400} /></Field></div>
        )}
        <div className="sm:col-span-2"><Field label="Địa chỉ" hint={business ? 'Bắt buộc với đơn vị' : 'Không bắt buộc'}>
          <input className={inputClass} value={form.buyer_address} onChange={set('buyer_address')} maxLength={400} />
        </Field></div>
        <Field label="Email nhận hóa đơn"><input type="email" className={inputClass} value={form.buyer_email} onChange={set('buyer_email')} maxLength={200} /></Field>
        <Field label="Điện thoại"><input className={inputClass} value={form.buyer_phone} onChange={set('buyer_phone')} maxLength={32} /></Field>
        <Field label="Hình thức thanh toán">
          <select className={inputClass} value={form.payment_method} onChange={set('payment_method')}>
            {PAYMENT_METHODS.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </Field>
        <Field label="Ghi chú"><input className={inputClass} value={form.note} onChange={set('note')} maxLength={500} /></Field>
      </div>
    </div>
  )
}

/** From the customer's account: pick the work done that has no invoice yet and who the invoice is for. */
export function CustomerInvoiceDialog({ branch, customer, onClose, onSaved }) {
  const [data, loadError] = useLoad(() => api('/invoices/unbilled', { params: { branch_id: branch.id, customer_id: customer.id } }),
    [branch.id, customer.id])
  const [picked, setPicked] = useState(null)
  const [form, setForm] = useState(() => buyerForm({ buyer_name: customer.full_name, buyer_phone: customer.phone, buyer_email: customer.email }))
  const { busy, error, run } = useAction()
  const work = data?.work || []
  const chosen = picked ?? new Set(work.map((w) => w.key))
  const toggle = (key) => {
    const next = new Set(chosen)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    setPicked(next)
  }
  const total = work.filter((w) => chosen.has(w.key)).reduce((s, w) => s + w.amount_vnd, 0)

  const save = () => run(async () => {
    const invoice = await api('/invoices', {
      method: 'POST', body: { branch_id: branch.id, customer_id: customer.id, work_keys: [...chosen], ...buyerBody(form) },
    })
    onSaved(invoice)
  })

  return (
    <Modal wide title={`Xuất hóa đơn · ${customer.full_name}`} onClose={onClose}
           footer={<>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || chosen.size === 0} onClick={save}>Lập hóa đơn {total > 0 && vnd(total)}</Button>
           </>}>
      <ErrorBanner error={loadError} />
      {data && work.length === 0 && (
        <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">Khách không còn dịch vụ nào đã làm mà chưa lập hóa đơn.</p>
      )}
      {work.length > 0 && (
        <fieldset>
          <legend className="mb-1 text-sm font-medium text-slate-700">Dịch vụ đã làm, chưa có hóa đơn</legend>
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
            {work.map((w) => (
              <li key={w.key}>
                <label className="flex items-center gap-3 px-3 py-2">
                  <input type="checkbox" checked={chosen.has(w.key)} onChange={() => toggle(w.key)} />
                  <span className="flex-1">{w.name}{w.quantity > 1 && ` × ${w.quantity}`}
                    <span className="block text-xs text-slate-500">{dmy(w.work_day)} · thuế {rateText(w.vat_rate)}</span></span>
                  <span className="tabular-nums">{vnd(w.amount_vnd)}</span>
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
      )}
      <BuyerFields form={form} setForm={setForm} />
      <p className="text-xs text-slate-500">Hóa đơn được lưu dạng nháp; kiểm tra rồi bấm Ký & gửi ở trang Hóa đơn.</p>
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** A draft (or one the tax office sent back): buyer details, lines to leave out, amounts of a correction. */
export function EditDraftDialog({ invoice, onClose, onSaved }) {
  const [form, setForm] = useState(() => buyerForm(invoice))
  const [removed, setRemoved] = useState(new Set())
  const [amounts, setAmounts] = useState({})
  const { busy, error, run } = useAction()
  const summary = invoice.kind === 'summary'
  const correction = ['replacement', 'adjustment'].includes(invoice.kind)
  const canRemove = invoice.status === 'draft' && invoice.lines.length > 1

  const save = () => run(async () => {
    const body = summary ? { note: form.note.trim() || null } : buyerBody(form)
    if (removed.size) body.remove_lines = [...removed]
    if (Object.keys(amounts).length) body.line_amounts = amounts
    onSaved(await api(`/invoices/${invoice.id}`, { method: 'PATCH', body }))
  })

  return (
    <Modal wide title={`Sửa ${invoice.kind_text.toLowerCase()}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy} onClick={save}>Lưu</Button></>}>
      {summary ? (
        <Field label="Ghi chú"><input className={inputClass} value={form.note} onChange={(e) => setForm((f) => ({ ...f, note: e.target.value }))} maxLength={500} /></Field>
      ) : <BuyerFields form={form} setForm={setForm} />}
      {(canRemove || correction) && (
        <fieldset>
          <legend className="mb-1 text-sm font-medium text-slate-700">Dòng hàng</legend>
          <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200 text-sm">
            {invoice.lines.map((l) => (
              <li key={l.id} className={`flex items-center gap-3 px-3 py-2 ${removed.has(l.id) ? 'opacity-40' : ''}`}>
                <span className="flex-1">{l.name}<span className="block text-xs text-slate-500">thuế {rateText(l.vat_rate)}</span></span>
                {correction ? (
                  <div className="w-44"><MoneyInput value={amounts[l.id] ?? l.amount_vnd} onChange={(v) => setAmounts((a) => ({ ...a, [l.id]: v }))} aria-label={`Số tiền ${l.name}`} /></div>
                ) : <span className="tabular-nums">{vnd(l.amount_vnd)}</span>}
                {canRemove && (
                  <Button className="!px-2 !py-0.5 text-xs" onClick={() => setRemoved((r) => { const n = new Set(r); n.has(l.id) ? n.delete(l.id) : n.add(l.id); return n })}>
                    {removed.has(l.id) ? 'Giữ lại' : 'Bỏ ra'}
                  </Button>
                )}
              </li>
            ))}
          </ul>
          {canRemove && <p className="mt-1 text-xs text-slate-500">Dòng bỏ ra quay lại danh sách chưa lập hóa đơn.</p>}
        </fieldset>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}

function ReasonFields({ invoice, reason, setReason, agreement, setAgreement }) {
  const business = Boolean(invoice.buyer_tax_code)
  return (
    <>
      <Field label="Lý do"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500}
                                  placeholder="Ví dụ: Sai tên người mua" /></Field>
      <Field label="Văn bản thỏa thuận với người mua" hint={business ? 'Bắt buộc: người mua là doanh nghiệp' : 'Không bắt buộc với khách cá nhân'}>
        <input className={inputClass} value={agreement} onChange={(e) => setAgreement(e.target.value)} maxLength={500}
               placeholder="Ví dụ: Biên bản số 01/2026 ngày 14/12/2026" />
      </Field>
    </>
  )
}

/** Since 1/6/2025 an issued invoice is not cancelled: a new one replaces it (same content, corrected). */
export function ReplaceDialog({ invoice, onClose, onSaved }) {
  const [reason, setReason] = useState('')
  const [agreement, setAgreement] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => onSaved(await api(`/invoices/${invoice.id}/replace`, {
    method: 'POST', body: { reason: reason.trim(), agreement_note: agreement.trim() || null },
  })))
  return (
    <Modal title={`Thay thế hóa đơn ${invoice.number_text}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !reason.trim()} onClick={save}>Tạo bản thay thế</Button></>}>
      <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
        Hóa đơn đã ký không hủy được. Hệ thống chép nội dung sang một hóa đơn thay thế dạng nháp để bạn sửa; khi bản thay thế được ký,
        hóa đơn này chuyển sang "Đã bị thay thế".
      </p>
      <ReasonFields invoice={invoice} reason={reason} setReason={setReason} agreement={agreement} setAgreement={setAgreement} />
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** Adjusts an issued invoice up or down with signed lines (a discount found later, a wrong amount). */
export function AdjustDialog({ invoice, onClose, onSaved }) {
  const [reason, setReason] = useState('')
  const [agreement, setAgreement] = useState('')
  const [lines, setLines] = useState(() => [{ name: '', sign: -1, amount: 0, vat_rate: invoice.lines?.[0]?.vat_rate || 'KCT' }])
  const { busy, error, run } = useAction()
  const setLine = (i, patch) => setLines((ls) => ls.map((l, n) => (n === i ? { ...l, ...patch } : l)))
  const ok = reason.trim() && lines.every((l) => l.name.trim() && l.amount > 0)
  const save = () => run(async () => onSaved(await api(`/invoices/${invoice.id}/adjust`, {
    method: 'POST',
    body: { reason: reason.trim(), agreement_note: agreement.trim() || null,
      lines: lines.map((l) => ({ name: l.name.trim(), amount_vnd: l.sign * l.amount, vat_rate: l.vat_rate })) },
  })))
  return (
    <Modal wide title={`Điều chỉnh hóa đơn ${invoice.number_text}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !ok} onClick={save}>Tạo hóa đơn điều chỉnh</Button></>}>
      <ReasonFields invoice={invoice} reason={reason} setReason={setReason} agreement={agreement} setAgreement={setAgreement} />
      <fieldset className="space-y-2">
        <legend className="mb-1 text-sm font-medium text-slate-700">Phần điều chỉnh (số tiền đã gồm thuế nếu giá đã gồm thuế)</legend>
        {lines.map((l, i) => (
          <div key={i} className="grid items-center gap-2 sm:grid-cols-[1fr_7rem_10rem_8rem_auto]">
            <input className={inputClass} value={l.name} onChange={(e) => setLine(i, { name: e.target.value })} maxLength={400}
                   placeholder="Nội dung, ví dụ: Giảm giá dịch vụ tẩy trắng" aria-label="Nội dung điều chỉnh" />
            <select className={inputClass} value={l.sign} onChange={(e) => setLine(i, { sign: Number(e.target.value) })} aria-label="Tăng hay giảm">
              <option value={-1}>Giảm</option><option value={1}>Tăng</option>
            </select>
            <MoneyInput value={l.amount} onChange={(v) => setLine(i, { amount: v })} aria-label="Số tiền điều chỉnh" />
            <select className={inputClass} value={l.vat_rate} onChange={(e) => setLine(i, { vat_rate: e.target.value })} aria-label="Thuế suất">
              {Object.keys(VAT_RATES).map((r) => <option key={r} value={r}>{rateText(r)}</option>)}
            </select>
            <Button variant="ghost" disabled={lines.length === 1} onClick={() => setLines((ls) => ls.filter((_, n) => n !== i))} aria-label="Bỏ dòng">✕</Button>
          </div>
        ))}
        <Button className="!px-2 !py-0.5 text-xs" onClick={() => setLines((ls) => [...ls, { name: '', sign: -1, amount: 0, vat_rate: ls[0].vat_rate }])}>+ Thêm dòng</Button>
      </fieldset>
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** Sending by hand: the accountant uploads the XML on the tax office's portal / T-VAN and types back the result. */
export function AuthorityDialog({ invoice, onClose, onSaved }) {
  const [rejected, setRejected] = useState(false)
  const [code, setCode] = useState('')
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => onSaved(await api(`/invoices/${invoice.id}/authority`, {
    method: 'POST', body: rejected ? { rejected_reason: reason.trim() } : { code: code.trim().toUpperCase() },
  })))
  return (
    <Modal title={`Kết quả từ cơ quan thuế · ${invoice.number_text}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant={rejected ? 'danger' : 'primary'} disabled={busy || (rejected ? !reason.trim() : !code.trim())} onClick={save}>
               {rejected ? 'Ghi bị từ chối' : 'Ghi mã'}</Button></>}>
      <div className="flex gap-4 text-sm">
        <label className="flex items-center gap-1.5"><input type="radio" checked={!rejected} onChange={() => setRejected(false)} /> Đã cấp mã</label>
        <label className="flex items-center gap-1.5"><input type="radio" checked={rejected} onChange={() => setRejected(true)} /> Bị từ chối</label>
      </div>
      {rejected ? (
        <Field label="Lý do cơ quan thuế ghi"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></Field>
      ) : (
        <Field label="Mã của cơ quan thuế" hint="Chép đúng mã trên thông báo của cơ quan thuế / T-VAN">
          <input className={`${inputClass} font-mono`} value={code} onChange={(e) => setCode(e.target.value)} maxLength={64} />
        </Field>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}
