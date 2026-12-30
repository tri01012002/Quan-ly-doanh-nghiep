import { useState } from 'react'

import { api } from '../../lib/api.js'
import { BUSINESS_MODELS, can, canAny, CATEGORY_MODEL, DEPARTMENTS, employeeModels, ROLES } from '../../lib/labels.js'
import { Badge, Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Td, Th, SUBORDINATE_DEPARTMENTS, SUBORDINATE_ROLES, toInt, useAction, useLoad } from './common.jsx'

export const ROLE_FOR_DEPARTMENT = {
  technician: 'technician', doctor: 'doctor', reception: 'receptionist', telesale: 'telesale',
  management: 'manager', marketing: 'marketing', accounting: 'accountant',
}
const PERFORMERS = ['technician', 'doctor']
const LEVELS = { 1: 'Cơ bản', 2: 'Thành thạo', 3: 'Chuyên gia' }

const departmentsFor = (me) => Object.entries(DEPARTMENTS).filter(([k]) => me.role === 'owner' || SUBORDINATE_DEPARTMENTS.includes(k))

export default function StaffSection({ me, branch, branches }) {
  const [data, error, reload] = useLoad(async () => {
    const [employees, services, accounts] = await Promise.all([
      api('/employees', { params: { branch_id: branch.id, include_inactive: true, visiting: true } }),
      api('/services'),
      can(me, 'accounts.view') ? api('/staff-accounts') : [],
    ])
    return { employees, services, accounts }
  }, [branch.id])
  const [department, setDepartment] = useState('')
  const [openId, setOpenId] = useState(null)
  const [creating, setCreating] = useState(false)

  const accountOf = Object.fromEntries((data?.accounts || []).filter((a) => a.employee_id).map((a) => [a.employee_id, a]))
  const employees = (data?.employees || []).filter((e) => !department || e.department === department)
  const open = data?.employees.find((e) => e.id === openId)

  return (
    <>
      <SectionHeader
        title={`Nhân viên · ${branch.name}`}
        description="Kỹ thuật viên và bác sĩ chỉ được xếp vào dịch vụ họ được giao. Chứng chỉ sắp hết hạn được cảnh báo trong báo cáo."
      >
        <select className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm" value={department} onChange={(e) => setDepartment(e.target.value)} aria-label="Lọc bộ phận">
          <option value="">Mọi bộ phận</option>
          {Object.entries(DEPARTMENTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {can(me, 'staff.add') && <Button variant="primary" onClick={() => setCreating(true)}>+ Thêm nhân viên</Button>}
      </SectionHeader>
      <ErrorBanner error={error} />
      <Card className="overflow-hidden">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Mã</Th><Th>Họ tên</Th><Th>Bộ phận</Th><Th>Điện thoại</Th><Th>Tài khoản</Th><Th>Trạng thái</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!data && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {employees.map((e) => {
              const account = accountOf[e.id]
              return (
                <tr key={e.id} className="cursor-pointer hover:bg-slate-50" onClick={() => setOpenId(e.id)}>
                  <Td className="font-mono text-xs text-slate-500">{e.code}</Td>
                  <Td>
                    <div className="font-medium text-slate-900">{e.full_name}</div>
                    {e.job_title && <div className="text-xs text-slate-500">{e.job_title}</div>}
                    {e.also_branch_ids.length > 0 && <div className="text-xs text-slate-500">Luân phiên: {[e.branch_id, ...e.also_branch_ids].map((id) => (branches || []).find((b) => b.id === id)?.name).filter(Boolean).join(', ')}</div>}
                  </Td>
                  <Td>{DEPARTMENTS[e.department] || e.department}</Td>
                  <Td>{e.phone || <span className="text-slate-400">—</span>}</Td>
                  <Td>
                    {account ? (
                      <span className="text-xs">{account.email} <Badge>{ROLES[account.role] || account.role}</Badge></span>
                    ) : <span className="text-xs text-slate-400">{can(me, 'accounts.view') ? 'Chưa có' : '—'}</span>}
                  </Td>
                  <Td><StatusBadge active={e.is_active} on="Đang làm" off="Đã nghỉ" /></Td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </Card>
      {creating && (
        <NewEmployeeDialog
          me={me}
          branch={branch}
          onClose={() => setCreating(false)}
          onCreated={(employee) => { setCreating(false); reload().then(() => setOpenId(employee.id)) }}
        />
      )}
      {can(me, 'teams.view') && data && <TeamsCard me={me} branch={branch} employees={data.employees.filter((e) => e.branch_id === branch.id)} />}
      {open && (
        <EmployeeDialog
          branches={branches}
          branch={branch}
          key={open.id}
          me={me}
          employee={open}
          services={data.services}
          account={accountOf[open.id]}
          onClose={() => setOpenId(null)}
          onChanged={reload}
        />
      )}
    </>
  )
}

function NewEmployeeDialog({ me, branch, onClose, onCreated }) {
  const [form, setForm] = useState({ code: '', full_name: '', phone: '', department: 'technician', job_title: '', hired_on: '', probation_until: '' })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = () => run(async () => {
    const employee = await api('/employees', {
      method: 'POST',
      body: {
        branch_id: branch.id, code: form.code.trim(), full_name: form.full_name.trim(), phone: form.phone.trim() || null,
        department: form.department, job_title: form.job_title.trim() || null, hired_on: form.hired_on || null,
        probation_until: form.probation_until || null,
      },
    })
    onCreated(employee)
  })
  return (
    <Modal
      title="Thêm nhân viên"
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || !form.code.trim() || !form.full_name.trim()} onClick={save}>Thêm</Button>
      </>}
    >
      <div className="grid grid-cols-3 gap-3">
        <Field label="Mã NV"><input className={inputClass} value={form.code} onChange={set('code')} placeholder="NV010" /></Field>
        <div className="col-span-2"><Field label="Họ tên"><input className={inputClass} value={form.full_name} onChange={set('full_name')} /></Field></div>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Bộ phận">
          <select className={inputClass} value={form.department} onChange={set('department')}>
            {departmentsFor(me).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Chức danh"><input className={inputClass} value={form.job_title} onChange={set('job_title')} /></Field>
        <Field label="Điện thoại"><input className={inputClass} value={form.phone} onChange={set('phone')} /></Field>
        <Field label="Ngày vào làm"><input className={inputClass} type="date" value={form.hired_on} onChange={set('hired_on')} /></Field>
        <Field label="Thử việc đến hết ngày" hint="Để trống: nhân viên chính thức. Hoa hồng có thể khác giữa thử việc và chính thức.">
          <input className={inputClass} type="date" value={form.probation_until} onChange={set('probation_until')} />
        </Field>
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}

function EmployeeDialog({ me, branch, branches, employee, services, account, onClose, onChanged }) {
  return (
    <Modal title={`${employee.full_name} · ${employee.code}`} onClose={onClose} wide footer={<Button onClick={onClose}>Đóng</Button>}>
      {/* Nobody but the owner edits their own staff record, or somebody at or above their level. */}
      <fieldset disabled={me.role !== 'owner' && (employee.id === me.employee_id || !SUBORDINATE_DEPARTMENTS.includes(employee.department))} className="min-w-0 space-y-4">
        <ProfileBlock me={me} employee={employee} branch={branch} branches={branches} onChanged={onChanged} />
        <fieldset disabled={!can(me, 'staff.skills')} className="min-w-0 space-y-4">
        {PERFORMERS.includes(employee.department) && (
          <SkillsBlock employee={employee} services={services.filter((sv) => employeeModels(employee, branch).includes(CATEGORY_MODEL[sv.category] || 'therapy'))} />
        )}
        <CertificationsBlock employee={employee} />
        </fieldset>
        {canAny(me, 'accounts.view', 'accounts.create') && <AccountBlock me={me} employee={employee} account={account} onChanged={onChanged} />}
      </fieldset>
    </Modal>
  )
}

function Block({ title, children, action }) {
  return (
    <section className="rounded-lg border border-slate-200 p-4">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  )
}

function ProfileBlock({ me, employee, branch, branches, onChanged }) {
  const branchModels = (branch?.business_models || 'dental,aesthetic,therapy').split(',')
  const [models, setModels] = useState((employee.business_models || '').split(',').filter(Boolean))
  const [form, setForm] = useState({
    full_name: employee.full_name, phone: employee.phone || '', department: employee.department,
    job_title: employee.job_title || '', hired_on: employee.hired_on || '', is_active: employee.is_active,
    probation_until: employee.probation_until || '',
    annual_leave_days: String(employee.annual_leave_days ?? 12), branch_id: employee.branch_id,
  })
  const [also, setAlso] = useState(employee.also_branch_ids)
  const edits = can(me, 'staff.edit')
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()
  const set = (key) => (e) => { setSaved(false); setForm((f) => ({ ...f, [key]: e.target.value })) }
  const save = () => run(async () => {
    const all = {
      full_name: form.full_name.trim(), phone: form.phone.trim() || null, department: form.department,
      job_title: form.job_title.trim() || null, hired_on: form.hired_on || null, is_active: form.is_active,
      probation_until: form.probation_until || null, annual_leave_days: toInt(form.annual_leave_days) ?? 12, branch_id: form.branch_id,
    }
    // Only what was changed goes: each field has its own permission.
    const body = Object.fromEntries(Object.entries(all).filter(([k, v]) => v !== (employee[k] ?? (k === 'annual_leave_days' ? 12 : null))))
    if (models.join(',') !== (employee.business_models || '')) body.business_models = models
    const others = also.filter((id) => id !== form.branch_id)
    if ([...others].sort().join() !== [...employee.also_branch_ids].sort().join()) body.also_branch_ids = others
    if (Object.keys(body).length) await api(`/employees/${employee.id}`, { method: 'PATCH', body })
    setSaved(true)
    await onChanged()
  })
  return (
    <Block
      title="Thông tin"
      action={<span className="flex items-center gap-2">
        {saved && <span className="text-xs text-emerald-700">Đã lưu</span>}
        <Button variant="primary" className="!py-1 text-xs" disabled={busy || !form.full_name.trim() || !canAny(me, 'staff.edit', 'staff.title', 'staff.department', 'staff.transfer', 'staff.lock', 'staff.unlock', 'leave.configure')} onClick={save}>Lưu thông tin</Button>
      </span>}
    >
      <div className="grid grid-cols-3 gap-3">
        <Field label="Họ tên"><input className={inputClass} value={form.full_name} disabled={!edits} onChange={set('full_name')} /></Field>
        <Field label="Điện thoại"><input className={inputClass} value={form.phone} disabled={!edits} onChange={set('phone')} /></Field>
        <Field label="Bộ phận">
          <select className={inputClass} value={form.department} disabled={!can(me, 'staff.department')} onChange={set('department')}>
            {[...new Map([[employee.department, DEPARTMENTS[employee.department] || employee.department], ...departmentsFor(me)])].map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Chức danh"><input className={inputClass} value={form.job_title} disabled={!can(me, 'staff.title')} onChange={set('job_title')} /></Field>
        <Field label="Ngày vào làm"><input className={inputClass} type="date" value={form.hired_on} disabled={!edits} onChange={set('hired_on')} /></Field>
        <Field label="Thử việc đến hết ngày" hint="Để trống: nhân viên chính thức. Hoa hồng dẫn khách: thử việc 2,5%, chính thức theo bậc doanh thu tháng.">
          <input className={inputClass} type="date" value={form.probation_until} disabled={!edits} onChange={set('probation_until')} />
        </Field>
        <Field label="Phép năm (ngày)" hint="Tối thiểu 12; 14 hoặc 16 với công việc nặng nhọc, độc hại. Cộng thêm thâm niên tự động.">
          <input className={inputClass} type="number" min={0} max={60} value={form.annual_leave_days} disabled={!can(me, 'leave.configure')} onChange={set('annual_leave_days')} />
        </Field>
        {PERFORMERS.includes(form.department) && branchModels.length > 1 && (
          <Field label="Làm mô hình" hint="Không chọn: mọi mô hình của chi nhánh. Chỉ thấy hồ sơ, chỉ được giao dịch vụ của mô hình đã chọn.">
            <div className="flex flex-wrap gap-3 pt-1.5 text-sm">
              {branchModels.map((m) => (
                <label key={m} className="flex items-center gap-1.5">
                  <input type="checkbox" checked={models.includes(m)} disabled={!edits} onChange={(e) => {
                    setSaved(false)
                    setModels((list) => (e.target.checked ? [...list, m] : list.filter((x) => x !== m)))
                  }} />{BUSINESS_MODELS[m]}
                </label>
              ))}
            </div>
          </Field>
        )}
        {(branches || []).length > 1 && (
          <Field label="Cơ sở chính" hint="Tính lương, bảng công và nghỉ phép ở đây.">
            <select className={inputClass} value={form.branch_id} disabled={!can(me, 'staff.transfer')} onChange={set('branch_id')}>
              {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </Field>
        )}
        {(branches || []).length > 1 && (
          <Field label="Làm luân phiên ở" hint="Xếp ca ở cơ sở nào thì hôm đó nhận khách ở cơ sở đó.">
            <div className="flex flex-wrap gap-3 pt-1.5 text-sm">
              {branches.filter((b) => b.id !== form.branch_id).map((b) => (
                <label key={b.id} className="flex items-center gap-1.5">
                  <input type="checkbox" checked={also.includes(b.id)} disabled={!can(me, 'staff.transfer')} onChange={(e) => {
                    setSaved(false)
                    setAlso((list) => (e.target.checked ? [...list, b.id] : list.filter((x) => x !== b.id)))
                  }} />{b.name}
                </label>
              ))}
            </div>
          </Field>
        )}
        <label className="mt-6 flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_active} disabled={!can(me, employee.is_active ? 'staff.lock' : 'staff.unlock')} onChange={(e) => { setSaved(false); setForm((f) => ({ ...f, is_active: e.target.checked })) }} />
          Đang làm việc
        </label>
      </div>
      <ErrorBanner error={error} />
    </Block>
  )
}

function SkillsBlock({ employee, services }) {
  const [skills, loadError, reload] = useLoad(async () => {
    const rows = await api(`/employees/${employee.id}/skills`)
    return Object.fromEntries(rows.map((s) => [s.service_id, s.level]))
  }, [employee.id])
  const [draft, setDraft] = useState(null)
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()
  const current = draft || skills || {}

  const change = (serviceId, level) => {
    setSaved(false)
    const next = { ...current }
    if (level) next[serviceId] = level
    else delete next[serviceId]
    setDraft(next)
  }
  const save = () => run(async () => {
    await api(`/employees/${employee.id}/skills`, {
      method: 'PUT', body: Object.entries(current).map(([service_id, level]) => ({ service_id, level })),
    })
    setDraft(null)
    setSaved(true)
    await reload()
  })

  return (
    <Block
      title="Dịch vụ được làm"
      action={<span className="flex items-center gap-2">
        {saved && <span className="text-xs text-emerald-700">Đã lưu</span>}
        <Button variant="primary" className="!py-1 text-xs" disabled={busy || !draft} onClick={save}>Lưu kỹ năng</Button>
      </span>}
    >
      {!skills && !loadError && <div className="text-sm text-slate-500">Đang tải…</div>}
      <div className="grid gap-2 sm:grid-cols-2">
        {services.map((s) => (
          <div key={s.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-sm">
            <label className="flex min-w-0 items-center gap-2">
              <input type="checkbox" checked={Boolean(current[s.id])} onChange={(e) => change(s.id, e.target.checked ? 1 : null)} />
              <span className="truncate">{s.name}</span>
            </label>
            {current[s.id] && (
              <select
                className="rounded border border-slate-300 px-1 py-0.5 text-xs"
                value={current[s.id]}
                onChange={(e) => change(s.id, Number(e.target.value))}
                aria-label={`Trình độ ${s.name}`}
              >
                {Object.entries(LEVELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            )}
          </div>
        ))}
      </div>
      <ErrorBanner error={loadError || error} />
    </Block>
  )
}

function CertificationsBlock({ employee }) {
  const [certs, loadError, reload] = useLoad(() => api(`/employees/${employee.id}/certifications`), [employee.id])
  const [form, setForm] = useState({ name: '', number: '', issued_on: '', expires_on: '' })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const today = new Date().toISOString().slice(0, 10)
  const add = () => run(async () => {
    await api(`/employees/${employee.id}/certifications`, {
      method: 'POST',
      body: { name: form.name.trim(), number: form.number.trim() || null, issued_on: form.issued_on || null, expires_on: form.expires_on || null },
    })
    setForm({ name: '', number: '', issued_on: '', expires_on: '' })
    await reload()
  })
  return (
    <Block title="Chứng chỉ hành nghề">
      {certs && certs.length > 0 && (
        <ul className="mb-3 divide-y divide-slate-100 text-sm">
          {certs.map((c) => (
            <li key={c.id} className="flex items-center justify-between py-1.5">
              <span>{c.name}{c.number && <span className="text-slate-500"> · số {c.number}</span>}</span>
              <span className={c.expires_on && c.expires_on < today ? 'text-rose-700' : 'text-slate-500'}>
                {c.expires_on ? `hết hạn ${c.expires_on.split('-').reverse().join('/')}` : 'không thời hạn'}
              </span>
            </li>
          ))}
        </ul>
      )}
      {certs && certs.length === 0 && <p className="mb-3 text-sm text-slate-500">Chưa có chứng chỉ nào.</p>}
      <div className="grid grid-cols-[2fr_1fr_1fr_1fr_auto] items-end gap-2">
        <Field label="Tên chứng chỉ"><input className={inputClass} value={form.name} onChange={set('name')} /></Field>
        <Field label="Số"><input className={inputClass} value={form.number} onChange={set('number')} /></Field>
        <Field label="Ngày cấp"><input className={inputClass} type="date" value={form.issued_on} onChange={set('issued_on')} /></Field>
        <Field label="Hết hạn"><input className={inputClass} type="date" value={form.expires_on} onChange={set('expires_on')} /></Field>
        <Button disabled={busy || !form.name.trim()} onClick={add}>Thêm</Button>
      </div>
      <ErrorBanner error={loadError || error} />
    </Block>
  )
}

function AccountBlock({ me, employee, account, onChanged }) {
  const [form, setForm] = useState({ email: '', password: '', role: ROLE_FOR_DEPARTMENT[employee.department] || 'receptionist' })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  if (account) {
    return (
      <Block title="Tài khoản đăng nhập">
        <p className="text-sm text-slate-700">
          {account.email} · {ROLES[account.role] || account.role}
          {account.status !== 'active' && <span className="text-rose-700"> · đang khóa</span>}
        </p>
        <p className="mt-1 text-xs text-slate-500">Đổi vai trò, khóa hoặc đặt lại mật khẩu ở mục <a className="text-indigo-700 underline" href="#/settings/accounts">Tài khoản đăng nhập</a>.</p>
      </Block>
    )
  }
  if (!can(me, 'accounts.create')) return <Block title="Tài khoản đăng nhập"><p className="text-sm text-slate-500">Chưa có tài khoản. Chủ spa tạo tài khoản.</p></Block>
  const create = () => run(async () => {
    await api('/staff-accounts', {
      method: 'POST',
      body: { email: form.email.trim(), full_name: employee.full_name, password: form.password, role: form.role,
        branch_id: employee.branch_id, employee_id: employee.id },
    })
    await onChanged()
  })
  return (
    <Block title="Tài khoản đăng nhập">
      <p className="mb-3 text-sm text-slate-500">Chưa có tài khoản. Tạo để nhân viên xem lịch của mình và chấm công trên điện thoại.</p>
      <div className="grid grid-cols-[2fr_1.3fr_1.3fr_auto] items-end gap-2">
        <Field label="Email"><input className={inputClass} type="email" value={form.email} onChange={set('email')} autoComplete="off" /></Field>
        <Field label="Mật khẩu tạm"><input className={inputClass} type="password" value={form.password} onChange={set('password')} autoComplete="new-password" /></Field>
        <Field label="Vai trò">
          <select className={inputClass} value={form.role} onChange={set('role')}>
            {Object.entries(ROLES).filter(([k]) => k !== 'owner' && (me.role === 'owner' || SUBORDINATE_ROLES.includes(k))).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Button variant="primary" disabled={busy || !form.email.includes('@') || form.password.length < 10} onClick={create}>Tạo</Button>
      </div>
      <p className="mt-1 text-xs text-slate-500">Mật khẩu ít nhất 10 ký tự. Gửi riêng cho nhân viên, không gửi qua nhóm chat.</p>
      <ErrorBanner error={error} />
    </Block>
  )
}

/** Nhóm nhân viên: a team and its leader. The leader's account sees the customers, services and leave of the team. */
function TeamsCard({ me, branch, employees }) {
  const [teams, loadError, reload] = useLoad(() => api('/teams', { params: { branch_id: branch.id } }), [branch.id])
  const [editing, setEditing] = useState(null) // a team, or {} for a new one
  return (
    <Card className="mt-6">
      <div className="flex items-start gap-3 border-b border-slate-200 px-4 py-3">
        <div className="mr-auto">
          <h2 className="font-medium text-slate-900">Nhóm nhân viên</h2>
          <p className="text-xs text-slate-500">Trưởng nhóm chỉ xem dữ liệu của người trong nhóm mình.</p>
        </div>
        {can(me, 'teams.add') && <Button onClick={() => setEditing({})}>+ Thêm nhóm</Button>}
      </div>
      <ErrorBanner error={loadError} />
      {teams?.length === 0 && <p className="px-4 py-3 text-sm text-slate-500">Chưa có nhóm nào.</p>}
      <ul className="divide-y divide-slate-100 text-sm">
        {(teams || []).map((t) => (
          <li key={t.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5">
            <span className={`font-medium ${t.is_active ? 'text-slate-900' : 'text-slate-400'}`}>{t.name}{!t.is_active && ' (đã ngừng)'}</span>
            <span className="text-slate-600">Trưởng nhóm: {t.lead_name || 'chưa có'}</span>
            <span className="min-w-0 flex-1 truncate text-slate-500">{t.members.map((m) => m.full_name).join(', ') || 'Chưa có người'}</span>
            {canAny(me, 'teams.edit', 'teams.assign') && <Button className="!py-0.5 text-xs" onClick={() => setEditing(t)}>Sửa</Button>}
          </li>
        ))}
      </ul>
      {editing && <TeamDialog me={me} team={editing} branch={branch} employees={employees.filter((e) => e.is_active && !['management', 'accounting', 'collaborator'].includes(e.department))}
                              onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />}
    </Card>
  )
}

function TeamDialog({ me, team, branch, employees, onClose, onSaved }) {
  const [form, setForm] = useState({ name: team.name || '', is_active: team.is_active ?? true, lead: team.lead_employee_id || '', members: (team.members || []).map((m) => m.id) })
  const { busy, error, run } = useAction()
  const names = can(me, team.id ? 'teams.edit' : 'teams.add'), people = can(me, 'teams.assign')
  const save = () => run(async () => {
    const id = team.id || (await api('/teams', { method: 'POST', body: { branch_id: branch.id, name: form.name.trim() } })).id
    const body = {}
    if (team.id && names) Object.assign(body, { name: form.name.trim(), is_active: form.is_active })
    if (people) Object.assign(body, { lead_employee_id: form.lead || null, member_ids: form.members })
    if (Object.keys(body).length) await api(`/teams/${id}`, { method: 'PATCH', body })
    onSaved()
  })
  return (
    <Modal title={team.id ? `Nhóm ${team.name}` : 'Thêm nhóm'} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Hủy</Button><Button variant="primary" disabled={busy || !form.name.trim()} onClick={save}>Lưu</Button></>}>
      <Field label="Tên nhóm"><input className={inputClass} value={form.name} maxLength={100} disabled={!names} placeholder="VD: Nhóm massage ca sáng" onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
      <Field label="Trưởng nhóm">
        <select className={inputClass} value={form.lead} disabled={!people} onChange={(e) => setForm({ ...form, lead: e.target.value })}>
          <option value="">Chưa có</option>{employees.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
        </select>
      </Field>
      <div className="text-sm">
        <div className="mb-1 font-medium text-slate-700">Người trong nhóm</div>
        <div className="grid max-h-60 gap-1 overflow-y-auto sm:grid-cols-2">
          {employees.map((e) => (
            <label key={e.id} className="flex items-center gap-2"><input type="checkbox" disabled={!people} checked={form.members.includes(e.id) || form.lead === e.id}
              onChange={(ev) => setForm({ ...form, members: ev.target.checked ? [...form.members, e.id] : form.members.filter((x) => x !== e.id) })} />{e.full_name}</label>
          ))}
        </div>
      </div>
      {team.id && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} disabled={!names} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />Đang hoạt động</label>}
      <ErrorBanner error={error} />
    </Modal>
  )
}
