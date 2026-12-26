import { useEffect, useState } from 'react'

import { api, apiBlob, fileSize } from '../../lib/api.js'
import { addDays, fmtDateTime, fromLocalInput, relative, todayIn, toLocalInput, vnd, zonedIso } from '../../lib/time.js'
import { BOOKING_STATUS, can, CHANNELS, CUSTOMER_SOURCES, ROLES, sourceLabel } from '../../lib/labels.js'
import { Badge, Button, Empty, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { dmy, Tile } from '../cashier/common.jsx'
import { CustomerTasks } from '../care/CarePage.jsx'
import { canSeeCare } from '../care/common.jsx'
import { ChartEditor, ChartView, CustomerCharts } from './Charts.jsx'
import { HandedOver, ScopeNote } from './scope.jsx'

/** Who has the "Khách hàng" tab. Technicians open a customer they served from the calendar (limited view). */
export const CRM_ROLES = ['owner', 'manager', 'receptionist', 'telesale', 'marketing', 'doctor']
const CREATORS = ['owner', 'manager', 'receptionist', 'telesale']

export const STAGES = {
  new: { label: 'Mới', className: 'bg-sky-100 text-sky-800' },
  contacted: { label: 'Đã liên hệ', className: 'bg-indigo-100 text-indigo-800' },
  consulting: { label: 'Đang tư vấn', className: 'bg-violet-100 text-violet-800' },
  booked: { label: 'Đã hẹn', className: 'bg-amber-100 text-amber-800' },
  customer: { label: 'Đã thành khách', className: 'bg-emerald-100 text-emerald-800' },
  lost: { label: 'Không thành', className: 'bg-slate-200 text-slate-600' },
}
const TEMPS = {
  hot: { label: 'Nóng', icon: '🔥', className: 'bg-rose-100 text-rose-800' },
  warm: { label: 'Ấm', icon: '☀️', className: 'bg-amber-100 text-amber-800' },
  cold: { label: 'Lạnh', icon: '❄️', className: 'bg-sky-50 text-sky-700' },
}
const NOTE_KINDS = [['call', 'Gọi điện'], ['message', 'Nhắn tin'], ['meeting', 'Gặp trực tiếp'], ['note', 'Ghi chú']]
const RECORD_CATEGORIES = { dental: 'Nha khoa', aesthetic: 'Thẩm mỹ', therapy: 'Vật lý trị liệu', other: 'Khác' }
const selectClass = inputClass.replace('w-full', 'w-auto')
const LOST_REASONS = ['Giá cao', 'Ở xa', 'Chọn nơi khác', 'Chưa có nhu cầu', 'Không liên lạc được']

function StageBadge({ stage }) {
  const s = STAGES[stage]
  return s ? <Badge className={s.className}>{s.label}</Badge> : null
}

function TempBadge({ row }) {
  const t = TEMPS[row.temperature]
  if (!t) return null
  return <Badge className={t.className}><span title={row.reasons?.join('\n') || ''}>{t.icon} {t.label}</span></Badge>
}

/** A datetime-local value in the branch's time zone, and back to an ISO string with its offset. */
export default function Customer360Page({ me, branch, customerId, view }) {
  if (customerId) return <CustomerProfile me={me} branch={branch} customerId={customerId} />
  return <CustomerList me={me} branch={branch} view={view === 'sources' ? 'sources' : 'list'} />
}

// --------------------------------------------------------------------------- list

function CustomerList({ me, branch, view }) {
  const [filters, setFilters] = useState({ stage: 'open', temperature: '', assigned: '', source: '', follow_up: '', q: '' })
  const [q, setQ] = useState('')
  const [adding, setAdding] = useState(false)
  const [pipe, , reloadPipe] = useLoad(() => api('/crm/pipeline'), [])
  const [limit, setLimit] = useState(100)
  const [data, error, reload] = useLoad(() => api('/crm/customers', { params: { ...filters, limit } }),
    [JSON.stringify(filters), limit])
  const [people] = useLoad(() => api('/crm/assignees'), [])
  const tz = branch.timezone
  useEffect(() => {
    const t = setTimeout(() => setFilters((f) => (f.q === q ? f : { ...f, q })), 300)
    return () => clearTimeout(t)
  }, [q])
  useEffect(() => setLimit(100), [filters])
  const set = (patch) => setFilters((f) => ({ ...f, ...patch }))
  const chip = (key, active, label, onClick, count) => (
    <button key={key} type="button" onClick={onClick}
      className={`rounded-full px-3 py-1 text-sm ${active ? 'bg-indigo-600 text-white' : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50'}`}>
      {label}{count != null && <span className={`ml-1.5 tabular-nums ${active ? 'text-indigo-100' : 'text-slate-400'}`}>{count}</span>}
    </button>
  )
  const openTotal = pipe ? ['new', 'contacted', 'consulting', 'booked'].reduce((a, s) => a + pipe.stages[s], 0) : null

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-7xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">Khách hàng</h1>
          <div className="flex rounded-lg bg-white p-0.5 ring-1 ring-slate-200">
            <a href="#/crm" className={`rounded-md px-3 py-1 text-sm ${view === 'list' ? 'bg-indigo-600 text-white' : 'text-slate-600'}`}>Danh sách</a>
            <a href="#/crm?view=sources" className={`rounded-md px-3 py-1 text-sm ${view === 'sources' ? 'bg-indigo-600 text-white' : 'text-slate-600'}`}>Hiệu quả theo nguồn</a>
          </div>
          {CREATORS.includes(me.role) && <Button variant="primary" onClick={() => setAdding(true)}>+ Thêm khách</Button>}
        </div>

        {view === 'sources' ? <SourcesReport branch={branch} /> : (
          <>
            <ScopeNote scope={pipe?.scope} />
            {pipe && (
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <button type="button" className="text-left" onClick={() => set({ follow_up: 'due', stage: 'open', temperature: '' })}>
                  <Tile label="Cần gọi lại hôm nay" value={pipe.follow_up_due}
                    sub={`${pipe.follow_up_due_mine} của tôi`} tone={pipe.follow_up_due ? 'text-rose-700' : ''} />
                </button>
                <button type="button" className="text-left" onClick={() => set({ temperature: 'hot', stage: 'open', follow_up: '' })}>
                  <Tile label="Khách nóng" value={pipe.hot} sub={`${pipe.warm} ấm · ${pipe.cold} lạnh`} tone="text-rose-700" />
                </button>
                <button type="button" className="text-left" onClick={() => set({ assigned: 'none', stage: 'open', follow_up: '' })}>
                  <Tile label="Chưa có người phụ trách" value={pipe.unassigned_open} sub="đang mở" />
                </button>
                <Tile label="Khách mới 7 ngày qua" value={pipe.new_this_week} sub={`${openTotal} đang theo dõi`} />
              </div>
            )}

            <Card className="space-y-3 p-3">
              <div className="flex flex-wrap items-center gap-2">
                {chip('open', filters.stage === 'open', 'Đang theo dõi', () => set({ stage: 'open' }), openTotal)}
                {Object.entries(STAGES).map(([key, s]) => chip(key, filters.stage === key, s.label, () => set({ stage: key }), pipe?.stages[key]))}
                {chip('all', filters.stage === '', 'Tất cả', () => set({ stage: '' }))}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input className={`${selectClass} min-w-64`} placeholder="Tìm tên, số điện thoại, email" value={q}
                  onChange={(e) => setQ(e.target.value)} aria-label="Tìm khách" />
                <select className={selectClass} value={filters.temperature} onChange={(e) => set({ temperature: e.target.value })} aria-label="Mức độ">
                  <option value="">Mọi mức độ</option>
                  {Object.entries(TEMPS).map(([k, t]) => <option key={k} value={k}>{t.icon} {t.label}</option>)}
                </select>
                {pipe && pipe.scope.kind !== 'mine' && (
                  <select className={selectClass} value={filters.assigned} onChange={(e) => set({ assigned: e.target.value })} aria-label="Người phụ trách">
                    <option value="">Mọi người phụ trách</option>
                    <option value="me">Của tôi</option>
                    <option value="none">Chưa giao ai</option>
                    {(people || []).map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}</option>)}
                  </select>
                )}
                <select className={selectClass} value={filters.source} onChange={(e) => set({ source: e.target.value })} aria-label="Nguồn">
                  <option value="">Mọi nguồn</option>
                  {CUSTOMER_SOURCES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
                <label className="flex items-center gap-1.5 text-sm text-slate-700">
                  <input type="checkbox" checked={filters.follow_up === 'due'} onChange={(e) => set({ follow_up: e.target.checked ? 'due' : '' })} />
                  Cần gọi lại hôm nay
                </label>
                {(filters.temperature || filters.assigned || filters.source || filters.follow_up || q) && (
                  <button type="button" className="text-sm text-indigo-700 hover:underline"
                    onClick={() => { setQ(''); set({ temperature: '', assigned: '', source: '', follow_up: '', q: '' }) }}>Bỏ lọc</button>
                )}
              </div>
            </Card>

            <ErrorBanner error={error} />
            <Card className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50">
                    <Th>Khách</Th><Th>Nguồn</Th><Th>Giai đoạn</Th><Th>Mức độ</Th><Th>Phụ trách</Th>
                    <Th>Gọi lại</Th><Th>Tương tác gần nhất</Th><Th className="text-right">Đã chi</Th>
                  </tr>
                </thead>
                <tbody>
                  {data?.items.map((r) => (
                    <tr key={r.id} className="cursor-pointer border-b border-slate-100 hover:bg-indigo-50/40"
                      onClick={() => { window.location.hash = `#/crm/${r.id}` }}>
                      <Td>
                        <a href={`#/crm/${r.id}`} className="font-medium text-slate-900 hover:text-indigo-700">{r.full_name}</a>
                        <div className="text-xs text-slate-500">{r.phone}{r.interest ? ` · ${r.interest}` : ''}</div>
                      </Td>
                      <Td>{sourceLabel(r.source)}</Td>
                      <Td><StageBadge stage={r.stage} />{r.lost_reason && <div className="mt-0.5 text-xs text-slate-500">{r.lost_reason}</div>}</Td>
                      <Td><TempBadge row={r} /></Td>
                      <Td className="text-slate-700">{r.assigned_name || <span className="text-slate-400">—</span>}</Td>
                      <Td className={r.follow_up_due ? 'font-medium text-rose-700' : 'text-slate-600'}>
                        {r.follow_up_at ? fmtDateTime(r.follow_up_at, tz) : <span className="text-slate-400">—</span>}
                      </Td>
                      <Td className="text-slate-600">{relative(r.last_activity_at)}</Td>
                      <Td className="text-right tabular-nums">{r.paid_vnd ? vnd(r.paid_vnd) : <span className="text-slate-400">—</span>}</Td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {data && data.items.length === 0 && <div className="p-8 text-center text-sm text-slate-500">Không có khách nào khớp bộ lọc.</div>}
              {data && data.total > data.items.length && (
                <div className="border-t border-slate-100 p-2 text-center text-xs text-slate-500">
                  Đang hiện {data.items.length}/{data.total} khách.{' '}
                  <button type="button" className="font-medium text-indigo-700 hover:underline" onClick={() => setLimit((n) => n + 100)}>Xem thêm</button>
                </div>
              )}
            </Card>
          </>
        )}
      </div>
      {adding && <NewCustomerDialog onClose={() => setAdding(false)} onSaved={(c) => { setAdding(false); reloadPipe(); reload(); window.location.hash = `#/crm/${c.id}` }} />}
    </div>
  )
}

function NewCustomerDialog({ onClose, onSaved }) {
  const [form, setForm] = useState({ full_name: '', phone: '', source: 'facebook', email: '', notes: '', marketing_consent: false, interest: '' })
  const { busy, error, setError, run } = useAction()
  const set = (patch) => setForm((f) => ({ ...f, ...patch }))
  const save = () => run(async () => {
    const { interest, ...body } = form
    try {
      const c = await api('/customers', { method: 'POST', body: { ...body, email: body.email || null, notes: body.notes || null } })
      if (interest) await api(`/crm/customers/${c.id}/lead`, { method: 'PATCH', body: { interest } })
      onSaved(c)
    } catch (err) {
      if (err.code === 'customer_exists') {
        setError('Số điện thoại này đã có trong hệ thống. Mở hồ sơ khách đó?')
        if (window.confirm('Số điện thoại đã có. Mở hồ sơ khách cũ?')) window.location.hash = `#/crm/${err.details.customer_id}`
        onClose()
        return
      }
      throw err
    }
  })
  return (
    <Modal title="Thêm khách hàng / khách tiềm năng" onClose={onClose}
      footer={<><Button onClick={onClose}>Hủy</Button><Button variant="primary" disabled={busy || !form.full_name || !form.phone} onClick={save}>Lưu</Button></>}>
      <div className="space-y-3">
        <ErrorBanner error={error} />
        <div className="grid grid-cols-2 gap-3">
          <Field label="Họ tên"><input className={inputClass} value={form.full_name} onChange={(e) => set({ full_name: e.target.value })} /></Field>
          <Field label="Số điện thoại"><input className={inputClass} value={form.phone} onChange={(e) => set({ phone: e.target.value })} inputMode="tel" /></Field>
          <Field label="Biết đến qua">
            <select className={inputClass} value={form.source} onChange={(e) => set({ source: e.target.value })}>
              {CUSTOMER_SOURCES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </Field>
          <Field label="Email (nếu có)"><input className={inputClass} value={form.email} onChange={(e) => set({ email: e.target.value })} /></Field>
        </div>
        <Field label="Quan tâm dịch vụ"><input className={inputClass} placeholder="VD: niềng răng, triệt lông, đau vai gáy" value={form.interest} onChange={(e) => set({ interest: e.target.value })} /></Field>
        <Field label="Ghi chú"><textarea className={inputClass} rows={2} value={form.notes} onChange={(e) => set({ notes: e.target.value })} /></Field>
        <label className="flex items-start gap-2 text-sm text-slate-700">
          <input type="checkbox" className="mt-0.5" checked={form.marketing_consent} onChange={(e) => set({ marketing_consent: e.target.checked })} />
          <span>Khách đồng ý nhận tin nhắn và cuộc gọi tư vấn. <span className="text-slate-500">Chỉ đánh dấu khi chính khách đã đồng ý (Nghị định 91/2020).</span></span>
        </label>
      </div>
    </Modal>
  )
}

function SourcesReport({ branch }) {
  const today = todayIn(branch.timezone)
  const [range, setRange] = useState({ start: addDays(today, -89), end: today })
  const [data, error] = useLoad(() => api('/crm/reports/sources', { params: range }), [range.start, range.end])
  const max = Math.max(1, ...(data?.sources || []).map((r) => r.new))
  const preset = (days) => setRange({ start: addDays(today, -(days - 1)), end: today })
  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-end gap-3 p-3">
        <Field label="Từ ngày"><input type="date" className={inputClass} value={range.start} max={range.end} onChange={(e) => setRange((r) => ({ ...r, start: e.target.value }))} /></Field>
        <Field label="Đến ngày"><input type="date" className={inputClass} value={range.end} min={range.start} onChange={(e) => setRange((r) => ({ ...r, end: e.target.value }))} /></Field>
        <div className="flex gap-1 pb-0.5">
          {[[30, '30 ngày'], [90, '90 ngày'], [365, '1 năm']].map(([d, l]) => <Button key={d} variant="ghost" onClick={() => preset(d)}>{l}</Button>)}
        </div>
        <p className="ml-auto max-w-sm text-xs text-slate-500">
          Tính trên khách <b>mới</b> trong khoảng ngày đã chọn: bao nhiêu người đặt lịch, đến làm, và số tiền họ đã trả tới nay.
        </p>
      </Card>
      <ErrorBanner error={error} />
      {data && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <Tile label="Khách mới" value={data.totals.new} />
            <Tile label="Đã đặt lịch" value={`${data.totals.booked_pct}%`} sub={`${data.totals.booked} khách`} />
            <Tile label="Đã đến làm" value={`${data.totals.came_pct}%`} sub={`${data.totals.came} khách`} tone="text-emerald-700" />
            <Tile label="Không thành" value={data.totals.lost} sub={`${data.totals.open} còn đang theo dõi`} />
            <Tile label="Doanh thu từ khách mới" value={vnd(data.totals.revenue_vnd)} />
          </div>
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50">
                  <Th>Nguồn</Th><Th className="w-1/4">Khách mới</Th><Th className="text-right">Đặt lịch</Th><Th className="text-right">Đến làm</Th>
                  <Th className="text-right">Không thành</Th><Th className="text-right">Doanh thu</Th><Th className="text-right">Doanh thu / khách mới</Th>
                </tr>
              </thead>
              <tbody>
                {data.sources.map((r) => (
                  <tr key={r.source} className="border-b border-slate-100">
                    <Td className="font-medium text-slate-900">{sourceLabel(r.source)}</Td>
                    <Td>
                      <div className="flex items-center gap-2">
                        <div className="h-2 rounded-full bg-indigo-500" style={{ width: `${Math.max(4, (r.new / max) * 100)}%` }} />
                        <span className="tabular-nums text-slate-700">{r.new}</span>
                      </div>
                    </Td>
                    <Td className="text-right tabular-nums">{r.booked} <span className="text-slate-400">({r.booked_pct}%)</span></Td>
                    <Td className="text-right tabular-nums">{r.came} <span className="text-slate-400">({r.came_pct}%)</span></Td>
                    <Td className="text-right tabular-nums">{r.lost}</Td>
                    <Td className="text-right tabular-nums">{vnd(r.revenue_vnd)}</Td>
                    <Td className="text-right tabular-nums">{vnd(r.revenue_per_new_vnd)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
            {data.sources.length === 0 && <div className="p-8 text-center text-sm text-slate-500">Không có khách mới trong khoảng này.</div>}
          </Card>
          {data.lost_reasons.length > 0 && (
            <Card className="p-4">
              <h2 className="mb-2 text-sm font-semibold text-slate-900">Lý do khách không thành</h2>
              <ul className="space-y-1 text-sm">
                {data.lost_reasons.map((r) => <li key={r.reason} className="flex justify-between"><span>{r.reason}</span><span className="tabular-nums text-slate-500">{r.count}</span></li>)}
              </ul>
            </Card>
          )}
        </>
      )}
    </div>
  )
}

// --------------------------------------------------------------------------- one customer

function CustomerProfile({ me, branch, customerId }) {
  const [c, error, reload] = useLoad(() => api(`/crm/customers/${customerId}`), [customerId])
  const [tab, setTab] = useState('timeline')
  const [tick, setTick] = useState(0)
  const [handedOver, setHandedOver] = useState(null)
  const changed = () => { reload(); setTick((t) => t + 1) }
  const tz = branch.timezone
  if (handedOver) return <div className="p-4"><HandedOver name={handedOver} href="#/crm" /></div>
  if (error) return <div className="p-4"><ErrorBanner error={error} /><a href="#/crm" className="text-sm text-indigo-700">← Danh sách khách</a></div>
  if (!c) return <Empty>Đang tải…</Empty>

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-7xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-3">
          {CRM_ROLES.includes(me.role) && <a href="#/crm" className="text-sm text-indigo-700 hover:underline">← Khách hàng</a>}
          <h1 className="text-xl font-semibold text-slate-900">{c.full_name}</h1>
          <StageBadge stage={c.stage} />
          <TempBadge row={c} />
          {c.do_not_contact && <Badge className="bg-rose-100 text-rose-800">Không liên hệ</Badge>}
          {c.has_app && <Badge className="bg-teal-100 text-teal-700">Dùng app</Badge>}
          <div className="ml-auto flex gap-2">
            <a href={`#/calendar`} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">Đặt lịch</a>
            {['owner', 'manager', 'receptionist', 'accountant', 'chief_accountant', 'doctor'].includes(me.role) && c.full_view && (
              <a href={`#/cashier/${c.id}`} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">Thu ngân / kế hoạch điều trị</a>
            )}
          </div>
        </div>
        {!c.full_view && (
          <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
            Bạn đang xem phần dành cho người trực tiếp làm dịch vụ cho khách: không có số điện thoại, thanh toán và tin nhắn của khách.
          </p>
        )}

        <div className="grid gap-4 lg:grid-cols-[340px_1fr]">
          <div className="space-y-4">
            <Card className="space-y-2 p-4 text-sm">
              <Info label="Điện thoại">{c.full_view ? <a className="text-indigo-700 hover:underline" href={`tel:${c.phone}`}>{c.phone}</a> : c.phone}</Info>
              {c.email && <Info label="Email">{c.email}</Info>}
              {c.date_of_birth && <Info label="Ngày sinh">{dmy(c.date_of_birth)}</Info>}
              <Info label="Nguồn">{sourceLabel(c.source)}</Info>
              <CollaboratorInfo c={c} onSaved={changed} />
              <Info label="Là khách từ">{fmtDateTime(c.created_at, tz).slice(6)}</Info>
              <Info label="Đã đến làm">{c.visits} lần</Info>
              {c.full_view && <Info label="Đã chi">{vnd(c.paid_vnd)}</Info>}
              {c.next_booking_at && <Info label="Lịch sắp tới"><span className="font-medium text-indigo-700">{fmtDateTime(c.next_booking_at, tz)}</span></Info>}
              {c.full_view && (
                <Info label="Nhận tin tư vấn">{c.marketing_consent ? <span className="text-emerald-700">Đã đồng ý</span> : <span className="text-slate-500">Chưa đồng ý</span>}</Info>
              )}
              {c.notes && <p className="whitespace-pre-wrap rounded-lg bg-slate-50 p-2 text-slate-700">{c.notes}</p>}
              {c.reasons?.length > 0 && (
                <div className="rounded-lg bg-slate-50 p-2 text-xs text-slate-600">
                  <div className="mb-1 font-medium text-slate-700">Vì sao {TEMPS[c.temperature]?.label.toLowerCase()}:</div>
                  <ul className="list-disc pl-4">{c.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
                </div>
              )}
            </Card>
            {c.can_edit_lead && <LeadCard me={me} c={c} tz={tz} onSaved={changed} onHandedOver={() => setHandedOver(c.full_name)} />}
            <ConsentCard c={c} onSaved={changed} />
          </div>

          <div className="space-y-4">
            {canSeeCare(me) && c.full_view && <CustomerTasks key={`tasks-${tick}`} me={me} customer={c} tz={tz} onChanged={changed} />}
            <NoteForm c={c} tz={tz} canFollowUp={c.can_edit_lead} onSaved={changed} />
            <div className="flex gap-1 border-b border-slate-200">
              {[['timeline', 'Dòng thời gian'], ...(c.can_read_records ? [['records', `Hồ sơ dịch vụ (${c.records_count})`], ['charts', 'Sơ đồ & biểu đồ']] : [])].map(([k, l]) => (
                <button key={k} type="button" onClick={() => setTab(k)}
                  className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${tab === k ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-800'}`}>{l}</button>
              ))}
            </div>
            {tab === 'records' && c.can_read_records && <Records c={c} me={me} tz={tz} onChanged={changed} />}
            {tab === 'charts' && c.can_read_records && <CustomerCharts key={tick} customerId={c.id} />}
            {(tab === 'timeline' || !c.can_read_records) && <Timeline customerId={c.id} tz={tz} tick={tick} />}
          </div>
        </div>
      </div>
    </div>
  )
}

/** Mã CTV của khách (KT-002): cộng tác viên giới thiệu khách, được tính hoa hồng CTV trên các dịch vụ khách làm. */
function CollaboratorInfo({ c, onSaved }) {
  const [editing, setEditing] = useState(false)
  const [code, setCode] = useState('')
  const { busy, error, setError, run } = useAction()
  const save = (value) => run(async () => {
    await api(`/customers/${c.id}/collaborator`, { method: 'PUT', body: { code: value } })
    setEditing(false)
    onSaved()
  })
  if (!editing) {
    return (
      <Info label="Mã CTV">
        {c.collaborator_code ? <span className="font-medium">{c.collaborator_code} · {c.collaborator_name}</span>
          : <span className="text-slate-400">Không có</span>}
        {c.can_set_collaborator && (
          <button type="button" className="ml-2 text-xs text-indigo-700 hover:underline"
                  onClick={() => { setCode(c.collaborator_code || ''); setEditing(true) }}>Sửa</button>
        )}
      </Info>
    )
  }
  return (
    <div className="space-y-1">
      <div className="flex items-center gap-2">
        <span className="w-28 shrink-0 text-slate-500">Mã CTV</span>
        <input className={`${inputClass} !py-1`} value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
               placeholder="VD: CTV001" aria-label="Mã CTV" maxLength={40} autoFocus />
        <Button className="!py-1" disabled={busy || !code.trim()} onClick={() => save(code.trim())}>Lưu</Button>
        {c.collaborator_code && <Button className="!py-1" variant="ghost" disabled={busy} onClick={() => save(null)}>Bỏ</Button>}
        <Button className="!py-1" variant="ghost" onClick={() => { setEditing(false); setError(null) }}>Thôi</Button>
      </div>
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </div>
  )
}

function Info({ label, children }) {
  return <div className="flex justify-between gap-3"><span className="text-slate-500">{label}</span><span className="text-right text-slate-800">{children}</span></div>
}

function LeadCard({ me, c, tz, onSaved, onHandedOver }) {
  const [people] = useLoad(() => api('/crm/assignees'), [])
  const [form, setForm] = useState({ stage: c.stage, assigned_user_id: c.assigned_user_id || '', follow_up_at: toLocalInput(c.follow_up_at, tz), interest: c.interest || '', lost_reason: c.lost_reason || '' })
  const { busy, error, run } = useAction()
  useEffect(() => {
    setForm({ stage: c.stage, assigned_user_id: c.assigned_user_id || '', follow_up_at: toLocalInput(c.follow_up_at, tz), interest: c.interest || '', lost_reason: c.lost_reason || '' })
  }, [c, tz])
  const set = (patch) => setForm((f) => ({ ...f, ...patch }))
  const save = () => run(async () => {
    const out = await api(`/crm/customers/${c.id}/lead`, {
      method: 'PATCH',
      body: {
        stage: form.stage, assigned_user_id: form.assigned_user_id || null, interest: form.interest,
        follow_up_at: fromLocalInput(form.follow_up_at, tz), lost_reason: form.stage === 'lost' ? form.lost_reason : null,
      },
    })
    if (out.handed_over) onHandedOver()
    else onSaved()
  })
  const quick = (days) => {
    const day = addDays(todayIn(tz), days)
    set({ follow_up_at: `${day}T09:00` })
  }
  return (
    <Card className="space-y-3 p-4">
      <h2 className="text-sm font-semibold text-slate-900">Chăm sóc khách tiềm năng</h2>
      <ErrorBanner error={error} />
      <Field label="Giai đoạn">
        <select className={inputClass} value={form.stage} onChange={(e) => set({ stage: e.target.value })}>
          {Object.entries(STAGES).map(([k, s]) => <option key={k} value={k}>{s.label}</option>)}
        </select>
      </Field>
      {form.stage === 'lost' && (
        <Field label="Lý do không thành">
          <input className={inputClass} list="lost-reasons" value={form.lost_reason} onChange={(e) => set({ lost_reason: e.target.value })} />
          <datalist id="lost-reasons">{LOST_REASONS.map((r) => <option key={r} value={r} />)}</datalist>
        </Field>
      )}
      <Field label="Người phụ trách">
        <select className={inputClass} value={form.assigned_user_id} onChange={(e) => set({ assigned_user_id: e.target.value })}>
          <option value="">— Chưa giao —</option>
          {(people || []).filter((p) => can(me, 'customers.assign') || p.user_id === me.user_id || p.user_id === c.assigned_user_id)
            .map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name} · {ROLES[p.role]}</option>)}
        </select>
      </Field>
      <Field label="Quan tâm"><input className={inputClass} value={form.interest} onChange={(e) => set({ interest: e.target.value })} placeholder="Dịch vụ khách hỏi" /></Field>
      <Field label="Hẹn gọi lại">
        <input type="datetime-local" className={inputClass} value={form.follow_up_at} onChange={(e) => set({ follow_up_at: e.target.value })} />
        <div className="mt-1 flex gap-1 text-xs">
          {[[1, 'Mai'], [3, '3 ngày'], [7, '1 tuần']].map(([d, l]) => <button key={d} type="button" className="rounded bg-slate-100 px-2 py-0.5 hover:bg-slate-200" onClick={() => quick(d)}>{l}</button>)}
          {form.follow_up_at && <button type="button" className="px-2 py-0.5 text-slate-500 hover:text-slate-800" onClick={() => set({ follow_up_at: '' })}>Bỏ</button>}
        </div>
      </Field>
      <Button variant="primary" className="w-full" disabled={busy || (form.stage === 'lost' && !form.lost_reason.trim())} onClick={save}>Lưu</Button>
    </Card>
  )
}

function ConsentCard({ c, onSaved }) {
  const { busy, error, run } = useAction()
  const toggle = () => run(async () => {
    const giving = !c.health_consent_at
    const text = giving
      ? `Ghi nhận ${c.full_name} đã đồng ý cho phòng khám lưu thông tin sức khỏe (tình trạng, điều trị, ảnh)? Chỉ bấm khi khách đã ký phiếu đồng ý.`
      : `Ghi nhận ${c.full_name} rút lại đồng ý? Hồ sơ cũ vẫn giữ theo quy định, nhưng không ghi thêm được.`
    if (!window.confirm(text)) return
    await api(`/crm/customers/${c.id}/lead`, { method: 'PATCH', body: { health_consent: giving } })
    onSaved()
  })
  return (
    <Card className="space-y-2 p-4 text-sm">
      <h2 className="font-semibold text-slate-900">Đồng ý lưu thông tin sức khỏe</h2>
      <ErrorBanner error={error} />
      {c.health_consent_at
        ? <p className="text-emerald-700">✓ Đã đồng ý từ {fmtDateTime(c.health_consent_at, 'Asia/Ho_Chi_Minh').slice(6)}</p>
        : <p className="text-slate-600">Chưa có. Cần khách đồng ý trước khi ghi hồ sơ dịch vụ (Nghị định 13/2023).</p>}
      {c.can_take_consent && (
        <Button variant={c.health_consent_at ? 'ghost' : 'secondary'} disabled={busy} onClick={toggle}>
          {c.health_consent_at ? 'Khách rút lại đồng ý' : 'Ghi nhận khách đã đồng ý'}
        </Button>
      )}
    </Card>
  )
}

function NoteForm({ c, tz, canFollowUp, onSaved }) {
  const [kind, setKind] = useState('call')
  const [body, setBody] = useState('')
  const [follow, setFollow] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api(`/crm/customers/${c.id}/notes`, {
      method: 'POST', body: { kind, body, follow_up_at: canFollowUp && follow ? zonedIso(addDays(todayIn(tz), Number(follow)), 9 * 60, tz) : null },
    })
    setBody('')
    setFollow('')
    onSaved()
  })
  return (
    <Card className="space-y-2 p-3">
      <ErrorBanner error={error} />
      <div className="flex gap-1">
        {NOTE_KINDS.map(([k, l]) => (
          <button key={k} type="button" onClick={() => setKind(k)}
            className={`rounded-full px-3 py-1 text-xs font-medium ${kind === k ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{l}</button>
        ))}
      </div>
      <textarea className={inputClass} rows={2} value={body} onChange={(e) => setBody(e.target.value)}
        placeholder={kind === 'call' ? 'Nội dung cuộc gọi: khách hỏi gì, đã tư vấn gì, hẹn gì…' : 'Ghi lại để người sau nắm được'} />
      <div className="flex flex-wrap items-center gap-2">
        {canFollowUp && (
          <select className={`${selectClass} py-1`} value={follow} onChange={(e) => setFollow(e.target.value)} aria-label="Hẹn gọi lại">
            <option value="">Không hẹn gọi lại</option>
            <option value="1">Gọi lại ngày mai</option>
            <option value="3">Gọi lại sau 3 ngày</option>
            <option value="7">Gọi lại sau 1 tuần</option>
          </select>
        )}
        <Button variant="primary" className="ml-auto" disabled={busy || !body.trim()} onClick={save}>Lưu ghi chú</Button>
      </div>
    </Card>
  )
}

const KIND_STYLE = {
  booking: ['📅', 'bg-indigo-100'], chat: ['💬', 'bg-violet-100'], call: ['📞', 'bg-sky-100'], payment: ['💵', 'bg-emerald-100'],
  rating: ['⭐', 'bg-amber-100'], recall: ['🔁', 'bg-teal-100'], plan: ['📋', 'bg-slate-100'], note: ['📝', 'bg-slate-100'],
  record: ['🩺', 'bg-rose-100'],
}
const NOTE_ICON = { call: '📞', message: '💬', meeting: '🤝', note: '📝', stage: '➡️', status: '➡️', assign: '👤', visit: '🚶', quote: '📄' }
const RECALL_RESULT = { booked: 'Khách hẹn lịch', call_back: 'Hẹn gọi lại', no_answer: 'Không nghe máy', declined: 'Khách không muốn', wrong_number: 'Sai số', opted_out: 'Yêu cầu không liên hệ', told: 'Đã nhắc', sent: 'Đã gửi tin' }

function Timeline({ customerId, tz, tick }) {
  const [items, error] = useLoad(() => api(`/crm/customers/${customerId}/timeline`), [customerId, tick])
  if (error) return <ErrorBanner error={error} />
  if (!items) return <div className="p-4 text-sm text-slate-500">Đang tải…</div>
  if (items.length === 0) return <Card className="p-6 text-center text-sm text-slate-500">Chưa có tương tác nào.</Card>
  return (
    <Card className="p-4">
      <ol className="relative space-y-4 border-l border-slate-200 pl-6">
        {items.map((i) => {
          const [icon, bg] = KIND_STYLE[i.kind] || ['•', 'bg-slate-100']
          return (
            <li key={`${i.kind}-${i.id}`} className="relative">
              <span className={`absolute -left-[37px] flex h-6 w-6 items-center justify-center rounded-full text-xs ring-4 ring-white ${bg}`}>
                {i.kind === 'note' ? NOTE_ICON[i.note_kind] || icon : icon}
              </span>
              <div className="flex flex-wrap items-baseline gap-x-2 text-sm">
                <span className="font-medium text-slate-900">{i.title}</span>
                {i.kind === 'booking' && BOOKING_STATUS[i.status] && <Badge className={BOOKING_STATUS[i.status].badge}>{BOOKING_STATUS[i.status].label}</Badge>}
                {i.kind === 'chat' && <Badge className={CHANNELS[i.channel]?.className}>{CHANNELS[i.channel]?.label || i.channel}</Badge>}
                {i.kind === 'payment' && <span className={`tabular-nums ${i.status === 'refund' ? 'text-rose-700' : 'text-emerald-700'}`}>{i.status === 'refund' ? '−' : '+'}{vnd(i.amount_vnd)}{i.status === 'voided' && ' (đã hủy)'}</span>}
                {i.kind === 'booking' && <span className="tabular-nums text-slate-500">{vnd(i.amount_vnd)}</span>}
                <span className="ml-auto text-xs text-slate-400">{fmtDateTime(i.at, tz)}</span>
              </div>
              <div className="text-sm text-slate-600">
                {i.kind === 'booking' && <>{i.detail && `với ${i.detail}`}{i.channel && ` · đặt qua ${CHANNELS[i.channel]?.label || i.channel}`}</>}
                {i.kind === 'call' && <>{i.detail}{i.seconds ? ` · ${Math.round(i.seconds / 60)} phút` : ' · không nghe máy'}{i.score_pct != null && ` · chấm ${i.score_pct}%`}</>}
                {i.kind === 'chat' && <>{i.count} tin nhắn{i.detail && ` · chuyển nhân viên`} <a className="text-indigo-700 hover:underline" href={`#/inbox/${i.id}`}>Mở</a></>}
                {i.kind === 'payment' && <>Phiếu {i.detail}</>}
                {i.kind === 'recall' && <>{RECALL_RESULT[i.status] || i.status}{i.detail && ` · ${i.detail}`}</>}
                {i.kind === 'rating' && <>{i.status && `cho ${i.status}`}{i.detail && <span className="block italic">“{i.detail}”</span>}</>}
                {i.kind === 'plan' && <>Kế hoạch điều trị{i.detail && ` · ${i.detail}`}</>}
                {i.kind === 'record' && <>Hồ sơ dịch vụ{i.detail && ` · ${i.detail}`}</>}
                {i.kind === 'note' && <span className="whitespace-pre-wrap">{i.detail}{i.by && <span className="text-xs text-slate-400"> — {i.by}</span>}</span>}
              </div>
            </li>
          )
        })}
      </ol>
    </Card>
  )
}

// --------------------------------------------------------------------------- service records

function Records({ c, me, tz, onChanged }) {
  const [records, error, reload] = useLoad(() => api(`/crm/customers/${c.id}/records`), [c.id])
  const [editing, setEditing] = useState(null)
  const done = () => { setEditing(null); reload(); onChanged() }
  const canWrite = c.can_write_records && Boolean(c.health_consent_at)
  return (
    <div className="space-y-3">
      <ErrorBanner error={error} />
      <div className="flex items-center gap-2 text-xs text-slate-500">
        <span className="mr-auto">🔒 Thông tin sức khỏe: chỉ bác sĩ, kỹ thuật viên đã làm cho khách, quản lý và chủ xem được; mã hóa khi lưu.</span>
        {canWrite && <Button variant="primary" onClick={() => setEditing({})}>+ Ghi hồ sơ</Button>}
      </div>
      {c.can_write_records && !c.health_consent_at && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Khách chưa đồng ý lưu thông tin sức khỏe nên chưa ghi hồ sơ được.</p>
      )}
      {records?.length === 0 && <Card className="p-6 text-center text-sm text-slate-500">Chưa có hồ sơ dịch vụ.</Card>}
      {records?.map((r) => (
        <Card key={r.id} className="space-y-2 p-4">
          <div className="flex flex-wrap items-baseline gap-2">
            <span className="font-semibold text-slate-900">{r.title}</span>
            <Badge>{RECORD_CATEGORIES[r.category]}</Badge>
            <span className="text-sm text-slate-500">{dmy(r.record_day)}{r.employee_name && ` · ${r.employee_name}`}</span>
            {r.editable && <button type="button" className="ml-auto text-sm text-indigo-700 hover:underline" onClick={() => setEditing(r)}>Sửa</button>}
          </div>
          <ChartView category={r.category} chart={r.chart} />
          <RecordText label="Tình trạng" text={r.findings} />
          <RecordText label="Đã làm" text={r.treatment} />
          <RecordText label="Dặn dò" text={r.advice} />
          <RecordFiles record={r} canAdd={r.editable} onAdded={reload} />
          <div className="text-xs text-slate-400">
            Ghi bởi {r.author_name} lúc {fmtDateTime(r.created_at, tz)}{r.updated_at && ` · sửa ${fmtDateTime(r.updated_at, tz)}`}
            {!r.editable && ' · đã khóa (muốn đính chính thì ghi hồ sơ mới)'}
          </div>
        </Card>
      ))}
      {editing && <RecordDialog c={c} me={me} tz={tz} record={editing.id ? editing : null} onClose={() => setEditing(null)} onSaved={done} />}
    </div>
  )
}

function RecordText({ label, text }) {
  if (!text) return null
  return <div className="text-sm"><span className="font-medium text-slate-700">{label}: </span><span className="whitespace-pre-wrap text-slate-700">{text}</span></div>
}

function RecordFiles({ record, canAdd, onAdded }) {
  const [thumbs, setThumbs] = useState({})
  const { busy, error, run } = useAction()
  useEffect(() => {
    let alive = true
    const urls = []
    record.files.filter((f) => f.content_type.startsWith('image/') && f.content_type !== 'image/heic').forEach((f) => {
      apiBlob(`/crm/record-files/${f.id}/content`).then((b) => {
        const url = URL.createObjectURL(b)
        urls.push(url)
        if (alive) setThumbs((t) => ({ ...t, [f.id]: url }))
      }).catch(() => {})
    })
    return () => { alive = false; urls.forEach((u) => URL.revokeObjectURL(u)) }
  }, [record.files])
  const open = (f) => run(async () => {
    const blob = await apiBlob(`/crm/record-files/${f.id}/content`)
    const url = URL.createObjectURL(new Blob([blob], { type: f.content_type }))
    window.open(url, '_blank', 'noopener')
    setTimeout(() => URL.revokeObjectURL(url), 60000)
  })
  const upload = (files) => run(async () => {
    for (const file of files) {
      await api(`/crm/records/${record.id}/files?name=${encodeURIComponent(file.name)}`, { method: 'POST', body: file })
    }
    onAdded()
  })
  if (!record.files.length && !canAdd) return null
  return (
    <div className="space-y-1">
      <ErrorBanner error={error} />
      <div className="flex flex-wrap gap-2">
        {record.files.map((f) => (
          <button key={f.id} type="button" onClick={() => open(f)} title={`${f.name} · ${fileSize(f.size_bytes)}`}
            className="flex h-20 w-20 items-center justify-center overflow-hidden rounded-lg border border-slate-200 bg-slate-50 text-xs text-slate-500 hover:border-indigo-400">
            {thumbs[f.id] ? <img src={thumbs[f.id]} alt={f.name} className="h-full w-full object-cover" /> : <span className="px-1 text-center">📄 {f.name.slice(0, 18)}</span>}
          </button>
        ))}
        {canAdd && (
          <label className={`flex h-20 w-20 cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 text-xs text-slate-500 hover:border-indigo-400 ${busy ? 'opacity-50' : ''}`}>
            <span className="text-lg">＋</span>Ảnh / PDF
            <input type="file" accept="image/*,.heic,application/pdf" multiple className="hidden" disabled={busy}
              onChange={(e) => { upload([...e.target.files]); e.target.value = '' }} />
          </label>
        )}
      </div>
    </div>
  )
}

function RecordDialog({ c, tz, record, onClose, onSaved }) {
  const [visits] = useLoad(() => (record ? Promise.resolve([]) : api(`/crm/customers/${c.id}/timeline`)
    .then((items) => items.filter((i) => i.kind === 'booking' && ['completed', 'checked_in', 'confirmed'].includes(i.status)))), [c.id])
  const [form, setForm] = useState({
    title: record?.title || '', booking_id: '', category: '', record_day: todayIn(tz),
    findings: record?.findings || '', treatment: record?.treatment || '', advice: record?.advice || '',
    chart: record?.chart || null,
  })
  const category = record ? record.category
    : form.category || visits?.find((v) => v.id === form.booking_id)?.record_category || (form.booking_id ? '' : 'other')
  const [summary] = useLoad(() => (category === 'dental' ? api(`/crm/customers/${c.id}/charts`) : Promise.resolve(null)), [c.id, category])
  const { busy, error, run } = useAction()
  const set = (patch) => setForm((f) => ({ ...f, ...patch }))
  const save = () => run(async () => {
    if (record) {
      await api(`/crm/records/${record.id}`, { method: 'PATCH', body: { title: form.title, findings: form.findings, treatment: form.treatment, advice: form.advice, chart: form.chart } })
    } else {
      await api(`/crm/customers/${c.id}/records`, {
        method: 'POST',
        body: { ...form, booking_id: form.booking_id || null, category: form.category || null, record_day: form.booking_id ? null : form.record_day },
      })
    }
    onSaved()
  })
  const pickVisit = (id) => {
    const v = visits?.find((x) => x.id === id)
    set({ booking_id: id, title: form.title || v?.title || '', chart: null })
  }
  return (
    <Modal wide title={record ? 'Sửa hồ sơ dịch vụ' : `Ghi hồ sơ dịch vụ · ${c.full_name}`} onClose={onClose}
      footer={<><Button onClick={onClose}>Hủy</Button><Button variant="primary" disabled={busy || !form.title.trim()} onClick={save}>Lưu hồ sơ</Button></>}>
      <div className="space-y-3">
        <ErrorBanner error={error} />
        {!record && (
          <div className="grid grid-cols-3 gap-3">
            <Field label="Buổi làm">
              <select className={inputClass} value={form.booking_id} onChange={(e) => pickVisit(e.target.value)}>
                <option value="">— Không gắn lịch hẹn —</option>
                {(visits || []).map((v) => <option key={v.id} value={v.id}>{fmtDateTime(v.at, tz)} · {v.title}</option>)}
              </select>
            </Field>
            <Field label="Loại">
              <select className={inputClass} value={form.category} onChange={(e) => set({ category: e.target.value, chart: null })}>
                <option value="">Theo dịch vụ</option>
                {Object.entries(RECORD_CATEGORIES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </Field>
            {!form.booking_id && <Field label="Ngày"><input type="date" className={inputClass} value={form.record_day} onChange={(e) => set({ record_day: e.target.value })} /></Field>}
          </div>
        )}
        <Field label="Tiêu đề"><input className={inputClass} value={form.title} onChange={(e) => set({ title: e.target.value })} placeholder="VD: Trám răng 36 · Laser trẻ hóa buổi 2 · Trị liệu cổ vai gáy buổi 3" /></Field>
        <ChartEditor category={category} value={form.chart} onChange={(update) => setForm((f) => ({ ...f, chart: typeof update === 'function' ? update(f.chart) : update }))}
          current={record ? null : summary?.teeth} />
        <Field label="Tình trạng / khám thấy"><textarea className={inputClass} rows={3} value={form.findings} onChange={(e) => set({ findings: e.target.value })} /></Field>
        <Field label="Đã làm"><textarea className={inputClass} rows={3} value={form.treatment} onChange={(e) => set({ treatment: e.target.value })} /></Field>
        <Field label="Dặn dò khách"><textarea className={inputClass} rows={2} value={form.advice} onChange={(e) => set({ advice: e.target.value })} /></Field>
        <p className="text-xs text-slate-500">Người ghi sửa được trong 24 giờ; sau đó hồ sơ khóa lại, muốn đính chính thì ghi hồ sơ mới. Ảnh và PDF thêm sau khi lưu.</p>
      </div>
    </Modal>
  )
}

