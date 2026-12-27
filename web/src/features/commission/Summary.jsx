import { useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { DEPARTMENTS } from '../../lib/labels.js'
import { fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { download } from '../../components/guard.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { COMMISSION_ROLES } from '../settings/CommissionSection.jsx'
import { monthLabel, ReasonDialog, StateBadge, Stat } from './shared.jsx'

const METHODS = { salary: 'Trả cùng lương', cash: 'Tiền mặt', bank_transfer: 'Chuyển khoản' }
const num = (v) => (v == null ? '–' : String(v).replace('.', ','))

/** Bảng tổng hợp công và hoa hồng + quy trình: chốt (kế toán) → duyệt → thanh toán; điều chỉnh có lý do. */
export default function Summary({ me, branch, month, statement, onChanged }) {
  const [data, error, reload] = useLoad(() => api('/commissions/summary', { params: { branch_id: branch.id, month } }), [branch.id, month, statement])
  const action = useAction()
  const [dialog, setDialog] = useState(null) // {kind, row?}
  const body = { branch_id: branch.id, month }
  const done = () => { setDialog(null); reload(); onChanged() }
  const post = (path, extra = {}) => action.run(async () => { await api(path, { method: 'POST', body: { ...body, ...extra } }); done() })

  if (error) return <ErrorBanner error={error} />
  if (!data) return <p className="text-sm text-slate-500">Đang tải…</p>
  const can = data.can
  const t = data.totals
  const canClose = data.state === 'open' && data.month_over && data.unresolved_bookings === 0

  return (
    <div className="space-y-4">
      <ErrorBanner error={action.error} onClose={() => action.setError(null)} />
      <Card className="flex flex-wrap items-center gap-3 px-4 py-3">
        <div className="text-sm">
          <div className="flex items-center gap-2">
            <span className="font-medium text-slate-900">Trạng thái bảng tháng:</span>
            <StateBadge state={data.state} label={data.state_label} />
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {data.closed_by && <>Kế toán xác nhận (chốt): {data.closed_by} · {fmtDateTime(data.closed_at, branch.timezone)}. </>}
            {data.approved_by && <>Duyệt: {data.approved_by} · {fmtDateTime(data.approved_at, branch.timezone)}. </>}
            {data.state === 'open' && !data.month_over && 'Tháng chưa kết thúc: số liệu còn thay đổi theo giao dịch. '}
            {data.state === 'open' && data.unresolved_bookings > 0 && `Còn ${data.unresolved_bookings} lịch chưa xử lý (hoàn thành / không đến / hủy). `}
            Cơ sở tính: {data.basis_label}.
          </div>
        </div>
        <div className="ml-auto flex flex-wrap gap-2">
          {can.export && <Button disabled={action.busy} onClick={() => action.run(() => download(`/commissions/export.xlsx?branch_id=${branch.id}&month=${month}`, `cong-hoa-hong-${month}.xlsx`, `Công và hoa hồng ${month}`))}>Xuất Excel</Button>}
          {can.adjust && data.state === 'open' && <Button onClick={() => setDialog({ kind: 'adjust' })}>Điều chỉnh</Button>}
          {can.close && data.state === 'open' && (
            <Button variant="primary" disabled={!canClose || action.busy} onClick={() => setDialog({ kind: 'close' })}
                    title={!data.month_over ? 'Tháng chưa kết thúc' : data.unresolved_bookings ? 'Còn lịch chưa xử lý' : undefined}>
              Xác nhận & chốt bảng
            </Button>
          )}
          {can.approve && data.state === 'pending' && <>
            <Button onClick={() => setDialog({ kind: 'return' })}>Trả lại kiểm tra</Button>
            <Button variant="primary" onClick={() => setDialog({ kind: 'approve' })}>Duyệt</Button>
          </>}
          {can.reopen && ['pending', 'approved'].includes(data.state) && <Button onClick={() => setDialog({ kind: 'reopen' })}>Mở lại tháng</Button>}
        </div>
      </Card>
      {data.state === 'pending' && !can.approve && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Bảng đã được kế toán xác nhận, đang chờ Kế toán trưởng / Quản lý / Chủ spa duyệt. Sau khi duyệt mới ghi nhận thanh toán được.
        </p>
      )}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Tổng số công" value={num(t.workdays)} />
        <Stat label="Dịch vụ thực hiện" value={t.services} />
        <Stat label="Tổng hoa hồng" value={vnd(t.total_vnd)} strong />
        <Stat label="Đã thanh toán" value={vnd(t.paid_vnd)} />
        <Stat label="Còn phải trả" value={vnd(t.remaining_vnd)} hint={data.reconcile.ok ? 'Đối soát tổng ↔ phân bổ: khớp' : 'Đối soát: LỆCH'} />
      </div>

      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <Th>Mã NV</Th><Th>Họ tên</Th><Th>Bộ phận</Th><Th className="text-right">Tổng số công</Th>
              <Th className="text-right">Tổng DV thực hiện</Th><Th className="text-right">Doanh thu liên quan</Th>
              <Th className="text-right">HH tư vấn</Th><Th className="text-right">HH thực hiện</Th>
              <Th className="text-right">HH khác</Th><Th className="text-right">Tổng hoa hồng</Th>
              <Th className="text-right">Đã trả</Th><Th>Trạng thái</Th><Th />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.rows.length === 0 && <tr><Td colSpan={13} className="text-slate-500">Chưa có nhân viên nào trong chi nhánh.</Td></tr>}
            {data.rows.map((r) => {
              const other = r.assistant_vnd + r.referrer_vnd + r.collaborator_vnd + r.manual_vnd
              return (
                <tr key={r.employee_id}>
                  <Td className="text-slate-600">{r.code}</Td>
                  <Td className="font-medium text-slate-900">{r.full_name}</Td>
                  <Td className="text-slate-600">{DEPARTMENTS[r.department] || r.department}</Td>
                  <Td className="text-right">{num(r.workdays)}</Td>
                  <Td className="text-right">{r.services || '–'}</Td>
                  <Td className="text-right">{r.revenue_vnd ? vnd(r.revenue_vnd) : '–'}</Td>
                  <Td className="text-right">{r.seller_vnd ? vnd(r.seller_vnd) : '–'}</Td>
                  <Td className="text-right">{r.performer_vnd ? vnd(r.performer_vnd) : '–'}</Td>
                  <Td className="text-right" >
                    {other ? <span title={[r.assistant_vnd && `Phụ tá ${vnd(r.assistant_vnd)}`, r.referrer_vnd && `Giới thiệu ${vnd(r.referrer_vnd)}`,
                      r.collaborator_vnd && `CTV ${vnd(r.collaborator_vnd)}`, r.manual_vnd && `Điều chỉnh ${vnd(r.manual_vnd)}`].filter(Boolean).join(' · ')}
                                       className="cursor-help underline decoration-dotted">{vnd(other)}</span> : '–'}
                  </Td>
                  <Td className="text-right font-semibold text-slate-900">{vnd(r.total_vnd)}</Td>
                  <Td className="text-right">{r.paid_vnd ? vnd(r.paid_vnd) : '–'}</Td>
                  <Td><StateBadge state={r.state} label={r.state_label} /></Td>
                  <Td className="text-right">
                    {can.pay && ['approved', 'partly_paid'].includes(r.state) && r.remaining_vnd > 0 && (
                      <Button className="px-2 py-1 text-xs" onClick={() => setDialog({ kind: 'pay', row: r })}>Ghi nhận trả</Button>
                    )}
                  </Td>
                </tr>
              )
            })}
          </tbody>
          {data.rows.length > 0 && (
            <tfoot className="border-t border-slate-200 bg-slate-50 font-medium">
              <tr>
                <Td /><Td>Tổng cộng</Td><Td /><Td className="text-right">{num(t.workdays)}</Td><Td className="text-right">{t.services}</Td>
                <Td className="text-right">{vnd(t.revenue_vnd)}</Td><Td className="text-right">{vnd(t.seller_vnd)}</Td>
                <Td className="text-right">{vnd(t.performer_vnd)}</Td>
                <Td className="text-right">{vnd(t.assistant_vnd + t.referrer_vnd + t.collaborator_vnd + t.manual_vnd)}</Td>
                <Td className="text-right">{vnd(t.total_vnd)}</Td><Td className="text-right">{vnd(t.paid_vnd)}</Td><Td /><Td />
              </tr>
            </tfoot>
          )}
        </table>
      </Card>
      <p className="text-xs text-slate-500">
        Tổng số công lấy từ Bảng công (đi làm + nghỉ có lương + nghỉ lễ). Dòng tổng cộng: doanh thu và số dịch vụ của cả cơ sở, mỗi dịch vụ tính một lần (không cộng dồn theo từng người). Doanh thu liên quan: doanh thu các dịch vụ nhân viên tham gia, mỗi dịch vụ
        tính một lần dù giữ nhiều vai trò. Quy trình: kế toán kiểm tra, đối soát rồi <b>xác nhận & chốt bảng</b> (Chờ duyệt) → Kế toán trưởng / Quản lý /
        Chủ spa <b>duyệt</b> (Đã duyệt) → kế toán <b>ghi nhận trả</b> (Đã thanh toán). Bảng đã chốt không sửa trực tiếp; muốn sửa phải mở lại có lý do.
      </p>

      <Payouts data={statement} tz={branch.timezone} canPay={can.pay} onVoid={(p) => setDialog({ kind: 'void', payout: p })} />

      {dialog?.kind === 'close' && (
        <ReasonDialog title={`Xác nhận bảng hoa hồng ${monthLabel(month).toLowerCase()}`} label="Ghi chú đối soát (không bắt buộc)" optional
                      confirmLabel="Xác nhận & chốt" busy={action.busy} onClose={() => setDialog(null)}
                      onSubmit={() => post('/commissions/close')}>
          <p className="text-sm text-slate-600">Sau khi chốt, số liệu tháng này không đổi nữa và chuyển sang <b>Chờ duyệt</b>. Tổng: <b>{vnd(t.total_vnd)}</b>.</p>
        </ReasonDialog>
      )}
      {dialog?.kind === 'approve' && (
        <ReasonDialog title="Duyệt bảng công & hoa hồng" label="Ghi chú duyệt (không bắt buộc)" optional confirmLabel="Duyệt"
                      busy={action.busy} onClose={() => setDialog(null)} onSubmit={(reason) => post('/commissions/approve', { reason })}>
          <p className="text-sm text-slate-600">Duyệt bảng do {data.closed_by || 'kế toán'} đã xác nhận, tổng <b>{vnd(t.total_vnd)}</b>.</p>
        </ReasonDialog>
      )}
      {dialog?.kind === 'return' && (
        <ReasonDialog title="Trả lại để kiểm tra" label="Cần kiểm tra lại điều gì" confirmLabel="Trả lại" busy={action.busy}
                      onClose={() => setDialog(null)} onSubmit={(reason) => post('/commissions/return', { reason })} />
      )}
      {dialog?.kind === 'reopen' && (
        <ReasonDialog title="Mở lại tháng đã chốt" label="Lý do mở lại" confirmLabel="Mở lại" busy={action.busy}
                      onClose={() => setDialog(null)} onSubmit={(reason) => post('/commissions/reopen', { reason })}>
          <p className="text-sm text-slate-600">Hoa hồng sẽ được tính lại theo mức và giao dịch hiện tại. Không mở lại được nếu đã ghi nhận trả hoặc đã chốt lương.</p>
        </ReasonDialog>
      )}
      {dialog?.kind === 'void' && (
        <ReasonDialog title={`Hủy lần chi ${vnd(dialog.payout.amount_vnd)} cho ${dialog.payout.full_name}`} label="Lý do hủy" confirmLabel="Hủy lần chi"
                      busy={action.busy} onClose={() => setDialog(null)}
                      onSubmit={(reason) => action.run(async () => { await api(`/commissions/payouts/${dialog.payout.id}/void`, { method: 'POST', body: { reason } }); done() })} />
      )}
      {dialog?.kind === 'pay' && <PayDialog row={dialog.row} branch={branch} month={month} onClose={() => setDialog(null)} onDone={done} />}
      {dialog?.kind === 'adjust' && <AdjustDialog rows={data.rows} branch={branch} month={month} onClose={() => setDialog(null)} onDone={done} />}
    </div>
  )
}

function Payouts({ data, tz, canPay, onVoid }) {
  const list = data?.payouts || []
  const adjustments = data?.adjustments || []
  if (!list.length && !adjustments.length) return null
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {list.length > 0 && (
        <Card className="overflow-x-auto">
          <h3 className="border-b border-slate-200 px-4 py-2 text-sm font-semibold text-slate-900">Lịch sử thanh toán</h3>
          <table className="w-full text-xs">
            <tbody className="divide-y divide-slate-100">
              {list.map((p) => (
                <tr key={p.id} className={p.voided_at ? 'text-slate-400 line-through' : ''}>
                  <td className="px-3 py-1.5">{p.paid_on?.split('-').reverse().join('/')}</td>
                  <td className="px-3 py-1.5">{p.full_name}</td>
                  <td className="px-3 py-1.5 text-right font-medium">{vnd(p.amount_vnd)}</td>
                  <td className="px-3 py-1.5">{p.method_label}{p.reference ? ` · ${p.reference}` : ''}</td>
                  <td className="px-3 py-1.5 text-slate-500">{p.paid_by}{p.voided_at ? ` · hủy: ${p.void_reason}` : ''}</td>
                  <td className="px-3 py-1.5 text-right">{canPay && !p.voided_at && <button type="button" className="text-rose-600 hover:underline" onClick={() => onVoid(p)}>Hủy</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      {adjustments.length > 0 && (
        <Card className="overflow-x-auto">
          <h3 className="border-b border-slate-200 px-4 py-2 text-sm font-semibold text-slate-900">Điều chỉnh tay trong tháng</h3>
          <table className="w-full text-xs">
            <tbody className="divide-y divide-slate-100">
              {adjustments.map((a) => (
                <tr key={a.id}>
                  <td className="px-3 py-1.5">{fmtDateTime(a.created_at, tz)}</td>
                  <td className="px-3 py-1.5">{a.full_name}{a.role_label ? ` · ${a.role_label}` : ''}</td>
                  <td className={`px-3 py-1.5 text-right font-medium ${a.amount_vnd < 0 ? 'text-rose-700' : ''}`}>{vnd(a.amount_vnd)}</td>
                  <td className="px-3 py-1.5">{a.reason}</td>
                  <td className="px-3 py-1.5 text-slate-500">{a.created_by}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  )
}

function PayDialog({ row, branch, month, onClose, onDone }) {
  const [form, setForm] = useState({ amount: String(row.remaining_vnd), method: 'cash', paid_on: todayIn(branch.timezone), reference: '', note: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await api('/commissions/payouts', { method: 'POST', body: {
        branch_id: branch.id, month, employee_id: row.employee_id, amount_vnd: Number(form.amount.replace(/\D/g, '')),
        method: form.method, paid_on: form.paid_on, reference: form.reference || null, note: form.note || null } })
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={`Ghi nhận trả hoa hồng · ${row.full_name}`} onClose={onClose}
           footer={<><Button onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !Number(form.amount.replace(/\D/g, ''))} onClick={submit}>Ghi nhận</Button></>}>
      {error && <p className="rounded bg-rose-50 px-3 py-2 text-sm text-rose-700">{errorText(error)}</p>}
      <p className="text-sm text-slate-600">Tổng hoa hồng {vnd(row.total_vnd)} · đã trả {vnd(row.paid_vnd)} · còn <b>{vnd(row.remaining_vnd)}</b>.</p>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Số tiền"><input className={inputClass} inputMode="numeric" value={form.amount} onChange={set('amount')} /></Field>
        <Field label="Ngày chi"><input className={inputClass} type="date" value={form.paid_on} onChange={set('paid_on')} /></Field>
      </div>
      <Field label="Hình thức" hint={form.method === 'salary' ? 'Đã trả trong phiếu lương tháng này (cần chốt bảng lương trước).'
        : 'Chi riêng: hệ thống tự ghi một khoản tạm ứng vào bảng lương tháng này để phiếu lương không trả trùng.'}>
        <select className={inputClass} value={form.method} onChange={set('method')}>
          {Object.entries(METHODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Số chứng từ (không bắt buộc)"><input className={inputClass} value={form.reference} onChange={set('reference')} /></Field>
        <Field label="Ghi chú"><input className={inputClass} value={form.note} onChange={set('note')} /></Field>
      </div>
    </Modal>
  )
}

function AdjustDialog({ rows, branch, month, onClose, onDone }) {
  const [form, setForm] = useState({ employee_id: rows[0]?.employee_id || '', sign: '+', amount: '', role: '', reason: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const amount = Number(form.amount.replace(/\D/g, ''))
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      await api('/commissions/adjustments', { method: 'POST', body: {
        branch_id: branch.id, month, employee_id: form.employee_id, amount_vnd: form.sign === '-' ? -amount : amount,
        role: form.role || null, reason: form.reason.trim() } })
      onDone()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title="Điều chỉnh hoa hồng" onClose={onClose}
           footer={<><Button onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !amount || form.reason.trim().length < 3 || !form.employee_id} onClick={submit}>Lưu điều chỉnh</Button></>}>
      {error && <p className="rounded bg-rose-50 px-3 py-2 text-sm text-rose-700">{errorText(error)}</p>}
      <p className="text-sm text-slate-600">Chỉ điều chỉnh trong tháng chưa chốt; mỗi điều chỉnh lưu người làm, thời điểm và lý do.</p>
      <Field label="Nhân viên">
        <select className={inputClass} value={form.employee_id} onChange={set('employee_id')}>
          {rows.map((r) => <option key={r.employee_id} value={r.employee_id}>{r.full_name}{r.code ? ` (${r.code})` : ''}</option>)}
        </select>
      </Field>
      <div className="grid grid-cols-3 gap-3">
        <Field label="Cộng / trừ">
          <select className={inputClass} value={form.sign} onChange={set('sign')}><option value="+">Cộng thêm</option><option value="-">Trừ bớt</option></select>
        </Field>
        <Field label="Số tiền"><input className={inputClass} inputMode="numeric" value={form.amount} onChange={set('amount')} /></Field>
        <Field label="Vai trò">
          <select className={inputClass} value={form.role} onChange={set('role')}>
            <option value="">Không gắn</option>
            {Object.entries(COMMISSION_ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
      </div>
      <Field label="Lý do" hint="Bắt buộc"><textarea className={inputClass} rows={2} value={form.reason} onChange={set('reason')} /></Field>
    </Modal>
  )
}
