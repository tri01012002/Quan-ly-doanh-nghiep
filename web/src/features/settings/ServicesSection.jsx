import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, canAny, RESOURCE_TYPES, SERVICE_CATEGORIES, resourceTypeLabel } from '../../lib/labels.js'
import { vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Td, Th, toInt, useAction, useLoad } from './common.jsx'
import { VAT_RATES } from '../invoices/common.js'

export default function ServicesSection({ me, branch }) {
  const canEdit = canAny(me, 'services.edit', 'services.price', 'services.deactivate', 'services.restore')
  const [data, error, reload] = useLoad(async () => {
    const [services, resources] = await Promise.all([
      api('/services', { params: { include_inactive: true } }),
      api(`/branches/${branch.id}/resources`),
    ])
    return { services, resources }
  }, [branch.id])
  const [editing, setEditing] = useState(null) // service or {} for new
  const [showInactive, setShowInactive] = useState(false)
  const [category, setCategory] = useState('')

  const shown = (data?.services || []).filter((s) => showInactive || s.is_active)
  const services = shown.filter((s) => !category || s.category === category)
  const counts = shown.reduce((acc, s) => ({ ...acc, [s.category]: (acc[s.category] || 0) + 1 }), {})
  const typesHere = new Set((data?.resources || []).filter((r) => r.is_active).map((r) => r.resource_type))

  return (
    <>
      <SectionHeader
        title="Dịch vụ & bảng giá"
        description="AI tư vấn chỉ được báo giá đúng như bảng này. Thời gian dọn phòng được cộng sau mỗi lịch để không xếp lịch sát nhau."
      >
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />
          Hiện dịch vụ đã ngừng
        </label>
        {can(me, 'services.add') && <Button variant="primary" onClick={() => setEditing({})}>+ Thêm dịch vụ</Button>}
      </SectionHeader>
      <ErrorBanner error={error} />
      <div className="mb-3 flex flex-wrap gap-1.5" role="group" aria-label="Lọc theo nhóm">
        {[['', 'Tất cả', shown.length], ...Object.entries(SERVICE_CATEGORIES).map(([k, v]) => [k, v, counts[k] || 0])]
          .filter(([k, , n]) => !k || n > 0 || k === category)
          .map(([k, label, n]) => (
            <button key={k || 'all'} type="button" onClick={() => setCategory(k)} aria-pressed={category === k}
                    className={`rounded-full px-3 py-1 text-xs ring-1 ${category === k ? 'bg-indigo-600 text-white ring-indigo-600' : 'bg-white text-slate-700 ring-slate-300 hover:bg-slate-50'}`}>
              {label} <span className="opacity-70">{n}</span>
            </button>
          ))}
      </div>
      <Card className="overflow-hidden">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Mã</Th><Th>Tên dịch vụ</Th><Th>Nhóm</Th><Th className="text-right">Thời lượng</Th><Th className="text-right">Giá</Th><Th>Cần dùng</Th><Th>Trạng thái</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!data && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {data && services.length === 0 && <tr><Td className="text-slate-500">Chưa có dịch vụ nào.</Td></tr>}
            {services.map((s) => (
              <tr key={s.id} className={canEdit ? 'cursor-pointer hover:bg-slate-50' : ''} onClick={canEdit ? () => setEditing(s) : undefined}>
                <Td className="font-mono text-xs text-slate-500">{s.code}</Td>
                <Td>
                  <div className="font-medium text-slate-900">{s.name}</div>
                  {s.description && <div className="line-clamp-1 text-xs text-slate-500">{s.description}</div>}
                </Td>
                <Td>{SERVICE_CATEGORIES[s.category] || s.category}</Td>
                <Td className="whitespace-nowrap text-right">
                  {s.duration_minutes} phút{s.buffer_minutes > 0 && <span className="text-slate-400"> +{s.buffer_minutes}</span>}
                </Td>
                <Td className="whitespace-nowrap text-right font-medium">{s.price_varies ? <span className="text-slate-600">Nhập khi đặt{s.price_note && <span className="block max-w-56 whitespace-normal text-xs font-normal text-slate-500">{s.price_note}</span>}</span> : vnd(s.price_vnd)}</Td>
                <Td>
                  <div className="flex flex-wrap gap-1">
                    {s.resource_types.map((t) => (
                      <Badge key={t} className={typesHere.has(t) ? 'bg-slate-100 text-slate-700' : 'bg-rose-100 text-rose-700'}>
                        {resourceTypeLabel(t)}{!typesHere.has(t) && ' · chi nhánh chưa có'}
                      </Badge>
                    ))}
                  </div>
                </Td>
                <Td><StatusBadge active={s.is_active} off="Ngừng" /></Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {editing && (
        <ServiceDialog
          me={me}
          service={editing.id ? editing : null}
          knownTypes={typesHere}
          onClose={() => setEditing(null)}
          onSaved={() => { setEditing(null); reload() }}
        />
      )}
    </>
  )
}

function ServiceDialog({ me, service, knownTypes, onClose, onSaved }) {
  const [form, setForm] = useState(() => ({
    code: service?.code || '',
    name: service?.name || '',
    category: service?.category || 'spa',
    description: service?.description || '',
    duration_minutes: service?.duration_minutes ?? 60,
    buffer_minutes: service?.buffer_minutes ?? 10,
    price_vnd: service?.price_vnd ?? 0,
    price_varies: service?.price_varies ?? false,
    price_note: service?.price_note || '',
    resource_types: service?.resource_types || [],
    is_active: service?.is_active ?? true,
    vat_rate: service?.vat_rate || '',
  }))
  const { busy, error, run } = useAction()
  const mayEdit = service ? can(me, 'services.edit') : true
  const mayPrice = can(me, 'services.price')
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const types = [...new Set([...Object.keys(RESOURCE_TYPES), ...knownTypes, ...form.resource_types])]
  const toggleType = (t) => setForm((f) => ({
    ...f, resource_types: f.resource_types.includes(t) ? f.resource_types.filter((x) => x !== t) : [...f.resource_types, t],
  }))

  const save = () => run(async () => {
    const body = {
      name: form.name.trim(),
      category: form.category,
      description: form.description.trim() || null,
      duration_minutes: toInt(form.duration_minutes),
      buffer_minutes: toInt(form.buffer_minutes) ?? 0,
      price_vnd: form.price_varies ? 0 : toInt(form.price_vnd) ?? 0,
      price_varies: form.price_varies,
      price_note: form.price_note.trim() || null,
      resource_types: form.resource_types,
      vat_rate: form.vat_rate || null,
    }
    if (!mayPrice) { delete body.price_vnd; delete body.price_varies; delete body.price_note; delete body.vat_rate }
    if (service) {
      const all = { ...body, is_active: form.is_active }
      const changed = Object.fromEntries(Object.entries(all).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(service[k] ?? null)))
      if (Object.keys(changed).length) await api(`/services/${service.id}`, { method: 'PATCH', body: changed })
    } else await api('/services', { method: 'POST', body: { ...body, code: form.code.trim() } })
    onSaved()
  })

  return (
    <Modal
      title={service ? `Sửa dịch vụ · ${service.code}` : 'Thêm dịch vụ'}
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || !form.name.trim() || (!service && !form.code.trim())} onClick={save}>Lưu</Button>
      </>}
    >
      {!service && !mayPrice && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">Dịch vụ mới được lưu ở trạng thái ngừng và báo chủ spa đặt giá bán. Có giá rồi mới đưa vào kinh doanh.</p>
      )}
      <fieldset disabled={!mayEdit && !mayPrice} className="min-w-0 space-y-4">
      <div className="grid grid-cols-3 gap-3">
        <Field label="Mã">
          <input className={inputClass} value={form.code} onChange={set('code')} disabled={Boolean(service)} placeholder="VD: FACIAL60" />
        </Field>
        <div className="col-span-2">
          <Field label="Tên dịch vụ"><input className={inputClass} value={form.name} onChange={set('name')} /></Field>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Nhóm">
          <select className={inputClass} value={form.category} onChange={set('category')}>
            {Object.entries(SERVICE_CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
        <Field label="Giá (đồng)" hint={vnd(toInt(form.price_vnd))}>
          <input className={inputClass} type="number" min="0" step="10000" value={form.price_vnd} onChange={set('price_vnd')} disabled={!mayPrice || form.price_varies} title={mayPrice ? undefined : 'Cần quyền sửa giá bán'} />
        </Field>
        <Field label="Thời lượng (phút)">
          <input className={inputClass} type="number" min="5" max="600" step="5" value={form.duration_minutes} onChange={set('duration_minutes')} />
        </Field>
        <Field label="Dọn phòng sau (phút)">
          <input className={inputClass} type="number" min="0" max="120" step="5" value={form.buffer_minutes} onChange={set('buffer_minutes')} />
        </Field>
        <Field label="Thuế GTGT trên hóa đơn" hint="Ví dụ tẩy trắng răng là làm đẹp nên chịu thuế, dù thuộc nhóm nha khoa">
          <select className={inputClass} value={form.vat_rate} onChange={set('vat_rate')} disabled={!mayPrice}>
            <option value="">Theo mặc định của nhóm</option>
            {Object.entries(VAT_RATES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
      </div>
      <div className="space-y-2 rounded-lg border border-slate-200 p-3">
        <label className="flex items-center gap-2 text-sm font-medium text-slate-700">
          <input type="checkbox" checked={form.price_varies} disabled={!mayPrice} onChange={(e) => setForm((f) => ({ ...f, price_varies: e.target.checked }))} />
          Giá không cố định: lễ tân nhập giá mỗi lần đặt lịch
        </label>
        {form.price_varies && (
          <Field label="Mức giá tham khảo" hint="Chỉ nhân viên thấy khi nhập giá">
            <input className={inputClass} maxLength={200} value={form.price_note} disabled={!mayPrice} onChange={set('price_note')} placeholder="VD: 300.000 – 500.000đ" />
          </Field>
        )}
      </div>
      <Field label="Mô tả" hint="AI dùng mô tả này để giới thiệu dịch vụ. Không ghi cam kết hiệu quả điều trị.">
        <textarea className={inputClass} rows={3} value={form.description} onChange={set('description')} />
      </Field>
      <div>
        <div className="mb-1 text-sm font-medium text-slate-700">Cần dùng</div>
        <div className="flex flex-wrap gap-2">
          {types.map((t) => (
            <label key={t} className="flex items-center gap-1.5 rounded-lg border border-slate-200 px-2 py-1 text-sm">
              <input type="checkbox" checked={form.resource_types.includes(t)} onChange={() => toggleType(t)} />
              {resourceTypeLabel(t)}
            </label>
          ))}
        </div>
        <p className="mt-1 text-xs text-slate-500">Mỗi lịch giữ một chỗ trống của từng loại đã chọn, ví dụ một phòng và một máy laser.</p>
      </div>
      </fieldset>
      {service && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_active} disabled={!can(me, service.is_active ? 'services.deactivate' : 'services.restore')} onChange={(e) => setForm((f) => ({ ...f, is_active: e.target.checked }))} />
          Đang kinh doanh (bỏ chọn để ngừng nhận lịch mới; lịch cũ giữ nguyên)
        </label>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}
