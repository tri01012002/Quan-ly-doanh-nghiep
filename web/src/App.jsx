import { useCallback, useEffect, useState } from 'react'

import { api, clearToken, errorText, getToken } from './lib/api.js'
import { can, canAny, roleName } from './lib/labels.js'
import LoginPage from './features/auth/LoginPage.jsx'
import AccountPage from './features/account/AccountPage.jsx'
import MfaSetup from './features/account/MfaSetup.jsx'
import AttendancePage from './features/attendance/AttendancePage.jsx'
import AssistantPage, { canUseAssistant } from './features/assistant/AssistantPage.jsx'
import CalendarPage from './features/calendar/CalendarPage.jsx'
import CarePage from './features/care/CarePage.jsx'
import { canSeeCare } from './features/care/common.jsx'
import DashboardPage from './features/dashboard/DashboardPage.jsx'
import { canSeeDashboard } from './features/dashboard/common.jsx'
import MarketingPage from './features/marketing/MarketingPage.jsx'
import { canSeeMarketing } from './features/marketing/common.jsx'
import CallsPage, { canSeeCalls } from './features/calls/CallsPage.jsx'
import CashierPage from './features/cashier/CashierPage.jsx'
import StockPage from './features/stock/StockPage.jsx'
import { canSeeStock } from './features/stock/common.js'
import ProfitPage, { canSeeProfit } from './features/profit/ProfitPage.jsx'
import InvoicesPage from './features/invoices/InvoicesPage.jsx'
import AccountingPage, { canSeeAccounting } from './features/accounting/AccountingPage.jsx'
import RecallsPage from './features/recalls/RecallsPage.jsx'
import Customer360Page from './features/customers/Customer360Page.jsx'
import { canSeeCashier, isCashier } from './features/cashier/common.jsx'
import CustomerServicesPage from './features/services/CustomerServicesPage.jsx'
import CommissionPage, { seesAllCommission } from './features/commission/CommissionPage.jsx'
import InboxPage from './features/inbox/InboxPage.jsx'
import CustomersPage, { canSeeCustomers } from './features/customers/CustomersPage.jsx'
import RecordsPage, { canSeeRecords } from './features/records/RecordsPage.jsx'
import ReportsPage from './features/reports/ReportsPage.jsx'
import LeavePage, { canSeeLeave } from './features/leave/LeavePage.jsx'
import MySchedulePage from './features/schedule/MySchedulePage.jsx'
import SettingsPage, { canSeeSettings } from './features/settings/SettingsPage.jsx'
import PayrollPage from './features/payroll/PayrollPage.jsx'
import MyPayslipsPage from './features/payroll/MyPayslipsPage.jsx'
import NotificationBell from './features/work/NotificationBell.jsx'
import WorkPage from './features/work/WorkPage.jsx'
import ChatPage from './features/workspace/ChatPage.jsx'
import DrivePage from './features/workspace/DrivePage.jsx'
import { disablePush } from './features/workspace/push.jsx'
import TicketsPage, { canSeeTickets } from './features/operations/TicketsPage.jsx'
import { ErrorBanner, usePolling } from './components/ui.jsx'


/** Tiny hash router: #/inbox, #/inbox/<conversation id>, #/calendar?day=YYYY-MM-DD */
function useRoute() {
  const read = () => {
    const [path, query = ''] = window.location.hash.replace(/^#/, '').split('?')
    const [, page = '', id = '', sub = ''] = path.split('/')
    return { page, id, sub, params: Object.fromEntries(new URLSearchParams(query)) }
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
  const [menuOpen, setMenuOpen] = useState(() => localStorage.getItem('spa.menu') !== 'closed')
  const [branchId, setBranchId] = useState(() => localStorage.getItem('spa.branch') || '')
  const [menu, setMenu] = useState(false)  // the drawer on phones and tablets
  const route = useRoute()

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const me = await api('/auth/me')
      // A role that must use two-step login, without it yet: nothing else works until it is set up.
      const branches = me.mfa_setup_required ? [] : await api('/branches')
      // Which service categories this user assigns work in (null: all; []: none).
      const work = me.mfa_setup_required ? { categories: [] } : await api('/work/me').catch(() => ({ categories: [] }))
      setSession({ me, branches, work })
      setError(null)
    } catch (err) {
      setError(errorText(err))
    } finally {
      setLoading(false)
    }
  }, [])

  // The owner may change what this account can do at any time: ask again when the tab comes back, every two minutes,
  // and right after a refusal.
  useEffect(() => {
    let last = Date.now()
    const refresh = async (minimum) => {
      if (!getToken() || document.hidden || Date.now() - last < minimum) return
      last = Date.now()
      const me = await api('/auth/me').catch(() => null)
      if (me) setSession((s) => (s && JSON.stringify(s.me) !== JSON.stringify(me) ? { ...s, me } : s))
    }
    const onFocus = () => refresh(5000)
    const onForbidden = () => refresh(2000)
    const timer = setInterval(() => refresh(0), 120000)
    window.addEventListener('focus', onFocus)
    window.addEventListener('spa:forbidden', onForbidden)
    return () => { clearInterval(timer); window.removeEventListener('focus', onFocus); window.removeEventListener('spa:forbidden', onForbidden) }
  }, [])

  useEffect(() => {
    if (getToken()) load()
    const onLogout = () => setSession(null)
    window.addEventListener('spa:logout', onLogout)
    return () => window.removeEventListener('spa:logout', onLogout)
  }, [load])

  // On a phone the open tab of a page may be out of sight in its row: bring it in.
  useEffect(() => {
    const timer = setTimeout(() => document.querySelector('main [aria-current=page]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' }), 150)
    return () => clearTimeout(timer)
  }, [route])

  if (!session) {
    if (loading) return <div className="p-8 text-sm text-slate-500">Đang tải…</div>
    return <LoginPage onLoggedIn={load} error={error} />
  }

  const { me, branches, work } = session
  // On a shared computer the next person must not get this account's chat notifications.
  const logout = async () => { await disablePush().catch(() => {}); clearToken(); setSession(null) }

  if (me.mfa_setup_required) {
    return (
      <div className="flex h-full items-start justify-center overflow-y-auto p-4 sm:items-center">
        <div className="w-full max-w-lg space-y-4 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
          <div>
            <h1 className="text-lg font-semibold text-slate-900">Bật xác thực hai lớp</h1>
            <p className="text-sm text-slate-500">
              Tài khoản {roleName(me)} xem được tiền và dữ liệu khách, nên bắt buộc có thêm mã trên điện thoại
              khi đăng nhập. Làm một lần, khoảng 2 phút.
            </p>
          </div>
          <MfaSetup onDone={load} />
          <button type="button" onClick={logout} className="text-xs text-slate-500 hover:text-slate-800">Đăng xuất</button>
        </div>
      </div>
    )
  }

  const branch = branches.find((b) => b.id === branchId) || branches.find((b) => b.id === me.branch_id) || branches[0]
  const canInbox = can(me, 'inbox.view')
  const canSettings = canSeeSettings(me)
  // Owners, managers and accountants see everyone's; other staff see their own.
  const canCommission = seesAllCommission(me) || (Boolean(me.employee_id) && can(me, 'commissions.own'))
  const canCalls = canSeeCalls(me)
  const canAttendance = can(me, 'attendance.view')
  const canReports = can(me, 'reports.view')
  const canCashier = canSeeCashier(me)
  const canStock = canSeeStock(me)
  const canProfit = canSeeProfit(me)
  const canInvoices = can(me, 'invoices.view')
  const canAccounting = canSeeAccounting(me)
  const canRecalls = can(me, 'recalls.view')
  const canCrm = can(me, 'crm.view')
  const canCustomers = canSeeCustomers(me)
  const canRecords = canSeeRecords(me)
  const canLeave = canSeeLeave(me)
  // Anyone linked to an employee has a working week; owners and managers look at anyone's.
  const canMyWeek = can(me, 'schedule.team_view') || (Boolean(me.employee_id) && can(me, 'shifts.view'))
  // Category leads, and the owner, managers and front desk (every category).
  // Owner and accountant prepare payroll; everyone else linked to an employee sees their own payslips.
  const canPayroll = can(me, 'payroll.view')
  const canPayslips = !canPayroll && Boolean(me.employee_id) && can(me, 'payroll.own')
  const canTickets = canSeeTickets(me)
  const canServices = can(me, 'customer_services.view')
  const canWork = work.categories === null || work.categories.length > 0
  const page = route.page === 'account' ? 'account'
    : route.page === 'chat' && can(me, 'chat.use') ? 'chat'
    : route.page === 'drive' && can(me, 'drive.use') ? 'drive'
    : route.page === 'tickets' && canTickets ? 'tickets'
    : route.page === 'settings' && canSettings ? 'settings'
    : route.page === 'customers' && canCustomers ? 'customers'
    // Customer 360 (pipeline, contact notes, service records with charts). Technicians open one customer they
    // served (from the calendar), not the list.
    : (route.page === 'crm' || route.page === 'customers') && (canCrm || (route.id && can(me, 'customers.view'))) ? 'crm'
    : route.page === 'customer-services' && canServices ? 'customer-services'
    : route.page === 'cashier' && canCashier ? 'cashier'
    : route.page === 'stock' && canStock ? 'stock'
    : route.page === 'profit' && canProfit ? 'profit'
    : route.page === 'invoices' && canInvoices ? 'invoices'
    : route.page === 'accounting' && canAccounting ? 'accounting'
    : route.page === 'recalls' && canRecalls ? 'recalls'
    : route.page === 'calls' && canCalls ? 'calls'
    : route.page === 'attendance' && canAttendance ? 'attendance'
    : route.page === 'reports' && canReports ? 'reports'
    : route.page === 'leave' && canLeave ? 'leave'
    : route.page === 'my-week' && canMyWeek ? 'my-week'
    : route.page === 'work' && canWork ? 'work'
    : route.page === 'payroll' && canPayroll ? 'payroll'
    : route.page === 'payslips' && canPayslips ? 'payslips'
    : route.page === 'commission' && canCommission ? 'commission'
    : route.page === 'records' && canRecords ? 'records'
    : route.page === 'dashboard' && canSeeDashboard(me) ? 'dashboard'
    // A link to the telesales report opens a telesale's own results.
    : (route.page === 'care' || (route.page === 'dashboard' && route.params.view === 'telesales')) && canSeeCare(me) ? 'care'
    : route.page === 'marketing' && canSeeMarketing(me) ? 'marketing'
    : route.page === 'assistant' && canUseAssistant(me) ? 'assistant'
    : route.page === 'inbox' && canInbox ? 'inbox'
      : route.page === '' && canInbox ? 'inbox' : 'calendar'

  const chooseBranch = (id) => { localStorage.setItem('spa.branch', id); setBranchId(id) }

  // Grouped like the work, not one long row: whoever has three screens sees three, not empty headings.
  const groups = [
    ['Tổng quan', [canSeeDashboard(me) && ['dashboard', 'Điều hành']]],
    ['Khách hàng', [
      canInbox && ['inbox', 'Hộp thư'], canCustomers && ['customers', 'Danh sách khách'], canCrm && ['crm', 'Khách 360'],
      canSeeCare(me) && ['care', 'Việc chăm sóc'],
      canRecalls && ['recalls', 'Tái khám'], canCalls && ['calls', 'Cuộc gọi'], canSeeMarketing(me) && ['marketing', 'Marketing'],
    ]],
    ['Lịch và dịch vụ', [
      can(me, 'bookings.view') && ['calendar', 'Lịch hẹn'], canServices && ['customer-services', 'Dịch vụ khách hàng'], canWork && ['work', 'Phân việc'], canRecords && ['records', 'Hồ sơ dịch vụ'],
      canMyWeek && ['my-week', me.employee_id ? 'Lịch của tôi' : 'Lịch nhân viên'],
    ]],
    ['Tiền và hàng', [
      canCashier && ['cashier', isCashier(me) || canAny(me, 'payments.view', 'reports.accounting') ? 'Thu ngân' : 'Kế hoạch điều trị'],
      canInvoices && ['invoices', 'Hóa đơn điện tử'], canStock && ['stock', can(me, 'expenses.view') ? 'Kho & chi' : 'Kho & labo'],
      canAccounting && ['accounting', 'Kế toán'], canProfit && ['profit', 'Lãi lỗ'], canReports && ['reports', 'Báo cáo'],
    ]],
    ['Nhân sự', [
      can(me, 'staff.view') && ['settings/staff', 'Nhân viên'],
      canAttendance && ['attendance', 'Chấm công'], canLeave && ['leave', 'Nghỉ phép'],
      canCommission && ['commission', seesAllCommission(me) ? 'Công & hoa hồng' : 'Hoa hồng'],
      canPayroll && ['payroll', 'Lương'], canPayslips && ['payslips', 'Phiếu lương'],
    ]],
    ['Nội bộ', [
      can(me, 'chat.use') && ['chat', 'Tin nhắn'], can(me, 'drive.use') && ['drive', 'Tài liệu'], canUseAssistant(me) && ['assistant', 'Trợ lý nội bộ'], canTickets && ['tickets', 'Nghiệm thu'], canSettings && ['settings', 'Cấu hình'],
    ]],
  ].map(([title, items]) => [title, items.filter(Boolean)]).filter(([, items]) => items.length)

  const titles = Object.fromEntries(groups.flatMap(([, items]) => items))
  // Hồ sơ nhân viên is one of the settings screens, with its own line in the menu.
  const current = page === 'settings' && route.id === 'staff' && titles['settings/staff'] ? 'settings/staff' : page

  return (
    <div className="flex h-full flex-col">
      <header className="shrink-0 border-b border-slate-200 bg-white">
        <div className="flex h-14 items-center gap-2 px-3 sm:gap-3 sm:px-4">
          <button type="button" onClick={() => setMenuOpen((v) => { localStorage.setItem('spa.menu', v ? 'closed' : 'open'); return !v })}
                  aria-expanded={menuOpen} aria-controls="main-menu" className="hidden rounded-lg px-2 py-1 text-sm text-slate-600 hover:bg-slate-100 lg:block">
            {menuOpen ? 'Ẩn menu' : 'Menu'}
          </button>
          <button type="button" onClick={() => setMenu(true)} aria-label="Mở menu" aria-expanded={menu}
                  className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M4 6h16M4 12h16M4 18h16" />
            </svg>
          </button>
          <div className="hidden whitespace-nowrap font-semibold text-slate-900 sm:block" title="Thẩm mỹ viện - Nha khoa Quốc tế Danama">Danama · Quản lý</div>
          <div className="truncate font-semibold text-slate-900 sm:hidden">{titles[current] || 'Danama'}</div>
          <div className="ml-auto flex min-w-0 items-center gap-2 text-sm sm:gap-3">
            {branches.length > 1 ? (
              <select
                className="min-w-0 max-w-[8.5rem] truncate rounded-lg border border-slate-300 px-2 py-1 sm:max-w-none"
                value={branch?.id}
                onChange={(e) => chooseBranch(e.target.value)}
                aria-label="Chi nhánh"
              >
                {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
            ) : (
              <span className="truncate text-slate-600">{branch?.name}</span>
            )}
            <NotificationBell />
            <span className="hidden whitespace-nowrap rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600 md:inline">{roleName(me)}</span>
            <a href="#/account" className={`hidden whitespace-nowrap lg:inline ${page === 'account' ? 'text-indigo-700' : 'text-slate-500'} hover:text-slate-800`}
               title={me.mfa_enabled ? 'Xác thực hai lớp: đang bật' : 'Xác thực hai lớp: chưa bật'}>
              Tài khoản{!me.mfa_enabled && <span className="ml-1 inline-block h-1.5 w-1.5 rounded-full bg-amber-500 align-middle" />}
            </a>
            <button type="button" onClick={logout} className="hidden whitespace-nowrap text-slate-500 hover:text-slate-800 lg:inline">Đăng xuất</button>
          </div>
        </div>
      </header>
      {menu && (
        <div className="fixed inset-0 z-40 bg-slate-900/40 lg:hidden" onMouseDown={() => setMenu(false)}>
          <nav className="flex h-full w-72 max-w-[85vw] flex-col bg-white shadow-xl" aria-label="Chức năng" onMouseDown={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
              <div>
                <div className="font-semibold text-slate-900">Danama · Quản lý</div>
                <div className="text-xs text-slate-500">{[me.full_name, roleName(me)].filter(Boolean).join(' · ')}</div>
              </div>
              <button type="button" onClick={() => setMenu(false)} className="p-1 text-slate-400 hover:text-slate-600" aria-label="Đóng menu">✕</button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto p-2"><MenuGroups groups={groups} page={current} onPick={() => setMenu(false)} /></div>
            <div className="flex justify-between border-t border-slate-200 px-4 py-3 text-sm">
              <a href="#/account" onClick={() => setMenu(false)} className="text-slate-600">Tài khoản</a>
              <button type="button" onClick={logout} className="text-slate-600">Đăng xuất</button>
            </div>
          </nav>
        </div>
      )}
      {error && <div className="p-3"><ErrorBanner error={error} onClose={() => setError(null)} /></div>}
      <div className="flex min-h-0 flex-1">
      {menuOpen && (
        <nav id="main-menu" aria-label="Menu chính" className="hidden w-52 shrink-0 overflow-y-auto border-r border-slate-200 bg-white px-2 py-3 lg:block">
          <MenuGroups groups={groups} page={current} />
        </nav>
      )}
      <main className="min-h-0 min-w-0 flex-1">
        {page === 'account' ? (
          <AccountPage onLoggedOut={() => setSession(null)} onChanged={load} />
        ) : page === 'chat' ? (
          <ChatPage me={me} roomId={route.id || null} />
        ) : page === 'drive' ? (
          <DrivePage me={me} space={['shared', 'mine', 'trash'].includes(route.id) ? route.id : 'shared'} folderId={route.sub || null} />
        ) : !branch ? (
          <div className="p-8 text-sm text-slate-500">Tài khoản chưa được giao cơ sở nào. Nhờ chủ spa giao cơ sở ở Cấu hình → Phân quyền.</div>
        ) : page === 'tickets' ? (
          <TicketsPage branch={branch} view={route.params.view} ticketId={route.id || null} />
        ) : page === 'settings' ? (
          <SettingsPage me={me} branch={branch} branches={branches} section={route.id} onBranchesChanged={load} />
        ) : page === 'cashier' ? (
          <CashierPage key={branch.id} me={me} branch={branch} branches={branches} customerId={route.id || null} view={route.params.view} />
        ) : page === 'customer-services' ? (
          <CustomerServicesPage key={branch.id} me={me} branch={branch} />
        ) : page === 'records' ? (
          <RecordsPage key={branch.id} me={me} branch={branch} selectedId={route.id || null} view={route.params.view} />
        ) : page === 'stock' ? (
          <StockPage key={branch.id} me={me} branch={branch} view={route.params.view} />
        ) : page === 'crm' ? (
          <Customer360Page key={route.id || 'list'} me={me} branch={branch} customerId={route.id || null} view={route.params.view} />
        ) : page === 'recalls' ? (
          <RecallsPage key={branch.id} me={me} branch={branch} />
        ) : page === 'invoices' ? (
          <InvoicesPage key={branch.id} me={me} branch={branch} invoiceId={route.id || null} view={route.params.view} />
        ) : page === 'accounting' ? (
          <AccountingPage key={branch.id} me={me} branch={branch} view={route.params.view} entryId={route.id || null} />
        ) : page === 'profit' ? (
          <ProfitPage key={branch.id} me={me} branch={branch} />
        ) : page === 'my-week' ? (
          <MySchedulePage key={branch.id} me={me} branch={branch} />
        ) : page === 'work' ? (
          <WorkPage key={branch.id} me={me} branch={branch} categories={work.categories} />
        ) : page === 'leave' ? (
          <LeavePage key={branch.id} branch={branch} me={me} />
        ) : page === 'reports' ? (
          <ReportsPage key={branch.id} branch={branch} me={me} />
        ) : page === 'attendance' ? (
          <AttendancePage key={branch.id} me={me} branch={branch} />
        ) : page === 'calls' ? (
          <CallsPage key={branch.id} me={me} branch={branch} selectedId={route.id} />
        ) : page === 'payroll' ? (
          <PayrollPage key={branch.id} me={me} branch={branch} view={route.params.view} />
        ) : page === 'payslips' ? (
          <MyPayslipsPage branch={branch} />
        ) : page === 'commission' ? (
          <CommissionPage key={branch.id} me={me} branch={branch} initialMonth={route.params.month} initialTab={route.params.tab} />
        ) : page === 'customers' ? (
          <CustomersPage me={me} branch={branch} branches={branches} selectedId={route.id} />
        ) : page === 'dashboard' ? (
          <DashboardPage me={me} branch={branch} branches={branches} params={route.params} />
        ) : page === 'care' ? (
          <CarePage key={branch.id} me={me} branch={branch} params={route.page === 'dashboard' ? { view: 'results' } : route.params} />
        ) : page === 'marketing' ? (
          <MarketingPage me={me} branch={branch} branches={branches} id={route.id || null} params={route.params} />
        ) : page === 'assistant' ? (
          <AssistantPage branch={branch} />
        ) : page === 'inbox' ? (
          <InboxPage me={me} branch={branch} selectedId={route.id} />
        ) : !can(me, 'bookings.view') ? (
          <div className="p-8 text-sm text-slate-500">Tài khoản chưa được cấp quyền xem màn hình này. Nhờ chủ spa cấp ở Cấu hình → Phân quyền.</div>
        ) : (
          <CalendarPage me={me} branch={branch} branches={branches} initialDay={route.params.day} initialBooking={route.params.booking} />
        )}
      </main>
      </div>
    </div>
  )
}

/** The menu, grouped like the work. A group's name is a band in the tabs' blue, so nobody takes it for a line to click. */
function MenuGroups({ groups, page, onPick }) {
  return groups.map(([title, items]) => (
    <div key={title} role="group" aria-label={title} className="mb-3">
      <div className="mb-1 select-none rounded-md bg-indigo-600 px-3 py-1 text-xs font-bold uppercase tracking-wide text-white">{title}</div>
      {items.map(([key, label]) => (
        <a key={key} href={`#/${key}`} aria-current={page === key ? 'page' : undefined} onClick={onPick}
           className={`flex items-center rounded-lg px-3 py-2 text-sm lg:py-1.5 ${page === key ? 'bg-indigo-50 font-medium text-indigo-800' : 'text-slate-700 hover:bg-slate-50'}`}>
          {label}{key === 'chat' && <UnreadChats />}
        </a>
      ))}
    </div>
  ))
}

/** How many internal chat messages are waiting, next to the menu entry. */
function UnreadChats() {
  const [data] = usePolling(() => api('/chat/unread'), 15000, [])
  const unread = data?.unread || 0
  if (!unread) return null
  return <span className="ml-auto rounded-full bg-rose-600 px-1.5 text-[11px] font-semibold leading-4 text-white">{unread > 99 ? '99+' : unread}</span>
}
