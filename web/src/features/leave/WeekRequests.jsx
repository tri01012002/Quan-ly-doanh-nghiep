import { useState } from 'react'

import { api } from '../../lib/api.js'
import { DEPARTMENTS } from '../../lib/labels.js'
import { addDays } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, LIVE, useAction, useLoad } from '../settings/common.jsx'

const NAMES = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']
const dm = (day) => `${day.slice(8, 10)}/${day.slice(5, 7)}`

/** The weekly schedules staff send from the Danama Staff app, for managers to approve. */
export default function WeekRequests({ branch, me, onDone }) {
  const [rows, loadError, reload] = useLoad(() => api('/week-requests', { params: { branch_id: branch.id } }), [branch.id], LIVE)
  const { busy, error, setError, run } = useAction()
  const [rejecting, setRejecting] = useState(null)
  const [note, setNote] = useState('')
  const decide = (r, action, body) => run(async () => {
    const out = await api(`/week-requests/${r.id}/${action}`, { method: 'POST', body })
    setRejecting(null)
    reload()
    onDone(action === 'approve'
      ? `Đã duyệt lịch tuần ${dm(r.week)} của ${r.employee_name}: thêm ${out.added} ca, hủy ${out.cancelled} ca.`
      : `Đã từ chối lịch tuần ${dm(r.week)} của ${r.employee_name}.`)
  })
  return (
    <section>
      <h2 className="font-medium text-slate-900">Lịch tuần chờ duyệt {rows?.length > 0 && <span className="text-amber-700">({rows.length})</span>}</h2>
      <p className="mb-3 mt-0.5 max-w-3xl text-sm text-slate-500">
        Nhân viên đăng ký ngày làm, ngày nghỉ trên ứng dụng Danama Staff. Duyệt thì ca ngày nghỉ bị hủy; ngày làm chưa có ca được xếp ca
        08:00–17:30, buổi sáng 08:00–12:00, buổi chiều 13:30–17:30. Ngày làm cả ngày đã có ca thì giữ nguyên. Mỗi tuần nghỉ 1 ngày; hai nửa buổi tính là 1 ngày.
      </p>
      <ErrorBanner error={loadError || (!rejecting && error)} onClose={error ? () => setError(null) : undefined} />
      {rows?.length === 0 && <Card className="p-4 text-sm text-slate-500">Không có lịch tuần nào đang chờ.</Card>}
      {rows?.length > 0 && (
        <Card className="divide-y divide-slate-100">
          {rows.map((r) => (
            <div key={r.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 text-sm">
              <div className="min-w-[10rem]">
                <div className="font-medium text-slate-900">{r.employee_name}</div>
                <div className="text-xs text-slate-500">{DEPARTMENTS[r.department] || r.department}</div>
              </div>
              <div>
                <div className="mb-1 text-xs text-slate-500">{dm(r.week)} – {dm(addDays(r.week, 6))}</div>
                <div className="flex gap-1">
                  {NAMES.map((n, i) => {
                    const day = addDays(r.week, i), off = r.off.includes(day), half = r.half[day]
                    return (
                      <span key={n} title={off ? 'Nghỉ' : half === 'am' ? 'Chỉ làm 08:00–12:00' : half === 'pm' ? 'Chỉ làm 13:30–17:30' : 'Làm cả ngày'}
                            className={`rounded px-1.5 py-0.5 text-xs ${off ? 'bg-rose-100 font-medium text-rose-700' : half ? 'bg-amber-100 font-medium text-amber-800' : 'bg-emerald-50 text-emerald-800'}`}>
                        {n}{off ? ' nghỉ' : half === 'am' ? ' sáng' : half === 'pm' ? ' chiều' : ''}
                      </span>
                    )
                  })}
                </div>
              </div>
              <div className="min-w-0 flex-1 text-slate-600">{r.note || <span className="text-slate-400">Không ghi chú</span>}
                <div className={`text-xs ${r.over ? 'font-medium text-rose-600' : 'text-slate-500'}`}>Nghỉ {String(r.off_units).replace('.', ',')} ngày{r.over ? `, quá mức 1 ngày/tuần` : ''}</div></div>
              {r.employee_id === me.employee_id && me.role !== 'owner' ? <span className="text-xs text-slate-500">Chờ chủ spa duyệt</span> : (
                <div className="flex gap-2">
                  <Button variant="success" disabled={busy} onClick={() => decide(r, 'approve', {})}>Duyệt</Button>
                  <Button variant="danger" disabled={busy} onClick={() => { setError(null); setNote(''); setRejecting(r) }}>Từ chối</Button>
                </div>
              )}
            </div>
          ))}
        </Card>
      )}
      {rejecting && (
        <Modal title={`Từ chối lịch tuần của ${rejecting.employee_name}`} onClose={() => setRejecting(null)}
               footer={<><Button onClick={() => setRejecting(null)}>Thôi</Button><Button variant="danger" disabled={busy} onClick={() => decide(rejecting, 'reject', { note: note || null })}>Từ chối</Button></>}>
          <ErrorBanner error={error} />
          <Field label="Lý do" hint="Nhân viên đọc được trên ứng dụng.">
            <input className={inputClass} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} />
          </Field>
        </Modal>
      )}
    </section>
  )
}
