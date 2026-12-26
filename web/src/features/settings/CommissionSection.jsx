import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, DEPARTMENTS } from '../../lib/labels.js'
import { todayIn, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, Td, Th, useAction, useLoad } from './common.jsx'
import { dmy } from '../cashier/common.jsx'

// Excel nghiệp vụ kế toán, "Quy tắc hoa hồng": năm vai trò, mỗi vai trò theo chính sách riêng.
export const COMMISSION_ROLES = {
  seller: 'Tư vấn', performer: 'Thực hiện (bác sĩ / KTV)', referrer: 'Giới thiệu (dẫn khách)', assistant: 'Phụ tá', collaborator: 'Cộng tác viên (CTV)',
}
export const STAFF_STATUSES = { probation: 'Thử việc', official: 'Chính thức' }
export const BASES = { revenue: 'Doanh thu', margin: 'Doanh thu − chi phí' }
const ROLE_KEYS = Object.keys(COMMISSION_ROLES)
// Same as spa.services.commissions._scope_key.
const key = (role, serviceId, employeeId, group = null, status = null, department = null) =>
  `${role}:${serviceId || (group ? `g=${group}` : '*')}:${employeeId || '*'}${status ? `:${status}` : ''}${department ? `:t=${department}` : ''}`
const ruleKey = (r) => key(r.role, r.service_id, r.employee_id, r.service_group, r.staff_status, r.department)
/** The version in force today for each scope, plus the next one if a change is already planned. */
const byScope = (rules, today) => {
  const out = {}
  for (const r of rules) {
    const slot = out[ruleKey(r)] || (out[ruleKey(r)] = { versions: [] })
    slot.versions.push(r)
  }
  for (const slot of Object.values(out)) {
    slot.versions.sort((a, b) => (a.effective_from || '').localeCompare(b.effective_from || ''))
    slot.current = [...slot.versions].reverse().find((r) => !r.effective_from || r.effective_from <= today) || null
    slot.next = slot.versions.find((r) => r.effective_from && r.effective_from > today) || null
  }
  return out
}
const pct = (n) => `${String(n).replace('.', ',')}%`
const millions = (v) => `${String(v / 1_000_000).replace('.', ',')} tr`
/** A rate (or a commission line) in words: 10%, 50.000đ, bậc thang; "trên DT − CP" when on revenue less cost. */
export const rateText = (r) => {
  const value = r.kind === 'percent' ? pct(r.percent)
    : r.kind === 'fixed' ? vnd(r.amount_vnd)
      : r.percent != null ? `${pct(r.percent)} (bậc)` : 'Bậc thang'
  return r.base === 'margin' || r.basis === 'margin' ? `${value} trên DT−CP` : value
}
/** "từ 0 tr: 2,5% · từ 100 tr: 4% …": each tier from its amount up to the next one. */
const tiersText = (tiers) => (tiers || []).map((t) => `từ ${millions(t.from_vnd)}: ${pct(t.percent)}`).join(' · ')

export default function CommissionSection({ me, branch }) {
  const [data, error, reload] = useLoad(async () => {
    const [rules, services, employees, settings] = await Promise.all([
      api('/commission-rules'),
      api('/services'),
      api('/employees', { params: { branch_id: branch.id } }),
      api('/commission-settings'),
    ])
    const groups = [...new Set([...settings.groups, ...services.map((s) => s.commission_group).filter(Boolean)])].sort()
    return { rules, services, employees, settings, groups, scopes: byScope(rules, todayIn(branch.timezone)) }
  }, [branch.id])
  const [editing, setEditing] = useState(null) // { role, service_id, service_group, employee_id, staff_status }
  const action = useAction()
  const canEdit = can(me, 'commissions.configure') // Excel: kế toán trưởng, chủ spa; kế toán khi được cấp
  const shared = canEdit && me.all_branches // rates shared by every branch: whole-company accounts only

  const current = (k) => data.scopes[k]?.current
  const setBasis = (basis) => action.run(async () => {
    await api('/commission-settings', { method: 'PUT', body: { basis } })
    reload()
  })
  const setGroup = (service, value) => action.run(async () => {
    let group = value
    if (value === '__new') {
      group = window.prompt('Tên nhóm hoa hồng mới (VD: Trụ, niềng):', '')?.trim()
      if (!group) return
    }
    await api(`/services/${service.id}/commission-group`, { method: 'PUT', body: { commission_group: group || null } })
    reload()
  })

  /** One table cell: the rate for everyone, and the rates for staff on probation / official staff, if any. */
  const Cell = ({ role, serviceId = null, group = null, serviceGroup = null }) => {
    const slots = [null, 'probation', 'official']
      .map((status) => [status, data.scopes[key(role, serviceId, null, group, status)]])
      .filter(([, slot]) => slot && (slot.current || slot.next))
    // No rate of its own: what applies instead (the group's, then the default), for everyone or by staff status.
    const inForce = (g) => [null, 'probation', 'official'].map((st) => current(key(role, null, null, g, st))).filter(Boolean)
    const fallbackText = (label, rules) => (rules.length === 1 && !rules[0].staff_status ? `${label} ${rateText(rules[0])}` : `theo ${label}`)
    const fromGroup = serviceId && serviceGroup ? inForce(serviceGroup) : []
    const fromDefault = serviceId || group ? inForce(null) : []
    const fallback = fromGroup.length ? fallbackText('nhóm', fromGroup) : fromDefault.length ? fallbackText('mặc định', fromDefault) : null
    return (
      <Td className="text-right align-top">
        <button type="button" disabled={!shared}
                onClick={() => setEditing({ role, service_id: serviceId, service_group: group, employee_id: null,
                  // only rates by staff status here: open the first of them
                  staff_status: slots.length && !slots.some(([st]) => st === null) ? slots[0][0] : null })}
                className="rounded px-2 py-1 text-right hover:bg-indigo-50 disabled:hover:bg-transparent">
          {slots.length === 0 && <span className="text-slate-400">{fallback || 'chưa đặt'}</span>}
          {slots.map(([status, slot]) => (
            <span key={status || 'all'} className="block">
              {status && <span className="text-xs text-slate-500">{STAFF_STATUSES[status]}: </span>}
              {slot.current ? <span className="font-medium text-slate-900">{rateText(slot.current)}</span> : <span className="text-slate-400">chưa áp dụng</span>}
              {slot.current?.kind === 'tiered' && <span className="block text-xs text-slate-500">{tiersText(slot.current.tiers)}</span>}
              {slot.next && <span className="block text-xs text-indigo-600">→ {rateText(slot.next)} từ {dmy(slot.next.effective_from)}</span>}
            </span>
          ))}
        </button>
      </Td>
    )
  }
  const names = Object.fromEntries((data?.employees || []).map((e) => [e.id, e.full_name]))
  const services = Object.fromEntries((data?.services || []).map((s) => [s.id, s.name]))
  const personal = (data?.rules || []).filter((r) => r.employee_id && names[r.employee_id])
  const byTitle = (data?.rules || []).filter((r) => r.department)
    .sort((a, b) => (a.department + a.role + (a.effective_from || '')).localeCompare(b.department + b.role + (b.effective_from || '')))
  const scopeText = (r) => (r.service_id ? services[r.service_id] || '—' : r.service_group ? `Nhóm ${r.service_group}` : 'Mọi dịch vụ')

  return (
    <>
      <SectionHeader
        title="Hoa hồng"
        description="Năm vai trò được hoa hồng: tư vấn, thực hiện, giới thiệu (dẫn khách), phụ tá và cộng tác viên (theo mã CTV gắn trên khách). Người tham gia được ghi ở lịch hẹn (nút Nhân viên tham gia). Mỗi mức là % trên doanh thu hoặc trên doanh thu − chi phí (vật tư đã dùng và labo của dịch vụ), số tiền cố định, hoặc bậc thang theo tổng doanh thu tháng của người đó. Thứ tự ưu tiên: mức riêng của nhân viên, mức của dịch vụ, mức của nhóm dịch vụ, rồi mức mặc định; ở mỗi mức, mức theo chức danh (bác sĩ, KTV, phụ tá…) được ưu tiên hơn mức chung, mức cho người thử việc / chính thức được ưu tiên hơn mức chung. Chưa đặt mức thì không tính hoa hồng (hệ thống không tự đặt tỷ lệ)."
      />
      <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
      {!shared && (
        <p className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          {canEdit ? 'Mức mặc định, mức theo dịch vụ và theo nhóm dùng chung cho mọi chi nhánh: chỉ tài khoản toàn hệ thống sửa được. Bạn sửa được mức riêng của nhân viên chi nhánh mình.'
            : 'Bạn chỉ xem mức hoa hồng. Cấu hình chính sách hoa hồng do kế toán trưởng hoặc chủ spa làm (Cấu hình > Phân quyền: "commissions.configure").'}
        </p>
      )}
      {data && (
        <div className="space-y-6">
          <Card className="flex flex-wrap items-center gap-3 px-4 py-3">
            <span className="text-sm font-medium text-slate-900">Tính hoa hồng khi</span>
            <select className={`${inputClass} w-auto`} value={data.settings.basis} disabled={!shared || action.busy}
                    onChange={(e) => setBasis(e.target.value)} aria-label="Tính hoa hồng khi">
              {Object.entries(data.settings.basis_labels).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <span className="text-xs text-slate-500">
              {data.settings.basis === 'paid'
                ? 'Khách trả bao nhiêu thì trích hoa hồng bấy nhiêu: phần tiền thu trong tháng nào tính vào tháng đó; dịch vụ chưa thu tiền chưa có hoa hồng.'
                : 'Hoa hồng tính đủ vào tháng làm dịch vụ, theo số tiền đã tính cho khách.'}
            </span>
          </Card>

          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200 bg-slate-50">
                <tr><Th>Dịch vụ</Th><Th>Nhóm hoa hồng</Th>{ROLE_KEYS.map((r) => <Th key={r} className="text-right">{COMMISSION_ROLES[r]}</Th>)}</tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                <tr className="bg-indigo-50/40">
                  <Td className="font-medium text-slate-900">Mặc định (mọi dịch vụ)</Td><Td />
                  {ROLE_KEYS.map((r) => <Cell key={r} role={r} />)}
                </tr>
                {data.groups.map((g) => (
                  <tr key={g} className="bg-emerald-50/40">
                    <Td className="font-medium text-slate-900">Nhóm: {g}</Td>
                    <Td className="text-xs text-slate-500">{data.services.filter((s) => s.commission_group === g).length} dịch vụ</Td>
                    {ROLE_KEYS.map((r) => <Cell key={r} role={r} group={g} />)}
                  </tr>
                ))}
                {data.services.map((s) => (
                  <tr key={s.id}>
                    <Td>{s.name} <span className="text-slate-400">· {vnd(s.price_vnd)}</span></Td>
                    <Td>
                      <select className="rounded border border-slate-200 bg-white px-1.5 py-1 text-xs" value={s.commission_group || ''}
                              disabled={!shared || action.busy} onChange={(e) => setGroup(s, e.target.value)} aria-label={`Nhóm hoa hồng của ${s.name}`}>
                        <option value="">— không nhóm —</option>
                        {data.groups.map((g) => <option key={g} value={g}>{g}</option>)}
                        <option value="__new">+ Nhóm mới…</option>
                      </select>
                    </Td>
                    {ROLE_KEYS.map((r) => <Cell key={r} role={r} serviceId={s.id} serviceGroup={s.commission_group} />)}
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <div>
                <h2 className="font-medium text-slate-900">Mức theo chức danh</h2>
                <p className="text-xs text-slate-500">Chức danh lấy từ bộ phận trong hồ sơ nhân viên (Bác sĩ, KTV, Phụ tá…). Dùng chung mọi chi nhánh.</p>
              </div>
              {shared && <Button onClick={() => setEditing({ role: 'performer', service_id: null, service_group: null, employee_id: null, department: '' })}>
                + Thêm mức theo chức danh
              </Button>}
            </div>
            <Card className="overflow-hidden">
              <table className="w-full text-sm">
                <thead className="border-b border-slate-200 bg-slate-50">
                  <tr><Th>Chức danh</Th><Th>Vai trò</Th><Th>Dịch vụ</Th><Th>Áp dụng cho</Th><Th>Hiệu lực từ</Th><Th className="text-right">Mức</Th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {byTitle.length === 0 && <tr><Td colSpan={6} className="text-slate-500">Chưa có mức theo chức danh: mọi chức danh tính theo mức chung ở bảng trên.</Td></tr>}
                  {byTitle.map((r) => (
                    <tr key={r.id} className={shared ? 'cursor-pointer hover:bg-slate-50' : ''}
                        onClick={shared ? () => setEditing({ role: r.role, service_id: r.service_id, service_group: r.service_group, employee_id: null, staff_status: r.staff_status, department: r.department, locked: true }) : undefined}>
                      <Td className="font-medium text-slate-900">{DEPARTMENTS[r.department] || r.department}</Td>
                      <Td>{COMMISSION_ROLES[r.role]}</Td>
                      <Td>{scopeText(r)}</Td>
                      <Td>{r.staff_status ? STAFF_STATUSES[r.staff_status] : 'Mọi nhân viên'}</Td>
                      <Td>{r.effective_from ? dmy(r.effective_from) : 'Từ đầu'}</Td>
                      <Td className="text-right font-medium">{rateText(r)}</Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </div>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="font-medium text-slate-900">Mức riêng từng nhân viên · {branch.name}</h2>
              {canEdit && <Button onClick={() => setEditing({ role: 'performer', service_id: null, service_group: null, employee_id: '' })}>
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
                        onClick={canEdit ? () => setEditing({ role: r.role, service_id: r.service_id, service_group: r.service_group, employee_id: r.employee_id, staff_status: r.staff_status }) : undefined}>
                      <Td className="font-medium text-slate-900">{names[r.employee_id]}</Td>
                      <Td>{COMMISSION_ROLES[r.role]}</Td>
                      <Td>{r.service_id ? services[r.service_id] || '—' : r.service_group ? `Nhóm ${r.service_group}` : 'Mọi dịch vụ'}</Td>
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
        <RateDialog value={editing} employees={data.employees} services={data.services} groups={data.groups} scopes={data.scopes}
                    onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />
      )}
    </>
  )
}

const fromRule = (rule) => ({
  kind: rule?.kind || 'percent',
  value: rule && rule.kind !== 'tiered' ? String(rule.kind === 'percent' ? rule.percent : rule.amount_vnd).replace('.', ',') : '',
  base: rule?.base || 'revenue',
  tiers: rule?.tiers?.map((t) => ({ from: String(t.from_vnd / 1_000_000).replace('.', ','), percent: String(t.percent).replace('.', ',') }))
    || [{ from: '0', percent: '' }],
})
const number = (text) => Number(String(text).trim().replace(',', '.'))

function RateDialog({ value, employees, services, groups, scopes, onClose, onSaved }) {
  const personal = value.employee_id !== null // an employee's own rate: employee and service can be chosen
  const byTitle = !personal && value.department !== undefined // a job title's rate: title, role and service chosen
  const scopeOf = (form) => ({
    serviceId: form.scope.startsWith('g=') ? null : form.scope || null,
    group: form.scope.startsWith('g=') ? form.scope.slice(2) : null,
  })
  const slotFor = (form) => {
    const { serviceId, group } = scopeOf(form)
    return scopes[key(form.role, serviceId, personal ? form.employee_id || null : null, group, form.staff_status || null,
      byTitle ? form.department || null : null)]
  }
  const [form, setForm] = useState(() => {
    const start = {
      role: value.role, employee_id: value.employee_id || '', staff_status: value.staff_status || '', department: value.department || '',
      scope: value.service_id || (value.service_group ? `g=${value.service_group}` : ''), effective_from: '',
    }
    const slot = slotFor(start)
    return { ...start, ...fromRule(slot?.current || slot?.next) }
  })
  const slot = slotFor(form)
  const rule = slot?.current || slot?.next
  const { busy, error, setError, run } = useAction()
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  // Changing who or what the rate is for loads that scope's rate, if there is one.
  const setScope = (k) => (e) => {
    const next = { ...form, [k]: e.target.value }
    const found = slotFor(next)
    setForm({ ...next, ...fromRule(found?.current || found?.next) })
  }
  const setTier = (i, k) => (e) => setForm({ ...form, tiers: form.tiers.map((t, j) => (j === i ? { ...t, [k]: e.target.value } : t)) })

  const save = () => run(async () => {
    if (personal && !form.employee_id) { setError('Chọn nhân viên'); return }
    if (byTitle && !form.department) { setError('Chọn chức danh'); return }
    const { serviceId, group } = scopeOf(form)
    const body = {
      role: form.role, kind: form.kind, service_id: serviceId, service_group: group,
      employee_id: personal ? form.employee_id : null, staff_status: form.staff_status || null,
      department: byTitle ? form.department : null,
      base: form.kind === 'fixed' ? 'revenue' : form.base,
      effective_from: form.effective_from || (rule?.effective_from ?? null),
    }
    if (form.kind === 'tiered') {
      const tiers = form.tiers.map((t) => ({ from_vnd: Math.round(number(t.from) * 1_000_000), percent: number(t.percent) }))
      if (form.tiers.some((t) => String(t.from).trim() === '' || String(t.percent).trim() === '')
          || tiers.some((t) => Number.isNaN(t.from_vnd) || Number.isNaN(t.percent))) {
        setError('Nhập đủ mốc doanh thu và % cho từng bậc'); return
      }
      body.tiers = tiers
    } else {
      const n = number(form.value)
      if (form.value.trim() === '' || Number.isNaN(n)) { setError('Nhập mức hoa hồng'); return }
      body.percent = form.kind === 'percent' ? n : null
      body.amount_vnd = form.kind === 'fixed' ? Math.round(n) : null
    }
    await api('/commission-rules', { method: 'PUT', body })
    onSaved()
  })
  const remove = () => run(async () => {
    await api(`/commission-rules/${rule.id}`, { method: 'DELETE' })
    onSaved()
  })

  const { serviceId, group } = scopeOf(form)
  const target = serviceId ? services.find((s) => s.id === serviceId)?.name : group ? `nhóm ${group}` : 'mặc định mọi dịch vụ'
  const title = personal ? 'Mức hoa hồng riêng' : byTitle ? 'Mức hoa hồng theo chức danh' : `${COMMISSION_ROLES[value.role]} · ${target}`
  return (
    <Modal title={title} onClose={onClose} footer={(
      <>
        {rule && <Button variant="danger" disabled={busy} onClick={remove} className="mr-auto">Xóa mức này</Button>}
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy} onClick={save}>Lưu</Button>
      </>
    )}>
      <div className="space-y-3">
        {personal && (
          <>
            <Field label="Nhân viên">
              <select className={inputClass} value={form.employee_id} onChange={setScope('employee_id')} disabled={Boolean(value.employee_id)}>
                <option value="">Chọn nhân viên…</option>
                {employees.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
              </select>
            </Field>
            <Field label="Vai trò">
              <select className={inputClass} value={form.role} onChange={setScope('role')} disabled={Boolean(value.employee_id)}>
                {Object.entries(COMMISSION_ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
            <Field label="Dịch vụ">
              <select className={inputClass} value={form.scope} onChange={setScope('scope')} disabled={Boolean(value.employee_id)}>
                <option value="">Mọi dịch vụ</option>
                {groups.map((g) => <option key={g} value={`g=${g}`}>Nhóm {g}</option>)}
                {services.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </Field>
          </>
        )}
        {byTitle && (
          <>
            <Field label="Chức danh">
              <select className={inputClass} value={form.department} onChange={setScope('department')} disabled={Boolean(value.locked)} aria-label="Chức danh">
                <option value="">Chọn chức danh…</option>
                {Object.entries(DEPARTMENTS).filter(([k]) => k !== 'collaborator').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
            <Field label="Vai trò">
              <select className={inputClass} value={form.role} onChange={setScope('role')} disabled={Boolean(value.locked)}>
                {Object.entries(COMMISSION_ROLES).filter(([k]) => k !== 'collaborator').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>
            <Field label="Dịch vụ">
              <select className={inputClass} value={form.scope} onChange={setScope('scope')} disabled={Boolean(value.locked)}>
                <option value="">Mọi dịch vụ</option>
                {groups.map((g) => <option key={g} value={`g=${g}`}>Nhóm {g}</option>)}
                {services.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </Field>
          </>
        )}
        <Field label="Áp dụng cho" hint="Theo tình trạng của nhân viên vào ngày làm dịch vụ (ngày hết thử việc ghi ở hồ sơ nhân viên). Mức cho thử việc / chính thức được ưu tiên hơn mức chung.">
          <select className={inputClass} value={form.staff_status} onChange={setScope('staff_status')} aria-label="Áp dụng cho">
            <option value="">Mọi nhân viên</option>
            {Object.entries(STAFF_STATUSES).map(([k, v]) => <option key={k} value={k}>Chỉ nhân viên {v.toLowerCase()}</option>)}
          </select>
        </Field>
        <Field label="Cách tính">
          <div className="flex gap-2">
            <select className={`${inputClass} w-52`} value={form.kind} onChange={set('kind')} aria-label="Cách tính">
              <option value="percent">% cố định</option>
              <option value="tiered">% bậc thang theo tổng doanh thu tháng</option>
              <option value="fixed">Số tiền cố định / lần</option>
            </select>
            {form.kind !== 'tiered' && (
              <>
                <input className={inputClass} inputMode="decimal" value={form.value} onChange={set('value')}
                       placeholder={form.kind === 'percent' ? 'VD: 15 hoặc 2,5' : 'VD: 50000'} aria-label="Mức" />
                <span className="self-center text-sm text-slate-500">{form.kind === 'percent' ? '%' : 'đ'}</span>
              </>
            )}
          </div>
        </Field>
        {form.kind !== 'fixed' && (
          <Field label="Tính trên" hint="Chi phí = vật tư đã dùng cho dịch vụ (theo định mức và xuất tay) và tiền labo của răng làm cho dịch vụ đó.">
            <select className={inputClass} value={form.base} onChange={set('base')} aria-label="Tính trên">
              {Object.entries(BASES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </Field>
        )}
        {form.kind === 'tiered' && (
          <div className="rounded-lg border border-slate-200 p-3">
            <p className="mb-2 text-xs text-slate-600">Tổng doanh thu trong tháng của người đó (cả hệ thống) đạt mốc nào thì cả tháng tính theo % của mốc đó.</p>
            {form.tiers.map((t, i) => (
              <div key={i} className="mb-2 flex items-center gap-2 text-sm">
                <span className="w-14 text-slate-500">Từ</span>
                <input className={`${inputClass} w-28`} inputMode="decimal" value={t.from} onChange={setTier(i, 'from')}
                       disabled={i === 0} aria-label={`Mốc bậc ${i + 1} (triệu đồng)`} />
                <span className="text-slate-500">triệu:</span>
                <input className={`${inputClass} w-24`} inputMode="decimal" value={t.percent} onChange={setTier(i, 'percent')}
                       aria-label={`% bậc ${i + 1}`} placeholder="%" />
                <span className="text-slate-500">%</span>
                {i > 0 && <button type="button" className="text-xs text-rose-600 hover:underline"
                                  onClick={() => setForm({ ...form, tiers: form.tiers.filter((_, j) => j !== i) })}>Bỏ</button>}
              </div>
            ))}
            <button type="button" className="text-xs text-indigo-600 hover:underline"
                    onClick={() => setForm({ ...form, tiers: [...form.tiers, { from: '', percent: '' }] })}>+ Thêm bậc</button>
          </div>
        )}
        <Field label="Hiệu lực từ ngày" hint="Để trống: sửa mức đang chọn. Chọn ngày: thêm chính sách mới từ ngày đó, dịch vụ làm trước ngày đó vẫn tính theo mức cũ.">
          <input type="date" className={inputClass} value={form.effective_from}
                 onChange={set('effective_from')} aria-label="Hiệu lực từ ngày" />
        </Field>
        {slot?.versions.length > 1 && (
          <ul className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
            {slot.versions.map((r) => <li key={r.id}>{r.effective_from ? `Từ ${dmy(r.effective_from)}` : 'Từ đầu'}: {rateText(r)}</li>)}
          </ul>
        )}
        <p className="text-xs text-slate-500">Áp dụng cho các tháng chưa chốt; tháng đã chốt giữ nguyên số đã tính.</p>
        <ErrorBanner error={error} onClose={() => setError(null)} />
      </div>
    </Modal>
  )
}
