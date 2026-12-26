import { useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime } from '../../lib/time.js'
import { ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, Td, Th, useLoad } from '../settings/common.jsx'

const TYPES = {
  timesheet: 'Bảng công', commission_month: 'Chốt / duyệt / mở lại tháng', commission_payout: 'Thanh toán hoa hồng',
  commission_adjustment: 'Điều chỉnh hoa hồng', booking_staff: 'Nhân viên tham gia dịch vụ', booking_recorded: 'Ghi nhận dịch vụ',
  commission_rule: 'Chính sách / mức hoa hồng', collaborator: 'Cộng tác viên',
}
const ACTIONS = { create: 'Tạo', update: 'Sửa', delete: 'Xóa' }
const FIELDS = {
  status: 'Trạng thái', approved_by_user_id: 'Người duyệt', approved_at: 'Thời điểm duyệt', approval_note: 'Ghi chú duyệt',
  reason: 'Lý do', standard_workdays: 'Số công chuẩn', day_kind: 'Ngày công', staff: 'Người tham gia', amount_vnd: 'Số tiền', method: 'Hình thức', voided_at: 'Hủy lúc',
  void_reason: 'Lý do hủy', rate_bp: 'Tỷ lệ (‱)', kind: 'Cách tính', is_active: 'Hoạt động', price_vnd: 'Giá', charged_vnd: 'Thực thu',
  employee_id: 'Nhân viên', total_vnd: 'Tổng', line_count: 'Số dòng', closed_at: 'Chốt lúc', closed_by_user_id: 'Người chốt',
  role: 'Vai trò', service_group: 'Nhóm dịch vụ', service_id: 'Dịch vụ', base: 'Tính trên', effective_from: 'Hiệu lực từ',
  staff_status: 'Tình trạng NV', tiers_json: 'Bậc', paid_on: 'Ngày chi', reference: 'Chứng từ', note: 'Ghi chú', month: 'Tháng',
}
const show = (v) => (v == null || v === '' ? '∅' : typeof v === 'object' ? JSON.stringify(v) : String(v))

/** Lịch sử thao tác của phân hệ công & hoa hồng: ai, lúc nào, trước / sau, lý do. Bản ghi đã chốt chỉ đổi qua đây có dấu vết. */
export default function History({ branch }) {
  const [data, error] = useLoad(() => api('/commissions/history', { params: { branch_id: branch.id, limit: 300 } }), [branch.id])
  const [type, setType] = useState('')
  if (error) return <ErrorBanner error={error} />
  const rows = (data || []).filter((r) => !type || r.entity_type === type)
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <select className={`${inputClass} w-72`} value={type} onChange={(e) => setType(e.target.value)} aria-label="Loại thao tác">
          <option value="">Mọi thao tác</option>
          {Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <span className="text-xs text-slate-500">{rows.length} thao tác gần nhất</span>
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr><Th>Thời điểm</Th><Th>Người thực hiện</Th><Th>Loại</Th><Th>Nội dung</Th><Th>Thay đổi (trước → sau)</Th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!data && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {data && rows.length === 0 && <tr><Td colSpan={5} className="text-slate-500">Chưa có thao tác nào.</Td></tr>}
            {rows.map((r) => (
              <tr key={r.id} className="align-top">
                <Td className="whitespace-nowrap text-slate-600">{fmtDateTime(r.created_at, branch.timezone)}</Td>
                <Td>{r.actor_name || 'Hệ thống'}</Td>
                <Td className="whitespace-nowrap">{TYPES[r.entity_type] || r.entity_type} · {ACTIONS[r.action] || r.action}</Td>
                <Td>{r.label}</Td>
                <Td className="text-xs text-slate-600">
                  {Object.entries(r.changes || {}).map(([k, [a, b]]) => (
                    <div key={k}><span className="text-slate-500">{FIELDS[k] || k}:</span> {show(a)} → <b className="text-slate-800">{show(b)}</b></div>
                  ))}
                </Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}
