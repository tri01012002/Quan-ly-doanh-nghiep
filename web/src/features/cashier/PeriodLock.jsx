import { useState } from 'react'

import { api } from '../../lib/api.js'
import { addDays, fmtDateTime, todayIn } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { dmy } from './common.jsx'

export const PERIOD_ROLES = ['owner', 'manager', 'accountant', 'chief_accountant'] // xem; khóa / mở: quyền books.lock

/** Kỳ kế toán gần nhất đã kết thúc: hết tháng trước, hết quý trước, hết năm trước (ngày cuối kỳ, không quá hôm qua). */
const periodChoices = (yesterday) => {
  const [y, m] = yesterday.split('-').map(Number)
  const end = (year, month) => new Date(Date.UTC(year, month, 0)).toISOString().slice(0, 10) // last day of month (1-12)
  const out = [[`Hết tháng ${String(m - 1 || 12).padStart(2, '0')}/${m === 1 ? y - 1 : y}`, end(m === 1 ? y - 1 : y, m - 1 || 12)]]
  const q = Math.floor((m - 1) / 3) // current quarter index; the previous one ended at month q*3
  out.push([`Hết quý ${q || 4}/${q ? y : y - 1}`, q ? end(y, q * 3) : end(y - 1, 12)])
  out.push([`Hết năm ${y - 1}`, end(y - 1, 12)])
  return out
}

/** Khóa sổ (TC-002-31, TC-KT-036): nothing dated on or before the closing day can be changed, by anyone. */
export function PeriodLock({ me }) {
  const [data, loadError, reload] = useLoad(() => api('/finance/period-lock'), [])
  const yesterday = addDays(todayIn('Asia/Ho_Chi_Minh'), -1)
  const [day, setDay] = useState('')
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  if (!data) return <div className="p-6 text-sm text-slate-500">{loadError || 'Đang tải…'}</div>

  const current = data.locked_through
  const target = day || yesterday
  const reopening = current && target < current
  const save = (value) => run(async () => {
    await api('/finance/period-lock', { method: 'PUT', body: { locked_through: value, reason: reason.trim() || null } })
    setReason('')
    setDay('')
    reload()
  })

  return (
    <div className="space-y-4 p-6">
      <Card className="space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-base font-semibold text-slate-900">Khóa sổ</h2>
          {current ? <Badge className="bg-slate-800 text-white">Đã khóa đến hết {dmy(current)}</Badge>
            : <Badge className="bg-amber-100 text-amber-800">Chưa khóa kỳ nào</Badge>}
        </div>
        <p className="text-sm text-slate-600">
          Ngày đã khóa: không ai (kể cả chủ spa, quản lý) được thêm, sửa, hủy phiếu thu, phiếu chi, phiếu nhập kho, sửa thành tiền
          lượt dịch vụ hay bỏ đánh dấu đã làm của những ngày đó. Sai sót sửa bằng chứng từ điều chỉnh ghi ngày hôm nay:
          đề nghị hoàn tiền được duyệt, hóa đơn điều chỉnh / thay thế, kiểm kho lệch. Khóa và mở lại do người có quyền “Khóa sổ”
          (mặc định kế toán, kế toán trưởng, chủ spa); mở lại phải ghi lý do; mọi lần khóa / mở được lưu ở bảng dưới.
        </p>
        {data.can_edit ? (
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Chọn kỳ">
              <div className="flex flex-wrap gap-1">
                {periodChoices(yesterday).map(([label, value]) => (
                  <button key={label} type="button" onClick={() => setDay(value)}
                          className={`rounded border px-2 py-1 text-xs ${target === value ? 'border-indigo-500 bg-indigo-50 text-indigo-700' : 'border-slate-300 text-slate-700 hover:bg-slate-50'}`}>
                    {label}
                  </button>
                ))}
              </div>
            </Field>
            <Field label="Khóa sổ đến hết ngày">
              <input type="date" className={inputClass} max={yesterday} value={target} onChange={(e) => setDay(e.target.value)} />
            </Field>
            <Field label={reopening ? 'Lý do mở lại (bắt buộc)' : 'Ghi chú'}>
              <input className={`${inputClass} w-80`} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500}
                placeholder={reopening ? 'Ví dụ: điều chỉnh theo biên bản ngày…' : 'Ví dụ: đã đối chiếu sổ quỹ tháng 11'} />
            </Field>
            <Button variant={reopening ? 'danger' : 'primary'} disabled={busy || target === current} onClick={() => save(target)}>
              {reopening ? 'Mở lại đến ngày này' : 'Khóa sổ'}
            </Button>
            {current && (
              <Button variant="ghost" disabled={busy || reason.trim().length < 5} onClick={() => save(null)}
                title="Cần ghi lý do">Mở khóa toàn bộ</Button>
            )}
          </div>
        ) : <p className="text-xs text-slate-500">Bạn chỉ xem. Khóa / mở khóa sổ cần quyền “Khóa sổ” (chủ spa cấp ở Cài đặt → Phân quyền).</p>}
        <ErrorBanner error={error} />
      </Card>
      <Card>
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200"><tr><Th>Lúc</Th><Th>Việc</Th><Th>Từ → đến</Th><Th>Người làm</Th><Th>Lý do</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data.events.length === 0 && <tr><Td colSpan={5} className="text-slate-500">Chưa có lần khóa sổ nào.</Td></tr>}
            {data.events.map((e) => (
              <tr key={e.id}>
                <Td>{fmtDateTime(e.at, 'Asia/Ho_Chi_Minh')}</Td>
                <Td>{e.action === 'lock' ? <Badge className="bg-slate-800 text-white">Khóa</Badge> : <Badge className="bg-rose-100 text-rose-800">Mở lại</Badge>}</Td>
                <Td>{e.before ? dmy(e.before) : 'chưa khóa'} → {e.after ? dmy(e.after) : 'không khóa'}</Td>
                <Td>{e.user}</Td>
                <Td className="text-slate-600">{e.reason}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}
