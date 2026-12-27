import { useCallback, useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { can, LEAD_STATUS, sourceLabel } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'

const TZ = 'Asia/Ho_Chi_Minh'
const navigate = (hash) => { window.location.hash = hash }

export const TABLE_LABELS = {
  bookings: 'lịch hẹn', payments: 'phiếu thu / chi', treatment_plans: 'kế hoạch / báo giá', care_records: 'hồ sơ dịch vụ', service_records: 'phiếu khám',
  conversations: 'hội thoại', calls: 'cuộc gọi', invoices: 'hóa đơn', refund_requests: 'đề nghị hoàn tiền',
  feedback_requests: 'đánh giá', lab_orders: 'đơn labo', record_follow_ups: 'lịch tái khám', stock_movements: 'vật tư dùng',
  customer_activities: 'ghi chú chăm sóc',
}

export function historyText(counts) {
  const parts = Object.entries(counts || {}).map(([k, n]) => `${n} ${TABLE_LABELS[k] || k}`)
  return parts.length ? parts.join(', ') : 'Chưa có giao dịch'
}

const Th = ({ children }) => <th className="px-2 py-1.5 text-left text-xs font-medium text-slate-500">{children}</th>
const Td = ({ children, className = '' }) => <td className={`px-2 py-1.5 align-top ${className}`}>{children}</td>

function Who({ c }) {
  return (
    <div>
      <div className="font-medium text-slate-900">{c.full_name}</div>
      <div className="text-xs text-slate-500">{c.code} · {c.phone}{c.branch_name ? ` · ${c.branch_name}` : ''}</div>
    </div>
  )
}

/** "Số này đã có khách": the record on file, and what to do with the new lead instead of a second record. */
export function ExistingCustomerDialog({ existing, lead, onClose, onOpen, onRecorded }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const record = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = { full_name: lead.full_name || null, source: lead.source || null, interest: lead.interest || null,
        note: lead.notes || null }
      onRecorded(await api(`/customers/${existing.customer_id}/lead`, { method: 'POST', body }), existing)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  const status = LEAD_STATUS[existing.lead_status]
  return (
    <Modal title="Khách cũ: số điện thoại đã có hồ sơ" onClose={onClose} wide footer={<>
      <Button variant="ghost" onClick={onClose}>Sửa số điện thoại</Button>
      {existing.visible && !existing.hidden && <Button onClick={() => onOpen(existing.customer_id)}>Mở hồ sơ</Button>}
      <Button variant="primary" disabled={busy} onClick={record}>
        {existing.hidden ? 'Phục hồi hồ sơ và ghi nhận lead' : 'Ghi nhận lead vào hồ sơ này'}
      </Button>
    </>}>
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200"><tr><Th>Mã KH</Th><Th>Họ tên</Th><Th>Số điện thoại</Th><Th>Trạng thái</Th></tr></thead>
        <tbody>
          <tr>
            <Td className="font-mono text-xs">{existing.code}</Td>
            <Td className="font-medium">{existing.full_name}</Td>
            <Td>{existing.phone}</Td>
            <Td>
              {existing.hidden ? <Badge className="bg-slate-200 text-slate-700">Đã xóa (ẩn)</Badge>
                : status && <Badge className={status.badge}>{status.label}</Badge>}
            </Td>
          </tr>
        </tbody>
      </table>
      <p className="text-sm text-slate-600">
        Không tạo hồ sơ thứ hai. Lead mới ({lead.full_name || 'không tên'}{lead.source ? `, nguồn ${sourceLabel(lead.source)}` : ''}
        {lead.interest ? `, quan tâm ${lead.interest}` : ''}) sẽ được ghi vào lịch sử chăm sóc của hồ sơ này; nguồn ban đầu của khách được giữ.
        {!existing.visible && ' Hồ sơ thuộc chi nhánh khác: bạn không xem được chi tiết, quản lý chi nhánh đó sẽ thấy lead mới.'}
      </p>
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </Modal>
  )
}

/** Duplicates of one customer, and asking to merge one into this record. */
export function DuplicatesCard({ me, customer, onChanged }) {
  const [rows, setRows] = useState(null)
  const [asking, setAsking] = useState(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState(null)
  const [sent, setSent] = useState(false)
  useEffect(() => {
    api(`/customers/${customer.id}/duplicates`).then(setRows).catch(() => setRows([]))
  }, [customer.id, sent])
  if (!rows?.length) return null
  const ask = async () => {
    setError(null)
    try {
      await api('/customers/merge-requests', { method: 'POST', body: { keep_id: customer.id, merge_id: asking.id, reason } })
      setAsking(null)
      setReason('')
      setSent(true)
      onChanged()
    } catch (err) {
      setError(errorText(err))
    }
  }
  return (
    <section className="rounded-xl border border-amber-200 bg-amber-50">
      <div className="border-b border-amber-100 px-4 py-2.5 text-sm font-semibold text-amber-900">Có thể trùng hồ sơ</div>
      <div className="space-y-2 p-4">
        {rows.map((d) => (
          <div key={d.id} className="flex flex-wrap items-center gap-2 text-sm">
            <a href={`#/customers/${d.id}`} className="font-medium text-indigo-700 hover:underline">{d.code} {d.full_name}</a>
            <span className="text-slate-500">{d.phone}</span>
            <span className="text-xs text-amber-800">{d.reasons.join(' · ')}</span>
            {can(me, 'customers.merge_request') && (
              <Button className="ml-auto" onClick={() => { setAsking(d); setReason(d.reasons[0]) }}>Đề nghị gộp vào hồ sơ này</Button>
            )}
          </div>
        ))}
        {sent && <p className="text-xs text-emerald-700">Đã gửi đề nghị gộp: chờ quản lý duyệt (Khách hàng → Gộp trùng).</p>}
      </div>
      {asking && (
        <Modal title="Đề nghị gộp hồ sơ" onClose={() => setAsking(null)} footer={<>
          <Button variant="ghost" onClick={() => setAsking(null)}>Thôi</Button>
          <Button variant="primary" onClick={ask} disabled={reason.trim().length < 3}>Gửi đề nghị</Button>
        </>}>
          <p className="text-sm">
            Giữ <b>{customer.code} {customer.full_name}</b>, gộp <b>{asking.code} {asking.full_name}</b> vào. Sau khi quản lý duyệt,
            mọi lịch hẹn, phiếu thu, hồ sơ, ghi chú của {asking.code} chuyển sang {customer.code}; hồ sơ {asking.code} được ẩn (không xóa).
          </p>
          <Field label="Lý do (bắt buộc)">
            <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
          </Field>
          <ErrorBanner error={error} onClose={() => setError(null)} />
        </Modal>
      )}
    </section>
  )
}

/** Remove (hide) a customer record, with a reason. */
export function DeleteCustomerButton({ customer, onDone }) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [error, setError] = useState(null)
  const go = async () => {
    setError(null)
    try {
      await api(`/customers/${customer.id}/delete`, { method: 'POST', body: { reason } })
      setOpen(false)
      onDone()
    } catch (err) {
      setError(errorText(err))
    }
  }
  return (
    <>
      <Button variant="danger" onClick={() => setOpen(true)}>Xóa hồ sơ</Button>
      {open && (
        <Modal title={`Xóa hồ sơ ${customer.code} ${customer.full_name}`} onClose={() => setOpen(false)} footer={<>
          <Button variant="ghost" onClick={() => setOpen(false)}>Thôi</Button>
          <Button variant="danger" onClick={go} disabled={reason.trim().length < 3}>Xóa (ẩn) hồ sơ</Button>
        </>}>
          <p className="text-sm text-slate-600">
            Hồ sơ được ẩn khỏi danh sách, tìm kiếm và đặt lịch, không bị xóa hẳn: lịch hẹn, tiền, hồ sơ dịch vụ đã có vẫn được giữ
            và có thể phục hồi (Khách hàng → Đã xóa). Không xóa được khi khách còn lịch hẹn sắp tới hoặc còn nợ / còn tiền gửi.
          </p>
          <Field label="Lý do (bắt buộc)">
            <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500}
              placeholder="Ví dụ: nhập nhầm, khách yêu cầu ngừng lưu thông tin" />
          </Field>
          <ErrorBanner error={error} onClose={() => setError(null)} />
        </Modal>
      )}
    </>
  )
}

/** Khách hàng → Gộp trùng / Đã xóa: merge requests to decide, suspected duplicates, removed records. */
export function CustomerAdminDialog({ me, initialTab, onClose, onChanged }) {
  const tabs = [
    ['requests', 'Đề nghị gộp', true],
    ['duplicates', 'Nghi trùng', can(me, 'customers.merge')],
    ['decided', 'Đã xử lý', true],
    ['hidden', 'Đã xóa', can(me, 'customers.restore')],
  ].filter((t) => t[2])
  const [tab, setTab] = useState(initialTab || tabs[0][0])
  const [loaded, setLoaded] = useState({ tab: null, rows: null })
  const rows = loaded.tab === tab ? loaded.rows : null // never show one tab's rows under another
  const [error, setError] = useState(null)
  const [deciding, setDeciding] = useState(null) // { row, approve }
  const [note, setNote] = useState('')
  const [proposing, setProposing] = useState(null) // { a, b, keep, reason }

  const load = useCallback(async () => {
    setLoaded({ tab: null, rows: null })
    try {
      const path = { requests: '/customers/merge-requests', decided: '/customers/merge-requests?status=',
        duplicates: '/customers/duplicates', hidden: '/customers/hidden' }[tab]
      setLoaded({ tab, rows: await api(path) })
    } catch (err) {
      setError(errorText(err))
      setLoaded({ tab, rows: [] })
    }
  }, [tab])
  useEffect(() => { load() }, [load])

  const run = async (fn) => {
    setError(null)
    try {
      await fn()
      setDeciding(null)
      setProposing(null)
      setNote('')
      await load()
      onChanged()
    } catch (err) {
      setError(errorText(err))
    }
  }
  const decide = () => run(() => api(`/customers/merge-requests/${deciding.row.id}/${deciding.approve ? 'approve' : 'reject'}`,
    { method: 'POST', body: { note: note || null } }))
  const propose = () => run(() => api('/customers/merge-requests', { method: 'POST', body: {
    keep_id: proposing.keep === 'a' ? proposing.a.id : proposing.b.id,
    merge_id: proposing.keep === 'a' ? proposing.b.id : proposing.a.id, reason: proposing.reason } }))
  const restore = (c) => run(() => api(`/customers/${c.id}/restore`, { method: 'POST' }))

  return (
    <Modal title="Gộp hồ sơ trùng · hồ sơ đã xóa" onClose={onClose} wide footer={<Button onClick={onClose}>Đóng</Button>}>
      <div className="flex gap-1.5">
        {tabs.map(([k, label]) => (
          <button key={k} type="button" onClick={() => setTab(k)} aria-pressed={tab === k}
            className={`rounded-lg px-2.5 py-1 text-xs font-medium ${tab === k ? 'bg-indigo-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>
            {label}
          </button>
        ))}
      </div>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      {rows === null ? <p className="text-sm text-slate-500">Đang tải…</p> : rows.length === 0 ? (
        <p className="text-sm text-slate-500">
          {{ requests: 'Không có đề nghị gộp nào đang chờ.', decided: 'Chưa có đề nghị nào được xử lý.',
            duplicates: 'Không thấy hồ sơ nào nghi trùng.', hidden: 'Không có hồ sơ nào bị xóa.' }[tab]}
        </p>
      ) : (
        <div className="max-h-[60vh] overflow-y-auto">
          {(tab === 'requests' || tab === 'decided') && (
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200"><tr><Th>Giữ hồ sơ</Th><Th>Gộp vào (sẽ ẩn)</Th><Th>Lý do · người đề nghị</Th><Th /></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.id}>
                    <Td><Who c={r.keep} />{r.keep_history && <div className="text-xs text-slate-400">{historyText(r.keep_history)}</div>}</Td>
                    <Td><Who c={r.merge} />{r.merge_history && <div className="text-xs text-slate-400">{historyText(r.merge_history)}</div>}</Td>
                    <Td>
                      <div>{r.reason}</div>
                      <div className="text-xs text-slate-500">{r.requested_by || 'Hệ thống'} · {fmtDateTime(r.requested_at, TZ)}</div>
                      {r.status !== 'pending' && (
                        <div className="text-xs">
                          <Badge className={r.status === 'approved' ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-200 text-slate-700'}>
                            {{ approved: 'Đã gộp', rejected: 'Từ chối', cancelled: 'Đã rút' }[r.status]}
                          </Badge>
                          {' '}{r.decided_by} · {fmtDateTime(r.decided_at, TZ)}{r.decision_note ? ` · ${r.decision_note}` : ''}
                          {r.moved && <div className="text-slate-500">Đã chuyển: {historyText(r.moved)}</div>}
                        </div>
                      )}
                    </Td>
                    <Td className="whitespace-nowrap text-right">
                      {r.status === 'pending' && r.can_approve && (
                        <Button variant="primary" onClick={() => setDeciding({ row: r, approve: true })}>Duyệt gộp</Button>
                      )}
                      {r.status === 'pending' && (r.can_approve || r.own) && (
                        <Button variant="ghost" onClick={() => setDeciding({ row: r, approve: false })}>{r.own ? 'Rút' : 'Từ chối'}</Button>
                      )}
                      {r.status === 'pending' && !r.can_approve && !r.own && <span className="text-xs text-slate-400">Chờ quản lý duyệt</span>}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {tab === 'duplicates' && (
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200"><tr><Th>Hồ sơ 1</Th><Th>Hồ sơ 2</Th><Th>Vì sao nghi trùng</Th><Th /></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((p) => (
                  <tr key={`${p.a.id}-${p.b.id}`}>
                    <Td><Who c={p.a} /></Td>
                    <Td><Who c={p.b} /></Td>
                    <Td className="text-xs text-amber-800">{p.reasons.join(' · ')}</Td>
                    <Td className="text-right">
                      {p.pending ? <span className="text-xs text-slate-400">Đang chờ duyệt</span> : (
                        <Button onClick={() => setProposing({ a: p.a, b: p.b, keep: 'a', reason: p.reasons[0] })}>Đề nghị gộp</Button>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {tab === 'hidden' && (
            <table className="w-full text-sm">
              <thead className="border-b border-slate-200"><tr><Th>Khách</Th><Th>Xóa lúc · người xóa · lý do</Th><Th>Dữ liệu còn giữ</Th><Th /></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((c) => (
                  <tr key={c.id}>
                    <Td><Who c={c} /></Td>
                    <Td>
                      <div className="text-xs text-slate-500">{fmtDateTime(c.deleted_at, TZ)} · {c.deleted_by || 'Hệ thống'}</div>
                      <div>{c.delete_reason}</div>
                    </Td>
                    <Td className="text-xs text-slate-500">{historyText(c.history)}</Td>
                    <Td className="text-right">
                      {c.merged_into_id ? (
                        <Button variant="ghost" onClick={() => { onClose(); navigate(`#/customers/${c.merged_into_id}`) }}>Xem {c.merged_into_code}</Button>
                      ) : <Button onClick={() => restore(c)}>Phục hồi</Button>}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
      {deciding && (
        <Modal title={deciding.approve ? 'Duyệt gộp hồ sơ' : (deciding.row.own ? 'Rút đề nghị gộp' : 'Từ chối gộp')} onClose={() => setDeciding(null)} footer={<>
          <Button variant="ghost" onClick={() => setDeciding(null)}>Thôi</Button>
          <Button variant={deciding.approve ? 'primary' : 'danger'} onClick={decide}
            disabled={!deciding.approve && !deciding.row.own && !note.trim()}>
            {deciding.approve ? 'Gộp' : 'Xác nhận'}
          </Button>
        </>}>
          {deciding.approve && (
            <p className="text-sm">
              Mọi dữ liệu của <b>{deciding.row.merge.code} {deciding.row.merge.full_name}</b> ({historyText(deciding.row.merge_history)})
              chuyển sang <b>{deciding.row.keep.code} {deciding.row.keep.full_name}</b>; thông tin còn trống được lấy từ hồ sơ gộp;
              hồ sơ {deciding.row.merge.code} được ẩn và ghi lại toàn bộ để đối chiếu.
            </p>
          )}
          <Field label={deciding.approve ? 'Ghi chú (không bắt buộc)' : 'Lý do'}>
            <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          </Field>
        </Modal>
      )}
      {proposing && (
        <Modal title="Đề nghị gộp hồ sơ" onClose={() => setProposing(null)} footer={<>
          <Button variant="ghost" onClick={() => setProposing(null)}>Thôi</Button>
          <Button variant="primary" onClick={propose} disabled={proposing.reason.trim().length < 3}>Gửi đề nghị</Button>
        </>}>
          <Field label="Giữ hồ sơ nào?">
            {['a', 'b'].map((k) => (
              <label key={k} className="flex items-center gap-2 text-sm">
                <input type="radio" checked={proposing.keep === k} onChange={() => setProposing({ ...proposing, keep: k })} />
                {proposing[k].code} {proposing[k].full_name} ({proposing[k].phone})
              </label>
            ))}
          </Field>
          <Field label="Lý do (bắt buộc)">
            <input className={inputClass} value={proposing.reason} onChange={(e) => setProposing({ ...proposing, reason: e.target.value })} maxLength={500} />
          </Field>
          <p className="text-xs text-slate-500">Người khác có quyền duyệt gộp sẽ quyết định (bạn không tự duyệt đề nghị của mình, trừ chủ spa).</p>
        </Modal>
      )}
    </Modal>
  )
}
