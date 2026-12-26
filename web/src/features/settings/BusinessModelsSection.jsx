import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { can, BUSINESS_MODELS } from '../../lib/labels.js'
import { vnd } from '../../lib/time.js'
import { Badge, Button, ConfirmDialog, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, Td, Th, useAction, useLoad } from './common.jsx'

const MODEL_KEYS = Object.keys(BUSINESS_MODELS)
const MODEL_COLOR = { dental: 'border-t-emerald-600', aesthetic: 'border-t-pink-500', therapy: 'border-t-amber-700' }
const TYPES = { text: 'Đoạn văn', line: 'Một dòng', bool: 'Có / không', number: 'Số', select: 'Chọn một' }

/** Mô hình kinh doanh (TC-002-01): which branch runs what, each model's record fields, all models side by side. */
export default function BusinessModelsSection({ me, onBranchesChanged }) {
  const [days, setDays] = useState(30)
  const [view, error, reload] = useLoad(() => api('/business-models', { params: { days } }), [days])
  const isOwner = can(me, 'business_models.configure')
  return (
    <>
      <SectionHeader
        title="Mô hình kinh doanh"
        description="Nha khoa, thẩm mỹ, massage / vật lý trị liệu chạy chung một hệ thống: khách, lịch hẹn, thu tiền dùng chung; mỗi chi nhánh chỉ bán dịch vụ, mở hồ sơ của mô hình mình có; mỗi mô hình có trường hồ sơ riêng."
      >
        <select className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={days}
                onChange={(e) => setDays(Number(e.target.value))} aria-label="Khoảng thời gian">
          <option value={7}>7 ngày qua</option>
          <option value={30}>30 ngày qua</option>
          <option value={90}>90 ngày qua</option>
        </select>
      </SectionHeader>
      <ErrorBanner error={error} />
      {view && <Overview view={view} />}
      {view && <BranchMatrix view={view} isOwner={isOwner} onSaved={async () => { await reload(); onBranchesChanged?.() }} />}
      <FieldsEditor isOwner={isOwner} />
    </>
  )
}

function Overview({ view }) {
  return (
    <div className="mb-6 grid gap-3 md:grid-cols-3">
      {view.models.map((m) => (
        <Card key={m.model} className={`border-t-4 p-4 ${MODEL_COLOR[m.model]}`}>
          <div className="flex items-baseline justify-between">
            <h2 className="font-semibold text-slate-900">{m.label}</h2>
            <span className="text-xs text-slate-500">{m.share}% doanh thu</span>
          </div>
          <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{vnd(m.revenue_vnd)}</div>
          <div className="text-xs text-slate-500">{m.bookings} lượt đã làm · {view.days} ngày qua</div>
          <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
            <dt className="text-slate-500">Dịch vụ</dt><dd className="text-right tabular-nums">{m.services}</dd>
            <dt className="text-slate-500">Bác sĩ, KTV</dt><dd className="text-right tabular-nums">{m.staff}</dd>
            <dt className="text-slate-500">Hồ sơ đang theo dõi</dt><dd className="text-right tabular-nums">{m.open_records}</dd>
            <dt className="text-slate-500">Tái khám 7 ngày tới</dt><dd className="text-right tabular-nums">{m.follow_ups_due}</dd>
          </dl>
          <div className="mt-3 border-t border-slate-100 pt-2 text-xs">
            {m.branches.length === 0 ? <span className="text-slate-400">Chưa chi nhánh nào chạy mô hình này</span> : m.branches.map((b) => (
              <div key={b.id} className="flex justify-between text-slate-600">
                <span>{b.name}</span><span className="tabular-nums">{vnd(b.revenue_vnd)} · {b.bookings} lượt</span>
              </div>
            ))}
          </div>
        </Card>
      ))}
    </div>
  )
}

function BranchMatrix({ view, isOwner, onSaved }) {
  const initial = () => Object.fromEntries(view.branches.map((b) => [b.id, b.models]))
  const [draft, setDraft] = useState(initial)
  const { busy, error, setError, run } = useAction()
  useEffect(() => { setDraft(initial()) }, [view]) // eslint-disable-line react-hooks/exhaustive-deps
  const changed = view.branches.filter((b) => [...draft[b.id]].sort().join() !== [...b.models].sort().join())
  const toggle = (branchId, model) => setDraft((d) => ({
    ...d, [branchId]: d[branchId].includes(model) ? d[branchId].filter((m) => m !== model) : [...d[branchId], model],
  }))
  const save = () => run(async () => {
    for (const b of changed) {
      await api(`/branches/${b.id}`, { method: 'PATCH', body: { business_models: draft[b.id] } })
    }
    await onSaved()
  })
  return (
    <Card className="mb-6">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-800">Chi nhánh chạy mô hình nào</h2>
          <p className="text-xs text-slate-500">Chi nhánh chỉ hiện, chỉ đặt lịch (kể cả AI chat) dịch vụ của mô hình được bật. Không tắt được mô hình còn lịch hẹn sắp tới.</p>
        </div>
        {isOwner && changed.length > 0 && (
          <div className="flex gap-2">
            <Button variant="ghost" onClick={() => { setDraft(initial()); setError(null) }}>Hoàn tác</Button>
            <Button variant="primary" disabled={busy} onClick={save}>Lưu</Button>
          </div>
        )}
      </div>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <table className="w-full text-sm">
        <thead><tr><Th>Chi nhánh</Th>{MODEL_KEYS.map((m) => <Th key={m} className="text-center">{BUSINESS_MODELS[m]}</Th>)}</tr></thead>
        <tbody className="divide-y divide-slate-100">
          {view.branches.map((b) => (
            <tr key={b.id}>
              <Td className="font-medium">{b.name}</Td>
              {MODEL_KEYS.map((m) => (
                <Td key={m} className="text-center">
                  <input type="checkbox" aria-label={`${b.name}: ${BUSINESS_MODELS[m]}`} checked={draft[b.id]?.includes(m) || false}
                         disabled={!isOwner} onChange={() => toggle(b.id, m)} />
                </Td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

function FieldsEditor({ isOwner }) {
  const [model, setModel] = useState('dental')
  const [fields, error, reload] = useLoad(() => api(`/business-models/${model}/fields`), [model])
  const [draft, setDraft] = useState(null)
  const [resetting, setResetting] = useState(false)
  const [saved, setSaved] = useState(false)
  const { busy, error: saveError, setError, run } = useAction()
  useEffect(() => { setDraft(fields ? fields.map((f) => ({ ...f, optionsText: (f.options || []).join(', ') })) : null); setSaved(false) }, [fields])

  const update = (i, patch) => { setSaved(false); setDraft((d) => d.map((f, j) => (j === i ? { ...f, ...patch } : f))) }
  const move = (i, step) => setDraft((d) => {
    const next = [...d]
    const [item] = next.splice(i, 1)
    next.splice(i + step, 0, item)
    return next
  })
  const add = () => setDraft((d) => [...d, { key: null, label: '', type: 'line', required: false, hidden: false, clinical: false, built_in: false, optionsText: '', isNew: true }])
  const save = () => run(async () => {
    const body = draft.map((f) => ({
      key: f.key, label: f.label, type: f.type, required: f.required, hidden: f.hidden, clinical: f.clinical,
      options: f.type === 'select' ? f.optionsText.split(',').map((o) => o.trim()).filter(Boolean) : undefined,
      min: f.type === 'number' && f.min !== '' && f.min != null ? Number(f.min) : null,
      max: f.type === 'number' && f.max !== '' && f.max != null ? Number(f.max) : null,
    }))
    await api(`/business-models/${model}/fields`, { method: 'PUT', body: { fields: body } })
    await reload()
    setSaved(true)
  })

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-4 py-3">
        <h2 className="mr-auto text-sm font-semibold text-slate-800">Trường hồ sơ theo mô hình</h2>
        {MODEL_KEYS.map((m) => (
          <button key={m} type="button" onClick={() => setModel(m)}
                  className={`rounded-lg px-3 py-1.5 text-sm ${model === m ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
            {BUSINESS_MODELS[m]}
          </button>
        ))}
      </div>
      <p className="px-4 pt-3 text-xs text-slate-500">
        Đổi tên, sắp xếp, ẩn trường; đánh dấu <b>bắt buộc</b> (phải điền trước khi đóng hồ sơ) hay <b>chuyên môn</b> (chỉ người có
        quyền quyết định chuyên môn, mặc định bác sĩ, mới ghi). Thêm trường riêng của spa. Trường có sẵn không xóa được, chỉ ẩn;
        trường riêng bỏ đi thì được ẩn để giữ giá trị đã ghi trong hồ sơ cũ.
      </p>
      <ErrorBanner error={error || saveError} onClose={saveError ? () => setError(null) : undefined} />
      {draft && (
        <table className="mt-2 w-full text-sm">
          <thead><tr><Th className="w-16" /><Th>Tên trường</Th><Th>Loại</Th><Th className="text-center">Bắt buộc</Th><Th className="text-center">Chuyên môn</Th><Th className="text-center">Ẩn</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {draft.map((f, i) => (
              <tr key={f.key || `new-${i}`} className={f.hidden ? 'bg-slate-50 text-slate-400' : ''}>
                <Td className="whitespace-nowrap">
                  <button type="button" disabled={!isOwner || i === 0} className="px-1 text-slate-500 disabled:opacity-30" aria-label="Lên" onClick={() => move(i, -1)}>↑</button>
                  <button type="button" disabled={!isOwner || i === draft.length - 1} className="px-1 text-slate-500 disabled:opacity-30" aria-label="Xuống" onClick={() => move(i, 1)}>↓</button>
                </Td>
                <Td>
                  <div className="flex items-center gap-2">
                    <input className={inputClass} value={f.label} disabled={!isOwner} maxLength={120} onChange={(e) => update(i, { label: e.target.value })} />
                    <span className="shrink-0 whitespace-nowrap">{f.built_in ? <Badge>Có sẵn</Badge> : <Badge className="bg-indigo-50 text-indigo-700">Của spa</Badge>}</span>
                    {!f.built_in && isOwner && (
                      <button type="button" className="text-xs text-rose-600 hover:underline" onClick={() => setDraft((d) => d.filter((_, j) => j !== i))}>Bỏ</button>
                    )}
                  </div>
                  {f.type === 'select' && (
                    <input className={`${inputClass} mt-1 text-xs`} placeholder="Các lựa chọn, cách nhau bằng dấu phẩy" value={f.optionsText}
                           disabled={!isOwner} onChange={(e) => update(i, { optionsText: e.target.value })} />
                  )}
                  {f.type === 'number' && !f.built_in && (
                    <div className="mt-1 flex gap-2 text-xs">
                      <input className={inputClass} type="number" placeholder="Nhỏ nhất" value={f.min ?? ''} disabled={!isOwner} onChange={(e) => update(i, { min: e.target.value })} />
                      <input className={inputClass} type="number" placeholder="Lớn nhất" value={f.max ?? ''} disabled={!isOwner} onChange={(e) => update(i, { max: e.target.value })} />
                    </div>
                  )}
                </Td>
                <Td>
                  {f.isNew ? (
                    <select className={inputClass} value={f.type} onChange={(e) => update(i, { type: e.target.value })}>
                      {Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                    </select>
                  ) : TYPES[f.type]}
                </Td>
                {['required', 'clinical', 'hidden'].map((flag) => (
                  <Td key={flag} className="text-center">
                    <input type="checkbox" checked={Boolean(f[flag])} disabled={!isOwner}
                           onChange={(e) => update(i, { [flag]: e.target.checked, ...(flag === 'hidden' && e.target.checked ? { required: false } : {}) })} />
                  </Td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {isOwner && draft && (
        <div className="flex items-center gap-2 border-t border-slate-100 px-4 py-3">
          <Button onClick={add}>Thêm trường</Button>
          <Button variant="ghost" onClick={() => setResetting(true)}>Về mặc định</Button>
          <span className="ml-auto text-xs text-emerald-700">{saved && 'Đã lưu'}</span>
          <Button variant="primary" disabled={busy || draft.some((f) => !f.label.trim())} onClick={save}>Lưu trường {BUSINESS_MODELS[model]}</Button>
        </div>
      )}
      {resetting && (
        <ConfirmDialog title={`Về trường mặc định · ${BUSINESS_MODELS[model]}`} confirmLabel="Về mặc định" busy={busy}
                       onCancel={() => setResetting(false)}
                       onConfirm={() => run(async () => { await api(`/business-models/${model}/fields/reset`, { method: 'POST' }); setResetting(false); await reload() })}>
          Bỏ mọi tên, thứ tự, trường riêng đã đặt cho mô hình này. Giá trị đã ghi trong hồ sơ vẫn giữ, nhưng trường riêng sẽ không hiện nữa.
        </ConfirmDialog>
      )}
    </Card>
  )
}
