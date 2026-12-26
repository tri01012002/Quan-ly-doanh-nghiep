import { useEffect, useState } from 'react'

import { api, errorText, getToken } from '../../lib/api.js'
import { can, canAny, CUSTOMER_SOURCES, LEAD_STATUS, sourceLabel, TIERS } from '../../lib/labels.js'
import { fmtDateTime, relative } from '../../lib/time.js'
import { BackToList, Badge, Button, Empty, ErrorBanner } from '../../components/ui.jsx'
const navigate = (hash) => { window.location.hash = hash }
import CustomerDetail from './CustomerDetail.jsx'
import NewCustomerDialog from './NewCustomerDialog.jsx'
import { ScopeNote } from './scope.jsx'
import { CustomerAdminDialog } from './CustomerLifecycle.jsx'

export const canSeeCustomers = (me) => can(me, 'customers.view')

const selectClass = 'rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm'

const PAGE = 300
const DOING = { completed: 'Bạn đã làm', checked_in: 'Bạn đang làm', no_show: 'Khách không đến' }

/** Khách hàng: every lead and customer, classified, with who looks after them and their care history. */
export default function CustomersPage({ me, branch, branches, selectedId }) {
  const [filters, setFilters] = useState({ q: '', lead_status: '', tier: '', source: '', assigned: '', branch_id: '', follow_up_due: false })
  const [limit, setLimit] = useState(PAGE)
  const [rows, setRows] = useState(null)
  const [summary, setSummary] = useState(null)
  const [assignees, setAssignees] = useState([])
  const [error, setError] = useState(null)
  const [creating, setCreating] = useState(false)
  const [admin, setAdmin] = useState(false)
  const [notice, setNotice] = useState(null)
  const [tick, setTick] = useState(0)

  const set = (key, value) => setFilters((f) => ({ ...f, [key]: value }))
  const params = { ...filters, follow_up_due: filters.follow_up_due || undefined, limit }
  const scope = summary?.scope
  const own = ['mine', 'served'].includes(scope?.kind) // say what they do for the customer, not which colleague looks after them
  const listed = filters.follow_up_due ? summary?.follow_up_due : filters.lead_status ? summary?.by_status[filters.lead_status] : summary?.total
  const branchName = (id) => branches.find((b) => b.id === id)?.name

  useEffect(() => setLimit(PAGE), [filters])

  useEffect(() => {
    api('/customers/assignees').then(setAssignees).catch(() => setAssignees([]))
  }, [])

  useEffect(() => {
    let alive = true
    const timer = setTimeout(() => {
      Promise.all([
        api('/customers', { params }),
        api('/customers/summary', { params: { q: filters.q, tier: filters.tier, source: filters.source, assigned: filters.assigned, branch_id: filters.branch_id } }),
      ]).then(([list, counts]) => {
        if (!alive) return
        setRows(list)
        setSummary(counts)
        setError(null)
      }).catch((err) => alive && setError(errorText(err)))
    }, filters.q ? 250 : 0)
    return () => { alive = false; clearTimeout(timer) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [JSON.stringify(filters), limit, tick])

  const reload = () => setTick((t) => t + 1)

  const exportCsv = async () => {
    // A real download from the server: the export permission is checked there, not only here.
    const url = new URL('/api/v1/customers/export', window.location.origin)
    for (const [k, v] of Object.entries(params)) if (v !== '' && v !== undefined && k !== 'limit') url.searchParams.set(k, v)
    const res = await fetch(url, { headers: { Authorization: `Bearer ${getToken()}` } })
    if (!res.ok) {
      const data = await res.json().catch(() => null)
      setError(data?.error?.code === 'permission_denied' ? 'Vai trò của bạn chưa được cấp quyền tải danh sách khách' : 'Không tải được danh sách')
      return
    }
    const link = document.createElement('a')
    link.href = URL.createObjectURL(await res.blob())
    link.download = 'khach-hang.csv'
    link.click()
    URL.revokeObjectURL(link.href)
  }

  const statusTab = (key, label, count) => (
    <button
      key={key || 'all'}
      type="button"
      onClick={() => setFilters((f) => ({ ...f, lead_status: key, follow_up_due: false }))}
      aria-pressed={filters.lead_status === key && !filters.follow_up_due}
      className={`rounded-lg px-2.5 py-1 text-xs font-medium ${filters.lead_status === key && !filters.follow_up_due ? 'bg-indigo-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50'}`}
    >
      {label}{count !== undefined && <span className="ml-1 opacity-70">{count}</span>}
    </button>
  )

  return (
    <div className="flex h-full">
      <section className={`${selectedId ? 'hidden lg:flex' : 'flex'} w-full shrink-0 flex-col border-r border-slate-200 bg-white lg:w-[30rem]`}>
        <div className="space-y-2 border-b border-slate-200 p-3">
          <div className="flex items-center gap-2">
            <input
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              placeholder="Tìm tên (có dấu hoặc không), số điện thoại hoặc mã KH"
              value={filters.q}
              onChange={(e) => set('q', e.target.value)}
              aria-label="Tìm khách"
            />
            {can(me, 'customers.add') && <Button variant="primary" className="whitespace-nowrap" onClick={() => setCreating(true)}>Thêm khách</Button>}
            {canAny(me, 'customers.merge', 'customers.merge_request', 'customers.delete', 'customers.restore') && <Button className="whitespace-nowrap" onClick={() => setAdmin(true)} title="Hồ sơ trùng, đề nghị gộp, hồ sơ đã xóa">Gộp / Đã xóa</Button>}
          </div>
          {notice && (
            <p className="rounded-lg bg-emerald-50 px-3 py-1.5 text-xs text-emerald-800" role="status">
              {notice} <button type="button" className="ml-1 underline" onClick={() => setNotice(null)}>Đóng</button>
            </p>
          )}
          <ScopeNote scope={scope} />
          <div className="flex flex-wrap gap-1.5" aria-label="Lọc theo trạng thái">
            {statusTab('', 'Tất cả', summary?.total)}
            {Object.entries(LEAD_STATUS).map(([k, v]) => statusTab(k, v.label, summary?.by_status[k]))}
            <button
              type="button"
              onClick={() => setFilters((f) => ({ ...f, lead_status: '', follow_up_due: !f.follow_up_due }))}
              aria-pressed={filters.follow_up_due}
              className={`rounded-lg px-2.5 py-1 text-xs font-medium ${filters.follow_up_due ? 'bg-rose-600 text-white' : 'bg-rose-50 text-rose-700 ring-1 ring-rose-200 hover:bg-rose-100'}`}
            >
              Đến hạn gọi lại <span className="opacity-70">{summary?.follow_up_due ?? ''}</span>
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            <select className={selectClass} value={filters.tier} onChange={(e) => set('tier', e.target.value)} aria-label="Phân loại">
              <option value="">Mọi phân loại</option>
              {Object.entries(TIERS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
            <select className={selectClass} value={filters.source} onChange={(e) => set('source', e.target.value)} aria-label="Nguồn">
              <option value="">Mọi nguồn</option>
              {CUSTOMER_SOURCES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
            {scope?.kind === 'all' && branches.length > 1 && (
              <select className={selectClass} value={filters.branch_id} onChange={(e) => set('branch_id', e.target.value)} aria-label="Cơ sở">
                <option value="">Mọi cơ sở</option>
                {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
            )}
            {scope && !['mine', 'served'].includes(scope.kind) && (
              <select className={selectClass} value={filters.assigned} onChange={(e) => set('assigned', e.target.value)} aria-label="Người phụ trách">
                <option value="">Mọi người phụ trách</option>
                <option value="me">Khách của tôi</option>
                <option value="none">Chưa có người phụ trách</option>
                {assignees.filter((a) => a.user_id !== me.user_id).map((a) => <option key={a.user_id} value={a.user_id}>{a.full_name}</option>)}
              </select>
            )}
            {can(me, 'customers.export') && <Button variant="ghost" onClick={exportCsv}>Tải CSV</Button>}
          </div>
        </div>
        {error && <div className="p-3"><ErrorBanner error={error} onClose={() => setError(null)} /></div>}
        <ul className="min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto">
          {rows === null && <li className="p-4 text-sm text-slate-500">Đang tải…</li>}
          {rows?.length === 0 && <li className="p-4 text-sm text-slate-500">Không có khách nào khớp bộ lọc.</li>}
          {rows?.map((c) => (
            <li key={c.id}>
              <a
                href={`#/customers/${c.id}`}
                aria-current={c.id === selectedId ? 'true' : undefined}
                className={`block px-4 py-2.5 ${c.id === selectedId ? 'bg-indigo-50' : 'hover:bg-slate-50'}`}
              >
                <div className="flex items-center gap-2">
                  <span className="truncate text-sm font-medium text-slate-900">{c.full_name}</span>
                  {c.tier !== 'normal' && <Badge className={TIERS[c.tier].badge}>{TIERS[c.tier].label}</Badge>}
                  <Badge className={`ml-auto ${LEAD_STATUS[c.lead_status]?.badge}`}>{LEAD_STATUS[c.lead_status]?.label}</Badge>
                </div>
                <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                  {c.code && <span className="font-mono">{c.code}</span>}
                  <span>{c.phone}</span>
                  <span>· {sourceLabel(c.source)}</span>
                  {c.interest && <span className="truncate">· {c.interest}</span>}
                </div>
                <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-400">
                  <span className="truncate">{own ? (c.my_work ? `${DOING[c.my_work.status] || 'Bạn sẽ làm'}: ${c.my_work.service} · ${fmtDateTime(c.my_work.at, 'Asia/Ho_Chi_Minh')}` : c.assigned_user_id === me.user_id ? 'Bạn phụ trách' : 'Khách của bạn')
                    : c.assigned_name ? `Phụ trách: ${c.assigned_name}` : 'Chưa có người phụ trách'}</span>
                  {scope?.kind === 'all' && branchName(c.branch_id) && <span>· {branchName(c.branch_id)}</span>}
                  {c.next_follow_up_on && ['new', 'contacted', 'follow_up'].includes(c.lead_status) && (
                    <span className="text-amber-700">· Gọi lại {c.next_follow_up_on.split('-').reverse().join('/')}</span>
                  )}
                  <span className="ml-auto">{relative(c.last_activity_at || c.created_at)}</span>
                </div>
              </a>
            </li>
          ))}
          {rows && listed > rows.length && (
            <li className="p-3 text-center text-xs text-slate-500">
              Đang hiện {rows.length}/{listed} khách.{' '}
              <button type="button" className="font-medium text-indigo-700 hover:underline" onClick={() => setLimit((n) => n + PAGE)}>Xem thêm</button>
            </li>
          )}
        </ul>
      </section>
      <section className={`${selectedId ? '' : 'hidden lg:block'} min-h-0 min-w-0 flex-1 overflow-y-auto bg-slate-50`}>
        {selectedId && <BackToList href="#/customers" />}
        {selectedId ? (
          <CustomerDetail
            key={selectedId}
            me={me}
            branches={branches}
            customerId={selectedId}
            assignees={assignees}
            onChanged={reload}
          />
        ) : (
          <Empty>Chọn một khách để xem hồ sơ, phân loại và lịch sử chăm sóc.</Empty>
        )}
      </section>
      {creating && (
        <NewCustomerDialog
          me={me}
          branch={branch}
          assignees={assignees}
          onClose={() => setCreating(false)}
          onCreated={(c) => { setCreating(false); reload(); navigate(`#/customers/${c.id}`) }}
          onOpenExisting={(id) => { setCreating(false); navigate(`#/customers/${id}`) }}
          onLeadRecorded={(c, info) => {
            setCreating(false)
            reload()
            setNotice(`Đã ghi lead vào hồ sơ khách cũ ${info.code} ${info.full_name}${info.hidden ? ' (hồ sơ được phục hồi)' : ''}, không tạo trùng.`)
            if (info.visible) navigate(`#/customers/${c.id}`)
          }}
        />
      )}
      {admin && <CustomerAdminDialog me={me} onClose={() => setAdmin(false)} onChanged={reload} />}
    </div>
  )
}
