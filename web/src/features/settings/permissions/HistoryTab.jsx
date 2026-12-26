import { useEffect, useState } from 'react'

import { api, errorText } from '../../../lib/api.js'
import { fmtDateTime } from '../../../lib/time.js'
import { Badge, Button, ErrorBanner } from '../../../components/ui.jsx'
import { Card, Td, Th } from '../common.jsx'

const PAGE = 100
const STATUS = { applied: ['Thành công', 'bg-emerald-100 text-emerald-800'], refused: ['Bị từ chối', 'bg-rose-100 text-rose-800'] }
const selectClass = 'rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm'

/** Who changed which permission, for whom, from what to what, and why. Lines are never edited or deleted. */
export default function HistoryTab({ roles, accounts }) {
  const [rows, setRows] = useState(null)
  const [more, setMore] = useState(false)
  const [error, setError] = useState(null)
  const [role, setRole] = useState('')
  const [user, setUser] = useState('')
  const load = (before) => api('/permissions/history', { params: { role, user_id: user, before, limit: PAGE } }).then((page) => {
    setRows((old) => (before ? [...old, ...page] : page))
    setMore(page.length === PAGE)
    setError(null)
  }).catch((err) => setError(errorText(err)))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { setRows(null); load() }, [role, user])
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <select className={selectClass} value={role} onChange={(e) => setRole(e.target.value)} aria-label="Vai trò trong nhật ký">
          <option value="">Mọi vai trò</option>{roles.map((r) => <option key={r.key} value={r.key}>{r.name}</option>)}
        </select>
        <select className={selectClass} value={user} onChange={(e) => setUser(e.target.value)} aria-label="Tài khoản trong nhật ký">
          <option value="">Mọi tài khoản</option>{accounts.map((a) => <option key={a.user_id} value={a.user_id}>{a.full_name}</option>)}
        </select>
      </div>
      <ErrorBanner error={error} />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Ngày giờ</Th><Th>Người thay đổi</Th><Th>Tài khoản</Th><Th>Vai trò</Th><Th>Chức năng, phạm vi</Th><Th>Trước</Th><Th>Sau</Th><Th>Lý do</Th><Th>Trạng thái</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!rows && !error && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {rows?.length === 0 && <tr><Td colSpan={9} className="text-slate-500">Chưa có thay đổi nào.</Td></tr>}
            {(rows || []).map((r) => (
              <tr key={r.id}>
                <Td className="whitespace-nowrap text-slate-600">{fmtDateTime(r.at, 'Asia/Ho_Chi_Minh')}</Td>
                <Td>{r.actor_name || 'Hệ thống'}</Td><Td>{r.user_name || '—'}</Td><Td>{r.role_name || '—'}</Td>
                <Td className="text-slate-800">{r.label}</Td><Td className="text-slate-500">{r.before ?? '—'}</Td><Td className="font-medium">{r.after ?? '—'}</Td>
                <Td className="max-w-xs text-slate-600">{r.reason || '—'}</Td>
                <Td><Badge className={(STATUS[r.status] || STATUS.applied)[1]}>{(STATUS[r.status] || [r.status])[0]}</Badge></Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {more && <Button onClick={() => load(rows[rows.length - 1].id)}>Xem thêm</Button>}
    </div>
  )
}
