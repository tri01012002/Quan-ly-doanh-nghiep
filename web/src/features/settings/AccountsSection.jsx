import { useState } from 'react'

import { api } from '../../lib/api.js'
import { ROLES } from '../../lib/labels.js'
import { Badge, Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Td, Th, canEditSettings, useAction, useLoad } from './common.jsx'

const ALL = ''

export default function AccountsSection({ me, branches }) {
  const [data, error, reload] = useLoad(async () => {
    const [accounts, employees] = await Promise.all([api('/staff-accounts'), api('/employees')])
    return { accounts, employees }
  }, [])
  const [editing, setEditing] = useState(null)
  const [creating, setCreating] = useState(false)
  const branchName = (id) => (id ? branches.find((b) => b.id === id)?.name || 'Chi nhánh khác' : 'Tất cả chi nhánh')
  // The owner edits every account but their own; there is one owner, so nobody edits theirs.
  const canEdit = (a) => canEditSettings(me) && a.user_id !== me.user_id && a.role !== 'owner'

  return (
    <>
      <SectionHeader
        title="Tài khoản đăng nhập"
        description="Vai trò quyết định ai xem được gì: kỹ thuật viên và bác sĩ chỉ thấy lịch của mình, không thấy số điện thoại khách. Nhân viên nghỉ việc thì khóa tài khoản, không xóa, để giữ lịch sử."
      >
        {canEditSettings(me) && <Button variant="primary" onClick={() => setCreating(true)}>+ Tạo tài khoản</Button>}
      </SectionHeader>
      <ErrorBanner error={error} />
      <Card className="overflow-hidden">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Người dùng</Th><Th>Vai trò</Th><Th>Phạm vi</Th><Th>Hồ sơ nhân viên</Th><Th>Trạng thái</Th><Th /></tr>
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
                <Td>{branchName(a.branch_id)}</Td>
                <Td>{a.employee_name || <span className="text-slate-400">—</span>}</Td>
                <Td><StatusBadge active={a.status === 'active'} on="Hoạt động" off="Đã khóa" /></Td>
                <Td className="text-right">
                  {canEdit(a) && <Button variant="ghost" className="!py-0.5 text-xs" onClick={() => setEditing(a)}>Sửa</Button>}
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {editing && (
        <EditAccountDialog
          me={me}
          account={editing}
          branches={branches}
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
  return Object.entries(ROLES).filter(([k]) => k !== 'owner')  // one owner: the account that set the system up
}

function BranchSelect({ me, branches, value, onChange }) {
  return (
    <select className={inputClass} value={value} onChange={(e) => onChange(e.target.value)}>
      {!me.branch_id && <option value={ALL}>Tất cả chi nhánh</option>}
      {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
    </select>
  )
}

function EditAccountDialog({ me, account, branches, onClose, onSaved }) {
  const [role, setRole] = useState(account.role)
  const [branchId, setBranchId] = useState(account.branch_id || ALL)
  const [password, setPassword] = useState('')
  const { busy, error, run } = useAction()
  const active = account.status === 'active'

  const save = () => run(async () => {
    const body = {}
    if (role !== account.role) body.role = role
    if ((branchId || null) !== account.branch_id) body.branch_id = branchId || null
    if (password) body.password = password
    if (Object.keys(body).length) await api(`/staff-accounts/${account.user_id}`, { method: 'PATCH', body })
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
        <Button variant={active ? 'danger' : 'success'} className="mr-auto" disabled={busy} onClick={toggleLock}>
          {active ? 'Khóa tài khoản' : 'Mở khóa'}
        </Button>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || (password && password.length < 8)} onClick={save}>Lưu</Button>
      </>}
    >
      <p className="text-sm text-slate-500">{account.email}</p>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Vai trò">
          <select className={inputClass} value={role} onChange={(e) => setRole(e.target.value)}>
            {roleOptions(me).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Phạm vi"><BranchSelect me={me} branches={branches} value={branchId} onChange={setBranchId} /></Field>
      </div>
      <Field label="Đặt mật khẩu mới" hint="Để trống nếu không đổi. Ít nhất 8 ký tự.">
        <input className={inputClass} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

function NewAccountDialog({ me, branches, employees, onClose, onSaved }) {
  const [form, setForm] = useState({ employee_id: '', full_name: '', email: '', password: '', role: 'receptionist', branch_id: me.branch_id || ALL })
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
        branch_id: form.branch_id || null, employee_id: form.employee_id || null },
    })
    onSaved()
  })
  return (
    <Modal
      title="Tạo tài khoản"
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || !form.full_name.trim() || !form.email.includes('@') || form.password.length < 8} onClick={save}>Tạo</Button>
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
          <select className={inputClass} value={form.role} onChange={set('role')}>
            {roleOptions(me).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Phạm vi">
          <BranchSelect me={me} branches={branches} value={form.branch_id} onChange={(v) => setForm((f) => ({ ...f, branch_id: v }))} />
        </Field>
      </div>
      <Field label="Mật khẩu tạm" hint="Ít nhất 8 ký tự. Gửi riêng cho nhân viên.">
        <input className={inputClass} type="password" value={form.password} onChange={set('password')} autoComplete="new-password" />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}
