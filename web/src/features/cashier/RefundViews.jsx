import { useState } from 'react'

import { api } from '../../lib/api.js'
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

/** Refund requests of the branch: waiting ones first, then the recent decisions. */
export function Refunds({ branch, onReceipt }) {
  const [pending, error, reload] = useLoad(() => api('/finance/refund-requests', { params: { branch_id: branch.id } }), [branch.id])
  const [all, allError, reloadAll] = useLoad(() => api('/finance/refund-requests', { params: { branch_id: branch.id, status: '' } }), [branch.id])
  const refresh = () => { reload(); reloadAll() }
  const { dialogs, startApprove, startReject } = useRefundDecision({
    onApproved: (r) => { refresh(); onReceipt(r) }, onChanged: refresh,
  })
  const decided = (all || []).filter((r) => r.status !== 'pending')
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">
        Hoàn tiền cần hai người: lễ tân, kế toán hoặc quản lý đề nghị kèm lý do; chủ spa, quản lý hoặc kế toán trưởng
        khác duyệt. Chưa duyệt thì công nợ và két chưa đổi.
      </p>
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
    </div>
  )
}
