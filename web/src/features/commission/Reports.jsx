import { can } from '../../lib/labels.js'
import { api } from '../../lib/api.js'
import { vnd } from '../../lib/time.js'
import { ErrorBanner } from '../../components/ui.jsx'
import { Card, Td, Th, useLoad } from '../settings/common.jsx'
import { monthLabel, saveCsv, StateBadge } from './shared.jsx'
import { Button } from '../../components/ui.jsx'

/** Hoa hồng theo dịch vụ và tổng hợp theo tháng (đối soát doanh thu – dịch vụ – hoa hồng). */
export default function Reports({ me, branch, month, statement }) {
  const [services, error1] = useLoad(() => api('/commissions/by-service', { params: { branch_id: branch.id, month } }), [branch.id, month, statement])
  const [months, error2] = useLoad(() => api('/commissions/by-month', { params: { branch_id: branch.id, month, months: 6 } }), [branch.id, month, statement])
  return (
    <div className="space-y-4">
      <ErrorBanner error={error1 || error2} />
      <Card className="overflow-x-auto">
        <div className="flex items-center border-b border-slate-200 px-4 py-2">
          <h3 className="text-sm font-semibold text-slate-900">Hoa hồng theo dịch vụ · {monthLabel(month).toLowerCase()}</h3>
          {services?.rows.length > 0 && can(me, 'reports.export') && (
            <Button className="ml-auto px-2 py-1 text-xs" onClick={() => saveCsv([
              ['Dịch vụ', 'Số lượt', 'Doanh thu', 'Tư vấn', 'Thực hiện', 'Phụ tá', 'Giới thiệu', 'CTV', 'Tổng hoa hồng', 'Tỷ lệ HH / doanh thu (%)'],
              ...services.rows.map((r) => [r.service_name, r.bookings, r.revenue_vnd, r.seller_vnd, r.performer_vnd, r.assistant_vnd,
                r.referrer_vnd, r.collaborator_vnd, r.total_vnd, r.revenue_vnd ? (100 * r.total_vnd / r.revenue_vnd).toFixed(1) : '']),
            ], `hoa-hong-theo-dich-vu-${month}.csv`, `Hoa hồng theo dịch vụ ${month}`)}>Tải CSV</Button>
          )}
        </div>
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Dịch vụ</Th><Th className="text-right">Số lượt</Th><Th className="text-right">Doanh thu</Th><Th className="text-right">Tư vấn</Th>
              <Th className="text-right">Thực hiện</Th><Th className="text-right">Phụ tá / giới thiệu / CTV</Th><Th className="text-right">Tổng hoa hồng</Th>
              <Th className="text-right">HH / DT</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!services && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {services?.rows.length === 0 && <tr><Td colSpan={8} className="text-slate-500">Chưa có dịch vụ nào phát sinh hoa hồng trong tháng.</Td></tr>}
            {services?.rows.map((r) => (
              <tr key={r.service_id || r.service_name}>
                <Td className="font-medium text-slate-900">{r.service_name}</Td><Td className="text-right">{r.bookings}</Td>
                <Td className="text-right">{vnd(r.revenue_vnd)}</Td><Td className="text-right">{vnd(r.seller_vnd)}</Td>
                <Td className="text-right">{vnd(r.performer_vnd)}</Td>
                <Td className="text-right">{vnd(r.assistant_vnd + r.referrer_vnd + r.collaborator_vnd)}</Td>
                <Td className="text-right font-semibold">{vnd(r.total_vnd)}</Td>
                <Td className="text-right text-slate-500">{r.revenue_vnd ? `${(100 * r.total_vnd / r.revenue_vnd).toFixed(1).replace('.', ',')}%` : '–'}</Td>
              </tr>
            ))}
          </tbody>
          {services?.rows.length > 0 && (
            <tfoot className="border-t border-slate-200 bg-slate-50 font-medium">
              <tr><Td>Tổng</Td><Td className="text-right">{services.rows.reduce((n, r) => n + r.bookings, 0)}</Td><Td className="text-right">{vnd(services.revenue_vnd)}</Td>
                <Td /><Td /><Td /><Td className="text-right">{vnd(services.total_vnd)}</Td><Td /></tr>
            </tfoot>
          )}
        </table>
      </Card>
      <Card className="overflow-x-auto">
        <h3 className="border-b border-slate-200 px-4 py-2 text-sm font-semibold text-slate-900">Tổng hoa hồng theo tháng</h3>
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Tháng</Th><Th className="text-right">Số người</Th><Th className="text-right">Số dòng phân bổ</Th><Th className="text-right">Tổng hoa hồng</Th>
              <Th className="text-right">Đã trả</Th><Th className="text-right">Còn phải trả</Th><Th>Trạng thái</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!months && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {months?.rows.map((r) => (
              <tr key={r.month}>
                <Td className="font-medium">{monthLabel(r.month)}</Td><Td className="text-right">{r.people}</Td><Td className="text-right">{r.lines}</Td>
                <Td className="text-right font-semibold">{vnd(r.total_vnd)}</Td><Td className="text-right">{vnd(r.paid_vnd)}</Td>
                <Td className="text-right">{vnd(r.remaining_vnd)}</Td><Td><StateBadge state={r.state} label={r.state_label} /></Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}
