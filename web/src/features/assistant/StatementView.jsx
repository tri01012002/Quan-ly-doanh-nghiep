import { useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDay, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner } from '../../components/ui.jsx'
import { Card, useAction } from '../settings/common.jsx'

const STATE = {
  sure: ['Khớp', 'bg-emerald-50 text-emerald-700'], likely: ['Có vẻ khớp', 'bg-sky-50 text-sky-800'],
  choose: ['Nhiều phiếu trùng số tiền', 'bg-amber-50 text-amber-800'], unknown: ['Không thấy phiếu thu', 'bg-slate-100 text-slate-600'],
}
const day = (d) => d.split('-').reverse().slice(0, 2).join('/')

/** A bank statement against the transfers waiting to be confirmed. The file is read and thrown away; a person ticks and confirms. */
export default function StatementView() {
  const [data, setData] = useState(null)
  const [picked, setPicked] = useState({})
  const [done, setDone] = useState(null)
  const { busy, error, run } = useAction()
  const read = (file) => file && run(async () => {
    setDone(null)
    const found = await api('/ai/accounting/statement', { method: 'POST', body: file })
    setData(found)
    setPicked(Object.fromEntries(found.rows.map((r, i) => [i, r.state === 'sure' ? r.matches[0].payment_id : '']).filter(([, v]) => v)))
  })
  const ids = [...new Set(Object.values(picked).filter(Boolean))]
  const confirm = () => run(async () => {
    const out = await api('/ai/accounting/statement/confirm', { method: 'POST', body: { payment_ids: ids } })
    setDone(out.confirmed)
    setData(null)
  })
  const choose = (i, id) => setPicked((p) => ({ ...Object.fromEntries(Object.entries(p).filter(([, v]) => v !== id)), [i]: id }))
  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">Tải sao kê từ ngân hàng (Excel .xlsx hoặc CSV) để tìm các khoản chuyển khoản, thẻ chưa xác nhận. File không được lưu lại.</p>
      <label className={`flex cursor-pointer flex-col items-center gap-1 rounded-xl border-2 border-dashed border-slate-300 bg-white p-6 text-center text-sm hover:bg-slate-50 ${busy ? 'opacity-60' : ''}`}>
        <span className="font-medium text-indigo-700">{busy ? 'Đang đọc…' : 'Chọn file sao kê'}</span>
        <span className="text-slate-500">Cần có cột ngày, nội dung và số tiền ghi có</span>
        <input type="file" accept=".xlsx,.csv,.txt" className="sr-only" disabled={busy} onChange={(e) => { read(e.target.files[0]); e.target.value = '' }} />
      </label>
      <ErrorBanner error={error} />
      {done != null && <Card className="p-4 text-sm text-emerald-800">Đã xác nhận {done} khoản. Các phiếu thu này không còn trong danh sách chờ.</Card>}
      {data && (
        <>
          <p className="text-sm text-slate-700">Từ {fmtDay(data.start_day)} đến {fmtDay(data.end_day)}: {data.rows.length} khoản tiền vào, tổng {vnd(data.total_in_vnd)}. <b className="font-medium">{data.counts.sure} khớp</b>, {data.counts.likely} có vẻ khớp, {data.counts.choose} cần chọn, {data.counts.unknown} không thấy phiếu thu.</p>
          <Card className="divide-y divide-slate-100">
            {data.rows.map((r, i) => (
              <div key={i} className="space-y-2 px-4 py-3 text-sm">
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <span className="tabular-nums text-slate-500">{day(r.day)}</span><b className="font-medium tabular-nums text-slate-900">{vnd(r.amount_vnd)}</b>
                  <Badge className={STATE[r.state][1]}>{STATE[r.state][0]}</Badge><span className="min-w-0 basis-full break-words text-slate-600">{r.text}</span>
                </div>
                {r.matches.map((m) => (
                  <label key={m.payment_id} className="flex cursor-pointer items-center gap-2 rounded-lg bg-slate-50 px-3 py-2">
                    <input type="checkbox" checked={picked[i] === m.payment_id} onChange={(e) => (e.target.checked ? choose(i, m.payment_id) : setPicked((p) => ({ ...p, [i]: '' })))} />
                    <span className="min-w-0 flex-1">{m.customer_name} · {m.receipt_no}</span><span className="shrink-0 text-slate-500">thu {day(m.day)}</span>
                  </label>
                ))}
              </div>
            ))}
          </Card>
          {data.missing.length > 0 && (
            <Card className="p-4 text-sm">
              <h2 className="font-medium text-slate-900">Đã ghi thu nhưng không thấy trong sao kê ({data.missing.length})</h2>
              <ul className="mt-2 divide-y divide-slate-100">{data.missing.map((m) => <li key={m.payment_id} className="flex justify-between gap-4 py-1.5"><span>{m.customer_name} · {m.receipt_no} · {day(m.day)}</span><span className="tabular-nums">{vnd(m.amount_vnd)}</span></li>)}</ul>
            </Card>
          )}
          <div className="sticky bottom-0 flex items-center justify-end gap-3 border-t border-slate-200 bg-slate-50 py-3">
            <span className="text-sm text-slate-600">Đã chọn {ids.length} khoản</span>
            <Button variant="primary" disabled={busy || !ids.length} onClick={confirm}>Xác nhận tiền đã về</Button>
          </div>
        </>
      )}
    </div>
  )
}
