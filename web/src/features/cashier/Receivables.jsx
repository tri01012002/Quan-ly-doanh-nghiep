import { useState } from 'react'

import { api, getToken } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, Td, Th, useLoad } from '../settings/common.jsx'
import { METHODS, Tile } from './common.jsx'

export const RECEIVABLE_ROLES = ['owner', 'manager', 'accountant']

const TYPES = { visit: 'Lượt hẹn', plan_work: 'Kế hoạch', payment: 'Thu tiền', refund: 'Hoàn tiền' }

/** Owed / collected / left over a period, by branch, by who did the work and by who took the money. */
export function Receivables({ me, branch, branches = [] }) {
  const today = todayIn(branch.timezone)
  const [start, setStart] = useState(`${today.slice(0, 8)}01`)
  const [end, setEnd] = useState(today)
  const [scope, setScope] = useState(me.branch_id ? branch.id : '')
  const [showLines, setShowLines] = useState(false)
  const [downloadError, setDownloadError] = useState(null)
  const params = { start, end, ...(scope ? { branch_id: scope } : {}) }
  const [data, error] = useLoad(() => (start && end ? api('/finance/receivables', { params }) : Promise.resolve(null)),
    [start, end, scope])
  const tz = branch.timezone

  const download = async () => {
    setDownloadError(null)
    const url = new URL('/api/v1/finance/receivables/export', window.location.origin)
    for (const [k, v] of Object.entries(params)) url.searchParams.set(k, v)
    const res = await fetch(url, { headers: { Authorization: `Bearer ${getToken()}` } })
    if (!res.ok) { setDownloadError('Vai trò của bạn chưa được cấp quyền tải báo cáo ra file'); return }
    const link = document.createElement('a')
    link.href = URL.createObjectURL(await res.blob())
    link.download = `phai-thu-${start}-${end}.csv`
    link.click()
    URL.revokeObjectURL(link.href)
  }

  const t = data?.totals
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-2 text-sm">
        <label>Từ ngày<input type="date" className={`${inputClass} mt-1`} value={start} max={end} onChange={(e) => setStart(e.target.value)} /></label>
        <label>Đến ngày<input type="date" className={`${inputClass} mt-1`} value={end} min={start} onChange={(e) => setEnd(e.target.value)} /></label>
        {!me.branch_id && branches.length > 1 && (
          <label>Cơ sở
            <select className={`${inputClass} mt-1`} value={scope} onChange={(e) => setScope(e.target.value)}>
              <option value="">Mọi cơ sở</option>
              {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
        )}
        {can(me, 'reports.export') && <Button className="ml-auto" onClick={download}>Tải CSV chi tiết</Button>}
      </div>
      <ErrorBanner error={error || downloadError} />
      {t && (
        <>
          <div className="grid gap-3 sm:grid-cols-4">
            <Tile label="Đầu kỳ còn phải thu" value={vnd(t.opening_vnd)} sub="Làm trước kỳ, chưa thu hết" />
            <Tile label="Phải thu phát sinh" value={vnd(t.work_vnd)} sub="Dịch vụ đã làm trong kỳ" />
            <Tile label="Đã thu" value={vnd(t.net_collected_vnd)} sub={`Thu ${vnd(t.collected_vnd)}, hoàn ${vnd(t.refunds_vnd)}`} />
            <Tile label="Cuối kỳ còn phải thu" value={vnd(t.closing_vnd)} tone={t.closing_vnd > 0 ? 'text-rose-700' : ''}
                  sub={t.closing_vnd < 0 ? 'Âm: khách trả trước nhiều hơn đã làm' : 'Đầu kỳ + phát sinh − đã thu'} />
          </div>

          <Card className="overflow-x-auto">
            <div className="px-4 py-2 text-sm font-medium text-slate-700">Theo cơ sở</div>
            <table className="w-full text-sm">
              <thead><tr><Th>Cơ sở</Th><Th className="text-right">Đầu kỳ</Th><Th className="text-right">Phát sinh</Th><Th className="text-right">Thu</Th><Th className="text-right">Hoàn</Th><Th className="text-right">Cuối kỳ</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {data.branches.map((b) => (
                  <tr key={b.branch_id}>
                    <Td className="font-medium">{b.branch_name}</Td>
                    <Td className="text-right tabular-nums">{vnd(b.opening_vnd)}</Td>
                    <Td className="text-right tabular-nums">{vnd(b.work_vnd)}</Td>
                    <Td className="text-right tabular-nums">{vnd(b.collected_vnd)}</Td>
                    <Td className="text-right tabular-nums text-rose-700">{b.refunds_vnd ? vnd(b.refunds_vnd) : '–'}</Td>
                    <Td className="text-right font-medium tabular-nums">{vnd(b.closing_vnd)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="px-4 py-2 text-xs text-slate-500">Dịch vụ tính ở cơ sở làm, tiền tính ở cơ sở thu. Khách làm ở cơ sở này, trả ở cơ sở kia thì một bên còn phải thu, bên kia âm; cộng lại đúng số khách còn nợ.</p>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="overflow-x-auto">
              <div className="px-4 py-2 text-sm font-medium text-slate-700">Theo người làm (phải thu)</div>
              <table className="w-full text-sm">
                <thead><tr><Th>Nhân viên</Th><Th className="text-right">Số dịch vụ</Th><Th className="text-right">Phải thu</Th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {data.by_employee.map((r) => (
                    <tr key={r.employee_id || 'none'}><Td>{r.employee_name}</Td><Td className="text-right tabular-nums">{r.lines}</Td><Td className="text-right tabular-nums">{vnd(r.work_vnd)}</Td></tr>
                  ))}
                  {data.by_employee.length === 0 && <tr><Td className="text-slate-500" colSpan={3}>Chưa có dịch vụ nào trong kỳ.</Td></tr>}
                </tbody>
              </table>
            </Card>
            <Card className="overflow-x-auto">
              <div className="px-4 py-2 text-sm font-medium text-slate-700">Theo người thu (đã thu)</div>
              <table className="w-full text-sm">
                <thead><tr><Th>Người thu</Th><Th className="text-right">Phiếu</Th><Th className="text-right">Thu</Th><Th className="text-right">Hoàn</Th><Th className="text-right">Còn</Th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {data.by_collector.map((r) => (
                    <tr key={r.user_id}><Td>{r.user_name}</Td><Td className="text-right tabular-nums">{r.receipts}</Td>
                      <Td className="text-right tabular-nums">{vnd(r.collected_vnd)}</Td>
                      <Td className="text-right tabular-nums text-rose-700">{r.refunds_vnd ? vnd(r.refunds_vnd) : '–'}</Td>
                      <Td className="text-right font-medium tabular-nums">{vnd(r.net_vnd)}</Td></tr>
                  ))}
                  {data.by_collector.length === 0 && <tr><Td className="text-slate-500" colSpan={5}>Chưa thu tiền nào trong kỳ.</Td></tr>}
                </tbody>
              </table>
              <div className="flex flex-wrap gap-x-4 gap-y-1 border-t border-slate-100 px-4 py-2 text-xs text-slate-600">
                {Object.entries(METHODS).map(([k, label]) => <span key={k}>{label} <b className="tabular-nums">{vnd(data.by_method[k])}</b></span>)}
              </div>
            </Card>
          </div>

          <Card className="overflow-x-auto">
            <div className="flex items-center px-4 py-2 text-sm">
              <span className="mr-auto font-medium text-slate-700">Chi tiết ({data.lines_total} dòng)</span>
              <Button variant="ghost" onClick={() => setShowLines((v) => !v)}>{showLines ? 'Ẩn' : 'Xem'}</Button>
            </div>
            {showLines && (
              <table className="w-full text-sm">
                <thead><tr><Th>Lúc</Th><Th>Cơ sở</Th><Th>Loại</Th><Th>Khách</Th><Th>Nội dung</Th><Th>Người</Th><Th className="text-right">Phải thu</Th><Th className="text-right">Đã thu</Th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {data.lines.map((l, i) => (
                    <tr key={i}>
                      <Td className="whitespace-nowrap">{fmtDateTime(l.at, tz)}</Td>
                      <Td>{l.branch_name}</Td>
                      <Td className="whitespace-nowrap">{TYPES[l.type]}{l.method && <div className="text-xs text-slate-500">{METHODS[l.method]}</div>}</Td>
                      <Td><a className="text-indigo-700 hover:underline" href={`#/cashier/${l.customer_id}`}>{l.customer_name}</a></Td>
                      <Td>{l.description}</Td>
                      <Td>{l.person || '–'}</Td>
                      <Td className="text-right tabular-nums">{l.work_vnd ? vnd(l.work_vnd) : ''}</Td>
                      <Td className={`text-right tabular-nums ${l.money_vnd < 0 ? 'text-rose-700' : ''}`}>{l.money_vnd ? vnd(l.money_vnd) : ''}</Td>
                    </tr>
                  ))}
                </tbody>
                <tfoot><tr className="font-medium"><Td colSpan={6}>Cộng</Td><Td className="text-right tabular-nums">{vnd(t.work_vnd)}</Td><Td className="text-right tabular-nums">{vnd(t.net_collected_vnd)}</Td></tr></tfoot>
              </table>
            )}
          </Card>
        </>
      )}
    </div>
  )
}
