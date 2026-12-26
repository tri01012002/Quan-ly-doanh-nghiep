import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, canAny, ROLES } from '../../lib/labels.js'
import { Badge, Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Td, Th, SUBORDINATE_ROLES, useAction, useLoad } from './common.jsx'

const ALL = '*'
// Roles that must use two-step login when the system runs in production (MFA_REQUIRED_ROLES).
const MFA_ROLES = ['owner', 'manager', 'accountant', 'chief_accountant']

export default function AccountsSection({ me, branches }) {
  const [data, error, reload] = useLoad(async () => {
    const [accounts, employees] = await Promise.all([can(me, 'accounts.view') ? api('/staff-accounts') : [], api('/employees')])
    return { accounts, employees }
  }, [])
  const [editing, setEditing] = useState(null)
  const [creating, setCreating] = useState(false)
  const branchName = (id) => branches.find((b) => b.id === id)?.name || 'Chi nhánh khác'
  const place = (a) => (a.all_branches ? 'Tất cả chi nhánh' : a.branch_id ? branchName(a.branch_id) : a.org_scope === 'branches' ? 'Theo cơ sở được giao' : a.org_scope === 'brand' ? 'Theo thương hiệu' : a.org_scope === 'company' ? 'Theo doanh nghiệp' : 'Chưa giao cơ sở')
  // The owner edits every account but their own; there is one owner, so nobody edits theirs.
  const canEdit = (a) => canAny(me, 'accounts.role', 'accounts.password', 'accounts.lock', 'accounts.unlock') && a.user_id !== me.user_id && a.role !== 'owner'
    && (me.role === 'owner' || SUBORDINATE_ROLES.includes(a.role))

  return (
    <>
      <SectionHeader
        title="Tài khoản đăng nhập"
        description="Vai trò quyết định ai xem được gì: kỹ thuật viên và bác sĩ chỉ thấy lịch của mình, không thấy số điện thoại khách. Nhân viên nghỉ việc thì khóa tài khoản ngay hôm đó (máy nào đang đăng nhập cũng bị đăng xuất), không xóa, để giữ lịch sử. Mỗi người một tài khoản, không dùng chung."
      >
        {can(me, 'accounts.create') && <Button variant="primary" onClick={() => setCreating(true)}>+ Tạo tài khoản</Button>}
      </SectionHeader>
      <ErrorBanner error={error} />
      <Card className="overflow-hidden">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Người dùng</Th><Th>Vai trò</Th><Th>Phạm vi</Th><Th>Hồ sơ nhân viên</Th><Th>Hai lớp</Th><Th>Trạng thái</Th><Th /></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!data && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {data?.accounts.map((a) => (
              <tr key={a.user_id}>
                <Td>
                  <div className="font-medium text-slate-900">{a.full_name}{a.user_id === me.user_id && <span className="font-normal text-slate-500"> (bạn)</span>}</div>
                  <div className="text-xs text-slate-500">{a.email}</div>
                </Td>
                <Td><Badge className={a.role === 'owner' ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-700'}>{ROLES[a.role] || a.role}</Badge></Td>
                <Td>{place(a)}</Td>
                <Td>{a.employee_name || <span className="text-slate-400">—</span>}</Td>
                <Td>{a.mfa_enabled
                  ? <Badge className="bg-emerald-100 text-emerald-800">Đã bật</Badge>
                  : <Badge className={MFA_ROLES.includes(a.role) ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 text-slate-500'}>
                      {MFA_ROLES.includes(a.role) ? 'Chưa bật · cần bật' : 'Chưa bật'}</Badge>}</Td>
                <Td><StatusBadge active={a.status === 'active'} on="Hoạt động" off="Đã khóa" /></Td>
                <Td className="text-right">
                  {canEdit(a) && <Button variant="ghost" className="!py-0.5 text-xs" onClick={() => setEditing(a)}>Sửa</Button>}
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {can(me, 'logins.view') && me.all_branches && <LoginHistory me={me} />}
      {editing && (
        <EditAccountDialog
          me={me}
          account={editing}
          branches={branches}
          employees={data?.employees || []}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); reload() }}
        />
      )}
      {creating && data && (
        <NewAccountDialog
          me={me}
          branches={branches}
          employees={data.employees.filter((e) => !e.user_id && e.is_active)}
          onClose={() => setCreating(false)}
          onSaved={() => { setCreating(false); reload() }}
        />
      )}
    </>
  )
}

function roleOptions(me) {
  return Object.entries(ROLES).filter(([k]) => k !== 'owner' && (me.role === 'owner' || SUBORDINATE_ROLES.includes(k)))  // one owner: the account that set the system up
}

/** Every branch at once: only the accountants. */
const wideRole = (role) => ['accountant', 'chief_accountant'].includes(role)

function BranchSelect({ me, role, branches, value, onChange, none = false }) {
  return (
    <select className={inputClass} value={value} onChange={(e) => onChange(e.target.value)}>
      {none && <option value="">Chưa giao cơ sở</option>}
      {((me.all_branches && wideRole(role)) || value === ALL) && <option value={ALL}>Tất cả chi nhánh</option>}
      {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
    </select>
  )
}

function EditAccountDialog({ me, account, branches, employees, onClose, onSaved }) {
  const [role, setRole] = useState(account.role)
  const [branchId, setBranchId] = useState(account.all_branches ? ALL : account.branch_id || '')
  const [employeeId, setEmployeeId] = useState(account.employee_id || '')
  const [password, setPassword] = useState('')
  const { busy, error, run } = useAction()
  const active = account.status === 'active'

  const save = () => run(async () => {
    const body = {}
    if (role !== account.role) body.role = role
    if (branchId !== (account.all_branches ? ALL : account.branch_id || '')) {
      if (branchId === ALL) body.all_branches = true
      else body.branch_id = branchId || null
    }
    if (employeeId !== (account.employee_id || '')) body.employee_id = employeeId || null
    if (password) body.password = password
    if (Object.keys(body).length) await api(`/staff-accounts/${account.user_id}`, { method: 'PATCH', body })
    onSaved()
  })
  const resetMfa = () => run(async () => {
    if (!window.confirm(`Tắt xác thực hai lớp của ${account.full_name}? Chỉ làm khi đã gặp hoặc gọi đúng người (mất điện thoại). Họ sẽ phải đăng nhập và cài lại.`)) return
    await api(`/staff-accounts/${account.user_id}`, { method: 'PATCH', body: { reset_mfa: true } })
    onSaved()
  })
  const toggleLock = () => run(async () => {
    await api(`/staff-accounts/${account.user_id}`, { method: 'PATCH', body: { active: !active } })
    onSaved()
  })

  return (
    <Modal
      title={`Tài khoản · ${account.full_name}`}
      onClose={onClose}
      footer={<>
        {can(me, active ? 'accounts.lock' : 'accounts.unlock') && <Button variant={active ? 'danger' : 'success'} className="mr-auto" disabled={busy} onClick={toggleLock}>
          {active ? 'Khóa tài khoản' : 'Mở khóa'}
        </Button>}
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || (password && password.length < 10)} onClick={save}>Lưu</Button>
      </>}
    >
      <p className="text-sm text-slate-500">{account.email}</p>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Vai trò">
          <select className={inputClass} value={role} disabled={!can(me, 'accounts.role')} onChange={(e) => setRole(e.target.value)}>
            {roleOptions(me).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Cơ sở"><BranchSelect me={me} role={role} branches={branches} value={branchId} onChange={setBranchId} none={!account.all_branches && !account.branch_id} /></Field>
      </div>
      {can(me, 'accounts.edit') && (
        <Field label="Hồ sơ nhân viên" hint="Gắn hồ sơ thì người này mới xem lịch, chấm công và tự gửi đơn nghỉ phép của mình được.">
          <select className={inputClass} value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}>
            <option value="">Không gắn</option>
            {employees.filter((e) => e.id === account.employee_id || (!e.user_id && e.is_active)).map((e) => <option key={e.id} value={e.id}>{e.full_name} · {e.code}</option>)}
          </select>
        </Field>
      )}
      {can(me, 'permissions.view') && <p className="text-xs text-slate-500">Vai trò nghiệp vụ (Quản lý Spa, Trưởng nhóm…), nhiều cơ sở và quyền riêng của tài khoản: <a className="text-indigo-700 underline" href={`#/settings/permissions?tab=accounts&user=${account.user_id}`}>Phân quyền → Theo nhân viên</a>.</p>}
      {can(me, 'accounts.password') && <Field label="Đặt mật khẩu mới" hint="Để trống nếu không đổi. Ít nhất 10 ký tự, không phổ biến. Đổi xong, mọi máy của người này bị đăng xuất; nhắc họ tự đổi lại mật khẩu riêng.">
        <input className={inputClass} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
      </Field>}
      {account.mfa_enabled && can(me, 'accounts.password') && (
        <div className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2 text-sm">
          <span className="text-slate-600">Xác thực hai lớp đang bật. Nhân viên mất điện thoại và hết mã dự phòng?</span>
          <Button variant="danger" className="shrink-0 !py-1 text-xs" disabled={busy} onClick={resetMfa}>Tắt hai lớp</Button>
        </div>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}

function NewAccountDialog({ me, branches, employees, onClose, onSaved }) {
  const [form, setForm] = useState({ employee_id: '', full_name: '', email: '', password: '', role: 'receptionist', branch_id: me.branch_id || branches[0]?.id || '' })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const pickEmployee = (e) => {
    const employee = employees.find((x) => x.id === e.target.value)
    setForm((f) => ({ ...f, employee_id: e.target.value, full_name: employee?.full_name || f.full_name,
      branch_id: employee?.branch_id || f.branch_id }))
  }
  const save = () => run(async () => {
    await api('/staff-accounts', {
      method: 'POST',
      body: { email: form.email.trim(), full_name: form.full_name.trim(), password: form.password, role: form.role,
        branch_id: form.branch_id === ALL ? null : form.branch_id || null, all_branches: form.branch_id === ALL, employee_id: form.employee_id || null },
    })
    onSaved()
  })
  return (
    <Modal
      title="Tạo tài khoản"
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || !form.full_name.trim() || !form.email.includes('@') || form.password.length < 10} onClick={save}>Tạo</Button>
      </>}
    >
      <Field label="Hồ sơ nhân viên" hint="Gắn với hồ sơ để nhân viên thấy lịch và chấm công của chính mình.">
        <select className={inputClass} value={form.employee_id} onChange={pickEmployee}>
          <option value="">Không gắn (VD: kế toán thuê ngoài)</option>
          {employees.map((e) => <option key={e.id} value={e.id}>{e.full_name} · {e.code}</option>)}
        </select>
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Họ tên"><input className={inputClass} value={form.full_name} onChange={set('full_name')} /></Field>
        <Field label="Email"><input className={inputClass} type="email" value={form.email} onChange={set('email')} autoComplete="off" /></Field>
        <Field label="Vai trò">
          <select className={inputClass} value={form.role} onChange={(e) => setForm((f) => ({ ...f, role: e.target.value, branch_id: f.branch_id === ALL && !wideRole(e.target.value) ? '' : f.branch_id }))}>
            {roleOptions(me).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Phạm vi">
          <BranchSelect me={me} role={form.role} branches={branches} value={form.branch_id} none={!form.branch_id} onChange={(v) => setForm((f) => ({ ...f, branch_id: v }))} />
        </Field>
      </div>
      <Field label="Mật khẩu tạm" hint="Ít nhất 10 ký tự, không phổ biến. Đưa trực tiếp cho nhân viên (không gửi qua nhóm chat) và nhắc họ đổi ở mục Tài khoản.">
        <input className={inputClass} type="password" value={form.password} onChange={set('password')} autoComplete="new-password" />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

const OUTCOMES = {
  ok: ['Đăng nhập', 'bg-emerald-100 text-emerald-800'],
  password_ok: ['Đúng mật khẩu, chờ mã', 'bg-slate-100 text-slate-700'],
  bad_password: ['Sai mật khẩu', 'bg-rose-100 text-rose-800'],
  bad_code: ['Sai mã hai lớp', 'bg-rose-100 text-rose-800'],
  locked: ['Bị chặn (khóa tạm)', 'bg-amber-100 text-amber-800'],
  inactive: ['Tài khoản đã khóa', 'bg-slate-100 text-slate-700'],
}

function device(agent) {
  if (!agent) return '—'
  if (agent === 'owner unlock') return 'Chủ spa mở khóa'
  const os = /iPhone|iPad/.test(agent) ? 'iPhone/iPad' : /Android/.test(agent) ? 'Android' : /Windows/.test(agent) ? 'Windows'
    : /Mac OS/.test(agent) ? 'Mac' : /Linux/.test(agent) ? 'Linux' : ''
  const browser = /Edg\//.test(agent) ? 'Edge' : /Chrome\//.test(agent) ? 'Chrome' : /Firefox\//.test(agent) ? 'Firefox'
    : /Safari\//.test(agent) ? 'Safari' : ''
  return [browser, os].filter(Boolean).join(' · ') || agent.slice(0, 40)
}

function LoginHistory({ me }) {
  const [failuresOnly, setFailuresOnly] = useState(false)
  const [data, error, reload] = useLoad(
    () => api('/security/logins', { params: { days: 7, failures_only: failuresOnly } }), [failuresOnly])
  const { busy, error: actionError, run } = useAction()
  const unlock = (u) => run(async () => {
    if (!window.confirm(`Mở khóa đăng nhập cho ${u.full_name}? Chỉ làm khi đã hỏi đúng người là họ nhập sai.`)) return
    await api(`/security/logins/${u.user_id}/unlock`, { method: 'POST' })
    reload()
  })
  return (
    <Card className="mt-5 overflow-hidden">
      <div className="flex flex-wrap items-center gap-3 border-b border-slate-200 px-4 py-3">
        <div className="mr-auto">
          <h2 className="font-medium text-slate-900">Lịch sử đăng nhập · 7 ngày</h2>
          <p className="text-xs text-slate-500">Nhập sai mật khẩu hay mã {5} lần liền thì tài khoản bị khóa tạm 15 phút. Nhiều lần sai mà không phải chính người đó: đổi mật khẩu và bật hai lớp.</p>
        </div>
        {data && <span className="text-sm text-slate-600">{data.failed} lần sai</span>}
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={failuresOnly} onChange={(e) => setFailuresOnly(e.target.checked)} /> Chỉ lần sai / bị chặn
        </label>
      </div>
      <div className="px-4 pt-3"><ErrorBanner error={error || actionError} /></div>
      {data?.locked_now.length > 0 && (
        <div className="mx-4 mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Đang bị khóa tạm:{' '}
          {data.locked_now.map((u) => (
            <span key={u.user_id} className="mr-3 inline-flex items-center gap-2">
              <b>{u.full_name}</b> ({u.email})
              {can(me, 'logins.unlock') && <Button className="!py-0.5 text-xs" disabled={busy} onClick={() => unlock(u)}>Mở khóa</Button>}
            </span>
          ))}
        </div>
      )}
      <div className="max-h-96 overflow-y-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 border-b border-slate-200 bg-slate-50">
            <tr><Th>Lúc</Th><Th>Người</Th><Th>Kết quả</Th><Th>Địa chỉ IP</Th><Th>Thiết bị</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!data && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {data?.attempts.length === 0 && <tr><Td className="text-slate-500">Không có lần nào.</Td></tr>}
            {data?.attempts.map((a) => {
              const [label, cls] = OUTCOMES[a.outcome] || [a.outcome, 'bg-slate-100 text-slate-700']
              return (
                <tr key={a.id}>
                  <Td className="whitespace-nowrap text-slate-600">{new Date(a.created_at).toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' })}</Td>
                  <Td><div className="text-slate-900">{a.full_name}</div><div className="text-xs text-slate-500">{a.email}</div></Td>
                  <Td><Badge className={cls}>{label}</Badge></Td>
                  <Td className="font-mono text-xs text-slate-600">{a.ip || '—'}</Td>
                  <Td className="text-slate-600">{device(a.user_agent)}</Td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </Card>
  )
}
