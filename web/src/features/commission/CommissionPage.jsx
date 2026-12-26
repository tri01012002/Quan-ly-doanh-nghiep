import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { todayIn } from '../../lib/time.js'
import { ErrorBanner } from '../../components/ui.jsx'
import { LIVE, useLoad } from '../settings/common.jsx'
import Allocation from './Allocation.jsx'
import Collaborators from './Collaborators.jsx'
import History from './History.jsx'
import Reports from './Reports.jsx'
import Summary from './Summary.jsx'
import Timesheet from './Timesheet.jsx'
import CommissionSection from '../settings/CommissionSection.jsx'
import { monthLabel, shiftMonth, StateBadge } from './shared.jsx'

// Xem công & hoa hồng của mọi người: quyền "reports.accounting"; chốt: "commissions.close"; duyệt: "commissions.approve";
// thanh toán: "commissions.pay"; điều chỉnh: "commissions.adjust"; sửa bảng công: "timesheet.manage"; CTV: "collaborators.*".
export const seesAllCommission = (me) => can(me, 'commissions.view_all')

const TABS = [['summary', 'Tổng hợp'], ['lines', 'Phân bổ chi tiết'], ['timesheet', 'Bảng công'], ['reports', 'Theo dịch vụ / tháng'],
  ['ctv', 'Cộng tác viên'], ['policy', 'Chính sách & tỷ lệ'], ['history', 'Lịch sử thao tác']]

/** Quản lý công và hoa hồng nhân viên (phân hệ riêng của Kế toán); nhân viên khác chỉ xem hoa hồng của mình. */
export default function CommissionPage({ me, branch, initialMonth, initialTab }) {
  const [month, setMonth] = useState(() => (/^\d{4}-\d{2}$/.test(initialMonth || '') ? initialMonth : todayIn(branch.timezone).slice(0, 7)))
  const all = seesAllCommission(me)
  const [tab, setTab] = useState(() => (all && TABS.some(([k]) => k === initialTab) ? initialTab : all ? 'summary' : 'lines'))
  const [data, error, reload] = useLoad(() => api('/commissions', { params: { branch_id: branch.id, month } }), [branch.id, month], LIVE)
  // A link to this page while it is open (#/commission?tab=…&month=…) moves to that tab / month.
  useEffect(() => { if (all && TABS.some(([k]) => k === initialTab)) setTab(initialTab) }, [initialTab, all])
  useEffect(() => { if (/^\d{4}-\d{2}$/.test(initialMonth || '')) setMonth(initialMonth) }, [initialMonth])

  const route = (nextMonth, nextTab) => window.history.replaceState(null, '', `#/commission?month=${nextMonth}${all ? `&tab=${nextTab}` : ''}`)
  const go = (n) => {
    const next = shiftMonth(month, n)
    setMonth(next)
    route(next, tab)
  }
  const pick = (next) => {
    setTab(next)
    route(month, next)
  }

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-7xl space-y-4 p-6">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold text-slate-900">{all ? 'Công & hoa hồng' : 'Hoa hồng của bạn'}</h1>
          <div className="flex items-center rounded-lg border border-slate-300 bg-white">
            <button type="button" className="px-2.5 py-1 text-slate-600 hover:bg-slate-100" onClick={() => go(-1)} aria-label="Tháng trước">‹</button>
            <span className="min-w-32 px-2 text-center text-sm font-medium text-slate-900">{monthLabel(month)}</span>
            <button type="button" className="px-2.5 py-1 text-slate-600 hover:bg-slate-100" onClick={() => go(1)} aria-label="Tháng sau">›</button>
          </div>
          {data && <StateBadge state={data.state} label={data.state === 'open' ? 'Chưa chốt · tính theo mức hiện tại' : data.state_label} />}
        </div>
        {all && (
          <div className="flex flex-wrap gap-1 border-b border-slate-200" role="tablist">
            {TABS.map(([key, label]) => (
              <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => pick(key)}
                      className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === key ? 'border-indigo-600 font-medium text-indigo-700' : 'border-transparent text-slate-600 hover:text-slate-900'}`}>
                {label}
              </button>
            ))}
          </div>
        )}
        <ErrorBanner error={error} />
        {tab === 'summary' && <Summary me={me} branch={branch} month={month} statement={data} onChanged={reload} />}
        {tab === 'lines' && (data ? <Allocation me={me} data={data} branch={branch} month={month} all={all} /> : !error && <p className="text-sm text-slate-500">Đang tải…</p>)}
        {tab === 'timesheet' && <Timesheet me={me} branch={branch} month={month} onChanged={reload} />}
        {tab === 'reports' && <Reports me={me} branch={branch} month={month} statement={data} />}
        {tab === 'ctv' && <Collaborators branch={branch} month={month} />}
        {tab === 'policy' && <div><CommissionSection me={me} branch={branch} /></div>}
        {tab === 'history' && <History branch={branch} />}
      </div>
    </div>
  )
}
