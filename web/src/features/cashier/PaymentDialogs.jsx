import { useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { useAction, useLoad } from '../settings/common.jsx'
import { CustomerPicker } from '../calendar/NewBookingDialog.jsx'
import { METHODS, MoneyInput } from './common.jsx'

/** Take money from a customer (opens the receipt when saved), or ask to give some back: a refund is a
 *  request that someone else approves (see RefundViews), nothing changes until then. */
export function PaymentDialog({ branch, customer: fixed, plans = [], refund = false, defaultPlanId, onClose, onSaved }) {
  const [customer, setCustomer] = useState(fixed || null)
  const open = plans.filter((p) => refund ? p.paid_vnd > 0 : ['accepted', 'completed'].includes(p.status))
  const [form, setForm] = useState({
    amount_vnd: 0, method: 'cash', plan_id: defaultPlanId || '', reference: '', note: '', purpose: '',
  })
  const [duplicate, setDuplicate] = useState(null)
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const { busy, error, run } = useAction()
  const plan = open.find((p) => p.id === form.plan_id)

  const save = (allowDuplicate = false) => run(async () => {
    const common = {
      branch_id: branch.id, customer_id: customer.id, amount_vnd: form.amount_vnd, method: form.method,
      plan_id: form.purpose === 'advance' ? null : form.plan_id || null, reference: form.reference.trim() || null,
    }
    try {
      const saved = refund
        ? await api('/finance/refund-requests', { method: 'POST', body: { ...common, reason: form.note.trim() || null } })
        : await api('/finance/payments', { method: 'POST', body: {
          ...common, kind: 'payment', note: form.note.trim() || null, purpose: form.purpose || null,
          allow_duplicate: allowDuplicate,
        } })
      onSaved(saved)
    } catch (err) {
      if (err.code === 'payment_duplicate') { setDuplicate(err.details); return }
      throw err
    }
  })

  return (
    <Modal title={refund ? 'Đề nghị hoàn tiền' : 'Thu tiền'} onClose={onClose}
           footer={<>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant={refund ? 'danger' : 'primary'} disabled={busy || !customer || form.amount_vnd <= 0 || (refund && form.note.trim().length < 3)} onClick={() => save(false)}>
               {refund ? 'Gửi đề nghị hoàn' : 'Thu'} {form.amount_vnd > 0 && vnd(form.amount_vnd)}
             </Button>
           </>}>
      {fixed ? (
        <p className="text-sm"><span className="font-medium">{fixed.full_name}</span>{fixed.phone && ` · ${fixed.phone}`}</p>
      ) : (
        <Field label="Khách"><CustomerPicker value={customer} onChange={setCustomer} /></Field>
      )}
      {open.length > 0 && (
        <Field label={refund ? 'Hoàn từ kế hoạch' : 'Cho kế hoạch điều trị'}
               hint={plan ? `Còn lại ${vnd(plan.remaining_vnd)}${plan.overdue_vnd ? `, quá hạn ${vnd(plan.overdue_vnd)}` : ''}${plan.next_due ? `, kỳ tới ${vnd(plan.next_due.amount_vnd)}` : ''}` : 'Không chọn: trả cho lần khám lẻ hoặc trả trước'}>
          <select className={inputClass} value={form.plan_id} onChange={set('plan_id')}>
            <option value="">Không thuộc kế hoạch nào</option>
            {open.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
          </select>
        </Field>
      )}
      {!refund && (
        <Field label="Loại khoản thu" hint={PURPOSE_HINTS[form.purpose]}>
          <select className={inputClass} value={form.purpose} onChange={set('purpose')} aria-label="Loại khoản thu">
            <option value="">Tự xác định</option>
            <option value="service">Thu tiền dịch vụ (không quá số còn nợ)</option>
            <option value="deposit">Thu tiền đặt cọc (cho kế hoạch / lịch chưa làm)</option>
            <option value="advance">Thu tiền tạm ứng (khách gửi trước, trừ dần)</option>
          </select>
        </Field>
      )}
      <Field label="Số tiền">
        <MoneyInput value={form.amount_vnd} onChange={(v) => setForm((f) => ({ ...f, amount_vnd: v }))} id="pay-amount" />
      </Field>
      {plan && !refund && plan.next_due && form.amount_vnd === 0 && (
        <button type="button" className="text-sm text-indigo-600 hover:underline"
                onClick={() => setForm((f) => ({ ...f, amount_vnd: plan.overdue_vnd || plan.next_due.amount_vnd }))}>
          Điền {vnd(plan.overdue_vnd || plan.next_due.amount_vnd)} ({plan.overdue_vnd ? 'số quá hạn' : 'kỳ tới'})
        </button>
      )}
      <Field label="Hình thức">
        <div className="flex flex-wrap gap-2">
          {Object.entries(METHODS).map(([k, label]) => (
            <label key={k} className={`cursor-pointer rounded-lg border px-3 py-1.5 text-sm ${form.method === k ? 'border-indigo-500 bg-indigo-50 text-indigo-700' : 'border-slate-300'}`}>
              <input type="radio" className="sr-only" name="method" value={k} checked={form.method === k} onChange={set('method')} />
              {label}
            </label>
          ))}
        </div>
      </Field>
      {form.method !== 'cash' && (
        <Field label="Mã giao dịch" hint="Mã chuyển khoản hoặc 4 số cuối thẻ, để đối chiếu sao kê.">
          <input className={inputClass} value={form.reference} onChange={set('reference')} maxLength={100} />
        </Field>
      )}
      {refund && <p className="text-sm text-slate-600">Đề nghị cần kế toán trưởng hoặc chủ spa (người khác bạn) phê duyệt. Duyệt xong mới ra phiếu chi và trừ vào tiền khách đã trả.</p>}
      <Field label={refund ? 'Lý do hoàn (bắt buộc)' : 'Ghi chú'}>
        <input className={inputClass} value={form.note} onChange={set('note')} maxLength={500} />
      </Field>
      <ErrorBanner error={error} />
      {duplicate && (
        <div role="alert" className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          <p>Vừa thu đúng số tiền này của khách (phiếu {duplicate.receipt_no}). Có thể bấm trùng: kiểm tra lại trước khi thu tiếp.</p>
          <Button onClick={() => { setDuplicate(null); save(true) }} disabled={busy}>Vẫn thu thêm một phiếu</Button>
        </div>
      )}
    </Modal>
  )
}

const PURPOSE_HINTS = {
  '': 'Lịch chưa làm: đặt cọc; nhiều hơn số còn nợ: tạm ứng; còn lại: thu dịch vụ.',
  service: 'Không được thu vượt số khách còn nợ (hoặc còn lại của kế hoạch).',
  deposit: 'Chọn kế hoạch điều trị: tiền cọc được trừ vào kế hoạch khi làm.',
  advance: 'Không gắn kế hoạch: trừ dần vào các dịch vụ khách làm sau.',
}

/** The printable receipt (biên nhận). Not a VAT invoice. */
export function ReceiptDialog({ receipt: r, tz, onClose }) {
  const refund = r.kind === 'refund'
  return (
    <Modal title={`Phiếu ${r.receipt_no}`} onClose={onClose}
           footer={<>
             <Button variant="ghost" onClick={onClose}>Đóng</Button>
             <Button variant="primary" onClick={() => window.print()}>In phiếu</Button>
           </>}>
      <div className="print-area space-y-3 text-sm text-slate-900">
        <div className="text-center">
          <div className="font-semibold">{r.spa_name}</div>
          <div className="text-xs text-slate-600">{r.branch_name}{r.branch_address && ` · ${r.branch_address}`}</div>
          {r.branch_phone && <div className="text-xs text-slate-600">Hotline {r.branch_phone}</div>}
          <div className="mt-3 text-base font-bold uppercase">{refund ? 'Phiếu hoàn tiền' : 'Biên nhận thu tiền'}</div>
          {!refund && r.purpose_label && <div className="text-xs font-medium text-slate-700">{r.purpose_label}</div>}
          <div className="text-xs text-slate-600">Số {r.receipt_no} · {fmtDateTime(r.received_at, tz)}</div>
          {r.voided_at && <div className="mt-1 font-semibold text-rose-700">ĐÃ HỦY: {r.void_reason}</div>}
        </div>
        <dl className="divide-y divide-slate-100">
          <Line label="Khách hàng">{r.customer_code && `${r.customer_code} · `}{r.customer_name}{r.customer_phone && ` · ${r.customer_phone}`}</Line>
          {r.plan_title && <Line label="Kế hoạch điều trị">{r.plan_title}</Line>}
          <Line label="Số tiền"><span className="text-base font-semibold">{vnd(r.amount_vnd)}</span></Line>
          <Line label="Bằng chữ"><span className="italic">{r.amount_in_words}</span></Line>
          <Line label="Hình thức">{METHODS[r.method]}{r.reference && ` · ${r.reference}`}</Line>
          {r.note && <Line label="Ghi chú">{r.note}</Line>}
          {r.plan && <Line label="Kế hoạch">Tổng {vnd(r.plan.value_vnd)} · đã trả {vnd(r.plan.paid_vnd)} · còn lại {vnd(Math.max(r.plan.remaining_vnd, 0))}</Line>}
          <Line label={r.balance_after_vnd >= 0 ? 'Khách còn nợ' : 'Khách trả trước'}>{vnd(Math.abs(r.balance_after_vnd))}</Line>
        </dl>
        <div className="grid grid-cols-2 pt-2 text-center text-xs" data-testid="receipt-signatures">
          <div>
            <div className="font-medium">Khách hàng {refund ? 'nhận tiền' : 'nộp tiền'}</div>
            <div className="text-[11px] italic text-slate-500">(Ký, ghi rõ họ tên)</div>
            <div className="h-14" />{r.customer_name}
          </div>
          <div>
            <div className="font-medium">Người {refund ? 'chi' : 'thu'} tiền</div>
            <div className="text-[11px] italic text-slate-500">(Ký, ghi rõ họ tên)</div>
            <div className="h-14" />{r.received_by}
          </div>
        </div>
        <p className="text-center text-[11px] text-slate-500">
          {r.invoice?.lookup_code ? <>Hóa đơn điện tử {r.invoice.number_text}. Tra cứu tại {window.location.origin}/tra-cuu/{r.invoice.lookup_code}</>
            : 'Phiếu này không phải hóa đơn giá trị gia tăng.'}
        </p>
      </div>
    </Modal>
  )
}

/** What this customer wants on every invoice; used by automatic invoicing. */
export function BuyerDialog({ customer, onClose }) {
  const [data, error] = useLoad(() => api(`/invoice-profiles/${customer.id}`), [customer.id])
  const [edited, setEdited] = useState(null)
  const { busy, error: actError, run } = useAction()
  const form = edited || data
  const set = (k) => (e) => setEdited({ ...form, [k]: e.target.value })
  const save = () => run(async () => {
    const body = Object.fromEntries(['buyer_name', 'buyer_company', 'buyer_tax_code', 'buyer_address', 'buyer_email'].map((k) => [k, (form[k] || '').trim() || null]))
    await api(`/invoice-profiles/${customer.id}`, { method: 'PUT', body: { ...body, auto_invoice: form.auto_invoice } })
    onClose()
  })
  return (
    <Modal title={`Thông tin hóa đơn · ${customer.full_name}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form} onClick={save}>Lưu</Button></>}>
      <ErrorBanner error={error} />
      {form && (
        <>
          <p className="text-sm text-slate-600">Dùng cho mọi hóa đơn về sau của khách này. Khách cá nhân thì để trống, hệ thống lấy tên khách.</p>
          <Field label="Tên công ty"><input className={inputClass} value={form.buyer_company || ''} onChange={set('buyer_company')} maxLength={400} /></Field>
          <Field label="Mã số thuế"><input className={inputClass} value={form.buyer_tax_code || ''} onChange={set('buyer_tax_code')} maxLength={14} inputMode="numeric" /></Field>
          <Field label="Địa chỉ công ty"><input className={inputClass} value={form.buyer_address || ''} onChange={set('buyer_address')} maxLength={400} /></Field>
          <Field label="Người mua hàng"><input className={inputClass} value={form.buyer_name || ''} onChange={set('buyer_name')} maxLength={200} placeholder={customer.full_name} /></Field>
          <Field label="Email nhận hóa đơn"><input type="email" className={inputClass} value={form.buyer_email || ''} onChange={set('buyer_email')} maxLength={200} /></Field>
          {form.auto_issue !== 'off' && (
            <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={form.auto_invoice} onChange={(e) => setEdited({ ...form, auto_invoice: e.target.checked })} />
              <span>Tự xuất hóa đơn cho khách này. Bỏ chọn thì nhân viên tự bấm xuất, hệ thống không động tới.</span></label>
          )}
        </>
      )}
      <ErrorBanner error={actError} />
    </Modal>
  )
}

function Line({ label, children }) {
  return (
    <div className="flex justify-between gap-4 py-1.5">
      <dt className="shrink-0 text-slate-500">{label}</dt>
      <dd className="text-right">{children}</dd>
    </div>
  )
}

export function VoidDialog({ payment, onClose, onDone }) {
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api(`/finance/payments/${payment.id}/void`, { method: 'POST', body: { reason } })
    onDone()
  })
  return (
    <Modal title={`Hủy phiếu ${payment.receipt_no}`} onClose={onClose}
           footer={<>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="danger" disabled={busy || reason.trim().length < 3} onClick={save}>Hủy phiếu</Button>
           </>}>
      <p className="text-sm text-slate-600">
        {payment.customer_name} · {vnd(payment.amount_vnd)}. Chỉ hủy phiếu nhập nhầm, khi két chưa chốt. Số phiếu vẫn giữ lại,
        đánh dấu đã hủy. Khách đổi ý sau khi đã trả thì dùng hoàn tiền.
      </p>
      <Field label="Lý do hủy">
        <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500}
               placeholder="VD: nhập nhầm số tiền" />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}
