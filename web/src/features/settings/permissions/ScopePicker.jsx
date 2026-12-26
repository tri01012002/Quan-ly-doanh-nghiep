import { scopeLabel } from './scopes.js'

/** Which data: only the scopes this role may have, and for "chọn cơ sở cụ thể" which branches. */
export default function ScopePicker({ data, role, resource, branchIds, value, inherited, disabled, changed, label, onChange }) {
  const kinds = data.role_kinds[role]?.[resource] || []
  const name = (k) => scopeLabel(data, k, { role, resource, branchIds })
  const options = value.scope && !kinds.includes(value.scope) ? [...kinds, value.scope] : kinds
  const pick = (scope) => onChange({ scope: scope || null, branch_ids: scope === 'selected' ? value.branch_ids : [] })
  return (
    <div className="min-w-44">
      <select className={`w-full rounded border bg-white px-1.5 py-1 text-xs disabled:text-slate-500 ${changed ? 'border-amber-400 ring-2 ring-amber-200' : 'border-slate-300'}`}
              value={value.scope || ''} disabled={disabled} aria-label={label} onChange={(e) => pick(e.target.value)}>
        {inherited && <option value="">Theo vai trò: {name(inherited)}</option>}
        {options.map((k) => <option key={k} value={k}>{name(k)}</option>)}
      </select>
      {value.scope === 'selected' && (
        <div className="mt-1 space-y-0.5 text-xs">
          {data.branches.filter((b) => b.is_active || value.branch_ids.includes(b.id)).map((b) => (
            <label key={b.id} className="flex items-center gap-1.5"><input type="checkbox" disabled={disabled} checked={value.branch_ids.includes(b.id)}
              onChange={(e) => onChange({ scope: 'selected', branch_ids: (e.target.checked ? [...value.branch_ids, b.id] : value.branch_ids.filter((x) => x !== b.id)).sort() })} />{b.name}</label>
          ))}
          {value.branch_ids.length === 0 && <p className="text-rose-700">Chọn ít nhất một cơ sở</p>}
        </div>
      )}
    </div>
  )
}
