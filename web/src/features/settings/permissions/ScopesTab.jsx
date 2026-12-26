import { Card, Td, Th } from '../common.jsx'
import ScopePicker from './ScopePicker.jsx'
import { scopeLabel, usesResource } from './scopes.js'

export default function ScopesTab({ data, role, cells, scopes, search, onScope }) {
  const info = data.role_info.find((r) => r.key === role)
  if (!info || info.locked) return <p className="text-sm text-slate-500">Không có vai trò nào khớp bộ lọc.</p>
  const has = (p) => cells[`${role}|${p.key}`] ?? p.roles[role]
  const needle = search.trim().toLowerCase()
  const rows = data.resources
    .filter((r) => usesResource(data, r.key, has) && (!needle || r.label.toLowerCase().includes(needle)))
    .flatMap((r) => [['', 'Xem'], ...Object.entries(r.actions).filter(([a]) => usesResource(data, r.key, has, a))].map(([action, label]) => ({ r, key: `${r.key}:${action}`, label, first: !action })))
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">Vai trò <b className="text-slate-900">{info.name}</b> được xem dữ liệu của ai.{' '}
        {info.wide ? 'Chủ và kế toán được chọn toàn hệ thống, doanh nghiệp, thương hiệu hoặc cơ sở.'
          : 'Chỉ chủ và kế toán mới có các phạm vi toàn hệ thống, doanh nghiệp, thương hiệu. Vai trò này chỉ có các lựa chọn dưới đây.'}</p>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50"><tr><Th>Dữ liệu</Th><Th>Áp dụng cho</Th><Th>Được xem</Th><Th>Mặc định</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map(({ r, key, label, first }) => {
              const saved = data.scopes[role][key], draft = scopes[`${role}|${key}`]
              return (
                <tr key={key}>
                  <Td className="font-medium text-slate-900">{first ? r.label : ''}</Td><Td className="text-slate-600">{label}</Td>
                  <Td><ScopePicker data={data} role={role} resource={r.key} value={draft || saved} disabled={!data.can_edit} changed={Boolean(draft)}
                                   label={`Phạm vi ${r.label} · ${label}`} onChange={(v) => onScope(key, v)} /></Td>
                  <Td className={saved.scope === saved.default ? 'text-slate-400' : 'text-amber-700'}>{scopeLabel(data, saved.default, { role, resource: r.key })}</Td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </Card>
      <p className="text-xs text-slate-500">Loại dữ liệu mà vai trò chưa có quyền thì không hiện ở đây.</p>
    </div>
  )
}
