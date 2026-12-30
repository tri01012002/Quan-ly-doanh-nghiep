import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { servicesByCategory } from '../../lib/labels.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, LIVE, Td, Th, toInt, useAction, useLoad } from '../settings/common.jsx'

const STATE_BADGE = {
  proposed: 'bg-amber-100 text-amber-800', planned: 'bg-slate-100 text-slate-700', booked: 'bg-slate-100 text-slate-700',
  in_progress: 'bg-indigo-100 text-indigo-800', done: 'bg-emerald-100 text-emerald-800', cancelled: 'bg-slate-100 text-slate-500',
}
const small = '!px-2 !py-0.5 text-xs'

/** Dịch vụ khách hàng: what each customer is to have or has had, for whoever does the work. The server only sends the
 *  lines in this account's scope, and says for each line which buttons apply (``can``). */
export default function CustomerServicesPage({ me, branch }) {
  const [state, setState] = useState('')
  const [q, setQ] = useState('')
  const [days, setDays] = useState(60)
  const [data, loadError, reload] = useLoad(
    () => api('/customer-services', { params: { branch_id: branch.id, days } }), [branch.id, days], LIVE)
  const [dialog, setDialog] = useState(null) // { type, row }
  const [notice, setNotice] = useState(null)
  const { busy, error, setError, run } = useAction()

  const needle = q.trim().toLowerCase()
  const rows = (data?.rows || []).filter((r) => (!state || r.state === state)
    && (!needle || `${r.customer_name || ''} ${r.service_name || ''}`.toLowerCase().includes(needle)))
  const act = (fn, text) => run(async () => { await fn(); setNotice(text); await reload() })
  const start = (r) => act(() => api(`/customer-services/${r.id}`, { method: 'PATCH', body: { started: true } }), `Đã bắt đầu ${r.service_name}.`)
  const saved = (text) => { setDialog(null); setNotice(text); reload() }

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-4 sm:p-6">
        <div className="flex flex-wrap items-center gap-3">
          <div className="mr-auto">
            <h1 className="text-lg font-semibold text-slate-900">Dịch vụ khách hàng · {branch.name}</h1>
            <p className="text-sm text-slate-500">Dịch vụ khách đang làm và đã làm. Dịch vụ thêm mới chờ khách xác nhận rồi mới tính vào kế hoạch và thu tiền.</p>
          </div>
          {data?.can_add && <Button variant="primary" onClick={() => setDialog({ type: 'add' })}>+ Thêm dịch vụ</Button>}
        </div>
        {notice && (
          <div role="status" className="flex items-start justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            <span>{notice}</span><button type="button" onClick={() => setNotice(null)} aria-label="Đóng">✕</button>
          </div>
        )}
        <ErrorBanner error={loadError || error} onClose={error ? () => setError(null) : undefined} />
        <div className="flex flex-wrap items-center gap-2">
          <input className={`${inputClass} !w-64`} placeholder="Tìm khách hoặc dịch vụ" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Tìm khách hoặc dịch vụ" />
          <select className={`${inputClass} !w-auto`} value={state} onChange={(e) => setState(e.target.value)} aria-label="Trạng thái">
            <option value="">Mọi trạng thái</option>
            {Object.entries(data?.states || {}).map(([k, v]) => <option key={k} value={k}>{v}{data.counts?.[k] ? ` (${data.counts[k]})` : ''}</option>)}
          </select>
          <select className={`${inputClass} !w-auto`} value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Khoảng thời gian">
            {[[30, '30 ngày qua'], [60, '60 ngày qua'], [180, '6 tháng qua'], [366, '1 năm qua']].map(([d, l]) => <option key={d} value={d}>{l}</option>)}
          </select>
        </div>
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr><Th>Khách</Th><Th>Dịch vụ</Th><Th>Người thực hiện</Th><Th>Trạng thái</Th><Th>Ghi chú, kết quả</Th><Th /></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!data && !loadError && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
              {data && rows.length === 0 && <tr><Td colSpan={6} className="text-slate-500">Chưa có dịch vụ nào.</Td></tr>}
              {rows.map((r) => (
                <tr key={`${r.kind}-${r.id}`}>
                  <Td className="font-medium text-slate-900">{r.customer_name || '—'}</Td>
                  <Td>
                    <div>{r.service_name}{r.quantity > 1 && ` × ${r.quantity}`}</div>
                    <div className="text-xs text-slate-500">
                      {[r.amount_vnd != null && vnd(r.amount_vnd), r.description !== r.service_name && r.description, fmtDateTime(r.at, branch.timezone)].filter(Boolean).join(' · ')}
                    </div>
                  </Td>
                  <Td>{r.employee_name || <span className="text-slate-400">Chưa giao</span>}</Td>
                  <Td><Badge className={STATE_BADGE[r.state]}>{r.state_label}</Badge></Td>
                  <Td className="max-w-xs text-slate-600">
                    {r.work_note && <div className="line-clamp-2">{r.work_note}</div>}
                    {r.result_note && <div className="line-clamp-2 text-emerald-800">Kết quả: {r.result_note}</div>}
                  </Td>
                  <Td>
                    <div className="flex flex-wrap justify-end gap-1">
                      {r.can.start && <Button className={small} disabled={busy} onClick={() => start(r)}>Bắt đầu</Button>}
                      {r.can.complete && <Button variant="success" className={small} onClick={() => setDialog({ type: 'complete', row: r })}>Hoàn thành</Button>}
                      {(r.can.edit || r.can.notes) && <Button className={small} onClick={() => setDialog({ type: 'edit', row: r })}>Sửa</Button>}
                      {r.can.cancel && <Button variant="danger" className={small} onClick={() => setDialog({ type: 'cancel', row: r })}>Hủy</Button>}
                      {r.can.confirm && <a className="self-center text-xs text-indigo-700 underline" href={`#/cashier/${r.customer_id}`}>Xác nhận với khách</a>}
                      <Button variant="ghost" className={small} onClick={() => setDialog({ type: 'history', row: r })}>Lịch sử</Button>
                    </div>
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
      {dialog?.type === 'add' && <AddDialog me={me} branch={branch} choosePerformer={data.can_choose_performer} onClose={() => setDialog(null)}
                                            onSaved={(r) => saved(`Đã thêm ${r.service_name} cho ${r.customer_name || 'khách'}, chờ khách xác nhận.`)} />}
      {dialog?.type === 'edit' && <EditDialog branch={branch} row={dialog.row} onClose={() => setDialog(null)} onSaved={() => saved('Đã lưu thay đổi.')} />}
      {dialog?.type === 'complete' && <CompleteDialog row={dialog.row} onClose={() => setDialog(null)} onSaved={() => saved(`Đã hoàn thành ${dialog.row.service_name}.`)} />}
      {dialog?.type === 'history' && <HistoryDialog row={dialog.row} tz={branch.timezone} onClose={() => setDialog(null)} />}
      {dialog?.type === 'cancel' && (
        <Modal title={`Hủy ${dialog.row.service_name}`} onClose={() => setDialog(null)}
               footer={<><Button variant="ghost" onClick={() => setDialog(null)}>Thôi</Button>
                 <Button variant="danger" disabled={busy} onClick={() => run(async () => { await api(`/customer-services/${dialog.row.id}/cancel`, { method: 'POST' }); saved('Đã hủy dịch vụ.') })}>Hủy dịch vụ</Button></>}>
          <ErrorBanner error={error} />
          <p className="text-sm text-slate-700">Bỏ {dialog.row.service_name} của {dialog.row.customer_name}. Dòng này vẫn còn trong lịch sử.</p>
        </Modal>
      )}
    </div>
  )
}

function ServiceSelect({ services, value, onChange }) {
  return (
    <select className={inputClass} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Chọn dịch vụ</option>
      {servicesByCategory(services).map(([label, list]) => (
        <optgroup key={label} label={label}>{list.map((s) => <option key={s.id} value={s.id}>{s.name}{s.price_vnd ? ` · ${vnd(s.price_vnd)}` : ''}</option>)}</optgroup>
      ))}
    </select>
  )
}

const loadServices = (branch) => api('/services', { params: { branch_id: branch.id } })
const loadStaff = (branch) => api('/employees', { params: { branch_id: branch.id, visiting: true } })
  .then((rows) => rows.filter((e) => ['technician', 'doctor', 'assistant'].includes(e.department)))

function AddDialog({ me, branch, choosePerformer, onClose, onSaved }) {
  const [services] = useLoad(() => loadServices(branch), [branch.id])
  const [staff] = useLoad(() => (choosePerformer ? loadStaff(branch) : Promise.resolve([])), [branch.id])
  const [q, setQ] = useState('')
  const [found, setFound] = useState([])
  const [customer, setCustomer] = useState(null)
  const [form, setForm] = useState({ service_id: '', quantity: 1, employee_id: '', work_note: '' })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  useEffect(() => {
    if (customer) return undefined
    const timer = setTimeout(() => api('/customer-services/customers', { params: { q, branch_id: branch.id } }).then(setFound).catch(() => setFound([])), 250)
    return () => clearTimeout(timer)
  }, [q, customer, branch.id])
  const save = () => run(async () => {
    onSaved(await api('/customer-services', { method: 'POST', body: {
      customer_id: customer.id, service_id: form.service_id, branch_id: branch.id, quantity: toInt(form.quantity) || 1,
      employee_id: form.employee_id || null, work_note: form.work_note.trim() || null } }))
  })
  return (
    <Modal title="Thêm dịch vụ cho khách" onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !customer || !form.service_id || (choosePerformer && !form.employee_id && !me.employee_id)} onClick={save}>Thêm</Button></>}>
      <Field label="Khách">
        {customer ? (
          <div className="flex items-center justify-between rounded-lg border border-slate-300 px-3 py-2 text-sm">{customer.full_name}
            <button type="button" className="text-xs text-indigo-600 hover:underline" onClick={() => setCustomer(null)}>Đổi</button></div>
        ) : (
          <>
            <input className={inputClass} value={q} placeholder="Tìm trong danh sách khách của bạn" onChange={(e) => setQ(e.target.value)} />
            <span className="mt-1 block max-h-40 overflow-y-auto rounded-lg border border-slate-200">
              {found.length === 0 && <span className="block px-3 py-2 text-xs text-slate-500">Không có khách phù hợp trong phạm vi của bạn.</span>}
              {found.map((c) => (
                <button key={c.id} type="button" className="block w-full px-3 py-1.5 text-left text-sm hover:bg-slate-50" onClick={() => setCustomer(c)}>
                  {c.full_name}{c.code && <span className="ml-1 text-xs text-slate-500">{c.code}</span>}
                </button>
              ))}
            </span>
          </>
        )}
      </Field>
      <div className="grid grid-cols-[1fr_6rem] gap-3">
        <Field label="Dịch vụ" hint="Giá theo bảng giá của spa."><ServiceSelect services={services || []} value={form.service_id} onChange={(v) => setForm((f) => ({ ...f, service_id: v }))} /></Field>
        <Field label="Số lượng"><input type="number" min="1" max="100" className={inputClass} value={form.quantity} onChange={set('quantity')} /></Field>
      </div>
      {choosePerformer && (
        <Field label="Người thực hiện">
          <select className={inputClass} value={form.employee_id} onChange={set('employee_id')}>
            <option value="">{me.employee_id ? 'Tôi' : 'Chọn nhân viên'}</option>
            {(staff || []).map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
          </select>
        </Field>
      )}
      <Field label="Ghi chú (không bắt buộc)"><textarea className={inputClass} rows={2} maxLength={2000} value={form.work_note} onChange={set('work_note')} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

function EditDialog({ branch, row, onClose, onSaved }) {
  const visit = row.kind === 'visit'
  const [services] = useLoad(() => (row.can.edit ? loadServices(branch) : Promise.resolve([])), [branch.id])
  const [staff] = useLoad(() => (row.can.performer ? loadStaff(branch) : Promise.resolve([])), [branch.id])
  const first = { service_id: row.service_id || '', quantity: row.quantity, employee_id: row.employee_id || '', work_note: row.work_note || '', result_note: row.result_note || '' }
  const [form, setForm] = useState(first)
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const changed = Object.fromEntries(Object.entries(form).filter(([k, v]) => String(v) !== String(first[k])).map(([k, v]) => [k, k === 'quantity' ? toInt(v) : v || null]))
  const save = () => run(async () => {
    await api(visit ? `/customer-services/visits/${row.id}` : `/customer-services/${row.id}`, { method: 'PATCH', body: changed })
    onSaved()
  })
  return (
    <Modal title={`${row.service_name} · ${row.customer_name || ''}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || Object.keys(changed).length === 0} onClick={save}>Lưu</Button></>}>
      {row.can.edit && (
        <fieldset disabled={!row.can.charge} className="grid min-w-0 grid-cols-[1fr_6rem] gap-3">
          <Field label="Dịch vụ" hint={row.can.charge ? undefined : 'Khách đã xác nhận: đổi dịch vụ, số lượng cần lễ tân hoặc quản lý.'}>
            <ServiceSelect services={services || []} value={form.service_id} onChange={(v) => setForm((f) => ({ ...f, service_id: v }))} /></Field>
          <Field label="Số lượng"><input type="number" min="1" max="100" className={inputClass} value={form.quantity} onChange={set('quantity')} /></Field>
        </fieldset>
      )}
      {row.can.performer && (
        <Field label="Người thực hiện">
          <select className={inputClass} value={form.employee_id} onChange={set('employee_id')}>
            <option value="">Chưa giao</option>
            {row.employee_id && !(staff || []).some((e) => e.id === row.employee_id) && <option value={row.employee_id}>{row.employee_name}</option>}
            {(staff || []).map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
          </select>
        </Field>
      )}
      {(row.can.notes || row.can.edit) && <Field label="Ghi chú thực hiện"><textarea className={inputClass} rows={3} maxLength={2000} value={form.work_note} onChange={set('work_note')} /></Field>}
      {row.can.notes && <Field label="Kết quả"><textarea className={inputClass} rows={2} maxLength={2000} value={form.result_note} onChange={set('result_note')} /></Field>}
      <ErrorBanner error={error} />
    </Modal>
  )
}

function CompleteDialog({ row, onClose, onSaved }) {
  const [form, setForm] = useState({ work_note: row.work_note || '', result_note: row.result_note || '' })
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    if (row.kind === 'visit') {
      if (form.work_note !== (row.work_note || '') || form.result_note !== (row.result_note || '')) {
        await api(`/customer-services/visits/${row.id}`, { method: 'PATCH', body: { work_note: form.work_note || null, result_note: form.result_note || null } })
      }
      await api(`/bookings/${row.id}/complete`, { method: 'POST', body: {} })
    } else {
      await api(`/customer-services/${row.id}/complete`, { method: 'POST', body: { work_note: form.work_note || null, result_note: form.result_note || null } })
    }
    onSaved()
  })
  return (
    <Modal title={`Hoàn thành ${row.service_name}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="success" disabled={busy} onClick={save}>Xác nhận hoàn thành</Button></>}>
      <p className="text-sm text-slate-600">Khách {row.customer_name}. Hoa hồng tính theo chính sách của spa.</p>
      <Field label="Đã làm gì"><textarea className={inputClass} rows={2} maxLength={2000} value={form.work_note} onChange={(e) => setForm((f) => ({ ...f, work_note: e.target.value }))} /></Field>
      <Field label="Kết quả, phản ứng của khách"><textarea className={inputClass} rows={2} maxLength={2000} value={form.result_note} onChange={(e) => setForm((f) => ({ ...f, result_note: e.target.value }))} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

function HistoryDialog({ row, tz, onClose }) {
  const [rows, error] = useLoad(() => api(`/customer-services/${row.id}/history`), [row.id])
  return (
    <Modal title={`Lịch sử · ${row.service_name}`} onClose={onClose} footer={<Button onClick={onClose}>Đóng</Button>}>
      <ErrorBanner error={error} />
      {rows?.length === 0 && <p className="text-sm text-slate-500">Chưa có thay đổi nào.</p>}
      <ul className="space-y-3 text-sm">
        {(rows || []).map((h) => (
          <li key={h.id}>
            <p className="text-xs text-slate-500">{h.actor || 'Hệ thống'} · {fmtDateTime(h.at, tz)}</p>
            {h.changes.map((c, i) => <p key={i} className="text-slate-700">{c.label}: {String(c.before ?? '—')} → <b>{String(c.after ?? '—')}</b></p>)}
          </li>
        ))}
      </ul>
    </Modal>
  )
}
