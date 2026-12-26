import { Card, Td, Th } from '../common.jsx'
import ScopePicker from './ScopePicker.jsx'

export default function ScopesTab({ data, role, scopes, search, onScope }) {
  const info = data.role_info.find((r) => r.key === role)
  if (!info || info.locked) return <p className="text-sm text-slate-500">Không có vai trò nào khớp bộ lọc.</p>
  const names = Object.fromEntries(data.scope_kinds.map((k) => [k.key, k.label]))
  const rows = data.resources.filter((r) => !search.trim() || r.label.toLowerCase().includes(search.trim().toLowerCase()))
    .flatMap((r) => [['', 'Xem'], ...Object.entries(r.actions)].map(([action, label]) => ({ r, key: `${r.key}:${action}`, label, first: !action })))
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">Vai trò <b className="text-slate-900">{info.name}</b> được làm việc trên dữ liệu nào. Phạm vi luôn nằm trong các cơ sở đã giao cho tài khoản; tài khoản chưa giao cơ sở không xem được gì.</p>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50"><tr><Th>Dữ liệu</Th><Th>Áp dụng cho</Th><Th>Phạm vi</Th><Th>Mặc định</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map(({ r, key, label, first }) => {
              const saved = data.scopes[role][key], draft = scopes[`${role}|${key}`]
              return (
                <tr key={key}>
                  <Td className="font-medium text-slate-900">{first ? r.label : ''}</Td><Td className="text-slate-600">{label}</Td>
                  <Td><ScopePicker data={data} kinds={r.kinds} value={draft || saved} disabled={!data.can_edit} changed={Boolean(draft)}
                                   label={`Phạm vi ${r.label} · ${label}`} onChange={(v) => onScope(key, v)} /></Td>
                  <Td className={saved.scope === saved.default ? 'text-slate-400' : 'text-amber-700'}>{names[saved.default]}</Td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </Card>
      <details className="text-xs text-slate-500"><summary className="cursor-pointer">Danh sách {data.scope_kinds.length} phạm vi</summary>
        <ul className="mt-1 grid gap-1 sm:grid-cols-2">{data.scope_kinds.map((k) => <li key={k.key}><span className="font-mono">{k.code}</span>: {k.label}</li>)}</ul></details>
    </div>
  )
}
