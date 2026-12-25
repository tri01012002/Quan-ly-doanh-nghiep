import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Td, Th, useAction, useLoad } from './common.jsx'

const TIMEZONES = [
  ['Asia/Ho_Chi_Minh', 'Việt Nam (GMT+7)'],
  ['Asia/Bangkok', 'Thái Lan, Campuchia, Lào (GMT+7)'],
  ['Asia/Singapore', 'Singapore, Malaysia (GMT+8)'],
  ['Asia/Tokyo', 'Nhật Bản (GMT+9)'],
  ['Asia/Seoul', 'Hàn Quốc (GMT+9)'],
  ['Australia/Sydney', 'Úc – Sydney'],
  ['America/Los_Angeles', 'Mỹ – Bờ Tây'],
]
const tzLabel = (tz) => TIMEZONES.find(([k]) => k === tz)?.[1] || tz

function SpaNameCard({ isOwner }) {
  const [org, error, reload] = useLoad(() => api('/organization'), [])
  const [name, setName] = useState('')
  const [saved, setSaved] = useState(false)
  const { busy, error: actionError, setError, run } = useAction()
  useEffect(() => { if (org) setName(org.name) }, [org])

  const save = () => run(async () => {
    await api('/organization', { method: 'PATCH', body: { name: name.trim() } })
    await reload()
    setSaved(true)
    setTimeout(() => setSaved(false), 2500)
  })

  return (
    <Card className="mb-6 p-4">
      <ErrorBanner error={error || actionError} onClose={actionError ? () => setError(null) : undefined} />
      <div className="flex items-end gap-3">
        <div className="max-w-md flex-1">
          <Field label="Tên spa" hint={`AI tự giới thiệu: “Dạ em là trợ lý ảo của ${name.trim() || '…'} ạ.” Tên này cũng hiện trên khung chat website.`}>
            <input className={inputClass} value={name} disabled={!isOwner || !org} maxLength={200}
                   onChange={(e) => setName(e.target.value)} />
          </Field>
        </div>
        {isOwner && (
          <Button variant="primary" disabled={busy || !org || !name.trim() || name.trim() === org.name} onClick={save}>
            Lưu
          </Button>
        )}
        {saved && <span className="pb-2 text-sm text-emerald-700">Đã lưu</span>}
      </div>
    </Card>
  )
}

const WEEK = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ Nhật']

/** Opening hours by weekday; not set at all means only the staff's shifts limit bookings. */
function HoursEditor({ value, onChange }) {
  if (!value) {
    return <Button onClick={() => onChange(Object.fromEntries(WEEK.map((_, d) => [d, ['08:00', '20:00']])))}>Đặt giờ mở cửa</Button>
  }
  const set = (d, v) => onChange({ ...value, [d]: v })
  return (
    <div className="space-y-1.5 text-sm">
      {WEEK.map((name, d) => {
        const h = value[d]
        return (
          <div key={name} className="flex items-center gap-2">
            <label className="flex w-28 items-center gap-2"><input type="checkbox" checked={Boolean(h)} onChange={(e) => set(d, e.target.checked ? ['08:00', '20:00'] : null)} />{name}</label>
            {h ? <>
              <input type="time" className="rounded-lg border border-slate-300 px-2 py-1" value={h[0]} onChange={(e) => set(d, [e.target.value, h[1]])} aria-label={`${name}, giờ mở`} />
              <span>đến</span>
              <input type="time" className="rounded-lg border border-slate-300 px-2 py-1" value={h[1]} onChange={(e) => set(d, [h[0], e.target.value])} aria-label={`${name}, giờ đóng`} />
            </> : <span className="text-slate-500">Nghỉ</span>}
          </div>
        )
      })}
      <button type="button" className="text-xs text-slate-500 underline" onClick={() => onChange(null)}>Bỏ giờ mở cửa</button>
    </div>
  )
}

/** Deleting takes the branch out of every list; its history stays and the owner can bring it back. */
function DeleteBranchDialog({ branch, onClose, onDone }) {
  const [name, setName] = useState('')
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  return (
    <Modal title={`Xóa cơ sở ${branch.name}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="danger" disabled={busy || name.trim().toLowerCase() !== branch.name.toLowerCase()}
                     onClick={() => run(async () => { await api(`/branches/${branch.id}/delete`, { method: 'POST', body: { confirm_name: name, reason: reason || null } }); onDone() })}>Xóa cơ sở</Button></>}>
      <p className="text-sm text-slate-700">Cơ sở biến mất khỏi mọi danh sách. Lịch hẹn, phiếu thu, hóa đơn cũ vẫn giữ theo quy định lưu trữ, và bạn phục hồi được ở mục “Cơ sở đã xóa”.
        Trước khi xóa cần chuyển hết nhân viên, tài khoản và lịch hẹn sắp tới sang cơ sở khác.</p>
      <Field label={`Gõ “${branch.name}” để xác nhận`}><input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} /></Field>
      <Field label="Lý do"><input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

function DeletedBranches({ onRestored }) {
  const [rows, error, reload] = useLoad(() => api('/branches/deleted'), [])
  const { busy, error: actError, run } = useAction()
  if (!rows?.length) return <ErrorBanner error={error} />
  return (
    <Card className="mt-4 p-4 text-sm">
      <h2 className="mb-2 font-semibold text-slate-900">Cơ sở đã xóa</h2>
      {rows.map((b) => (
        <div key={b.id} className="flex items-center justify-between gap-3 py-1">
          <span>{b.name}{b.delete_reason && <span className="text-slate-500"> · {b.delete_reason}</span>}</span>
          <Button disabled={busy} onClick={() => run(async () => { await api(`/branches/${b.id}/restore`, { method: 'POST' }); await reload(); onRestored() })}>Phục hồi</Button>
        </div>
      ))}
      <ErrorBanner error={actError} />
    </Card>
  )
}

function BranchDialog({ branch, isOwner, onClose, onSaved }) {
  const creating = !branch
  const [form, setForm] = useState({
    name: branch?.name || '', address: branch?.address || '', phone: branch?.phone || '',
    google_review_url: branch?.google_review_url || '',
    timezone: branch?.timezone || 'Asia/Ho_Chi_Minh', brand: branch?.brand || '', opening_hours: branch?.opening_hours || null,
  })
  const { busy, error, setError, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  const save = () => run(async () => {
    const body = { name: form.name.trim(), address: form.address.trim() || null, phone: form.phone.trim() || null,
      brand: form.brand.trim() || null, opening_hours: form.opening_hours }
    if (isOwner && (creating || form.timezone !== branch.timezone)) body.timezone = form.timezone
    if (!creating) body.google_review_url = form.google_review_url.trim() || null
    const saved = creating
      ? await api('/branches', { method: 'POST', body })
      : await api(`/branches/${branch.id}`, { method: 'PATCH', body })
    onSaved(saved)
  })

  return (
    <Modal
      title={creating ? 'Thêm chi nhánh' : `Sửa chi nhánh · ${branch.name}`}
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Thôi</Button>
        <Button variant="primary" disabled={busy || !form.name.trim()} onClick={save}>{creating ? 'Thêm' : 'Lưu'}</Button>
      </>}
    >
      <Field label="Tên chi nhánh">
        <input className={inputClass} value={form.name} onChange={set('name')} maxLength={200} placeholder="VD: Quận 1" />
      </Field>
      <Field label="Thương hiệu" hint="Khi công ty có nhiều thương hiệu. Để trống nếu chỉ có một.">
        <input className={inputClass} value={form.brand} onChange={set('brand')} maxLength={200} />
      </Field>
      <Field label="Địa chỉ" hint="AI dùng để chỉ đường cho khách đặt lịch tại chi nhánh này.">
        <input className={inputClass} value={form.address} onChange={set('address')} maxLength={500}
               placeholder="VD: 12 Lê Lợi, P. Bến Nghé, Quận 1, TP.HCM" />
      </Field>
      <Field label="Hotline" hint="Số cố định, di động hoặc 1900 đều được. AI đưa số này khi khách muốn gọi.">
        <input className={inputClass} value={form.phone} onChange={set('phone')} maxLength={32} placeholder="VD: 028 3822 1234" />
      </Field>
      {!creating && (
        <Field label="Link đánh giá Google" hint="Mời mọi khách đã chấm điểm sau lượt ghé (dù chấm cao hay thấp: Google cấm chỉ mời khách hài lòng). Lấy ở Google Business Profile → Xin đánh giá.">
          <input className={inputClass} value={form.google_review_url} onChange={set('google_review_url')} maxLength={500}
                 placeholder="https://g.page/r/.../review" />
        </Field>
      )}
      <Field
        label="Múi giờ"
        hint={creating ? 'Giờ của ca làm và lịch hẹn tính theo múi giờ này.'
          : 'Chỉ đổi được khi chi nhánh chưa có ca làm hay lịch hẹn nào.'}
      >
        <select className={inputClass} value={form.timezone} onChange={set('timezone')} disabled={!isOwner}>
          {!TIMEZONES.some(([k]) => k === form.timezone) && <option value={form.timezone}>{form.timezone}</option>}
          {TIMEZONES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </Field>
      <div>
        <div className="mb-1 text-sm font-medium text-slate-700">Giờ mở cửa</div>
        <HoursEditor value={form.opening_hours} onChange={(v) => setForm((f) => ({ ...f, opening_hours: v }))} />
        <p className="mt-1 text-xs text-slate-500">Lịch hẹn ngoài giờ này bị chặn. Trợ lý chat và trang web dùng giờ này để trả lời khách.</p>
      </div>
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </Modal>
  )
}

export default function BranchesSection({ me, onBranchesChanged }) {
  const isOwner = me.role === 'owner'
  const [branches, error, reload] = useLoad(() => api('/branches', { params: { include_inactive: true } }), [])
  const [editing, setEditing] = useState(null) // branch, or 'new'
  const [deleting, setDeleting] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()

  const changed = async () => {
    await reload()
    onBranchesChanged?.()
  }
  const setActive = (branch, active) => run(async () => {
    if (!active && !window.confirm(`Tắt chi nhánh “${branch.name}”? Sẽ không đặt được lịch mới ở đây; dữ liệu cũ vẫn giữ.`)) return
    await api(`/branches/${branch.id}`, { method: 'PATCH', body: { is_active: active } })
    await changed()
  })

  return (
    <>
      <SectionHeader
        title="Spa & chi nhánh"
        description="Tên spa, địa chỉ và hotline từng chi nhánh. AI dùng các thông tin này khi trả lời khách, nên hãy giữ cho đúng."
      >
        {isOwner && <Button variant="primary" onClick={() => setEditing('new')}>+ Thêm chi nhánh</Button>}
      </SectionHeader>
      <SpaNameCard isOwner={isOwner} />
      <ErrorBanner error={error || actionError} onClose={actionError ? () => setError(null) : undefined} />
      {!branches && <div className="text-sm text-slate-500">Đang tải…</div>}
      {branches && (
        <Card className="overflow-hidden">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr><Th>Chi nhánh</Th><Th>Địa chỉ & hotline</Th><Th>Trạng thái</Th><Th className="text-right">Thao tác</Th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {branches.map((b) => (
                <tr key={b.id} className={b.is_active ? '' : 'text-slate-400'}>
                  <Td>
                    <div className="font-medium">{b.brand && `${b.brand} · `}{b.name}</div>
                    <div className="text-xs text-slate-500">{tzLabel(b.timezone)}</div>
                  </Td>
                  <Td>
                    <div>{b.address || <span className="text-amber-700">Chưa có địa chỉ</span>}</div>
                    <div className="text-xs text-slate-500">{b.phone ? `Hotline ${b.phone}` : 'Chưa có hotline'}</div>
                  </Td>
                  <Td className="whitespace-nowrap"><StatusBadge active={b.is_active} on="Đang hoạt động" off="Đã tắt" /></Td>
                  <Td className="whitespace-nowrap text-right">
                    <div className="flex justify-end gap-2">
                      {isOwner && b.is_active && <Button onClick={() => setEditing(b)}>Sửa</Button>}
                      {isOwner && (b.is_active
                        ? <Button variant="ghost" disabled={busy} onClick={() => setActive(b, false)}>Tắt</Button>
                        : <Button disabled={busy} onClick={() => setActive(b, true)}>Bật lại</Button>)}
                      {isOwner && branches.length > 1 && <Button variant="danger" onClick={() => setDeleting(b)}>Xóa</Button>}
                    </div>
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      <p className="mt-3 text-xs text-slate-500">
        Tắt chi nhánh khi tạm đóng cửa hoặc chuyển đi. Cần hủy hoặc chuyển hết lịch hẹn sắp tới và tắt các kênh chat gắn với chi nhánh trước.
        Lịch sử lịch hẹn, chấm công và báo cáo vẫn được giữ.
      </p>
      {isOwner && <DeletedBranches key={branches?.length} onRestored={changed} />}
      {deleting && <DeleteBranchDialog branch={deleting} onClose={() => setDeleting(null)} onDone={async () => { setDeleting(null); await changed() }} />}
      {editing && (
        <BranchDialog
          branch={editing === 'new' ? null : editing}
          isOwner={isOwner}
          onClose={() => setEditing(null)}
          onSaved={async () => { setEditing(null); await changed() }}
        />
      )}
    </>
  )
}
