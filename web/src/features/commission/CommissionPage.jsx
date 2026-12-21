import { Fragment, useState } from 'react'

import { api } from '../../lib/api.js'
import { can, DEPARTMENTS } from '../../lib/labels.js'
import { fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { COMMISSION_ROLES, rateText } from '../settings/CommissionSection.jsx'

// Xem hoa hồng của mọi người: quyền "reports.accounting"; chốt tháng: "commissions.close"; sửa mức: "commissions.configure".
export const seesAllCommission = (me) => can(me, 'reports.accounting')

const shiftMonth = (month, n) => {
  const [y, m] = month.split('-').map(Number)
  const d = new Date(Date.UTC(y, m - 1 + n, 1))
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`
}
const monthLabel = (month) => `Tháng ${month.slice(5)}/${month.slice(0, 4)}`
// Cột của bảng tổng: số lượt và tiền hoa hồng theo từng vai trò (Excel: tư vấn, thực hiện, giới thiệu, phụ tá, CTV).
const ROLE_COLUMNS = [['seller', 'sold'], ['performer', 'services'], ['referrer', 'referred'], ['assistant', 'assisted'],
  ['collaborator', 'collaborated']]
const note = (l) => (l.refund_payment_id ? 'Điều chỉnh do hoàn tiền'
  : l.paid_vnd < 0 ? 'Khách được hoàn tiền' : l.earlier ? 'Thu tiền dịch vụ tháng trước' : '')
const SCOPES = { employee_service: 'riêng NV, theo DV', employee: 'riêng NV', service: 'theo DV', group: 'theo nhóm DV', default: 'mặc định' }

export default function CommissionPage({ me, branch, initialMonth }) {
  const [month, setMonth] = useState(() => (/^\d{4}-\d{2}$/.test(initialMonth || '') ? initialMonth : todayIn(branch.timezone).slice(0, 7)))
  const [open, setOpen] = useState(null) // employee id whose lines are shown
  const [data, error, reload] = useLoad(() => api('/commissions', { params: { branch_id: branch.id, month } }), [branch.id, month])
  const action = useAction()
  const all = seesAllCommission(me)

  const go = (n) => {
    const next = shiftMonth(month, n)
    setMonth(next)
    setOpen(null)
    window.history.replaceState(null, '', `#/commission?month=${next}`)
  }
  const close = () => action.run(async () => {
    if (!window.confirm(`Chốt hoa hồng ${monthLabel(month).toLowerCase()}? Sau khi chốt, số liệu tháng này không đổi nữa (chỉ chủ spa mở lại được).`)) return
    await api('/commissions/close', { method: 'POST', body: { branch_id: branch.id, month } })
    reload()
  })
  const reopen = () => action.run(async () => {
    if (!window.confirm('Mở lại tháng này? Hoa hồng sẽ được tính lại theo mức hiện tại.')) return
    await api('/commissions/reopen', { method: 'POST', body: { branch_id: branch.id, month } })
    reload()
  })
  const download = () => {
    const rows = [['Ngày làm DV', 'Mã NV', 'Nhân viên', 'Vai trò', 'Phần chia (%)', 'Khách', 'Dịch vụ', 'Giá niêm yết',
      'Doanh thu DV', 'Chi phí DV', 'Khách trả trong tháng', 'Tính trên', 'Mức', 'Hoa hồng', 'Ghi chú']]
    for (const l of data.lines) {
      rows.push([fmtDateTime(l.start_at, branch.timezone), l.employee_code, l.employee_name, COMMISSION_ROLES[l.role],
        l.share_pct, l.customer_name, l.service_name, l.price_vnd, l.revenue_vnd ?? '', l.cost_vnd ?? '', l.paid_vnd ?? '',
        l.base_vnd, l.kind ? rateText(l) : 'chưa đặt', l.commission_vnd, note(l)])
    }
    const csv = rows.map((r) => r.map((v) => `"${String(v ?? '').replaceAll('"', '""')}"`).join(',')).join('\r\n')
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([`﻿${csv}`], { type: 'text/csv;charset=utf-8' }))
    link.download = `hoa-hong-${branch.name}-${month}.csv`
    link.click()
    URL.revokeObjectURL(link.href)
  }

  const missing = (data?.employees || []).reduce((n, e) => n + e.missing_rate, 0)
  const closed = data?.status === 'closed'
  const canClose = data && !closed && data.month_over && data.unresolved_bookings === 0

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-6">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-lg font-semibold text-slate-900">Hoa hồng</h1>
          <div className="flex items-center rounded-lg border border-slate-300 bg-white">
            <button type="button" className="px-2.5 py-1 text-slate-600 hover:bg-slate-100" onClick={() => go(-1)} aria-label="Tháng trước">‹</button>
            <span className="min-w-32 px-2 text-center text-sm font-medium text-slate-900">{monthLabel(month)}</span>
            <button type="button" className="px-2.5 py-1 text-slate-600 hover:bg-slate-100" onClick={() => go(1)} aria-label="Tháng sau">›</button>
          </div>
          {data && (closed
            ? <Badge className="bg-emerald-100 text-emerald-800">Đã chốt{data.closed_by ? ` · ${data.closed_by}` : ''} · {fmtDateTime(data.closed_at, branch.timezone)}</Badge>
            : <Badge className="bg-amber-100 text-amber-800">Chưa chốt · tính theo mức hiện tại</Badge>)}
          <div className="ml-auto flex gap-2">
            {can(me, 'commissions.configure') && <a href="#/settings/commission" className="self-center text-sm text-indigo-600 hover:underline">Sửa mức hoa hồng</a>}
            {data?.lines.length > 0 && can(me, 'reports.export') && <Button onClick={download}>Tải CSV</Button>}
            {all && can(me, 'commissions.close') && !closed && (
              <Button variant="primary" disabled={!canClose || action.busy} onClick={close}
                      title={!data?.month_over ? 'Tháng chưa kết thúc' : data?.unresolved_bookings ? 'Còn lịch chưa xử lý' : undefined}>
                Chốt tháng
              </Button>
            )}
            {closed && me.role === 'owner' && <Button disabled={action.busy} onClick={reopen}>Mở lại</Button>}
          </div>
        </div>
        <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
        {data && all && !closed && data.unresolved_bookings > 0 && (
          <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
            Còn {data.unresolved_bookings} lịch trong tháng chưa xử lý (giữ chỗ, đã xác nhận hoặc khách đang làm). Hãy đánh dấu
            hoàn thành / không đến / hủy trên trang Lịch hẹn{data.month_over ? ' trước khi chốt tháng' : ''}.
          </p>
        )}
        {data && all && missing > 0 && (
          <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">
            {missing} dòng chưa có mức hoa hồng nào áp dụng nên đang tính 0đ.{' '}
            {me.role === 'owner' && <a className="underline" href="#/settings/commission">Đặt mức</a>}
          </p>
        )}

        {data && (
          <div className="grid grid-cols-3 gap-3">
            <Stat label={all ? 'Tổng hoa hồng' : 'Hoa hồng của bạn'} value={vnd(data.total_vnd)} strong />
            <Stat label="Dịch vụ đã làm" value={data.employees.reduce((n, e) => n + e.services, 0)} />
            <Stat label="Lượt tư vấn / giới thiệu / CTV" value={data.employees.reduce((n, e) => n + (e.sold || 0) + (e.referred || 0) + (e.collaborated || 0), 0)} />
          </div>
        )}

        <Card className="overflow-hidden">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <Th>Nhân viên</Th>
                {ROLE_COLUMNS.map(([role]) => <Th key={role} className="text-right">{COMMISSION_ROLES[role]}</Th>)}
                <Th className="text-right">DV tháng trước / hoàn tiền</Th><Th className="text-right">Tổng</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {!data && !error && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
              {data && data.employees.length === 0 && (
                <tr><Td className="text-slate-500">Chưa có lịch nào hoàn thành{data.basis === 'paid' ? ' hay khoản thu nào cho dịch vụ' : ''} trong {monthLabel(month).toLowerCase()}.</Td></tr>
              )}
              {data?.employees.map((e) => {
                const expanded = open === e.employee_id || !all
                return (
                  <Fragment key={e.employee_id}>
                    <tr className="cursor-pointer hover:bg-slate-50" onClick={() => setOpen(expanded && all ? null : e.employee_id)}
                        aria-expanded={expanded}>
                      <Td>
                        <span className="mr-1 inline-block w-3 text-slate-400">{expanded ? '▾' : '▸'}</span>
                        <span className="font-medium text-slate-900">{e.full_name}</span>
                        {e.code && <span className="ml-1 text-xs text-slate-500">{e.code}</span>}
                        {e.department && <span className="ml-2 text-xs text-slate-500">{DEPARTMENTS[e.department] || e.department}</span>}
                        {e.missing_rate > 0 && <Badge className="ml-2 bg-rose-100 text-rose-700">{e.missing_rate} chưa có mức</Badge>}
                      </Td>
                      {ROLE_COLUMNS.map(([role, count]) => (
                        <Td key={role} className="text-right">
                          {e[count] || e[`${role}_vnd`] ? <>{vnd(e[`${role}_vnd`])}{e[count] > 0 && <span className="block text-xs text-slate-400">{e[count]} lượt</span>}</> : '–'}
                        </Td>
                      ))}
                      <Td className="text-right">{e.adjustments_vnd ? vnd(e.adjustments_vnd) : '–'}</Td>
                      <Td className="text-right font-semibold text-slate-900">{vnd(e.total_vnd)}</Td>
                    </tr>
                    {expanded && (
                      <tr>
                        <td colSpan={ROLE_COLUMNS.length + 3} className="bg-slate-50 px-3 py-2">
                          <Lines lines={data.lines.filter((l) => l.employee_id === e.employee_id)} tz={branch.timezone} />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </Card>
        <p className="text-xs text-slate-500">
          {data?.basis === 'charged'
            ? 'Chỉ tính lịch đã hoàn thành, theo ngày làm dịch vụ và số tiền khách thực trả trừ phần đã hoàn; tiền hoàn của dịch vụ tháng trước được trừ ở tháng hoàn (dòng điều chỉnh).'
            : 'Khách thanh toán bao nhiêu trích bấy nhiêu: mỗi dịch vụ đã hoàn thành được tính hoa hồng theo phần tiền khách trả trong tháng (tiền trả cho lịch hẹn / kế hoạch đi vào dịch vụ đó, tiền chưa gắn dịch vụ trả cho dịch vụ cũ nhất còn nợ). Tiền cọc của dịch vụ chưa làm chờ tới khi làm; tiền hoàn làm giảm ở tháng hoàn.'}
          {' '}Mức tính trên doanh thu hoặc doanh thu − chi phí (vật tư, labo) tùy chính sách. Nhiều người cùng vai trò được chia theo phần đã ghi ở lịch hẹn.
          {all && ' Chốt tháng sau khi đã đối soát: tháng đã chốt không đổi khi sửa mức hoặc sửa số tiền.'}
        </p>
      </div>
    </div>
  )
}

function Stat({ label, value, strong }) {
  return (
    <Card className="px-4 py-3">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={`mt-1 text-xl ${strong ? 'font-semibold text-indigo-700' : 'font-medium text-slate-900'}`}>{value}</div>
    </Card>
  )
}

function Lines({ lines, tz }) {
  return (
    <table className="w-full text-xs">
      <thead>
        <tr className="text-left text-slate-500">
          <th className="py-1 font-medium">Ngày</th><th className="py-1 font-medium">Khách</th><th className="py-1 font-medium">Dịch vụ</th>
          <th className="py-1 font-medium">Vai trò</th><th className="py-1 pl-3 text-right font-medium">Phần</th>
          <th className="py-1 pl-3 text-right font-medium">Doanh thu DV</th><th className="py-1 pl-3 text-right font-medium">Chi phí DV</th>
          <th className="py-1 pl-3 text-right font-medium">Thu trong tháng</th><th className="py-1 pl-3 text-right font-medium">Tính trên</th>
          <th className="py-1 pl-3 text-right font-medium">Mức</th><th className="py-1 pl-3 text-right font-medium">Hoa hồng</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((l) => (
          <tr key={`${l.booking_id}:${l.role}:${l.refund_payment_id || ''}`}
              className={`border-t border-slate-200/70 ${l.refund_payment_id || l.paid_vnd < 0 ? 'text-rose-700' : l.earlier ? 'text-amber-800' : ''}`}>
            <td className="py-1.5 text-slate-600">{fmtDateTime(l.start_at, tz)}</td>
            <td className="py-1.5">{l.customer_name}</td>
            <td className="py-1.5">{l.service_name}</td>
            <td className="py-1.5">{COMMISSION_ROLES[l.role]}{note(l) && <span className="block text-[11px] opacity-80">{note(l)}</span>}</td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right">{l.share_pct != null && l.share_pct !== 100 ? `${String(l.share_pct).replace('.', ',')}%` : ''}</td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right">
              {l.revenue_vnd != null ? vnd(l.revenue_vnd) : vnd(l.price_vnd)}
              {l.revenue_vnd != null && l.revenue_vnd !== l.price_vnd && <span className="ml-1 text-slate-400 line-through">{vnd(l.price_vnd)}</span>}
            </td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right">{l.cost_vnd ? vnd(l.cost_vnd) : '–'}</td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right">{l.paid_vnd != null ? vnd(l.paid_vnd) : '–'}</td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right">{vnd(l.base_vnd)}</td>
            <td className="py-1.5 pl-3 text-right">
              {l.kind ? <>{rateText(l)} <span className="text-slate-400">({SCOPES[l.rule_scope]})</span></>
                : <span className="text-rose-600">chưa đặt</span>}
            </td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right font-medium">{vnd(l.commission_vnd)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
