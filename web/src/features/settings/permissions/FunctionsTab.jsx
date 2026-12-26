import PermissionTable from './PermissionTable.jsx'
import ScopePicker from './ScopePicker.jsx'
import { usesResource } from './scopes.js'

export default function FunctionsTab({ data, role, cells, scopes, search, granted, onCell, onScope }) {
  const info = data.role_info.find((r) => r.key === role)
  if (!info || info.locked) return <p className="text-sm text-slate-500">Không có vai trò nào khớp bộ lọc.</p>
  const value = (p) => cells[`${role}|${p.key}`] ?? p.roles[role]
  const editable = data.can_edit
  return (
    <div className="space-y-2">
      <p className="text-sm text-slate-600"><b className="text-slate-900">{info.name}</b>{info.description && ` · ${info.description}`} · {info.accounts} tài khoản</p>
      <PermissionTable data={data} search={search} granted={granted}
        state={(p) => ({ on: value(p), changed: `${role}|${p.key}` in cells || p.roles[role] !== p.defaults[role] })}
        cell={(p) => {
          const locked = p.locked.includes(role), changed = `${role}|${p.key}` in cells
          return (
            <span className="inline-flex items-center">
              <input type="checkbox" checked={value(p)} disabled={!editable || locked} aria-label={p.label}
                     title={locked ? `${p.label}: không cấp được cho vai trò này` : p.label}
                     className={changed ? 'outline outline-2 outline-amber-400' : ''} onChange={() => onCell(p, !value(p))} />
              {p.roles[role] !== p.defaults[role] && !changed && <span className="ml-0.5 text-[10px] text-amber-700" title="Khác mặc định">●</span>}
            </span>
          )
        }}
        scope={(r) => {
          if (r.own) return <span className="text-xs text-slate-500">Chỉ của mình</span>
          const resource = data.resources.find((x) => x.key === r.scope)
          if (!resource) return <span className="text-xs text-slate-500">Cơ sở được giao</span>
          if (!usesResource(data, resource.key, value)) return <span className="text-xs text-slate-400">—</span>
          const key = `${resource.key}:`
          return <ScopePicker data={data} role={role} resource={resource.key} value={scopes[`${role}|${key}`] || data.scopes[role][key]} disabled={!editable}
                              changed={`${role}|${key}` in scopes} label={`Phạm vi ${resource.label}`} onChange={(v) => onScope(key, v)} />
        }} />
      <p className="text-xs text-slate-500">“-”: chức năng không có thao tác này. ● khác mặc định. Viền vàng: chưa lưu. Ô mờ không bấm được: không cấp cho vai trò này. Các dòng cùng loại dữ liệu dùng chung một phạm vi; phạm vi riêng cho thao tác sửa, duyệt ở tab Phạm vi dữ liệu.</p>
    </div>
  )
}
