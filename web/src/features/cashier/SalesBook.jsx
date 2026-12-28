import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'
import { download } from '../../components/guard.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { dmy, METHODS, Tile } from './common.jsx'

// Bảng tổng hợp doanh thu như sổ của kế toán: doanh số ghi ngày khách đồng ý, doanh thu là tiền nhận trong ngày (gồm
// đặt cọc), hủy và hoàn tiền là dòng mới mang số âm.
const money = (v) => (v ? <span className={v < 0 ? 'text-rose-700' : ''}>{vnd(v)}</span> : '–')
const VISIT_TYPES = { new: 'Mới', returning: 'Tái khám' }
const GENDERS = { male: 'Nam', female: 'Nữ', other: 'Khác' }

export function SalesBook({ me, branch }) {
  const [paidOnly, setPaidOnly] = useState(false)
  const [month, setMonth] = useState(todayIn(branch.timezone).slice(0, 7))
  const valid = /^20\d\d-(0[1-9]|1[0-2])$/.test(month)
  const [data, error] = useLoad(() => (valid ? api('/reports/sales-book', { params: { month, branch_id: branch.id } }) : Promise.resolve(null)),
    [month, branch.id])
  const { busy, error: failed, run } = useAction()
  const label = `${month.slice(5)}/${month.slice(0, 4)}`
  const excel = () => run(() => download(`/reports/sales-book/export.xlsx?${new URLSearchParams({ month, branch_id: branch.id })}`,
    `tong-hop-doanh-thu-${month}.xlsx`, `Bảng tổng hợp doanh thu ${label}`))
  const t = data?.totals

  return (
    <div className="space-y-4" data-testid="sales-book">
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Tháng"><input type="month" className={inputClass} value={month} onChange={(e) => setMonth(e.target.value)} /></Field>
        <label className="flex items-center gap-2 py-2 text-sm">
          <input type="checkbox" checked={paidOnly} onChange={(e) => setPaidOnly(e.target.checked)} /> Chỉ xem dòng có tiền
        </label>
        {can(me, 'reports.export') && <Button variant="primary" disabled={busy || !data} onClick={excel}>Xuất Excel</Button>}
      </div>
      <ErrorBanner error={error || failed} />
      {t && (
        <>
          <div className="grid gap-3 sm:grid-cols-4">
            <Tile label="Tổng doanh số" value={vnd(t.sales_vnd)} sub={`${t.customers} khách, ${t.free_customers} khách không phát sinh tiền`} />
            <Tile label="Tổng doanh thu" value={vnd(t.collected_vnd)} sub={`gồm cọc, tạm ứng ${vnd(t.deposit_vnd)} · đã trừ hoàn ${vnd(t.refund_vnd)}`} tone="text-emerald-700" />
            <Tile label="Còn nợ cuối tháng" value={vnd(t.debt_vnd)} sub={t.prepaid_vnd ? `khách trả trước ${vnd(t.prepaid_vnd)}` : 'của tất cả khách'} tone={t.debt_vnd ? 'text-rose-700' : ''} />
            <Tile label="Tiền mặt" value={vnd(data.by_method.cash)}
                  sub={Object.entries(METHODS).filter(([m]) => m !== 'cash' && (m === 'bank_transfer' || data.by_method[m])).map(([m, l]) => `${l.toLowerCase()} ${vnd(data.by_method[m])}`).join(' · ')} />
          </div>
          <Rows data={data} paidOnly={paidOnly} />
          <div className="grid gap-4 lg:grid-cols-2">
            <SourceTable source={data.by_source} />
            <People title="Theo nhóm dịch vụ" rows={data.by_service_group} columns={[['customers', 'Khách'], ['sales_vnd', 'Doanh số'], ['discount_vnd', 'Chiết khấu']]}
                    note="Xếp dịch vụ vào nhóm (Nha tổng quát, Sứ, Implant…) ở Cấu hình → Hoa hồng." />
            <People title="Khách mới / tái khám" columns={[['customers', 'Khách'], ['sales_vnd', 'Doanh số'], ['collected_vnd', 'Doanh thu']]}
                    rows={Object.entries(VISIT_TYPES).map(([k, l]) => ({ full_name: l, ...data.by_visit_type[k] }))}
                    note="Tái khám: đã tới từ ngày trước đó, hoặc có mã trong sổ cũ. Khách tới lần đầu rồi quay lại trong tháng được đếm ở cả hai dòng." />
            <People title="Theo người tư vấn" rows={data.by_consultant} columns={[['sales_vnd', 'Doanh số'], ['collected_vnd', 'Doanh thu']]} />
          </div>
          <People title="Theo bác sĩ" rows={data.by_doctor} columns={[['main_sales_vnd', 'Doanh số làm chính'], ['main_collected_vnd', 'Doanh thu làm chính'],
            ['second_sales_vnd', 'Doanh số làm phụ'], ['second_collected_vnd', 'Doanh thu làm phụ']]}
                  note="Ca có hai bác sĩ được ghi đủ ở cả cột làm chính và cột làm phụ, chưa chia tỷ lệ: không cộng hai cột với nhau." />
          <p className="text-xs text-slate-500">
            Doanh số: giá trị khách đồng ý làm, sau giảm giá, ghi vào ngày đồng ý (kế hoạch chọn ghi theo giai đoạn: vào ngày làm từng giai đoạn; khách
            làm lẻ không có kế hoạch: vào ngày làm). Doanh thu: tiền thực nhận trong ngày, gồm cả đặt cọc. Hủy hoặc hoàn tiền là dòng mới mang số âm.
            Các báo cáo Theo ngày, Theo tháng bên cạnh tính doanh thu theo việc đã làm nên có thể khác bảng này.
          </p>
        </>
      )}
    </div>
  )
}

function Rows({ data, paidOnly }) {
  const t = data.totals
  const rows = paidOnly ? data.rows.filter((r) => r.sales_vnd || r.collected_vnd) : data.rows
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 bg-slate-50">
          <tr>
            <Th>Ngày</Th><Th>Mã</Th><Th>Khách</Th><Th>Kế hoạch điều trị</Th>
            <Th className="text-right">Đơn giá</Th><Th className="text-right">Chiết khấu</Th><Th className="text-right">Doanh số</Th><Th className="text-right">Doanh thu</Th><Th>Thanh toán</Th>
            <Th className="text-right">Còn nợ</Th><Th>Bác sĩ</Th><Th>Tư vấn</Th><Th>Người dẫn khách</Th><Th>Ghi chú</Th><Th>Sau điều trị</Th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.length === 0 && <tr><Td colSpan={15} className="text-slate-500">Chưa có khách nào trong tháng này.</Td></tr>}
          {rows.map((r, i) => (
            <tr key={i} className="align-top">
              <Td className="whitespace-nowrap">{dmy(r.day)}</Td><Td className="whitespace-nowrap text-slate-500">{r.code}</Td>
              <Td className="min-w-36">
                <a className="font-medium text-indigo-700 hover:underline" href={`#/cashier/${r.customer_id}`}>{r.full_name}</a>
                <Badge className={`ml-1 ${r.visit_type === 'new' ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}`}>{VISIT_TYPES[r.visit_type]}</Badge>
                <span className="block text-xs text-slate-500">{[GENDERS[r.gender], r.age !== null && `${r.age} tuổi`, r.phone].filter(Boolean).join(' · ')}</span>
                {r.address && <span className="block text-xs text-slate-500">{r.address}</span>}
              </Td>
              <Td className="min-w-36">{r.work}{r.quantity > 1 && ` × ${r.quantity}`}{r.service_group && <span className="block text-xs text-slate-500">{r.service_group}</span>}</Td>
              <Td className="whitespace-nowrap text-right">{r.unit_price_vnd === null ? '' : money(r.unit_price_vnd)}</Td>
              <Td className="whitespace-nowrap text-right">{r.discount_vnd ? vnd(r.discount_vnd) : ''}</Td>
              <Td className="whitespace-nowrap text-right">{money(r.sales_vnd)}</Td>
              <Td className="whitespace-nowrap text-right">{money(r.collected_vnd)}{r.deposit_vnd > 0 && <span className="block text-xs text-slate-500">{r.deposit_vnd === r.collected_vnd ? 'đặt cọc / tạm ứng' : `có ${vnd(r.deposit_vnd)} cọc`}</span>}</Td>
              <Td className="whitespace-nowrap">{METHODS[r.method] || ''}</Td>
              <Td className="whitespace-nowrap text-right">{r.debt_vnd === null ? '' : r.debt_vnd < 0 ? `trả trước ${vnd(-r.debt_vnd)}` : money(r.debt_vnd)}</Td>
              <Td className="min-w-32">{r.doctors.join(' + ')}{r.second_doctors.length > 0 && <span className="block text-xs text-slate-500">phụ: {r.second_doctors.join(' + ')}</span>}</Td>
              <Td>{r.consultants.join(', ')}</Td>
              <Td>{r.brought_by && <>{r.brought_by}<span className="block text-xs text-slate-500">{r.brought_kind === 'ctv' ? 'CTV' : 'CSKH / nhân viên'}</span></>}</Td>
              <Td className="min-w-32 text-slate-600">{r.note}</Td>
              <Td className="min-w-32 text-xs text-slate-600">{[r.called && 'Đã gọi', r.care_note, r.satisfaction, r.complaint].filter(Boolean).join(' · ')}</Td>
            </tr>
          ))}
          {data.rows.length > 0 && (
            <tr className="bg-slate-50 font-semibold">
              <Td colSpan={4}>Tổng cộng{data.rows_total > data.rows.length && ` (bảng hiện ${data.rows.length} / ${data.rows_total} dòng)`}</Td>
              <Td /><Td className="whitespace-nowrap text-right">{t.discount_vnd ? vnd(t.discount_vnd) : ''}</Td>
              <Td className="whitespace-nowrap text-right">{vnd(t.sales_vnd)}</Td><Td className="whitespace-nowrap text-right">{vnd(t.collected_vnd)}</Td>
              <Td colSpan={7} />
            </tr>
          )}
        </tbody>
      </table>
    </Card>
  )
}

function SourceTable({ source }) {
  const groups = [['staff', 'CSKH / nhân viên dẫn khách'], ['ctv', 'CTV dẫn khách'], ['none', 'Khách tự đến / chưa ghi']]
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 bg-slate-50">
          <tr><Th>Nguồn dẫn khách</Th><Th className="text-right">Khách</Th><Th className="text-right">Doanh số</Th><Th className="text-right">Doanh thu</Th></tr>
        </thead>
        {groups.map(([key, title]) => (
          <tbody key={key} className="divide-y divide-slate-100 border-b border-slate-200">
            <tr className="font-semibold">
              <Td>{title}</Td><Td className="text-right">{source[key].customers || '–'}</Td>
              <Td className="text-right">{money(source[key].sales_vnd)}</Td><Td className="text-right">{money(source[key].collected_vnd)}</Td>
            </tr>
            {key !== 'none' && source[key].rows.map((r) => (
              <tr key={r.employee_id}>
                <Td><span className="pl-4">{r.full_name}</span> <span className="text-xs text-slate-500">{r.code}</span></Td>
                <Td className="text-right">{r.customers}</Td><Td className="text-right">{money(r.sales_vnd)}</Td><Td className="text-right">{money(r.collected_vnd)}</Td>
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </Card>
  )
}

function People({ title, rows, columns, note }) {
  return (
    <Card className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="border-b border-slate-200 bg-slate-50">
          <tr><Th>{title}</Th>{columns.map(([k, l]) => <Th key={k} className="text-right">{l}</Th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.length === 0 && <tr><Td colSpan={columns.length + 1} className="text-slate-500">Không có số liệu.</Td></tr>}
          {rows.map((r) => (
            <tr key={r.employee_id || r.full_name}><Td>{r.full_name}</Td>{columns.map(([k]) => <Td key={k} className="text-right">{k === 'customers' ? r[k] || '–' : money(r[k])}</Td>)}</tr>
          ))}
        </tbody>
      </table>
      {note && <p className="px-3 py-2 text-xs text-slate-500">{note}</p>}
    </Card>
  )
}
