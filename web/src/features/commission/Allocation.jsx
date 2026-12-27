import { Fragment, useMemo, useState } from 'react'

import { can, DEPARTMENTS } from '../../lib/labels.js'
import { fmtDateTime, vnd } from '../../lib/time.js'
import { Badge, Button, inputClass } from '../../components/ui.jsx'
import { Card, Td, Th } from '../settings/common.jsx'
import { COMMISSION_ROLES, rateText } from '../settings/CommissionSection.jsx'
import { monthLabel, saveCsv, StateBadge, Stat } from './shared.jsx'

// Cột của bảng: số lượt và tiền hoa hồng theo từng vai trò (Excel: tư vấn, thực hiện, giới thiệu, phụ tá, CTV).
const ROLE_COLUMNS = [['seller', 'sold'], ['performer', 'services'], ['referrer', 'referred'], ['assistant', 'assisted'],
  ['collaborator', 'collaborated']]
const note = (l) => (l.refund_payment_id ? 'Điều chỉnh do hoàn tiền'
  : l.paid_vnd < 0 ? 'Khách được hoàn tiền' : l.earlier ? 'Thu tiền dịch vụ tháng trước' : '')
const SCOPES = {
  employee_service: 'riêng NV, theo DV', employee: 'riêng NV', service: 'theo DV', group: 'theo nhóm DV', default: 'mặc định',
  title_service: 'theo chức danh & DV', title_group: 'theo chức danh & nhóm DV', title: 'theo chức danh',
}
const pct = (v) => `${String(v).replace('.', ',')}%`
const formula = (l) => (l.kind === 'fixed' ? `${vnd(l.amount_vnd)}${l.share_pct !== 100 ? ` × ${pct(l.share_pct)}` : ''}`
  : l.percent == null ? 'chưa có mức' : `${vnd(l.base_vnd)} × ${pct(l.percent)}`)

/** Phân bổ hoa hồng: mỗi nhân viên, mỗi vai trò, từng dịch vụ và những người cùng tham gia. */
export default function Allocation({ me, data, branch, month, all }) {
  const [open, setOpen] = useState(null)
  const [who, setWho] = useState('')
  const [role, setRole] = useState('')
  const [state, setState] = useState('')
  const tz = branch.timezone

  const employees = useMemo(() => (data?.employees || []).filter((e) => (!who || e.employee_id === who)
    && (!role || e[`${role}_vnd`] || data.lines.some((l) => l.employee_id === e.employee_id && l.role === role))
    && (!state || e.state === state)), [data, who, role, state])
  const lineFilter = (l) => !role || l.role === role

  const download = () => {
    const rows = [['Ngày làm DV', 'Mã NV', 'Nhân viên', 'Vai trò', 'Phần chia (%)', 'Khách', 'Dịch vụ', 'Giá niêm yết',
      'Doanh thu DV', 'Chi phí DV', 'Khách trả trong tháng', 'Tính trên', 'Mức', 'Công thức', 'Hoa hồng', 'Ghi chú',
      'Cùng tham gia (vai trò, phần, hoa hồng)', 'Trạng thái']]
    const visible = new Set(employees.map((e) => e.employee_id))
    const states = Object.fromEntries((data.employees || []).map((e) => [e.employee_id, e.state_label]))
    for (const l of data.lines.filter((x) => visible.has(x.employee_id) && lineFilter(x))) {
      rows.push([fmtDateTime(l.start_at, tz), l.employee_code, l.employee_name, COMMISSION_ROLES[l.role],
        l.share_pct, l.customer_name, l.service_name, l.price_vnd, l.revenue_vnd ?? '', l.cost_vnd ?? '', l.paid_vnd ?? '',
        l.base_vnd, l.kind ? rateText(l) : 'chưa đặt', formula(l), l.commission_vnd, note(l),
        (l.participants || []).map((p) => `${p.full_name} – ${p.role_label} ${pct(p.share_pct)}: ${vnd(p.commission_vnd)}`).join('; '),
        states[l.employee_id] || ''])
    }
    for (const a of (data.adjustments || []).filter((x) => visible.has(x.employee_id))) {
      rows.push([fmtDateTime(a.created_at, tz), a.code, a.full_name, a.role_label || 'Điều chỉnh', '', '', '', '', '', '', '',
        '', '', 'Điều chỉnh tay', a.amount_vnd, `${a.reason} (${a.created_by || ''})`, '', states[a.employee_id] || ''])
    }
    rows.push([])
    rows.push(['Đối soát', '', 'Tổng dòng phân bổ', data.reconcile.lines_vnd, 'Điều chỉnh', data.reconcile.adjustments_vnd,
      'Tổng theo nhân viên', data.reconcile.employees_vnd, data.reconcile.ok ? 'Khớp' : 'LỆCH'])
    saveCsv(rows, `phan-bo-hoa-hong-${branch.name}-${month}.csv`, `Phân bổ hoa hồng ${month}`)
  }

  if (!data) return null
  const missing = data.employees.reduce((n, e) => n + e.missing_rate, 0)
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label={all ? 'Tổng hoa hồng' : 'Hoa hồng của bạn'} value={vnd(data.total_vnd)} strong />
        <Stat label="Dịch vụ đã làm" value={data.employees.reduce((n, e) => n + e.services, 0)} />
        <Stat label="Lượt tư vấn / giới thiệu / CTV" value={data.employees.reduce((n, e) => n + (e.sold || 0) + (e.referred || 0) + (e.collaborated || 0), 0)} />
        {all && <Stat label="Đối soát tổng ↔ phân bổ" value={data.reconcile.ok ? 'Khớp' : 'Lệch'}
                      hint={`${vnd(data.reconcile.lines_vnd)} dòng ${data.reconcile.adjustments_vnd ? `${data.reconcile.adjustments_vnd > 0 ? '+' : '−'} ${vnd(Math.abs(data.reconcile.adjustments_vnd))} điều chỉnh ` : ''}= ${vnd(data.reconcile.employees_vnd)}`} />}
      </div>
      {all && missing > 0 && (
        <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">
          {missing} dòng chưa có mức hoa hồng nào áp dụng nên đang tính 0đ (xem cột Mức).
        </p>
      )}
      {all && (
        <div className="grid items-center gap-2 text-sm sm:grid-cols-[1fr_1fr_1fr_auto_auto]">
          <select className={inputClass} value={who} onChange={(e) => setWho(e.target.value)} aria-label="Lọc nhân viên">
            <option value="">Mọi nhân viên</option>
            {data.employees.map((e) => <option key={e.employee_id} value={e.employee_id}>{e.full_name}{e.code ? ` (${e.code})` : ''}</option>)}
          </select>
          <select className={inputClass} value={role} onChange={(e) => setRole(e.target.value)} aria-label="Lọc vai trò">
            <option value="">Mọi vai trò</option>
            {ROLE_COLUMNS.map(([r]) => <option key={r} value={r}>{COMMISSION_ROLES[r]}</option>)}
          </select>
          <select className={inputClass} value={state} onChange={(e) => setState(e.target.value)} aria-label="Lọc trạng thái">
            <option value="">Mọi trạng thái</option>
            {Object.entries(data.state_labels || {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <button type="button" className={`text-indigo-600 hover:underline ${who || role || state ? '' : 'invisible'}`} onClick={() => { setWho(''); setRole(''); setState('') }}>Bỏ lọc</button>
          <div>{data.lines.length > 0 && can(me, 'reports.export') && <Button onClick={download}>Tải CSV phân bổ</Button>}</div>
        </div>
      )}

      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <Th>Nhân viên</Th>
              {ROLE_COLUMNS.map(([r]) => <Th key={r} className="text-right">{COMMISSION_ROLES[r]}</Th>)}
              <Th className="text-right">DV tháng trước / hoàn tiền</Th><Th className="text-right">Điều chỉnh</Th>
              <Th className="text-right">Tổng</Th>{all && <Th>Trạng thái</Th>}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {employees.length === 0 && (
              <tr><Td colSpan={10} className="text-slate-500">{data.employees.length ? 'Không có nhân viên nào khớp bộ lọc.'
                : `Chưa có dịch vụ hoàn thành${data.basis === 'paid' ? ' hay khoản thu nào cho dịch vụ' : ''} trong ${monthLabel(month).toLowerCase()}.`}</Td></tr>
            )}
            {employees.map((e) => {
              const expanded = open === e.employee_id || !all
              const lines = data.lines.filter((l) => l.employee_id === e.employee_id && lineFilter(l))
              const adjustments = (data.adjustments || []).filter((a) => a.employee_id === e.employee_id)
              return (
                <Fragment key={e.employee_id}>
                  <tr className="cursor-pointer hover:bg-slate-50" onClick={() => setOpen(expanded && all ? null : e.employee_id)} aria-expanded={expanded}>
                    <Td>
                      <span className="mr-1 inline-block w-3 text-slate-400">{expanded ? '▾' : '▸'}</span>
                      <span className="font-medium text-slate-900">{e.full_name}</span>
                      {e.code && <span className="ml-1 text-xs text-slate-500">{e.code}</span>}
                      {e.department && <span className="ml-2 text-xs text-slate-500">{DEPARTMENTS[e.department] || e.department}</span>}
                      {e.missing_rate > 0 && <Badge className="ml-2 bg-rose-100 text-rose-700">{e.missing_rate} chưa có mức</Badge>}
                    </Td>
                    {ROLE_COLUMNS.map(([r, count]) => (
                      <Td key={r} className="text-right">
                        {e[count] || e[`${r}_vnd`] ? <>{vnd(e[`${r}_vnd`])}{e[count] > 0 && <span className="block text-xs text-slate-400">{e[count]} lượt</span>}</> : '–'}
                      </Td>
                    ))}
                    <Td className="text-right">{e.adjustments_vnd ? vnd(e.adjustments_vnd) : '–'}</Td>
                    <Td className="text-right">{e.manual_vnd ? vnd(e.manual_vnd) : '–'}</Td>
                    <Td className="text-right font-semibold text-slate-900">{vnd(e.total_vnd)}</Td>
                    {all && <Td><StateBadge state={e.state} label={e.state_label} /></Td>}
                  </tr>
                  {expanded && (
                    <tr>
                      <td colSpan={10} className="bg-slate-50 px-3 py-2">
                        <Lines lines={lines} tz={tz} all={all} />
                        {adjustments.length > 0 && (
                          <div className="mt-2 text-xs text-slate-700">
                            <span className="font-medium">Điều chỉnh tay:</span>{' '}
                            {adjustments.map((a) => `${a.amount_vnd > 0 ? '+' : ''}${vnd(a.amount_vnd)} (${a.reason}${a.created_by ? ` – ${a.created_by}` : ''})`).join('; ')}
                          </div>
                        )}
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
        {data.basis === 'charged'
          ? 'Chỉ tính lịch đã hoàn thành, theo ngày làm dịch vụ và số tiền khách thực trả trừ phần đã hoàn; tiền hoàn của dịch vụ tháng trước được trừ ở tháng hoàn (dòng điều chỉnh).'
          : 'Khách thanh toán bao nhiêu trích bấy nhiêu: mỗi dịch vụ đã hoàn thành được tính hoa hồng theo phần tiền khách trả trong tháng. Tiền cọc / trả trước của dịch vụ chưa làm chưa tính hoa hồng; tiền hoàn làm giảm ở tháng hoàn.'}
        {' '}Nhiều người cùng một vai trò được chia theo phần đã ghi; một người có nhiều vai trò thì mỗi vai trò là một dòng riêng, doanh thu dịch vụ chỉ tính một lần.
      </p>
    </div>
  )
}

function Lines({ lines, tz, all }) {
  if (!lines.length) return <p className="text-xs text-slate-500">Không có dòng nào.</p>
  return (
    <table className="w-full text-xs">
      <thead>
        <tr className="text-left text-slate-500">
          <th className="py-1 font-medium">Ngày</th><th className="py-1 font-medium">Khách</th><th className="py-1 font-medium">Dịch vụ</th>
          <th className="py-1 font-medium">Vai trò</th><th className="py-1 pl-3 text-right font-medium">Phần</th>
          <th className="py-1 pl-3 text-right font-medium">Doanh thu DV</th><th className="py-1 pl-3 text-right font-medium">Thu trong tháng</th>
          <th className="py-1 pl-3 text-right font-medium">Công thức</th><th className="py-1 pl-3 text-right font-medium">Hoa hồng</th>
          {all && <th className="py-1 pl-3 font-medium">Cùng tham gia</th>}
        </tr>
      </thead>
      <tbody>
        {lines.map((l) => (
          <tr key={`${l.booking_id}:${l.role}:${l.refund_payment_id || ''}`}
              className={`border-t border-slate-200/70 align-top ${l.refund_payment_id || l.paid_vnd < 0 ? 'text-rose-700' : l.earlier ? 'text-amber-800' : ''}`}>
            <td className="py-1.5 text-slate-600">{fmtDateTime(l.start_at, tz)}</td>
            <td className="py-1.5">{l.customer_name}</td>
            <td className="py-1.5">{l.service_name}</td>
            <td className="py-1.5">{COMMISSION_ROLES[l.role]}{note(l) && <span className="block text-[11px] opacity-80">{note(l)}</span>}</td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right">{l.share_pct != null && l.share_pct !== 100 ? pct(l.share_pct) : ''}</td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right">
              {l.revenue_vnd != null ? vnd(l.revenue_vnd) : vnd(l.price_vnd)}
              {l.cost_vnd ? <span className="block text-slate-400">chi phí {vnd(l.cost_vnd)}</span> : null}
            </td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right">{l.paid_vnd != null ? vnd(l.paid_vnd) : '–'}</td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right">
              {l.kind ? <>{formula(l)}<span className="block text-slate-400">{rateText(l)} · {SCOPES[l.rule_scope]}</span></>
                : <span className="text-rose-600">chưa đặt mức</span>}
            </td>
            <td className="whitespace-nowrap py-1.5 pl-3 text-right font-medium">{vnd(l.commission_vnd)}</td>
            {all && (
              <td className="py-1.5 pl-3 text-slate-600">
                {(l.participants || []).map((p) => (
                  <span key={`${p.employee_id}:${p.role}`} className="block whitespace-nowrap">
                    {p.full_name} · {p.role_label}{p.share_pct !== 100 ? ` ${pct(p.share_pct)}` : ''}
                    {p.percent != null ? ` · ${pct(p.percent)}` : ''}: {vnd(p.commission_vnd)}
                  </span>
                ))}
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
