import { useState } from 'react'

import { api } from '../../lib/api.js'
import { addDays, fmtDateTime, fmtTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Phone } from '../../components/guard.jsx'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { CustomerPicker } from '../calendar/NewBookingDialog.jsx'
import {
  canPlan, dmy, isCashier, ITEM_STATUS, METHODS, MoneyInput, PLAN_STATUS, recordsRevenue, Tile,
} from './common.jsx'
import { RecordServiceDialog } from './RecordService.jsx'
import { BookingStaff } from '../calendar/BookingStaff.jsx'
import { BuyerDialog, PaymentDialog, ReceiptDialog, VoidDialog } from './PaymentDialogs.jsx'
import { DiscountDialog, DiscountNote, DiscountRequests } from './Discounts.jsx'
import { InstallmentsDialog, ItemDoneDialog, PlanDialog, SellPackageDialog } from './PlanDialogs.jsx'
import { QUOTE_STATE, QuoteVersionDialog, Quotes, SendQuoteDialog } from './QuoteViews.jsx'
import { Receivables } from './Receivables.jsx'
import { RevenueReports } from './RevenueReports.jsx'
import { PeriodLock } from './PeriodLock.jsx'
import { canAny, can } from '../../lib/labels.js'
import { RefundRequestTable, Refunds, useRefundDecision } from './RefundViews.jsx'
import { ExpenseDialog } from '../stock/ExpenseDialog.jsx'
import { LabOrderDialog } from '../stock/StockDialogs.jsx'
import { CustomerInvoiceDialog } from '../invoices/InvoiceDialogs.jsx'
import { LAB_STATUS, qty } from '../stock/common.js'

// Each view and who opens it (Excel nghiệp vụ kế toán, Phân quyền): thu tiền "payments.collect", báo cáo
// "reports.accounting", hoàn tiền "refunds.request" / "refunds.approve", khóa sổ "books.lock".
const reports = (me) => can(me, 'reports.accounting')
const refunds = (me) => canAny(me, 'refunds.request', 'refunds.approve') // Thu ngân: Hoàn tiền "Không"
const VIEWS = [
  ['today', 'Hôm nay', (me) => can(me, 'payments.view')], ['drawer', 'Chốt két', (me) => canAny(me, 'payments.view', 'payments.close_drawer')], ['debts', 'Công nợ', (me) => canAny(me, 'debts.view', 'payments.collect')],
  ['quotes', 'Báo giá', (me) => can(me, 'customer_services.view')], ['discounts', 'Giảm giá', (me) => canAny(me, 'discounts.approve', 'reports.accounting')], ['refunds', 'Hoàn tiền', refunds],
  ['receivables', 'Phải thu', reports], ['revenue', 'Báo cáo doanh thu', reports], ['customer', 'Khách & kế hoạch'],
  ['period', 'Khóa sổ', (me) => canAny(me, 'books.view', 'books.lock')],
]
const go = (view, customerId) => {
  window.location.hash = customerId ? `#/cashier/${customerId}` : `#/cashier?view=${view}`
}

export default function CashierPage({ me, branch, branches = [], customerId, view: routeView }) {
  const cashier = isCashier(me)
  const views = VIEWS.filter(([, , allowed]) => !allowed || allowed(me))
  const accounts = views.length > 1 // sees more than one customer's plans: the money desk
  const view = customerId || !accounts ? 'customer'
    : views.some(([k]) => k === routeView) ? routeView : views[0][0]
  const [paying, setPaying] = useState(false)
  const [receipt, setReceipt] = useState(null)
  const [tick, setTick] = useState(0)
  const refresh = () => setTick((t) => t + 1)

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">{accounts ? 'Thu ngân' : 'Kế hoạch điều trị'}</h1>
          {accounts && (
            <nav className="flex max-w-full overflow-x-auto rounded-lg border border-slate-200 bg-white p-0.5 text-sm" aria-label="Phần thu ngân">
              {views.map(([key, label]) => (
                <button key={key} type="button" onClick={() => go(key)} aria-current={view === key ? 'page' : undefined}
                        className={`whitespace-nowrap rounded-md px-3 py-1 ${view === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
                  {label}
                </button>
              ))}
            </nav>
          )}
          {cashier && <Button variant="primary" onClick={() => setPaying(true)}>+ Thu tiền</Button>}
        </div>
        {view === 'today' && <Today key={tick} me={me} branch={branch} onReceipt={setReceipt} />}
        {view === 'drawer' && <Drawer key={tick} me={me} branch={branch} onReceipt={setReceipt} />}
        {view === 'debts' && <Debts key={tick} branch={branch} />}
        {view === 'quotes' && <Quotes key={tick} branch={branch} />}
        {view === 'discounts' && <DiscountRequests key={tick} me={me} branch={branch} />}
        {view === 'refunds' && <Refunds key={tick} me={me} branch={branch} onReceipt={setReceipt} />}
        {view === 'receivables' && can(me, 'reports.accounting') && <Receivables key={tick} me={me} branch={branch} branches={branches} />}
        {view === 'revenue' && can(me, 'reports.accounting') && <RevenueReports me={me} branch={branch} />}
        {view === 'period' && (canAny(me, 'books.view', 'books.lock')) && <PeriodLock me={me} />}
        {view === 'customer' && <CustomerView key={`${customerId}-${tick}`} me={me} branch={branch} customerId={customerId}
                                              onReceipt={setReceipt} />}
      </div>
      {paying && (
        <PaymentDialog branch={branch} onClose={() => setPaying(false)}
                       onSaved={(r) => { setPaying(false); setReceipt(r); refresh() }} />
      )}
      {receipt && <ReceiptDialog receipt={receipt} tz={branch.timezone} onClose={() => setReceipt(null)} />}
    </div>
  )
}

// ---------------------------------------------------------------- today

function Today({ me, branch, onReceipt }) {
  const [day, setDay] = useState(todayIn(branch.timezone))
  const [data, error, reload] = useLoad(() => api('/finance/day', { params: { branch_id: branch.id, day } }), [branch.id, day], LIVE)
  const [voiding, setVoiding] = useState(null)
  const { error: actError, run } = useAction()
  const confirm = (p) => run(async () => { await api(`/finance/payments/${p.id}/confirm`, { method: 'POST' }); reload() })
  const open = (p) => run(async () => onReceipt(await api(`/finance/payments/${p.id}/receipt`)))
  const manager = can(me, 'payments.void')

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <Button onClick={() => setDay(addDays(day, -1))} aria-label="Ngày trước">‹</Button>
        <input type="date" className={`${inputClass} w-44`} value={day} onChange={(e) => e.target.value && setDay(e.target.value)} aria-label="Ngày" />
        <Button onClick={() => setDay(addDays(day, 1))} aria-label="Ngày sau">›</Button>
      </div>
      <ErrorBanner error={error || actError} />
      {data && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Tile label="Tiền thu thực tế" value={vnd(data.collected_vnd)}
                  sub={`${data.receipts} phiếu thu${data.refunds_vnd ? `, hoàn ${vnd(data.refunds_vnd)}` : ''}${data.voided ? `, ${data.voided} phiếu hủy` : ''}`} />
            <Tile label="Dịch vụ đã làm" value={vnd(data.work_done_vnd)}
                  sub={`Lịch hẹn ${vnd(data.work_bookings_vnd)} · kế hoạch ${vnd(data.work_plans_vnd)}`} />
            <Tile label="Chênh lệch" value={vnd(data.collected_vnd - data.work_done_vnd)}
                  sub={data.collected_vnd >= data.work_done_vnd ? 'Thu nhiều hơn làm: khách trả trước, trả nợ cũ' : 'Làm nhiều hơn thu: khách còn nợ'} />
            <Tile label="Chưa đối soát" value={data.unconfirmed} tone={data.unconfirmed ? 'text-amber-700' : ''}
                  sub="chuyển khoản / thẻ / ví chưa thấy trong sao kê" />
          </div>
          <Card className="p-3">
            <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
              {Object.entries(METHODS).map(([k, label]) => (
                <span key={k}><span className="text-slate-500">{label}</span> <span className="font-medium tabular-nums">{vnd(data.by_method[k])}</span></span>
              ))}
              {data.expenses_vnd > 0 && (
                <a href="#/stock?view=expenses" className="ml-auto text-slate-500 hover:underline">Chi trong ngày <span className="font-medium tabular-nums text-slate-900">{vnd(data.expenses_vnd)}</span></a>
              )}
            </div>
          </Card>
          <PaymentTable payments={data.payments} tz={branch.timezone} manager={manager} onOpen={open} onConfirm={confirm}
                        onVoid={setVoiding} />
        </>
      )}
      {voiding && <VoidDialog payment={voiding} onClose={() => setVoiding(null)} onDone={() => { setVoiding(null); reload() }} />}
    </div>
  )
}

function PaymentTable({ payments, tz, manager, onOpen, onConfirm, onVoid, empty = 'Chưa có phiếu nào.' }) {
  if (!payments.length) return <Card className="p-4 text-sm text-slate-500">{empty}</Card>
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr><Th>Giờ</Th><Th>Số phiếu</Th><Th>Khách</Th><Th>Hình thức</Th><Th className="text-right">Số tiền</Th><Th>Người thu</Th><Th /></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {payments.map((p) => (
            <tr key={p.id} className={p.voided_at ? 'text-slate-400 line-through decoration-slate-300' : ''}>
              <Td className="whitespace-nowrap">{fmtTime(p.received_at, tz)}</Td>
              <Td className="whitespace-nowrap font-mono text-xs">{p.receipt_no}</Td>
              <Td>
                <a className="text-indigo-700 hover:underline" href={`#/cashier/${p.customer_id}`}>{p.customer_name}</a>
                {p.plan_title && <div className="text-xs text-slate-500">{p.plan_title}</div>}
              </Td>
              <Td className="whitespace-nowrap">{METHODS[p.method]}{p.reference && <div className="text-xs text-slate-500">{p.reference}</div>}</Td>
              <Td className={`whitespace-nowrap text-right font-medium tabular-nums ${p.kind === 'refund' ? 'text-rose-700' : ''}`}>
                {p.kind === 'refund' ? '−' : ''}{vnd(p.amount_vnd)}
              </Td>
              <Td className="whitespace-nowrap">{p.received_by}</Td>
              <Td className="whitespace-nowrap text-right no-underline">
                <span className="inline-flex items-center gap-1">
                  {p.voided_at ? <Badge className="bg-rose-50 text-rose-700">Đã hủy</Badge> : (
                    <>
                      {p.method !== 'cash' && (p.confirmed_at
                        ? <Badge className="bg-emerald-50 text-emerald-700">Đã đối soát</Badge>
                        : <Button className="!px-2 !py-0.5 text-xs" onClick={() => onConfirm(p)} title="Đã thấy trong sao kê">Đối soát</Button>)}
                      <Button className="!px-2 !py-0.5 text-xs" onClick={() => onOpen(p)}>Phiếu</Button>
                      {manager && !p.closed && <Button variant="danger" className="!px-2 !py-0.5 text-xs" onClick={() => onVoid(p)}>Hủy</Button>}
                    </>
                  )}
                </span>
              </Td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

// ---------------------------------------------------------------- drawer

function Drawer({ me, branch, onReceipt }) {
  const [history, historyError, reloadHistory] = useLoad(() => api('/finance/closings', { params: { branch_id: branch.id } }), [branch.id], LIVE)
  const [counted, setCounted] = useState(0)
  const [kept, setKept] = useState(0)
  const [note, setNote] = useState('')
  // Kept still while someone counts: the amounts they compare with must not change under them.
  const [data, error, reload] = useLoad(() => api('/finance/drawer', { params: { branch_id: branch.id } }), [branch.id],
    counted || kept || note ? {} : LIVE)
  const [done, setDone] = useState(null)
  const [voiding, setVoiding] = useState(null)
  const [spending, setSpending] = useState(false)
  const { busy, error: actError, run } = useAction()
  const open = (p) => run(async () => onReceipt(await api(`/finance/payments/${p.id}/receipt`)))
  const tz = branch.timezone
  const diff = data ? counted - data.expected_cash_vnd : 0
  const confirm = (p) => run(async () => { await api(`/finance/payments/${p.id}/confirm`, { method: 'POST' }); reload() })

  const close = () => run(async () => {
    const closing = await api('/finance/drawer/close', {
      method: 'POST',
      body: { branch_id: branch.id, counted_cash_vnd: counted, kept_cash_vnd: kept, note: note.trim() || null,
        payment_count: data.payments.length, expense_count: (data.expenses || []).length },
    })
    setDone(closing)
    setNote('')
    reload()
    reloadHistory()
  })

  return (
    <div className="space-y-4">
      <ErrorBanner error={error || historyError} />
      {done && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800" role="status">
          Đã chốt két lúc {fmtDateTime(done.closed_at, tz)}: nộp {vnd(done.handed_over_vnd)}, để lại {vnd(done.kept_cash_vnd)}
          {done.difference_vnd !== 0 && ` (lệch ${done.difference_vnd > 0 ? '+' : '−'}${vnd(Math.abs(done.difference_vnd))})`}.
        </div>
      )}
      {data && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="min-w-0 space-y-4">
            <Card className="p-4">
              <h2 className="text-sm font-medium text-slate-700">
                Tiền mặt {data.since ? `từ lần chốt ${fmtDateTime(data.since, tz)}` : '(chưa chốt lần nào)'}
              </h2>
              <dl className="mt-2 divide-y divide-slate-100 text-sm">
                <Money label="Tiền để lại két từ lần trước" value={data.opening_cash_vnd} />
                <Money label="Thu tiền mặt" value={data.cash_in_vnd} sign="+" />
                <Money label="Hoàn tiền mặt cho khách" value={data.cash_out_vnd} sign="−" />
                <Money label="Chi tiền mặt từ két" value={data.cash_expenses_vnd} sign="−" />
                <Money label="Két phải có" value={data.expected_cash_vnd} strong />
              </dl>
              {(data.expenses || []).length > 0 && (
                <ul className="mt-2 space-y-0.5 text-xs text-slate-500">
                  {(data.expenses || []).map((e) => (
                    <li key={e.id}>{e.voucher_no} · {fmtTime(e.paid_at, tz)} · {e.description} · {vnd(e.amount_vnd)} · {e.recorded_by}</li>
                  ))}
                </ul>
              )}
              <Button className="mt-2 !px-2 !py-0.5 text-xs" onClick={() => setSpending(true)}>Chi tiền mặt từ két</Button>
            </Card>
            <Card className="p-4">
              <h2 className="text-sm font-medium text-slate-700">Không phải tiền mặt: đối chiếu với sao kê</h2>
              <div className="mt-2 flex flex-wrap gap-x-6 text-sm">
                <span>Chuyển khoản <b className="tabular-nums">{vnd(data.transfer_vnd)}</b></span>
                <span>Thẻ <b className="tabular-nums">{vnd(data.card_vnd)}</b></span>
                <span>Ví <b className="tabular-nums">{vnd(data.ewallet_vnd)}</b></span>
                {data.unconfirmed_count > 0 && <span className="text-amber-700">{data.unconfirmed_count} khoản chưa đối soát</span>}
              </div>
            </Card>
            <PaymentTable payments={[...data.payments].reverse()} tz={tz} manager={can(me, 'payments.void')}
                          onOpen={open} onConfirm={confirm} onVoid={setVoiding} empty="Chưa có phiếu nào từ lần chốt trước." />
          </div>
          <Card className="h-fit space-y-3 p-4">
            <h2 className="font-medium text-slate-900">Chốt két</h2>
            <Field label="Tiền mặt đếm được"><MoneyInput value={counted} onChange={setCounted} id="counted" /></Field>
            {counted > 0 || data.expected_cash_vnd === 0 ? (
              <p className={`text-sm ${diff === 0 ? 'text-emerald-700' : 'text-rose-700'}`}>
                {diff === 0 ? 'Khớp với số két phải có.' : `${diff > 0 ? 'Thừa' : 'Thiếu'} ${vnd(Math.abs(diff))} so với ${vnd(data.expected_cash_vnd)}.`}
              </p>
            ) : <p className="text-sm text-slate-500">Đếm tiền trong két rồi nhập số; hệ thống so với {vnd(data.expected_cash_vnd)}.</p>}
            <Field label="Để lại két (tiền lẻ cho ca sau)"><MoneyInput value={kept} onChange={setKept} id="kept" /></Field>
            <p className="text-sm text-slate-600">Nộp lại chủ / quản lý: <b>{vnd(Math.max(counted - kept, 0))}</b></p>
            <Field label={diff === 0 ? 'Ghi chú' : 'Lý do lệch (bắt buộc)'}>
              <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
            </Field>
            <ErrorBanner error={actError} />
            <Button variant="primary" className="w-full" disabled={busy || (diff !== 0 && !note.trim()) || kept > counted} onClick={close}>
              Chốt két · {data.payments.length} phiếu{(data.expenses || []).length > 0 && `, ${(data.expenses || []).length} phiếu chi`}
            </Button>
            <p className="text-xs text-slate-500">Sau khi chốt, phiếu trong két không hủy được nữa; sai thì làm phiếu hoàn tiền.</p>
          </Card>
        </div>
      )}
      {voiding && <VoidDialog payment={voiding} onClose={() => setVoiding(null)} onDone={() => { setVoiding(null); reload() }} />}
      {spending && (
        <ExpenseDialog me={me} branch={branch} preset={{ title: 'Chi tiền mặt từ két', method: 'cash', cashOnly: true }}
                       onClose={() => setSpending(false)} onSaved={() => { setSpending(false); reload() }} />
      )}
      {history && history.length > 0 && (
        <Card className="overflow-x-auto">
          <div className="px-4 py-2 text-sm font-medium text-slate-700">Các lần chốt</div>
          <table className="w-full text-sm">
            <thead><tr><Th>Lúc</Th><Th>Người chốt</Th><Th className="text-right">Phải có</Th><Th className="text-right">Đếm được</Th><Th className="text-right">Lệch</Th><Th className="text-right">Nộp lại</Th><Th className="text-right">Không tiền mặt</Th><Th>Ghi chú</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {history.map((c) => (
                <tr key={c.id}>
                  <Td className="whitespace-nowrap">{fmtDateTime(c.closed_at, tz)}</Td>
                  <Td>{c.closed_by}</Td>
                  <Td className="text-right tabular-nums">{vnd(c.expected_cash_vnd)}</Td>
                  <Td className="text-right tabular-nums">{vnd(c.counted_cash_vnd)}</Td>
                  <Td className={`text-right tabular-nums ${c.difference_vnd ? 'font-medium text-rose-700' : 'text-slate-400'}`}>
                    {c.difference_vnd ? `${c.difference_vnd > 0 ? '+' : '−'}${vnd(Math.abs(c.difference_vnd))}` : '0'}
                  </Td>
                  <Td className="text-right tabular-nums">{vnd(c.handed_over_vnd)}</Td>
                  <Td className="text-right tabular-nums">{vnd(c.transfer_vnd + c.card_vnd + c.ewallet_vnd)}
                    {c.unconfirmed_count > 0 && <div className="text-xs text-amber-700">{c.unconfirmed_count} chưa đối soát</div>}</Td>
                  <Td className="text-slate-600">{c.note}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  )
}

function Money({ label, value, sign = '', strong = false }) {
  return (
    <div className={`flex justify-between py-1.5 ${strong ? 'font-semibold text-slate-900' : ''}`}>
      <dt className={strong ? '' : 'text-slate-600'}>{label}</dt>
      <dd className="tabular-nums">{sign && value ? `${sign} ` : ''}{vnd(value)}</dd>
    </div>
  )
}

// ---------------------------------------------------------------- debts

function Debts({ branch }) {
  const [data, error] = useLoad(() => api('/finance/debts', { params: { branch_id: branch.id } }), [branch.id], LIVE)
  return (
    <div className="space-y-4">
      <ErrorBanner error={error} />
      {data && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <Tile label="Khách còn nợ" value={vnd(data.owed_vnd)} sub={`${data.owing.length} khách`} />
            <Tile label="Quá hạn" value={vnd(data.overdue_vnd)} tone={data.overdue_vnd ? 'text-rose-700' : ''}
                  sub={`${data.overdue_customers} khách trễ kỳ trả góp`} />
            <Tile label="Khách trả trước" value={vnd(data.credit_vnd)} sub={`${data.credit.length} khách, chưa dùng hết`} />
          </div>
          <DebtTable rows={data.owing} empty="Không khách nào còn nợ." />
          {data.credit.length > 0 && (
            <>
              <h2 className="pt-2 text-sm font-medium text-slate-700">Khách trả trước (đặt cọc, trả trước kế hoạch)</h2>
              <DebtTable rows={data.credit} credit />
            </>
          )}
        </>
      )}
    </div>
  )
}

function DebtTable({ rows, credit = false, empty }) {
  if (!rows.length) return <Card className="p-4 text-sm text-slate-500">{empty}</Card>
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr><Th>Khách</Th><Th>Điện thoại</Th><Th className="text-right">{credit ? 'Trả trước' : 'Còn nợ'}</Th>
          {!credit && <><Th className="text-right">Quá hạn</Th><Th>Kỳ tới</Th></>}<Th>Lần trả gần nhất</Th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r) => (
            <tr key={r.customer_id}>
              <Td><a className="font-medium text-indigo-700 hover:underline" href={`#/cashier/${r.customer_id}`}>{r.full_name}</a></Td>
              <Td><Phone id={r.customer_id} phone={r.phone} /></Td>
              <Td className="text-right font-medium tabular-nums">{vnd(Math.abs(r.balance_vnd))}</Td>
              {!credit && (
                <>
                  <Td className={`text-right tabular-nums ${r.overdue_vnd ? 'font-medium text-rose-700' : 'text-slate-400'}`}>{r.overdue_vnd ? vnd(r.overdue_vnd) : '–'}</Td>
                  <Td className="whitespace-nowrap">{r.next_due ? `${dmy(r.next_due.day)} · ${vnd(r.next_due.amount_vnd)}` : '–'}</Td>
                </>
              )}
              <Td className="whitespace-nowrap">{r.last_payment_at ? dmy(r.last_payment_at.slice(0, 10)) : 'Chưa trả lần nào'}</Td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

// ---------------------------------------------------------------- customer account and plans

function CustomerView({ me, branch, customerId, onReceipt }) {
  const [picked, setPicked] = useState(null)
  if (!customerId) {
    return (
      <Card className="max-w-xl space-y-3 p-4">
        <p className="text-sm text-slate-600">Tìm khách để xem kế hoạch điều trị, tiền đã trả, còn nợ, lịch trả góp.</p>
        <CustomerPicker value={picked} desk={isCashier(me)} onChange={(c) => { setPicked(c); if (c) go('customer', c.id) }} />
      </Card>
    )
  }
  return <Account me={me} branch={branch} customerId={customerId} onReceipt={onReceipt} />
}

/** Implants placed (lot / serial) and lab work for this patient. */
function ClinicalExtras({ branch, customer, planner }) {
  const [materials] = useLoad(() => api(`/customers/${customer.id}/materials`).catch(() => []), [customer.id])
  const [labs, , reloadLabs] = useLoad(() => api('/lab-orders', { params: { branch_id: branch.id, customer_id: customer.id, open_only: false } })
    .catch(() => []), [customer.id, branch.id])
  const [suppliers] = useLoad(() => api('/suppliers').catch(() => []), [])
  const [sending, setSending] = useState(false)
  const tz = branch.timezone
  if (!materials || !labs) return null
  if (!materials.length && !labs.length && !planner) return null
  return (
    <Card className="space-y-2 p-4">
      <div className="flex items-center">
        <span className="mr-auto text-sm font-medium text-slate-700">Implant, vật tư theo seri và labo</span>
        {planner && <Button className="!px-2 !py-0.5 text-xs" onClick={() => setSending(true)}>+ Gửi labo</Button>}
      </div>
      {materials.length === 0 && labs.length === 0 && <p className="text-sm text-slate-500">Chưa có.</p>}
      {materials.map((m, i) => (
        <div key={i} className="text-sm">
          {m.material} <span className="font-mono text-xs">{m.lot_no || '(không số)'}</span> · {qty(m.quantity)} {m.unit}
          <span className="text-slate-500"> · {fmtDateTime(m.at, tz)}{m.service_name && ` · ${m.service_name}`}</span>
        </div>
      ))}
      {labs.map((o) => (
        <div key={o.id} className="flex flex-wrap items-center gap-2 text-sm">
          <Badge className={LAB_STATUS[o.status].badge}>{LAB_STATUS[o.status].label}</Badge>
          <span>{o.description}{o.tooth && ` · răng ${o.tooth}`}</span>
          <span className={o.overdue ? 'text-rose-700' : 'text-slate-500'}>{o.supplier_name} · hẹn {dmy(o.due_day)}{o.overdue && ' (trễ)'}</span>
        </div>
      ))}
      {sending && (
        <LabOrderDialog branch={branch} customer={customer} labs={(suppliers || []).filter((s) => s.kind === 'lab')}
                        onClose={() => setSending(false)} onSaved={() => { setSending(false); reloadLabs() }} />
      )}
    </Card>
  )
}

function Account({ me, branch, customerId, onReceipt }) {
  const [data, error, reload] = useLoad(() => api(`/finance/customers/${customerId}`), [customerId])
  const [dialog, setDialog] = useState(null)
  const { error: actError, run } = useAction()
  const tz = branch.timezone
  const cashier = isCashier(me)
  const planner = canPlan(me) // writes quotes and plans
  const doer = can(me, 'sessions.complete') // marks a line done
  const recorder = recordsRevenue(me) // records a service done, and who took part
  const manager = can(me, 'payments.void')
  const close = () => setDialog(null)
  const saved = () => { setDialog(null); reload() }
  const act = (path, body) => run(async () => { await api(path, { method: 'POST', body }); reload() })
  const paid = (r) => { setDialog(null); onReceipt(r); reload() }
  const decision = useRefundDecision({ onApproved: (r) => { reload(); onReceipt(r) }, onChanged: reload })

  if (error) return <ErrorBanner error={error} />
  if (!data) return null
  const c = data.customer
  const visits = data.history.filter((h) => h.type === 'visit').map((h) => ({ ...h, when: fmtDateTime(h.at, tz) }))

  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-center gap-4 p-4">
        <div className="mr-auto">
          <a href="#/cashier?view=customer" className="text-xs text-indigo-600 hover:underline">← Tìm khách khác</a>
          <div className="text-lg font-semibold text-slate-900">{c.full_name}</div>
          {c.phone && <div className="text-sm text-slate-500">{c.phone}</div>}
        </div>
        <div className="text-right">
          <div className="text-xs uppercase tracking-wide text-slate-500">{data.balance_vnd >= 0 ? 'Còn nợ' : 'Trả trước'}</div>
          <div className={`text-2xl font-semibold tabular-nums ${data.balance_vnd > 0 ? 'text-rose-700' : 'text-slate-900'}`}>{vnd(Math.abs(data.balance_vnd))}</div>
          <div className="text-xs text-slate-500">Đã làm {vnd(data.charged_vnd)} · đã trả {vnd(data.paid_vnd)}{data.overdue_vnd > 0 && <span className="text-rose-700"> · quá hạn {vnd(data.overdue_vnd)}</span>}</div>
        </div>
        <div className="flex flex-wrap gap-2">
          {cashier && <Button variant="primary" onClick={() => setDialog({ type: 'pay' })}>Thu tiền</Button>}
          {can(me, 'refunds.request') && data.paid_vnd > 0 && <Button variant="danger" onClick={() => setDialog({ type: 'refund' })}>Đề nghị hoàn tiền</Button>}
          {recorder && <Button onClick={() => setDialog({ type: 'record' })}>+ Ghi nhận dịch vụ</Button>}
          {can(me, 'packages.sell') && <Button onClick={() => setDialog({ type: 'package' })}>+ Bán gói</Button>}
          {planner && <Button onClick={() => setDialog({ type: 'plan' })}>{doer ? '+ Kế hoạch điều trị' : '+ Báo giá / giao dịch'}</Button>}
          {cashier && can(me, 'invoices.create') && <Button onClick={() => setDialog({ type: 'invoice' })}>Xuất hóa đơn</Button>}
          {cashier && <Button onClick={() => setDialog({ type: 'buyer' })}>Thông tin hóa đơn</Button>}
        </div>
      </Card>
      <ErrorBanner error={actError} />
      {data.refund_requests.length > 0 && (
        <Card className="overflow-x-auto border-amber-200">
          <div className="px-4 py-2 text-sm font-medium text-amber-800">Đề nghị hoàn tiền đang chờ duyệt</div>
          <RefundRequestTable rows={data.refund_requests} tz={tz} showCustomer={false}
                              onApprove={decision.startApprove} onReject={decision.startReject} />
        </Card>
      )}
      {decision.dialogs}

      {data.plans.map((p) => (
        <PlanCard key={p.id} plan={p} tz={tz} me={me} cashier={cashier} planner={planner} doer={doer} recorder={recorder}
                  onAccept={() => act(`/finance/plans/${p.id}/accept`)}
                  onSend={() => setDialog({ type: 'send', plan: p })}
                  onVersion={(v) => setDialog({ type: 'version', plan: p, version: v })}
                  onCancel={() => setDialog({ type: 'cancel', plan: p })}
                  onSchedule={() => setDialog({ type: 'schedule', plan: p })}
                  onPay={() => setDialog({ type: 'pay', planId: p.id })}
                  onDone={(item) => setDialog({ type: 'done', item })}
                  onRecord={(item) => setDialog({ type: 'record', item })}
                  onDiscount={(item) => setDialog({ type: 'discount', item })}
                  onCancelItem={(item) => act(`/finance/plan-items/${item.id}/cancel`)}
                  onUndo={(item) => act(`/finance/plan-items/${item.id}/undo`)}
                  onExtend={() => setDialog({ type: 'expiry', plan: p })} />
      ))}

      <ClinicalExtras branch={branch} customer={c} planner={can(me, 'labo.add')} />

      <Card className="overflow-x-auto">
        <div className="px-4 py-2 text-sm font-medium text-slate-700">Lịch sử tiền</div>
        {data.history.length === 0 ? <p className="px-4 pb-4 text-sm text-slate-500">Chưa có gì.</p> : (
          <table className="w-full text-sm">
            <thead><tr><Th>Lúc</Th><Th>Nội dung</Th><Th className="text-right">Phải trả</Th><Th className="text-right">Đã trả</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {data.history.map((h, i) => {
                const money = h.type === 'payment' || h.type === 'refund'
                return (
                  <tr key={i} className={h.voided_at ? 'text-slate-400 line-through' : ''}>
                    <Td className="whitespace-nowrap">{fmtDateTime(h.at, tz)}</Td>
                    <Td>
                      {money ? `${h.type === 'refund' ? 'Hoàn tiền' : 'Thu tiền'} · ${METHODS[h.method]} · ${h.receipt_no}` : h.description}
                      <div className="text-xs text-slate-500">
                        {h.type === 'visit' && `Lượt hẹn · ${h.employee_name}`}
                        {h.type === 'plan_work' && `Kế hoạch: ${h.plan_title}`}
                        {money && h.plan_title && `Cho: ${h.plan_title}`}
                        {h.voided_at && ` Đã hủy: ${h.void_reason}`}
                      </div>
                    </Td>
                    <Td className="text-right tabular-nums">{money ? '' : vnd(h.amount_vnd)}</Td>
                    <Td className={`text-right tabular-nums ${h.type === 'refund' ? 'text-rose-700' : ''}`}>
                      {money ? `${h.type === 'refund' ? '−' : ''}${vnd(h.amount_vnd)}` : ''}
                    </Td>
                    <Td className="text-right">
                      {money && cashier && <Button className="!px-2 !py-0.5 text-xs no-underline"
                        onClick={() => run(async () => onReceipt(await api(`/finance/payments/${h.id}/receipt`)))}>Phiếu</Button>}
                      {!money && h.booking_id && (recorder || can(me, 'reports.accounting')) && (
                        <Button className="!px-2 !py-0.5 text-xs no-underline" title="Nhân viên tham gia (tư vấn, thực hiện, giới thiệu, phụ tá, CTV)"
                                onClick={() => setDialog({ type: 'staff', bookingId: h.booking_id, title: h.description })}>Nhân viên</Button>
                      )}
                    </Td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        )}
      </Card>

      {dialog?.type === 'pay' && <PaymentDialog branch={branch} customer={c} plans={data.plans} defaultPlanId={dialog.planId}
                                                onClose={close} onSaved={paid} />}
      {dialog?.type === 'refund' && <PaymentDialog refund branch={branch} customer={c} plans={data.plans} onClose={close} onSaved={saved} />}
      {dialog?.type === 'discount' && <DiscountDialog me={me} item={dialog.item} onClose={close} onSaved={saved} />}
      {dialog?.type === 'send' && <SendQuoteDialog plan={dialog.plan} tz={tz} onClose={close} onSaved={saved} />}
      {dialog?.type === 'version' && <QuoteVersionDialog planId={dialog.plan.id} version={dialog.version} tz={tz} onClose={close} />}
      {dialog?.type === 'invoice' && <CustomerInvoiceDialog branch={branch} customer={c} onClose={close}
                                                           onSaved={(inv) => { window.location.hash = `#/invoices/${inv.id}` }} />}
      {dialog?.type === 'buyer' && <BuyerDialog customer={c} onClose={close} />}
      {dialog?.type === 'plan' && <PlanDialog branch={branch} customer={c} me={me} onClose={close} onSaved={saved} />}
      {dialog?.type === 'package' && <SellPackageDialog branch={branch} customer={c} me={me} onClose={close} onSaved={saved} />}
      {dialog?.type === 'expiry' && <ExpiryDialog plan={dialog.plan} onClose={close} onSaved={saved} />}
      {dialog?.type === 'schedule' && <InstallmentsDialog plan={dialog.plan} today={todayIn(tz)} onClose={close} onSaved={saved} />}
      {dialog?.type === 'done' && <ItemDoneDialog item={dialog.item} visits={visits} branch={branch} onClose={close} onSaved={saved} />}
      {dialog?.type === 'cancel' && <CancelPlan plan={dialog.plan} onClose={close} onSaved={saved} />}
      {dialog?.type === 'staff' && <StaffDialog bookingId={dialog.bookingId} title={dialog.title} canEdit={recorder} onClose={close} />}
      {dialog?.type === 'record' && <RecordServiceDialog branch={branch} customer={c} item={dialog.item} onClose={close} onSaved={saved} />}
    </div>
  )
}

/** Who took part in one visit, and their parts (commission). */
function StaffDialog({ bookingId, title, canEdit, onClose }) {
  const [data] = useLoad(() => Promise.all([api(`/bookings/${bookingId}`), api('/employees')]), [bookingId])
  return (
    <Modal title={`Nhân viên tham gia · ${title || ''}`} onClose={onClose}
           footer={<Button variant="ghost" onClick={onClose}>Đóng</Button>}>
      {data && <BookingStaff booking={data[0]} staff={data[1].filter((e) => e.is_active)} canEdit={canEdit} />}
    </Modal>
  )
}

/** Sessions of a package per service: how many are left out of how many. */
function packageSessions(items) {
  const by = new Map()
  for (const i of items) {
    if (i.status === 'cancelled') continue
    const row = by.get(i.service_id) || { name: i.service_name, total: 0, done: 0 }
    row.total += 1
    if (i.status === 'done') row.done += 1
    by.set(i.service_id, row)
  }
  return [...by.values()]
}

function PlanCard({ plan: p, tz, cashier, planner, doer, recorder, me, onAccept, onSend, onVersion, onCancel, onSchedule, onPay, onDone, onRecord, onDiscount, onCancelItem, onUndo, onExtend }) {
  const status = p.status === 'draft' || p.quote_state === 'declined' ? QUOTE_STATE[p.quote_state] : PLAN_STATUS[p.status]
  const open = ['draft', 'accepted'].includes(p.status)
  const today = todayIn(tz)
  const isPackage = Boolean(p.package_id)
  const expired = p.expires_on && p.expires_on < today && p.status === 'accepted'
  const [showLines, setShowLines] = useState(!isPackage)
  return (
    <Card>
      <div className="flex flex-wrap items-start gap-3 border-b border-slate-100 px-4 py-3">
        <div className="mr-auto">
          <div className="flex items-center gap-2">
            <h3 className="font-medium text-slate-900">{p.title}</h3>
            {isPackage && <Badge className="bg-amber-50 text-amber-800">Gói</Badge>}
            {p.sales_by_stage && <Badge className="bg-sky-50 text-sky-800">Doanh số theo giai đoạn</Badge>}
            <Badge className={status.badge}>{isPackage && p.status === 'accepted' ? 'Đang dùng' : status.label}</Badge>
            {expired && <Badge className="bg-rose-50 text-rose-700">Hết hạn</Badge>}
          </div>
          <div className="text-xs text-slate-500">
            {p.doctor_name && `Phụ trách ${p.doctor_name}${p.assistant_name ? `, phụ ${p.assistant_name}` : ''} · `}Lập {fmtDateTime(p.created_at, tz)}
            {p.status === 'draft' && ` · bản ${p.version}`}
            {p.sent_at && ` · gửi ${fmtDateTime(p.sent_at, tz)}`}
            {p.valid_until && p.status === 'draft' && p.sent_at && ` · hiệu lực đến ${dmy(p.valid_until)}`}
            {p.accepted_version && ` · chốt theo bản ${p.accepted_version}`}
            {p.cancel_reason && ` · ${p.quote_state === 'declined' ? 'Lý do' : 'Dừng'}: ${p.cancel_reason}`}
            {p.expires_on && ` · Hạn dùng đến ${dmy(p.expires_on)}`}
          </div>
          {p.versions.length > 0 && (
            <div className="mt-1 flex flex-wrap gap-1 text-xs">
              <span className="text-slate-500">Bản đã gửi/chốt:</span>
              {p.versions.map((v) => (
                <button key={v.version} type="button" onClick={() => onVersion(v.version)}
                        className="rounded border border-slate-200 px-1.5 text-indigo-700 hover:bg-indigo-50">
                  Bản {v.version} · {vnd(v.total_vnd)}{v.reason === 'accepted' ? ' (chốt)' : ''}
                </button>
              ))}
            </div>
          )}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {p.status === 'draft' && planner && !p.sent_at && <Button variant="primary" onClick={onSend}>{p.version > 1 ? `Gửi lại bản ${p.version}` : 'Gửi báo giá'}</Button>}
          {p.status === 'draft' && can(me, 'customer_services.confirm') && <Button variant="success" onClick={onAccept}>Khách đồng ý</Button>}
          {['accepted', 'completed'].includes(p.status) && cashier && p.remaining_vnd > 0 && <Button variant="primary" onClick={onPay}>Thu cho kế hoạch</Button>}
          {isPackage && p.expires_on && p.status === 'accepted' && can(me, 'packages.sell') && <Button onClick={onExtend}>Gia hạn</Button>}
          {open && (planner || cashier) && <Button onClick={onSchedule}>{p.installments.length ? 'Sửa lịch trả góp' : 'Lịch trả góp'}</Button>}
          {open && (p.status === 'draft' ? planner : can(me, 'customer_services.cancel')) && <Button variant="danger" onClick={onCancel}>{p.status === 'draft' ? 'Khách không làm' : 'Dừng điều trị'}</Button>}
        </div>
      </div>
      <div className="grid grid-cols-2 gap-x-6 gap-y-1 px-4 py-3 text-sm sm:grid-cols-5">
        <Fig label="Giá trị" value={vnd(p.value_vnd)} />
        <Fig label="Đã làm" value={vnd(p.done_vnd)} />
        <Fig label="Đã trả" value={vnd(p.paid_vnd)} />
        <Fig label="Còn lại" value={vnd(Math.max(p.remaining_vnd, 0))} />
        <Fig label="Quá hạn" value={p.overdue_vnd ? vnd(p.overdue_vnd) : '–'} tone={p.overdue_vnd ? 'text-rose-700' : ''} />
      </div>
      {p.schedule_mismatch && <p className="px-4 pb-2 text-xs text-amber-700">Lịch trả góp không còn khớp giá trị kế hoạch (đã thêm / bớt dòng): sửa lại lịch.</p>}
      {isPackage && (
        <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 px-4 py-3 text-sm">
          {packageSessions(p.items).map((r) => (
            <span key={r.name} className="rounded-md bg-slate-50 px-2 py-1 ring-1 ring-slate-200">
              {r.name}: <span className="font-semibold">còn {r.total - r.done}</span>/{r.total} buổi
            </span>
          ))}
          <button type="button" className="ml-auto text-xs text-indigo-600 hover:underline" onClick={() => setShowLines(!showLines)}>
            {showLines ? 'Ẩn từng buổi' : 'Xem từng buổi'}
          </button>
        </div>
      )}
      {showLines && <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr><Th>Dịch vụ</Th><Th>Răng</Th><Th className="text-right">SL</Th><Th className="text-right">Đơn giá</Th><Th className="text-right">Giảm</Th><Th className="text-right">Thành tiền</Th><Th>Trạng thái</Th><Th /></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {p.items.map((i) => (
              <tr key={i.id} className={i.status === 'cancelled' ? 'text-slate-400 line-through' : ''}>
                <Td>{i.service_name}{i.description && <div className="text-xs text-slate-500">{i.description}</div>}</Td>
                <Td>{i.tooth || '–'}</Td>
                <Td className="text-right tabular-nums">{i.quantity}</Td>
                <Td className="text-right tabular-nums">{vnd(i.unit_price_vnd)}</Td>
                <Td className="text-right tabular-nums">{i.discount_vnd ? vnd(i.discount_vnd) : '–'}<DiscountNote request={i.discount_request} /></Td>
                <Td className="text-right font-medium tabular-nums">{vnd(i.amount_vnd)}</Td>
                <Td className="whitespace-nowrap">
                  {ITEM_STATUS[i.status]}
                  {i.status === 'done' && <div className="text-xs text-slate-500">{fmtDateTime(i.done_at, tz)}{i.employee_name && ` · ${i.employee_name}`}</div>}
                </Td>
                <Td className="whitespace-nowrap text-right no-underline">
                  {i.status === 'planned' && p.status === 'accepted' && doer && <Button variant="success" className="!px-2 !py-0.5 text-xs" onClick={() => onDone(i)}>Đã làm</Button>}
                  {i.status === 'planned' && p.status === 'accepted' && !doer && recorder && <Button variant="success" className="!px-2 !py-0.5 text-xs" onClick={() => onRecord(i)}>Ghi nhận đã làm</Button>}
                  {i.status === 'planned' && open && can(me, 'discounts.request') && !isPackage && i.discount_request?.status !== 'pending' && <Button className="ml-1 !px-2 !py-0.5 text-xs" onClick={() => onDiscount(i)}>Giảm giá</Button>}
                  {i.status === 'planned' && open && planner && (p.status === 'draft' || can(me, 'customer_services.cancel')) && <Button className="ml-1 !px-2 !py-0.5 text-xs" onClick={() => onCancelItem(i)}>Bỏ</Button>}
                  {i.status === 'done' && can(me, 'sessions.undo') && <Button className="!px-2 !py-0.5 text-xs" onClick={() => onUndo(i)} title="Đánh dấu nhầm">Hoàn tác</Button>}
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>}
      {p.installments.length > 0 && (
        <div className="border-t border-slate-100 px-4 py-3">
          <div className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">Lịch trả góp</div>
          <div className="flex flex-wrap gap-2 text-sm">
            {p.installments.map((i) => (
              <span key={i.id} className={`rounded-md px-2 py-1 ${i.due_day <= today ? 'bg-slate-100' : 'border border-slate-200'}`}>
                {dmy(i.due_day)} · {vnd(i.amount_vnd)}{i.note && <span className="text-slate-500"> · {i.note}</span>}
              </span>
            ))}
          </div>
          <p className="mt-1 text-xs text-slate-500">Đến hôm nay phải trả {vnd(p.due_vnd)}, đã trả {vnd(p.paid_vnd)}.</p>
        </div>
      )}
      {p.note && <p className="border-t border-slate-100 px-4 py-2 text-sm text-slate-600">{p.note}</p>}
    </Card>
  )
}

function Fig({ label, value, tone = '' }) {
  return (
    <div>
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`font-medium tabular-nums ${tone || 'text-slate-900'}`}>{value}</div>
    </div>
  )
}

function ExpiryDialog({ plan, onClose, onSaved }) {
  const [day, setDay] = useState(plan.expires_on || '')
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api(`/finance/plans/${plan.id}`, { method: 'PATCH', body: { expires_on: day || null } })
    onSaved()
  })
  return (
    <Modal title={`Gia hạn gói · ${plan.title}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy} onClick={save}>Lưu</Button></>}>
      <Field label="Dùng được đến hết ngày" hint="Để trống: không hạn">
        <input type="date" className={inputClass} value={day} onChange={(e) => setDay(e.target.value)} />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

function CancelPlan({ plan, onClose, onSaved }) {
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  const draft = plan.status === 'draft'
  const save = () => run(async () => {
    await api(`/finance/plans/${plan.id}/cancel`, { method: 'POST', body: { reason: reason.trim() || null } })
    onSaved()
  })
  return (
    <Modal title={draft ? 'Khách không làm theo báo giá' : 'Dừng điều trị'} onClose={onClose}
               footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
                 <Button variant="danger" disabled={busy || (!draft && !reason.trim())} onClick={save}>Xác nhận</Button></>}>
      <p className="text-sm text-slate-600">
        {draft ? 'Báo giá chuyển sang đã hủy. Lý do giúp xem vì sao khách không chốt.'
          : 'Các dòng chưa làm bị bỏ; phần đã làm vẫn tính. Tiền khách đã trả vẫn ở tài khoản của khách, hoàn lại nếu cần.'}
      </p>
      <Field label={draft ? 'Lý do (nên ghi)' : 'Lý do'}>
        <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500}
               placeholder={draft ? 'VD: giá cao, muốn suy nghĩ thêm' : 'VD: khách chuyển nơi khác'} />
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}
