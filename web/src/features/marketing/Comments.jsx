import { canAny } from '../../lib/labels.js'
import { useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, Empty, ErrorBanner, Field, inputClass, Modal, usePolling } from '../../components/ui.jsx'
import { customerHref } from '../dashboard/common.jsx'
import { Card, useAction, useLoad } from '../settings/common.jsx'

const STATUS = { new: ['Chưa trả lời', 'bg-amber-50 text-amber-800'], replied: ['Đã trả lời', 'bg-emerald-50 text-emerald-700'], ignored: ['Không cần trả lời', 'bg-slate-100 text-slate-700'] }

/** Comments under the fanpage's posts: who answers them, and what was done (contract 6.3). */
export default function Comments({ me, tz }) {
  const [state, setState] = useState('new')
  const [data, error, reload] = usePolling(() => api('/marketing/comments', { params: { state } }), 30000, [state])
  const [people] = useLoad(() => (canAny(me, 'comments.view', 'customers.assign') ? api('/crm/assignees') : Promise.resolve([])), [])
  const [closing, setClosing] = useState(null)
  const [linking, setLinking] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  const patch = (id, body) => run(async () => { await api(`/marketing/comments/${id}`, { method: 'PATCH', body }); setClosing(null); setLinking(null); await reload() })
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {[['new', 'Chưa trả lời'], ['replied', 'Đã trả lời'], ['ignored', 'Không cần trả lời'], ['', 'Tất cả']].map(([key, label]) => (
          <Button key={key} variant={state === key ? 'primary' : 'secondary'} aria-pressed={state === key} onClick={() => setState(key)}>{label}{key && data ? ` ${data.counts[key]}` : ''}</Button>
        ))}
      </div>
      <p className="text-sm text-slate-600">Bình luận tự về khi fanpage đã nối ở Cấu hình, mục Kênh chat. Trả lời ngay trên Facebook; hệ thống tự đánh dấu khi trang trả lời.</p>
      <ErrorBanner error={(error && errorText(error)) || (!closing && !linking && actionError)} onClose={actionError ? () => setError(null) : undefined} />
      {data && !data.comments.length && <Card className="p-8"><Empty>Không có bình luận nào.</Empty></Card>}
      <ul className="space-y-2">
        {data?.comments.map((c) => (
          <li key={c.id}>
            <Card className="p-4">
              <div className="flex flex-wrap items-start gap-3">
                <div className="min-w-0 flex-1 basis-72">
                  <div className="flex flex-wrap items-center gap-2 text-sm"><span className="font-medium text-slate-900">{c.author_name || 'Khách'}</span><Badge className={STATUS[c.status][1]}>{STATUS[c.status][0]}</Badge>
                    <span className="text-slate-500">{c.page} · {fmtDateTime(c.created_at, tz)}</span></div>
                  <p className="mt-1 whitespace-pre-wrap break-words text-sm text-slate-800">{c.text}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    {c.assigned_name && `Giao cho ${c.assigned_name}`}{c.customer_name && <>{c.assigned_name && ' · '}Khách: <a className="text-indigo-700 hover:underline" href={customerHref(me, c.customer_id)}>{c.customer_name}</a></>}
                    {c.note && ` · ${c.note}`}{c.handled_by && ` · ${c.handled_by} xử lý`}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {c.url && <a className="text-sm text-indigo-700 hover:underline" href={c.url} target="_blank" rel="noreferrer">Mở trên Facebook</a>}
                  {c.status === 'new' ? <>
                    <select className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm" value={c.assigned_user_id || ''} disabled={busy} aria-label="Giao cho" onChange={(e) => e.target.value && patch(c.id, { assigned_user_id: e.target.value })}>
                      <option value="">Giao cho…</option>{people?.map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}</option>)}
                    </select>
                    {!c.customer_id && <Button onClick={() => setLinking(c)}>Gắn khách</Button>}
                    <Button variant="primary" disabled={busy} onClick={() => patch(c.id, { status: 'replied' })}>Đã trả lời</Button>
                    <Button variant="ghost" onClick={() => setClosing({ id: c.id, note: '' })}>Bỏ qua</Button>
                  </> : <Button variant="ghost" disabled={busy} onClick={() => patch(c.id, { status: 'new' })}>Mở lại</Button>}
                </div>
              </div>
            </Card>
          </li>
        ))}
      </ul>
      {closing && (
        <Modal title="Không cần trả lời" onClose={() => setClosing(null)}
               footer={<><Button variant="ghost" onClick={() => setClosing(null)}>Thôi</Button><Button variant="primary" disabled={busy || !closing.note.trim()} onClick={() => patch(closing.id, { status: 'ignored', note: closing.note.trim() })}>Lưu</Button></>}>
          <Field label="Lý do"><input className={inputClass} maxLength={500} value={closing.note} onChange={(e) => setClosing({ ...closing, note: e.target.value })} placeholder="VD: quảng cáo, không phải khách" /></Field>
          <ErrorBanner error={actionError} />
        </Modal>
      )}
      {linking && <LinkCustomer comment={linking} busy={busy} error={actionError} onClose={() => setLinking(null)} onPick={(customer) => patch(linking.id, { customer_id: customer.id })} />}
    </div>
  )
}

function LinkCustomer({ comment, busy, error, onClose, onPick }) {
  const [q, setQ] = useState('')
  const [rows, loadError] = useLoad(() => (q.trim().length >= 2 ? api('/customers', { params: { q: q.trim(), limit: 10 } }) : Promise.resolve([])), [q])
  return (
    <Modal title={`Gắn ${comment.author_name || 'người bình luận'} với hồ sơ khách`} onClose={onClose} footer={<Button variant="ghost" onClick={onClose}>Đóng</Button>}>
      <Field label="Tìm khách" hint="Chưa có hồ sơ thì tạo ở mục Khách hàng trước.">
        <input className={inputClass} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Tên hoặc số điện thoại" autoFocus /></Field>
      <ul className="divide-y divide-slate-100">
        {rows?.map((c) => (
          <li key={c.id} className="flex items-center justify-between gap-3 py-2 text-sm"><span>{c.full_name}<span className="text-slate-500"> · {c.phone}</span></span><Button disabled={busy} onClick={() => onPick(c)}>Chọn</Button></li>
        ))}
      </ul>
      <ErrorBanner error={error || loadError} />
    </Modal>
  )
}
