import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { ROLES } from '../../lib/labels.js'
import { Button, ConfirmDialog, ErrorBanner } from '../../components/ui.jsx'
import { canEditSettings, Card, SectionHeader, Td, Th, useAction, useLoad } from './common.jsx'

/** Cấu hình > Phân quyền: which role may see, edit, assign and export what. Owner edits, managers look. */
export default function PermissionsSection({ me }) {
  const [data, error, reload] = useLoad(() => api('/permissions'), [])
  const [draft, setDraft] = useState({}) // "permission|role" -> allowed
  const [confirmReset, setConfirmReset] = useState(false)
  const action = useAction()
  const editable = canEditSettings(me)

  useEffect(() => { setDraft({}) }, [data])

  if (error) return <ErrorBanner error={error} />
  if (!data) return <p className="text-sm text-slate-500">Đang tải…</p>

  const value = (p, role) => draft[`${p.key}|${role}`] ?? p.roles[role]
  const toggle = (p, role) => {
    const key = `${p.key}|${role}`
    const next = !value(p, role)
    setDraft((d) => {
      const copy = { ...d }
      if (next === p.roles[role]) delete copy[key]
      else copy[key] = next
      return copy
    })
  }
  const pending = Object.entries(draft)

  const save = () => action.run(async () => {
    await api('/permissions', { method: 'PUT', body: pending.map(([key, allowed]) => {
      const [permission, role] = key.split('|')
      return { permission, role, allowed }
    }) })
    reload()
  })
  const reset = () => action.run(async () => {
    await api('/permissions/reset', { method: 'POST' })
    setConfirmReset(false)
    reload()
  })

  const groups = [...new Set(data.permissions.map((p) => p.group))]

  return (
    <div>
      <SectionHeader
        title="Phân quyền theo vai trò"
        description="Mỗi tài khoản có một vai trò; tài khoản giới hạn chi nhánh chỉ làm việc trong chi nhánh đó. Bảng này chọn vai trò nào được làm gì. Máy chủ kiểm tra quyền ở mọi thao tác, kể cả khi gọi thẳng đường dẫn tải file. Chủ spa luôn có mọi quyền, trừ quyết định chuyên môn trong hồ sơ (chỉ khi chủ spa cũng là bác sĩ). Mọi thay đổi được ghi vào Nhật ký thay đổi."
      >
        {editable && (
          <>
            <Button variant="ghost" onClick={() => setConfirmReset(true)} disabled={action.busy}>Về mặc định</Button>
            <Button variant="primary" onClick={save} disabled={action.busy || pending.length === 0}>
              Lưu{pending.length > 0 && ` (${pending.length})`}
            </Button>
          </>
        )}
      </SectionHeader>
      <ErrorBanner error={action.error} onClose={() => action.setError(null)} />
      <Card className="mt-3 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <Th>Quyền</Th>
              {data.roles.map((r) => <Th key={r} className="text-center">{ROLES[r] || r}</Th>)}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {groups.map((group) => [
              <tr key={group} className="bg-slate-50/60"><Td className="text-xs font-semibold uppercase tracking-wide text-slate-500">{group}</Td>{data.roles.map((r) => <Td key={r} />)}</tr>,
              ...data.permissions.filter((p) => p.group === group).map((p) => (
                <tr key={p.key}>
                  <Td className="max-w-sm text-slate-700">{p.label}</Td>
                  {data.roles.map((role) => {
                    const on = value(p, role)
                    const changed = `${p.key}|${role}` in draft
                    const custom = p.roles[role] !== p.defaults[role]
                    const locked = (p.locked || []).includes(role) // Excel: "Không" — never granted to this role
                    return (
                      <Td key={role} className="text-center">
                        <input
                          type="checkbox"
                          checked={on}
                          disabled={!editable || locked}
                          title={locked ? 'Không cấp được cho vai trò này (quy định nghiệp vụ kế toán)' : undefined}
                          onChange={() => toggle(p, role)}
                          aria-label={`${p.label} · ${ROLES[role] || role}${locked ? ' (không cấp được)' : ''}`}
                          className={changed ? 'outline outline-2 outline-amber-400' : ''}
                        />
                        {custom && !changed && <span className="ml-1 text-[10px] text-amber-700" title="Khác mặc định">●</span>}
                      </Td>
                    )
                  })}
                </tr>
              )),
            ])}
          </tbody>
        </table>
      </Card>
      <p className="mt-2 text-xs text-slate-500">● Khác với mặc định. Ô xám không bấm được: quyền không bao giờ cấp cho vai trò đó (ví dụ thu ngân, lễ tân, quản lý không hoàn tiền, không khóa sổ). Đổi chi nhánh hay khóa một tài khoản: mục Tài khoản đăng nhập, có hiệu lực ngay ở thao tác tiếp theo, không cần đăng nhập lại.</p>
      {confirmReset && (
        <ConfirmDialog title="Về quyền mặc định?" confirmLabel="Về mặc định" variant="danger" busy={action.busy}
                       onConfirm={reset} onCancel={() => setConfirmReset(false)}>
          Mọi quyền đã cấp thêm hoặc thu hồi sẽ trở lại như mặc định.
        </ConfirmDialog>
      )}
    </div>
  )
}
