import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, ROLES, SERVICE_CATEGORIES } from '../../lib/labels.js'
import { Button, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, useAction, useLoad } from './common.jsx'

/** Cấu hình → Phân việc theo hạng mục: who leads each service category. */
export default function CategoryLeadsSection({ me }) {
  const [data, error, reload] = useLoad(async () => {
    const [leads, accounts] = await Promise.all([api('/work/leads'), api('/staff-accounts')])
    return { leads: leads.categories, accounts: accounts.filter((a) => a.status === 'active') }
  }, [])
  const action = useAction()
  const [adding, setAdding] = useState({})
  const edit = can(me, 'category_leads.assign')

  const save = (category, userIds) => action.run(async () => {
    await api(`/work/leads/${category}`, { method: 'PUT', body: { user_ids: userIds } })
    setAdding((a) => ({ ...a, [category]: '' }))
    reload()
  })

  return (
    <>
      <SectionHeader
        title="Phân việc theo hạng mục"
        description="Mỗi hạng mục (massage, trị liệu, nha khoa…) có thể có một hay vài trưởng hạng mục. Khi khách tự đặt trên app hoặc qua chat và chọn “Ai cũng được”, hệ thống tạm xếp người rảnh, ít lịch nhất rồi báo trưởng hạng mục để giữ hoặc đổi người, ở mục Phân việc. Hạng mục chưa có trưởng thì quản lý và lễ tân nhận thay. Người làm được báo khi có lịch mới, đổi giờ, đổi người hay hủy, và bấm “Đã nhận việc” khi đã xem."
      />
      <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
      {data && (
        <Card className="divide-y divide-slate-100">
          {Object.entries(SERVICE_CATEGORIES).map(([category, label]) => {
            const leads = data.leads[category] || []
            const ids = leads.map((l) => l.user_id)
            const options = data.accounts.filter((a) => !ids.includes(a.user_id))
            return (
              <div key={category} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <div className="w-40 font-medium text-slate-900">{label}</div>
                <div className="flex min-w-[200px] flex-1 flex-wrap gap-1.5">
                  {leads.length === 0 && <span className="text-sm text-slate-400">Chưa có: quản lý và lễ tân nhận thay</span>}
                  {leads.map((l) => (
                    <span key={l.user_id} className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-1 text-sm text-indigo-900">
                      {l.full_name}
                      {edit && (
                        <button type="button" className="text-indigo-400 hover:text-rose-600" aria-label={`Bỏ ${l.full_name} khỏi ${label}`}
                                disabled={action.busy} onClick={() => save(category, ids.filter((id) => id !== l.user_id))}>✕</button>
                      )}
                    </span>
                  ))}
                </div>
                {edit && (
                  <div className="flex gap-2">
                    <select className={`${inputClass} !w-56 !py-1.5`} value={adding[category] || ''} aria-label={`Thêm trưởng hạng mục ${label}`}
                            onChange={(e) => setAdding((a) => ({ ...a, [category]: e.target.value }))}>
                      <option value="">Chọn người…</option>
                      {options.map((a) => (
                        <option key={a.user_id} value={a.user_id}>{a.employee_name || a.full_name} · {ROLES[a.role] || a.role}</option>
                      ))}
                    </select>
                    <Button variant="primary" disabled={!adding[category] || action.busy}
                            onClick={() => save(category, [...ids, adding[category]])}>Thêm</Button>
                  </div>
                )}
              </div>
            )
          })}
        </Card>
      )}
      {!edit && <p className="mt-3 text-xs text-slate-500">Chỉ chủ spa đổi được trưởng hạng mục.</p>}
    </>
  )
}
