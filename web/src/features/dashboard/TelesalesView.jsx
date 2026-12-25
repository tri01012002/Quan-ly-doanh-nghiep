import { api } from '../../lib/api.js'
import { DEPARTMENTS, sourceLabel } from '../../lib/labels.js'
import { vnd } from '../../lib/time.js'
import { ErrorBanner } from '../../components/ui.jsx'
import { Card, Td, Th, useLoad } from '../settings/common.jsx'
import { count, pctText } from './common.jsx'

export const RESULT_LABELS = {
  reached: 'Đã nói chuyện', no_answer: 'Không nghe máy', wrong_number: 'Sai số', refused: 'Từ chối dịch vụ',
  stop: 'Yêu cầu ngừng liên hệ', booked: 'Đã đặt lịch', other: 'Khác',
}

/** Results of the people who work leads: per person, group, branch and source (contract 5.4). */
export default function TelesalesView({ query }) {
  const [data, error] = useLoad(() => api('/dashboard/telesales', { params: query }), [JSON.stringify(query)])
  if (error) return <ErrorBanner error={error} />
  if (!data) return <p className="text-sm text-slate-500">Đang tải…</p>
  const t = data.totals
  const steps = [['Khách được giao', t.assigned, null], ['Đã gọi, nhắn', t.contacted, t.assigned], ['Nói chuyện được', t.reached, t.contacted],
    ['Đặt lịch', t.booked, t.reached], ['Khách đến', t.showed_up, t.booked], ['Đã làm dịch vụ', t.converted, t.assigned]]
  return (
    <>
      <Card className="p-4">
        <h2 className="text-sm font-semibold text-slate-900">{data.own_only ? 'Kết quả của tôi' : 'Từ khách mới đến khách hàng'}</h2>
        <p className="mb-3 text-xs text-slate-500">Khách mới trong kỳ và những gì đã làm với họ tính đến lúc xem.</p>
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {steps.map(([label, value, of]) => (
            <div key={label}>
              <dt className="text-xs text-slate-600">{label}</dt>
              <dd className="text-xl font-semibold text-slate-900">{count(value)}</dd>
              {of != null && <dd className="text-xs text-slate-500">{of ? `${pctText(Math.round((1000 * value) / of) / 10)} của ${of}` : 'chưa có'}</dd>}
            </div>
          ))}
        </dl>
        <p className="mt-3 border-t border-slate-100 pt-3 text-sm text-slate-600">
          {count(t.calls)} cuộc gọi trong kỳ, {pctText(t.answer_rate_pct)} có người nghe; {count(t.calls_noted)} cuộc gọi nhân viên tự ghi. Doanh thu từ nhóm khách này: {vnd(t.revenue_vnd)}.
        </p>
        {Object.keys(data.results).length > 0 && (
          <p className="mt-1 text-sm text-slate-600">Kết quả nhiệm vụ: {Object.entries(data.results).map(([k, v]) => `${RESULT_LABELS[k] || k} ${v}`).join(', ')}.</p>
        )}
      </Card>
      <Group title="Theo nhân viên" rows={data.people} id="user_id" name={(r) => (<>{r.full_name}{r.department && <div className="text-xs font-normal text-slate-500">{DEPARTMENTS[r.department]}</div>}</>)} />
      {!data.own_only && <Group title="Theo nhóm" rows={data.departments} id="department" name={(r) => DEPARTMENTS[r.department] || 'Chưa gắn phòng ban'} />}
      {!data.own_only && <Group title="Theo cơ sở" rows={data.branches} id="branch_id" name={(r) => r.name} />}
      <Group title="Theo nguồn khách" rows={data.sources} id="source" name={(r) => sourceLabel(r.source)} calls={false} />
    </>
  )
}

function Group({ title, rows, id, name, calls = true }) {
  return (
    <Card className="overflow-hidden">
      <h2 className="px-3 pt-3 text-sm font-semibold text-slate-900">{title}</h2>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr>
            <Th /><Th className="text-right">Được giao</Th>{calls && <><Th className="text-right">Cuộc gọi</Th><Th className="text-right">Nghe máy</Th></>}
            <Th className="text-right">Nói chuyện được</Th><Th className="text-right">Đặt lịch</Th><Th className="text-right">Khách đến</Th>
            <Th className="text-right">Chuyển đổi</Th><Th className="text-right">Doanh thu</Th>
          </tr></thead>
          <tbody className="divide-y divide-slate-100">
            {!rows.length && <tr><Td colSpan={9} className="text-center text-slate-500">Chưa có số liệu.</Td></tr>}
            {rows.map((r) => (
              <tr key={r[id] || 'none'}>
                <Td className="font-medium">{name(r)}</Td>
                <Td className="text-right tabular-nums">{r.assigned}</Td>
                {calls && <><Td className="text-right tabular-nums">{r.calls}</Td><Td className="text-right tabular-nums">{pctText(r.answer_rate_pct)}</Td></>}
                <Td className="text-right tabular-nums">{r.reached}</Td>
                <Rate n={r.booked} rate={r.booking_rate_pct} /><Rate n={r.showed_up} rate={r.show_up_rate_pct} /><Rate n={r.converted} rate={r.conversion_rate_pct} />
                <Td className="text-right tabular-nums">{vnd(r.revenue_vnd)}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

const Rate = ({ n, rate }) => <Td className="whitespace-nowrap text-right tabular-nums">{n}<div className="text-xs text-slate-500">{pctText(rate)}</div></Td>
