import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { BOOKING_STATUS, CHANNELS } from '../../lib/labels.js'
import { fmtDateTime, fmtTime, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, inputClass } from '../../components/ui.jsx'

export default function BookingPanel({ booking: b, tz, me, onClose, onChanged, onReschedule }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [cancelling, setCancelling] = useState(false)
  const [reason, setReason] = useState('')
  const status = BOOKING_STATUS[b.status] || { label: b.status }
  const started = Date.now() >= Date.parse(b.start_at)
  const frontDesk = ['owner', 'manager', 'receptionist', 'telesale'].includes(me.role)
  // Who records what the customer paid (commission is calculated on it, so not the performer).
  const charger = ['owner', 'manager', 'receptionist', 'accountant'].includes(me.role)
  const paid = b.charged_vnd ?? b.price_vnd
  const [history, setHistory] = useState(null)
  useEffect(() => {
    setHistory(null)
    api(`/bookings/${b.id}/history`).then(setHistory).catch(() => setHistory([]))
  }, [b.id, b.version, b.status])
  const [paying, setPaying] = useState(null) // 'complete' | 'correct' while the amount box is open
  const [amount, setAmount] = useState('')
  const openAmount = (mode) => { setAmount(paid.toLocaleString('vi-VN')); setPaying(mode) }
  const amountValue = Number(amount.replace(/\D/g, ''))
  const saveAmount = async () => {
    if (amount.replace(/\D/g, '') === '') { setError('Nhập số tiền khách trả'); return }
    const ok = paying === 'complete'
      ? await act('complete', amountValue === b.price_vnd ? undefined : { charged_vnd: amountValue })
      : await act('charged', { charged_vnd: amountValue })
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
        <Badge className={status.badge}>{status.label}</Badge>
        {b.status === 'held' && b.hold_expires_at && (
          <p className="text-amber-700">Giữ chỗ tới {fmtTime(b.hold_expires_at, tz)}, quá giờ sẽ tự nhả nếu chưa xác nhận.</p>
        )}
        <dl className="divide-y divide-slate-100">
          <Row label="Giờ">{fmtTime(b.start_at, tz)}–{fmtTime(b.end_at, tz)}</Row>
          <Row label="Ngày">{fmtDateTime(b.start_at, tz).split(' ')[1]}</Row>
          <Row label="Giá">{vnd(b.price_vnd)}</Row>
          {b.status === 'completed' && (
            <Row label="Thành tiền">
              <span className="font-medium">{vnd(paid)}</span>
              {paid !== b.price_vnd && <span className="ml-1 text-xs text-slate-500">({paid < b.price_vnd ? 'giảm' : 'thêm'} {vnd(Math.abs(b.price_vnd - paid))})</span>}
            </Row>
          )}
          {b.customer_phone && <Row label="Điện thoại"><a className="text-indigo-600 hover:underline" href={`tel:${b.customer_phone}`}>{b.customer_phone}</a></Row>}
          <Row label="Nguồn">{CHANNELS[b.channel]?.label || b.channel}</Row>
          {b.note && <Row label="Ghi chú">{b.note}</Row>}
        </dl>
        {charger && b.customer_id && (
          <a href={`#/cashier/${b.customer_id}`} className="block rounded-lg bg-slate-50 px-3 py-2 text-slate-700 hover:bg-slate-100">
            Thu tiền · kế hoạch điều trị · công nợ của khách →
          </a>
        )}
        {b.conversation_id && frontDesk && (
          <a href={`#/inbox/${b.conversation_id}`} className="block rounded-lg bg-indigo-50 px-3 py-2 text-indigo-700 hover:bg-indigo-100">
            Lịch do AI đặt qua chat · Mở hội thoại →
          </a>
        )}
        <ErrorBanner error={error} onClose={() => setError(null)} />
        {paying && (
          <div className="space-y-2 rounded-lg bg-slate-50 p-3">
            <label className="block text-sm font-medium text-slate-700" htmlFor="paid-amount">Thành tiền sau giảm giá</label>
            <div className="flex items-center gap-2">
              <input id="paid-amount" className={inputClass} inputMode="numeric" value={amount} autoFocus
                     onChange={(e) => setAmount(e.target.value)}
                     onBlur={() => amount && setAmount(amountValue.toLocaleString('vi-VN'))} />
              <span className="text-slate-500">đ</span>
            </div>
            <p className="text-xs text-slate-500">Số khách phải trả cho lượt này, sau giảm giá / ưu đãi. Hoa hồng tính theo số này. Giá niêm yết {vnd(b.price_vnd)}. Thu tiền ở Thu ngân.</p>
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
        {b.status === 'held' && frontDesk && (
          <Button variant="primary" disabled={busy} onClick={() => act('confirm', { expected_version: b.version })}>Xác nhận lịch</Button>
        )}
        {b.status === 'confirmed' && frontDesk && (
          <Button variant="success" disabled={busy} onClick={() => act('check-in')}>Khách đã đến</Button>
        )}
        {b.status === 'checked_in' && !paying && (
          <Button variant="success" disabled={busy} onClick={() => (charger ? openAmount('complete') : act('complete'))}>Hoàn thành</Button>
        )}
        {b.status === 'completed' && charger && !paying && (
          <Button disabled={busy} onClick={() => openAmount('correct')}>Sửa thành tiền</Button>
        )}
        {b.status === 'confirmed' && frontDesk && started && (
          <Button disabled={busy} onClick={() => act('no-show')}>Không đến</Button>
        )}
        {['held', 'confirmed'].includes(b.status) && frontDesk && !started && onReschedule && (
          <Button disabled={busy} onClick={onReschedule}>Đổi lịch</Button>
        )}
        {['held', 'confirmed'].includes(b.status) && frontDesk && !cancelling && (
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
                {h.charged_vnd != null && <div>Thành tiền: {vnd(h.charged_vnd)}</div>}
              </li>
            ))}
          </ol>
        </div>
      )}
    </aside>
  )
}
