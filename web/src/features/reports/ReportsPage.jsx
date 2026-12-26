import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, CHANNELS, DEPARTMENTS, HANDOFF_REASONS, sourceLabel } from '../../lib/labels.js'
import { addDays, todayIn, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import BookingReport from './BookingReport.jsx'
import { RevenueReports } from '../cashier/RevenueReports.jsx'

export const REPORT_ROLES = ['owner', 'manager', 'marketing', 'accountant', 'chief_accountant']

// One hue for every magnitude on this page (validated against the white surface: contrast >= 3:1).
const BAR = '#155dfc'
const TRACK = '#f1f5f9'

const RANGES = [
  ['last7', '7 ngày qua', (t) => [addDays(t, -6), t]],
  ['last30', '30 ngày qua', (t) => [addDays(t, -29), t]],
  ['today', 'Hôm nay', (t) => [t, t]],
  ['tomorrow', 'Ngày mai', (t) => [addDays(t, 1), addDays(t, 1)]],
  ['next7', '7 ngày tới', (t) => [t, addDays(t, 6)]],
]

const hours = (minutes) => {
  if (!minutes) return '0g'
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return m ? `${h}g${String(m).padStart(2, '0')}` : `${h}g`
}
const pct = (v) => (v == null ? '–' : `${Math.round(v)}%`)
const channelLabel = (c) => CHANNELS[c]?.label || c
const dm = (day) => `${day.slice(8, 10)}/${day.slice(5, 7)}`

export default function ReportsPage({ branch, me }) {
  const today = todayIn(branch.timezone)
  const [range, setRange] = useState('last7')
  const [start, end] = RANGES.find((r) => r[0] === range)[2](today)
  const params = { branch_id: branch.id, start_day: start, end_day: end }
  const deps = [branch.id, start, end]
  const [fill, fillError] = useLoad(() => api('/reports/utilization', { params }), deps, LIVE)
  const [kpi, kpiError] = useLoad(() => api('/reports/kpi', { params }), deps, LIVE)
  const [ai, aiError] = useLoad(() => api('/reports/ai-assistant', { params }), deps)
  const [scores, scoresError, reloadScores] = useLoad(() => api('/feedback/summary', { params }), deps, LIVE)
  const future = start > today

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-8 p-6">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold text-slate-900">Báo cáo · {branch.name}</h1>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <div className="flex rounded-lg border border-slate-300 bg-white p-0.5" role="group" aria-label="Khoảng thời gian">
              {RANGES.map(([key, label]) => (
                <button key={key} type="button" aria-pressed={range === key} onClick={() => setRange(key)}
                        className={`rounded-md px-2.5 py-1 text-sm ${range === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
                  {label}
                </button>
              ))}
            </div>
            <span className="text-sm text-slate-500">{start === end ? dm(start) : `${dm(start)} – ${dm(end)}`}</span>
          </div>
        </div>

        {can(me, 'reports.accounting') && (
          <Section title="Doanh thu & kế toán" hint="Doanh thu theo ngày / tháng / dịch vụ / nhân viên / CTV, lấy từ lịch hẹn đã hoàn thành, dòng kế hoạch đã làm và phiếu thu chi">
            <div className="mb-3 flex flex-wrap gap-2 text-sm">
              {[['#/customers', 'Khách hàng'], ['#/calendar', 'Lịch hẹn'], ['#/cashier?view=revenue', 'Thu ngân · báo cáo doanh thu'],
                ['#/commission', 'Công & hoa hồng'], ['#/profit', 'Lãi lỗ']].map(([href, label]) => (
                <a key={href} href={href} className="rounded-full border border-slate-300 bg-white px-3 py-1 text-slate-700 hover:border-indigo-400 hover:text-indigo-700">{label} →</a>
              ))}
            </div>
            <RevenueReports branch={branch} />
          </Section>
        )}
        {can(me, 'reports.accounting') && (
          <Section title="Chi tiết lịch hẹn" hint="Lọc cùng lúc theo ngày, cơ sở, dịch vụ, người làm và trạng thái; tải đúng những dòng đang xem">
            <BookingReport me={me} branch={branch} />
          </Section>
        )}
        <Fill data={fill} error={fillError} future={future} />
        {!future && <Kpi data={kpi} error={kpiError} />}
        {!future && <Feedback data={scores} error={scoresError} me={me} onChanged={reloadScores} />}
        {!future && <Assistant data={ai} error={aiError} />}
      </div>
    </div>
  )
}

function Section({ title, hint, children }) {
  return (
    <section>
      <h2 className="font-medium text-slate-900">{title}</h2>
      {hint && <p className="mb-3 mt-0.5 max-w-3xl text-sm text-slate-500">{hint}</p>}
      {children}
    </section>
  )
}

function Tile({ label, value, sub }) {
  return (
    <Card className="p-4">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1 text-2xl font-semibold text-slate-900 tabular-nums">{value}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
    </Card>
  )
}

// ---------------------------------------------------------------- schedule fill

function Fill({ data, error, future }) {
  const people = (data?.employees || []).filter((e) => e.shift_minutes > 0)
  const hoursWithShifts = (data?.by_hour || []).filter((h) => h.shift_minutes > 0)
  const emptiest = [...hoursWithShifts].sort((a, b) => a.utilization_pct - b.utilization_pct)[0]
  const tied = emptiest ? hoursWithShifts.filter((h) => h.utilization_pct === emptiest.utilization_pct).length : 0
  return (
    <Section
      title="Lấp lịch"
      hint={`Phần giờ trong ca của người làm dịch vụ (có kỹ năng trong ma trận kỹ năng) đã có khách đặt, gồm thời gian dọn phòng. ${future ? 'Giờ còn trống là chỗ nên mời khách: ưu đãi giờ vàng, telesale gọi lại khách cũ.' : 'Chọn "Ngày mai" hoặc "7 ngày tới" để xem giờ còn trống phía trước.'}`}
    >
      <ErrorBanner error={error} />
      {!data && !error && <div className="text-sm text-slate-500">Đang tải…</div>}
      {data && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <Tile label="Tỷ lệ lấp lịch" value={pct(data.utilization_pct)} sub={data.shift_minutes ? `${hours(data.booked_minutes)} có khách / ${hours(data.shift_minutes)} trong ca` : 'Chưa có ca nào'} />
            <Tile label="Giờ còn trống" value={data.shift_minutes ? hours(Math.max(0, data.shift_minutes - data.booked_minutes)) : '–'}
                  sub={data.shift_minutes ? 'trong ca của người làm dịch vụ (KTV, bác sĩ)' : 'Chưa xếp ca: xếp ca ở trang Cấu hình'} />
            <Tile label="Khung giờ vắng nhất" value={emptiest ? `${emptiest.hour}h–${emptiest.hour + 1}h` : '–'} sub={emptiest ? `lấp ${pct(emptiest.utilization_pct)}${tied > 1 ? ` · ${tied} khung giờ như vậy, xem biểu đồ` : ''}` : 'Chưa có ca nào'} />
          </div>
          {people.length > 0 && (
            <div className="grid gap-4 lg:grid-cols-2">
              <Card className="p-4">
                <h3 className="mb-3 text-sm font-medium text-slate-700">Theo nhân viên</h3>
                <MeterList rows={people} />
              </Card>
              <Card className="p-4">
                <h3 className="mb-3 text-sm font-medium text-slate-700">Theo giờ trong ngày</h3>
                <HourColumns rows={hoursWithShifts} />
              </Card>
            </div>
          )}
        </div>
      )}
    </Section>
  )
}

function MeterList({ rows }) {
  return (
    <ul className="space-y-3">
      {rows.map((r) => {
        const value = Math.min(100, r.utilization_pct || 0)
        return (
          <li key={r.employee_id} className="grid grid-cols-[9rem_1fr_7.5rem] items-center gap-3 text-sm">
            <div className="min-w-0">
              <div className="truncate font-medium text-slate-900">{r.full_name}</div>
              <div className="truncate text-xs text-slate-500">{DEPARTMENTS[r.department] || r.department}</div>
            </div>
            <div className="h-2 rounded-full" style={{ background: TRACK }} role="meter" aria-valuemin={0} aria-valuemax={100}
                 aria-valuenow={Math.round(value)} aria-label={`Lấp lịch ${r.full_name}`}>
              <div className="h-2" style={{ width: `${value}%`, background: BAR, borderRadius: '0 4px 4px 0' }} />
            </div>
            <div className="text-right tabular-nums">
              <span className="font-medium text-slate-900">{pct(r.utilization_pct)}</span>
              <span className="ml-1 text-xs text-slate-500">{hours(r.booked_minutes)}/{hours(r.shift_minutes)}</span>
            </div>
          </li>
        )
      })}
    </ul>
  )
}

function HourColumns({ rows }) {
  const [hover, setHover] = useState(null)
  const plot = 160
  return (
    <div>
      <div className="relative flex items-end gap-0.5 border-b border-slate-300" style={{ height: plot }}
           onMouseLeave={() => setHover(null)}>
        {[50, 100].map((g) => (
          <div key={g} className="pointer-events-none absolute inset-x-0 border-t border-dashed border-slate-200" style={{ bottom: (g / 100) * plot }}>
            <span className="absolute -top-2 right-0 bg-white pl-1 text-[10px] text-slate-400">{g}%</span>
          </div>
        ))}
        {rows.map((h) => {
          const value = Math.min(100, h.utilization_pct || 0)
          const active = hover === h.hour
          return (
            <div key={h.hour} className="relative flex h-full flex-1 cursor-default items-end justify-center"
                 onMouseEnter={() => setHover(h.hour)} onFocus={() => setHover(h.hour)} onBlur={() => setHover(null)}
                 tabIndex={0} role="img" aria-label={`${h.hour}h: lấp ${pct(h.utilization_pct)}, ${hours(h.booked_minutes)} có khách trên ${hours(h.shift_minutes)} trong ca`}>
              <div style={{ width: '100%', maxWidth: 24, height: Math.max(value ? 2 : 0, (value / 100) * plot), background: BAR,
                            opacity: hover === null || active ? 1 : 0.45, borderRadius: '4px 4px 0 0' }} />
              {active && (
                <div className="pointer-events-none absolute bottom-full z-10 mb-1 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700 shadow-md">
                  <div className="font-medium text-slate-900">{h.hour}h–{h.hour + 1}h · lấp {pct(h.utilization_pct)}</div>
                  <div>{hours(h.booked_minutes)} có khách / {hours(h.shift_minutes)} trong ca</div>
                </div>
              )}
            </div>
          )
        })}
      </div>
      <div className="mt-1 flex gap-0.5">
        {rows.map((h) => <div key={h.hour} className="flex-1 text-center text-[10px] text-slate-500">{h.hour}</div>)}
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-xs text-indigo-700">Xem dạng bảng</summary>
        <table className="mt-2 w-full text-xs">
          <thead><tr className="text-left text-slate-500"><th className="py-1">Giờ</th><th className="text-right">Trong ca</th><th className="text-right">Có khách</th><th className="text-right">Lấp</th></tr></thead>
          <tbody>
            {rows.map((h) => (
              <tr key={h.hour} className="border-t border-slate-100">
                <td className="py-1">{h.hour}h–{h.hour + 1}h</td>
                <td className="text-right tabular-nums">{hours(h.shift_minutes)}</td>
                <td className="text-right tabular-nums">{hours(h.booked_minutes)}</td>
                <td className="text-right tabular-nums">{pct(h.utilization_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}

// ---------------------------------------------------------------- KPIs

function Table({ head, children, empty }) {
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 bg-slate-50"><tr>{head}</tr></thead>
        <tbody className="divide-y divide-slate-100">{children}</tbody>
      </table>
      {empty && <div className="px-3 py-3 text-sm text-slate-500">{empty}</div>}
    </Card>
  )
}

function Kpi({ data, error }) {
  if (error) return <ErrorBanner error={error} />
  if (!data) return <div className="text-sm text-slate-500">Đang tải…</div>
  const sources = Object.entries(data.new_customers_by_source || {}).sort((a, b) => b[1] - a[1])
  const R = 'text-right'
  return (
    <>
      <Section title="Kỹ thuật viên & bác sĩ" hint="Theo ngày làm dịch vụ. Khách quay lại: khách đã làm với người này từ trước và quay lại trong kỳ. Đánh giá: điểm trung bình khách chấm trong kỳ (1–5 sao).">
        <Table empty={data.performers.length ? null : 'Chưa có lịch nào trong kỳ.'}
               head={<><Th>Nhân viên</Th><Th className={R}>Hoàn thành</Th><Th className={R}>Doanh thu</Th><Th className={R}>Khách</Th><Th className={R}>Quay lại</Th><Th className={R}>Đánh giá</Th><Th className={R}>Không đến</Th><Th className={R}>Hủy</Th></>}>
          {data.performers.map((r) => (
            <tr key={r.employee_id}>
              <Td><div className="font-medium text-slate-900">{r.full_name}</div><div className="text-xs text-slate-500">{DEPARTMENTS[r.department] || r.department}</div></Td>
              <Td className={R}>{r.completed}</Td>
              <Td className={`${R} font-medium`}>{vnd(r.revenue_vnd)}</Td>
              <Td className={R}>{r.unique_customers}</Td>
              <Td className={R}>{r.returning_customers ? `${r.returning_customers} · ${pct(r.returning_rate_pct)}` : '–'}</Td>
              <Td className={R}>{r.ratings ? <span title={`${r.ratings} lượt chấm`}>{r.rating_avg.toFixed(1)}★ <span className="text-xs text-slate-500">({r.ratings})</span></span> : '–'}</Td>
              <Td className={R}>{r.no_show || '–'}</Td>
              <Td className={R}>{r.cancelled || '–'}</Td>
            </tr>
          ))}
        </Table>
      </Section>

      <Section title="Người đặt lịch (telesale, lễ tân)" hint="Theo ngày tạo lịch. Tỷ lệ đến = khách đến / (đến + không đến); lịch chưa tới ngày chưa tính. Số cuộc gọi và điểm chấm xem ở trang Cuộc gọi.">
        <Table empty={data.sales.length ? null : 'Chưa có lịch nào được ghi người đặt trong kỳ.'}
               head={<><Th>Nhân viên</Th><Th className={R}>Lịch đặt</Th><Th className={R}>Khách đến</Th><Th className={R}>Không đến</Th><Th className={R}>Tỷ lệ đến</Th><Th className={R}>Hủy</Th><Th className={R}>Doanh thu</Th></>}>
          {data.sales.map((r) => (
            <tr key={r.employee_id}>
              <Td><div className="font-medium text-slate-900">{r.full_name}</div><div className="text-xs text-slate-500">{DEPARTMENTS[r.department] || r.department}</div></Td>
              <Td className={R}>{r.bookings}</Td>
              <Td className={R}>{r.showed_up}</Td>
              <Td className={R}>{r.no_show || '–'}</Td>
              <Td className={R}>{pct(r.show_up_rate_pct)}</Td>
              <Td className={R}>{r.cancelled || '–'}</Td>
              <Td className={`${R} font-medium`}>{vnd(r.revenue_vnd)}</Td>
            </tr>
          ))}
        </Table>
      </Section>

      <Section title="Nguồn khách" hint="Lịch theo kênh đặt (theo ngày tạo lịch) và khách mới theo nguồn ghi nhận.">
        <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
          <Table empty={data.channels.length ? null : 'Chưa có lịch nào trong kỳ.'}
                 head={<><Th>Kênh</Th><Th className={R}>Lịch</Th><Th className={R}>Hoàn thành</Th><Th className={R}>Doanh thu</Th></>}>
            {data.channels.map((c) => (
              <tr key={c.channel}>
                <Td>{channelLabel(c.channel)}</Td><Td className={R}>{c.bookings}</Td><Td className={R}>{c.completed}</Td>
                <Td className={`${R} font-medium`}>{vnd(c.revenue_vnd)}</Td>
              </tr>
            ))}
          </Table>
          <Table empty={sources.length ? null : 'Chưa có khách mới.'} head={<><Th>Khách mới theo nguồn</Th><Th className={R}>Số khách</Th></>}>
            {sources.map(([source, n]) => (
              <tr key={source}><Td>{sourceLabel(source)}</Td><Td className={R}>{n}</Td></tr>
            ))}
          </Table>
        </div>
      </Section>
    </>
  )
}

// ---------------------------------------------------------------- AI assistant

function Assistant({ data, error }) {
  if (error) return <ErrorBanner error={error} />
  if (!data) return null
  const wait = data.median_first_response_seconds
  const reasons = Object.entries(data.handoffs_by_reason || {}).sort((a, b) => b[1] - a[1])
  return (
    <Section title="Trợ lý AI chat" hint="Hội thoại bắt đầu trong kỳ trên Messenger, Zalo, web chat. Lịch: lịch được đặt từ hội thoại (AI hoặc nhân viên trong hộp thư).">
      {data.conversations === 0 ? (
        <Card className="p-4 text-sm text-slate-500">Chưa có hội thoại nào trong kỳ.</Card>
      ) : (
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Tile label="Hội thoại" value={data.conversations}
                  sub={Object.entries(data.conversations_by_channel).map(([c, n]) => `${channelLabel(c)} ${n}`).join(' · ')} />
            <Tile label="Phản hồi đầu tiên" value={wait == null ? '–' : wait < 60 ? `${Math.round(wait)} giây` : `${Math.round(wait / 60)} phút`} sub="trung vị, từ tin đầu của khách" />
            <Tile label="Chuyển nhân viên" value={pct(data.handoff_rate_pct)} sub={`${data.handoffs} lần · AI trả lời ${data.ai_replies} tin`} />
            <Tile label="Hội thoại → lịch" value={pct(data.conversation_to_booking_pct)}
                  sub={`${data.bookings_confirmed} lịch xác nhận · ${data.bookings_completed} đã làm · ${vnd(data.revenue_vnd)}`} />
          </div>
          {reasons.length > 0 && (
            <p className="text-xs text-slate-500">
              Lý do chuyển nhân viên: {reasons.map(([r, n]) => `${HANDOFF_REASONS[r] || r} (${n})`).join(' · ')}
            </p>
          )}
        </div>
      )}
    </Section>
  )
}

// ---------------------------------------------------------------- customer feedback

const SKIPS = {
  public_url_not_set: 'chưa đặt địa chỉ máy chủ (PUBLIC_BASE_URL)', zns_not_configured: 'chưa cài mẫu ZNS hỏi đánh giá',
  do_not_contact: 'khách không muốn nhận tin',
}
const stars = (n) => '★'.repeat(n) + '☆'.repeat(5 - n)
const MANAGERS = ['owner', 'manager']

function Feedback({ data, error, me, onChanged }) {
  const [calling, setCalling] = useState(null)
  if (error) return <ErrorBanner error={error} />
  if (!data) return null
  const skipped = Object.entries(data.skipped || {})
  const total = Object.values(data.distribution).reduce((a, b) => a + b, 0)
  return (
    <Section title="Đánh giá của khách"
             hint="Khách nhận tin ZNS 2 giờ sau lượt ghé, chấm từng dịch vụ và người làm từ 1 đến 5 sao. Từ 3 sao trở xuống: quản lý gọi lại khách.">
      {data.visits === 0 ? (
        <Card className="p-4 text-sm text-slate-500">Chưa có lượt ghé nào được hỏi trong kỳ.</Card>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <Tile label="Điểm trung bình" value={data.average == null ? '–' : `${data.average.toFixed(1)} / 5`}
                  sub={`${data.ratings} lượt chấm`} />
            <Tile label="Khách trả lời" value={pct(data.response_rate_pct)} sub={`${data.answered} / ${data.sent} lượt ghé đã gửi tin`} />
            <Tile label="Cần gọi lại" value={data.follow_up.length} sub="khách chấm 3 sao trở xuống, chưa ai gọi" />
          </div>
          {skipped.length > 0 && (
            <p className="text-xs text-amber-800">
              Không gửi được {skipped.reduce((a, [, n]) => a + n, 0)} lượt ghé: {skipped.map(([k, n]) => `${n} vì ${SKIPS[k] || k}`).join('; ')}.
            </p>
          )}

          {data.follow_up.length > 0 && (
            <Card className="divide-y divide-slate-100 border-amber-200">
              <div className="bg-amber-50 px-4 py-2 text-sm font-medium text-amber-900">Cần gọi lại</div>
              {data.follow_up.map((r) => (
                <div key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 text-sm">
                  <div className="min-w-[9rem]">
                    <div className="font-medium text-slate-900">{r.customer_name}</div>
                    {r.customer_phone && <div className="text-xs text-slate-500">{r.customer_phone}</div>}
                  </div>
                  <div className="min-w-[12rem]">
                    <div><span className="text-amber-600" aria-label={`${r.rating} sao`}>{stars(r.rating)}</span> {r.service_name}</div>
                    <div className="text-xs text-slate-500">{r.employee_name} · ngày {dm(r.visit_day)}</div>
                  </div>
                  <div className="min-w-0 flex-1 text-slate-700">{r.comment ? `"${r.comment}"` : <span className="text-slate-400">Không ghi góp ý</span>}</div>
                  {MANAGERS.includes(me?.role) && <Button onClick={() => setCalling(r)}>Đã gọi lại</Button>}
                </div>
              ))}
            </Card>
          )}

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="p-4">
              <h3 className="mb-3 text-sm font-medium text-slate-700">Theo người làm</h3>
              {data.employees.length === 0 ? <p className="text-sm text-slate-500">Chưa có lượt chấm.</p> : (
                <ul className="space-y-3">
                  {data.employees.map((e) => (
                    <li key={e.employee_id} className="grid grid-cols-[9rem_1fr_6.5rem] items-center gap-3 text-sm">
                      <div className="min-w-0">
                        <div className="truncate font-medium text-slate-900">{e.full_name}</div>
                        <div className="truncate text-xs text-slate-500">{DEPARTMENTS[e.department] || e.department}</div>
                      </div>
                      <div className="h-2 rounded-full" style={{ background: TRACK }} role="meter" aria-valuemin={1} aria-valuemax={5}
                           aria-valuenow={e.average} aria-label={`Điểm của ${e.full_name}`}>
                        <div className="h-2" style={{ width: `${(e.average / 5) * 100}%`, background: BAR, borderRadius: '0 4px 4px 0' }} />
                      </div>
                      <div className="text-right tabular-nums">
                        <span className="font-medium text-slate-900">{e.average.toFixed(1)}</span>
                        <span className="ml-1 text-xs text-slate-500">{e.ratings} lượt{e.low ? `, ${e.low} thấp` : ''}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            <Card className="p-4">
              <h3 className="mb-3 text-sm font-medium text-slate-700">Phân bố số sao</h3>
              <ul className="space-y-2">
                {[5, 4, 3, 2, 1].map((n) => {
                  const count = data.distribution[String(n)]
                  return (
                    <li key={n} className="grid grid-cols-[3rem_1fr_3rem] items-center gap-3 text-sm">
                      <span className="tabular-nums text-slate-700">{n} sao</span>
                      <div className="h-2 rounded-full" style={{ background: TRACK }}>
                        <div className="h-2" style={{ width: total ? `${(count / total) * 100}%` : 0, background: BAR, borderRadius: '0 4px 4px 0' }} />
                      </div>
                      <span className="text-right tabular-nums text-slate-900">{count}</span>
                    </li>
                  )
                })}
              </ul>
            </Card>
          </div>

          {data.comments.length > 0 && (
            <Card className="divide-y divide-slate-100">
              <div className="px-4 py-2 text-sm font-medium text-slate-700">Góp ý gần đây</div>
              {data.comments.map((r) => (
                <div key={r.id} className="px-4 py-2.5 text-sm">
                  <span className="text-amber-600" aria-label={`${r.rating} sao`}>{stars(r.rating)}</span>
                  <span className="ml-2 text-slate-800">"{r.comment}"</span>
                  <div className="text-xs text-slate-500">{r.customer_name} · {r.service_name} · {r.employee_name} · ngày {dm(r.visit_day)}
                    {r.followed_up_at && ` · đã gọi lại (${r.followed_up_by}${r.follow_up_note ? `: ${r.follow_up_note}` : ''})`}</div>
                </div>
              ))}
            </Card>
          )}
        </div>
      )}
      {calling && <FollowUpDialog rating={calling} onClose={() => setCalling(null)} onDone={() => { setCalling(null); onChanged() }} />}
    </Section>
  )
}

function FollowUpDialog({ rating, onClose, onDone }) {
  const [note, setNote] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api(`/feedback/ratings/${rating.id}/follow-up`, { method: 'POST', body: { note: note || null } })
    onDone()
  })
  return (
    <Modal title={`Đã gọi lại ${rating.customer_name}`} onClose={onClose}
           footer={<><Button onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy} onClick={save}>Lưu</Button></>}>
      <ErrorBanner error={error} />
      <p className="text-sm text-slate-600">{stars(rating.rating)} · {rating.service_name} · {rating.employee_name}</p>
      <Field label="Kết quả cuộc gọi">
        <textarea className={inputClass} rows={3} value={note} onChange={(e) => setNote(e.target.value)}
                  placeholder="VD: đã xin lỗi, hẹn làm lại miễn phí thứ Bảy" />
      </Field>
    </Modal>
  )
}
