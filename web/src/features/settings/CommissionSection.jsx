import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { todayIn, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, Td, Th, useAction, useLoad } from './common.jsx'
import { dmy } from '../cashier/common.jsx'

// Excel nghiệp vụ kế toán, "Quy tắc hoa hồng": năm vai trò, mỗi vai trò theo chính sách riêng.
export const COMMISSION_ROLES = {
  seller: 'Tư vấn', performer: 'Thực hiện (bác sĩ / KTV)', referrer: 'Giới thiệu', assistant: 'Phụ tá', collaborator: 'Cộng tác viên (CTV)',
}
const ROLE_KEYS = Object.keys(COMMISSION_ROLES)
const key = (role, serviceId, employeeId) => `${role}:${serviceId || '*'}:${employeeId || '*'}`
/** The version in force today for each scope, plus the next one if a change is already planned. */
const byScope = (rules, today) => {
  const out = {}
  for (const r of rules) {
    const k = key(r.role, r.service_id, r.employee_id)
    const slot = out[k] || (out[k] = { versions: [] })
    slot.versions.push(r)
  }
  for (const slot of Object.values(out)) {
    slot.versions.sort((a, b) => (a.effective_from || '').localeCompare(b.effective_from || ''))
    slot.current = [...slot.versions].reverse().find((r) => !r.effective_from || r.effective_from <= today) || null
    slot.next = slot.versions.find((r) => r.effective_from && r.effective_from > today) || null
  }
  return out
}
export const rateText = (r) => (r.kind === 'percent' ? `${String(r.percent).replace('.', ',')}%` : vnd(r.amount_vnd))

export default function CommissionSection({ me, branch }) {
  const [data, error, reload] = useLoad(async () => {
    const [rules, services, employees] = await Promise.all([
      api('/commission-rules'),
      api('/services'),
      api('/employees', { params: { branch_id: branch.id } }),
    ])
    const scopes = byScope(rules, todayIn(branch.timezone))
    const byKey = Object.fromEntries(Object.entries(scopes).map(([k, v]) => [k, v.current || v.next]))
    return { rules, services, employees, scopes, byKey }
  }, [branch.id])
  const [editing, setEditing] = useState(null) // { role, service_id, employee_id, rule }
  const canEdit = can(me, 'commissions.configure') // Excel: kế toán trưởng, chủ spa; kế toán khi được cấp
  const shared = canEdit && !me.branch_id // rates shared by every branch: whole-company accounts only

  const edit = (role, serviceId = null, employeeId = null) => setEditing({
    role, service_id: serviceId, employee_id: employeeId, rule: data.byKey[key(role, serviceId, employeeId)],
  })
  const Cell = ({ role, serviceId }) => {
    const slot = data.scopes[key(role, serviceId, null)]
    const rule = slot?.current
    const fallback = data.scopes[key(role, null, null)]?.current // the default in force today, not a planned one
    return (
      <Td className="text-right">
        <button type="button" disabled={!shared} onClick={() => edit(role, serviceId)}
                className="rounded px-2 py-1 hover:bg-indigo-50 disabled:hover:bg-transparent">
          {rule ? <span className="font-medium text-slate-900">{rateText(rule)}</span>
            : <span className="text-slate-400">{serviceId && fallback ? `mặc định ${rateText(fallback)}` : 'chưa đặt'}</span>}
          {slot?.next && <span className="block text-xs text-indigo-600">→ {rateText(slot.next)} từ {dmy(slot.next.effective_from)}</span>}
        </button>
      </Td>
    )
  }
  const names = Object.fromEntries((data?.employees || []).map((e) => [e.id, e.full_name]))
  const services = Object.fromEntries((data?.services || []).map((s) => [s.id, s.name]))
  const personal = (data?.rules || []).filter((r) => r.employee_id && names[r.employee_id])

  return (
    <>
      <SectionHeader
        title="Hoa hồng"
        description="Năm vai trò được hoa hồng: tư vấn, thực hiện, giới thiệu, phụ tá và cộng tác viên (theo mã CTV gắn trên khách). Người tham gia được ghi ở lịch hẹn (nút Nhân viên tham gia): nhiều người cùng một vai trò thì chia theo tỷ lệ hoặc số phần đã nhập; một người giữ nhiều vai trò thì được tính riêng theo mức của từng vai trò. Chỉ tính trên lịch đã hoàn thành, theo số tiền khách thực trả trừ phần đã hoàn. Mức riêng của nhân viên được ưu tiên trước mức của dịch vụ, rồi tới mức mặc định. Chưa đặt mức thì không tính hoa hồng (hệ thống không tự đặt tỷ lệ)."
      />
      <ErrorBanner error={error} />
      {!shared && (
        <p className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          {canEdit ? 'Mức mặc định và mức theo dịch vụ dùng chung cho mọi chi nhánh: chỉ tài khoản toàn hệ thống sửa được. Bạn sửa được mức riêng của nhân viên chi nhánh mình.'
            : 'Bạn chỉ xem mức hoa hồng. Cấu hình chính sách hoa hồng do kế toán trưởng hoặc chủ spa làm (Cấu hình > Phân quyền: "commissions.configure").'}
        </p>
      )}
      {data && (
        <div className="space-y-6">
          <Card className="overflow-hidden">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200 bg-slate-50">
                <tr><Th>Dịch vụ</Th>{ROLE_KEYS.map((r) => <Th key={r} className="text-right">{COMMISSION_ROLES[r]}</Th>)}</tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                <tr className="bg-indigo-50/40">
                  <Td className="font-medium text-slate-900">Mặc định (mọi dịch vụ)</Td>
                  {ROLE_KEYS.map((r) => <Cell key={r} role={r} serviceId={null} />)}
                </tr>
                {data.services.map((s) => (
                  <tr key={s.id}>
                    <Td>{s.name} <span className="text-slate-400">· {vnd(s.price_vnd)}</span></Td>
                    {ROLE_KEYS.map((r) => <Cell key={r} role={r} serviceId={s.id} />)}
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="font-medium text-slate-900">Mức riêng từng nhân viên · {branch.name}</h2>
              {canEdit && <Button onClick={() => setEditing({ role: 'performer', service_id: null, employee_id: '', rule: null })}>
                + Thêm mức riêng
              </Button>}
            </div>
            <Card className="overflow-hidden">
              <table className="w-full text-sm">
                <thead className="border-b border-slate-200 bg-slate-50">
                  <tr><Th>Nhân viên</Th><Th>Vai trò</Th><Th>Dịch vụ</Th><Th>Hiệu lực từ</Th><Th className="text-right">Mức</Th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {personal.length === 0 && <tr><Td className="text-slate-500">Chưa có mức riêng nào.</Td></tr>}
                  {personal.map((r) => (
                    <tr key={r.id} className={canEdit ? 'cursor-pointer hover:bg-slate-50' : ''}
                        onClick={canEdit ? () => setEditing({ role: r.role, service_id: r.service_id, employee_id: r.employee_id, rule: r }) : undefined}>
                      <Td className="font-medium text-slate-900">{names[r.employee_id]}</Td>
                      <Td>{COMMISSION_ROLES[r.role]}</Td>
                      <Td>{r.service_id ? services[r.service_id] || '—' : 'Mọi dịch vụ'}</Td>
                      <Td>{r.effective_from ? dmy(r.effective_from) : 'Từ đầu'}</Td>
                      <Td className="text-right font-medium">{rateText(r)}</Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </div>
        </div>
      )}
      {editing && (
        <RateDialog value={editing} employees={data.employees} services={data.services}
                    versions={data.scopes[key(editing.role, editing.service_id, editing.employee_id || null)]?.versions || []}
                    onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />
      )}
    </>
  )
}

function RateDialog({ value, employees, services, versions, onClose, onSaved }) {
  const scoped = value.employee_id !== null // an employee's own rate: employee and service can be chosen
  const [form, setForm] = useState({
    role: value.role,
    employee_id: value.employee_id || '',
    service_id: value.service_id || '',
    kind: value.rule?.kind || 'percent',
    value: value.rule ? String(value.rule.kind === 'percent' ? value.rule.percent : value.rule.amount_vnd) : '',
    effective_from: '',
  })
  const { busy, error, setError, run } = useAction()
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const serviceName = services.find((s) => s.id === value.service_id)?.name

  const save = () => run(async () => {
    const number = Number(form.value.replace(',', '.'))
    if (form.value.trim() === '' || Number.isNaN(number)) { setError('Nhập mức hoa hồng'); return }
    if (scoped && !form.employee_id) { setError('Chọn nhân viên'); return }
    await api('/commission-rules', {
      method: 'PUT',
      body: {
        role: form.role, kind: form.kind,
        service_id: (scoped ? form.service_id : value.service_id) || null,
        employee_id: scoped ? form.employee_id : null,
        percent: form.kind === 'percent' ? number : null,
        amount_vnd: form.kind === 'fixed' ? Math.round(number) : null,
        effective_from: form.effective_from || (value.rule?.effective_from ?? null),
      },
    })
    onSaved()
  })
  const remove = () => run(async () => {
    await api(`/commission-rules/${value.rule.id}`, { method: 'DELETE' })
    onSaved()
  })

  const title = scoped ? 'Mức hoa hồng riêng'
    : `${COMMISSION_ROLES[value.role]} · ${serviceName || 'mặc định mọi dịch vụ'}`
  return (
    <Modal title={title} onClose={onClose} footer={(
      <>
        {value.rule && <Button variant="danger" disabled={busy} onClick={remove} className="mr-auto">Xóa mức này</Button>}
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy} onClick={save}>Lưu</Button>
      </>
    )}>
      <div className="space-y-3">
        {scoped && (
          <>
            <Field label="Nhân viên">
              <select className={inputClass} value={form.employee_id} onChange={set('employee_id')} disabled={Boolean(value.rule)}>
                <option value="">Chọn nhân viên…</option>
                {employees.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
              </select>
            </Field>
            <Field label="Vai trò">
              <select className={inputClass} value={form.role} onChange={set('role')} disabled={Boolean(value.rule)}>
                {Object.entries(COMMISSION_ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
            <Field label="Dịch vụ">
              <select className={inputClass} value={form.service_id} onChange={set('service_id')} disabled={Boolean(value.rule)}>
                <option value="">Mọi dịch vụ</option>
                {services.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </Field>
          </>
        )}
        <Field label="Cách tính">
          <div className="flex gap-2">
            <select className={`${inputClass} w-44`} value={form.kind} onChange={set('kind')} aria-label="Cách tính">
              <option value="percent">% số tiền khách trả</option>
              <option value="fixed">Số tiền cố định / lần</option>
            </select>
            <input className={inputClass} inputMode="decimal" value={form.value} onChange={set('value')}
                   placeholder={form.kind === 'percent' ? 'VD: 10 hoặc 7,5' : 'VD: 50000'} aria-label="Mức" />
            <span className="self-center text-sm text-slate-500">{form.kind === 'percent' ? '%' : 'đ'}</span>
          </div>
        </Field>
        <Field label="Hiệu lực từ ngày" hint="Để trống: sửa mức đang chọn. Chọn ngày: thêm chính sách mới từ ngày đó, dịch vụ làm trước ngày đó vẫn tính theo mức cũ.">
          <input type="date" className={inputClass} value={form.effective_from}
                 onChange={set('effective_from')} aria-label="Hiệu lực từ ngày" />
        </Field>
        {versions.length > 1 && (
          <ul className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
            {versions.map((r) => <li key={r.id}>{r.effective_from ? `Từ ${dmy(r.effective_from)}` : 'Từ đầu'}: {rateText(r)}</li>)}
          </ul>
        )}
        <p className="text-xs text-slate-500">Áp dụng cho các tháng chưa chốt; tháng đã chốt giữ nguyên số đã tính.</p>
        <ErrorBanner error={error} onClose={() => setError(null)} />
      </div>
    </Modal>
  )
}
