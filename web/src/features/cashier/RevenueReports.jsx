import { useState } from 'react'

import { api } from '../../lib/api.js'
import { DEPARTMENTS } from '../../lib/labels.js'
import { addDays, todayIn, vnd } from '../../lib/time.js'
import { ErrorBanner, Field, inputClass } from '../../components/ui.jsx'
import { Card, Td, Th, useLoad } from '../settings/common.jsx'
import { COMMISSION_ROLES } from '../settings/CommissionSection.jsx'
import { dmy, METHODS, Tile } from './common.jsx'
import { SalesBook } from './SalesBook.jsx'

// Báo cáo kế toán (Excel nghiệp vụ kế toán KT-027…KT-030): doanh thu theo ngày, theo tháng, theo nhân viên, theo CTV.
const KINDS = [['book', 'Bảng tổng hợp'], ['day', 'Theo ngày'], ['month', 'Theo tháng'], ['services', 'Theo dịch vụ'], ['employees', 'Theo nhân viên'],
  ['collaborators', 'Theo CTV']]
const period = (p) => (p.length === 7 ? `${p.slice(5)}/${p.slice(0, 4)}` : dmy(p))
const money = (v) => (v ? vnd(v) : '–')

export function RevenueReports({ me, branch }) {
  const today = todayIn(branch.timezone)
  const [kind, setKind] = useState('book')
  const [range, setRange] = useState({ start: addDays(today, -6), end: today })
  const params = { branch_id: branch.id, start_day: range.start, end_day: range.end }
  const path = kind === 'employees' ? '/reports/revenue/employees' : kind === 'services' ? '/reports/revenue/services'
    : kind === 'collaborators' ? '/reports/revenue/collaborators' : '/reports/revenue'
  const [data, error] = useLoad(() => (kind === 'book' ? Promise.resolve(null) : api(path, { params: kind === 'day' || kind === 'month' ? { ...params, group: kind } : params })),
    [path, kind, branch.id, range.start, range.end])
  const pickKind = (k) => {
    setKind(k)
    if (k === 'month' && range.start > today.slice(0, 8) + '01') setRange({ start: `${today.slice(0, 8)}01`, end: today })
  }

  return (
    <div className="space-y-4" data-testid="revenue-reports">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex rounded-lg border border-slate-300 bg-white p-0.5" role="group" aria-label="Loại báo cáo">
          {KINDS.map(([k, label]) => (
            <button key={k} type="button" aria-pressed={kind === k} onClick={() => pickKind(k)}
                    className={`rounded-md px-2.5 py-1 text-sm ${kind === k ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
              {label}
            </button>
          ))}
        </div>
        {kind !== 'book' && <>
        <Field label="Từ ngày">
          <input type="date" className={inputClass} value={range.start} max={range.end}
                 onChange={(e) => setRange((r) => ({ ...r, start: e.target.value }))} />
        </Field>
        <Field label="Đến ngày">
          <input type="date" className={inputClass} value={range.end} min={range.start}
                 onChange={(e) => setRange((r) => ({ ...r, end: e.target.value }))} />
        </Field>
        </>}
      </div>
      {kind === 'book' && <SalesBook me={me} branch={branch} />}
      <ErrorBanner error={error} />
      {data && (kind === 'day' || kind === 'month') && data.rows && <ByPeriod data={data} />}
      {data && kind === 'employees' && data.role_labels && <ByEmployee data={data} />}
      {data && kind === 'collaborators' && 'total_vnd' in data && !('customers' in data) && <ByCollaborator data={data} />}
      {data && kind === 'services' && 'customers' in data && <ByService data={data} />}
      {data && (kind === 'employees' || kind === 'collaborators') && (
        <p className="text-xs text-slate-500">Hoa hồng tương ứng, trạng thái chốt / duyệt / thanh toán: xem <a className="text-indigo-600 hover:underline"
          href={`#/commission?month=${range.end.slice(0, 7)}&tab=${kind === 'collaborators' ? 'ctv' : 'summary'}`}>Công & hoa hồng</a>.</p>
      )}
    </div>
  )
}

function ByPeriod({ data }) {
  const t = data.totals
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-4">
        <Tile label="Doanh thu dịch vụ" value={vnd(t.revenue_vnd)} sub={`${t.services} lượt · giảm giá ${vnd(t.discount_vnd)}`} />
        <Tile label="Thực thu" value={vnd(t.collected_vnd)} sub={`đã trừ hoàn ${vnd(t.refund_vnd)}`} tone="text-emerald-700" />
        <Tile label="Tiền mặt" value={vnd(t.cash_vnd)} sub={`chuyển khoản ${vnd(t.bank_transfer_vnd)}`} />
        <Tile label="Đặt cọc / tạm ứng" value={vnd(t.deposit_vnd + t.advance_vnd)} sub={`cọc ${vnd(t.deposit_vnd)} · ứng ${vnd(t.advance_vnd)}`} />
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <Th>{data.group === 'month' ? 'Tháng' : 'Ngày'}</Th><Th className="text-right">Lượt DV</Th>
              <Th className="text-right">Giá niêm yết</Th><Th className="text-right">Giảm giá</Th><Th className="text-right">Doanh thu</Th>
              {Object.entries(METHODS).map(([m, label]) => <Th key={m} className="text-right">{label}</Th>)}
              <Th className="text-right">Đặt cọc</Th><Th className="text-right">Tạm ứng</Th><Th className="text-right">Hoàn tiền</Th>
              <Th className="text-right">Thực thu</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.rows.length === 0 && <tr><Td colSpan={13} className="text-slate-500">Không có số liệu trong khoảng này.</Td></tr>}
            {[...data.rows, { period: 'Tổng', ...t }].map((r) => (
              <tr key={r.period} className={r.period === 'Tổng' ? 'bg-slate-50 font-semibold' : ''}>
                <Td>{r.period === 'Tổng' ? 'Tổng' : period(r.period)}</Td>
                <Td className="text-right">{r.services || '–'}</Td>
                <Td className="text-right">{money(r.list_vnd)}</Td>
                <Td className="text-right">{money(r.discount_vnd)}</Td>
                <Td className="text-right">{money(r.revenue_vnd)}</Td>
                {Object.keys(METHODS).map((m) => <Td key={m} className="text-right">{money(r[`${m}_vnd`])}</Td>)}
                <Td className="text-right">{money(r.deposit_vnd)}</Td>
                <Td className="text-right">{money(r.advance_vnd)}</Td>
                <Td className="text-right">{money(r.refund_vnd)}</Td>
                <Td className="text-right">{money(r.collected_vnd)}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <p className="text-xs text-slate-500">
        Doanh thu: dịch vụ đã làm trong ngày (theo thành tiền sau giảm giá). Thực thu: phiếu thu trừ phiếu chi hoàn tiền theo ngày thu,
        gồm cả tiền đặt cọc và tạm ứng nên có thể khác doanh thu.
      </p>
    </>
  )
}

function ByEmployee({ data }) {
  const roles = Object.keys(COMMISSION_ROLES)
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 bg-slate-50">
          <tr><Th>Nhân viên</Th>{roles.map((r) => <Th key={r} className="text-right">{COMMISSION_ROLES[r]}</Th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {data.rows.length === 0 && <tr><Td colSpan={roles.length + 1} className="text-slate-500">Không có số liệu.</Td></tr>}
          {data.rows.map((e) => (
            <tr key={e.employee_id}>
              <Td>
                <span className="font-medium text-slate-900">{e.full_name}</span>
                {e.code && <span className="ml-1 text-xs text-slate-500">{e.code}</span>}
                {e.department && <span className="ml-2 text-xs text-slate-500">{DEPARTMENTS[e.department] || e.department}</span>}
              </Td>
              {roles.map((r) => (
                <Td key={r} className="text-right">
                  {e[`${r}_count`] ? <>{vnd(e[`${r}_vnd`])}<span className="block text-xs text-slate-400">{e[`${r}_count`]} lượt</span></> : '–'}
                </Td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="px-3 py-2 text-xs text-slate-500">
        Phần doanh thu của từng người theo từng vai trò; nhiều người cùng vai trò thì chia theo tỷ lệ đã ghi ở lịch hẹn. Một
        lượt dịch vụ được tính ở mọi vai trò có người tham gia, nên cộng các cột sẽ lớn hơn doanh thu.
      </p>
    </Card>
  )
}

function ByService({ data }) {
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-3">
        <Tile label="Doanh thu dịch vụ" value={vnd(data.total_vnd)} sub={`${data.rows.length} dịch vụ`} />
        <Tile label="Lượt dịch vụ" value={data.services} />
        <Tile label="Khách làm dịch vụ" value={data.customers} />
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Mã</Th><Th>Dịch vụ</Th><Th className="text-right">Lượt</Th><Th className="text-right">Khách</Th>
              <Th className="text-right">Giá niêm yết</Th><Th className="text-right">Giảm giá</Th><Th className="text-right">Doanh thu</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.rows.length === 0 && <tr><Td colSpan={7} className="text-slate-500">Không có dịch vụ nào hoàn thành trong khoảng này.</Td></tr>}
            {data.rows.map((r) => (
              <tr key={r.service_id}>
                <Td className="text-slate-500">{r.code}</Td><Td className="font-medium">{r.service_name}</Td>
                <Td className="text-right">{r.services}</Td><Td className="text-right">{r.customers}</Td>
                <Td className="text-right">{money(r.list_vnd)}</Td><Td className="text-right">{money(r.discount_vnd)}</Td>
                <Td className="text-right font-semibold">{money(r.revenue_vnd)}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  )
}

function ByCollaborator({ data }) {
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 bg-slate-50">
          <tr><Th>Mã CTV</Th><Th>Cộng tác viên</Th><Th className="text-right">Khách đã giới thiệu</Th>
            <Th className="text-right">Khách làm DV trong kỳ</Th><Th className="text-right">Lượt DV</Th><Th className="text-right">Doanh thu</Th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {data.rows.length === 0 && <tr><Td colSpan={6} className="text-slate-500">Chưa có khách nào gắn mã CTV.</Td></tr>}
          {data.rows.map((r) => (
            <tr key={r.employee_id}>
              <Td className="font-medium">{r.code || '—'}</Td><Td>{r.full_name}</Td>
              <Td className="text-right">{r.customers_total}</Td><Td className="text-right">{r.customers_served}</Td>
              <Td className="text-right">{r.services || '–'}</Td><Td className="text-right">{money(r.revenue_vnd)}</Td>
            </tr>
          ))}
          {data.rows.length > 0 && (
            <tr className="bg-slate-50 font-semibold"><Td colSpan={5}>Tổng</Td><Td className="text-right">{vnd(data.total_vnd)}</Td></tr>
          )}
        </tbody>
      </table>
    </Card>
  )
}
