import { Card } from '../common.jsx'

const matches = (text, q) => text.toLowerCase().includes(q.trim().toLowerCase())

/** One row per function, one column per action. ``cell(permission)`` draws a box, ``scope(row)`` the last column,
 *  ``state(permission)`` says { on, changed } for the filters. "-": the action does not exist for this function. */
export default function PermissionTable({ data, search, granted, state, cell, scope }) {
  const byKey = Object.fromEntries(data.permissions.map((p) => [p.key, p]))
  const shown = (key) => {
    const { on, changed } = state(byKey[key])
    return !granted || (granted === 'on' ? on : granted === 'off' ? !on : changed)
  }
  const rows = data.rows.filter((r) => (!search.trim() || matches(r.label, search) || matches(r.group, search)
    || Object.values(r.cells).some((k) => matches(byKey[k].label, search))) && Object.values(r.cells).some(shown))
  const groups = [...new Set(rows.map((r) => r.group))]
  return (
    <Card className="max-h-[70vh] overflow-auto">
      <table className="w-full border-separate border-spacing-0 text-sm">
        <thead>
          <tr>
            <th className="sticky left-0 top-0 z-20 min-w-56 border-b border-slate-200 bg-slate-50 px-3 py-2 text-left text-xs font-medium text-slate-600">Tên chức năng</th>
            {data.actions.map((a) => <th key={a.key} className="sticky top-0 z-10 border-b border-slate-200 bg-slate-50 px-2 py-2 text-center text-xs font-medium text-slate-600">{a.label}</th>)}
            <th className="sticky top-0 z-10 border-b border-slate-200 bg-slate-50 px-3 py-2 text-left text-xs font-medium text-slate-600 lg:right-0 lg:z-20 lg:border-l">Phạm vi dữ liệu</th>
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && <tr><td colSpan={data.actions.length + 2} className="px-3 py-3 text-slate-500">Không có chức năng nào khớp bộ lọc.</td></tr>}
          {groups.map((group) => [
            <tr key={group}><td className="sticky left-0 bg-indigo-600 px-3 py-1 text-xs font-semibold text-white">{group}</td><td colSpan={data.actions.length + 1} className="bg-indigo-600" /></tr>,
            ...rows.filter((r) => r.group === group).map((r) => (
              <tr key={r.id} className="group">
                <td className="sticky left-0 z-10 border-b border-slate-100 bg-white px-3 py-2 text-slate-800 group-hover:bg-slate-50">
                  {r.label}{r.note && <div className="text-xs text-slate-500">{r.note}</div>}
                </td>
                {data.actions.map((a) => {
                  const p = byKey[r.cells[a.key]]
                  return (
                    <td key={a.key} className={`border-b border-slate-100 px-2 py-2 text-center group-hover:bg-slate-50 ${p && !shown(p.key) ? 'opacity-25' : ''}`}>
                      {p ? cell(p) : <span className="text-slate-300">-</span>}
                    </td>
                  )
                })}
                <td className="border-b border-slate-100 bg-white px-3 py-2 group-hover:bg-slate-50 lg:sticky lg:right-0 lg:border-l">{scope(r)}</td>
              </tr>
            )),
          ])}
        </tbody>
      </table>
    </Card>
  )
}
