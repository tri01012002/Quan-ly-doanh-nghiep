import { useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { ErrorBanner } from '../../components/ui.jsx'
import { Card, useLoad } from '../settings/common.jsx'
import Payslip, { monthLabel } from './Payslip.jsx'

/** An employee's own payslips, once the month's payroll is closed. */
export default function MyPayslipsPage({ branch }) {
  const [slips, error] = useLoad(() => api('/payroll/mine'), [])
  const [month, setMonth] = useState(null)
  const slip = slips?.find((s) => s.month === month) || slips?.[0]
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-3xl space-y-4 p-6">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold text-slate-900">Phiếu lương</h1>
          {slips?.length > 1 && (
            <select className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm" value={slip?.month}
                    onChange={(e) => setMonth(e.target.value)} aria-label="Tháng">
              {slips.map((s) => <option key={s.month} value={s.month}>{monthLabel(s.month)}</option>)}
            </select>
          )}
        </div>
        <ErrorBanner error={error} />
        {slips && slips.length === 0 && (
          <Card className="p-5 text-sm text-slate-500">Chưa có phiếu lương nào. Phiếu lương hiện ở đây sau khi kế toán chốt bảng lương tháng.</Card>
        )}
        {slip && (
          <Card className="space-y-3 p-5">
            <div className="flex items-baseline justify-between gap-3">
              <div>
                <div className="text-base font-semibold text-slate-900">{monthLabel(slip.month)} · {slip.full_name}</div>
                <div className="text-xs text-slate-500">Chốt lúc {fmtDateTime(slip.closed_at, branch.timezone)}</div>
              </div>
              <div className="text-right">
                <div className="text-xs text-slate-500">Thực lĩnh</div>
                <div className="text-xl font-semibold text-indigo-700">{vnd(slip.net_vnd)}</div>
              </div>
            </div>
            <Payslip slip={slip} />
          </Card>
        )}
        <p className="text-xs text-slate-500">
          Thấy sai ngày công, hoa hồng hay khoản trừ? Báo quản lý hoặc kế toán để kiểm tra lại trước kỳ trả lương.
        </p>
      </div>
    </div>
  )
}
