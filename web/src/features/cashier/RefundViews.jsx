import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { Badge, Button, ConfirmDialog, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { METHODS } from './common.jsx'

export const REFUND_STATUS = {
  pending: { label: 'Chờ duyệt', badge: 'bg-amber-50 text-amber-800' },
  approved: { label: 'Đã duyệt', badge: 'bg-emerald-50 text-emerald-700' },
  rejected: { label: 'Từ chối', badge: 'bg-rose-50 text-rose-700' },
  cancelled: { label: 'Đã rút', badge: 'bg-slate-100 text-slate-600' },
}

/** Approve (makes the refund receipt), refuse (with a reason) or withdraw (who asked) one request. */
export function useRefundDecision({ onApproved, onChanged }) {
  const [approving, setApproving] = useState(null)
  const [rejecting, setRejecting] = useState(null)
  const [note, setNote] = useState('')
  const { busy, error, setError, run } = useAction()
  const approve = () => run(async () => {
    const receipt = await api(`/finance/refund-requests/${approving.id}/approve`, { method: 'POST', body: { note: note.trim() || null } })
    setApproving(null); setNote(''); onApproved(receipt)
  })
  const reject = () => run(async () => {
    await api(`/finance/refund-requests/${rejecting.id}/reject`, { method: 'POST', body: { note: note.trim() || null } })
    setRejecting(null); setNote(''); onChanged()
  })
  const close = () => { setApproving(null); setRejecting(null); setNote(''); setError(null) }
  const dialogs = (
    <>
      {approving && (
        <ConfirmDialog title="Duyệt hoàn tiền" confirmLabel={`Duyệt, chi ${vnd(approving.amount_vnd)}`} variant="danger" busy={busy}
                       onConfirm={approve} onCancel={close}>
          <p>
            Hoàn <b>{vnd(approving.amount_vnd)}</b> ({METHODS[approving.method]}) cho <b>{approving.customer_name}</b>
            {approving.plan_title && ` · ${approving.plan_title}`}. Lý do: {approving.reason}. Người đề nghị: {approving.requested_by}.
          </p>
          <p className="mt-2 text-slate-500">Duyệt xong sẽ ra phiếu chi (PC…) do bạn ký, công nợ của khách tính lại ngay.</p>
          <label className="mt-3 block">
            <span className="mb-1 block font-medium">Ghi chú duyệt (không bắt buộc)</span>
            <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          </label>
          <ErrorBanner error={error} />
        </ConfirmDialog>
      )}
      {rejecting && (
        <Modal title={rejecting.own ? 'Rút yêu cầu hoàn tiền' : 'Từ chối hoàn tiền'} onClose={close}
               footer={<><Button variant="ghost" onClick={close}>Thôi</Button>
                 <Button variant="danger" disabled={busy || (!rejecting.own && !note.trim())} onClick={reject}>
                   {rejecting.own ? 'Rút yêu cầu' : 'Từ chối'}</Button></>}>
          <p className="text-sm text-slate-600">{rejecting.customer_name} · {vnd(rejecting.amount_vnd)} · {rejecting.reason}</p>
          <Field label={rejecting.own ? 'Ghi chú (không bắt buộc)' : 'Lý do từ chối'}>
            <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
          </Field>
          <ErrorBanner error={error} />
        </Modal>
      )}
    </>
  )
  return { dialogs, startApprove: setApproving, startReject: setRejecting }
}

export function RefundRequestTable({ rows, tz, onApprove, onReject, showCustomer = true }) {
  return (
    <table className="w-full text-sm">
      <thead><tr>{showCustomer && <Th>Khách</Th>}<Th className="text-right">Số tiền</Th><Th>Lý do</Th><Th>Đề nghị</Th><Th>Kết quả</Th><Th /></tr></thead>
      <tbody className="divide-y divide-slate-100">
        {rows.map((r) => (
          <tr key={r.id}>
            {showCustomer && <Td><a className="font-medium text-indigo-700 hover:underline" href={`#/cashier/${r.customer_id}`}>{r.customer_name}</a>
              {r.plan_title && <div className="text-xs text-slate-500">{r.plan_title}</div>}</Td>}
            <Td className="whitespace-nowrap text-right font-medium tabular-nums text-rose-700">{vnd(r.amount_vnd)}<div className="text-xs font-normal text-slate-500">{METHODS[r.method]}</div></Td>
            <Td>{r.reason}</Td>
            <Td className="whitespace-nowrap">{r.requested_by}<div className="text-xs text-slate-500">{fmtDateTime(r.requested_at, tz)}</div></Td>
            <Td>
              <Badge className={REFUND_STATUS[r.status].badge}>{REFUND_STATUS[r.status].label}</Badge>
              {r.decided_by && <div className="text-xs text-slate-500">{r.decided_by} · {fmtDateTime(r.decided_at, tz)}{r.receipt_no && ` · ${r.receipt_no}`}</div>}
              {r.decision_note && <div className="text-xs text-slate-500">{r.decision_note}</div>}
            </Td>
            <Td className="whitespace-nowrap text-right">
              {r.can_approve && <Button variant="danger" className="!px-2 !py-0.5 text-xs" onClick={() => onApprove(r)}>Duyệt</Button>}
              {r.status === 'pending' && (r.can_approve || r.own) && (
                <Button className="ml-1 !px-2 !py-0.5 text-xs" onClick={() => onReject(r)}>{r.own ? 'Rút' : 'Từ chối'}</Button>
              )}
              {r.status === 'pending' && !r.can_approve && !r.own && <span className="text-xs text-slate-400">Chờ người khác duyệt</span>}
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Refund requests of the branch: waiting ones first, then the recent decisions; a new request for a chosen transaction. */
export function Refunds({ me, branch, onReceipt }) {
  const [creating, setCreating] = useState(false)
  const [pending, error, reload] = useLoad(() => api('/finance/refund-requests', { params: { branch_id: branch.id } }), [branch.id])
  const [all, allError, reloadAll] = useLoad(() => api('/finance/refund-requests', { params: { branch_id: branch.id, status: '' } }), [branch.id])
  const refresh = () => { reload(); reloadAll() }
  const { dialogs, startApprove, startReject } = useRefundDecision({
    onApproved: (r) => { refresh(); onReceipt(r) }, onChanged: refresh,
  })
  const decided = (all || []).filter((r) => r.status !== 'pending')
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start gap-3">
        <p className="flex-1 text-sm text-slate-600">
          Hoàn tiền cần hai người: người có quyền <b>Lập phiếu hoàn tiền</b> (mặc định Kế toán, Kế toán trưởng) tạo yêu cầu, chọn giao dịch,
          số tiền (một phần hoặc toàn bộ) và lý do; người có quyền <b>Phê duyệt hoàn tiền</b> khác (mặc định Kế toán trưởng, chủ spa) duyệt.
          Chưa duyệt thì công nợ, két và hoa hồng chưa đổi.
        </p>
        {me && can(me, 'refunds.request') && <Button variant="primary" onClick={() => setCreating(true)}>+ Tạo yêu cầu hoàn tiền</Button>}
      </div>
      <ErrorBanner error={error || allError} />
      <Card className="overflow-x-auto">
        <div className="px-4 py-2 text-sm font-medium text-slate-700">Chờ duyệt</div>
        {pending && (pending.length === 0 ? <p className="px-4 pb-4 text-sm text-slate-500">Không có yêu cầu nào đang chờ.</p>
          : <RefundRequestTable rows={pending} tz={branch.timezone} onApprove={startApprove} onReject={startReject} />)}
      </Card>
      {decided.length > 0 && (
        <Card className="overflow-x-auto">
          <div className="px-4 py-2 text-sm font-medium text-slate-700">Đã xử lý gần đây</div>
          <RefundRequestTable rows={decided} tz={branch.timezone} onApprove={startApprove} onReject={startReject} />
        </Card>
      )}
      {dialogs}
      {creating && <NewRefundDialog branch={branch} onClose={() => setCreating(false)} onCreated={() => { setCreating(false); refresh() }} />}
    </div>
  )
}

/** Chọn khách → chọn giao dịch (tài khoản chung, kế hoạch / báo giá, dịch vụ đã làm) → số tiền một phần / toàn bộ → lý do. */
export function NewRefundDialog({ branch, customer: initial = null, onClose, onCreated }) {
  const [customer, setCustomer] = useState(initial)
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [options, setOptions] = useState(null)
  const [choice, setChoice] = useState(null)
  const [full, setFull] = useState(true)
  const [amount, setAmount] = useState('')
  const [method, setMethod] = useState('cash')
  const [reason, setReason] = useState('')
  const [reference, setReference] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (customer || q.trim().length < 2) { setResults([]); return undefined }
    const timer = setTimeout(() => api('/customers', { params: { q, limit: 8, desk: true } }).then(setResults).catch((e) => setError(errorText(e))), 250)
    return () => clearTimeout(timer)
  }, [q, customer])
  useEffect(() => {
    if (!customer) { setOptions(null); return }
    api(`/finance/customers/${customer.id}/refund-options`, { params: { branch_id: branch.id } })
      .then((o) => { setOptions(o); setChoice(null) }).catch((e) => setError(errorText(e)))
  }, [customer, branch.id])
  const max = choice?.refundable_vnd || 0
  const value = full ? max : Number(String(amount).replace(/\D/g, ''))
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await api('/finance/refund-requests', { method: 'POST', body: {
        branch_id: branch.id, customer_id: customer.id, amount_vnd: value, method, reason: reason.trim(),
        plan_id: choice.plan_id, booking_id: choice.booking_id, reference: reference.trim() || null } })
      onCreated()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  const list = options ? [options.account, ...options.options] : []
  return (
    <Modal wide title="Tạo yêu cầu hoàn tiền" onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="danger" disabled={busy || !choice || !value || value > max || reason.trim().length < 3} onClick={submit}>
               Gửi yêu cầu {value ? `hoàn ${vnd(value)}` : ''}</Button></>}>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <Field label="1. Khách hàng">
        {customer ? (
          <div className="flex items-center gap-2 text-sm"><b>{customer.full_name}</b><span className="text-slate-500">{customer.code} · {customer.phone}</span>
            {!initial && <button type="button" className="text-indigo-600 hover:underline" onClick={() => { setCustomer(null); setQ('') }}>Đổi</button>}</div>
        ) : (
          <div>
            <input className={inputClass} value={q} placeholder="Tên, mã KH hoặc số điện thoại…" onChange={(e) => setQ(e.target.value)} autoFocus />
            {results.length > 0 && (
              <ul className="mt-1 divide-y divide-slate-100 rounded border border-slate-200 text-sm">
                {results.map((c) => <li key={c.id}><button type="button" className="w-full px-2 py-1.5 text-left hover:bg-slate-50" onClick={() => setCustomer(c)}>
                  <b>{c.full_name}</b> <span className="text-slate-500">{c.code} · {c.phone}</span></button></li>)}
              </ul>
            )}
          </div>
        )}
      </Field>
      {options && (
        <Field label={`2. Giao dịch cần hoàn (khách còn hoàn được tối đa ${vnd(options.refundable_vnd)}${options.pending_vnd ? `, đang chờ duyệt ${vnd(options.pending_vnd)}` : ''})`}>
          <div className="max-h-64 space-y-1 overflow-y-auto">
            {list.map((o) => {
              const key = `${o.kind}:${o.plan_id || o.booking_id || ''}`
              const disabled = !o.refundable_vnd
              return (
                <label key={key} className={`flex cursor-pointer items-start gap-2 rounded border px-2 py-1.5 text-sm ${choice && `${choice.kind}:${choice.plan_id || choice.booking_id || ''}` === key ? 'border-indigo-400 bg-indigo-50' : 'border-slate-200'} ${disabled ? 'opacity-50' : ''}`}>
                  <input type="radio" name="refund-choice" disabled={disabled} checked={choice === o} onChange={() => { setChoice(o); setFull(true); setAmount('') }} className="mt-1" />
                  <span className="flex-1">
                    <span className="font-medium text-slate-900">{o.label}</span>
                    <span className="block text-xs text-slate-500">
                      {o.charged_vnd != null && `Giá trị ${vnd(o.charged_vnd)} · `}{o.kind === 'booking' && !o.paid_vnd ? 'trả từ tài khoản khách' : `Phiếu thu gắn trực tiếp ${vnd(o.paid_vnd)}`}{o.refunded_vnd ? ` · đã hoàn ${vnd(o.refunded_vnd)}` : ''}
                      {o.pending_vnd ? ` · chờ duyệt ${vnd(o.pending_vnd)}` : ''}
                      {o.receipts?.length ? ` · phiếu: ${o.receipts.map((r) => r.receipt_no).join(', ')}` : ''}
                    </span>
                  </span>
                  <span className="whitespace-nowrap text-right text-xs">Còn hoàn được<b className="block text-sm text-rose-700">{vnd(o.refundable_vnd)}</b></span>
                </label>
              )
            })}
          </div>
        </Field>
      )}
      {choice && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="3. Số tiền hoàn">
            <div className="space-y-1 text-sm">
              <label className="flex items-center gap-2"><input type="radio" checked={full} onChange={() => setFull(true)} />Hoàn toàn bộ ({vnd(max)})</label>
              <label className="flex items-center gap-2"><input type="radio" checked={!full} onChange={() => setFull(false)} />Hoàn một phần:
                <input className={`${inputClass} w-36`} inputMode="numeric" value={amount} disabled={full} onChange={(e) => setAmount(e.target.value)} /></label>
              {!full && value > max && <p className="text-xs text-rose-600">Vượt số còn hoàn được ({vnd(max)})</p>}
            </div>
          </Field>
          <Field label="Hình thức chi">
            <select className={inputClass} value={method} onChange={(e) => setMethod(e.target.value)}>
              {Object.entries(METHODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </Field>
          <Field label="4. Lý do hoàn" hint="Bắt buộc"><textarea className={inputClass} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <Field label="Số tham chiếu (không bắt buộc)"><input className={inputClass} value={reference} onChange={(e) => setReference(e.target.value)} /></Field>
        </div>
      )}
      <p className="text-xs text-slate-500">Yêu cầu chuyển sang “Chờ duyệt”; người duyệt khác xác nhận thì mới ra phiếu chi, trừ công nợ và giảm hoa hồng tương ứng.</p>
    </Modal>
  )
}
