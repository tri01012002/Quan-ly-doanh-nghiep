import { useState } from 'react'

import { api } from '../../lib/api.js'
import { BUSINESS_MODELS, CATEGORY_MODEL, DEPARTMENTS, employeeModels, ROLES } from '../../lib/labels.js'
import { Badge, Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Td, Th, canEditSettings, toInt, useAction, useLoad } from './common.jsx'

export const ROLE_FOR_DEPARTMENT = {
  technician: 'technician', doctor: 'doctor', reception: 'receptionist', telesale: 'telesale',
  management: 'manager', marketing: 'marketing', accounting: 'accountant',
}
const PERFORMERS = ['technician', 'doctor']
const LEVELS = { 1: 'Cơ bản', 2: 'Thành thạo', 3: 'Chuyên gia' }

export default function StaffSection({ me, branch }) {
  const [data, error, reload] = useLoad(async () => {
    const [employees, services, accounts] = await Promise.all([
      api('/employees', { params: { branch_id: branch.id, include_inactive: true } }),
      api('/services'),
      api('/staff-accounts'),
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
        {canEditSettings(me) && <Button variant="primary" onClick={() => setCreating(true)}>+ Thêm nhân viên</Button>}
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
                  </Td>
                  <Td>{DEPARTMENTS[e.department] || e.department}</Td>
                  <Td>{e.phone || <span className="text-slate-400">—</span>}</Td>
                  <Td>
                    {account ? (
                      <span className="text-xs">{account.email} <Badge>{ROLES[account.role] || account.role}</Badge></span>
                    ) : <span className="text-xs text-slate-400">Chưa có</span>}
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
          branch={branch}
          onClose={() => setCreating(false)}
          onCreated={(employee) => { setCreating(false); reload().then(() => setOpenId(employee.id)) }}
        />
      )}
      {open && (
        <EmployeeDialog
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

function NewEmployeeDialog({ branch, onClose, onCreated }) {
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
            {Object.entries(DEPARTMENTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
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

function EmployeeDialog({ me, branch, employee, services, account, onClose, onChanged }) {
  return (
    <Modal title={`${employee.full_name} · ${employee.code}`} onClose={onClose} wide footer={<Button onClick={onClose}>Đóng</Button>}>
      {/* Read-only for everyone but the owner: a disabled fieldset turns off every input and button inside. */}
      <fieldset disabled={!canEditSettings(me)} className="min-w-0 space-y-4">
        <ProfileBlock employee={employee} branch={branch} onChanged={onChanged} />
        {PERFORMERS.includes(employee.department) && (
          <SkillsBlock employee={employee} services={services.filter((sv) => employeeModels(employee, branch).includes(CATEGORY_MODEL[sv.category] || 'therapy'))} />
        )}
        <CertificationsBlock employee={employee} />
        <AccountBlock me={me} employee={employee} account={account} onChanged={onChanged} />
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

function ProfileBlock({ employee, branch, onChanged }) {
  const branchModels = (branch?.business_models || 'dental,aesthetic,therapy').split(',')
  const [models, setModels] = useState((employee.business_models || '').split(',').filter(Boolean))
  const [form, setForm] = useState({
    full_name: employee.full_name, phone: employee.phone || '', department: employee.department,
    job_title: employee.job_title || '', hired_on: employee.hired_on || '', is_active: employee.is_active,
    probation_until: employee.probation_until || '',
    annual_leave_days: String(employee.annual_leave_days ?? 12),
  })
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()
  const set = (key) => (e) => { setSaved(false); setForm((f) => ({ ...f, [key]: e.target.value })) }
  const save = () => run(async () => {
    await api(`/employees/${employee.id}`, {
      method: 'PATCH',
      body: {
        full_name: form.full_name.trim(), phone: form.phone.trim() || null, department: form.department,
        job_title: form.job_title.trim() || null, hired_on: form.hired_on || null, is_active: form.is_active,
        probation_until: form.probation_until || null,
        annual_leave_days: toInt(form.annual_leave_days) ?? 12,
        business_models: models,
      },
    })
    setSaved(true)
    await onChanged()
  })
  return (
    <Block
      title="Thông tin"
      action={<span className="flex items-center gap-2">
        {saved && <span className="text-xs text-emerald-700">Đã lưu</span>}
        <Button variant="primary" className="!py-1 text-xs" disabled={busy || !form.full_name.trim()} onClick={save}>Lưu thông tin</Button>
      </span>}
    >
      <div className="grid grid-cols-3 gap-3">
        <Field label="Họ tên"><input className={inputClass} value={form.full_name} onChange={set('full_name')} /></Field>
        <Field label="Điện thoại"><input className={inputClass} value={form.phone} onChange={set('phone')} /></Field>
        <Field label="Bộ phận">
          <select className={inputClass} value={form.department} onChange={set('department')}>
            {Object.entries(DEPARTMENTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Chức danh"><input className={inputClass} value={form.job_title} onChange={set('job_title')} /></Field>
        <Field label="Ngày vào làm"><input className={inputClass} type="date" value={form.hired_on} onChange={set('hired_on')} /></Field>
        <Field label="Thử việc đến hết ngày" hint="Để trống: nhân viên chính thức. Hoa hồng dẫn khách: thử việc 2,5%, chính thức theo bậc doanh thu tháng.">
          <input className={inputClass} type="date" value={form.probation_until} onChange={set('probation_until')} />
        </Field>
        <Field label="Phép năm (ngày)" hint="Tối thiểu 12; 14 hoặc 16 với công việc nặng nhọc, độc hại. Cộng thêm thâm niên tự động.">
          <input className={inputClass} type="number" min={0} max={60} value={form.annual_leave_days} onChange={set('annual_leave_days')} />
        </Field>
        {PERFORMERS.includes(form.department) && branchModels.length > 1 && (
          <Field label="Làm mô hình" hint="Không chọn: mọi mô hình của chi nhánh. Chỉ thấy hồ sơ, chỉ được giao dịch vụ của mô hình đã chọn.">
            <div className="flex flex-wrap gap-3 pt-1.5 text-sm">
              {branchModels.map((m) => (
                <label key={m} className="flex items-center gap-1.5">
                  <input type="checkbox" checked={models.includes(m)} onChange={(e) => {
                    setSaved(false)
                    setModels((list) => (e.target.checked ? [...list, m] : list.filter((x) => x !== m)))
                  }} />{BUSINESS_MODELS[m]}
                </label>
              ))}
            </div>
          </Field>
        )}
        <label className="mt-6 flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_active} onChange={(e) => { setSaved(false); setForm((f) => ({ ...f, is_active: e.target.checked })) }} />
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
            {Object.entries(ROLES).filter(([k]) => k !== 'owner').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Button variant="primary" disabled={busy || !form.email.includes('@') || form.password.length < 8} onClick={create}>Tạo</Button>
      </div>
      <p className="mt-1 text-xs text-slate-500">Mật khẩu ít nhất 8 ký tự. Gửi riêng cho nhân viên, không gửi qua nhóm chat.</p>
      <ErrorBanner error={error} />
    </Block>
  )
}
