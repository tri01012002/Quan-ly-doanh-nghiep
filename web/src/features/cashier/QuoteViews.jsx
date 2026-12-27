import { useState } from 'react'

import { api } from '../../lib/api.js'
import { addDays, fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Phone } from '../../components/guard.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { dmy } from './common.jsx'

/** Where a quote stands for the customer (from the server's quote_state). */
export const QUOTE_STATE = {
  draft: { label: 'Nháp, chưa gửi', badge: 'bg-slate-100 text-slate-700' },
  revised: { label: 'Đã sửa, cần gửi lại', badge: 'bg-amber-50 text-amber-800' },
  waiting: { label: 'Chờ khách quyết định', badge: 'bg-sky-50 text-sky-700' },
  expired: { label: 'Quá hạn báo giá', badge: 'bg-rose-50 text-rose-700' },
  accepted: { label: 'Khách đã chốt', badge: 'bg-emerald-50 text-emerald-700' },
  declined: { label: 'Khách từ chối', badge: 'bg-rose-50 text-rose-700' },
}

/** Send the quote to the customer: its prices are kept as they are now, under a version number. */
export function SendQuoteDialog({ plan, tz, onClose, onSaved }) {
  const today = todayIn(tz)
  const [validUntil, setValidUntil] = useState(addDays(today, 14))
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    onSaved(await api(`/finance/plans/${plan.id}/send`, { method: 'POST', body: { valid_until: validUntil || null } }))
  })
  return (
    <Modal title={`Gửi báo giá «${plan.title}»`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !validUntil} onClick={save}>Gửi bản {plan.version}</Button></>}>
      <p className="text-sm text-slate-600">
        Tổng {vnd(plan.value_vnd)}. Hệ thống giữ lại bản này đúng giá hôm nay: sau này đổi bảng giá hay sửa báo giá, bản đã
        gửi vẫn không đổi (sửa sẽ thành bản {plan.version + 1}, gửi lại). Khách chuyển sang "Cần gọi lại", hẹn gọi vào ngày hết hạn.
      </p>
      <Field label="Hiệu lực đến">
        <input type="date" className={inputClass} min={today} value={validUntil} onChange={(e) => setValidUntil(e.target.value)} />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

/** A version exactly as it was sent or agreed, printable. */
export function QuoteVersionDialog({ planId, version, tz, onClose }) {
  const [data, error] = useLoad(() => api(`/finance/plans/${planId}/versions/${version}`), [planId, version])
  return (
    <Modal wide title={`Báo giá bản ${version}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Đóng</Button>
             <Button variant="primary" disabled={!data} onClick={() => window.print()}>In báo giá</Button></>}>
      <ErrorBanner error={error} />
      {data && (
        <div className="print-area space-y-3 text-sm text-slate-900">
          <div className="text-center">
            <div className="font-semibold">{data.spa_name}</div>
            <div className="text-xs text-slate-600">{data.branch_name}{data.branch_address && ` · ${data.branch_address}`}{data.branch_phone && ` · ${data.branch_phone}`}</div>
            <div className="mt-3 text-base font-bold uppercase">Báo giá dịch vụ</div>
            <div className="text-xs text-slate-600">
              {data.title} · bản {data.version} · {data.reason === 'sent' ? 'gửi' : 'chốt'} lúc {fmtDateTime(data.created_at, tz)}
              {data.created_by && ` bởi ${data.created_by}`}
            </div>
          </div>
          <div>Khách hàng: <b>{data.customer_name}</b>{data.customer_phone && ` · ${data.customer_phone}`}</div>
          <table className="w-full text-sm">
            <thead><tr><Th>Dịch vụ</Th><Th className="text-right">SL</Th><Th className="text-right">Đơn giá</Th><Th className="text-right">Giảm</Th><Th className="text-right">Thành tiền</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {data.lines.map((l, i) => (
                <tr key={i}>
                  <Td>{l.service_name}{(l.description || l.tooth) && <div className="text-xs text-slate-500">{[l.tooth && `Răng ${l.tooth}`, l.description].filter(Boolean).join(' · ')}</div>}</Td>
                  <Td className="text-right tabular-nums">{l.quantity}</Td>
                  <Td className="text-right tabular-nums">{vnd(l.unit_price_vnd)}</Td>
                  <Td className="text-right tabular-nums">{l.discount_vnd ? vnd(l.discount_vnd) : '–'}</Td>
                  <Td className="text-right font-medium tabular-nums">{vnd(l.amount_vnd)}</Td>
                </tr>
              ))}
            </tbody>
            <tfoot><tr><Td className="font-semibold" colSpan={4}>Tổng cộng</Td><Td className="text-right text-base font-semibold tabular-nums">{vnd(data.total_vnd)}</Td></tr></tfoot>
          </table>
          {data.valid_until && <p>Báo giá có hiệu lực đến hết ngày {dmy(data.valid_until)}.</p>}
          {data.note && <p className="text-slate-600">{data.note}</p>}
          {data.current_version !== data.version && (
            <p className="text-xs text-amber-700 print:hidden">Báo giá này đã có bản mới hơn (bản {data.current_version}).</p>
          )}
        </div>
      )}
    </Modal>
  )
}

const FILTERS = [['', 'Tất cả'], ['waiting', 'Chờ khách'], ['expired', 'Quá hạn'], ['revised', 'Cần gửi lại'],
  ['draft', 'Nháp'], ['accepted', 'Đã chốt'], ['declined', 'Từ chối']]

/** Quotes of the branch for follow-up: who has not decided, since when, until when. */
export function Quotes({ branch }) {
  const [state, setState] = useState('')
  const [rows, error] = useLoad(() => api('/finance/quotes', { params: { branch_id: branch.id } }), [branch.id])
  const tz = branch.timezone
  const shown = (rows || []).filter((r) => !state || r.state === state)
  const count = (key) => (rows || []).filter((r) => r.state === key).length
  const waitingValue = (rows || []).filter((r) => ['waiting', 'expired'].includes(r.state)).reduce((s, r) => s + r.value_vnd, 0)
  return (
    <div className="space-y-3">
      <ErrorBanner error={error} />
      {rows && (
        <p className="text-sm text-slate-600">
          {count('waiting') + count('expired')} báo giá đang chờ khách quyết định, tổng {vnd(waitingValue)}
          {count('expired') > 0 && <span className="text-rose-700"> · {count('expired')} đã quá hạn, nên gọi lại</span>}.
          Báo giá 90 ngày gần đây và mọi báo giá chưa đóng.
        </p>
      )}
      <div className="flex flex-wrap gap-1.5">
        {FILTERS.map(([key, label]) => (
          <button key={key} type="button" onClick={() => setState(key)}
                  className={`rounded-full border px-3 py-1 text-xs ${state === key ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'}`}>
            {label}{key && rows ? ` ${count(key)}` : ''}
          </button>
        ))}
      </div>
      {rows && (shown.length === 0 ? <Card className="p-4 text-sm text-slate-500">Không có báo giá nào.</Card> : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><Th>Khách</Th><Th>Báo giá</Th><Th className="text-right">Giá trị</Th><Th>Trạng thái</Th><Th>Gửi</Th><Th>Hiệu lực đến</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {shown.map((r) => (
                <tr key={r.id}>
                  <Td>
                    <a className="font-medium text-indigo-700 hover:underline" href={`#/cashier/${r.customer_id}`}>{r.customer_name}</a>
                    <div className="text-xs text-slate-500"><Phone id={r.customer_id} phone={r.customer_phone} /></div>
                  </Td>
                  <Td>{r.title}<div className="text-xs text-slate-500">Bản {r.version}{r.created_by && ` · lập bởi ${r.created_by}`}</div></Td>
                  <Td className="text-right font-medium tabular-nums">{vnd(r.value_vnd)}</Td>
                  <Td>
                    <Badge className={QUOTE_STATE[r.state].badge}>{QUOTE_STATE[r.state].label}</Badge>
                    {r.cancel_reason && <div className="text-xs text-slate-500">{r.cancel_reason}</div>}
                  </Td>
                  <Td className="whitespace-nowrap">
                    {r.sent_at ? fmtDateTime(r.sent_at, tz) : '–'}
                    {r.days_waiting != null && <div className="text-xs text-slate-500">{r.days_waiting ? `chờ ${r.days_waiting} ngày` : 'gửi hôm nay'}</div>}
                  </Td>
                  <Td className={`whitespace-nowrap ${r.state === 'expired' ? 'font-medium text-rose-700' : ''}`}>{r.valid_until ? dmy(r.valid_until) : '–'}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ))}
    </div>
  )
}
