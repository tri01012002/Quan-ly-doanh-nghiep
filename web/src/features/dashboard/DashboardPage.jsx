import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { can, DEPARTMENTS, SERVICE_CATEGORIES, sourceLabel, CUSTOMER_SOURCES } from '../../lib/labels.js'
import { addDays, fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Modal } from '../../components/ui.jsx'
import { BarCell, ColumnChart } from '../../components/charts.jsx'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import KpiView from './KpiView.jsx'
import DefinitionsView from './DefinitionsView.jsx'
import TelesalesView from './TelesalesView.jsx'
import { count, customerHref, daysBetween, dayText, downloadCsv, metricText, pctText, presets } from './common.jsx'

const VIEWS = [['overview', 'Tổng quan'], ['branches', 'Cơ sở'], ['people', 'Nhân sự'], ['sources', 'Nguồn khách'],
  ['services', 'Dịch vụ'], ['telesales', 'Telesales'], ['kpi', 'Chỉ tiêu KPI'], ['definitions', 'Cách tính chỉ số']]
const WITH_FILTERS = ['overview', 'branches', 'people', 'sources', 'services', 'telesales']

// The tiles, by what they are about. "down": a lower figure is better. "now": the state today, not of the period.
const GROUPS = [
  ['Tiền', ['revenue', 'collected', 'debt']],
  ['Khách hàng', ['new_customers', 'uncontacted', 'overdue_follow_up', 'conversion_rate']],
  ['Lịch hẹn và phục vụ', ['bookings', 'show_up_rate', 'served_customers', 'returning_customers']],
  ['Tư vấn và chăm sóc', ['quotes_sent', 'quote_win_rate', 'care_on_time_rate']],
]
const DOWN_IS_GOOD = ['uncontacted', 'overdue_follow_up', 'debt']
const NOW = ['overdue_follow_up']
const FILTERS = ['company_id', 'branch_id', 'department', 'employee_id', 'category', 'source']
const selectClass = 'min-w-0 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm'

export default function DashboardPage({ me, branch, branches, params }) {
  const today = todayIn(branch.timezone)
  const view = VIEWS.some(([k]) => k === params.view) ? params.view : 'overview'
  const [range, setRange] = useState(() => (params.start && params.end ? { start: params.start, end: params.end }
    : { start: `${today.slice(0, 7)}-01`, end: today }))
  const [filters, setFilters] = useState({})
  const [metric, setMetric] = useState(params.metric || null)
  const [definitions] = useLoad(() => api('/dashboard/definitions'), [])
  // A link from the assistant or a notification can carry the period and the figure to open.
  useEffect(() => {
    if (params.start && params.end) setRange({ start: params.start, end: params.end })
    setMetric(params.metric || null)
  }, [params.start, params.end, params.metric])

  const valid = range.start && range.end && range.start <= range.end
  const query = { ...range, ...filters }
  const key = JSON.stringify(query)
  const showsFigures = valid && WITH_FILTERS.includes(view) && view !== 'telesales'
  const [data, error] = useLoad(() => (showsFigures ? api('/dashboard', { params: query }) : Promise.resolve(null)), [key, showsFigures], LIVE)
  const { busy, error: exportError, setError, run } = useAction()

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-7xl space-y-4 p-3 sm:p-6">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold text-slate-900">Điều hành</h1>
          {definitions && !definitions.approved && (
            <a href="#/dashboard?view=definitions" className="rounded-md bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-900 ring-1 ring-amber-200">
              {definitions.changed_since_approval ? 'Cách tính đã đổi, chờ chủ spa duyệt lại' : 'Cách tính chưa được chủ spa duyệt'}
            </a>
          )}
          {WITH_FILTERS.includes(view) && can(me, 'dashboard.export') && (
            <Button className="ml-auto" disabled={busy || !valid} onClick={() => run(() => downloadCsv(view === 'telesales' ? 'telesales' : 'overview', query))}>
              Xuất CSV
            </Button>
          )}
        </div>
        <Tabs view={view} />
        <ErrorBanner error={exportError} onClose={() => setError(null)} />
        {WITH_FILTERS.includes(view) && (
          <FilterBar me={me} today={today} range={range} setRange={setRange} filters={filters} setFilters={setFilters} branches={branches} />
        )}
        {!valid && <p className="text-sm text-rose-700">Chọn ngày bắt đầu trước ngày kết thúc.</p>}
        <ErrorBanner error={error} />
        {showsFigures && !data && !error && <p className="text-sm text-slate-500">Đang tải…</p>}
        {view === 'overview' && data && definitions && (
          <Overview data={data} definitions={definitions} query={query} onOpen={setMetric} />
        )}
        {view === 'branches' && data && <SplitTable title="Theo cơ sở" rows={data.by_branch} name={(r) => (
          <>{r.name}{r.company && <div className="text-xs text-slate-500">{r.company}</div>}</>)} id={(r) => r.branch_id} />}
        {view === 'people' && data && (
          <>
            <SplitTable title="Theo phòng ban" rows={data.by_department} id={(r) => r.department}
                        name={(r) => DEPARTMENTS[r.department] || 'Chưa gắn phòng ban'} />
            <SplitTable title="Theo nhân viên" rows={data.by_employee} id={(r) => r.employee_id}
                        note="Khách mới tính cho người phụ trách khách; lịch hẹn cho người bán (không có thì người làm); doanh thu cho người làm."
                        name={(r) => (<>{r.full_name}{r.department && <div className="text-xs text-slate-500">{DEPARTMENTS[r.department]}</div>}</>)} />
            <Consulting rows={data.consulting} />
          </>
        )}
        {view === 'sources' && data && (
          <>
            <SplitTable title="Theo nguồn khách" rows={data.by_source} id={(r) => r.source} name={(r) => sourceLabel(r.source)} />
            <LostReasons rows={data.lost_reasons} />
          </>
        )}
        {view === 'services' && data && <Services data={data} />}
        {view === 'telesales' && valid && <TelesalesView me={me} query={query} />}
        {view === 'kpi' && <KpiView me={me} branches={branches} today={today} />}
        {view === 'definitions' && <DefinitionsView me={me} tz={branch.timezone} />}
        {metric && valid && <DetailDialog me={me} metric={metric} query={query} tz={branch.timezone} onClose={() => setMetric(null)} />}
      </div>
    </div>
  )
}

function Tabs({ view }) {
  return (
    <div className="flex gap-1 overflow-x-auto rounded-lg border border-slate-200 bg-white p-1" role="navigation" aria-label="Phần điều hành">
      {VIEWS.map(([key, label]) => (
        <a key={key} href={`#/dashboard?view=${key}`} aria-current={view === key ? 'page' : undefined}
           className={`whitespace-nowrap rounded-md px-3 py-1.5 text-sm ${view === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
          {label}
        </a>
      ))}
    </div>
  )
}

function FilterBar({ me, today, range, setRange, filters, setFilters, branches }) {
  const [companies] = useLoad(() => api('/companies'), [])
  const [people] = useLoad(() => api('/employees', { params: { branch_id: filters.branch_id } }).catch(() => []), [filters.branch_id])
  const options = presets(today)
  const active = options.find(([, , s, e]) => s === range.start && e === range.end)?.[0]
  const set = (key) => (e) => setFilters((f) => {
    const next = { ...f, [key]: e.target.value || undefined }
    if (key === 'company_id') next.branch_id = undefined
    if (key === 'branch_id' || key === 'department') next.employee_id = undefined
    return next
  })
  const inCompany = branches.filter((b) => !filters.company_id || b.company_id === filters.company_id)
  const used = FILTERS.filter((k) => filters[k]).length
  const pick = (key, label, values) => (
    <select className={selectClass} value={filters[key] || ''} onChange={set(key)} aria-label={label}>
      <option value="">{label}: tất cả</option>
      {values.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
    </select>
  )
  return (
    <Card className="space-y-2 p-3">
      <div className="flex flex-wrap items-center gap-2">
        {options.map(([key, label, start, end]) => (
          <button key={key} type="button" aria-pressed={active === key} onClick={() => setRange({ start, end })}
                  className={`rounded-lg border px-2.5 py-1 text-sm ${active === key ? 'border-indigo-600 bg-indigo-50 text-indigo-800' : 'border-slate-300 text-slate-600 hover:bg-slate-50'}`}>
            {label}
          </button>
        ))}
        <span className="flex items-center gap-1 text-sm text-slate-500">
          <input type="date" aria-label="Từ ngày" className={selectClass} value={range.start} max={today} onChange={(e) => setRange((r) => ({ ...r, start: e.target.value }))} />
          –
          <input type="date" aria-label="Đến ngày" className={selectClass} value={range.end} max={today} onChange={(e) => setRange((r) => ({ ...r, end: e.target.value }))} />
        </span>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
        {companies?.length > 0 && pick('company_id', 'Công ty', companies.map((c) => [c.id, c.brand || c.name]))}
        {pick('branch_id', 'Cơ sở', inCompany.map((b) => [b.id, b.name]))}
        {pick('department', 'Phòng ban', Object.entries(DEPARTMENTS))}
        {pick('employee_id', 'Nhân viên', (people || []).filter((p) => !filters.department || p.department === filters.department).map((p) => [p.id, p.full_name]))}
        {pick('category', 'Nhóm dịch vụ', Object.entries(SERVICE_CATEGORIES))}
        {pick('source', 'Nguồn khách', CUSTOMER_SOURCES)}
        {used > 0 && <Button variant="ghost" onClick={() => setFilters({})}>Bỏ {used} bộ lọc</Button>}
      </div>
      {!me.all_branches && <p className="text-xs text-slate-500">Tài khoản của bạn chỉ xem số liệu cơ sở được giao.</p>}
    </Card>
  )
}

function Overview({ data, definitions, query, onOpen }) {
  const days = daysBetween(query.start, query.end)
  const before = { ...query, start: addDays(query.start, -days), end: addDays(query.start, -1) }
  const [previous] = useLoad(() => api('/dashboard', { params: before }).catch(() => null), [JSON.stringify(before)])
  const [asTable, setAsTable] = useState(false)
  const byKey = Object.fromEntries(definitions.metrics.map((m) => [m.key, m]))
  const { group, rows } = data.series
  const label = (p) => (group === 'month' ? `${p.slice(5)}/${p.slice(2, 4)}` : p.slice(5).split('-').reverse().join('/'))
  const title = (p) => (group === 'month' ? `Tháng ${p.slice(5)}/${p.slice(0, 4)}` : group === 'week' ? `Tuần từ ${dayText(p)}` : dayText(p))
  const charts = [['revenue_vnd', 'Doanh thu (đ)', vnd], ['new_customers', 'Khách mới', count], ['bookings', 'Lịch hẹn được đặt', count], ['showed_up', 'Khách đến', count]]
  const per = { day: 'ngày', week: 'tuần', month: 'tháng' }[group]
  return (
    <>
      <div className="grid gap-4 lg:grid-cols-2">
        {GROUPS.map(([name, keys]) => (
          <Card key={name} className="p-3">
            <h2 className="mb-2 text-sm font-semibold text-slate-900">{name}</h2>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-[repeat(auto-fit,minmax(8.5rem,1fr))]">
              {keys.map((k) => (
                <Figure key={k} metric={byKey[k]} value={data.metrics[k]} previous={NOW.includes(k) ? undefined : previous?.metrics[k]}
                        downIsGood={DOWN_IS_GOOD.includes(k)} onOpen={() => onOpen(k)} />
              ))}
            </div>
          </Card>
        ))}
      </div>
      <p className="text-xs text-slate-500">
        Bấm một con số để xem danh sách tạo ra nó. Mức tăng giảm so với {days === 1 ? 'ngày' : `${days} ngày`} liền trước ({dayText(before.start)} – {dayText(before.end)}).
      </p>
      <Card className="p-4">
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-slate-900">Diễn biến theo {per}</h2>
          <button type="button" className="text-sm text-indigo-700 hover:underline" onClick={() => setAsTable((v) => !v)}>{asTable ? 'Xem biểu đồ' : 'Xem bảng số'}</button>
        </div>
        {asTable ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr><Th>{per[0].toUpperCase() + per.slice(1)}</Th>{charts.map(([k, t]) => <Th key={k} className="text-right">{t}</Th>)}</tr></thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.period}><Td>{title(r.period)}</Td>{charts.map(([k, , f]) => <Td key={k} className="text-right tabular-nums">{f(r[k])}</Td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="grid gap-x-6 gap-y-5 md:grid-cols-2">
            {charts.map(([k, t, f]) => (
              <ColumnChart key={k} title={t} format={f} rows={rows.map((r) => ({ key: r.period, label: label(r.period), title: title(r.period), value: r[k] }))} />
            ))}
          </div>
        )}
      </Card>
    </>
  )
}

function Figure({ metric, value, previous, downIsGood, onOpen }) {
  const change = value == null || previous == null ? null : value - previous
  const good = change != null && change !== 0 && (change > 0) !== downIsGood
  const text = change == null ? null : change === 0 ? 'Không đổi'
    : metric.unit === 'pct' ? `${change > 0 ? '+' : '−'}${pctText(Math.abs(Math.round(change * 10) / 10)).replace('%', '')} điểm %`
    : `${change > 0 ? '+' : '−'}${metricText(metric.unit, Math.abs(change))}`
  return (
    <button type="button" onClick={onOpen} title={metric.formula}
            className="rounded-lg border border-slate-200 bg-white p-2.5 text-left transition hover:border-indigo-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500">
      <span className="block text-xs text-slate-600">{metric.label}</span>
      <span className="mt-1 block text-lg font-semibold leading-tight text-slate-900">{metricText(metric.unit, value)}</span>
      {text && <span className={`mt-0.5 block text-xs ${change === 0 ? 'text-slate-500' : good ? 'text-emerald-700' : 'text-rose-700'}`}>{text}</span>}
    </button>
  )
}

function SplitTable({ title, rows, name, id, note }) {
  const max = Math.max(...rows.map((r) => r.revenue_vnd), 0)
  return (
    <Card className="overflow-hidden">
      <h2 className="px-3 pt-3 text-sm font-semibold text-slate-900">{title}</h2>
      {note && <p className="px-3 pt-1 text-xs text-slate-500">{note}</p>}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr>
            <Th /><Th className="text-right">Khách mới</Th><Th className="text-right">Chuyển đổi</Th><Th className="text-right">Lịch hẹn</Th>
            <Th className="text-right">Tỷ lệ đến</Th><Th className="text-right">Lượt dịch vụ</Th><Th className="text-right">Doanh thu</Th>
          </tr></thead>
          <tbody className="divide-y divide-slate-100">
            {!rows.length && <tr><Td colSpan={7} className="text-center text-slate-500">Chưa có số liệu trong khoảng này.</Td></tr>}
            {rows.map((r) => (
              <tr key={id(r) || 'none'}>
                <Td className="font-medium">{name(r)}</Td>
                <Td className="text-right tabular-nums">{count(r.new_customers)}</Td>
                <Td className="whitespace-nowrap text-right tabular-nums">{pctText(r.conversion_rate_pct)}<div className="text-xs text-slate-500">{r.converted} khách</div></Td>
                <Td className="text-right tabular-nums">{count(r.bookings)}</Td>
                <Td className="whitespace-nowrap text-right tabular-nums">{pctText(r.show_up_rate_pct)}<div className="text-xs text-slate-500">{r.showed_up}/{r.showed_up + r.no_show}</div></Td>
                <Td className="text-right tabular-nums">{count(r.services)}</Td>
                <Td><BarCell value={r.revenue_vnd} max={max}>{vnd(r.revenue_vnd)}</BarCell></Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Consulting({ rows }) {
  return (
    <Card className="overflow-hidden">
      <h2 className="px-3 pt-3 text-sm font-semibold text-slate-900">Kết quả tư vấn (báo giá)</h2>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr><Th>Người lập</Th><Th className="text-right">Báo giá</Th><Th className="text-right">Đã chốt</Th><Th className="text-right">Tỷ lệ chốt</Th><Th className="text-right">Giá trị báo</Th><Th className="text-right">Giá trị chốt</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {!rows.length && <tr><Td colSpan={6} className="text-center text-slate-500">Chưa có báo giá nào trong khoảng này.</Td></tr>}
            {rows.map((r) => (
              <tr key={r.user_id || 'none'}>
                <Td className="font-medium">{r.full_name}</Td><Td className="text-right tabular-nums">{r.quotes}</Td><Td className="text-right tabular-nums">{r.accepted}</Td>
                <Td className="text-right tabular-nums">{pctText(r.win_rate_pct)}</Td><Td className="text-right tabular-nums">{vnd(r.value_vnd)}</Td>
                <Td className="text-right tabular-nums">{vnd(r.accepted_vnd)}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function LostReasons({ rows }) {
  const max = Math.max(...rows.map((r) => r.customers), 0)
  return (
    <Card className="p-4">
      <h2 className="text-sm font-semibold text-slate-900">Lý do khách không mua</h2>
      <p className="mb-3 text-xs text-slate-500">Khách mới trong kỳ đang ở trạng thái Từ chối.</p>
      {!rows.length && <p className="text-sm text-slate-500">Không có khách nào từ chối.</p>}
      <ul className="space-y-2">
        {rows.map((r) => (
          <li key={r.reason} className="grid grid-cols-[1fr_9rem] items-center gap-3 text-sm">
            <span>{r.reason}</span><BarCell value={r.customers} max={max}>{r.customers} khách</BarCell>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function Services({ data }) {
  const max = Math.max(...data.by_service.map((r) => r.revenue_vnd), 0)
  const catMax = Math.max(...data.by_category.map((r) => r.revenue_vnd), 0)
  return (
    <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
      <Card className="overflow-hidden">
        <h2 className="px-3 pt-3 text-sm font-semibold text-slate-900">Theo dịch vụ</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><Th>Dịch vụ</Th><Th className="text-right">Lượt</Th><Th className="text-right">Khách</Th><Th className="text-right">Doanh thu</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {!data.by_service.length && <tr><Td colSpan={4} className="text-center text-slate-500">Chưa có dịch vụ nào làm xong trong khoảng này.</Td></tr>}
              {data.by_service.map((r) => (
                <tr key={r.service_id}>
                  <Td className="font-medium">{r.name}<div className="text-xs font-normal text-slate-500">{SERVICE_CATEGORIES[r.category]}</div></Td>
                  <Td className="text-right tabular-nums">{r.services}</Td><Td className="text-right tabular-nums">{r.customers}</Td>
                  <Td><BarCell value={r.revenue_vnd} max={max}>{vnd(r.revenue_vnd)}</BarCell></Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card className="self-start p-4">
        <h2 className="mb-3 text-sm font-semibold text-slate-900">Theo nhóm dịch vụ</h2>
        <ul className="space-y-3">
          {data.by_category.map((r) => (
            <li key={r.category} className="text-sm"><span>{SERVICE_CATEGORIES[r.category] || 'Khác'} · {r.services} lượt</span>
              <BarCell value={r.revenue_vnd} max={catMax}>{vnd(r.revenue_vnd)}</BarCell></li>
          ))}
        </ul>
      </Card>
    </div>
  )
}

/** The rows one figure is made of, so anybody can check it. */
function DetailDialog({ me, metric, query, tz, onClose }) {
  const [data, error] = useLoad(() => api(`/dashboard/detail/${metric}`, { params: query }), [metric, JSON.stringify(query)])
  const { busy, error: exportError, run } = useAction()
  const rate = data?.unit === 'pct'
  return (
    <Modal wide title={data ? `${data.label}: ${metricText(data.unit, data.value)}` : 'Đang tải…'} onClose={onClose}
           footer={<>
             {can(me, 'dashboard.export') && <Button className="mr-auto" disabled={busy || !data} onClick={() => run(() => downloadCsv(`detail:${metric}`, query))}>Xuất CSV</Button>}
             <Button onClick={onClose}>Đóng</Button>
           </>}>
      <ErrorBanner error={error || exportError} />
      {data && (
        <>
          <p className="text-sm text-slate-600">{data.formula}. Từ {dayText(query.start)} đến {dayText(query.end)}.</p>
          {data.value == null && !data.rows.length && <p className="text-sm text-slate-500">Chỉ số này không tính được cho bộ lọc đang chọn, hoặc kỳ này chưa có dữ liệu.</p>}
          <p className="text-sm font-medium">{rate ? `${data.counted} trong ${data.total} dòng được tính` : `${data.total} dòng`}{data.total > data.rows.length && `, đang hiện ${data.rows.length} dòng đầu`}</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr><Th>Khách hàng</Th><Th>Thời điểm</Th><Th>Nội dung</Th>{data.unit === 'vnd' && <Th className="text-right">Số tiền</Th>}{rate && <Th>Được tính</Th>}</tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data.rows.map((r, i) => (
                  <tr key={`${r.customer_id}-${i}`}>
                    <Td>{r.customer_id ? <a className="font-medium text-indigo-700 hover:underline" href={customerHref(me, r.customer_id)}>{r.customer_name}</a> : <span className="text-slate-500">{r.customer_name || '–'}</span>}</Td>
                    <Td className="whitespace-nowrap">{r.at ? fmtDateTime(r.at, tz) : '–'}</Td>
                    <Td>{r.text}</Td>
                    {data.unit === 'vnd' && <Td className="whitespace-nowrap text-right tabular-nums">{vnd(r.amount_vnd)}</Td>}
                    {rate && <Td>{r.counted ? 'Có' : 'Không'}</Td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Modal>
  )
}

