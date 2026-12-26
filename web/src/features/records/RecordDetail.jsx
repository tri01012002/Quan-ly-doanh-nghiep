import { useCallback, useEffect, useRef, useState } from 'react'

import { api, ApiError, errorText, getToken } from '../../lib/api.js'
import { ROLES } from '../../lib/labels.js'
import { addDays, fmtDateTime, todayIn } from '../../lib/time.js'
import { Badge, Button, ConfirmDialog, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { ENTRY_KIND, FILE_CATEGORY, FOLLOW_UP_STATUS, MODEL_BADGE, RECORD_STATUS, dmy } from './common.js'

function Card({ title, children, actions }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white">
      <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-4 py-2.5">
        <h2 className="text-sm font-semibold text-slate-800">{title}</h2>
        {actions}
      </div>
      <div className="space-y-3 p-4">{children}</div>
    </section>
  )
}

const show = (v) => (v === true ? 'Có' : v === false ? 'Không' : v === null || v === undefined || v === '' ? '(trống)' : String(v))
const kb = (n) => (n > 1024 * 1024 ? `${(n / 1024 / 1024).toFixed(1)} MB` : `${Math.ceil(n / 1024)} KB`)

export default function RecordDetail({ me, recordId, schema, employees, tz, onChanged }) {
  const [record, setRecord] = useState(null)
  const [form, setForm] = useState({})
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [entry, setEntry] = useState({ kind: 'visit', body: '' })
  const [transfer, setTransfer] = useState(null)
  const [closing, setClosing] = useState(false)
  const [removing, setRemoving] = useState(null)
  const [followUp, setFollowUp] = useState({ due_on: addDays(todayIn(tz), 30), note: '', remind: true })
  const [moving, setMoving] = useState(null)
  const fileInput = useRef(null)
  const [upload, setUpload] = useState({ category: 'photo_before', note: '' })

  const load = useCallback(async () => {
    try {
      const r = await api(`/records/${recordId}`)
      setRecord(r)
      setForm(r.fields)
      setError(null)
    } catch (err) {
      setError(err.status === 404 ? 'Không tìm thấy hồ sơ, hoặc hồ sơ thuộc chi nhánh khác.' : errorText(err))
    }
  }, [recordId])
  useEffect(() => { load() }, [load])

  const act = async (fn) => {
    setBusy(true)
    try {
      const out = await fn()
      if (out && out.entries) { setRecord(out); setForm(out.fields) } else await load()
      setError(null)
      onChanged()
      return true
    } catch (err) {
      setError(errorText(err))
      return false
    } finally {
      setBusy(false)
    }
  }
  const patch = (body) => act(() => api(`/records/${recordId}`, { method: 'PATCH', body }))

  if (error && !record) return <div className="p-4"><ErrorBanner error={error} /></div>
  if (!record) return null
  const model = { ...schema[record.model], fields: schema[record.model].fields.filter((f) => !f.hidden || (record.fields[f.key] ?? null) !== null) }
  const closed = record.status === 'closed'
  const changed = Object.fromEntries(model.fields.filter((f) => (form[f.key] ?? null) !== (record.fields[f.key] ?? null))
    .map((f) => [f.key, form[f.key] === '' ? null : form[f.key]]))
  const changedClinical = model.fields.some((f) => f.clinical && f.key in changed)
  const staff = employees.filter((e) => ['doctor', 'technician'].includes(e.department))

  const sendFile = async (file) => {
    const url = new URL(`/api/v1/records/${recordId}/files`, window.location.origin)
    url.searchParams.set('filename', file.name)
    url.searchParams.set('category', upload.category)
    if (upload.note.trim()) url.searchParams.set('note', upload.note.trim())
    await act(async () => {
      const res = await fetch(url, { method: 'POST', headers: { Authorization: `Bearer ${getToken()}`, 'Content-Type': file.type || 'application/octet-stream' }, body: file })
      if (!res.ok) {
        const data = await res.json().catch(() => null)
        throw new ApiError(res.status, data?.error?.code || `http_${res.status}`, data?.error?.message || 'upload failed', data?.error?.details)
      }
    })
    setUpload((u) => ({ ...u, note: '' }))
    if (fileInput.current) fileInput.current.value = ''
  }
  const openFile = async (f) => {
    // Files have no public URL: fetched with the signed-in token, shown from memory.
    const res = await fetch(`/api/v1/records/files/${f.id}`, { headers: { Authorization: `Bearer ${getToken()}` } })
    if (!res.ok) { setError(res.status === 403 ? 'Vai trò của bạn không được xem tệp hồ sơ' : 'Không mở được tệp'); return }
    const link = URL.createObjectURL(await res.blob())
    window.open(link, '_blank', 'noopener')
    setTimeout(() => URL.revokeObjectURL(link), 60_000)
  }

  const entryKind = record.can.visit && (entry.kind === 'visit' || !record.can.note) ? 'visit' : 'note'
  return (
    <div className="mx-auto max-w-4xl space-y-4 p-4">
      <div className="flex flex-wrap items-start gap-3">
        <div className="mr-auto">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-semibold text-slate-900">{record.title}</h1>
            <Badge className={MODEL_BADGE[record.model]}>{record.model_label}</Badge>
            <Badge className={RECORD_STATUS[record.status].badge}>{RECORD_STATUS[record.status].label}</Badge>
          </div>
          <div className="text-sm text-slate-500">
            {record.code} · <a className="text-indigo-700 hover:underline" href={`#/customers/${record.customer.id}`}>{record.customer.full_name}</a> · {record.customer.phone}
            {record.branch_name && ` · ${record.branch_name}`}
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {record.can.close && !closed && <Button onClick={() => setClosing(true)}>Đóng hồ sơ</Button>}
          {record.can.reopen && closed && <Button onClick={() => patch({ status: 'in_treatment' })}>Mở lại</Button>}
        </div>
      </div>
      <ErrorBanner error={error} onClose={() => setError(null)} />

      <Card title="Người phụ trách"
            actions={record.can.assign && !closed && <Button className="!py-1 text-xs" onClick={() => setTransfer({ owner_employee_id: record.owner_employee_id || '', transfer_note: '' })}>Chuyển giao</Button>}>
        <p className="text-sm">{record.owner_name || 'Chưa có người phụ trách chuyên môn'}</p>
      </Card>

      <Card title={`Thông tin ${model.label.toLowerCase()}`}
            actions={record.can.edit && !closed && Object.keys(changed).length > 0 && (
              <Button variant="primary" className="!py-1 text-xs" disabled={busy || (changedClinical && !record.can.clinical)}
                      onClick={() => patch({ fields: changed })}>Lưu ({Object.keys(changed).length})</Button>
            )}>
        {!record.can.clinical && (
          <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
            Các trường đánh dấu <b>Chuyên môn</b> (chẩn đoán, chỉ định, chống chỉ định, phác đồ…) chỉ người có thẩm quyền ghi
            (mặc định: bác sĩ). Mỗi lần ghi lưu tên và vai trò người ký.
          </p>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          {model.fields.map((f) => {
            const disabled = closed || !record.can.edit || (f.clinical && !record.can.clinical)
            const value = form[f.key]
            const label = (
              <span className="flex items-center gap-1.5">
                {f.label}{f.required && <span className="text-rose-600" title="Bắt buộc trước khi đóng hồ sơ">*</span>}
                {f.clinical && <Badge className="bg-rose-50 text-rose-700">Chuyên môn</Badge>}
                {f.hidden && <Badge>Đã ẩn</Badge>}
              </span>
            )
            if (f.type === 'bool') {
              return (
                <label key={f.key} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={value === true} disabled={disabled}
                         onChange={(e) => setForm((s) => ({ ...s, [f.key]: e.target.checked }))} />{label}
                </label>
              )
            }
            return (
              <div key={f.key} className={f.type === 'text' ? 'sm:col-span-2' : ''}>
                <Field label={label}>
                  {f.type === 'text' ? (
                    <textarea className={inputClass} rows={2} value={value ?? ''} disabled={disabled}
                              onChange={(e) => setForm((s) => ({ ...s, [f.key]: e.target.value }))} />
                  ) : f.type === 'select' ? (
                    <select className={inputClass} value={value ?? ''} disabled={disabled}
                            onChange={(e) => setForm((s) => ({ ...s, [f.key]: e.target.value || null }))}>
                      <option value="">Chưa chọn</option>
                      {f.options.map((o) => <option key={o} value={o}>{o}</option>)}
                    </select>
                  ) : f.type === 'number' ? (
                    <input type="number" min={f.min ?? undefined} max={f.max ?? undefined} className={inputClass} value={value ?? ''} disabled={disabled}
                           onChange={(e) => setForm((s) => ({ ...s, [f.key]: e.target.value === '' ? null : Number(e.target.value) }))} />
                  ) : (
                    <input className={inputClass} value={value ?? ''} disabled={disabled} maxLength={200}
                           onChange={(e) => setForm((s) => ({ ...s, [f.key]: e.target.value }))} />
                  )}
                </Field>
              </div>
            )
          })}
        </div>
      </Card>

      <Card title="Tái khám">
        {record.follow_ups.length === 0 && <p className="text-sm text-slate-500">Chưa hẹn tái khám.</p>}
        <ul className="divide-y divide-slate-100 text-sm">
          {record.follow_ups.map((f) => {
            const open = ['scheduled', 'paused', 'reminded'].includes(f.status)
            const up = (body) => act(() => api(`/records/follow-ups/${f.id}`, { method: 'PATCH', body }))
            return (
              <li key={f.id} className="flex flex-wrap items-center gap-2 py-2">
                <span className="font-medium">{dmy(f.due_on)}</span>
                <Badge className={FOLLOW_UP_STATUS[f.status].badge}>{FOLLOW_UP_STATUS[f.status].label}</Badge>
                <span className="mr-auto text-slate-600">{f.note}{!f.remind && open && ' · không nhắc'}</span>
                {record.can.follow_up_edit && open && (
                  <>
                    <Button className="!px-2 !py-0.5 text-xs" onClick={() => up({ status: 'done' })}>Khách đã đến</Button>
                    <Button className="!px-2 !py-0.5 text-xs" onClick={() => setMoving({ id: f.id, due_on: f.due_on })}>Đổi ngày</Button>
                    {f.status === 'paused'
                      ? <Button className="!px-2 !py-0.5 text-xs" onClick={() => up({ status: 'scheduled' })}>Tiếp tục nhắc</Button>
                      : <Button className="!px-2 !py-0.5 text-xs" onClick={() => up({ status: 'paused' })}>Tạm dừng nhắc</Button>}
                    <Button variant="danger" className="!px-2 !py-0.5 text-xs" onClick={() => up({ status: 'cancelled' })}>Hủy</Button>
                  </>
                )}
              </li>
            )
          })}
        </ul>
        {record.can.follow_up_add && !closed && (
          <div className="flex flex-wrap items-end gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
            <label>Ngày tái khám<input type="date" className={`${inputClass} mt-1`} min={todayIn(tz)} value={followUp.due_on}
                                         onChange={(e) => setFollowUp((s) => ({ ...s, due_on: e.target.value }))} /></label>
            <label className="min-w-48 flex-1">Ghi chú<input className={`${inputClass} mt-1`} value={followUp.note} maxLength={500}
                                                              placeholder="VD: kiểm tra vết trám, chụp lại phim"
                                                              onChange={(e) => setFollowUp((s) => ({ ...s, note: e.target.value }))} /></label>
            <label className="flex items-center gap-1.5 pb-2"><input type="checkbox" checked={followUp.remind}
                   onChange={(e) => setFollowUp((s) => ({ ...s, remind: e.target.checked }))} />Nhắc qua Zalo trước 1 ngày</label>
            <Button variant="primary" disabled={busy || !followUp.due_on} onClick={async () => {
              if (await act(() => api(`/records/${recordId}/follow-ups`, { method: 'POST', body: { ...followUp, note: followUp.note.trim() || null } }))) {
                setFollowUp((s) => ({ ...s, note: '' }))
              }
            }}>Hẹn tái khám</Button>
          </div>
        )}
      </Card>

      {record.can_files && (
        <Card title="Tệp đính kèm">
          {record.files.length === 0 && <p className="text-sm text-slate-500">Chưa có tệp nào.</p>}
          <ul className="divide-y divide-slate-100 text-sm">
            {record.files.map((f) => (
              <li key={f.id} className="flex flex-wrap items-center gap-2 py-2">
                <button type="button" className="font-medium text-indigo-700 hover:underline" onClick={() => openFile(f)}>{f.filename}</button>
                <Badge>{FILE_CATEGORY[f.category]}</Badge>
                <span className="mr-auto text-xs text-slate-500">{kb(f.size_bytes)} · {f.uploaded_by} · {fmtDateTime(f.uploaded_at, tz)}{f.note && ` · ${f.note}`}</span>
                {record.can.files_delete && <Button variant="danger" className="!px-2 !py-0.5 text-xs" onClick={() => setRemoving({ ...f, reason: '' })}>Gỡ</Button>}
              </li>
            ))}
          </ul>
          {record.can.files_add && !closed && (
            <div className="flex flex-wrap items-end gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <label>Loại<select className={`${inputClass} mt-1`} value={upload.category} onChange={(e) => setUpload((u) => ({ ...u, category: e.target.value }))}>
                {Object.entries(FILE_CATEGORY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select></label>
              <label className="min-w-40 flex-1">Ghi chú<input className={`${inputClass} mt-1`} value={upload.note} maxLength={500}
                                                              onChange={(e) => setUpload((u) => ({ ...u, note: e.target.value }))} /></label>
              <input ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" className="text-sm"
                     disabled={busy} onChange={(e) => e.target.files[0] && sendFile(e.target.files[0])} />
              <p className="w-full text-xs text-slate-500">Ảnh JPEG/PNG/WebP hoặc PDF. Tệp không có đường dẫn công khai: chỉ người có quyền mở được, qua tài khoản đăng nhập.</p>
            </div>
          )}
        </Card>
      )}

      <Card title="Lịch sử hồ sơ">
        {(record.can.note || record.can.visit) && !closed && (
          <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
            <div className="flex gap-2">
              <select className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={entryKind}
                      onChange={(e) => setEntry((s) => ({ ...s, kind: e.target.value }))}>
                {record.can.visit && <option value="visit">Buổi làm / lần khám</option>}
                {record.can.note && <option value="note">Ghi chú</option>}
              </select>
            </div>
            <textarea className={inputClass} rows={2} value={entry.body} placeholder="Đã làm gì, phản ứng của khách, dặn dò…"
                      onChange={(e) => setEntry((s) => ({ ...s, body: e.target.value }))} />
            <div className="flex justify-end">
              <Button variant="primary" disabled={busy || entry.body.trim().length < 2} onClick={async () => {
                if (await act(() => api(`/records/${recordId}/entries`, { method: 'POST', body: { kind: entryKind, body: entry.body.trim() } }))) {
                  setEntry((s) => ({ ...s, body: '' }))
                }
              }}>Lưu vào lịch sử</Button>
            </div>
          </div>
        )}
        <ol className="space-y-3">
          {record.entries.map((e) => (
            <li key={e.id} className="flex gap-3 text-sm">
              <Badge className={e.kind === 'clinical' ? 'bg-rose-50 text-rose-700' : 'bg-slate-100 text-slate-700'}>{ENTRY_KIND[e.kind] || e.kind}</Badge>
              <div className="min-w-0 flex-1">
                {e.body && <div className="whitespace-pre-wrap text-slate-800">{e.body}</div>}
                {e.changes && (
                  <ul className="text-slate-700">
                    {e.changes.map((c) => <li key={c.field}><span className="text-slate-500">{c.label}:</span> {show(c.before)} → <b>{show(c.after)}</b></li>)}
                  </ul>
                )}
                <div className="text-xs text-slate-500">
                  {e.actor_name || 'Hệ thống'}{e.actor_role && ` (${ROLES[e.actor_role] || e.actor_role})`} · {fmtDateTime(e.created_at, tz)}
                  {e.kind === 'clinical' && ' · đã ký'}
                </div>
              </div>
            </li>
          ))}
        </ol>
      </Card>

      {transfer && (
        <Modal title="Chuyển giao hồ sơ" onClose={() => setTransfer(null)}
               footer={<><Button variant="ghost" onClick={() => setTransfer(null)}>Thôi</Button>
                 <Button variant="primary" disabled={busy} onClick={async () => {
                   if (await patch({ owner_employee_id: transfer.owner_employee_id || null, transfer_note: transfer.transfer_note.trim() || null })) setTransfer(null)
                 }}>Chuyển</Button></>}>
          <Field label="Người phụ trách mới">
            <select className={inputClass} value={transfer.owner_employee_id} onChange={(e) => setTransfer((t) => ({ ...t, owner_employee_id: e.target.value }))}>
              <option value="">Chưa có</option>
              {staff.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}
            </select>
          </Field>
          <Field label="Bàn giao (ghi vào lịch sử)">
            <input className={inputClass} value={transfer.transfer_note} maxLength={500} placeholder="VD: KTV Hoa nghỉ phép, khách đang làm buổi 4/10"
                   onChange={(e) => setTransfer((t) => ({ ...t, transfer_note: e.target.value }))} />
          </Field>
        </Modal>
      )}
      {closing && (
        <ConfirmDialog title="Đóng hồ sơ" confirmLabel="Đóng hồ sơ" busy={busy}
                       onConfirm={async () => { if (await patch({ status: 'closed' })) setClosing(false) }} onCancel={() => setClosing(false)}>
          Kết thúc liệu trình / điều trị. Hồ sơ đã đóng không ghi thêm được, chỉ người có thẩm quyền chuyên môn mở lại.
        </ConfirmDialog>
      )}
      {removing && (
        <Modal title={`Gỡ tệp ${removing.filename}`} onClose={() => setRemoving(null)}
               footer={<><Button variant="ghost" onClick={() => setRemoving(null)}>Thôi</Button>
                 <Button variant="danger" disabled={busy || removing.reason.trim().length < 3} onClick={async () => {
                   if (await act(() => api(`/records/files/${removing.id}`, { method: 'DELETE', body: { reason: removing.reason.trim() } }))) setRemoving(null)
                 }}>Gỡ tệp</Button></>}>
          <p className="text-sm text-slate-600">Tệp không còn mở được nữa; lịch sử hồ sơ vẫn ghi đã có tệp này và lý do gỡ.</p>
          <Field label="Lý do"><input className={inputClass} value={removing.reason} maxLength={500}
                                       onChange={(e) => setRemoving((r) => ({ ...r, reason: e.target.value }))} /></Field>
        </Modal>
      )}
      {moving && (
        <Modal title="Đổi ngày tái khám" onClose={() => setMoving(null)}
               footer={<><Button variant="ghost" onClick={() => setMoving(null)}>Thôi</Button>
                 <Button variant="primary" disabled={busy || !moving.due_on} onClick={async () => {
                   if (await act(() => api(`/records/follow-ups/${moving.id}`, { method: 'PATCH', body: { due_on: moving.due_on } }))) setMoving(null)
                 }}>Lưu</Button></>}>
          <Field label="Ngày mới" hint="Khách được nhắc lại trước ngày mới 1 ngày.">
            <input type="date" className={inputClass} min={todayIn(tz)} value={moving.due_on} onChange={(e) => setMoving((m) => ({ ...m, due_on: e.target.value }))} />
          </Field>
        </Modal>
      )}
    </div>
  )
}
