import { can } from '../../lib/labels.js'
import { useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { MoneyInput } from './common.jsx'

// What staff may give without asking (spa/services/finance.py FREE_DISCOUNT_PCT).
const FREE_PCT = 10
export const DISCOUNT_STATUS = {
  pending: { label: 'Chờ duyệt', badge: 'bg-amber-50 text-amber-800' },
  approved: { label: 'Đã duyệt', badge: 'bg-emerald-50 text-emerald-700' },
  rejected: { label: 'Không duyệt', badge: 'bg-rose-50 text-rose-700' },
}
const percent = (part, whole) => `${String(Math.round((1000 * part) / whole) / 10).replace('.', ',')}%`

/** A discount on one quote line: small ones at once, larger ones wait for a manager, with the reason kept. */
export function DiscountDialog({ me, item, onClose, onSaved }) {
  const gross = item.unit_price_vnd * item.quantity
  const [amount, setAmount] = useState(item.discount_vnd || 0)
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  const large = amount * 100 > gross * FREE_PCT
  const manager = can(me, 'discounts.approve')
  const save = () => run(async () => onSaved(large
    ? await api(`/finance/plan-items/${item.id}/discount-request`, { method: 'POST', body: { discount_vnd: amount, reason: reason.trim() } })
    : await api(`/finance/plan-items/${item.id}`, { method: 'PATCH', body: { discount_vnd: amount } })))
  return (
    <Modal title={`Giảm giá · ${item.service_name}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || amount > gross || amount === item.discount_vnd || (large && !reason.trim())} onClick={save}>{large && !manager ? 'Gửi xin duyệt' : 'Lưu'}</Button></>}>
      <p className="text-sm text-slate-600">Giá trị dòng này: {vnd(gross)}. Đang giảm {vnd(item.discount_vnd)}.</p>
      <Field label="Giảm" hint={amount > gross ? 'Không giảm quá giá trị của dòng.' : amount ? `${percent(amount, gross)}, còn ${vnd(gross - amount)}` : undefined}>
        <MoneyInput value={amount} onChange={setAmount} />
      </Field>
      <div className="flex gap-2">
        {[5, 10, 15, 20].map((p) => <Button key={p} className="!px-2 !py-0.5 text-xs" onClick={() => setAmount(Math.round((gross * p) / 100))}>{p}%</Button>)}
      </div>
      {large && (
        <Field label="Lý do giảm" hint={manager ? 'Lý do và tên người duyệt được lưu cùng báo giá.' : `Giảm trên ${FREE_PCT}% phải có chủ spa hoặc quản lý duyệt. Giá giữ nguyên cho đến khi được duyệt.`}>
          <input className={inputClass} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="VD: khách cũ giới thiệu 3 người" />
        </Field>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** Under a quote line: where its last large discount stands. */
export function DiscountNote({ request }) {
  if (!request) return null
  return (
    <div className="mt-0.5 text-xs">
      <Badge className={DISCOUNT_STATUS[request.status].badge}>{DISCOUNT_STATUS[request.status].label}</Badge>
      <div className="text-slate-500" title={request.reason}>{vnd(request.discount_vnd)}{request.decided_by && ` · ${request.decided_by}`}</div>
    </div>
  )
}

/** Large discounts of the branch: the waiting ones to decide, then the history (contract 2.5). */
export function DiscountRequests({ me, branch }) {
  const [rows, error, reload] = useLoad(() => api('/finance/discount-requests', { params: { branch_id: branch.id } }), [branch.id])
  const [rejecting, setRejecting] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  const manager = can(me, 'discounts.approve')
  const decide = (id, what, note) => run(async () => { await api(`/finance/discount-requests/${id}/${what}`, { method: 'POST', body: { note } }); setRejecting(null); await reload() })
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">Giảm trên {FREE_PCT}% một dòng báo giá cần chủ spa hoặc quản lý duyệt. Danh sách này giữ lại ai xin, lý do và ai quyết định.</p>
      <ErrorBanner error={error || (!rejecting && actionError)} onClose={actionError ? () => setError(null) : undefined} />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr><Th>Khách</Th><Th>Dịch vụ</Th><Th className="text-right">Giá trị</Th><Th className="text-right">Giảm</Th><Th>Lý do</Th><Th>Người xin</Th><Th>Kết quả</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {rows && !rows.length && <tr><Td colSpan={7} className="text-center text-slate-500">Chưa có lần giảm giá nào phải duyệt.</Td></tr>}
            {rows?.map((r) => (
              <tr key={r.id}>
                <Td><a className="font-medium text-indigo-700 hover:underline" href={`#/cashier/${r.customer_id}`}>{r.customer_name}</a><div className="text-xs text-slate-500">{r.plan_title}</div></Td>
                <Td>{r.service_name}</Td>
                <Td className="whitespace-nowrap text-right tabular-nums">{vnd(r.gross_vnd)}</Td>
                <Td className="whitespace-nowrap text-right font-medium tabular-nums">{vnd(r.discount_vnd)}<div className="text-xs font-normal text-slate-500">{String(r.pct).replace('.', ',')}%</div></Td>
                <Td>{r.reason}</Td>
                <Td className="whitespace-nowrap">{r.requested_by}<div className="text-xs text-slate-500">{fmtDateTime(r.requested_at, branch.timezone)}</div></Td>
                <Td>
                  {r.status === 'pending' && manager ? (
                    <span className="flex gap-1">
                      <Button variant="primary" className="!px-2 !py-0.5 text-xs" disabled={busy} onClick={() => decide(r.id, 'approve', null)}>Duyệt</Button>
                      <Button className="!px-2 !py-0.5 text-xs" onClick={() => setRejecting({ id: r.id, name: r.customer_name, note: '' })}>Từ chối</Button>
                    </span>
                  ) : <Badge className={DISCOUNT_STATUS[r.status].badge}>{DISCOUNT_STATUS[r.status].label}</Badge>}
                  {r.decided_by && <div className="text-xs text-slate-500">{r.decided_by}{r.decision_note && `: ${r.decision_note}`}</div>}
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {rejecting && (
        <Modal title={`Không duyệt giảm giá cho ${rejecting.name}`} onClose={() => setRejecting(null)}
               footer={<><Button variant="ghost" onClick={() => setRejecting(null)}>Thôi</Button><Button variant="danger" disabled={busy || !rejecting.note.trim()} onClick={() => decide(rejecting.id, 'reject', rejecting.note.trim())}>Không duyệt</Button></>}>
          <Field label="Lý do"><input className={inputClass} maxLength={500} value={rejecting.note} onChange={(e) => setRejecting({ ...rejecting, note: e.target.value })} /></Field>
          <ErrorBanner error={actionError} />
        </Modal>
      )}
    </div>
  )
}
