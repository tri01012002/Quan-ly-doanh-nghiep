import { can } from '../../lib/labels.js'
import { useState } from 'react'

import { api } from '../../lib/api.js'
import { addDays, fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { dmy, METHODS, MoneyInput, Tile } from '../cashier/common.jsx'
import {
  EXPENSE_CATEGORIES, LAB_STATUS, MATERIAL_CATEGORIES, monthStart, MOVEMENT_KINDS, qty,
  SUPPLIER_KINDS,
} from './common.js'
import { ExpenseDialog } from './ExpenseDialog.jsx'
import {
  CountDialog, GoodsReceiptDialog, LabOrderDialog, LabReceiveDialog, LabRemakeDialog, LotTraceDialog, MaterialDialog,
  NormDialog, StatementDialog, SupplierDialog, UseDialog, VoidReasonDialog, WriteOffDialog,
} from './StockDialogs.jsx'

const ALL_VIEWS = [
  ['stock', 'Tồn kho'], ['receipts', 'Nhập hàng'], ['norms', 'Định mức'], ['labs', 'Labo'],
  ['expenses', 'Sổ chi'], ['suppliers', 'Nhà cung cấp'],
]
const NEEDS = { stock: 'stock.view', receipts: 'stock.receive', norms: 'stock.view', labs: 'labo.view', expenses: 'expenses.view', suppliers: 'suppliers.view' }
const go = (view) => { window.location.hash = `#/stock?view=${view}` }
const small = '!px-2 !py-0.5 text-xs'

export default function StockPage({ me, branch, view: routeView }) {
  const staff = can(me, 'expenses.view')
  const views = ALL_VIEWS.filter(([k]) => can(me, NEEDS[k]))
  const view = views.some(([k]) => k === routeView) ? routeView : views[0][0]
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">{staff ? 'Kho & chi' : 'Kho & labo'}</h1>
          <nav className="flex flex-wrap rounded-lg border border-slate-200 bg-white p-0.5 text-sm" aria-label="Phần kho và chi">
            {views.map(([key, label]) => (
              <button key={key} type="button" onClick={() => go(key)} aria-current={view === key ? 'page' : undefined}
                      className={`rounded-md px-3 py-1 ${view === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
                {label}
              </button>
            ))}
          </nav>
        </div>
        {view === 'stock' && <Stock me={me} branch={branch} />}
        {view === 'receipts' && <Receipts me={me} branch={branch} />}
        {view === 'norms' && <Norms me={me} branch={branch} />}
        {view === 'labs' && <Labs me={me} branch={branch} />}
        {view === 'expenses' && <Expenses me={me} branch={branch} />}
        {view === 'suppliers' && <Suppliers me={me} branch={branch} />}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- stock

function Warnings({ m }) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      {m.negative && <Badge className="whitespace-nowrap bg-rose-50 text-rose-700">Âm kho</Badge>}
      {m.low && !m.negative && <Badge className="whitespace-nowrap bg-amber-50 text-amber-800">Sắp hết</Badge>}
      {m.expired > 0 && <Badge className="whitespace-nowrap bg-rose-50 text-rose-700">Hết hạn {qty(m.expired)}</Badge>}
      {m.expiring > 0 && <Badge className="whitespace-nowrap bg-amber-50 text-amber-800">Sắp hết hạn {qty(m.expiring)}</Badge>}
    </span>
  )
}

function Stock({ me, branch }) {
  const [data, error, reload] = useLoad(() => api('/stock', { params: { branch_id: branch.id } }), [branch.id], LIVE)
  const [suppliers] = useLoad(() => (can(me, 'suppliers.view') ? api('/suppliers') : Promise.resolve([])), [])
  const [filter, setFilter] = useState('')
  const [open, setOpen] = useState(null)
  const [dialog, setDialog] = useState(null)
  const done = () => { setDialog(null); reload() }
  const tz = branch.timezone
  const rows = (data?.materials || []).filter((m) => {
    if (filter === 'warn') return m.low || m.negative || m.expired || m.expiring
    return !filter || `${m.code} ${m.name}`.toLowerCase().includes(filter.toLowerCase())
  })

  return (
    <div className="space-y-4">
      <ErrorBanner error={error} />
      {data && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {data.sees_value ? <Tile label="Giá trị tồn kho" value={vnd(data.value_vnd)} sub={`${data.materials.length} loại vật tư`} />
            : <Tile label="Vật tư" value={data.materials.length} sub="loại đang theo dõi" />}
          <Tile label="Sắp hết" value={data.low} tone={data.low ? 'text-amber-700' : ''} sub="dưới mức tối thiểu" />
          <Tile label="Âm kho" value={data.negative} tone={data.negative ? 'text-rose-700' : ''} sub="đã dùng mà chưa nhập phiếu" />
          <Tile label="Hết hạn / sắp hết hạn" value={`${data.expired} / ${data.expiring}`} tone={data.expired ? 'text-rose-700' : ''} sub="trong 30 ngày" />
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <input className={`${inputClass} w-56`} placeholder="Tìm vật tư" value={filter === 'warn' ? '' : filter}
               onChange={(e) => setFilter(e.target.value)} aria-label="Tìm vật tư" />
        <Button onClick={() => setFilter(filter === 'warn' ? '' : 'warn')} aria-pressed={filter === 'warn'}>
          {filter === 'warn' ? 'Xem tất cả' : 'Chỉ cần xử lý'}
        </Button>
        <span className="mr-auto" />
        {can(me, 'materials.add') && <Button onClick={() => setDialog({ type: 'material' })}>+ Vật tư</Button>}
        {can(me, 'stock.receive') && <Button variant="primary" onClick={() => setDialog({ type: 'receive' })}>+ Nhập hàng</Button>}
      </div>
      {data && (rows.length === 0 ? <Card className="p-4 text-sm text-slate-500">Chưa có vật tư nào.</Card> : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><Th>Vật tư</Th><Th className="text-right">Tồn</Th><Th className="text-right">Tối thiểu</Th><Th className="text-right">Dùng 30 ngày</Th><Th className="text-right">Đủ dùng</Th><Th className="text-right">Giá trị</Th><Th /><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((m) => (
                <Row key={m.id} m={m} open={open === m.id} onToggle={() => setOpen(open === m.id ? null : m.id)}
                     me={me} onDialog={(type, extra) => setDialog({ type, material: m, ...extra })} />
              ))}
            </tbody>
          </table>
        </Card>
      ))}
      {can(me, 'stock.receive') && <Movements branch={branch} tz={tz} />}
      {dialog?.type === 'material' && <MaterialDialog material={dialog.material} onClose={() => setDialog(null)} onSaved={done} />}
      {dialog?.type === 'receive' && data && suppliers && (
        <GoodsReceiptDialog branch={branch} materials={data.materials} suppliers={suppliers} onClose={() => setDialog(null)} onSaved={done} />
      )}
      {dialog?.type === 'count' && <CountDialog branch={branch} material={dialog.material} onClose={() => setDialog(null)} onSaved={done} />}
      {dialog?.type === 'use' && <UseDialog branch={branch} material={dialog.material} onClose={() => setDialog(null)} onSaved={done} />}
      {dialog?.type === 'writeoff' && <WriteOffDialog material={dialog.material} lot={dialog.lot} onClose={() => setDialog(null)} onSaved={done} />}
      {dialog?.type === 'trace' && <LotTraceDialog lot={dialog.lot} tz={tz} onClose={() => setDialog(null)} />}
    </div>
  )
}

function Row({ m, open, onToggle, me, onDialog }) {
  return (
    <>
      <tr className={m.is_active ? '' : 'text-slate-400'}>
        <Td>
          <button type="button" className="text-left hover:underline" onClick={onToggle} aria-expanded={open}>
            <span className="font-medium">{m.name}</span> <span className="text-xs text-slate-500">{m.code} · {MATERIAL_CATEGORIES[m.category]}{m.track_lots && ' · theo seri'}</span>
          </button>
        </Td>
        <Td className={`whitespace-nowrap text-right tabular-nums ${m.negative ? 'font-medium text-rose-700' : ''}`}>{qty(m.on_hand)} {m.unit}</Td>
        <Td className="text-right tabular-nums text-slate-500">{qty(m.min_stock)}</Td>
        <Td className="text-right tabular-nums">{qty(m.used_30d)}</Td>
        <Td className="whitespace-nowrap text-right tabular-nums">{m.days_left == null ? '—' : `${m.days_left} ngày`}</Td>
        <Td className="text-right tabular-nums">{m.value_vnd == null ? '—' : vnd(m.value_vnd)}</Td>
        <Td><Warnings m={m} /></Td>
        <Td className="whitespace-nowrap text-right">
          <span className="inline-flex gap-1">
            {can(me, 'stock.use') && <Button className={small} onClick={() => onDialog('use')}>Xuất dùng</Button>}
            {can(me, 'stock.count') && <Button className={small} onClick={() => onDialog('count')}>Kiểm kê</Button>}
            {can(me, 'materials.edit') && <Button className={small} onClick={() => onDialog('material')}>Sửa</Button>}
          </span>
        </Td>
      </tr>
      {open && (
        <tr>
          <td colSpan={8} className="bg-slate-50 px-6 py-2">
            {m.lots.length === 0 ? <p className="text-sm text-slate-500">Không còn lô nào.</p> : (
              <table className="w-full text-sm">
                <thead><tr><Th>Lô / seri</Th><Th>Hạn dùng</Th><Th className="text-right">Còn</Th><Th className="text-right">Giá nhập</Th><Th /></tr></thead>
                <tbody>
                  {m.lots.map((l) => (
                    <tr key={l.id}>
                      <Td className="font-mono text-xs">{l.lot_no || '—'}</Td>
                      <Td className={l.expired ? 'text-rose-700' : ''}>{l.expiry_day ? dmy(l.expiry_day) : '—'}{l.expired && ' (hết hạn)'}</Td>
                      <Td className="text-right tabular-nums">{qty(l.left)}</Td>
                      <Td className="text-right tabular-nums">{l.unit_cost_vnd == null ? '—' : vnd(l.unit_cost_vnd)}</Td>
                      <Td className="text-right">
                        <span className="inline-flex gap-1">
                          <Button className={small} onClick={() => onDialog('trace', { lot: l })}>Truy xuất</Button>
                          {can(me, 'stock.write_off') && <Button variant="danger" className={small} onClick={() => onDialog('writeoff', { lot: l })}>Hủy hàng</Button>}
                        </span>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </td>
        </tr>
      )}
    </>
  )
}

function Movements({ branch, tz }) {
  const today = todayIn(tz)
  const [start, setStart] = useState(addDays(today, -6))
  const [data, error] = useLoad(() => api('/stock/movements', { params: { branch_id: branch.id, start, end: today } }), [branch.id, start], LIVE)
  return (
    <Card className="overflow-x-auto">
      <div className="flex items-center gap-2 px-4 py-2">
        <span className="mr-auto text-sm font-medium text-slate-700">Xuất nhập gần đây</span>
        <select className={`${inputClass} w-36`} value={start} onChange={(e) => setStart(e.target.value)} aria-label="Khoảng thời gian">
          <option value={addDays(today, -6)}>7 ngày</option>
          <option value={addDays(today, -29)}>30 ngày</option>
        </select>
      </div>
      <ErrorBanner error={error} />
      {data && (data.length === 0 ? <p className="px-4 pb-3 text-sm text-slate-500">Chưa có.</p> : (
        <table className="w-full text-sm">
          <thead><tr><Th>Lúc</Th><Th>Việc</Th><Th>Vật tư</Th><Th className="text-right">Số lượng</Th><Th className="text-right">Giá trị</Th><Th>Khách / lý do</Th><Th>Người</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data.slice(0, 100).map((m) => (
              <tr key={m.id}>
                <Td className="whitespace-nowrap">{fmtDateTime(m.at, tz)}</Td>
                <Td className="whitespace-nowrap">{MOVEMENT_KINDS[m.kind]}{m.service_name && <div className="text-xs text-slate-500">{m.service_name}</div>}</Td>
                <Td>{m.material}{m.lot_no && <span className="font-mono text-xs text-slate-500"> · {m.lot_no}</span>}</Td>
                <Td className={`whitespace-nowrap text-right tabular-nums ${m.quantity < 0 ? '' : 'text-emerald-700'}`}>{m.quantity > 0 ? '+' : ''}{qty(m.quantity)} {m.unit}</Td>
                <Td className="text-right tabular-nums">{m.cost_vnd == null ? '—' : vnd(m.cost_vnd)}</Td>
                <Td>{m.customer_id ? <a className="text-indigo-700 hover:underline" href={`#/cashier/${m.customer_id}`}>{m.customer_name}</a> : (m.note || '')}</Td>
                <Td className="whitespace-nowrap">{m.user}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
    </Card>
  )
}

// ---------------------------------------------------------------- goods receipts

function Receipts({ me, branch }) {
  const today = todayIn(branch.timezone)
  const [start, setStart] = useState(monthStart(today))
  const [data, error, reload] = useLoad(() => api('/stock/receipts', { params: { branch_id: branch.id, start, end: today } }), [branch.id, start], LIVE)
  const [stock] = useLoad(() => api('/stock', { params: { branch_id: branch.id } }), [branch.id])
  const [suppliers] = useLoad(() => api('/suppliers'), [])
  const [dialog, setDialog] = useState(null)
  const admin = can(me, 'stock.void')
  const done = () => { setDialog(null); reload() }
  const live = (data || []).filter((r) => !r.voided_at)
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm text-slate-600" htmlFor="receipts-from">Từ ngày</label>
        <input id="receipts-from" type="date" className={`${inputClass} w-44`} value={start} onChange={(e) => e.target.value && setStart(e.target.value)} />
        <span className="mr-auto text-sm text-slate-600">{live.length} phiếu · {vnd(live.reduce((s, r) => s + r.total_vnd, 0))}</span>
        <Button variant="primary" onClick={() => setDialog({ type: 'receive' })} disabled={!stock || !suppliers}>+ Nhập hàng</Button>
      </div>
      <ErrorBanner error={error} />
      {data && (data.length === 0 ? <Card className="p-4 text-sm text-slate-500">Chưa có phiếu nhập.</Card> : data.map((r) => (
        <Card key={r.id} className={`p-3 ${r.voided_at ? 'opacity-60' : ''}`}>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            <span className="font-mono text-xs">{r.receipt_no}</span>
            <span className="font-medium">{r.supplier_name}</span>
            {r.invoice_no && <span className="text-slate-500">HĐ {r.invoice_no}</span>}
            <span className="text-slate-500">{fmtDateTime(r.received_at, branch.timezone)} · {r.received_by}</span>
            <span className="ml-auto font-medium tabular-nums">{vnd(r.total_vnd)}</span>
            {r.voided_at ? <Badge className="bg-rose-50 text-rose-700" title={r.void_reason}>Đã hủy: {r.void_reason}</Badge>
              : admin && <Button variant="danger" className={small} onClick={() => setDialog({ type: 'void', receipt: r })}>Hủy</Button>}
          </div>
          <ul className="mt-1 text-sm text-slate-600">
            {r.lines.map((l, i) => (
              <li key={i}>{l.material}: {qty(l.quantity)} {l.unit} × {vnd(l.unit_cost_vnd)}
                {l.lot_no && <span className="font-mono text-xs"> · lô {l.lot_no}</span>}{l.expiry_day && ` · HSD ${dmy(l.expiry_day)}`}</li>
            ))}
          </ul>
        </Card>
      )))}
      {dialog?.type === 'receive' && (
        <GoodsReceiptDialog branch={branch} materials={stock.materials} suppliers={suppliers} onClose={() => setDialog(null)} onSaved={done} />
      )}
      {dialog?.type === 'void' && (
        <VoidReasonDialog title={`Hủy phiếu nhập ${dialog.receipt.receipt_no}`} path={`/stock/receipts/${dialog.receipt.id}/void`}
                          onClose={() => setDialog(null)} onDone={done} />
      )}
    </div>
  )
}

// ---------------------------------------------------------------- standard usage

function Norms({ me, branch }) {
  const [data, error, reload] = useLoad(() => api('/service-materials'), [])
  const [materials] = useLoad(() => api('/stock', { params: { branch_id: branch.id } }), [branch.id])
  const [editing, setEditing] = useState(null)
  const owner = can(me, 'services.materials')
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">
        Định mức là lượng vật tư cho một lần làm dịch vụ. Hoàn thành lịch hẹn hoặc đánh dấu dòng kế hoạch đã làm thì kho tự trừ,
        và biết được giá vốn vật tư của từng dịch vụ. {owner ? '' : 'Chỉ chủ sửa được định mức.'}
      </p>
      <ErrorBanner error={error} />
      {data && (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><Th>Dịch vụ</Th><Th>Vật tư mỗi lần</Th><Th className="text-right">Giá bán</Th><Th className="text-right">Giá vốn vật tư</Th><Th className="text-right">%</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {data.map((n) => (
                <tr key={n.service_id}>
                  <Td className="font-medium">{n.service_name}</Td>
                  <Td className="text-slate-600">
                    {n.materials.length === 0 ? <span className="text-slate-400">Chưa đặt</span>
                      : n.materials.map((m) => `${m.name} ${qty(m.quantity)} ${m.unit}`).join(', ')}
                  </Td>
                  <Td className="text-right tabular-nums">{vnd(n.price_vnd)}</Td>
                  <Td className="text-right tabular-nums">{n.materials.length && n.cost_vnd != null ? vnd(n.cost_vnd) : '—'}</Td>
                  <Td className="text-right tabular-nums">{n.materials.length && n.price_vnd && n.cost_vnd != null ? `${Math.round((n.cost_vnd / n.price_vnd) * 100)}%` : ''}</Td>
                  <Td className="text-right">{owner && <Button className={small} onClick={() => setEditing(n)}>Sửa</Button>}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      {editing && materials && (
        <NormDialog norm={editing} materials={materials.materials} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />
      )}
    </div>
  )
}

// ---------------------------------------------------------------- lab orders

function Labs({ me, branch }) {
  const [openOnly, setOpenOnly] = useState(true)
  const [data, error, reload] = useLoad(() => api('/lab-orders', { params: { branch_id: branch.id, open_only: openOnly } }), [branch.id, openOnly])
  const [suppliers] = useLoad(() => api('/suppliers'), [])
  const [dialog, setDialog] = useState(null)
  const { error: actError, run } = useAction()
  const done = () => { setDialog(null); reload() }
  const act = (o, action) => run(async () => { await api(`/lab-orders/${o.id}/${action}`, { method: 'POST' }); reload() })
  const labs = (suppliers || []).filter((s) => s.kind === 'lab')
  const tz = branch.timezone
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => setOpenOnly(!openOnly)} aria-pressed={!openOnly}>{openOnly ? 'Xem cả đơn đã xong' : 'Chỉ đơn đang mở'}</Button>
        <span className="mr-auto" />
        <Button variant="primary" onClick={() => setDialog({ type: 'new' })} disabled={!suppliers}>+ Gửi labo</Button>
      </div>
      <ErrorBanner error={error || actError} />
      {data && (data.length === 0 ? <Card className="p-4 text-sm text-slate-500">Không có đơn labo nào{openOnly ? ' đang mở' : ''}.</Card> : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><Th>Khách</Th><Th>Làm gì</Th><Th>Labo</Th><Th>Gửi</Th><Th>Hẹn trả</Th><Th className="text-right">Giá</Th><Th>Trạng thái</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {data.map((o) => (
                <tr key={o.id}>
                  <Td><a className="text-indigo-700 hover:underline" href={`#/cashier/${o.customer_id}`}>{o.customer_name}</a>
                    {o.doctor_name && <div className="text-xs text-slate-500">{o.doctor_name}</div>}</Td>
                  <Td>{o.description}<div className="text-xs text-slate-500">{[o.tooth && `răng ${o.tooth}`, o.shade && `màu ${o.shade}`, o.remake_of_id && 'làm lại'].filter(Boolean).join(' · ')}</div>
                    {o.remake_reason && <div className="text-xs text-rose-700">Làm lại vì: {o.remake_reason}</div>}</Td>
                  <Td>{o.supplier_name}</Td>
                  <Td className="whitespace-nowrap">{fmtDateTime(o.sent_at, tz)}</Td>
                  <Td className={`whitespace-nowrap ${o.overdue ? 'font-medium text-rose-700' : ''}`}>{dmy(o.due_day)}{o.overdue && ' · trễ'}</Td>
                  <Td className="text-right tabular-nums">{vnd(o.cost_vnd)}</Td>
                  <Td><Badge className={LAB_STATUS[o.status].badge}>{LAB_STATUS[o.status].label}</Badge></Td>
                  <Td className="whitespace-nowrap text-right">
                    <span className="inline-flex gap-1">
                      {o.status === 'sent' && <Button className={small} onClick={() => setDialog({ type: 'receive', order: o })}>Đã về</Button>}
                      {o.status === 'received' && <Button className={small} onClick={() => act(o, 'fit')}>Đã lắp</Button>}
                      {['received', 'fitted'].includes(o.status) && <Button className={small} onClick={() => setDialog({ type: 'remake', order: o })}>Làm lại</Button>}
                      {o.status === 'sent' && <Button variant="danger" className={small} onClick={() => act(o, 'cancel')}>Hủy</Button>}
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ))}
      {dialog?.type === 'new' && <LabOrderDialog branch={branch} labs={labs} onClose={() => setDialog(null)} onSaved={done} />}
      {dialog?.type === 'receive' && <LabReceiveDialog order={dialog.order} onClose={() => setDialog(null)} onSaved={done} />}
      {dialog?.type === 'remake' && <LabRemakeDialog order={dialog.order} branch={branch} onClose={() => setDialog(null)} onSaved={done} />}
    </div>
  )
}

// ---------------------------------------------------------------- expenses

function Expenses({ me, branch }) {
  const today = todayIn(branch.timezone)
  const [start, setStart] = useState(monthStart(today))
  const [end, setEnd] = useState(today)
  const [data, error, reload] = useLoad(() => api('/expenses', { params: { branch_id: branch.id, start, end } }), [branch.id, start, end], LIVE)
  const spender = can(me, 'expenses.recurring')
  const [fixed, fixedError, reloadFixed] = useLoad(() => api('/fixed-costs', { params: { branch_id: branch.id } }), [branch.id], LIVE)
  const [suppliers] = useLoad(() => api('/suppliers'), [])
  const [dialog, setDialog] = useState(null)
  const done = () => { setDialog(null); reload(); reloadFixed() }
  const tz = branch.timezone
  const month = today.slice(0, 7)
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <input type="date" className={`${inputClass} w-40`} value={start} onChange={(e) => e.target.value && setStart(e.target.value)} aria-label="Từ ngày" />
        <span className="text-slate-500">–</span>
        <input type="date" className={`${inputClass} w-40`} value={end} onChange={(e) => e.target.value && setEnd(e.target.value)} aria-label="Đến ngày" />
        <span className="mr-auto" />
        <Button variant="primary" onClick={() => setDialog({ type: 'expense', preset: {} })} disabled={!suppliers}>+ Phiếu chi</Button>
      </div>
      <ErrorBanner error={error || fixedError} />
      {data && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Tile label="Chi phí" value={vnd(data.costs_vnd)} sub="không tính trả nhà cung cấp" />
          <Tile label="Trả nhà cung cấp / labo" value={vnd(data.supplier_payments_vnd)} sub="trả nợ hàng đã nhập" />
          <Tile label="Tổng tiền ra" value={vnd(data.total_vnd)} />
        </div>
      )}
      {data && Object.keys(data.by_category).length > 0 && (
        <Card className="p-3">
          <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
            {Object.entries(data.by_category).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
              <span key={k}><span className="text-slate-500">{EXPENSE_CATEGORIES[k]}</span> <span className="font-medium tabular-nums">{vnd(v)}</span></span>
            ))}
          </div>
        </Card>
      )}
      {spender && fixed && (
        <Card className="overflow-x-auto">
          <div className="flex items-center px-4 py-2">
            <span className="mr-auto text-sm font-medium text-slate-700">Chi cố định tháng {month.slice(5)}/{month.slice(0, 4)}</span>
            <Button className={small} onClick={() => setDialog({ type: 'fixed' })}>+ Khoản cố định</Button>
          </div>
          {fixed.length === 0 ? <p className="px-4 pb-3 text-sm text-slate-500">Thêm tiền thuê, internet, phần mềm… để được nhắc khi đến hạn.</p> : (
            <table className="w-full text-sm">
              <tbody className="divide-y divide-slate-100">
                {fixed.map((f) => (
                  <tr key={f.id}>
                    <Td className="font-medium">{f.name}<div className="text-xs font-normal text-slate-500">{EXPENSE_CATEGORIES[f.category]} · ngày {f.day_of_month} hằng tháng</div></Td>
                    <Td className="text-right tabular-nums">{vnd(f.amount_vnd)}</Td>
                    <Td>
                      {f.paid ? <Badge className="bg-emerald-50 text-emerald-700">Đã trả {f.paid_amount_vnd !== f.amount_vnd ? vnd(f.paid_amount_vnd) : ''}</Badge>
                        : f.overdue ? <Badge className="bg-rose-50 text-rose-700">Quá hạn {dmy(f.due_day)}</Badge>
                          : f.due_soon ? <Badge className="bg-amber-50 text-amber-800">Đến hạn {dmy(f.due_day)}</Badge>
                            : <span className="text-slate-500">Hạn {dmy(f.due_day)}</span>}
                    </Td>
                    <Td className="text-right">
                      {!f.paid && (
                        <Button className={small} onClick={() => setDialog({ type: 'expense', preset: {
                          title: `Trả: ${f.name}`, category: f.category, description: `${f.name} tháng ${month.slice(5)}/${month.slice(0, 4)}`,
                          amount_vnd: f.amount_vnd, method: f.method, recurring_id: f.id, period: month, supplier_id: f.supplier_id,
                        } })}>Trả</Button>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      )}
      {data && (data.expenses.length === 0 ? <Card className="p-4 text-sm text-slate-500">Chưa có phiếu chi.</Card> : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><Th>Lúc</Th><Th>Số phiếu</Th><Th>Khoản</Th><Th>Nội dung</Th><Th>Hình thức</Th><Th className="text-right">Số tiền</Th><Th>Người chi</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {data.expenses.map((e) => (
                <tr key={e.id} className={e.voided_at ? 'text-slate-400 line-through decoration-slate-300' : ''}>
                  <Td className="whitespace-nowrap">{fmtDateTime(e.paid_at, tz)}</Td>
                  <Td className="whitespace-nowrap font-mono text-xs">{e.voucher_no}</Td>
                  <Td>{EXPENSE_CATEGORIES[e.category]}{e.supplier_name && <div className="text-xs text-slate-500">{e.supplier_name}</div>}</Td>
                  <Td>{e.description}</Td>
                  <Td className="whitespace-nowrap">{METHODS[e.method]}{e.reference && <div className="text-xs text-slate-500">{e.reference}</div>}</Td>
                  <Td className="whitespace-nowrap text-right font-medium tabular-nums">{vnd(e.amount_vnd)}</Td>
                  <Td className="whitespace-nowrap">{e.recorded_by}</Td>
                  <Td className="text-right no-underline">
                    {e.voided_at ? <Badge className="bg-rose-50 text-rose-700" title={e.void_reason}>Đã hủy</Badge>
                      : can(me, 'expenses.void') && !e.closed && <Button variant="danger" className={small} onClick={() => setDialog({ type: 'void', expense: e })}>Hủy</Button>}
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ))}
      {dialog?.type === 'expense' && (
        <ExpenseDialog me={me} branch={branch} suppliers={suppliers || []} preset={dialog.preset} onClose={() => setDialog(null)} onSaved={done} />
      )}
      {dialog?.type === 'void' && (
        <VoidReasonDialog title={`Hủy phiếu chi ${dialog.expense.voucher_no}`} path={`/expenses/${dialog.expense.id}/void`}
                          onClose={() => setDialog(null)} onDone={done} />
      )}
      {dialog?.type === 'fixed' && <FixedCostDialog branch={branch} onClose={() => setDialog(null)} onSaved={done} />}
    </div>
  )
}

function FixedCostDialog({ branch, onClose, onSaved }) {
  const [form, setForm] = useState({ name: '', category: 'rent', amount_vnd: 0, day_of_month: '5', method: 'bank_transfer' })
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api('/fixed-costs', { method: 'POST', body: { ...form, branch_id: branch.id, name: form.name.trim(), day_of_month: Number(form.day_of_month) } })
    onSaved()
  })
  return (
    <Modal title="Khoản chi cố định hằng tháng" onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !form.name.trim() || form.amount_vnd <= 0} onClick={save}>Lưu</Button></>}>
      <Field label="Tên"><input className={inputClass} value={form.name} onChange={set('name')} maxLength={200} placeholder="Thuê mặt bằng" /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Khoản">
          <select className={inputClass} value={form.category} onChange={set('category')}>
            {Object.entries(EXPENSE_CATEGORIES).filter(([k]) => k !== 'supplier').map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </Field>
        <Field label="Ngày trả hằng tháng (1–28)">
          <input className={inputClass} type="number" min={1} max={28} value={form.day_of_month} onChange={set('day_of_month')} />
        </Field>
      </div>
      <Field label="Số tiền"><MoneyInput value={form.amount_vnd} onChange={(v) => setForm((f) => ({ ...f, amount_vnd: v }))} /></Field>
      <Field label="Hình thức">
        <select className={inputClass} value={form.method} onChange={set('method')}>
          {Object.entries(METHODS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

// ---------------------------------------------------------------- suppliers

function Suppliers({ me, branch }) {
  const [showAll, setShowAll] = useState(false)
  const [data, error, reload] = useLoad(() => api('/suppliers', { params: { include_inactive: showAll } }), [showAll])
  const [dialog, setDialog] = useState(null)
  const editor = can(me, 'suppliers.edit')
  const done = () => { setDialog(null); reload() }
  const owed = (data || []).reduce((s, x) => s + Math.max(x.owed_vnd || 0, 0), 0)
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-slate-600">Đang nợ tổng cộng <b className="tabular-nums text-slate-900">{vnd(owed)}</b></span>
        <Button className="ml-2" onClick={() => setShowAll(!showAll)} aria-pressed={showAll}>{showAll ? 'Ẩn đã ngừng' : 'Hiện cả đã ngừng'}</Button>
        <span className="mr-auto" />
        {can(me, 'suppliers.add') && <Button variant="primary" onClick={() => setDialog({ type: 'edit' })}>+ Nhà cung cấp / labo</Button>}
      </div>
      <ErrorBanner error={error} />
      {data && (data.length === 0 ? <Card className="p-4 text-sm text-slate-500">Chưa có nhà cung cấp.</Card> : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><Th>Tên</Th><Th>Loại</Th><Th>Liên hệ</Th><Th className="text-right">Đã mua</Th><Th className="text-right">Đã trả</Th><Th className="text-right">Còn nợ</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {data.map((s) => (
                <tr key={s.id} className={s.is_active ? '' : 'text-slate-400'}>
                  <Td className="font-medium">{s.name}{s.tax_code && <div className="text-xs font-normal text-slate-500">MST {s.tax_code}</div>}</Td>
                  <Td>{SUPPLIER_KINDS[s.kind]}</Td>
                  <Td>{s.phone}{s.note && <div className="text-xs text-slate-500">{s.note}</div>}</Td>
                  <Td className="text-right tabular-nums">{vnd(s.bought_vnd)}</Td>
                  <Td className="text-right tabular-nums">{vnd(s.paid_vnd)}</Td>
                  <Td className={`text-right font-medium tabular-nums ${s.owed_vnd > 0 ? 'text-rose-700' : ''}`}>{vnd(s.owed_vnd)}</Td>
                  <Td className="whitespace-nowrap text-right">
                    <span className="inline-flex gap-1">
                      <Button className={small} onClick={() => setDialog({ type: 'statement', supplier: s })}>Chi tiết</Button>
                      {editor && <Button className={small} onClick={() => setDialog({ type: 'edit', supplier: s })}>Sửa</Button>}
                      {can(me, 'expenses.large') && s.owed_vnd > 0 && <Button className={small} onClick={() => setDialog({ type: 'pay', supplier: s })}>Trả tiền</Button>}
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      ))}
      {dialog?.type === 'edit' && <SupplierDialog supplier={dialog.supplier} onClose={() => setDialog(null)} onSaved={done} />}
      {dialog?.type === 'statement' && (
        <StatementDialog supplier={dialog.supplier} tz={branch.timezone} onClose={() => setDialog(null)}
                         onPay={can(me, 'expenses.large') ? () => setDialog({ type: 'pay', supplier: dialog.supplier }) : null} />
      )}
      {dialog?.type === 'pay' && (
        <ExpenseDialog me={me} branch={branch} suppliers={data} onClose={() => setDialog(null)} onSaved={done}
                       preset={{ title: `Trả tiền ${dialog.supplier.name}`, category: 'supplier', supplier_id: dialog.supplier.id,
                         description: `Trả tiền hàng ${dialog.supplier.name}`, amount_vnd: Math.max(dialog.supplier.owed_vnd, 0) }} />
      )}
    </div>
  )
}
