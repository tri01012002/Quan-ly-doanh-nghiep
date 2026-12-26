import { useState } from 'react'

import { api } from '../../../lib/api.js'
import { ROLES } from '../../../lib/labels.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../../components/ui.jsx'
import { Card, StatusBadge, Td, Th, useAction } from '../common.jsx'

export default function RolesTab({ data, roles, onOpen, onEdit, onCopy }) {
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 bg-slate-50">
          <tr><Th>Tên vai trò</Th><Th>Mô tả</Th><Th>Mô hình hoạt động</Th><Th>Phạm vi mặc định</Th><Th className="text-right">Số tài khoản</Th><Th>Trạng thái</Th><Th /></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {roles.map((r) => (
            <tr key={r.key}>
              <Td className="font-medium text-slate-900">{r.name}</Td>
              <Td className="max-w-sm text-slate-600">{r.description}</Td>
              <Td>{r.business_model_name}</Td><Td>{r.default_scope}</Td><Td className="text-right">{r.accounts}</Td>
              <Td><StatusBadge active={r.is_active} on="Đang dùng" off="Đã ngừng" /></Td>
              <Td>
                <div className="flex justify-end gap-1 whitespace-nowrap">
                  {r.locked ? <span className="text-xs text-slate-500">Toàn quyền, không đổi</span> : <>
                    <Button className="!px-2 !py-0.5 text-xs" onClick={() => onOpen(r.key)}>Phân quyền</Button>
                    {data.can_edit && <Button className="!px-2 !py-0.5 text-xs" onClick={() => onEdit(r)}>Sửa</Button>}
                    {data.can_edit && <Button className="!px-2 !py-0.5 text-xs" onClick={() => onCopy(r.key)}>Sao chép</Button>}
                  </>}
                </div>
              </Td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

/** A new role (empty or copied from one), or the name, description and state of an existing one. */
export function RoleDialog({ data, role, copy, onClose, onSaved }) {
  const source = data.role_info.find((r) => r.key === copy)
  const [form, setForm] = useState({ name: role?.name || (source ? `${source.name} (bản sao)` : ''), description: role?.description || source?.description || '',
    base_role: 'technician', copy_from: copy || '', is_active: role?.is_active ?? true })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = () => run(async () => {
    if (role) {
      const body = Object.fromEntries(['name', 'description', 'is_active'].filter((k) => form[k] !== role[k]).map((k) => [k, form[k]]))
      if (Object.keys(body).length) await api(`/roles/${role.key}`, { method: 'PATCH', body })
      onSaved({ name: form.name, key: role.key })
    } else {
      const made = await api('/roles', { method: 'POST', body: { name: form.name.trim(), description: form.description.trim() || null,
        base_role: form.copy_from ? null : form.base_role, copy_from: form.copy_from || null } })
      onSaved({ name: form.name, key: made.key })
    }
  })
  return (
    <Modal title={role ? `Sửa vai trò ${role.name}` : copy ? 'Sao chép vai trò' : 'Thêm vai trò'} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.name.trim()} onClick={save}>Lưu</Button></>}>
      <ErrorBanner error={error} />
      <Field label="Tên vai trò"><input className={inputClass} value={form.name} maxLength={100} onChange={set('name')} /></Field>
      <Field label="Mô tả"><input className={inputClass} value={form.description} maxLength={300} onChange={set('description')} /></Field>
      {!role && (
        <Field label="Quyền ban đầu" hint="Sau khi tạo, chỉnh từng quyền ở tab Phân quyền chức năng, rồi giao cho tài khoản ở tab Phân quyền theo nhân viên.">
          <select className={inputClass} value={form.copy_from} onChange={set('copy_from')}>
            <option value="">Theo nhóm vai trò nền</option>
            {data.role_info.filter((r) => !r.locked).map((r) => <option key={r.key} value={r.key}>Giống {r.name}</option>)}
          </select>
        </Field>
      )}
      {!role && !form.copy_from && (
        <Field label="Vai trò nền" hint="Vai trò mới chỉ giao được cho tài khoản thuộc nhóm này.">
          <select className={inputClass} value={form.base_role} onChange={set('base_role')}>
            {Object.entries(ROLES).filter(([k]) => k !== 'owner').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
      )}
      {role && !role.built_in && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_active} onChange={(e) => setForm((f) => ({ ...f, is_active: e.target.checked }))} />Đang dùng</label>}
    </Modal>
  )
}
