import { useState } from 'react'

import { api } from '../../lib/api.js'
import { todayIn, vnd } from '../../lib/time.js'
import { Badge, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, useLoad } from '../settings/common.jsx'
import { AiComment } from './common.jsx'

const SEVERITY = { high: ['Gấp', 'bg-rose-50 text-rose-700'], medium: ['Nên xem', 'bg-amber-50 text-amber-800'], low: ['Nhỏ', 'bg-slate-100 text-slate-600'] }

/** The month's books, checked by rules anyone can follow. Nothing is changed here: each line opens the screen to settle it. */
export default function BooksView({ branch, params }) {
  const now = todayIn(branch.timezone).slice(0, 7)
  const [month, setMonth] = useState(/^\d{4}-\d{2}$/.test(params.month || '') ? params.month : now)
  const [data, error] = useLoad(() => api('/ai/accounting/review', { params: { month } }), [month])
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <input type="month" className={`${inputClass} w-44`} max={now} value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} aria-label="Tháng" />
        {data && <p className="text-sm text-slate-600">{data.findings.length ? <><b className="font-medium text-slate-900">{data.findings.length} việc</b> cần xem{data.counts.high > 0 && <>, <b className="font-medium text-rose-700">{data.counts.high} gấp</b></>}</> : 'Không thấy điểm bất thường.'}</p>}
      </div>
      <ErrorBanner error={error} />
      <AiComment text={data?.comment} />
      {data?.findings.map((f) => (
        <Card key={f.key} className="p-4">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <Badge className={SEVERITY[f.severity][1]}>{SEVERITY[f.severity][0]}</Badge>
            <h2 className="font-medium text-slate-900">{f.title}</h2>
            {f.amount_vnd > 0 && <span className="ml-auto font-medium tabular-nums text-slate-900">{vnd(f.amount_vnd)}</span>}
          </div>
          <p className="mt-1 text-sm text-slate-600">{f.why}</p>
          {f.rows.length > 0 && (
            <dl className="mt-3 divide-y divide-slate-100 border-t border-slate-100 text-sm">
              {f.rows.map((r, i) => <div key={i} className="flex justify-between gap-4 py-1.5"><dt className="min-w-0 text-slate-700">{r.label}</dt><dd className="shrink-0 tabular-nums text-slate-900">{r.value}</dd></div>)}
            </dl>
          )}
          <div className="mt-2 flex items-center gap-3 text-sm">
            <a className="font-medium text-indigo-700 hover:underline" href={`#/${f.link}`}>Mở để xử lý</a>
            {f.count > f.rows.length && f.rows.length > 0 && <span className="text-slate-500">và {f.count - f.rows.length} dòng nữa</span>}
          </div>
        </Card>
      ))}
      {data && <p className="text-xs text-slate-500">Kiểm tra bằng quy tắc cố định trên số liệu trong phần mềm, không thay cho kế toán. Không tự sửa sổ.</p>}
    </div>
  )
}
