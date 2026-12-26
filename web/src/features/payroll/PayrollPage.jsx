import { Fragment, useState } from 'react'

import { api } from '../../lib/api.js'
import { can, DEPARTMENTS } from '../../lib/labels.js'
import { fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import Payslip, { ADJUSTMENTS, hours, monthLabel, PAY_TYPES, TAX_MODES } from './Payslip.jsx'


const shiftMonth = (month, n) => {
  const [y, m] = month.split('-').map(Number)
  const d = new Date(Date.UTC(y, m - 1 + n, 1))
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}`
}
const digits = (text) => {
  const clean = String(text ?? '').replace(/\D/g, '')
  return clean === '' ? 0 : Number(clean)
}

function MoneyInput({ value, onChange, ...props }) {
  return (
    <input {...props} inputMode="numeric" className={inputClass}
           value={value ? Number(value).toLocaleString('vi-VN') : ''} placeholder="0"
           onChange={(e) => onChange(digits(e.target.value))} />
  )
}

export default function PayrollPage({ me, branch, view }) {
  const tabs = [['month', 'Bảng lương tháng'], ['pay', 'Mức lương nhân viên'], ['settings', 'Cài đặt tính lương']]
  const current = tabs.some(([k]) => k === view) ? view : 'month'
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-6">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-2 text-lg font-semibold text-slate-900">Lương</h1>
          {tabs.map(([key, label]) => (
            <a key={key} href={`#/payroll?view=${key}`}
               className={`rounded-lg px-3 py-1 text-sm ${current === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-200'}`}>
              {label}
            </a>
          ))}
        </div>
        {current === 'month' && <MonthView me={me} branch={branch} />}
        {current === 'pay' && <PayView branch={branch} />}
        {current === 'settings' && <SettingsView />}
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ the month

function MonthView({ me, branch }) {
  const [month, setMonth] = useState(() => shiftMonth(todayIn(branch.timezone).slice(0, 7), -1))
  const [open, setOpen] = useState(null)
  const [adding, setAdding] = useState(null) // slip being given a bonus / deduction
  const [data, error, reload] = useLoad(() => api('/payroll', { params: { branch_id: branch.id, month } }), [branch.id, month], LIVE)
  const action = useAction()
  const closed = data?.status === 'closed'

  const go = (n) => { setMonth(shiftMonth(month, n)); setOpen(null) }
  const post = (path, body, question) => action.run(async () => {
    if (question && !window.confirm(question)) return
    await api(path, { method: 'POST', body: { branch_id: branch.id, month, ...body } })
    reload()
  })
  const removeAdjustment = (a) => action.run(async () => {
    if (!window.confirm(`Xóa dòng "${ADJUSTMENTS[a.kind]} ${vnd(a.amount_vnd)}: ${a.note}"?`)) return
    await api(`/payroll/adjustments/${a.id}`, { method: 'DELETE' })
    reload()
  })
  const download = () => {
    const rows = [['Mã', 'Nhân viên', 'Công / giờ', 'Lương theo công', 'Phụ cấp', 'Hoa hồng', 'Thưởng, phụ cấp thêm', 'Tổng thu nhập',
      'BHXH', 'BHYT', 'BHTN', 'Thuế TNCN', 'Khấu trừ', 'Tạm ứng', 'Thực lĩnh', 'Công ty đóng BH', 'Chi phí']]
    for (const s of data.slips) {
      rows.push([s.code, s.full_name, s.terms.pay_type === 'hourly' ? hours(s.worked_minutes) : `${Math.min(s.paid_days, s.standard_days)}/${s.standard_days}`,
        s.base_pay_vnd, s.allowance_vnd, s.commission_vnd, s.bonus_vnd, s.gross_vnd, s.insurance.bhxh, s.insurance.bhyt,
        s.insurance.bhtn, s.tax_vnd, s.deduction_vnd, s.advance_vnd, s.net_vnd, s.employer_insurance_vnd, s.cost_vnd])
    }
    const csv = rows.map((r) => r.map((v) => `"${String(v ?? '').replaceAll('"', '""')}"`).join(',')).join('\r\n')
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([`﻿${csv}`], { type: 'text/csv;charset=utf-8' }))
    link.download = `bang-luong-${branch.name}-${month}.csv`
    link.click()
    URL.revokeObjectURL(link.href)
  }

  const missing = (data?.slips || []).filter((s) => s.warnings.includes('no_pay_terms'))
  const blocker = !data ? null : !data.month_over ? 'Tháng chưa kết thúc'
    : data.commission_status !== 'closed' ? 'Chốt hoa hồng tháng này trước'
      : missing.length ? 'Còn nhân viên chưa có mức lương' : null
  const t = data?.totals

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center rounded-lg border border-slate-300 bg-white">
          <button type="button" className="px-2.5 py-1 text-slate-600 hover:bg-slate-100" onClick={() => go(-1)} aria-label="Tháng trước">‹</button>
          <span className="min-w-32 px-2 text-center text-sm font-medium text-slate-900">{monthLabel(month)}</span>
          <button type="button" className="px-2.5 py-1 text-slate-600 hover:bg-slate-100" onClick={() => go(1)} aria-label="Tháng sau">›</button>
        </div>
        {data && (closed
          ? <Badge className="bg-emerald-100 text-emerald-800">Đã chốt{data.closed_by ? ` · ${data.closed_by}` : ''} · {fmtDateTime(data.closed_at, branch.timezone)}</Badge>
          : <Badge className="bg-amber-100 text-amber-800">Chưa chốt · tính theo số liệu hiện tại</Badge>)}
        <div className="ml-auto flex flex-wrap gap-2">
          {data?.slips.length > 0 && can(me, 'reports.export') && <Button onClick={download}>Tải CSV</Button>}
          {data && !closed && (
            <Button variant="primary" disabled={Boolean(blocker) || action.busy} title={blocker || undefined}
                    onClick={() => post('/payroll/close', {}, `Chốt bảng lương ${monthLabel(month).toLowerCase()}? Sau khi chốt, số liệu không đổi nữa và nhân viên xem được phiếu lương của mình.`)}>
              Chốt bảng lương
            </Button>
          )}
          {closed && !data.expense && (
            <Button variant="success" disabled={action.busy}
                    onClick={() => post('/payroll/expense', { confirm_duplicate: data.manual_salary.length > 0 }, `${data.manual_salary.length ? `Tháng này đã có phiếu chi lương ghi tay (${data.manual_salary.map((v) => v.voucher_no).join(', ')}): ghi thêm thì Lãi lỗ tính lương hai lần. Nếu phiếu ghi tay là chính khoản lương này, bấm Hủy rồi hủy phiếu đó ở Kho & chi trước.\n\n` : ''}Ghi một phiếu chi lương ${vnd(data.expense_amount_vnd)} (chuyển khoản, hôm nay) vào Kho & chi? Số này gồm BHXH công ty đóng, không gồm hoa hồng (đã tính riêng trong Lãi lỗ).`)}>
              Ghi chi phí lương
            </Button>
          )}
          {closed && can(me, 'payroll.reopen') && (
            <Button disabled={action.busy} onClick={() => post('/payroll/reopen', {}, 'Mở lại bảng lương tháng này? Phiếu lương sẽ được tính lại theo số liệu hiện tại.')}>
              Mở lại
            </Button>
          )}
        </div>
      </div>
      <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
      {data && !closed && data.commission_status !== 'closed' && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Hoa hồng {monthLabel(month).toLowerCase()} chưa chốt nên còn có thể thay đổi.{' '}
          <a className="underline" href={`#/commission?month=${month}`}>Mở trang Hoa hồng</a>
        </p>
      )}
      {missing.length > 0 && (
        <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-800">
          Chưa nhập mức lương cho: {missing.map((s) => s.full_name).join(', ')}.{' '}
          <a className="underline" href="#/payroll?view=pay">Nhập mức lương</a>
        </p>
      )}
      {data?.expense && (
        <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          Đã ghi phiếu chi {data.expense.voucher_no}: {vnd(data.expense.amount_vnd)}.
        </p>
      )}

      {data?.manual_salary.length > 0 && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {data.expense ? 'Lương tháng này có thể đang tính hai lần trong Lãi lỗ' : 'Tháng này đã có phiếu chi lương ghi tay'}:{' '}
          {data.manual_salary.map((v) => `${v.voucher_no} ${vnd(v.amount_vnd)} (${v.description})`).join('; ')}.{' '}
          <a className="underline" href="#/stock?view=expenses">Xem ở Kho & chi</a>
        </p>
      )}

      {t && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Tổng thực lĩnh (chuyển cho nhân viên)" value={vnd(t.net_vnd)} strong />
          <Stat label="Bảo hiểm nộp (NV + công ty)" value={vnd(t.insurance_vnd + t.employer_insurance_vnd)} />
          <Stat label="Thuế TNCN khấu trừ" value={vnd(t.tax_vnd)} />
          <Stat label="Tổng chi phí lương" value={vnd(t.cost_vnd)} />
        </div>
      )}

      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <Th>Nhân viên</Th><Th className="text-right">Công</Th><Th className="text-right">Lương + phụ cấp</Th>
              <Th className="text-right">Hoa hồng</Th><Th className="text-right">Thưởng</Th><Th className="text-right">Tổng thu nhập</Th>
              <Th className="text-right">BH (NV)</Th><Th className="text-right">Thuế TNCN</Th><Th className="text-right">Tạm ứng, trừ</Th>
              <Th className="text-right">Thực lĩnh</Th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!data && !error && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {data?.slips.length === 0 && <tr><Td className="text-slate-500">Chưa có nhân viên nào.</Td></tr>}
            {data?.slips.map((s) => {
              const expanded = open === s.employee_id
              return (
                <Fragment key={s.employee_id}>
                  <tr className="cursor-pointer hover:bg-slate-50" aria-expanded={expanded}
                      onClick={() => setOpen(expanded ? null : s.employee_id)}>
                    <Td>
                      <span className="mr-1 inline-block w-3 text-slate-400">{expanded ? '▾' : '▸'}</span>
                      <span className="font-medium text-slate-900">{s.full_name}</span>
                      <span className="ml-2 text-xs text-slate-500">{DEPARTMENTS[s.department] || s.department}</span>
                      {s.warnings.length > 0 && (
                        <Badge className={`ml-2 ${s.warnings.includes('no_pay_terms') ? 'bg-rose-100 text-rose-700' : 'bg-amber-100 text-amber-800'}`}>
                          {s.warnings.includes('no_pay_terms') ? 'chưa có mức lương' : `${s.warnings.length} cần xem`}
                        </Badge>
                      )}
                    </Td>
                    <Td className="text-right">
                      {s.terms.pay_type === 'hourly' ? hours(s.worked_minutes) : s.terms.pay_type === 'none' ? '–' : `${Math.min(s.paid_days, s.standard_days)}/${s.standard_days}`}
                    </Td>
                    <Td className="text-right">{vnd(s.base_pay_vnd + s.allowance_vnd)}</Td>
                    <Td className="text-right">{s.commission_vnd ? vnd(s.commission_vnd) : '–'}</Td>
                    <Td className="text-right">{s.bonus_vnd ? vnd(s.bonus_vnd) : '–'}</Td>
                    <Td className="text-right">{vnd(s.gross_vnd)}</Td>
                    <Td className="text-right">{s.insurance_vnd ? vnd(s.insurance_vnd) : '–'}</Td>
                    <Td className="text-right">{s.tax_vnd ? vnd(s.tax_vnd) : '–'}</Td>
                    <Td className="text-right">{s.deduction_vnd + s.advance_vnd ? vnd(s.deduction_vnd + s.advance_vnd) : '–'}</Td>
                    <Td className={`text-right font-semibold ${s.net_vnd < 0 ? 'text-rose-700' : 'text-slate-900'}`}>{vnd(s.net_vnd)}</Td>
                  </tr>
                  {expanded && (
                    <tr>
                      <td colSpan={10} className="bg-slate-50 px-4 py-3">
                        <Payslip slip={s} showEmployer />
                        {!closed && (
                          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-200 pt-3">
                            <Button onClick={() => setAdding(s)}>+ Thưởng / khấu trừ / tạm ứng</Button>
                            {s.adjustments.map((a) => (
                              <span key={a.id} className="inline-flex items-center gap-1 rounded-md bg-white px-2 py-1 text-xs ring-1 ring-slate-200">
                                {ADJUSTMENTS[a.kind]} {vnd(a.amount_vnd)} · {a.note}
                                <button type="button" className="text-slate-400 hover:text-rose-600" aria-label="Xóa"
                                        onClick={() => removeAdjustment(a)}>✕</button>
                              </span>
                            ))}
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
        Công lấy từ chấm công (ngày có chấm vào), nghỉ phép đã duyệt và ngày lễ trong Cài đặt tính lương. Nghỉ ốm do BHXH trả,
        không tính vào lương. Đi trễ chỉ để theo dõi, không trừ lương (Điều 127 Bộ luật Lao động cấm phạt tiền, cắt lương).
        Chốt bảng lương sau khi đã chốt hoa hồng; tháng đã chốt không đổi khi sửa mức lương hay chấm công.
      </p>
      {adding && <AdjustmentDialog branch={branch} month={month} slip={adding} onClose={() => setAdding(null)}
                                   onSaved={() => { setAdding(null); reload() }} />}
    </>
  )
}

function AdjustmentDialog({ branch, month, slip, onClose, onSaved }) {
  const [kind, setKind] = useState('bonus')
  const [amount, setAmount] = useState(0)
  const [note, setNote] = useState('')
  const action = useAction()
  const save = () => action.run(async () => {
    await api('/payroll/adjustments', {
      method: 'POST', body: { branch_id: branch.id, month, employee_id: slip.employee_id, kind, amount_vnd: amount, note },
    })
    onSaved()
  })
  return (
    <Modal title={`${slip.full_name} · ${monthLabel(month)}`} onClose={onClose}
           footer={<><Button onClick={onClose}>Hủy</Button><Button variant="primary" disabled={action.busy || !amount || !note.trim()} onClick={save}>Thêm</Button></>}>
      <ErrorBanner error={action.error} />
      <Field label="Loại">
        <select className={inputClass} value={kind} onChange={(e) => setKind(e.target.value)}>
          {Object.entries(ADJUSTMENTS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </Field>
      <Field label="Số tiền" hint={['bonus', 'allowance'].includes(kind) ? 'Cộng vào thu nhập chịu thuế.' : 'Trừ vào thực lĩnh, sau thuế.'}>
        <MoneyInput value={amount} onChange={setAmount} aria-label="Số tiền" />
      </Field>
      <Field label="Ghi chú" hint={kind === 'deduction' ? 'Chỉ khấu trừ bồi thường thiệt hại có biên bản (Điều 129), tối đa 30% lương tháng; không dùng để phạt.' : undefined}>
        <input className={inputClass} value={note} maxLength={300} onChange={(e) => setNote(e.target.value)}
               placeholder={{ bonus: 'Thưởng doanh số, khách khen…', allowance: 'Phụ cấp đi lại tháng này…', deduction: 'Bồi thường làm hỏng máy…', advance: 'Tạm ứng ngày 10' }[kind]} />
      </Field>
    </Modal>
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

// ------------------------------------------------------------------ pay terms

function PayView({ branch }) {
  const [editing, setEditing] = useState(null)
  const [rows, error, reload] = useLoad(() => api('/payroll/pay', { params: { branch_id: branch.id } }), [branch.id])
  return (
    <>
      <ErrorBanner error={error} />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50">
            <tr>
              <Th>Nhân viên</Th><Th>Cách trả</Th><Th className="text-right">Mức lương</Th><Th className="text-right">Phụ cấp / tháng</Th>
              <Th className="text-right">Lương đóng BHXH</Th><Th>Thuế TNCN</Th><Th className="text-right">Người phụ thuộc</Th><Th />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {!rows && !error && <tr><Td className="text-slate-500">Đang tải…</Td></tr>}
            {rows?.map((r) => (
              <tr key={r.employee_id}>
                <Td>
                  <span className="font-medium text-slate-900">{r.full_name}</span>
                  <span className="ml-2 text-xs text-slate-500">{DEPARTMENTS[r.department] || r.department}</span>
                </Td>
                <Td>{r.missing ? <Badge className="bg-rose-100 text-rose-700">Chưa nhập</Badge> : PAY_TYPES[r.pay_type]}</Td>
                <Td className="text-right">
                  {r.missing ? '–' : r.pay_type === 'monthly' ? vnd(r.base_salary_vnd) : r.pay_type === 'hourly' ? `${vnd(r.hourly_rate_vnd)}/giờ` : '–'}
                </Td>
                <Td className="text-right">{r.allowance_vnd ? vnd(r.allowance_vnd) : '–'}</Td>
                <Td className="text-right">{r.insurance_salary_vnd ? vnd(r.insurance_salary_vnd) : 'Không đóng'}</Td>
                <Td>{TAX_MODES[r.tax_mode]}</Td>
                <Td className="text-right">{r.tax_mode === 'progressive' ? r.dependents : '–'}</Td>
                <Td className="text-right"><Button onClick={() => setEditing(r)}>Sửa</Button></Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <p className="text-xs text-slate-500">
        Mức lương chỉ chủ spa và kế toán thấy. Đổi mức lương áp dụng cho các tháng chưa chốt; mọi lần đổi ghi vào Nhật ký thay đổi
        (chỉ chủ spa xem được).
      </p>
      {editing && <PayDialog row={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />}
    </>
  )
}

function PayDialog({ row, onClose, onSaved }) {
  const [form, setForm] = useState(() => ({
    pay_type: row.missing ? 'monthly' : row.pay_type, base_salary_vnd: row.base_salary_vnd, hourly_rate_vnd: row.hourly_rate_vnd,
    allowance_vnd: row.allowance_vnd, insurance_salary_vnd: row.insurance_salary_vnd, tax_mode: row.tax_mode, dependents: row.dependents,
  }))
  const action = useAction()
  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }))
  const save = () => action.run(async () => {
    await api(`/payroll/pay/${row.employee_id}`, { method: 'PUT', body: form })
    onSaved()
  })
  return (
    <Modal title={`Mức lương · ${row.full_name}`} onClose={onClose}
           footer={<><Button onClick={onClose}>Hủy</Button><Button variant="primary" disabled={action.busy} onClick={save}>Lưu</Button></>}>
      <ErrorBanner error={action.error} />
      <Field label="Cách trả lương">
        <select className={inputClass} value={form.pay_type} onChange={(e) => set('pay_type')(e.target.value)}>
          {Object.entries(PAY_TYPES).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </Field>
      {form.pay_type === 'monthly' && (
        <Field label="Lương tháng (đủ công)" hint="Chia theo số công chuẩn trong Cài đặt tính lương.">
          <MoneyInput value={form.base_salary_vnd} onChange={set('base_salary_vnd')} aria-label="Lương tháng" />
        </Field>
      )}
      {form.pay_type === 'hourly' && (
        <Field label="Lương một giờ" hint="Nhân với số giờ chấm vào – chấm ra.">
          <MoneyInput value={form.hourly_rate_vnd} onChange={set('hourly_rate_vnd')} aria-label="Lương một giờ" />
        </Field>
      )}
      {form.pay_type !== 'none' && (
        <Field label="Phụ cấp cố định mỗi tháng" hint="Ăn trưa, điện thoại, đi lại… Trả đủ khi trong tháng có đi làm hoặc nghỉ có lương.">
          <MoneyInput value={form.allowance_vnd} onChange={set('allowance_vnd')} aria-label="Phụ cấp" />
        </Field>
      )}
      <Field label="Lương đóng BHXH" hint="Để 0 nếu không đóng (thời vụ dưới 1 tháng, cộng tác viên). Không thấp hơn lương tối thiểu vùng.">
        <MoneyInput value={form.insurance_salary_vnd} onChange={set('insurance_salary_vnd')} aria-label="Lương đóng BHXH" />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Thuế TNCN">
          <select className={inputClass} value={form.tax_mode} onChange={(e) => set('tax_mode')(e.target.value)}>
            {Object.entries(TAX_MODES).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </Field>
        {form.tax_mode === 'progressive' && (
          <Field label="Người phụ thuộc" hint="Đã đăng ký với cơ quan thuế.">
            <input type="number" min={0} max={20} className={inputClass} value={form.dependents}
                   onChange={(e) => set('dependents')(Number(e.target.value) || 0)} />
          </Field>
        )}
      </div>
    </Modal>
  )
}

// ------------------------------------------------------------------ settings

const SETTING_FIELDS = [
  ['personal_deduction_vnd', 'Giảm trừ bản thân / tháng', 'Luật Thuế TNCN 2025: 15.500.000đ.'],
  ['dependent_deduction_vnd', 'Giảm trừ mỗi người phụ thuộc / tháng', '6.200.000đ.'],
  ['insurance_cap_vnd', 'Mức tối đa đóng BHXH, BHYT', '20 lần lương cơ sở: 50.600.000đ từ 1/7/2026.'],
  ['unemployment_cap_vnd', 'Mức tối đa đóng BHTN', '20 lần lương tối thiểu vùng: 106.200.000đ ở vùng I (2026).'],
  ['flat_tax_threshold_vnd', 'Khấu trừ 10% khi thu nhập tháng từ', 'Áp dụng cho thời vụ, cộng tác viên: 2.000.000đ.'],
]

function SettingsView() {
  const [data, error, reload] = useLoad(() => api('/payroll/settings'), [])
  const [form, setForm] = useState(null)
  const action = useAction()
  const [saved, setSaved] = useState(false)
  const values = form || (data && { ...data, holidays: data.holidays.join('\n') })
  const set = (key) => (value) => { setSaved(false); setForm({ ...values, [key]: value }) }
  const save = () => action.run(async () => {
    const holidays = values.holidays.split(/[\s,;]+/).map((d) => d.trim()).filter(Boolean)
    await api('/payroll/settings', { method: 'PUT', body: { ...values, holidays } })
    setForm(null)
    setSaved(true)
    reload()
  })
  if (!values) return <ErrorBanner error={error} />
  return (
    <Card className="space-y-4 p-5">
      <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Số công chuẩn mỗi tháng" hint="Lương tháng chia cho số này. Thường 26. Tháng nào đã nhập số riêng ở Bảng công thì tính theo số đó.">
          <input type="number" min={20} max={27} className={inputClass} value={values.standard_workdays}
                 onChange={(e) => set('standard_workdays')(Number(e.target.value))} />
        </Field>
        <Field label="Số giờ một ngày (lương theo giờ)" hint="Trả cho ngày phép, ngày lễ của người làm theo giờ.">
          <input type="number" min={1} max={10} className={inputClass} value={values.hours_per_day}
                 onChange={(e) => set('hours_per_day')(Number(e.target.value))} />
        </Field>
        {SETTING_FIELDS.map(([key, label, hint]) => (
          <Field key={key} label={label} hint={hint}>
            <MoneyInput value={values[key]} onChange={set(key)} aria-label={label} />
          </Field>
        ))}
      </div>
      <Field label="Ngày lễ, Tết có hưởng lương" hint="Mỗi dòng một ngày, dạng 2027-01-01. Ngày lễ trả đủ lương dù không đi làm (Điều 112).">
        <textarea rows={5} className={`${inputClass} font-mono`} value={values.holidays} onChange={(e) => set('holidays')(e.target.value)} />
      </Field>
      <div className="flex items-center gap-3">
        <Button variant="primary" disabled={action.busy || !form} onClick={save}>Lưu</Button>
        {saved && <span className="text-sm text-emerald-700">Đã lưu.</span>}
      </div>
      <p className="text-xs text-slate-500">
        Tỷ lệ đóng: người lao động 10,5% (BHXH 8%, BHYT 1,5%, BHTN 1%), công ty 21,5% (BHXH và tai nạn lao động 17,5%, BHYT 3%,
        BHTN 1%). Thuế lũy tiến 5 bậc: 5%, 10%, 20%, 30%, 35%. Các mức trên thay đổi theo văn bản mới: nên đối chiếu với kế toán
        trước khi chốt lương. Phụ cấp ăn trưa và các khoản được miễn thuế đang được tính như thu nhập chịu thuế.
      </p>
    </Card>
  )
}
