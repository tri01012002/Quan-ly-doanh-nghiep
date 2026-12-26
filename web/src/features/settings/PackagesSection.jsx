import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, servicesByCategory } from '../../lib/labels.js'
import { vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { MoneyInput } from '../cashier/common.jsx'
import { Card, SectionHeader, StatusBadge, Td, Th, toInt, useAction, useLoad } from './common.jsx'

const MAX_SESSIONS = 50

export default function PackagesSection({ me }) {
  const canEdit = can(me, 'packages.edit')
  const [data, error, reload] = useLoad(async () => {
    const [packages, services] = await Promise.all([
      api('/packages', { params: { include_inactive: true } }),
      api('/services'),
    ])
    return { packages, services }
  }, [])
  const [editing, setEditing] = useState(null)
  const [showInactive, setShowInactive] = useState(false)
  const packages = (data?.packages || []).filter((p) => showInactive || p.is_active)

  return (
    <>
      <SectionHeader
        title="Gói dịch vụ"
        description="Gói nhiều buổi bán trước, ví dụ 10 buổi massage, combo trị liệu cổ vai gáy. Bán gói ở Thu ngân; mỗi lần khách đến, hoàn thành lịch hẹn là trừ một buổi."
      >
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />
          Hiện gói đã ngừng bán
        </label>
        {can(me, 'packages.add') && <Button variant="primary" onClick={() => setEditing({})}>+ Thêm gói</Button>}
      </SectionHeader>
      <ErrorBanner error={error} />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Mã</Th><Th>Tên gói</Th><Th>Gồm</Th><Th className="text-right">Giá gói</Th><Th className="text-right">Khách tiết kiệm</Th><Th>Hạn dùng</Th><Th>Trạng thái</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!data && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {data && packages.length === 0 && (
              <tr><td className="px-3 py-2.5 text-slate-500" colSpan={7}>Chưa có gói nào. Ví dụ: “Gói 10 buổi massage body” giá 3.500.000đ, dùng trong 6 tháng.</td></tr>
            )}
            {packages.map((p) => (
              <tr key={p.id} className={canEdit ? 'cursor-pointer hover:bg-slate-50' : ''} onClick={canEdit ? () => setEditing(p) : undefined}>
                <Td className="font-mono text-xs text-slate-500">{p.code}</Td>
                <Td>
                  <div className="font-medium text-slate-900">{p.name}</div>
                  {p.description && <div className="line-clamp-1 text-xs text-slate-500">{p.description}</div>}
                </Td>
                <Td>{p.items.map((i) => <div key={i.service_id}>{i.sessions} × {i.service_name}</div>)}</Td>
                <Td className="whitespace-nowrap text-right font-medium">{vnd(p.price_vnd)}</Td>
                <Td className="whitespace-nowrap text-right text-slate-600">
                  {p.saving_vnd > 0 ? `${vnd(p.saving_vnd)} (${Math.round((p.saving_vnd * 100) / p.list_value_vnd)}%)` : '–'}
                </Td>
                <Td className="whitespace-nowrap">{p.valid_days ? `${p.valid_days} ngày` : 'Không hạn'}</Td>
                <Td><StatusBadge active={p.is_active} on="Đang bán" off="Ngừng bán" /></Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {editing && data && (
        <PackageDialog pkg={editing.id ? editing : null} services={data.services}
                       onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />
      )}
    </>
  )
}

function PackageDialog({ pkg, services, onClose, onSaved }) {
  const [form, setForm] = useState(() => ({
    code: pkg?.code || '',
    name: pkg?.name || '',
    description: pkg?.description || '',
    price_vnd: pkg?.price_vnd ?? 0,
    valid_days: pkg?.valid_days ?? 180,
    is_active: pkg?.is_active ?? true,
    items: pkg?.items.map((i) => ({ service_id: i.service_id, sessions: i.sessions })) || [{ service_id: '', sessions: 10 }],
  }))
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const setItem = (index, patch) => setForm((f) => ({ ...f, items: f.items.map((it, i) => (i === index ? { ...it, ...patch } : it)) }))
  const byId = Object.fromEntries(services.map((s) => [s.id, s]))
  const items = form.items.filter((i) => i.service_id)
  const sessions = items.reduce((n, i) => n + (toInt(i.sessions) || 0), 0)
  const listValue = items.reduce((n, i) => n + (byId[i.service_id]?.price_vnd || 0) * (toInt(i.sessions) || 0), 0)
  const duplicate = new Set(items.map((i) => i.service_id)).size !== items.length
  const ready = form.name.trim() && (pkg || form.code.trim()) && items.length > 0 && sessions <= MAX_SESSIONS && !duplicate

  const save = () => run(async () => {
    const body = {
      name: form.name.trim(),
      description: form.description.trim() || null,
      price_vnd: form.price_vnd || 0,
      valid_days: toInt(form.valid_days),
      items: items.map((i) => ({ service_id: i.service_id, sessions: toInt(i.sessions) || 1 })),
    }
    if (pkg) await api(`/packages/${pkg.id}`, { method: 'PATCH', body: { ...body, is_active: form.is_active } })
    else await api('/packages', { method: 'POST', body: { ...body, code: form.code.trim() } })
    onSaved()
  })

  return (
    <Modal
      title={pkg ? `Sửa gói · ${pkg.code}` : 'Thêm gói dịch vụ'}
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || !ready} onClick={save}>Lưu</Button>
      </>}
    >
      <div className="grid grid-cols-3 gap-3">
        <Field label="Mã">
          <input className={inputClass} value={form.code} onChange={set('code')} disabled={Boolean(pkg)} placeholder="VD: MSG10" />
        </Field>
        <div className="col-span-2">
          <Field label="Tên gói"><input className={inputClass} value={form.name} onChange={set('name')} placeholder="Gói 10 buổi massage body" /></Field>
        </div>
      </div>
      <div>
        <div className="mb-1 text-sm font-medium text-slate-700">Gồm các buổi</div>
        <div className="space-y-2">
          {form.items.map((it, index) => (
            <div key={index} className="flex items-center gap-2">
              <select className={inputClass} value={it.service_id} aria-label={`Dịch vụ dòng ${index + 1}`}
                      onChange={(e) => setItem(index, { service_id: e.target.value })}>
                <option value="">— Chọn dịch vụ —</option>
                {servicesByCategory(services).map(([label, list]) => (
                  <optgroup key={label} label={label}>
                    {list.map((s) => <option key={s.id} value={s.id}>{s.name} · {vnd(s.price_vnd)}</option>)}
                  </optgroup>
                ))}
              </select>
              <input className={`${inputClass} !w-20`} type="number" min="1" max={MAX_SESSIONS} value={it.sessions}
                     aria-label={`Số buổi dòng ${index + 1}`} onChange={(e) => setItem(index, { sessions: e.target.value })} />
              <span className="shrink-0 text-sm text-slate-500">buổi</span>
              {form.items.length > 1 && (
                <button type="button" className="text-slate-400 hover:text-rose-600" aria-label="Bỏ dòng"
                        onClick={() => setForm((f) => ({ ...f, items: f.items.filter((_, i) => i !== index) }))}>✕</button>
              )}
            </div>
          ))}
        </div>
        {form.items.length < 10 && (
          <button type="button" className="mt-1 text-sm text-indigo-600 hover:underline"
                  onClick={() => setForm((f) => ({ ...f, items: [...f.items, { service_id: '', sessions: 5 }] }))}>
            + Thêm dịch vụ vào gói (combo)
          </button>
        )}
        {duplicate && <p className="mt-1 text-xs text-rose-700">Một dịch vụ chỉ ghi một dòng: tăng số buổi thay vì thêm dòng.</p>}
        {sessions > MAX_SESSIONS && <p className="mt-1 text-xs text-rose-700">Một gói tối đa {MAX_SESSIONS} buổi.</p>}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Giá gói" hint={listValue > 0 ? `Mua lẻ ${vnd(listValue)} · khách tiết kiệm ${vnd(Math.max(listValue - form.price_vnd, 0))}` : null}>
          <MoneyInput value={form.price_vnd} onChange={(v) => setForm((f) => ({ ...f, price_vnd: v }))} />
        </Field>
        <Field label="Hạn dùng (ngày, kể từ ngày mua)" hint="Để trống: không hạn">
          <input className={inputClass} type="number" min="1" max="3650" value={form.valid_days ?? ''} onChange={set('valid_days')} />
        </Field>
      </div>
      <Field label="Mô tả" hint="Lễ tân và AI dùng để giới thiệu gói. Không ghi cam kết hiệu quả điều trị.">
        <textarea className={inputClass} rows={2} value={form.description} onChange={set('description')} />
      </Field>
      {pkg && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.is_active} onChange={(e) => setForm((f) => ({ ...f, is_active: e.target.checked }))} />
          Đang bán (bỏ chọn để ngừng bán; khách đã mua vẫn dùng tiếp)
        </label>
      )}
      {pkg && <p className="text-xs text-slate-500">Sửa gói chỉ áp dụng cho lần bán sau; gói khách đã mua giữ nguyên.</p>}
      <ErrorBanner error={error} />
    </Modal>
  )
}
