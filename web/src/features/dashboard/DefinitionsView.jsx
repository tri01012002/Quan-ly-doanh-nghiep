import { can } from '../../lib/labels.js'
import { useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime } from '../../lib/time.js'
import { Button, ConfirmDialog, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'

const UNITS = { count: 'Số lượng', pct: 'Phần trăm', vnd: 'Tiền (đ)' }

/** What each figure means and the owner's approval of it: a changed formula has to be approved again (contract 2.9). */
export default function DefinitionsView({ me, tz }) {
  const [data, error, reload] = useLoad(() => api('/dashboard/definitions'), [])
  const [asking, setAsking] = useState(false)
  const [note, setNote] = useState('')
  const { busy, error: actionError, run } = useAction()
  const approve = () => run(async () => {
    await api('/dashboard/definitions/approve', { method: 'POST', body: { note: note.trim() || null } })
    setAsking(false)
    await reload()
  })
  return (
    <>
      <ErrorBanner error={error || (!asking && actionError)} />
      {data && (
        <>
          <Card className="flex flex-wrap items-center gap-3 p-4">
            <div className="flex-1 text-sm">
              <div className="font-medium text-slate-900">
                {data.approved ? 'Cách tính đang dùng đã được duyệt' : data.changed_since_approval ? 'Cách tính đã đổi sau lần duyệt gần nhất' : 'Cách tính chưa được duyệt'}
              </div>
              <div className="text-slate-600">
                {data.approved ? `Bản ${data.history[0].version}, ${data.history[0].approved_by} duyệt ${fmtDateTime(data.history[0].approved_at, tz)}.`
                  : 'Chủ spa đọc bảng dưới đây rồi duyệt. Khi công thức trong phần mềm đổi, trang này tự báo cần duyệt lại.'}
              </div>
            </div>
            {can(me, 'metrics.approve') && !data.approved && <Button variant="primary" onClick={() => setAsking(true)}>Duyệt cách tính</Button>}
          </Card>
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr><Th>Chỉ số</Th><Th>Cách tính</Th><Th>Lấy từ</Th><Th>Đơn vị</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data.metrics.map((m) => (
                  <tr key={m.key}><Td className="font-medium">{m.label}</Td><Td>{m.formula}</Td><Td className="text-slate-600">{m.source}</Td><Td className="whitespace-nowrap text-slate-600">{UNITS[m.unit]}</Td></tr>
                ))}
              </tbody>
            </table>
          </Card>
          {data.history.length > 0 && (
            <Card className="p-4 text-sm">
              <h2 className="mb-2 font-semibold text-slate-900">Các lần duyệt</h2>
              <ul className="space-y-1 text-slate-600">
                {data.history.map((h) => <li key={h.version}>Bản {h.version}: {h.approved_by}, {fmtDateTime(h.approved_at, tz)}{h.note && ` · ${h.note}`}{h.current && ' · đang dùng'}</li>)}
              </ul>
            </Card>
          )}
        </>
      )}
      {asking && (
        <ConfirmDialog title="Duyệt cách tính chỉ số" confirmLabel="Duyệt" busy={busy} onConfirm={approve} onCancel={() => setAsking(false)}>
          <p>Từ nay các chỉ số được hiểu đúng như bảng cách tính. Lần duyệt này được lưu lại với tên của bạn.</p>
          <label className="mt-3 block"><span className="mb-1 block font-medium">Ghi chú (không bắt buộc)</span>
            <input className={inputClass} value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} /></label>
          <ErrorBanner error={actionError} />
        </ConfirmDialog>
      )}
    </>
  )
}
