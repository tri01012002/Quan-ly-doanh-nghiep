import { useEffect, useMemo, useState } from 'react'

import { api } from '../../lib/api.js'
import { DEPARTMENTS } from '../../lib/labels.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { useAction, useLoad } from './common.jsx'
import AccountTab from './permissions/AccountTab.jsx'
import FunctionsTab from './permissions/FunctionsTab.jsx'
import HistoryTab from './permissions/HistoryTab.jsx'
import RolesTab, { RoleDialog } from './permissions/RolesTab.jsx'
import ScopesTab from './permissions/ScopesTab.jsx'
import { scopeLabel } from './permissions/scopes.js'

const TABS = [['roles', 'Danh sách vai trò'], ['functions', 'Phân quyền chức năng'], ['scopes', 'Phạm vi dữ liệu'],
  ['accounts', 'Phân quyền theo nhân viên'], ['history', 'Nhật ký phân quyền']]
const NO_FILTER = { company: '', brand: '', branch: '', department: '', team: '' }
const selectClass = 'max-w-56 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm'

const fromHash = () => {
  const params = new URLSearchParams(window.location.hash.split('?')[1] || '')
  return { tab: TABS.some(([k]) => k === params.get('tab')) ? params.get('tab') : 'roles', user: params.get('user') || '' }
}

/** Cấu hình > Phân quyền. The owner decides per role, and per account, what may be done and on which data; the server
 *  checks every action against it. Changes wait here until "Lưu thay đổi". */
export default function PermissionsSection() {
  const [data, loadError, reload] = useLoad(() => api('/permissions'), [])
  const [accounts, accountsError, reloadAccounts] = useLoad(() => api('/permissions/accounts'), [])
  const [tab, setTab] = useState(() => fromHash().tab)
  const [userId, setUserId] = useState(() => fromHash().user)
  const [role, setRole] = useState('manager_spa')
  const [filter, setFilter] = useState(NO_FILTER)
  const [search, setSearch] = useState('')
  const [granted, setGranted] = useState('')
  const [cells, setCells] = useState({}) // "role|permission" -> allowed
  const [scopes, setScopes] = useState({}) // "role|resource:action" -> { scope, branch_ids }
  const [dialog, setDialog] = useState(null)
  const [tick, setTick] = useState(0) // the log is read again after each save
  const [notice, setNotice] = useState(null)

  useEffect(() => {
    const onHash = () => { const h = fromHash(); if (window.location.hash.includes('tab=')) { setTab(h.tab); if (h.user) setUserId(h.user) } }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  // Company, brand, branch, department and team narrow down the accounts, and the roles these accounts have.
  const filtering = Object.values(filter).some(Boolean)
  const places = useMemo(() => new Set((data?.branches || []).filter((b) => (!filter.company || b.company_id === filter.company)
    && (!filter.brand || b.brand === filter.brand) && (!filter.branch || b.id === filter.branch)).map((b) => b.id)), [data, filter])
  if (loadError || accountsError) return <ErrorBanner error={loadError || accountsError} />
  if (!data || !accounts) return <p className="text-sm text-slate-500">Đang tải…</p>

  const byPlace = filter.company || filter.brand || filter.branch
  const shownAccounts = accounts.filter((a) => (!byPlace || a.branch_ids === null || a.branch_ids.some((id) => places.has(id)))
    && (!filter.department || a.department === filter.department) && (!filter.team || a.teams.some((t) => t.id === filter.team)))
  const used = new Set(shownAccounts.map((a) => a.profile))
  const shownRoles = data.role_info.filter((r) => !filtering || used.has(r.key))
  const editableRoles = shownRoles.filter((r) => !r.locked)
  const current = editableRoles.some((r) => r.key === role) ? role : editableRoles[0]?.key || role
  const count = Object.keys(cells).length + Object.keys(scopes).length

  const drop = () => { setCells({}); setScopes({}) }
  const setCell = (permission, allowed) => setCells((old) => {
    const next = { ...old }
    if (allowed === permission.roles[current]) delete next[`${current}|${permission.key}`]
    else next[`${current}|${permission.key}`] = allowed
    return next
  })
  const setScope = (key, value) => setScopes((old) => {
    const saved = data.scopes[current][key]
    const next = { ...old }
    if (value.scope === saved.scope && value.branch_ids.join() === saved.branch_ids.join()) delete next[`${current}|${key}`]
    else next[`${current}|${key}`] = value
    return next
  })
  const refreshed = (text) => { setDialog(null); setNotice(text); setTick((n) => n + 1); reload(); reloadAccounts() }
  const go = (key) => { setTab(key); setNotice(null) }
  const pick = (key, value) => setFilter((f) => ({ ...f, [key]: value, ...(['company', 'brand'].includes(key) ? { branch: '', team: '' } : key === 'branch' ? { team: '' } : {}) }))
  const branchOptions = data.branches.filter((b) => (!filter.company || b.company_id === filter.company) && (!filter.brand || b.brand === filter.brand))
  const teamOptions = data.teams.filter((t) => !byPlace || places.has(t.branch_id))

  const filterSelect = (key, label, options) => (
    <select className={selectClass} value={filter[key]} onChange={(e) => pick(key, e.target.value)} aria-label={label}>
      <option value="">{label}: tất cả</option>{options.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
    </select>
  )

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start gap-3">
        <div className="mr-auto max-w-2xl">
          <h1 className="text-lg font-semibold text-slate-900">Quản lý vai trò và phân quyền</h1>
          <p className="mt-1 text-sm text-slate-500">Thiết lập quyền truy cập, quyền thao tác và phạm vi dữ liệu cho từng vai trò, cơ sở và nhân viên.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {data.can_edit && <Button onClick={() => setDialog({ type: 'role' })}>Thêm vai trò</Button>}
          {data.can_edit && <Button onClick={() => setDialog({ type: 'role', copy: current })}>Sao chép vai trò</Button>}
          {data.can_edit && <Button onClick={() => setDialog({ type: 'reset' })}>Khôi phục mặc định</Button>}
          <Button onClick={() => go('history')}>Xem lịch sử</Button>
          {data.can_edit && <Button disabled={!count} onClick={drop}>Hủy thay đổi</Button>}
          {data.can_edit && <Button variant="primary" disabled={!count} onClick={() => setDialog({ type: 'save' })}>Lưu thay đổi{count > 0 && ` (${count})`}</Button>}
        </div>
      </div>
      {!data.can_edit && <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">Bạn chỉ xem. Chỉ chủ doanh nghiệp đổi được phân quyền.</p>}
      {notice && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{notice}</p>}

      <div className="flex flex-wrap gap-2 rounded-xl border border-slate-200 bg-white p-3">
        {filterSelect('company', 'Doanh nghiệp', data.companies.map((c) => [c.id, c.name]))}
        {filterSelect('brand', 'Thương hiệu', data.brands.map((b) => [b, b]))}
        {filterSelect('branch', 'Cơ sở', branchOptions.map((b) => [b.id, b.name]))}
        {filterSelect('department', 'Phòng ban', Object.entries(DEPARTMENTS))}
        {filterSelect('team', 'Nhóm nhân viên', teamOptions.map((t) => [t.id, t.name]))}
        <select className={selectClass} value={current} onChange={(e) => { setRole(e.target.value); if (tab === 'roles') go('functions') }} aria-label="Vai trò">
          {editableRoles.map((r) => <option key={r.key} value={r.key}>Vai trò: {r.name}</option>)}
        </select>
        <select className={selectClass} value={userId} onChange={(e) => { setUserId(e.target.value); if (e.target.value) go('accounts') }} aria-label="Tài khoản">
          <option value="">Tài khoản: chọn</option>
          {shownAccounts.map((a) => <option key={a.user_id} value={a.user_id}>{a.full_name} · {a.profile_name}</option>)}
        </select>
        <input className={`${selectClass} w-52`} value={search} placeholder="Tìm chức năng" aria-label="Tìm chức năng" onChange={(e) => setSearch(e.target.value)} />
        <select className={selectClass} value={granted} onChange={(e) => setGranted(e.target.value)} aria-label="Lọc quyền">
          <option value="">Mọi quyền</option><option value="on">Đã cấp</option><option value="off">Chưa cấp</option><option value="changed">Đã thay đổi</option>
        </select>
        {(filtering || search || granted) && <Button variant="ghost" onClick={() => { setFilter(NO_FILTER); setSearch(''); setGranted('') }}>Bỏ lọc</Button>}
      </div>

      <div className="flex gap-1 overflow-x-auto border-b border-slate-200" role="tablist">
        {TABS.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => go(key)}
                  className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm ${tab === key ? 'border-indigo-600 font-medium text-indigo-700' : 'border-transparent text-slate-600 hover:text-slate-900'}`}>{label}</button>
        ))}
      </div>

      {tab === 'roles' && <RolesTab data={data} roles={shownRoles} onOpen={(key) => { setRole(key); go('functions') }}
                                    onEdit={(r) => setDialog({ type: 'role', role: r })} onCopy={(key) => setDialog({ type: 'role', copy: key })} />}
      {tab === 'functions' && <FunctionsTab data={data} role={current} cells={cells} scopes={scopes} search={search} granted={granted} onCell={setCell} onScope={setScope} />}
      {tab === 'scopes' && <ScopesTab data={data} role={current} cells={cells} scopes={scopes} search={search} onScope={setScope} />}
      {tab === 'accounts' && <AccountTab key={userId} data={data} accounts={shownAccounts} userId={userId} search={search} granted={granted} onPick={setUserId}
                                         onSaved={(name) => refreshed(`Đã lưu quyền của ${name}. Có hiệu lực ngay ở thao tác tiếp theo.`)} />}
      {tab === 'history' && <HistoryTab key={tick} roles={data.role_info} accounts={accounts} />}

      {dialog?.type === 'role' && <RoleDialog data={data} role={dialog.role} copy={dialog.copy} onClose={() => setDialog(null)}
                                              onSaved={(r) => { refreshed(`Đã lưu vai trò ${r.name}.`); if (r.key) setRole(r.key) }} />}
      {dialog?.type === 'save' && <SaveDialog data={data} cells={cells} scopes={scopes} onClose={() => setDialog(null)}
                                              onSaved={() => { drop(); refreshed('Đã lưu thay đổi. Có hiệu lực ngay, nhân viên không cần đăng nhập lại.') }} />}
      {dialog?.type === 'reset' && <ResetDialog role={data.role_info.find((r) => r.key === current)} onClose={() => setDialog(null)}
                                                onSaved={() => { drop(); refreshed('Đã khôi phục quyền mặc định.') }} />}
    </div>
  )
}

function SaveDialog({ data, cells, scopes, onClose, onSaved }) {
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  const names = Object.fromEntries(data.role_info.map((r) => [r.key, r.name]))
  const labels = Object.fromEntries(data.permissions.map((p) => [p.key, p]))
  const save = () => run(async () => {
    await api('/permissions', { method: 'PUT', body: {
      changes: Object.entries(cells).map(([key, allowed]) => { const [role, permission] = key.split('|'); return { role, permission, allowed } }),
      scopes: Object.entries(scopes).map(([key, v]) => {
        const [role, what] = key.split('|')
        const [resource, action] = what.split(':')
        return { role, resource, action, scope: v.scope, branch_ids: v.branch_ids }
      }), reason: reason.trim() || null } })
    onSaved()
  })
  return (
    <Modal title="Lưu thay đổi phân quyền" onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy} onClick={save}>Lưu thay đổi</Button></>}>
      <ErrorBanner error={error} />
      <ul className="max-h-64 space-y-1 overflow-y-auto text-sm">
        {Object.entries(cells).map(([key, on]) => {
          const [role, permission] = key.split('|')
          return <li key={key}><b>{names[role]}</b>: <span className={on ? 'text-emerald-700' : 'text-rose-700'}>{on ? 'cấp' : 'thu hồi'}</span> “{labels[permission].label}”</li>
        })}
        {Object.entries(scopes).map(([key, v]) => {
          const [role, what] = key.split('|')
          const [resource, action] = what.split(':')
          const r = data.resources.find((x) => x.key === resource)
          return <li key={key}><b>{names[role]}</b>: phạm vi {r.label}{action && ` (${r.actions[action]})`} → {scopeLabel(data, v.scope, { role, resource: r.key })}</li>
        })}
      </ul>
      <Field label="Lý do (ghi vào nhật ký)"><input className={inputClass} value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} /></Field>
    </Modal>
  )
}

function ResetDialog({ role, onClose, onSaved }) {
  const [all, setAll] = useState(false)
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  const reset = () => run(async () => {
    await api('/permissions/reset', { method: 'POST', body: { role: all ? null : role.key, reason: reason.trim() || null } })
    onSaved()
  })
  return (
    <Modal title="Khôi phục quyền mặc định" onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="danger" disabled={busy} onClick={reset}>Khôi phục</Button></>}>
      <ErrorBanner error={error} />
      <div className="space-y-2 text-sm">
        <label className="flex items-center gap-2"><input type="radio" checked={!all} onChange={() => setAll(false)} />Chỉ vai trò {role?.name}</label>
        <label className="flex items-center gap-2"><input type="radio" checked={all} onChange={() => setAll(true)} />Tất cả vai trò</label>
      </div>
      <p className="text-sm text-slate-600">Quyền và phạm vi dữ liệu đã đổi của vai trò trở lại mặc định. Quyền riêng của từng nhân viên giữ nguyên.</p>
      <Field label="Lý do (ghi vào nhật ký)"><input className={inputClass} value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} /></Field>
    </Modal>
  )
}
