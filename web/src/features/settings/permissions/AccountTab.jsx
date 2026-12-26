import { useState } from 'react'

import { api } from '../../../lib/api.js'
import { DEPARTMENTS } from '../../../lib/labels.js'
import { Badge, Button, ErrorBanner, Field, inputClass } from '../../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../common.jsx'
import PermissionTable from './PermissionTable.jsx'
import ScopePicker from './ScopePicker.jsx'
import { usesResource } from './scopes.js'

// Only the accountants' accounts: everybody else is given branches by name.
const PLACES = { branches: 'Chọn cơ sở', brand: 'Theo thương hiệu', company: 'Theo doanh nghiệp', all: 'Toàn hệ thống' }

/** One account: its role and branches, what it inherits, what is granted or withdrawn just for it, and the result. */
export default function AccountTab({ data, accounts, userId, search, granted, onPick, onSaved }) {
  const [q, setQ] = useState('')
  const branchNames = Object.fromEntries(data.branches.map((b) => [b.id, b.name]))
  const where = (a) => (a.branch_ids === null ? 'Toàn hệ thống' : a.branch_ids.map((id) => branchNames[id] || 'Cơ sở khác').join(', ') || 'Chưa giao cơ sở')
  if (userId) return <Account data={data} userId={userId} where={where} search={search} granted={granted} onBack={() => onPick('')} onSaved={onSaved} />
  const needle = q.trim().toLowerCase()
  const rows = accounts.filter((a) => !needle || `${a.full_name} ${a.email} ${a.employee_code || ''}`.toLowerCase().includes(needle))
  return (
    <div className="space-y-3">
      <input className={`${inputClass} max-w-sm`} value={q} placeholder="Tìm tên, email, mã nhân viên" aria-label="Tìm tài khoản" onChange={(e) => setQ(e.target.value)} />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50"><tr><Th>Tài khoản</Th><Th>Vai trò</Th><Th>Cơ sở</Th><Th>Phòng ban, nhóm</Th><Th>Quyền riêng</Th><Th /></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {rows.length === 0 && <tr><Td colSpan={6} className="text-slate-500">Không có tài khoản nào khớp.</Td></tr>}
            {rows.map((a) => (
              <tr key={a.user_id}>
                <Td><div className="font-medium text-slate-900">{a.full_name}{a.status !== 'active' && <span className="font-normal text-rose-700"> (đang khóa)</span>}</div><div className="text-xs text-slate-500">{a.email}</div></Td>
                <Td>{a.profile_name}</Td><Td className={a.branch_ids?.length === 0 ? 'text-rose-700' : ''}>{where(a)}</Td>
                <Td className="text-slate-600">{[DEPARTMENTS[a.department], ...a.teams.map((t) => t.name + (t.leads ? ' (trưởng nhóm)' : ''))].filter(Boolean).join(' · ') || '—'}</Td>
                <Td>{a.exceptions ? <Badge className="bg-amber-100 text-amber-800">{a.exceptions}</Badge> : '—'}</Td>
                <Td className="text-right"><Button className="!px-2 !py-0.5 text-xs" onClick={() => onPick(a.user_id)}>Xem quyền</Button></Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

function Account({ data, userId, where, search, granted, onBack, onSaved }) {
  const [account, loadError] = useLoad(() => api(`/permissions/accounts/${userId}`), [userId])
  const [cells, setCells] = useState({}) // permission -> true | false | null (as the role)
  const [scopes, setScopes] = useState({}) // "resource:action" -> { scope | null, branch_ids }
  const [place, setPlace] = useState(null)
  const [role, setRole] = useState(null)
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  if (loadError) return <ErrorBanner error={loadError} />
  if (!account) return <p className="text-sm text-slate-500">Đang tải…</p>

  const editable = account.can_edit
  const org = place || { org_scope: account.org_scope, scope_ref: account.scope_ref || '', branch_ids: account.org_scope === 'branches' ? account.branch_ids || [] : [] }
  const profile = role ?? account.profile
  const wide = Boolean(data.role_info.find((r) => r.key === profile)?.wide) || org.org_scope !== 'branches'
  const branchIds = place ? (org.org_scope === 'branches' ? org.branch_ids : null) : account.branch_ids
  const count = Object.keys(cells).length + Object.keys(scopes).length + (place ? 1 : 0) + (role && role !== account.profile ? 1 : 0)
  const own = (p) => (p.key in cells ? cells[p.key] : account.permissions[p.key].exception)
  const effective = (p) => (p.key in cells ? (cells[p.key] ?? account.permissions[p.key].inherited) : account.permissions[p.key].effective)
  // Inherited -> the opposite as an exception -> back to the role's.
  const toggle = (p) => setCells((old) => {
    const saved = account.permissions[p.key]
    const next = own(p) === null ? !saved.inherited : null
    const copy = { ...old }
    if (next === saved.exception) delete copy[p.key]
    else copy[p.key] = next
    return copy
  })
  const scopeOf = (key) => {
    const s = account.scopes.find((x) => `${x.resource}:${x.action}` === key)
    return { ...s, value: scopes[key] || { scope: s.exception, branch_ids: s.exception ? s.branch_ids : [] } }
  }
  const setScope = (key, value) => setScopes((old) => {
    const s = scopeOf(key), copy = { ...old }
    if (value.scope === s.exception && (!value.scope || value.branch_ids.join() === s.branch_ids.join())) delete copy[key]
    else copy[key] = value
    return copy
  })
  const save = () => run(async () => {
    const body = { reason: reason.trim(), exceptions: Object.entries(cells).map(([permission, allowed]) => ({ permission, allowed })),
      scopes: Object.entries(scopes).map(([key, v]) => { const [resource, action] = key.split(':'); return { resource, action, scope: v.scope, branch_ids: v.branch_ids } }) }
    if (role && role !== account.profile) body.access_role = role
    if (place) Object.assign(body, { org_scope: org.org_scope, scope_ref: ['brand', 'company'].includes(org.org_scope) ? org.scope_ref || null : null, branch_ids: org.org_scope === 'branches' ? org.branch_ids : null })
    await api(`/permissions/accounts/${userId}`, { method: 'PUT', body })
    onSaved(account.full_name)
    onBack()
  })
  const refs = org.org_scope === 'company' ? data.companies.map((c) => [c.id, c.name]) : data.brands.map((b) => [b, b])

  return (
    <div className="space-y-4">
      <button type="button" className="text-sm text-indigo-700 hover:underline" onClick={onBack}>← Danh sách tài khoản</button>
      <Card className="p-4">
        <div className="flex flex-wrap items-start gap-x-8 gap-y-2 text-sm">
          <div><div className="text-base font-semibold text-slate-900">{account.full_name}</div><div className="text-slate-500">{account.email}</div></div>
          <div><div className="text-xs text-slate-500">Hồ sơ nhân viên</div>{account.employee_id ? [account.employee_code, DEPARTMENTS[account.department], account.job_title].filter(Boolean).join(' · ') : 'Chưa gắn hồ sơ'}</div>
          <div><div className="text-xs text-slate-500">Cơ sở</div>{where(account)}</div>
          <div><div className="text-xs text-slate-500">Nhóm</div>{account.teams.map((t) => t.name + (t.leads ? ' (trưởng nhóm)' : '')).join(', ') || '—'}</div>
          <div><div className="text-xs text-slate-500">Vai trò</div>{account.profile_name}</div>
        </div>
        {account.base_role === 'owner' && <p className="mt-3 text-sm text-slate-600">Chủ doanh nghiệp có toàn quyền trên toàn hệ thống, không đổi được.</p>}
        {editable && (
          <div className="mt-4 grid gap-3 border-t border-slate-100 pt-4 sm:grid-cols-3">
            <Field label="Vai trò">
              <select className={inputClass} value={profile} onChange={(e) => setRole(e.target.value)}>
                {!account.roles.some((r) => r.key === account.profile) && <option value={account.profile}>{account.profile_name}</option>}
                {account.roles.map((r) => <option key={r.key} value={r.key}>{r.name}</option>)}
              </select>
            </Field>
            {wide && <Field label="Phạm vi tổ chức">
              <select className={inputClass} value={org.org_scope} onChange={(e) => setPlace({ ...org, org_scope: e.target.value, scope_ref: '' })}>
                {Object.entries(PLACES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </Field>}
            {org.org_scope === 'branches' ? (
              <div className="text-sm"><div className="mb-1 font-medium text-slate-700">Cơ sở được giao</div>
                {data.branches.filter((b) => b.is_active || org.branch_ids.includes(b.id)).map((b) => (
                  <label key={b.id} className="flex items-center gap-2"><input type="checkbox" checked={org.branch_ids.includes(b.id)}
                    onChange={(e) => setPlace({ ...org, branch_ids: e.target.checked ? [...org.branch_ids, b.id] : org.branch_ids.filter((x) => x !== b.id) })} />{b.name}</label>
                ))}
                {org.branch_ids.length === 0 && <p className="text-xs text-rose-700">Chưa giao cơ sở nào: tài khoản không xem được dữ liệu.</p>}
              </div>
            ) : org.org_scope !== 'all' && (
              <Field label={org.org_scope === 'company' ? 'Doanh nghiệp' : 'Thương hiệu'}>
                <select className={inputClass} value={org.scope_ref} onChange={(e) => setPlace({ ...org, scope_ref: e.target.value })}>
                  <option value="">Chọn</option>{refs.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </Field>
            )}
          </div>
        )}
      </Card>

      {editable && (
        <Card className="sticky top-0 z-30 flex flex-wrap items-center gap-2 p-3">
          <input className={`${inputClass} !w-auto min-w-64 flex-1`} value={reason} maxLength={300} placeholder="Lý do thay đổi (bắt buộc, ghi vào nhật ký)" aria-label="Lý do thay đổi" onChange={(e) => setReason(e.target.value)} />
          <Button disabled={!count} onClick={() => { setCells({}); setScopes({}); setPlace(null); setRole(null) }}>Hủy thay đổi</Button>
          <Button variant="primary" disabled={busy || !count || reason.trim().length < 3} onClick={save}>Lưu quyền nhân viên{count > 0 && ` (${count})`}</Button>
        </Card>
      )}
      <ErrorBanner error={error} />

      <PermissionTable data={data} search={search} granted={granted}
        state={(p) => ({ on: effective(p), changed: own(p) !== null })}
        cell={(p) => {
          const saved = account.permissions[p.key], mine = own(p)
          return (
            <span className="inline-flex items-center gap-0.5">
              <input type="checkbox" checked={effective(p)} disabled={!editable || saved.locked || (saved.locked && mine === null)} aria-label={p.label}
                     title={`${p.label}\nTheo vai trò: ${saved.inherited ? 'có' : 'không'}${mine === null ? '' : mine ? '\nCấp riêng' : '\nThu hồi riêng'}${saved.reason ? `\nLý do: ${saved.reason}` : ''}`}
                     className={p.key in cells ? 'outline outline-2 outline-amber-400' : ''} onChange={() => toggle(p)} />
              {mine !== null && <span className={`text-xs font-bold ${mine ? 'text-emerald-700' : 'text-rose-700'}`}>{mine ? '+' : '−'}</span>}
            </span>
          )
        }}
        scope={(r) => {
          if (r.own) return <span className="text-xs text-slate-500">Chỉ của mình</span>
          const resource = data.resources.find((x) => x.key === r.scope)
          if (!resource) return <span className="text-xs text-slate-500">Cơ sở được giao</span>
          if (!usesResource(data, resource.key, effective)) return <span className="text-xs text-slate-400">—</span>
          const key = `${resource.key}:`, s = scopeOf(key)
          return <ScopePicker data={data} role={account.profile} resource={resource.key} branchIds={branchIds} inherited={s.inherited} value={s.value} disabled={!editable} changed={key in scopes}
                              label={`Phạm vi ${resource.label}`} onChange={(v) => setScope(key, v)} />
        }} />
      <p className="text-xs text-slate-500">Dấu tích là quyền hiệu lực cuối cùng. <b className="text-emerald-700">+</b> cấp riêng cho người này, <b className="text-rose-700">−</b> thu hồi riêng; bấm lại để trở về theo vai trò. Đổi vai trò thì quyền theo vai trò được tính lại sau khi lưu.</p>

      <Card className="overflow-x-auto">
        <h3 className="border-b border-slate-200 px-4 py-2 text-sm font-semibold text-slate-900">Phạm vi riêng cho từng thao tác</h3>
        <table className="w-full text-sm">
          <tbody className="divide-y divide-slate-100">
            {account.scopes.filter((s) => s.action && usesResource(data, s.resource, effective, s.action)).map((s) => {
              const key = `${s.resource}:${s.action}`
              return (
                <tr key={key}><Td>{s.label}</Td>
                  <Td className="w-72"><ScopePicker data={data} role={account.profile} resource={s.resource} branchIds={branchIds} inherited={s.inherited} value={scopeOf(key).value}
                                                    disabled={!editable} changed={key in scopes} label={s.label} onChange={(v) => setScope(key, v)} /></Td></tr>
              )
            })}
          </tbody>
        </table>
      </Card>
    </div>
  )
}
