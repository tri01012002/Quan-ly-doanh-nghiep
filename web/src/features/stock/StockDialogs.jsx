import { useState } from 'react'

import { api } from '../../lib/api.js'
import { addDays, fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { CustomerPicker } from '../calendar/NewBookingDialog.jsx'
import { dmy, METHODS, MoneyInput } from '../cashier/common.jsx'
import { MATERIAL_CATEGORIES, MOVEMENT_KINDS, qty, SUPPLIER_KINDS, WRITE_OFF_REASONS } from './common.js'

const footer = (onClose, label, disabled, onSave, variant = 'primary') => (
  <>
    <Button variant="ghost" onClick={onClose}>Thôi</Button>
    <Button variant={variant} disabled={disabled} onClick={onSave}>{label}</Button>
  </>
)
const numberValue = (text) => {
  const n = Number(String(text).replace(',', '.'))
  return Number.isFinite(n) ? n : 0
}

// ---------------------------------------------------------------- suppliers

export function SupplierDialog({ supplier, onClose, onSaved }) {
  const [form, setForm] = useState({
    name: supplier?.name || '', kind: supplier?.kind || 'material', phone: supplier?.phone || '',
    tax_code: supplier?.tax_code || '', address: supplier?.address || '', note: supplier?.note || '',
  })
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim() || null]))
    body.kind = form.kind
    await api(supplier ? `/suppliers/${supplier.id}` : '/suppliers', { method: supplier ? 'PATCH' : 'POST', body })
    onSaved()
  })
  return (
    <Modal title={supplier ? 'Sửa nhà cung cấp' : 'Thêm nhà cung cấp / labo'} onClose={onClose}
           footer={footer(onClose, 'Lưu', busy || !form.name.trim(), save)}>
      <Field label="Tên"><input className={inputClass} value={form.name} onChange={set('name')} maxLength={200} /></Field>
      <Field label="Loại">
        <div className="flex gap-4 text-sm">
          {Object.entries(SUPPLIER_KINDS).map(([k, label]) => (
            <label key={k} className="flex items-center gap-1.5">
              <input type="radio" name="supplier-kind" checked={form.kind === k} onChange={() => setForm((f) => ({ ...f, kind: k }))} />{label}
            </label>
          ))}
        </div>
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Điện thoại"><input className={inputClass} value={form.phone} onChange={set('phone')} maxLength={32} /></Field>
        <Field label="Mã số thuế"><input className={inputClass} value={form.tax_code} onChange={set('tax_code')} maxLength={20} /></Field>
      </div>
      <Field label="Địa chỉ"><input className={inputClass} value={form.address} onChange={set('address')} maxLength={500} /></Field>
      <Field label="Ghi chú" hint="Ví dụ: số tài khoản, người liên hệ, hạn thanh toán">
        <input className={inputClass} value={form.note} onChange={set('note')} maxLength={500} />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

export function StatementDialog({ supplier, tz, onClose, onPay }) {
  const [data, error] = useLoad(() => api(`/suppliers/${supplier.id}/statement`), [supplier.id])
  const TYPES = { goods: 'Nhập hàng', lab: 'Labo', payment: 'Trả tiền' }
  return (
    <Modal wide title={`Công nợ: ${supplier.name}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Đóng</Button>
             {onPay && <Button variant="primary" onClick={onPay}>Trả tiền</Button>}</>}>
      <ErrorBanner error={error} />
      {data && (
        <>
          <div className="flex flex-wrap gap-x-6 text-sm">
            <span>Đã mua <b className="tabular-nums">{vnd(data.bought_vnd)}</b></span>
            <span>Đã trả <b className="tabular-nums">{vnd(data.paid_vnd)}</b></span>
            <span className={data.owed_vnd > 0 ? 'text-rose-700' : ''}>Còn nợ <b className="tabular-nums">{vnd(data.owed_vnd)}</b></span>
          </div>
          {data.entries.length === 0 ? <p className="text-sm text-slate-500">Chưa có giao dịch.</p> : (
            <table className="w-full text-sm">
              <thead><tr><Th>Lúc</Th><Th>Loại</Th><Th>Chứng từ</Th><Th className="text-right">Mua</Th><Th className="text-right">Trả</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data.entries.map((e) => (
                  <tr key={`${e.type}-${e.id}`} className={e.voided ? 'text-slate-400 line-through' : ''}>
                    <Td className="whitespace-nowrap">{fmtDateTime(e.at, tz)}</Td>
                    <Td>{TYPES[e.type]}{e.method && ` · ${METHODS[e.method]}`}</Td>
                    <Td>{e.ref}{e.invoice_no && <span className="text-xs text-slate-500"> · HĐ {e.invoice_no}</span>}</Td>
                    <Td className="text-right tabular-nums">{e.type !== 'payment' && vnd(e.amount_vnd)}</Td>
                    <Td className="text-right tabular-nums">{e.type === 'payment' && vnd(e.amount_vnd)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </Modal>
  )
}

// ---------------------------------------------------------------- materials

export function MaterialDialog({ material, onClose, onSaved }) {
  const [form, setForm] = useState({
    code: material?.code || '', name: material?.name || '', unit: material?.unit || '',
    category: material?.category || 'consumable', track_lots: material?.track_lots || false,
    min_stock: material ? String(material.min_stock) : '0',
  })
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    const body = { name: form.name.trim(), unit: form.unit.trim(), category: form.category, track_lots: form.track_lots,
      min_stock: numberValue(form.min_stock) }
    if (!material) body.code = form.code.trim()
    await api(material ? `/materials/${material.id}` : '/materials', { method: material ? 'PATCH' : 'POST', body })
    onSaved()
  })
  return (
    <Modal title={material ? `Sửa ${material.name}` : 'Thêm vật tư'} onClose={onClose}
           footer={footer(onClose, 'Lưu', busy || !form.name.trim() || !form.unit.trim() || (!material && !form.code.trim()), save)}>
      <div className="grid gap-3 sm:grid-cols-[8rem_1fr]">
        <Field label="Mã"><input className={inputClass} value={form.code} onChange={set('code')} maxLength={32} disabled={!!material} /></Field>
        <Field label="Tên"><input className={inputClass} value={form.name} onChange={set('name')} maxLength={200} /></Field>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Đơn vị"><input className={inputClass} value={form.unit} onChange={set('unit')} maxLength={32} placeholder="hộp, tuýp, trụ" /></Field>
        <Field label="Nhóm">
          <select className={inputClass} value={form.category} onChange={set('category')}>
            {Object.entries(MATERIAL_CATEGORIES).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </Field>
        <Field label="Tồn tối thiểu" hint="Dưới mức này: báo sắp hết">
          <input className={inputClass} inputMode="decimal" value={form.min_stock} onChange={set('min_stock')} />
        </Field>
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-1" checked={form.track_lots} onChange={(e) => setForm((f) => ({ ...f, track_lots: e.target.checked }))} />
        <span>Theo dõi số lô / số seri từng cái (implant, mắc cài): bắt buộc nhập số lô khi nhập hàng, biết khách nào dùng lô nào.</span>
      </label>
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** Phiếu nhập kho from a supplier, several lines. */
export function GoodsReceiptDialog({ branch, materials, suppliers, onClose, onSaved }) {
  const blank = { material_id: '', quantity: '', unit_cost_vnd: 0, lot_no: '', expiry_day: '' }
  const [supplierId, setSupplierId] = useState('')
  const [invoiceNo, setInvoiceNo] = useState('')
  const [vat, setVat] = useState(0)
  const [lines, setLines] = useState([{ ...blank }])
  const { busy, error, run } = useAction()
  const setLine = (i, patch) => setLines((ls) => ls.map((l, j) => (j === i ? { ...l, ...patch } : l)))
  const material = (id) => materials.find((m) => m.id === id)
  const total = lines.reduce((sum, l) => sum + Math.round(numberValue(l.quantity) * (l.unit_cost_vnd || 0)), 0)
  const ready = supplierId && lines.every((l) => l.material_id && numberValue(l.quantity) > 0
    && (!material(l.material_id)?.track_lots || l.lot_no.trim()))
  const save = () => run(async () => {
    const saved = await api('/stock/receipts', {
      method: 'POST',
      body: {
        branch_id: branch.id, supplier_id: supplierId, invoice_no: invoiceNo.trim() || null, vat_vnd: vat,
        lines: lines.map((l) => ({ material_id: l.material_id, quantity: numberValue(l.quantity),
          unit_cost_vnd: l.unit_cost_vnd || 0, lot_no: l.lot_no.trim() || null, expiry_day: l.expiry_day || null })),
      },
    })
    onSaved(saved)
  })
  return (
    <Modal wide title="Nhập hàng vào kho" onClose={onClose}
           footer={footer(onClose, `Nhập kho · ${vnd(total)}`, busy || !ready, save)}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Nhà cung cấp">
          <select className={inputClass} value={supplierId} onChange={(e) => setSupplierId(e.target.value)}>
            <option value="">Chọn</option>
            {suppliers.filter((s) => s.kind !== 'lab').map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </Field>
        <Field label="Số hóa đơn của nhà cung cấp"><input className={inputClass} value={invoiceNo} onChange={(e) => setInvoiceNo(e.target.value)} maxLength={64} /></Field>
        <Field label="Tiền thuế GTGT trên hóa đơn đầu vào" hint="Đã gồm trong đơn giá; dùng để tính thuế được khấu trừ. Không có hóa đơn GTGT thì để 0">
          <MoneyInput value={vat} onChange={setVat} id="receipt-vat" />
        </Field>
      </div>
      <div className="space-y-2">
        {lines.map((l, i) => {
          const m = material(l.material_id)
          return (
            <div key={i} className="grid items-end gap-2 rounded-lg border border-slate-200 p-2 sm:grid-cols-[1fr_6rem_9rem_7rem_9rem_auto]">
              <Field label="Vật tư">
                <select className={inputClass} value={l.material_id}
                        onChange={(e) => setLine(i, { material_id: e.target.value, unit_cost_vnd: material(e.target.value)?.last_cost_vnd || 0 })}>
                  <option value="">Chọn</option>
                  {materials.filter((x) => x.is_active).map((x) => <option key={x.id} value={x.id}>{x.name} ({x.unit})</option>)}
                </select>
              </Field>
              <Field label={`Số lượng${m ? ` (${m.unit})` : ''}`}>
                <input className={inputClass} inputMode="decimal" value={l.quantity} onChange={(e) => setLine(i, { quantity: e.target.value })} />
              </Field>
              <Field label="Đơn giá"><MoneyInput value={l.unit_cost_vnd} onChange={(v) => setLine(i, { unit_cost_vnd: v })} /></Field>
              <Field label={m?.track_lots ? 'Số lô / seri *' : 'Số lô'}>
                <input className={inputClass} value={l.lot_no} onChange={(e) => setLine(i, { lot_no: e.target.value })} maxLength={64} />
              </Field>
              <Field label="Hạn dùng"><input type="date" className={inputClass} value={l.expiry_day} onChange={(e) => setLine(i, { expiry_day: e.target.value })} /></Field>
              <Button variant="ghost" aria-label="Bỏ dòng" disabled={lines.length === 1}
                      onClick={() => setLines((ls) => ls.filter((_, j) => j !== i))}>✕</Button>
            </div>
          )
        })}
        <Button onClick={() => setLines((ls) => [...ls, { ...blank }])}>+ Dòng</Button>
      </div>
      <p className="text-xs text-slate-500">
        Tổng phiếu được ghi là nợ nhà cung cấp; trả tiền bằng phiếu chi "Trả nhà cung cấp". Implant: mỗi trụ một dòng với số seri riêng.
      </p>
      <ErrorBanner error={error} />
    </Modal>
  )
}

export function CountDialog({ branch, material, onClose, onSaved }) {
  const [counted, setCounted] = useState(String(Math.max(material.on_hand, 0)))
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()
  const diff = numberValue(counted) - material.on_hand
  const save = () => run(async () => {
    await api('/stock/count', { method: 'POST', body: { branch_id: branch.id, material_id: material.id, counted: numberValue(counted), note: note.trim() || null } })
    onSaved()
  })
  return (
    <Modal title={`Kiểm kê: ${material.name}`} onClose={onClose}
           footer={footer(onClose, 'Lưu số kiểm kê', busy || counted === '' || (diff !== 0 && !note.trim()), save)}>
      <p className="text-sm">Sổ sách: <b>{qty(material.on_hand)} {material.unit}</b></p>
      <Field label={`Đếm thực tế (${material.unit})`}>
        <input className={inputClass} inputMode="decimal" value={counted} onChange={(e) => setCounted(e.target.value)} />
      </Field>
      {diff !== 0 && (
        <p className={`text-sm ${diff < 0 ? 'text-rose-700' : 'text-amber-700'}`}>
          {diff < 0 ? 'Thiếu' : 'Thừa'} {qty(Math.abs(diff))} {material.unit} so với sổ
          {diff < 0 && material.last_cost_vnd ? `, khoảng ${vnd(Math.round(-diff * material.last_cost_vnd))}` : ''}.
        </p>
      )}
      <Field label={diff === 0 ? 'Ghi chú' : 'Lý do chênh lệch (bắt buộc)'}>
        <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

export function UseDialog({ branch, material, onClose, onSaved }) {
  const [quantity, setQuantity] = useState('')
  const [lotId, setLotId] = useState('')
  const [customer, setCustomer] = useState(null)
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api('/stock/use', { method: 'POST', body: { branch_id: branch.id, material_id: material.id,
      quantity: numberValue(quantity), lot_id: lotId || null, customer_id: customer?.id || null, note: note.trim() || null } })
    onSaved()
  })
  return (
    <Modal title={`Xuất dùng: ${material.name}`} onClose={onClose}
           footer={footer(onClose, 'Xuất', busy || numberValue(quantity) <= 0 || (material.track_lots && !lotId), save)}>
      <p className="text-sm text-slate-600">Dùng cho việc ngoài định mức (định mức tự trừ khi hoàn thành dịch vụ).</p>
      <Field label={`Số lượng (${material.unit})`}>
        <input className={inputClass} inputMode="decimal" value={quantity} onChange={(e) => setQuantity(e.target.value)} />
      </Field>
      {material.lots.length > 0 && (
        <Field label={material.track_lots ? 'Lô / seri (bắt buộc)' : 'Lô'} hint="Bỏ trống: lấy lô hết hạn sớm nhất">
          <select className={inputClass} value={lotId} onChange={(e) => setLotId(e.target.value)}>
            <option value="">Tự chọn</option>
            {material.lots.map((l) => <option key={l.id} value={l.id}>{l.lot_no || 'không số'} · còn {qty(l.left)}{l.expiry_day ? ` · HSD ${dmy(l.expiry_day)}` : ''}</option>)}
          </select>
        </Field>
      )}
      <Field label="Cho khách (nếu có)"><CustomerPicker value={customer} onChange={setCustomer} /></Field>
      <Field label="Ghi chú"><input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

export function WriteOffDialog({ material, lot, onClose, onSaved }) {
  const [quantity, setQuantity] = useState(String(lot.left))
  const [reason, setReason] = useState(lot.expired ? 'expired' : 'damaged')
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api('/stock/write-off', { method: 'POST', body: { lot_id: lot.id, quantity: numberValue(quantity), reason, note: note.trim() || null } })
    onSaved()
  })
  return (
    <Modal title={`Hủy hàng: ${material.name}${lot.lot_no ? ` lô ${lot.lot_no}` : ''}`} onClose={onClose}
           footer={footer(onClose, 'Hủy hàng', busy || numberValue(quantity) <= 0, save, 'danger')}>
      <Field label={`Số lượng (${material.unit}), lô còn ${qty(lot.left)}`}>
        <input className={inputClass} inputMode="decimal" value={quantity} onChange={(e) => setQuantity(e.target.value)} />
      </Field>
      <Field label="Lý do">
        <select className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)}>
          {Object.entries(WRITE_OFF_REASONS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </Field>
      <Field label="Ghi chú"><input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} /></Field>
      <p className="text-sm text-slate-600">Giá trị hủy: khoảng <b>{vnd(Math.round(numberValue(quantity) * lot.unit_cost_vnd))}</b></p>
      <ErrorBanner error={error} />
    </Modal>
  )
}

export function LotTraceDialog({ lot, tz, onClose }) {
  const [data, error] = useLoad(() => api(`/stock/lots/${lot.id}`), [lot.id])
  return (
    <Modal wide title={`Truy xuất lô ${lot.lot_no || '(không số)'}`} onClose={onClose}
           footer={<Button variant="ghost" onClick={onClose}>Đóng</Button>}>
      <ErrorBanner error={error} />
      {data && (
        <>
          <p className="text-sm">{data.material} · nhập {qty(data.quantity)}, còn {qty(data.left)}{data.expiry_day && ` · HSD ${dmy(data.expiry_day)}`}</p>
          <table className="w-full text-sm">
            <thead><tr><Th>Lúc</Th><Th>Việc</Th><Th className="text-right">Số lượng</Th><Th>Khách</Th><Th>Người làm</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {data.movements.map((m) => (
                <tr key={m.id}>
                  <Td className="whitespace-nowrap">{fmtDateTime(m.at, tz)}</Td>
                  <Td>{MOVEMENT_KINDS[m.kind]}{m.service_name && ` · ${m.service_name}`}</Td>
                  <Td className="text-right tabular-nums">{m.quantity > 0 ? '+' : ''}{qty(m.quantity)}</Td>
                  <Td>{m.customer_id ? <a className="text-indigo-700 hover:underline" href={`#/cashier/${m.customer_id}`}>{m.customer_name}</a> : '—'}</Td>
                  <Td>{m.user}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </Modal>
  )
}

// ---------------------------------------------------------------- standard usage

export function NormDialog({ norm, materials, onClose, onSaved }) {
  const [rows, setRows] = useState(norm.materials.map((m) => ({ material_id: m.material_id, quantity: String(m.quantity) })))
  const { busy, error, run } = useAction()
  const setRow = (i, patch) => setRows((rs) => rs.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  const cost = rows.reduce((sum, r) => {
    const m = materials.find((x) => x.id === r.material_id)
    return sum + (m ? Math.round(numberValue(r.quantity) * m.last_cost_vnd) : 0)
  }, 0)
  const save = () => run(async () => {
    await api(`/service-materials/${norm.service_id}`, { method: 'PUT',
      body: { materials: rows.filter((r) => r.material_id).map((r) => ({ material_id: r.material_id, quantity: numberValue(r.quantity) })) } })
    onSaved()
  })
  return (
    <Modal wide title={`Định mức vật tư: ${norm.service_name}`} onClose={onClose}
           footer={footer(onClose, 'Lưu định mức', busy || rows.some((r) => r.material_id && numberValue(r.quantity) <= 0), save)}>
      <p className="text-sm text-slate-600">Mỗi lần làm 1 {norm.service_name.toLowerCase()} dùng bao nhiêu. Hoàn thành dịch vụ là tự trừ kho theo định mức này.</p>
      {rows.map((r, i) => {
        const m = materials.find((x) => x.id === r.material_id)
        return (
          <div key={i} className="grid items-end gap-2 sm:grid-cols-[1fr_8rem_auto]">
            <Field label="Vật tư">
              <select className={inputClass} value={r.material_id} onChange={(e) => setRow(i, { material_id: e.target.value })}>
                <option value="">Chọn</option>
                {materials.filter((x) => x.is_active || x.id === r.material_id).map((x) => <option key={x.id} value={x.id}>{x.name} ({x.unit})</option>)}
              </select>
            </Field>
            <Field label={`Lượng${m ? ` (${m.unit})` : ''}`}>
              <input className={inputClass} inputMode="decimal" value={r.quantity} onChange={(e) => setRow(i, { quantity: e.target.value })} />
            </Field>
            <Button variant="ghost" aria-label="Bỏ" onClick={() => setRows((rs) => rs.filter((_, j) => j !== i))}>✕</Button>
          </div>
        )
      })}
      <Button onClick={() => setRows((rs) => [...rs, { material_id: '', quantity: '1' }])}>+ Vật tư</Button>
      <p className="text-sm">Giá vốn vật tư mỗi lần (theo giá nhập gần nhất): <b>{vnd(cost)}</b>
        {norm.price_vnd > 0 && <span className="text-slate-500"> · {Math.round((cost / norm.price_vnd) * 100)}% giá bán {vnd(norm.price_vnd)}</span>}</p>
      <ErrorBanner error={error} />
    </Modal>
  )
}

// ---------------------------------------------------------------- lab orders

export function LabOrderDialog({ branch, labs, customer: fixed, planItemId, onClose, onSaved }) {
  const [customer, setCustomer] = useState(fixed || null)
  const [form, setForm] = useState({
    supplier_id: labs[0]?.id || '', description: '', tooth: '', shade: '', cost_vnd: 0,
    due_day: addDays(todayIn(branch.timezone), 7), note: '',
  })
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api('/lab-orders', { method: 'POST', body: {
      branch_id: branch.id, customer_id: customer.id, supplier_id: form.supplier_id, description: form.description.trim(),
      tooth: form.tooth.trim() || null, shade: form.shade.trim() || null, cost_vnd: form.cost_vnd, due_day: form.due_day,
      note: form.note.trim() || null, plan_item_id: planItemId || null } })
    onSaved()
  })
  return (
    <Modal title="Gửi labo" onClose={onClose}
           footer={footer(onClose, 'Gửi', busy || !customer || !form.supplier_id || !form.description.trim() || !form.due_day, save)}>
      {labs.length === 0 && <p className="text-sm text-amber-700">Chưa có labo nào: thêm ở phần Nhà cung cấp (loại "Labo").</p>}
      {fixed ? <p className="text-sm font-medium">{fixed.full_name}</p> : <Field label="Khách"><CustomerPicker value={customer} onChange={setCustomer} /></Field>}
      <Field label="Labo">
        <select className={inputClass} value={form.supplier_id} onChange={set('supplier_id')}>
          {labs.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
        </select>
      </Field>
      <Field label="Làm gì"><input className={inputClass} value={form.description} onChange={set('description')} maxLength={200} placeholder="Mão sứ Zirconia, hàm tháo lắp…" /></Field>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Răng"><input className={inputClass} value={form.tooth} onChange={set('tooth')} maxLength={64} /></Field>
        <Field label="Màu"><input className={inputClass} value={form.shade} onChange={set('shade')} maxLength={32} placeholder="A2" /></Field>
        <Field label="Hẹn trả"><input type="date" className={inputClass} value={form.due_day} onChange={set('due_day')} /></Field>
      </div>
      <Field label="Giá labo" hint="Ghi nợ labo khi hàng về"><MoneyInput value={form.cost_vnd} onChange={(v) => setForm((f) => ({ ...f, cost_vnd: v }))} /></Field>
      <Field label="Ghi chú"><input className={inputClass} value={form.note} onChange={set('note')} maxLength={500} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

export function LabRemakeDialog({ order, branch, onClose, onSaved }) {
  const [reason, setReason] = useState('')
  const [due, setDue] = useState(addDays(todayIn(branch.timezone), 5))
  const [cost, setCost] = useState(0)
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api(`/lab-orders/${order.id}/remake`, { method: 'POST', body: { reason: reason.trim(), due_day: due, cost_vnd: cost } })
    onSaved()
  })
  return (
    <Modal title={`Làm lại: ${order.description}`} onClose={onClose} footer={footer(onClose, 'Gửi làm lại', busy || !reason.trim() || !due, save)}>
      <Field label="Lý do" hint="Lệch màu, khít không đạt, sai khớp cắn…"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Hẹn trả"><input type="date" className={inputClass} value={due} onChange={(e) => setDue(e.target.value)} /></Field>
        <Field label="Giá làm lại" hint="Thường 0 nếu lỗi của labo"><MoneyInput value={cost} onChange={setCost} /></Field>
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}

export function LabReceiveDialog({ order, onClose, onSaved }) {
  const [cost, setCost] = useState(order.cost_vnd)
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api(`/lab-orders/${order.id}/receive`, { method: 'POST', body: { cost_vnd: cost } })
    onSaved()
  })
  return (
    <Modal title={`Nhận hàng labo: ${order.description}`} onClose={onClose} footer={footer(onClose, 'Đã nhận', busy, save)}>
      <p className="text-sm">{order.customer_name}{order.tooth && ` · răng ${order.tooth}`}{order.shade && ` · màu ${order.shade}`}</p>
      <Field label="Giá theo phiếu giao của labo" hint="Ghi vào công nợ labo"><MoneyInput value={cost} onChange={setCost} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** Cancel a voucher or a goods receipt with a reason. */
export function VoidReasonDialog({ title, path, onClose, onDone }) {
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api(path, { method: 'POST', body: { reason: reason.trim() } })
    onDone()
  })
  return (
    <Modal title={title} onClose={onClose} footer={footer(onClose, 'Hủy phiếu', busy || !reason.trim(), save, 'danger')}>
      <Field label="Lý do (bắt buộc)"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></Field>
      <p className="text-xs text-slate-500">Số phiếu vẫn giữ, đánh dấu đã hủy.</p>
      <ErrorBanner error={error} />
    </Modal>
  )
}
