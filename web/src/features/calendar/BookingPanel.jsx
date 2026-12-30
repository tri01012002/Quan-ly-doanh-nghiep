import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { BOOKING_STATUS, can, CHANNELS, DEPARTMENTS } from '../../lib/labels.js'
import { fmtDateTime, fmtTime, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Phone } from '../../components/guard.jsx'
import { BookingStaff } from './BookingStaff.jsx'
import { PriceInput } from './NewBookingDialog.jsx'

export default function BookingPanel({ booking: b, tz, me, branchId, onClose, onChanged, onReschedule }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [pricing, setPricing] = useState(undefined) // undefined: closed; null: open and empty
  useEffect(() => setPricing(undefined), [b.id])
  const [cancelling, setCancelling] = useState(false)
  const [reason, setReason] = useState('')
  const status = BOOKING_STATUS[b.status] || { label: b.status }
  const started = Date.now() >= Date.parse(b.start_at)
  // Who records what the customer paid (commission is calculated on it, so not the performer): permission
  // "revenue.record" (Excel: kế toán, kế toán trưởng, chủ spa; lễ tân / quản lý theo quyền).
  const charger = can(me, 'revenue.record')
  const seesStaff = charger || can(me, 'reports.accounting')
  const paid = b.charged_vnd ?? b.price_vnd
  const [history, setHistory] = useState(null)
  useEffect(() => {
    setHistory(null)
    api(`/bookings/${b.id}/history`).then(setHistory).catch(() => setHistory([]))
  }, [b.id, b.version, b.status])
  const [paying, setPaying] = useState(null) // 'complete' | 'correct' while the amount box is open
  const [amount, setAmount] = useState('')
  // Others who earn commission on it: the assistant (phụ tá) and the consultant (tư vấn); more people per role,
  // referrer and CTV in the "Nhân viên tham gia" box (BookingStaff).
  const [staff, setStaff] = useState([])
  const [assistant, setAssistant] = useState('')
  const [care, setCare] = useState('')
  useEffect(() => {
    if (!seesStaff) return
    api('/employees').then(setStaff).catch(() => setStaff([]))
  }, [seesStaff])
  const staffName = (id) => staff.find((e) => e.id === id)?.full_name || '…'
  // Package sessions (gói dịch vụ) the customer has for this service: completing the visit uses one.
  const [sessions, setSessions] = useState([])
  const [usePackage, setUsePackage] = useState(true)
  const open = ['held', 'confirmed', 'checked_in'].includes(b.status)
  useEffect(() => {
    if (!open || !b.customer_id || !branchId) { setSessions([]); return }
    api(`/finance/customers/${b.customer_id}/sessions`, { params: { branch_id: branchId, service_id: b.service_id } })
      .then(setSessions).catch(() => setSessions([]))
  }, [open, b.customer_id, b.service_id, branchId])
  const line = sessions.find((s) => !s.expired)
  const packageLine = usePackage && b.status === 'checked_in' ? line : null
  const openAmount = (mode) => {
    setAmount(b.price_varies && !paid && mode === 'complete' ? '' : paid.toLocaleString('vi-VN'))
    setAssistant(b.assistant_employee_id || '')
    setCare(b.sales_employee_id || '')
    setPaying(mode)
  }
  const amountValue = Number(amount.replace(/\D/g, ''))
  const saveAmount = async () => {
    if (!(paying === 'complete' && packageLine) && amount.replace(/\D/g, '') === '') { setError('Nhập số tiền khách trả'); return }
    const people = { assistant_employee_id: assistant || null, sales_employee_id: care || null }
    const peopleChanged = people.assistant_employee_id !== (b.assistant_employee_id || null)
      || people.sales_employee_id !== (b.sales_employee_id || null)
    let ok
    if (paying === 'complete' && packageLine) {
      ok = await act('complete', { plan_item_id: packageLine.next_item_id, ...people })
    } else if (paying === 'complete') {
      ok = await act('complete', { ...(amountValue === b.price_vnd && !b.price_varies ? {} : { charged_vnd: amountValue }), ...people })
    } else {
      ok = amountValue === paid || await act('charged', { charged_vnd: amountValue })
      if (ok && peopleChanged) ok = await act('people', people)
    }
    if (ok) setPaying(null)
  }

  const act = async (path, body) => {
    setBusy(true)
    setError(null)
    try {
      await api(`/bookings/${b.id}/${path}`, { method: 'POST', body })
      setCancelling(false)
      onChanged()
      return true
    } catch (err) {
      setError(errorText(err))
      onChanged()
      return false
    } finally {
      setBusy(false)
    }
  }

  const Row = ({ label, children }) => (
    <div className="flex justify-between gap-4 py-1.5">
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-right text-slate-900">{children}</dd>
    </div>
  )

  return (
    <aside className="absolute inset-y-0 right-0 z-30 flex w-96 flex-col border-l border-slate-200 bg-white shadow-xl" aria-label="Chi tiết lịch hẹn">
      <div className="flex items-start justify-between border-b border-slate-200 px-4 py-3">
        <div>
          <h2 className="font-semibold text-slate-900">{b.customer_name}</h2>
          <p className="text-sm text-slate-600">{b.service_name}</p>
        </div>
        <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-600" aria-label="Đóng">✕</button>
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto px-4 py-3 text-sm">
        <div className="flex flex-wrap gap-1.5">
          <Badge className={status.badge}>{status.label}</Badge>
          {['held', 'confirmed', 'checked_in'].includes(b.status) && (b.accepted_at
            ? <Badge className="bg-emerald-100 text-emerald-800">✓ Người làm đã nhận việc {fmtTime(b.accepted_at, tz)}</Badge>
            : <Badge className="bg-amber-100 text-amber-800">Người làm chưa nhận việc</Badge>)}
        </div>
        {b.needs_assignment && (
          <p className="rounded-lg bg-violet-50 px-3 py-2 text-violet-800">
            Khách tự đặt, chọn “Ai cũng được”: hệ thống tạm xếp người này. Trưởng hạng mục chốt hoặc đổi người ở mục <a className="font-medium underline" href="#/work">Phân việc</a>.
          </p>
        )}
        {b.status === 'held' && b.hold_expires_at && (
          <p className="text-amber-700">Giữ chỗ tới {fmtTime(b.hold_expires_at, tz)}, quá giờ sẽ tự nhả nếu chưa xác nhận.</p>
        )}
        <dl className="divide-y divide-slate-100">
          <Row label="Giờ">{fmtTime(b.start_at, tz)}–{fmtTime(b.end_at, tz)}</Row>
          <Row label="Ngày">{fmtDateTime(b.start_at, tz).split(' ')[1]}</Row>
          {b.customer_timezone && fmtDateTime(b.start_at, b.customer_timezone) !== fmtDateTime(b.start_at, tz) && (
            <Row label="Giờ của khách">{fmtDateTime(b.start_at, b.customer_timezone)} ({b.customer_timezone.split('/').pop().replace('_', ' ')})</Row>
          )}
          <Row label="Giá">{b.price_varies && !b.price_vnd ? <span className="text-amber-700">Chưa nhập</span> : vnd(b.price_vnd)}
            {b.price_varies && open && can(me, 'bookings.add') && pricing === undefined && (
              <button type="button" className="ml-2 font-medium text-indigo-700 underline" onClick={() => setPricing(b.price_vnd || null)}>{b.price_vnd ? 'Sửa giá' : 'Nhập giá'}</button>
            )}</Row>
          {b.status === 'completed' && (
            <Row label="Thành tiền">
              <span className="font-medium">{vnd(paid)}</span>
              {paid !== b.price_vnd && <span className="ml-1 text-xs text-slate-500">({paid < b.price_vnd ? 'giảm' : 'thêm'} {vnd(Math.abs(b.price_vnd - paid))})</span>}
            </Row>
          )}
          {b.customer_phone && <Row label="Điện thoại"><Phone id={b.customer_id} phone={b.customer_phone} /></Row>}
          <Row label="Nguồn">{CHANNELS[b.channel]?.label || b.channel}</Row>
          {[['performer', 'Cùng làm'], ['assistant', 'Phụ tá']].map(([role, label]) => {
            const people = (b.team || []).filter((p) => p.role === role)
            return people.length > 0 && <Row key={role} label={label}>{people.map((p) => p.full_name).join(', ')}</Row>
          })}
          {!seesStaff && b.sales_employee_id && <Row label="Tư vấn">{staffName(b.sales_employee_id)}</Row>}
          {b.note && <Row label="Ghi chú">{b.note}</Row>}
        </dl>
        {pricing !== undefined && open && (
          <div className="space-y-2 rounded-lg bg-slate-50 p-3">
            <div className="text-sm font-medium text-slate-700">Giá cho lần này</div>
            <PriceInput value={pricing} onChange={setPricing} autoFocus />
            {b.price_note && <p className="text-xs text-slate-500">Tham khảo: {b.price_note}</p>}
            {b.price_vnd > 0 && !can(me, 'discounts.approve') && <p className="text-xs text-slate-500">Chỉ tăng được. Hạ giá cần chủ hoặc quản lý.</p>}
            <div className="flex gap-2">
              <Button variant="primary" disabled={busy || pricing == null || (pricing < b.price_vnd && !can(me, 'discounts.approve'))}
                      onClick={async () => { if (await act('price', { price_vnd: pricing })) setPricing(undefined) }}>Lưu giá</Button>
              <Button variant="ghost" onClick={() => setPricing(undefined)}>Thôi</Button>
            </div>
          </div>
        )}
        {seesStaff && !['cancelled', 'expired', 'no_show'].includes(b.status) && (
          <BookingStaff booking={b} staff={staff} canEdit={charger && !paying} onChanged={onChanged} />
        )}
        {b.customer_id && b.customer_open && (can(me, 'crm.view')
          || (me.employee_id && me.employee_id === b.employee_id)) && (
          <a href={`#/customers/${b.customer_id}`} className="block rounded-lg bg-slate-50 px-3 py-2 text-slate-700 hover:bg-slate-100">
            Hồ sơ khách · lịch sử · hồ sơ dịch vụ →
          </a>
        )}
        {charger && b.customer_id && (b.customer_open || can(me, 'payments.collect')) && (
          <a href={`#/cashier/${b.customer_id}`} className="block rounded-lg bg-slate-50 px-3 py-2 text-slate-700 hover:bg-slate-100">
            Thu tiền · kế hoạch điều trị · công nợ của khách →
          </a>
        )}
        {b.conversation_id && can(me, 'inbox.view') && (
          <a href={`#/inbox/${b.conversation_id}`} className="block rounded-lg bg-indigo-50 px-3 py-2 text-indigo-700 hover:bg-indigo-100">
            Lịch do AI đặt qua chat · Mở hội thoại →
          </a>
        )}
        {open && sessions.length > 0 && (
          <div className="space-y-1.5 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-amber-900">
            {sessions.map((s) => (
              <div key={s.plan_id}>
                <span className="font-medium">{s.is_package ? 'Gói' : 'Kế hoạch'}: {s.title}</span>
                {' · '}còn {s.left}/{s.total} buổi {s.service_name}
                {s.expires_on && <span className={s.expired ? 'text-rose-700' : ''}> · {s.expired ? 'hết hạn' : 'hạn'} {s.expires_on.split('-').reverse().join('/')}</span>}
              </div>
            ))}
            {b.status === 'checked_in' && line && (
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={usePackage} onChange={(e) => setUsePackage(e.target.checked)} />
                Hoàn thành thì trừ 1 buổi ({vnd(line.next_amount_vnd)}), khách không trả thêm
              </label>
            )}
            {!line && <div className="text-xs">Gói đã hết hạn: chủ spa hoặc quản lý gia hạn ở Thu ngân nếu đồng ý cho dùng tiếp.</div>}
          </div>
        )}
        <ErrorBanner error={error} onClose={() => setError(null)} />
        {paying && (
          <div className="space-y-2 rounded-lg bg-slate-50 p-3">
            {paying === 'complete' && packageLine ? (
              <p className="text-sm text-slate-700">Trừ 1 buổi trong gói “{packageLine.title}”, tính {vnd(packageLine.next_amount_vnd)} (hoa hồng theo số này).</p>
            ) : (<>
            <label className="block text-sm font-medium text-slate-700" htmlFor="paid-amount">Thành tiền sau giảm giá</label>
            <div className="flex items-center gap-2">
              <input id="paid-amount" className={inputClass} inputMode="numeric" value={amount} autoFocus
                     onChange={(e) => setAmount(e.target.value)}
                     onBlur={() => amount && setAmount(amountValue.toLocaleString('vi-VN'))} />
              <span className="text-slate-500">đ</span>
            </div>
            <p className="text-xs text-slate-500">Số khách phải trả cho lượt này, sau giảm giá / ưu đãi. Hoa hồng tính theo số này. Giá niêm yết {vnd(b.price_vnd)}. Thu tiền ở Thu ngân.</p>
            </>)}
            <label className="block text-sm font-medium text-slate-700" htmlFor="assistant">Phụ tá</label>
            <select id="assistant" className={inputClass} value={assistant} onChange={(e) => setAssistant(e.target.value)}>
              <option value="">Không có</option>
              {staff.filter((e) => e.id !== b.employee_id).map((e) => (
                <option key={e.id} value={e.id}>{e.full_name} · {DEPARTMENTS[e.department] || e.department}</option>
              ))}
            </select>
            <label className="block text-sm font-medium text-slate-700" htmlFor="care">Tư vấn</label>
            <select id="care" className={inputClass} value={care} onChange={(e) => setCare(e.target.value)}>
              <option value="">Không có</option>
              {staff.map((e) => (
                <option key={e.id} value={e.id}>{e.full_name} · {DEPARTMENTS[e.department] || e.department}</option>
              ))}
            </select>
            <p className="text-xs text-slate-500">Người tư vấn cho khách. Nhiều người, giới thiệu hay CTV: ghi ở khung Nhân viên tham gia. Mức hoa hồng ở Cấu hình → Hoa hồng.</p>
            <div className="flex gap-2">
              <Button variant="success" disabled={busy} onClick={saveAmount}>{paying === 'complete' ? 'Hoàn thành' : 'Lưu'}</Button>
              <Button variant="ghost" onClick={() => setPaying(null)}>Thôi</Button>
            </div>
          </div>
        )}
        {cancelling && (
          <div className="space-y-2">
            <textarea className={inputClass} rows={2} placeholder="Lý do hủy (không bắt buộc)" value={reason}
                      onChange={(e) => setReason(e.target.value)} aria-label="Lý do hủy" />
            <div className="flex gap-2">
              <Button variant="danger" disabled={busy}
                      onClick={() => act('cancel', { reason: reason || null, expected_version: b.version })}>Xác nhận hủy</Button>
              <Button variant="ghost" onClick={() => setCancelling(false)}>Thôi</Button>
            </div>
          </div>
        )}
      </div>
      <div className="flex flex-wrap gap-2 border-t border-slate-200 px-4 py-3">
        {open && !b.accepted_at && me.employee_id && me.employee_id === b.employee_id && (
          <Button variant="success" disabled={busy} onClick={() => act('accept')}>Đã nhận việc</Button>
        )}
        {b.status === 'held' && can(me, 'bookings.confirm') && (
          <Button variant="primary" disabled={busy} onClick={() => act('confirm', { expected_version: b.version })}>Xác nhận lịch</Button>
        )}
        {b.status === 'confirmed' && can(me, 'bookings.check_in') && (
          <Button variant="success" disabled={busy} onClick={() => act('check-in')}>Khách đã đến</Button>
        )}
        {b.status === 'checked_in' && !paying && (
          <Button variant="success" disabled={busy} onClick={() => (charger ? openAmount('complete')
            : act('complete', packageLine ? { plan_item_id: packageLine.next_item_id } : undefined))}>
            {packageLine ? 'Hoàn thành · trừ 1 buổi gói' : 'Hoàn thành'}
          </Button>
        )}
        {b.status === 'completed' && charger && !paying && (
          <Button disabled={busy} onClick={() => openAmount('correct')}>Sửa thành tiền / người hưởng HH</Button>
        )}
        {b.status === 'confirmed' && can(me, 'bookings.check_in') && started && (
          <Button disabled={busy} onClick={() => act('no-show')}>Không đến</Button>
        )}
        {['held', 'confirmed'].includes(b.status) && can(me, 'bookings.edit') && !started && onReschedule && (
          <Button disabled={busy} onClick={onReschedule}>Đổi lịch</Button>
        )}
        {['held', 'confirmed'].includes(b.status) && can(me, 'bookings.cancel') && !cancelling && (
          <Button variant="danger" disabled={busy} onClick={() => setCancelling(true)}>Hủy lịch</Button>
        )}
      </div>
      {history && history.length > 1 && (
        <div className="mt-4 border-t border-slate-100 pt-3">
          <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Lịch sử lịch hẹn</div>
          <ol className="space-y-1.5 text-xs text-slate-600">
            {history.map((h, i) => (
              <li key={i}>
                <span className="font-medium text-slate-800">{h.label}</span>
                <span className="text-slate-400"> · {fmtDateTime(h.at, tz)}{h.by ? ` · ${h.by}` : ''}</span>
                {h.old && h.new && (
                  <div>
                    {fmtDateTime(h.old.start_at, tz)} {h.old.employee || ''}{h.old.branch && h.new.branch !== h.old.branch ? ` (${h.old.branch})` : ''}
                    {' → '}
                    <span className="text-slate-800">
                      {fmtDateTime(h.new.start_at, tz)} {h.new.employee || ''}{h.new.branch && h.new.branch !== h.old.branch ? ` (${h.new.branch})` : ''}
                    </span>
                  </div>
                )}
                {h.reason && <div className="italic">Lý do: {h.reason}</div>}
                {h.price_vnd != null && <div>Giá: {vnd(h.price_vnd)}</div>}
                {h.charged_vnd != null && <div>Thành tiền: {vnd(h.charged_vnd)}</div>}
              </li>
            ))}
          </ol>
        </div>
      )}
    </aside>
  )
}
