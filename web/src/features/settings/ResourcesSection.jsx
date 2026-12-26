import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, RESOURCE_TYPES, resourceTypeLabel } from '../../lib/labels.js'
import { Button, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Td, Th, useAction, useLoad } from './common.jsx'

const OTHER = '__other'

export default function ResourcesSection({ me, branch }) {
  const canEdit = can(me, 'resources.add')
  const [resources, error, reload] = useLoad(() => api(`/branches/${branch.id}/resources`), [branch.id])
  const [form, setForm] = useState({ name: '', type: 'room', custom: '' })
  const { busy, error: actionError, setError, run } = useAction()

  const resourceType = form.type === OTHER ? form.custom.trim() : form.type
  const validType = /^[a-z0-9_]+$/.test(resourceType)

  const add = () => run(async () => {
    await api('/resources', { method: 'POST', body: { branch_id: branch.id, name: form.name.trim(), resource_type: resourceType } })
    setForm((f) => ({ ...f, name: '' }))
    await reload()
  })
  const setActive = (resource, active) => run(async () => {
    await api(`/resources/${resource.id}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' })
    await reload()
  })

  const groups = {}
  for (const r of resources || []) (groups[r.resource_type] ||= []).push(r)

  return (
    <>
      <SectionHeader
        title={`Phòng & máy · ${branch.name}`}
        description="Một lịch hẹn chỉ được nhận khi còn trống đủ phòng, giường, ghế hoặc máy mà dịch vụ cần. Tắt khi đang sửa chữa, lịch mới sẽ không xếp vào."
      />
      <ErrorBanner error={error || actionError} onClose={actionError ? () => setError(null) : undefined} />
      {canEdit && <Card className="mb-4 p-4">
        <div className="grid grid-cols-[1fr_200px_auto] items-end gap-3">
          <Field label="Tên">
            <input
              className={inputClass}
              value={form.name}
              placeholder="VD: Phòng 5, Máy laser Diode 2"
              onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            />
          </Field>
          <Field label="Loại">
            <select className={inputClass} value={form.type} onChange={(e) => setForm((f) => ({ ...f, type: e.target.value }))}>
              {Object.entries(RESOURCE_TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              <option value={OTHER}>Loại khác…</option>
            </select>
          </Field>
          <Button variant="primary" disabled={busy || !form.name.trim() || !validType} onClick={add}>+ Thêm</Button>
        </div>
        {form.type === OTHER && (
          <div className="mt-3 max-w-sm">
            <Field label="Mã loại" hint="Chữ thường không dấu, số, gạch dưới. VD: hifu_machine">
              <input className={inputClass} value={form.custom} onChange={(e) => setForm((f) => ({ ...f, custom: e.target.value }))} />
            </Field>
          </div>
        )}
      </Card>}
      {!resources && <div className="text-sm text-slate-500">Đang tải…</div>}
      {resources && resources.length === 0 && <div className="text-sm text-slate-500">Chi nhánh chưa có phòng hay máy nào.</div>}
      <div className="grid gap-4 md:grid-cols-2">
        {Object.entries(groups).map(([type, items]) => (
          <Card key={type} className="overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-3 py-2">
              <span className="font-medium text-slate-800">{resourceTypeLabel(type)}</span>
              <span className="text-xs text-slate-500">{items.filter((r) => r.is_active).length} đang dùng</span>
            </div>
            <table className="w-full text-sm">
              <thead className="sr-only"><tr><Th>Tên</Th><Th>Trạng thái</Th><Th>Thao tác</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((r) => (
                  <tr key={r.id}>
                    <Td className={r.is_active ? '' : 'text-slate-400'}>{r.name}</Td>
                    <Td><StatusBadge active={r.is_active} off="Tạm tắt" /></Td>
                    <Td className="text-right">
                      {can(me, r.is_active ? 'resources.lock' : 'resources.unlock') && <Button variant="ghost" className="!py-0.5 text-xs" disabled={busy} onClick={() => setActive(r, !r.is_active)}>
                        {r.is_active ? 'Tạm tắt' : 'Bật lại'}
                      </Button>}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        ))}
      </div>
    </>
  )
}
