import { useCallback, useEffect, useState } from 'react'

import { api, clearToken, errorText, getToken } from './lib/api.js'
import { ROLES } from './lib/labels.js'
import LoginPage from './features/auth/LoginPage.jsx'
import AttendancePage, { ATTENDANCE_ROLES } from './features/attendance/AttendancePage.jsx'
import CalendarPage from './features/calendar/CalendarPage.jsx'
import CallsPage, { canSeeCalls } from './features/calls/CallsPage.jsx'
import CashierPage from './features/cashier/CashierPage.jsx'
import StockPage from './features/stock/StockPage.jsx'
import { canSeeStock, STOCK_ROLES } from './features/stock/common.js'
import ProfitPage, { PROFIT_ROLES } from './features/profit/ProfitPage.jsx'
import { CASHIER_ROLES, canSeeCashier } from './features/cashier/common.jsx'
import CommissionPage, { VIEW_ALL as COMMISSION_VIEW_ALL } from './features/commission/CommissionPage.jsx'
import InboxPage from './features/inbox/InboxPage.jsx'
import CustomersPage, { canSeeCustomers } from './features/customers/CustomersPage.jsx'
import RecordsPage, { canSeeRecords } from './features/records/RecordsPage.jsx'
import ReportsPage, { REPORT_ROLES } from './features/reports/ReportsPage.jsx'
import LeavePage, { canSeeLeave } from './features/leave/LeavePage.jsx'
import SettingsPage, { SETTINGS_ROLES } from './features/settings/SettingsPage.jsx'
import { ErrorBanner } from './components/ui.jsx'

const INBOX_ROLES = ['owner', 'manager', 'receptionist', 'telesale']

/** Tiny hash router: #/inbox, #/inbox/<conversation id>, #/calendar?day=YYYY-MM-DD */
function useRoute() {
  const read = () => {
    const [path, query = ''] = window.location.hash.replace(/^#/, '').split('?')
    const [, page = '', id = ''] = path.split('/')
    return { page, id, params: Object.fromEntries(new URLSearchParams(query)) }
  }
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const onChange = () => setRoute(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}

export const navigate = (hash) => { window.location.hash = hash }

export default function App() {
  const [session, setSession] = useState(null) // { me, branches }
  const [loading, setLoading] = useState(Boolean(getToken()))
  const [error, setError] = useState(null)
  const [branchId, setBranchId] = useState(() => localStorage.getItem('spa.branch') || '')
  const route = useRoute()

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [me, branches] = await Promise.all([api('/auth/me'), api('/branches')])
      setSession({ me, branches })
      setError(null)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (getToken()) load()
    const onLogout = () => setSession(null)
    window.addEventListener('spa:logout', onLogout)
    return () => window.removeEventListener('spa:logout', onLogout)
  }, [load])

  if (!session) {
    if (loading) return <div className="p-8 text-sm text-slate-500">Đang tải…</div>
    return <LoginPage onLoggedIn={load} error={error} />
  }

  const { me, branches } = session
  const branch = branches.find((b) => b.id === branchId) || branches.find((b) => b.id === me.branch_id) || branches[0]
  const canInbox = INBOX_ROLES.includes(me.role)
  const canSettings = SETTINGS_ROLES.includes(me.role)
  // Owners, managers and accountants see everyone's; other staff see their own.
  const canCommission = COMMISSION_VIEW_ALL.includes(me.role) || Boolean(me.employee_id)
  const canCalls = canSeeCalls(me)
  const canAttendance = ATTENDANCE_ROLES.includes(me.role)
  const canReports = REPORT_ROLES.includes(me.role)
  const canCashier = canSeeCashier(me)
  const canStock = canSeeStock(me)
  const canProfit = PROFIT_ROLES.includes(me.role)
  const canLeave = canSeeLeave(me)
  const canCustomers = canSeeCustomers(me)
  const canRecords = canSeeRecords(me)
  const page = route.page === 'settings' && canSettings ? 'settings'
    : route.page === 'cashier' && canCashier ? 'cashier'
    : route.page === 'stock' && canStock ? 'stock'
    : route.page === 'profit' && canProfit ? 'profit'
    : route.page === 'calls' && canCalls ? 'calls'
    : route.page === 'attendance' && canAttendance ? 'attendance'
    : route.page === 'reports' && canReports ? 'reports'
    : route.page === 'leave' && canLeave ? 'leave'
    : route.page === 'commission' && canCommission ? 'commission'
    : route.page === 'customers' && canCustomers ? 'customers'
    : route.page === 'records' && canRecords ? 'records'
    : route.page === 'inbox' && canInbox ? 'inbox'
      : route.page === 'calendar' || !canInbox ? 'calendar' : 'inbox'

  const logout = () => { clearToken(); setSession(null) }
  const chooseBranch = (id) => { localStorage.setItem('spa.branch', id); setBranchId(id) }

  const tab = (key, label) => (
    <a
      href={`#/${key}`}
      className={`rounded-lg px-3 py-1.5 text-sm font-medium ${page === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}
    >
      {label}
    </a>
  )

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-14 shrink-0 items-center gap-4 border-b border-slate-200 bg-white px-4">
        <div className="font-semibold text-slate-900">Spa · Quản lý</div>
        <nav className="flex gap-1">
          {canInbox && tab('inbox', 'Hộp thư')}
          {canCustomers && tab('customers', 'Khách hàng')}
          {tab('calendar', 'Lịch hẹn')}
          {canRecords && tab('records', 'Hồ sơ')}
          {canCashier && tab('cashier', CASHIER_ROLES.includes(me.role) ? 'Thu ngân' : 'Kế hoạch điều trị')}
          {canStock && tab('stock', STOCK_ROLES.includes(me.role) ? 'Kho & chi' : 'Kho & labo')}
          {canProfit && tab('profit', 'Lãi lỗ')}
          {canCalls && tab('calls', 'Cuộc gọi')}
          {canAttendance && tab('attendance', 'Chấm công')}
          {canLeave && tab('leave', 'Nghỉ phép')}
          {canReports && tab('reports', 'Báo cáo')}
          {canCommission && tab('commission', 'Hoa hồng')}
          {canSettings && tab('settings', 'Cấu hình')}
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm">
          {branches.length > 1 ? (
            <select
              className="rounded-lg border border-slate-300 px-2 py-1"
              value={branch?.id}
              onChange={(e) => chooseBranch(e.target.value)}
              aria-label="Chi nhánh"
            >
              {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          ) : (
            <span className="text-slate-600">{branch?.name}</span>
          )}
          <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{ROLES[me.role] || me.role}</span>
          <button type="button" onClick={logout} className="text-slate-500 hover:text-slate-800">Đăng xuất</button>
        </div>
      </header>
      {error && <div className="p-3"><ErrorBanner error={error} onClose={() => setError(null)} /></div>}
      <main className="min-h-0 flex-1">
        {!branch ? (
          <div className="p-8 text-sm text-slate-500">Chưa có chi nhánh nào.</div>
        ) : page === 'settings' ? (
          <SettingsPage me={me} branch={branch} branches={branches} section={route.id} onBranchesChanged={load} />
        ) : page === 'cashier' ? (
          <CashierPage key={branch.id} me={me} branch={branch} branches={branches} customerId={route.id || null} view={route.params.view} />
        ) : page === 'records' ? (
          <RecordsPage key={branch.id} me={me} branch={branch} selectedId={route.id || null} view={route.params.view} />
        ) : page === 'stock' ? (
          <StockPage key={branch.id} me={me} branch={branch} view={route.params.view} />
        ) : page === 'profit' ? (
          <ProfitPage key={branch.id} branch={branch} />
        ) : page === 'leave' ? (
          <LeavePage key={branch.id} branch={branch} me={me} />
        ) : page === 'reports' ? (
          <ReportsPage key={branch.id} branch={branch} me={me} />
        ) : page === 'attendance' ? (
          <AttendancePage key={branch.id} branch={branch} />
        ) : page === 'calls' ? (
          <CallsPage key={branch.id} me={me} branch={branch} selectedId={route.id} />
        ) : page === 'commission' ? (
          <CommissionPage key={branch.id} me={me} branch={branch} initialMonth={route.params.month} />
        ) : page === 'customers' ? (
          <CustomersPage me={me} branch={branch} branches={branches} selectedId={route.id} />
        ) : page === 'inbox' ? (
          <InboxPage me={me} branch={branch} selectedId={route.id} />
        ) : (
          <CalendarPage me={me} branch={branch} branches={branches} initialDay={route.params.day} />
        )}
      </main>
    </div>
  )
}
