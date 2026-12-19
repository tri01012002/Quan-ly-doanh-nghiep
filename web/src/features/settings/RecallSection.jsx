import { useState } from 'react'

import { api } from '../../lib/api.js'
import { SERVICE_CATEGORIES } from '../../lib/labels.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Td, Th, Toggle, canEditSettings, useAction, useLoad } from './common.jsx'

const months = (days) => (days % 30 === 0 ? `${days / 30} tháng` : `${days} ngày`)

export default function RecallSection({ me }) {
  const canEdit = canEditSettings(me)
  const [data, error, reload] = useLoad(async () => {
    const [rules, services] = await Promise.all([api('/recall-rules'), api('/services', { params: { include_inactive: true } })])
    return { rules, services }
  }, [])
  const [editing, setEditing] = useState(null)
  const action = useAction()
  const names = Object.fromEntries((data?.services || []).map((s) => [s.id, s.name]))
  const toggle = (rule, key) => action.run(async () => {
    await api(`/recall-rules/${rule.id}`, { method: 'PATCH', body: { [key]: !rule[key] } })
    reload()
  })
  return (
    <>
      <SectionHeader
        title="Nhắc tái khám"
        description="Khách làm một dịch vụ trong quy tắc thì sau chu kỳ đó đến hạn quay lại (ví dụ khám và lấy cao răng 6 tháng, kiểm tra implant hằng năm). Danh sách khách đến hạn nằm ở tab Tái khám; khách quay lại làm thì tự ra khỏi danh sách."
      >
        {canEdit && <Button variant="primary" onClick={() => setEditing({})}>+ Thêm quy tắc</Button>}
      </SectionHeader>
      <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
      <Card>
        {data?.rules.length === 0 ? (
          <p className="p-6 text-center text-sm text-slate-500">Chưa có quy tắc nào.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50"><tr><Th>Quy tắc</Th><Th>Chu kỳ</Th><Th>Tính từ dịch vụ</Th><Th>Tự gửi ZNS</Th><Th>Trạng thái</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.rules || []).map((r) => (
                <tr key={r.id}>
                  <Td className="font-medium text-slate-900">{r.name}{r.suggest_service_id && <span className="block text-xs font-normal text-slate-500">Mời làm: {names[r.suggest_service_id]}</span>}</Td>
                  <Td>{months(r.interval_days)}</Td>
                  <Td className="max-w-xs text-slate-600">{r.service_ids.map((id) => names[id]).join(', ')}</Td>
                  <Td>
                    <Toggle checked={r.auto_send} disabled={!canEdit || action.busy} label={r.auto_send ? `Trước ${r.days_before} ngày${r.follow_up_days ? `, nhắc lại sau ${r.follow_up_days} ngày` : ''}` : 'Tắt'}
                            onChange={() => toggle(r, 'auto_send')} />
                  </Td>
                  <Td><StatusBadge active={r.is_active} /></Td>
                  <Td className="text-right">
                    {canEdit && <Button className="!px-2 !py-0.5 text-xs" onClick={() => setEditing(r)}>Sửa</Button>}
                    {canEdit && <Button variant="ghost" className="ml-1 !px-2 !py-0.5 text-xs" disabled={action.busy} onClick={() => toggle(r, 'is_active')}>{r.is_active ? 'Tắt' : 'Bật'}</Button>}
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      <p className="mt-3 text-xs text-slate-500">
        Tin nhắc là tin mời khách quay lại, nên chỉ gửi cho khách đã đồng ý nhận tin (Nghị định 91/2020), từ 8:00 đến 20:00, tối đa
        một tin mỗi ngày. Khi tự gửi, hệ thống gửi tối đa hai tin cho mỗi lần đến hạn và không gửi cho khách đã quá hạn hơn 30 ngày
        lúc bật; những khách đó để lễ tân hoặc telesale gọi. Cần mẫu ZNS "Nhắc tái khám" ở Kênh chat & ZNS.
      </p>
      {editing && data && <RuleDialog rule={editing.id ? editing : null} services={data.services} onClose={() => setEditing(null)}
                                       onSaved={() => { setEditing(null); reload() }} />}
    </>
  )
}

function RuleDialog({ rule, services, onClose, onSaved }) {
  const [form, setForm] = useState(() => ({
    name: rule?.name || '', interval_days: rule?.interval_days ?? 180, service_ids: rule?.service_ids || [],
    suggest_service_id: rule?.suggest_service_id || '', auto_send: rule?.auto_send ?? false,
    days_before: rule?.days_before ?? 7, follow_up_days: rule?.follow_up_days ?? 14,
  }))
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const toggle = (id) => setForm((f) => ({ ...f, service_ids: f.service_ids.includes(id) ? f.service_ids.filter((x) => x !== id) : [...f.service_ids, id] }))
  const active = services.filter((s) => s.is_active || form.service_ids.includes(s.id))
  const groups = Object.entries(SERVICE_CATEGORIES).map(([k, label]) => [label, active.filter((s) => s.category === k)]).filter(([, list]) => list.length)
  const save = () => run(async () => {
    const body = { ...form, name: form.name.trim(), interval_days: Number(form.interval_days), days_before: Number(form.days_before),
      follow_up_days: Number(form.follow_up_days), suggest_service_id: form.suggest_service_id || null }
    if (rule) await api(`/recall-rules/${rule.id}`, { method: 'PATCH', body })
    else await api('/recall-rules', { method: 'POST', body })
    onSaved()
  })
  return (
    <Modal wide title={rule ? `Sửa quy tắc · ${rule.name}` : 'Thêm quy tắc nhắc'} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !form.name.trim() || form.service_ids.length === 0} onClick={save}>Lưu</Button></>}>
      <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
        <Field label="Tên quy tắc"><input className={inputClass} value={form.name} onChange={set('name')} maxLength={200} placeholder="Khám định kỳ & lấy cao răng" /></Field>
        <Field label="Chu kỳ (ngày)" hint={months(Number(form.interval_days) || 0)}>
          <input type="number" min={7} max={1095} className={inputClass} value={form.interval_days} onChange={set('interval_days')} />
        </Field>
      </div>
      <fieldset>
        <legend className="mb-1 text-sm font-medium text-slate-700">Tính chu kỳ từ lần cuối khách làm một trong các dịch vụ</legend>
        {groups.map(([label, list]) => (
          <div key={label} className="mb-2">
            <div className="text-xs text-slate-500">{label}</div>
            <div className="flex flex-wrap gap-2">
              {list.map((s) => (
                <label key={s.id} className="flex items-center gap-1.5 rounded-lg border border-slate-200 px-2 py-1 text-sm">
                  <input type="checkbox" checked={form.service_ids.includes(s.id)} onChange={() => toggle(s.id)} />{s.name}
                </label>
              ))}
            </div>
          </div>
        ))}
      </fieldset>
      <Field label="Dịch vụ mời khách làm" hint="Hiện trong tin nhắc và khi gọi">
        <select className={inputClass} value={form.suggest_service_id} onChange={set('suggest_service_id')}>
          <option value="">Không ghi</option>
          {active.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      </Field>
      <div className="space-y-3 rounded-lg border border-slate-200 p-3">
        <Toggle checked={form.auto_send} label="Tự gửi tin ZNS" onChange={(v) => setForm((f) => ({ ...f, auto_send: v }))} />
        <fieldset disabled={!form.auto_send} className="grid gap-3 sm:grid-cols-2">
          <Field label="Gửi trước ngày đến hạn (ngày)"><input type="number" min={0} max={60} className={inputClass} value={form.days_before} onChange={set('days_before')} /></Field>
          <Field label="Chưa đặt lịch thì nhắc lại sau hạn (ngày)" hint="0: không nhắc lại"><input type="number" min={0} max={90} className={inputClass} value={form.follow_up_days} onChange={set('follow_up_days')} /></Field>
        </fieldset>
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}
