import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { addDays, todayIn, vnd } from '../../lib/time.js'
import { ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, LIVE, Td, Th, useLoad } from '../settings/common.jsx'
import { dmy, Tile } from '../cashier/common.jsx'
import { EXPENSE_CATEGORIES } from '../stock/common.js'
import { TrendChart } from './TrendChart.jsx'

export const canSeeProfit = (me) => can(me, 'reports.accounting') // Excel: xem báo cáo kế toán

const pct = (v) => (v == null ? '—' : `${String(v).replace('.', ',')}%`)
const num = (v) => String(v).replace('.', ',')
const change = (cur, prev) => (prev ? Math.round(((cur - prev) * 1000) / Math.abs(prev)) / 10 : null)
const SEVERITY = {
  high: { label: 'Nghiêm trọng', box: 'border-rose-200 bg-rose-50', badge: 'bg-rose-600 text-white', icon: '!' },
  medium: { label: 'Cần chú ý', box: 'border-amber-200 bg-amber-50', badge: 'bg-amber-500 text-white', icon: '▲' },
  info: { label: 'Gợi ý', box: 'border-slate-200 bg-white', badge: 'bg-slate-500 text-white', icon: 'i' },
}
const TABS = [['services', 'Dịch vụ'], ['people', 'Người làm'], ['sources', 'Nguồn khách'], ['quotes', 'Báo giá'], ['hours', 'Giờ trong ngày']]

function periods(today) {
  const first = `${today.slice(0, 8)}01`
  const lastMonthEnd = addDays(first, -1)
  return [
    ['today', 'Hôm nay', today, today],
    ['7d', '7 ngày', addDays(today, -6), today],
    ['month', 'Tháng này', first, today],
    ['last', 'Tháng trước', `${lastMonthEnd.slice(0, 8)}01`, lastMonthEnd],
    ['90d', '90 ngày', addDays(today, -89), today],
  ]
}

export default function ProfitPage({ branch }) {
  const today = todayIn(branch.timezone)
  const options = periods(today)
  const [range, setRange] = useState({ key: 'month', start: options[2][2], end: options[2][3] })
  const [tab, setTab] = useState('services')
  const [data, error] = useLoad(() => api('/profit', { params: { branch_id: branch.id, start: range.start, end: range.end } }),
    [branch.id, range.start, range.end], LIVE)
  const [trend, trendError] = useLoad(() => api('/profit/trend', { params: { branch_id: branch.id, months: 6 } }), [branch.id])
  const setCustom = (key) => (e) => e.target.value && setRange((r) => ({ ...r, key: 'custom', [key]: e.target.value }))

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">Lãi lỗ</h1>
          <nav className="flex flex-wrap rounded-lg border border-slate-200 bg-white p-0.5 text-sm" aria-label="Kỳ báo cáo">
            {options.map(([key, label, start, end]) => (
              <button key={key} type="button" onClick={() => setRange({ key, start, end })} aria-current={range.key === key ? 'true' : undefined}
                      className={`rounded-md px-3 py-1 ${range.key === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>{label}</button>
            ))}
          </nav>
          <div className="flex items-center gap-1 text-sm text-slate-500">
            <div className="w-40"><input type="date" className={inputClass} value={range.start} onChange={setCustom('start')} aria-label="Từ ngày" /></div>
            –
            <div className="w-40"><input type="date" className={inputClass} value={range.end} onChange={setCustom('end')} aria-label="Đến ngày" /></div>
          </div>
        </div>
        <ErrorBanner error={error || trendError} />
        {data && (
          <>
            <Tiles data={data} />
            <Findings findings={data.findings} />
            <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
              <Statement data={data} />
              <Card className="p-4">
                <h2 className="text-sm font-medium text-slate-700">6 tháng gần đây</h2>
                {trend && <TrendChart months={trend} />}
              </Card>
            </div>
            <div className="flex flex-wrap rounded-lg border border-slate-200 bg-white p-0.5 text-sm" role="tablist" aria-label="Phân tích">
              {TABS.map(([key, label]) => (
                <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
                        className={`rounded-md px-3 py-1 ${tab === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>{label}</button>
              ))}
            </div>
            {tab === 'services' && <Services rows={data.services} />}
            {tab === 'people' && <People rows={data.people} />}
            {tab === 'sources' && <Sources rows={data.sources} marketing={data.expenses_by_category.marketing || 0} />}
            {tab === 'quotes' && <Quotes q={data.quotes} />}
            {tab === 'hours' && <Hours rows={data.by_hour} total={data.utilization_pct} />}
          </>
        )}
      </div>
    </div>
  )
}

function Tiles({ data }) {
  const prev = data.previous
  const vs = (cur, old) => {
    const c = change(cur, old)
    return c == null ? 'kỳ trước chưa có số' : `${c >= 0 ? '+' : ''}${pct(c)} so với kỳ trước (${vnd(old)})`
  }
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <Tile label="Doanh thu (việc đã làm)" value={vnd(data.revenue_vnd)} sub={vs(data.revenue_vnd, prev.revenue_vnd)} />
      <Tile label="Lãi gộp" value={vnd(data.gross_profit_vnd)} tone={data.gross_profit_vnd < 0 ? 'text-rose-700' : ''}
            sub={`biên ${pct(data.gross_margin_pct)} · sau vật tư, labo, hoa hồng`} />
      <Tile label="Chi phí vận hành" value={vnd(data.expenses_vnd)} sub="thuê, lương, điện nước, quảng cáo… chia theo ngày" />
      <Tile label="Lãi ròng" value={vnd(data.net_profit_vnd)} tone={data.net_profit_vnd < 0 ? 'text-rose-700' : 'text-emerald-700'}
            sub={`${vs(data.net_profit_vnd, prev.net_profit_vnd)} · tiền thu thực tế ${vnd(data.collected_vnd)}`} />
    </div>
  )
}

function Findings({ findings }) {
  if (!findings.length) {
    return <Card className="p-4 text-sm text-emerald-700">Không thấy điểm yếu nào theo các ngưỡng đang dùng trong kỳ này.</Card>
  }
  return (
    <section aria-label="Cần xem lại" className="space-y-2">
      <h2 className="text-sm font-medium text-slate-700">Cần xem lại ({findings.length})</h2>
      <div className="grid gap-2 md:grid-cols-2">
        {findings.map((f, i) => {
          const s = SEVERITY[f.severity]
          return (
            <div key={i} className={`rounded-xl border p-3 text-sm ${s.box}`}>
              <div className="flex items-start gap-2">
                <span className={`mt-0.5 inline-flex shrink-0 items-center gap-1 rounded px-1.5 text-xs font-medium ${s.badge}`}>
                  <span aria-hidden="true">{s.icon}</span>{s.label}
                </span>
                <span className="font-medium text-slate-900">{f.title}</span>
              </div>
              <p className="mt-1 text-slate-700">{f.detail}</p>
              {f.causes.length > 0 && (
                <div className="mt-1"><span className="text-xs font-medium uppercase tracking-wide text-slate-500">Nguyên nhân có thể</span>
                  <ul className="list-disc pl-5 text-slate-700">{f.causes.map((c, j) => <li key={j}>{c}</li>)}</ul></div>
              )}
              {f.actions.length > 0 && (
                <div className="mt-1"><span className="text-xs font-medium uppercase tracking-wide text-slate-500">Nên làm</span>
                  <ul className="list-disc pl-5 text-slate-700">{f.actions.map((c, j) => <li key={j}>{c}</li>)}</ul></div>
              )}
            </div>
          )
        })}
      </div>
    </section>
  )
}

function Line({ label, value, sign, strong, note }) {
  return (
    <div className={`flex justify-between gap-3 py-1.5 ${strong ? 'font-semibold text-slate-900' : 'text-slate-700'}`}>
      <dt>{label}{note && <div className="text-xs font-normal text-slate-500">{note}</div>}</dt>
      <dd className={`whitespace-nowrap tabular-nums ${value < 0 && strong ? 'text-rose-700' : ''}`}>{sign && value ? `${sign} ` : ''}{vnd(Math.abs(value) * (strong ? Math.sign(value) || 1 : 1))}</dd>
    </div>
  )
}

function Statement({ data }) {
  const estimated = data.estimated_fixed.reduce((s, e) => s + e.amount_vnd, 0)
  return (
    <Card className="p-4">
      <h2 className="text-sm font-medium text-slate-700">Báo cáo lãi lỗ {dmy(data.start_day)} – {dmy(data.end_day)}</h2>
      <dl className="mt-2 divide-y divide-slate-100 text-sm">
        <Line label="Doanh thu" value={data.revenue_vnd} strong
              note={`${data.jobs} lượt làm · giá niêm yết ${vnd(data.list_vnd)}, giảm ${vnd(data.discount_vnd)}`} />
        <Line label="Vật tư theo định mức" value={data.materials_vnd} sign="−"
              note={data.unallocated_materials_vnd ? `gồm ${vnd(data.unallocated_materials_vnd)} xuất dùng không gắn việc` : null} />
        <Line label="Labo" value={data.lab_vnd} sign="−"
              note={[data.unallocated_lab_vnd ? `gồm ${vnd(data.unallocated_lab_vnd)} đã lắp hoặc phải làm lại, không gắn kế hoạch` : '',
                data.lab_waiting_vnd ? `chưa tính ${vnd(data.lab_waiting_vnd)} labo đã nhận nhưng chưa lắp / chưa làm xong` : ''].filter(Boolean).join(' · ') || null} />
        <Line label="Hoa hồng bác sĩ / KTV" value={data.commission_performer_vnd} sign="−" />
        <Line label="Hoa hồng phụ tá" value={data.commission_assistant_vnd} sign="−" />
        <Line label="Hoa hồng tư vấn" value={data.commission_seller_vnd} sign="−" />
        <Line label="Hoa hồng giới thiệu" value={data.commission_referrer_vnd} sign="−" />
        <Line label="Hoa hồng cộng tác viên (CTV)" value={data.commission_collaborator_vnd} sign="−" />
        <Line label="Lãi gộp" value={data.gross_profit_vnd} strong note={`biên ${pct(data.gross_margin_pct)}`} />
        {Object.entries(data.expenses_by_category).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
          <Line key={k} label={EXPENSE_CATEGORIES[k] || k} value={v} sign="−" />
        ))}
        {data.stock_loss_vnd !== 0 && <Line label="Hao hụt kho (kiểm kê, hủy hàng)" value={data.stock_loss_vnd} sign={data.stock_loss_vnd > 0 ? '−' : '+'} />}
        <Line label="Lãi ròng" value={data.net_profit_vnd} strong note={`biên ${pct(data.net_margin_pct)}`} />
      </dl>
      <p className="mt-2 text-xs text-slate-500">
        Doanh thu là việc đã làm trong kỳ (không phải tiền đã thu). Chi phí của tháng chia đều theo ngày.
        {estimated > 0 && ` Gồm ${vnd(estimated)} chi cố định chưa trả (ước tính: ${data.estimated_fixed.map((e) => e.name).join(', ')}).`}
        {' '}Trả tiền nhà cung cấp không tính là chi phí: chi phí là vật tư đã dùng.
      </p>
    </Card>
  )
}

const marginTone = (m) => (m == null ? '' : m < 0 ? 'text-rose-700 font-medium' : m < 20 ? 'text-amber-700 font-medium' : '')

function Services({ rows }) {
  if (!rows.length) return <Card className="p-4 text-sm text-slate-500">Chưa có việc nào trong kỳ.</Card>
  return (
    <Card className="overflow-x-auto">
      <p className="px-3 pt-3 text-xs text-slate-500">
        Lãi thật = doanh thu (giá khách trả) − vật tư − labo − hoa hồng bác sĩ / KTV − hoa hồng phụ tá − hoa hồng tư vấn, giới thiệu, CTV.
        Dịch vụ bán nhiều mà lãi ít sẽ hiện biên thấp.
      </p>
      <table className="w-full text-sm">
        <thead><tr><Th>Dịch vụ</Th><Th className="text-right">Lượt</Th><Th className="text-right">Doanh thu</Th><Th className="text-right">Giảm giá</Th><Th className="text-right">Vật tư</Th><Th className="text-right">Labo</Th><Th className="text-right">HH bác sĩ / KTV</Th><Th className="text-right">HH phụ tá</Th><Th className="text-right">HH tư vấn, giới thiệu, CTV</Th><Th className="text-right">Lãi thật</Th><Th className="text-right">Biên</Th><Th className="text-right">Đánh giá</Th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((s) => (
            <tr key={s.service_id || 'none'}>
              <Td className="font-medium">{s.name}</Td>
              <Td className="text-right tabular-nums">{s.jobs}</Td>
              <Td className="text-right tabular-nums">{vnd(s.revenue_vnd)}</Td>
              <Td className="text-right tabular-nums text-slate-500">{s.discount_vnd ? `${vnd(s.discount_vnd)} (${pct(s.discount_pct)})` : '—'}</Td>
              <Td className="text-right tabular-nums">{vnd(s.materials_vnd)}</Td>
              <Td className="text-right tabular-nums">{vnd(s.lab_vnd)}</Td>
              <Td className="text-right tabular-nums">{vnd(s.commission_performer_vnd)}</Td>
              <Td className="text-right tabular-nums">{vnd(s.commission_assistant_vnd)}</Td>
              <Td className="text-right tabular-nums">{vnd((s.commission_seller_vnd || 0) + (s.commission_referrer_vnd || 0) + (s.commission_collaborator_vnd || 0))}</Td>
              <Td className="text-right font-medium tabular-nums">{vnd(s.gross_profit_vnd)}</Td>
              <Td className={`text-right tabular-nums ${marginTone(s.margin_pct)}`}>{pct(s.margin_pct)}</Td>
              <Td className="text-right tabular-nums">{s.ratings ? `${String(s.rating_avg).replace('.', ',')}/5 (${s.ratings})` : '—'}</Td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

function People({ rows }) {
  if (!rows.length) return <Card className="p-4 text-sm text-slate-500">Chưa có số liệu.</Card>
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr><Th>Người làm</Th><Th className="text-right">Lượt</Th><Th className="text-right">Doanh thu</Th><Th className="text-right">Lãi gộp</Th><Th className="text-right">Giờ có khách / giờ ca</Th><Th className="text-right">Doanh thu / giờ</Th><Th className="text-right">Giảm giá</Th><Th className="text-right">Chốt báo giá</Th><Th className="text-right">Không đến</Th><Th className="text-right">Đánh giá</Th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((p) => (
            <tr key={p.employee_id || 'none'}>
              <Td className="font-medium">{p.name}</Td>
              <Td className="text-right tabular-nums">{p.jobs}</Td>
              <Td className="text-right tabular-nums">{vnd(p.revenue_vnd)}</Td>
              <Td className="text-right tabular-nums">{vnd(p.gross_profit_vnd)}</Td>
              <Td className="whitespace-nowrap text-right tabular-nums">{p.shift_hours ? `${num(p.booked_hours)} / ${num(p.shift_hours)} (${pct(p.utilization_pct)})` : '—'}</Td>
              <Td className="text-right tabular-nums">{p.revenue_per_hour_vnd ? vnd(p.revenue_per_hour_vnd) : '—'}</Td>
              <Td className="text-right tabular-nums">{p.discount_vnd ? pct(p.discount_pct) : '—'}</Td>
              <Td className="text-right tabular-nums">{p.quote_conversion_pct != null ? `${pct(p.quote_conversion_pct)} (${p.quote_won}/${p.quote_won + p.quote_lost})` : '—'}</Td>
              <Td className="text-right tabular-nums">{p.no_show || '—'}</Td>
              <Td className="text-right tabular-nums">{p.ratings ? `${String(p.rating_avg).replace('.', ',')}/5` : '—'}</Td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

function Sources({ rows, marketing }) {
  const fresh = rows.reduce((s, r) => s + r.new_customers, 0)
  return (
    <Card className="overflow-x-auto">
      <p className="px-4 pt-3 text-sm text-slate-600">
        Chi quảng cáo trong kỳ {vnd(marketing)}{fresh ? ` · ${fresh} khách mới → ${vnd(Math.round(marketing / fresh))} mỗi khách mới` : ''}.
        Khách mới: lần đầu làm dịch vụ rơi vào kỳ này.
      </p>
      {rows.length === 0 ? <p className="p-4 text-sm text-slate-500">Chưa có số liệu.</p> : (
        <table className="w-full text-sm">
          <thead><tr><Th>Nguồn</Th><Th className="text-right">Khách</Th><Th className="text-right">Khách mới</Th><Th className="text-right">Lượt</Th><Th className="text-right">Doanh thu</Th><Th className="text-right">Doanh thu / khách</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((r) => (
              <tr key={r.source}>
                <Td className="font-medium">{r.label}</Td>
                <Td className="text-right tabular-nums">{r.customers}</Td>
                <Td className="text-right tabular-nums">{r.new_customers}</Td>
                <Td className="text-right tabular-nums">{r.jobs}</Td>
                <Td className="text-right tabular-nums">{vnd(r.revenue_vnd)}</Td>
                <Td className="text-right tabular-nums">{vnd(r.revenue_per_customer_vnd)}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Card>
  )
}

function Quotes({ q }) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="space-y-2 p-4 text-sm">
        <h2 className="font-medium text-slate-700">Báo giá lập trong kỳ: {q.made}</h2>
        <div className="flex flex-wrap gap-x-6">
          <span>Đồng ý <b className="tabular-nums">{q.won}</b> ({vnd(q.won_vnd)})</span>
          <span>Từ chối <b className="tabular-nums">{q.lost}</b> ({vnd(q.lost_vnd)})</span>
          <span>Đang chờ <b className="tabular-nums">{q.waiting}</b> ({vnd(q.waiting_vnd)})</span>
        </div>
        <p>Tỷ lệ chốt: <b>{pct(q.conversion_pct)}</b> <span className="text-slate-500">(đồng ý / đã quyết định)</span></p>
        {q.reasons.length > 0 && (
          <div><div className="text-xs font-medium uppercase tracking-wide text-slate-500">Lý do khách từ chối</div>
            <ul className="list-disc pl-5">{q.reasons.map((r) => <li key={r.reason}>{r.reason}: {r.count}</li>)}</ul></div>
        )}
        {q.by_doctor.length > 0 && (
          <table className="w-full">
            <thead><tr><Th>Người tư vấn</Th><Th className="text-right">Đồng ý</Th><Th className="text-right">Từ chối</Th><Th className="text-right">Chờ</Th><Th className="text-right">Tỷ lệ</Th></tr></thead>
            <tbody>{q.by_doctor.map((d) => (
              <tr key={d.employee_id || 'none'}><Td>{d.name}</Td><Td className="text-right">{d.won}</Td><Td className="text-right">{d.lost}</Td><Td className="text-right">{d.waiting}</Td><Td className="text-right">{pct(d.conversion_pct)}</Td></tr>
            ))}</tbody>
          </table>
        )}
      </Card>
      <Card className="p-4 text-sm">
        <h2 className="font-medium text-slate-700">Báo giá đang chờ: gọi lại</h2>
        {q.waiting_list.length === 0 ? <p className="mt-2 text-slate-500">Không có.</p> : (
          <ul className="mt-2 divide-y divide-slate-100">
            {q.waiting_list.map((w) => (
              <li key={w.plan_id} className="flex justify-between gap-3 py-1.5">
                <span><a className="text-indigo-700 hover:underline" href={`#/cashier/${w.customer_id}`}>{w.customer_name}</a> · {w.title}
                  <span className="text-slate-500"> · {w.age_days} ngày trước</span></span>
                <span className="whitespace-nowrap tabular-nums">{vnd(w.value_vnd)}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}

function Hours({ rows, total }) {
  const shown = rows.filter((h) => h.shift_minutes > 0)
  if (!shown.length) return <Card className="p-4 text-sm text-slate-500">Chưa có ca làm trong kỳ.</Card>
  return (
    <Card className="p-4">
      <p className="text-sm text-slate-600">Giờ có khách trên giờ ca của người làm dịch vụ: cả kỳ {pct(total)}. Giờ vắng là chỗ nên đẩy ưu đãi hoặc bớt ca.</p>
      <table className="mt-2 w-full text-sm">
        <thead><tr><Th>Giờ</Th><Th className="text-right">Giờ ca</Th><Th className="text-right">Có khách</Th><Th>Lấp đầy</Th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {shown.map((h) => (
            <tr key={h.hour}>
              <Td className="whitespace-nowrap">{h.hour}h – {h.hour + 1}h</Td>
              <Td className="text-right tabular-nums">{Math.round(h.shift_minutes / 60)}</Td>
              <Td className="text-right tabular-nums">{Math.round(h.booked_minutes / 60)}</Td>
              <Td className="w-1/2">
                <div className="flex items-center gap-2">
                  <div className="h-2 flex-1 rounded-full bg-slate-100" aria-hidden="true">
                    <div className="h-2 rounded-full bg-[#257de0]" style={{ width: `${Math.min(h.utilization_pct || 0, 100)}%` }} />
                  </div>
                  <span className="w-12 text-right tabular-nums text-slate-700">{pct(h.utilization_pct)}</span>
                </div>
              </Td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

