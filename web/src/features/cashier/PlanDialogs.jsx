import { can } from '../../lib/labels.js'
import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { addDays, servicePrice, todayIn, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { useAction, useLoad } from '../settings/common.jsx'
import { MoneyInput } from './common.jsx'

const blankLine = (service) => ({
  key: crypto.randomUUID(), service_id: service?.id || '', tooth: '', quantity: 1,
  unit_price_vnd: service?.price_vnd || 0, discount_vnd: 0, description: '',
})
const lineAmount = (l) => l.unit_price_vnd * l.quantity - l.discount_vnd

function useCatalog(branch) {
  const [services, setServices] = useState([])
  const [doctors, setDoctors] = useState([])
  const [error, setError] = useState(null)
  useEffect(() => {
    Promise.all([api('/services', { params: { branch_id: branch.id } }), api('/employees', { params: { branch_id: branch.id, visiting: true } })])
      .then(([s, e]) => {
        setServices(s.filter((x) => x.is_active))
        setDoctors(e.filter((x) => x.is_active && ['doctor', 'technician'].includes(x.department)))
      })
      .catch((err) => setError(errorText(err)))
  }, [branch.id])
  return { services, doctors, error }
}

/** New quote: lines of service, teeth, quantity, price and discount. */
export function PlanDialog({ branch, customer, me, onClose, onSaved }) {
  const { services, doctors, error: loadError } = useCatalog(branch)
  const [title, setTitle] = useState('')
  const [doctor, setDoctor] = useState(me.employee_id || '')
  const [second, setSecond] = useState('')
  const [byStage, setByStage] = useState(false)
  const [note, setNote] = useState('')
  const [lines, setLines] = useState([blankLine()])
  const { busy, error, run } = useAction()
  const byId = Object.fromEntries(services.map((s) => [s.id, s]))
  const total = lines.reduce((sum, l) => sum + lineAmount(l), 0)
  const update = (key, change) => setLines((all) => all.map((l) => (l.key === key ? { ...l, ...change } : l)))

  const save = () => run(async () => {
    const plan = await api('/finance/plans', {
      method: 'POST',
      body: {
        branch_id: branch.id, customer_id: customer.id, title: title.trim(), doctor_employee_id: doctor || null,
        assistant_employee_id: second || null, sales_by_stage: byStage, note: note.trim() || null,
        items: lines.map((l) => ({
          service_id: l.service_id, tooth: l.tooth.trim() || null, quantity: l.quantity,
          unit_price_vnd: l.unit_price_vnd, discount_vnd: l.discount_vnd, description: l.description.trim() || null,
        })),
      },
    })
    onSaved(plan)
  })

  return (
    <Modal wide title={`Kế hoạch điều trị · ${customer.full_name}`} onClose={onClose}
           footer={<>
             <span className="mr-auto text-sm">Tổng <span className="font-semibold">{vnd(total)}</span></span>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !title.trim() || lines.some((l) => !l.service_id)} onClick={save}>Lưu báo giá</Button>
           </>}>
      <ErrorBanner error={loadError} />
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Tên kế hoạch"><input className={inputClass} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder="VD: Implant răng 36, trám 2 răng" /></Field>
        <Field label="Bác sĩ chính">
          <select className={inputClass} value={doctor} onChange={(e) => { setDoctor(e.target.value); if (e.target.value === second) setSecond('') }}>
            <option value="">Chưa chọn</option>
            {doctors.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
          </select>
        </Field>
        <Field label="Bác sĩ phụ">
          <select className={inputClass} value={second} onChange={(e) => setSecond(e.target.value)}>
            <option value="">Không có</option>
            {doctors.filter((d) => d.id !== doctor).map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
          </select>
        </Field>
      </div>
      <div className="space-y-2">
        <div className="hidden grid-cols-[1fr_5rem_3.5rem_8rem_7rem_6rem_1.5rem] gap-2 text-xs font-medium text-slate-500 sm:grid">
          <span>Dịch vụ</span><span>Răng</span><span>SL</span><span>Đơn giá</span><span>Giảm</span><span className="text-right">Thành tiền</span><span />
        </div>
        {lines.map((l) => (
          <div key={l.key} className="grid grid-cols-2 gap-2 rounded-lg border border-slate-200 p-2 sm:grid-cols-[1fr_5rem_3.5rem_8rem_7rem_6rem_1.5rem] sm:items-center sm:border-0 sm:p-0">
            <select className={`${inputClass} col-span-2 sm:col-span-1`} value={l.service_id} aria-label="Dịch vụ"
                    onChange={(e) => update(l.key, { service_id: e.target.value, unit_price_vnd: byId[e.target.value]?.price_vnd || 0 })}>
              <option value="">Chọn dịch vụ…</option>
              {services.map((s) => <option key={s.id} value={s.id}>{s.name} · {servicePrice(s)}</option>)}
            </select>
            <input className={inputClass} value={l.tooth} placeholder="VD: 36" aria-label="Răng" maxLength={64}
                   onChange={(e) => update(l.key, { tooth: e.target.value })} />
            <input className={inputClass} type="number" min={1} max={100} value={l.quantity} aria-label="Số lượng"
                   onChange={(e) => update(l.key, { quantity: Math.max(1, Number(e.target.value) || 1) })} />
            <MoneyInput value={l.unit_price_vnd} aria-label="Đơn giá"
                        onChange={(v) => update(l.key, { unit_price_vnd: v })} />
            <MoneyInput value={l.discount_vnd} aria-label="Giảm giá" placeholder="0"
                        onChange={(v) => update(l.key, { discount_vnd: v })} />
            <span className="text-right text-sm tabular-nums">{vnd(lineAmount(l))}</span>
            <button type="button" className="text-slate-400 hover:text-rose-600 disabled:opacity-30" aria-label="Xóa dòng"
                    disabled={lines.length === 1} onClick={() => setLines((all) => all.filter((x) => x.key !== l.key))}>✕</button>
          </div>
        ))}
        <Button className="text-xs" onClick={() => setLines((all) => [...all, blankLine()])}>+ Thêm dòng</Button>
        {!can(me, 'discounts.approve') && (
          <p className="text-xs text-slate-500">Giảm trên 10% một dòng cần chủ hoặc quản lý duyệt.</p>
        )}
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-0.5" checked={byStage} onChange={(e) => setByStage(e.target.checked)} />
        <span>Ghi doanh số theo từng giai đoạn (niềng răng, implant…)
          <span className="block text-xs text-slate-500">
            {byStage ? 'Mỗi dòng là một giai đoạn, vào doanh số khi bắt đầu hoặc làm xong dòng đó.' : 'Không chọn: cả kế hoạch vào doanh số ngày khách đồng ý.'}
          </span>
        </span>
      </label>
      <Field label="Ghi chú cho khách / bác sĩ">
        <textarea className={inputClass} rows={2} value={note} onChange={(e) => setNote(e.target.value)} maxLength={2000} />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** Payment schedule: deposit then monthly installments, adding up to the plan value. */
export function InstallmentsDialog({ plan, today, onClose, onSaved }) {
  const [rows, setRows] = useState(() => (plan.installments.length
    ? plan.installments.map((i) => ({ ...i, key: i.id }))
    : [{ key: 'd', due_day: today, amount_vnd: plan.value_vnd, note: 'Thanh toán' }]))
  const [deposit, setDeposit] = useState(Math.round(plan.value_vnd * 0.3 / 100000) * 100000)
  const [months, setMonths] = useState(6)
  const { busy, error, run } = useAction()
  const total = rows.reduce((s, r) => s + (r.amount_vnd || 0), 0)
  const diff = plan.value_vnd - total

  const split = () => {
    const rest = plan.value_vnd - deposit
    const each = Math.floor(rest / months / 1000) * 1000
    const out = [{ key: 'dep', due_day: today, amount_vnd: deposit, note: 'Đặt cọc' }]
    for (let m = 1; m <= months; m++) {
      const [y, mo, d] = today.split('-').map(Number)
      const date = new Date(Date.UTC(y, mo - 1 + m, Math.min(d, 28)))
      out.push({ key: `m${m}`, due_day: date.toISOString().slice(0, 10),
        amount_vnd: m === months ? rest - each * (months - 1) : each, note: `Kỳ ${m}` })
    }
    setRows(out.filter((r) => r.amount_vnd > 0))
  }
  const save = () => run(async () => {
    onSaved(await api(`/finance/plans/${plan.id}/installments`, {
      method: 'PUT', body: { installments: rows.map(({ due_day, amount_vnd, note }) => ({ due_day, amount_vnd, note: note || null })) },
    }))
  })

  return (
    <Modal title={`Lịch trả góp · ${plan.title}`} onClose={onClose}
           footer={<>
             <span className={`mr-auto text-sm ${diff ? 'text-rose-700' : 'text-slate-600'}`}>
               {diff ? `Còn lệch ${vnd(Math.abs(diff))} so với ${vnd(plan.value_vnd)}` : `Khớp tổng ${vnd(plan.value_vnd)}`}
             </span>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || diff !== 0} onClick={save}>Lưu lịch</Button>
           </>}>
      <div className="flex flex-wrap items-end gap-2 rounded-lg bg-slate-50 p-3">
        <Field label="Đặt cọc"><MoneyInput value={deposit} onChange={setDeposit} /></Field>
        <Field label="Số tháng">
          <input className={`${inputClass} w-20`} type="number" min={1} max={36} value={months}
                 onChange={(e) => setMonths(Math.min(36, Math.max(1, Number(e.target.value) || 1)))} />
        </Field>
        <Button onClick={split}>Chia đều</Button>
      </div>
      <div className="space-y-2">
        {rows.map((r) => (
          <div key={r.key} className="grid grid-cols-[9rem_1fr_1fr_1.5rem] items-center gap-2">
            <input type="date" className={inputClass} value={r.due_day} aria-label="Ngày đến hạn"
                   onChange={(e) => setRows((all) => all.map((x) => (x.key === r.key ? { ...x, due_day: e.target.value } : x)))} />
            <MoneyInput value={r.amount_vnd} aria-label="Số tiền"
                        onChange={(v) => setRows((all) => all.map((x) => (x.key === r.key ? { ...x, amount_vnd: v } : x)))} />
            <input className={inputClass} value={r.note || ''} placeholder="Ghi chú" aria-label="Ghi chú"
                   onChange={(e) => setRows((all) => all.map((x) => (x.key === r.key ? { ...x, note: e.target.value } : x)))} />
            <button type="button" className="text-slate-400 hover:text-rose-600" aria-label="Xóa kỳ"
                    onClick={() => setRows((all) => all.filter((x) => x.key !== r.key))}>✕</button>
          </div>
        ))}
        <Button className="text-xs" onClick={() => setRows((all) => [...all, {
          key: crypto.randomUUID(), due_day: addDays(all.at(-1)?.due_day || today, 30), amount_vnd: Math.max(diff, 0), note: '',
        }])}>+ Thêm kỳ</Button>
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** Mark a plan line done, optionally in one of the customer's completed visits (so it is not billed twice). */
export function ItemDoneDialog({ item, visits, branch, onClose, onSaved }) {
  const { doctors } = useCatalog(branch)
  const [bookingId, setBookingId] = useState('')
  const [employeeId, setEmployeeId] = useState('')
  // Lot-tracked materials (implants): which one was placed, for the patient's record.
  const [tracked] = useLoad(() => (item.service_id
    ? api(`/service-materials/${item.service_id}/lots`, { params: { branch_id: branch.id } }).catch(() => [])
    : Promise.resolve([])), [item.service_id, branch.id])
  const [lots, setLots] = useState({})
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    const chosen = Object.fromEntries(Object.entries(lots).filter(([, v]) => v))
    onSaved(await api(`/finance/plan-items/${item.id}/done`, {
      method: 'POST',
      body: { booking_id: bookingId || null, employee_id: bookingId ? null : employeeId || null,
        lots: Object.keys(chosen).length ? chosen : null },
    }))
  })
  return (
    <Modal title={`Đã làm: ${item.service_name}${item.tooth ? ` · răng ${item.tooth}` : ''}`} onClose={onClose}
           footer={<>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="success" disabled={busy} onClick={save}>Xác nhận đã làm · {vnd(item.amount_vnd)}</Button>
           </>}>
      <p className="text-sm text-slate-600">Từ lúc này khoản {vnd(item.amount_vnd)} được tính vào số khách phải trả.</p>
      {visits.length > 0 && (
        <Field label="Làm trong lượt hẹn" hint="Chọn lượt hẹn đã hoàn thành để không tính tiền hai lần; hoa hồng của người làm tính theo giá kế hoạch.">
          <select className={inputClass} value={bookingId} onChange={(e) => setBookingId(e.target.value)}>
            <option value="">Không gắn lượt hẹn nào</option>
            {visits.map((v) => <option key={v.booking_id} value={v.booking_id}>{v.when} · {v.description} · {v.employee_name} · {vnd(v.amount_vnd)}</option>)}
          </select>
        </Field>
      )}
      {(tracked || []).map((m) => (
        <Field key={m.material_id} label={`${m.name} đã dùng (${m.quantity} ${m.unit})`}
               hint={m.lots.length ? 'Chọn đúng số seri trên vỏ để truy xuất sau này' : 'Kho không còn: nhập hàng hoặc kiểm kê sau'}>
          <select className={inputClass} value={lots[m.material_id] || ''}
                  onChange={(e) => setLots((l) => ({ ...l, [m.material_id]: e.target.value }))}>
            <option value="">Tự chọn (lô hết hạn sớm nhất)</option>
            <option value="none">Không dùng ở lần này</option>
            {m.lots.map((l) => (
              <option key={l.id} value={l.id} disabled={l.expired}>
                {l.lot_no || 'không số'} · còn {l.left}{l.expiry_day ? ` · HSD ${l.expiry_day.split('-').reverse().join('/')}` : ''}{l.expired ? ' · hết hạn' : ''}
              </option>
            ))}
          </select>
        </Field>
      ))}
      {!bookingId && (
        <Field label="Người làm">
          <select className={inputClass} value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}>
            <option value="">Chưa chọn</option>
            {doctors.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
          </select>
        </Field>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** Sell a service package (gói dịch vụ): it becomes a plan the customer has agreed to, one line per session. */
export function SellPackageDialog({ branch, customer, me, onClose, onSaved }) {
  const [packages, setPackages] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [packageId, setPackageId] = useState('')
  const [price, setPrice] = useState(0)
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()
  useEffect(() => {
    api('/packages').then(setPackages).catch((err) => setLoadError(errorText(err)))
  }, [])
  const pkg = (packages || []).find((p) => p.id === packageId)
  const manager = can(me, 'discounts.approve')
  const discountPct = pkg && pkg.price_vnd ? ((pkg.price_vnd - price) * 100) / pkg.price_vnd : 0
  const tooMuch = discountPct > 10 && !manager
  const choose = (id) => {
    setPackageId(id)
    setPrice((packages || []).find((p) => p.id === id)?.price_vnd || 0)
  }
  const expiry = pkg?.valid_days ? addDays(todayIn(branch.timezone), pkg.valid_days - 1) : null

  const save = () => run(async () => {
    const plan = await api('/finance/packages/sell', {
      method: 'POST',
      body: { branch_id: branch.id, customer_id: customer.id, package_id: packageId,
              price_vnd: price === pkg.price_vnd ? null : price, note: note.trim() || null },
    })
    onSaved(plan)
  })

  return (
    <Modal title={`Bán gói · ${customer.full_name}`} onClose={onClose}
           footer={<>
             <Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !pkg || tooMuch} onClick={save}>Bán gói {pkg && vnd(price)}</Button>
           </>}>
      <ErrorBanner error={loadError} />
      {packages && packages.length === 0 && (
        <p className="text-sm text-slate-500">Chưa có gói nào đang bán. Chủ spa thêm gói ở Cấu hình → Gói dịch vụ.</p>
      )}
      <div className="space-y-2" role="radiogroup" aria-label="Chọn gói">
        {(packages || []).map((p) => (
          <label key={p.id} className={`flex cursor-pointer gap-3 rounded-lg border p-3 text-sm ${packageId === p.id ? 'border-indigo-500 bg-indigo-50' : 'border-slate-200 hover:bg-slate-50'}`}>
            <input type="radio" name="package" checked={packageId === p.id} onChange={() => choose(p.id)} className="mt-1" />
            <span className="flex-1">
              <span className="flex justify-between gap-2">
                <span className="font-medium text-slate-900">{p.name}</span>
                <span className="font-medium tabular-nums">{vnd(p.price_vnd)}</span>
              </span>
              <span className="block text-xs text-slate-600">{p.items.map((i) => `${i.sessions} × ${i.service_name}`).join(' + ')}</span>
              <span className="block text-xs text-slate-500">
                {p.valid_days ? `Dùng trong ${p.valid_days} ngày` : 'Không hạn'}
                {p.saving_vnd > 0 && ` · tiết kiệm ${vnd(p.saving_vnd)} so với mua lẻ`}
              </span>
            </span>
          </label>
        ))}
      </div>
      {pkg && (
        <>
          <Field label="Giá bán" hint={tooMuch ? 'Giảm quá 10% cần chủ spa hoặc quản lý.' : expiry ? `Hạn dùng đến hết ${expiry.split('-').reverse().join('/')}.` : null}>
            <MoneyInput value={price} onChange={setPrice} />
          </Field>
          <Field label="Ghi chú"><input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Không bắt buộc" /></Field>
          <p className="text-xs text-slate-500">Sau khi bán, bấm “Thu cho kế hoạch” trên thẻ gói để thu tiền (trả đủ hoặc trả góp).</p>
        </>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}
