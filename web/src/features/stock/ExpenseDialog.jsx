import { can } from '../../lib/labels.js'
import { useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { useAction } from '../settings/common.jsx'
import { METHODS, MoneyInput } from '../cashier/common.jsx'
import { EXPENSE_CATEGORIES, PETTY_CATEGORIES, PETTY_LIMIT_VND } from './common.js'

/** Phiếu chi. The front desk only pays small costs in cash from the drawer. ``preset``: a fixed cost or a
 *  supplier being paid. */
export function ExpenseDialog({ me, branch, suppliers = [], preset = {}, onClose, onSaved }) {
  const petty = !can(me, 'expenses.large')
  const [form, setForm] = useState({
    category: preset.category || (petty ? 'supplies' : 'other'), description: preset.description || '',
    amount_vnd: preset.amount_vnd || 0, method: petty ? 'cash' : (preset.method || 'bank_transfer'),
    supplier_id: preset.supplier_id || '', paid_on: '', reference: '', vat_vnd: 0,
  })
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const { busy, error, run } = useAction()
  const categories = Object.entries(EXPENSE_CATEGORIES).filter(([k]) => !petty || PETTY_CATEGORIES.includes(k))
  const supplierNeeded = form.category === 'supplier'
  // A supplier's e-invoice (XML) fills the form; the person still checks it and presses Chi.
  const [bill, setBill] = useState(null)
  const canRead = !petty && can(me, 'ai.accounting') && !preset.recurring_id && !preset.category
  const readBill = (file) => file && run(async () => {
    const b = await api('/ai/accounting/einvoice', { method: 'POST', body: file })
    setBill(b)
    setForm((f) => ({ ...f, category: b.category || f.category, description: b.description, amount_vnd: b.total_vnd, vat_vnd: b.vat_vnd, supplier_id: b.supplier_id || '',
      reference: b.reference, method: f.method === 'cash' ? 'bank_transfer' : f.method }))
  })
  const [hint, setHint] = useState(null)
  const askCategory = () => {
    if (form.category !== 'other' || form.description.trim().length < 5) return
    api('/ai/accounting/category', { method: 'POST', body: { text: form.description } }).then((h) => setHint(h.category ? h : null), () => {})
  }

  const send = (confirmDuplicate) => api('/expenses', {
      method: 'POST',
      body: {
        confirm_duplicate: confirmDuplicate,
        branch_id: branch.id, category: form.category, description: form.description.trim(),
        amount_vnd: form.amount_vnd, vat_vnd: supplierNeeded ? 0 : form.vat_vnd, method: form.method, supplier_id: form.supplier_id || null,
        recurring_id: preset.recurring_id || null, period: preset.period || null,
        paid_on: form.method === 'cash' ? null : (form.paid_on || null), reference: form.reference.trim() || null,
      },
    })
  const save = () => run(async () => {
    try {
      onSaved(await send(false))
    } catch (err) {
      // The month's salary is already recorded from the payroll: only a real extra payment goes on.
      if (err.code !== 'salary_already_recorded'
          || !window.confirm(`${errorText(err)}.\n\nVẫn ghi phiếu này (khoản lương, thưởng khác ngoài bảng lương)?`)) throw err
      onSaved(await send(true))
    }
  })

  return (
    <Modal title={preset.title || 'Phiếu chi'} onClose={onClose}
           footer={<>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" onClick={save}
                     disabled={busy || form.amount_vnd <= 0 || !form.description.trim() || (supplierNeeded && !form.supplier_id)}>
               Chi {form.amount_vnd > 0 && vnd(form.amount_vnd)}
             </Button>
           </>}>
      {petty && (
        <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
          Lễ tân chi tiền mặt từ két cho việc nhỏ (tối đa {vnd(PETTY_LIMIT_VND)} một lần). Số này được trừ khi chốt két.
        </p>
      )}
      {canRead && (
        <div className="rounded-lg border border-dashed border-slate-300 px-3 py-2 text-sm">
          <label className="cursor-pointer font-medium text-indigo-700 hover:underline">Đọc hóa đơn điện tử (file XML)
            <input type="file" accept=".xml,text/xml" className="sr-only" disabled={busy} onChange={(e) => { readBill(e.target.files[0]); e.target.value = '' }} />
          </label>
          {bill && (
            <div className="mt-1 space-y-1 text-slate-600">
              <p>{bill.seller}{bill.seller_tax_code && ` · MST ${bill.seller_tax_code}`} · số {bill.reference}{bill.day && ` · ${bill.day.split('-').reverse().join('/')}`}</p>
              {bill.problems.map((p) => <p key={p} className="font-medium text-rose-700">{p}</p>)}
              {bill.adjusts && <p className="font-medium text-amber-800">Đây là hóa đơn điều chỉnh hoặc thay thế: xem hóa đơn gốc trước khi chi.</p>}
              <p className="text-xs">Chữ ký số chưa được kiểm tra: tra lại ở hoadondientu.gdt.gov.vn.</p>
            </div>
          )}
        </div>
      )}
      <Field label="Khoản chi">
        <select className={inputClass} value={form.category} onChange={set('category')} disabled={!!preset.recurring_id}>
          {categories.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </Field>
      {supplierNeeded && (
        <Field label="Trả cho">
          <select className={inputClass} value={form.supplier_id} onChange={set('supplier_id')}>
            <option value="">Chọn nhà cung cấp / labo</option>
            {suppliers.map((s) => (
              <option key={s.id} value={s.id}>{s.name}{s.owed_vnd ? ` (đang nợ ${vnd(s.owed_vnd)})` : ''}</option>
            ))}
          </select>
        </Field>
      )}
      <Field label="Nội dung">
        <input className={inputClass} value={form.description} onChange={set('description')} onBlur={askCategory} maxLength={500}
               placeholder="Ví dụ: Tiền điện tháng 12" />
      </Field>
      {hint && form.category === 'other' && categories.some(([k]) => k === hint.category) && (
        <p className="text-sm text-slate-600">Có vẻ là {hint.label.toLowerCase()}. <button type="button" className="font-medium text-indigo-700 hover:underline" onClick={() => { setForm((f) => ({ ...f, category: hint.category })); setHint(null) }}>Đổi khoản chi</button></p>
      )}
      <Field label="Số tiền"><MoneyInput value={form.amount_vnd} onChange={(v) => setForm((f) => ({ ...f, amount_vnd: v }))} id="expense-amount" /></Field>
      {!petty && !supplierNeeded && (
        <Field label="Tiền thuế GTGT trên hóa đơn đầu vào" hint="Đã gồm trong số tiền; ví dụ hóa đơn tiền điện, sửa máy. Không có hóa đơn GTGT thì để 0">
          <MoneyInput value={form.vat_vnd} onChange={(v) => setForm((f) => ({ ...f, vat_vnd: v }))} id="expense-vat" />
        </Field>
      )}
      {!petty && !preset.cashOnly && (
        <Field label="Hình thức">
          <div className="flex flex-wrap gap-3 text-sm">
            {Object.entries(METHODS).map(([k, label]) => (
              <label key={k} className="flex items-center gap-1.5">
                <input type="radio" name="expense-method" checked={form.method === k} onChange={() => setForm((f) => ({ ...f, method: k }))} />
                {label}
              </label>
            ))}
          </div>
        </Field>
      )}
      {form.method === 'cash' ? (
        <p className="text-xs text-slate-500">Tiền mặt lấy từ két hôm nay, trừ vào lần chốt két tới.</p>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Ngày chuyển" hint="Bỏ trống: hôm nay"><input type="date" className={inputClass} value={form.paid_on} onChange={set('paid_on')} /></Field>
          <Field label="Số hóa đơn hoặc mã giao dịch"><input className={inputClass} value={form.reference} onChange={set('reference')} maxLength={100} /></Field>
        </div>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}
