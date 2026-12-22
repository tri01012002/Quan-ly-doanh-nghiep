import { useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { BASES, rateText } from '../settings/CommissionSection.jsx'
import { dmy } from '../cashier/common.jsx'
import { monthBounds, monthLabel, ReasonDialog, Stat } from './shared.jsx'

/** Quản lý cộng tác viên: mã giới thiệu, khách đã giới thiệu, doanh thu, hoa hồng phát sinh / đã trả / còn nợ. */
export default function Collaborators({ branch, month }) {
  const [data, error, reload] = useLoad(() => api('/collaborators/overview', { params: { branch_id: branch.id, month } }), [branch.id, month])
  const [edit, setEdit] = useState(null) // {} new, or a row
  const [lock, setLock] = useState(null)
  const [open, setOpen] = useState(null)
  const action = useAction()
  if (error) return <ErrorBanner error={error} />
  if (!data) return <p className="text-sm text-slate-500">Đang tải…</p>
  const t = data.totals
  return (
    <div className="space-y-4">
      <ErrorBanner error={action.error} onClose={() => action.setError(null)} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="CTV đang hoạt động" value={data.rows.filter((r) => r.is_active).length} hint={`${data.rows.length} tổng`} />
        <Stat label="Khách đã giới thiệu" value={t.customers_total} />
        <Stat label={`Doanh thu ${monthLabel(month).toLowerCase()}`} value={vnd(t.revenue_vnd)} />
        <Stat label="Hoa hồng tháng này" value={vnd(t.month_commission_vnd)} strong />
        <Stat label="Còn nợ CTV (tháng đã chốt)" value={vnd(t.owed_vnd)} hint={`Phát sinh ${vnd(t.accrued_vnd)} · đã trả ${vnd(t.paid_vnd)}`} />
      </div>
      <Card className="overflow-x-auto">
        <div className="flex items-center border-b border-slate-200 px-4 py-2">
          <h3 className="text-sm font-semibold text-slate-900">Cộng tác viên</h3>
          {data.can_manage && <Button variant="primary" className="ml-auto px-3 py-1 text-xs" onClick={() => setEdit({})}>+ Thêm CTV</Button>}
        </div>
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Mã giới thiệu</Th><Th>Họ tên</Th><Th>Điện thoại</Th><Th className="text-right">Khách</Th><Th className="text-right">DV trong tháng</Th>
              <Th className="text-right">Doanh thu tháng</Th><Th className="text-right">HH tháng</Th><Th className="text-right">Phát sinh / đã trả</Th>
              <Th className="text-right">Còn nợ</Th><Th>Trạng thái</Th><Th /></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.rows.length === 0 && <tr><Td colSpan={11} className="text-slate-500">Chưa có cộng tác viên nào. Bấm “+ Thêm CTV” để tạo mã giới thiệu.</Td></tr>}
            {data.rows.map((r) => (
              <tr key={r.employee_id} className={r.is_active ? '' : 'text-slate-400'}>
                <Td className="font-mono font-semibold">{r.code}</Td>
                <Td><button type="button" className="font-medium text-indigo-700 hover:underline" onClick={() => setOpen(r.employee_id)}>{r.full_name}</button>
                  {r.own_rules > 0 && <Badge className="ml-2 bg-indigo-50 text-indigo-700">mức riêng</Badge>}</Td>
                <Td>{r.phone || '–'}</Td>
                <Td className="text-right">{r.customers_total}</Td><Td className="text-right">{r.services || '–'}</Td>
                <Td className="text-right">{r.revenue_vnd ? vnd(r.revenue_vnd) : '–'}</Td>
                <Td className="text-right font-medium">{r.month_commission_vnd ? vnd(r.month_commission_vnd) : '–'}</Td>
                <Td className="text-right text-xs">{vnd(r.accrued_vnd)} / {vnd(r.paid_vnd)}</Td>
                <Td className={`text-right ${r.owed_vnd > 0 ? 'font-semibold text-rose-700' : ''}`}>{vnd(r.owed_vnd)}</Td>
                <Td>{r.is_active ? <Badge className="bg-emerald-100 text-emerald-800">Hoạt động</Badge> : <Badge className="bg-slate-200 text-slate-600">Đã khóa</Badge>}</Td>
                <Td className="whitespace-nowrap text-right text-xs">
                  {data.can_manage && <>
                    <button type="button" className="mr-2 text-indigo-600 hover:underline" onClick={() => setEdit(r)}>Sửa</button>
                    {r.is_active
                      ? <button type="button" className="text-rose-600 hover:underline" onClick={() => setLock(r)}>Khóa</button>
                      : <button type="button" className="text-emerald-700 hover:underline" onClick={() => action.run(async () => {
                        await api(`/collaborators/${r.employee_id}/active`, { method: 'POST', body: { active: true } }); reload()
                      })}>Mở khóa</button>}
                  </>}
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <CtvRates ctvs={data.rows} onChanged={reload} />
      <p className="text-xs text-slate-500">
        Mã giới thiệu (CTV001…) được gắn vào khách ở hồ sơ khách hàng (“Mã CTV giới thiệu”). Hoa hồng CTV tính theo mức “Cộng tác viên (CTV)” trong chính sách
        (chung, theo dịch vụ / nhóm, hoặc mức riêng của CTV), cùng quy trình chốt – duyệt – thanh toán với nhân viên. Khóa CTV: không gắn thêm khách mới; khách cũ và
        hoa hồng đã phát sinh giữ nguyên. “Còn nợ” = hoa hồng các tháng đã chốt − đã trả.
      </p>
      {edit && <EditDialog row={edit} branch={branch} nextCode={data.next_code} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload() }} />}
      {lock && (
        <ReasonDialog title={`Khóa CTV ${lock.full_name} (${lock.code})`} label="Lý do khóa" confirmLabel="Khóa" busy={action.busy}
                      onClose={() => setLock(null)} onSubmit={(reason) => action.run(async () => {
                        await api(`/collaborators/${lock.employee_id}/active`, { method: 'POST', body: { active: false, reason } }); setLock(null); reload()
                      })}>
          <p className="text-sm text-slate-600">Sau khi khóa, mã {lock.code} không gắn được cho khách mới. {lock.customers_total} khách đã giới thiệu và hoa hồng đã phát sinh giữ nguyên.</p>
        </ReasonDialog>
      )}
      {open && <Detail id={open} branch={branch} month={month} onClose={() => setOpen(null)} />}
    </div>
  )
}

/** Tỷ lệ & chính sách hoa hồng CTV: mức cho mọi CTV (mọi dịch vụ, một nhóm, một dịch vụ) và mức riêng từng CTV, theo ngày hiệu lực. */
function CtvRates({ ctvs, onChanged }) {
  const [data, error, reload] = useLoad(async () => {
    const [rates, services, settings] = await Promise.all([api('/collaborators/rates'), api('/services'), api('/commission-settings')])
    const groups = [...new Set([...settings.groups, ...services.map((x) => x.commission_group).filter(Boolean)])].sort()
    return { ...rates, services, groups }
  }, [])
  const [editing, setEditing] = useState(null)
  const action = useAction()
  if (error) return <ErrorBanner error={error} />
  if (!data) return null
  const scopeText = (r) => (r.service_id ? r.service_name || '—' : r.service_group ? `Nhóm ${r.service_group}` : 'Mọi dịch vụ')
  const remove = (r) => action.run(async () => {
    if (!window.confirm(`Xóa mức ${rateText(r)} (${r.employee_name || 'mọi CTV'} · ${scopeText(r)})?`)) return
    await api(`/collaborators/rates/${r.id}`, { method: 'DELETE' })
    reload(); onChanged()
  })
  return (
    <Card className="overflow-x-auto">
      <div className="flex items-center border-b border-slate-200 px-4 py-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Tỷ lệ & chính sách hoa hồng CTV</h3>
          <p className="text-xs text-slate-500">Ưu tiên: mức riêng của CTV → mức theo dịch vụ → theo nhóm dịch vụ → mức chung mọi CTV. Chưa có mức thì hoa hồng CTV bằng 0.</p>
        </div>
        {data.can_edit && <Button variant="primary" className="ml-auto px-3 py-1 text-xs" onClick={() => setEditing({})}>+ Đặt tỷ lệ</Button>}
      </div>
      <ErrorBanner error={action.error} onClose={() => action.setError(null)} />
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 bg-slate-50">
          <tr><Th>Áp dụng cho</Th><Th>Dịch vụ</Th><Th>Hiệu lực từ</Th><Th className="text-right">Mức</Th><Th /></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {data.rules.length === 0 && <tr><Td colSpan={5} className="text-slate-500">Chưa đặt tỷ lệ hoa hồng CTV nào.</Td></tr>}
          {data.rules.map((r) => (
            <tr key={r.id}>
              <Td className="font-medium text-slate-900">{r.employee_id ? `${r.employee_code} · ${r.employee_name}` : 'Mọi CTV'}</Td>
              <Td>{scopeText(r)}</Td>
              <Td>{r.effective_from ? dmy(r.effective_from) : 'Từ đầu'}</Td>
              <Td className="text-right font-medium">{rateText(r)}</Td>
              <Td className="whitespace-nowrap text-right text-xs">
                {data.can_edit && <>
                  <button type="button" className="mr-2 text-indigo-600 hover:underline" onClick={() => setEditing(r)}>Sửa</button>
                  <button type="button" className="text-rose-600 hover:underline" onClick={() => remove(r)}>Xóa</button>
                </>}
              </Td>
            </tr>
          ))}
        </tbody>
      </table>
      {editing && <RateDialog rule={editing} ctvs={ctvs} services={data.services} groups={data.groups}
                              onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload(); onChanged() }} />}
    </Card>
  )
}

function RateDialog({ rule, ctvs, services, groups, onClose, onSaved }) {
  const existing = Boolean(rule.id)
  const [form, setForm] = useState({
    employee_id: rule.employee_id || '',
    scope: rule.service_id || (rule.service_group ? `g=${rule.service_group}` : ''),
    kind: rule.kind === 'fixed' ? 'fixed' : 'percent',
    value: rule.id ? String(rule.kind === 'fixed' ? rule.amount_vnd : rule.percent ?? '').replace('.', ',') : '',
    base: rule.base || 'revenue',
    effective_from: '',
  })
  const { busy, error, setError, run } = useAction()
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const save = () => run(async () => {
    const n = Number(String(form.value).trim().replace(',', '.'))
    if (String(form.value).trim() === '' || Number.isNaN(n)) { setError('Nhập mức hoa hồng'); return }
    await api('/collaborators/rates', { method: 'PUT', body: {
      kind: form.kind, employee_id: form.employee_id || null,
      service_id: form.scope && !form.scope.startsWith('g=') ? form.scope : null,
      service_group: form.scope.startsWith('g=') ? form.scope.slice(2) : null,
      percent: form.kind === 'percent' ? n : null, amount_vnd: form.kind === 'fixed' ? Math.round(n) : null,
      base: form.kind === 'fixed' ? 'revenue' : form.base,
      effective_from: form.effective_from || (rule.effective_from ?? null),
    } })
    onSaved()
  })
  return (
    <Modal title={existing ? 'Sửa tỷ lệ hoa hồng CTV' : 'Đặt tỷ lệ hoa hồng CTV'} onClose={onClose} footer={(
      <>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy} onClick={save}>Lưu</Button>
      </>
    )}>
      <div className="space-y-3">
        <Field label="Áp dụng cho">
          <select className={inputClass} value={form.employee_id} onChange={set('employee_id')} disabled={existing} aria-label="Áp dụng cho CTV">
            <option value="">Mọi CTV</option>
            {ctvs.map((c) => <option key={c.employee_id} value={c.employee_id}>{c.code} · {c.full_name}</option>)}
          </select>
        </Field>
        <Field label="Dịch vụ">
          <select className={inputClass} value={form.scope} onChange={set('scope')} disabled={existing} aria-label="Dịch vụ">
            <option value="">Mọi dịch vụ</option>
            {groups.map((g) => <option key={g} value={`g=${g}`}>Nhóm {g}</option>)}
            {services.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </select>
        </Field>
        <Field label="Cách tính">
          <div className="flex gap-2">
            <select className={`${inputClass} w-44`} value={form.kind} onChange={set('kind')} aria-label="Cách tính">
              <option value="percent">% trên doanh thu</option>
              <option value="fixed">Số tiền cố định / lần</option>
            </select>
            <input className={inputClass} inputMode="decimal" value={form.value} onChange={set('value')}
                   placeholder={form.kind === 'percent' ? 'VD: 5 hoặc 2,5' : 'VD: 100000'} aria-label="Mức" />
            <span className="self-center text-sm text-slate-500">{form.kind === 'percent' ? '%' : 'đ'}</span>
          </div>
        </Field>
        {form.kind === 'percent' && (
          <Field label="Tính trên">
            <select className={inputClass} value={form.base} onChange={set('base')} aria-label="Tính trên">
              {Object.entries(BASES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </Field>
        )}
        <Field label="Hiệu lực từ ngày" hint="Để trống: sửa mức này. Chọn ngày: mức mới từ ngày đó, dịch vụ trước ngày đó giữ mức cũ.">
          <input type="date" className={inputClass} value={form.effective_from} onChange={set('effective_from')} aria-label="Hiệu lực từ ngày" />
        </Field>
        <p className="text-xs text-slate-500">Áp dụng cho các tháng chưa chốt; tháng đã chốt giữ nguyên. Mỗi lần đặt / sửa / xóa được ghi vào lịch sử thao tác.</p>
        <ErrorBanner error={error} onClose={() => setError(null)} />
      </div>
    </Modal>
  )
}

function EditDialog({ row, branch, nextCode, onClose, onSaved }) {
  const isNew = !row.employee_id
  const [form, setForm] = useState({ full_name: row.full_name || '', phone: row.phone || '', code: row.code || '', job_title: row.job_title || '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = { full_name: form.full_name.trim(), phone: form.phone.trim() || null, code: form.code.trim() || null, job_title: form.job_title.trim() || null }
      if (isNew) await api('/collaborators', { method: 'POST', body: { ...body, branch_id: branch.id } })
      else await api(`/collaborators/${row.employee_id}`, { method: 'PATCH', body: { ...body, phone: body.phone ?? '', code: body.code || row.code } })
      onSaved()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={isNew ? 'Thêm cộng tác viên' : `Sửa CTV ${row.code}`} onClose={onClose}
           footer={<><Button onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || form.full_name.trim().length < 2} onClick={save}>Lưu</Button></>}>
      {error && <p className="rounded bg-rose-50 px-3 py-2 text-sm text-rose-700">{errorText(error)}</p>}
      <Field label="Họ tên"><input className={inputClass} value={form.full_name} onChange={set('full_name')} /></Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Điện thoại"><input className={inputClass} value={form.phone} onChange={set('phone')} /></Field>
        <Field label="Mã giới thiệu" hint={isNew ? `Để trống: tự cấp ${nextCode}` : 'Đổi mã: khách đã gắn vẫn giữ CTV này'}>
          <input className={`${inputClass} font-mono uppercase`} value={form.code} placeholder={isNew ? nextCode : ''} onChange={set('code')} />
        </Field>
      </div>
      <Field label="Ghi chú vai trò (không bắt buộc)"><input className={inputClass} value={form.job_title} placeholder="Cộng tác viên" onChange={set('job_title')} /></Field>
    </Modal>
  )
}

function Detail({ id, branch, month, onClose }) {
  const [first, last] = monthBounds(month)
  const [data, error] = useLoad(() => api(`/collaborators/${id}`), [id])
  const [tx, txError] = useLoad(() => api(`/collaborators/${id}/transactions`, { params: { start_day: first, end_day: last } }), [id, month])
  return (
    <Modal wide title={data ? `CTV ${data.full_name} (${data.code})` : 'Cộng tác viên'} onClose={onClose}>
      <ErrorBanner error={error || txError} />
      {data && <>
        <div className="grid grid-cols-3 gap-3">
          <Stat label="Hoa hồng phát sinh (đã chốt)" value={vnd(data.accrued_vnd)} />
          <Stat label="Đã trả" value={vnd(data.paid_vnd)} />
          <Stat label="Còn nợ" value={vnd(data.owed_vnd)} strong />
        </div>
        <section>
          <h4 className="mb-1 text-sm font-semibold text-slate-900">Mức hoa hồng riêng</h4>
          {data.rules.length ? <ul className="text-sm text-slate-700">{data.rules.map((r) => <li key={r.id}>· {rateText(r)}{r.service_id ? ' (theo dịch vụ)' : r.service_group ? ` (nhóm ${r.service_group})` : ''}</li>)}</ul>
            : <p className="text-sm text-slate-500">Không có: áp dụng mức CTV chung trong chính sách hoa hồng.</p>}
        </section>
        <section>
          <h4 className="mb-1 text-sm font-semibold text-slate-900">Khách đã giới thiệu ({data.customers.length})</h4>
          <div className="max-h-48 overflow-y-auto rounded border border-slate-200">
            <table className="w-full text-xs">
              <tbody className="divide-y divide-slate-100">
                {data.customers.length === 0 && <tr><td className="px-2 py-1.5 text-slate-500">Chưa có khách nào.</td></tr>}
                {data.customers.map((c) => (
                  <tr key={c.id}><td className="px-2 py-1.5"><a className="text-indigo-700 hover:underline" href={`#/customers/${c.id}`}>{c.full_name}</a></td>
                    <td className="px-2 py-1.5 text-slate-500">{c.code}</td><td className="px-2 py-1.5">{c.phone}</td>
                    <td className="px-2 py-1.5 text-slate-500">{fmtDateTime(c.created_at, branch.timezone)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section>
          <h4 className="mb-1 text-sm font-semibold text-slate-900">Giao dịch của khách CTV · {monthLabel(month).toLowerCase()} {tx ? `(${vnd(tx.total_vnd)})` : ''}</h4>
          <div className="max-h-48 overflow-y-auto rounded border border-slate-200">
            <table className="w-full text-xs">
              <tbody className="divide-y divide-slate-100">
                {tx?.rows.length === 0 && <tr><td className="px-2 py-1.5 text-slate-500">Không có giao dịch trong tháng.</td></tr>}
                {tx?.rows.map((r) => (
                  <tr key={`${r.kind}:${r.id}`}><td className="px-2 py-1.5">{fmtDateTime(r.at, branch.timezone)}</td><td className="px-2 py-1.5">{r.customer_name}</td>
                    <td className="px-2 py-1.5">{r.service_name}</td><td className="px-2 py-1.5 text-right font-medium">{vnd(r.amount_vnd)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section>
          <h4 className="mb-1 text-sm font-semibold text-slate-900">Theo tháng đã chốt</h4>
          <table className="w-full text-xs">
            <tbody className="divide-y divide-slate-100">
              {data.months.length === 0 && <tr><td className="py-1.5 text-slate-500">Chưa có tháng nào chốt.</td></tr>}
              {data.months.map((m) => (
                <tr key={m.month}><td className="py-1.5">{monthLabel(m.month)}</td><td className="py-1.5 text-right">Phát sinh {vnd(m.accrued_vnd)}</td>
                  <td className="py-1.5 text-right">Đã trả {vnd(m.paid_vnd)}</td><td className="py-1.5 text-right font-medium">Còn {vnd(m.owed_vnd)}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
      </>}
    </Modal>
  )
}
