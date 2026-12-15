import { vnd } from '../../lib/time.js'

export const PAY_TYPES = { monthly: 'Lương tháng', hourly: 'Theo giờ', none: 'Không lương (chỉ hoa hồng)' }
export const TAX_MODES = {
  progressive: 'Lũy tiến (HĐ từ 3 tháng)',
  flat10: 'Khấu trừ 10% (thời vụ, CTV)',
  none: 'Không khấu trừ (có cam kết 08)',
}
export const ADJUSTMENTS = { bonus: 'Thưởng', allowance: 'Phụ cấp thêm', deduction: 'Khấu trừ', advance: 'Tạm ứng' }
export const WARNINGS = {
  no_pay_terms: 'Chưa nhập mức lương',
  extra_days: 'Ngày công vượt chuẩn: lương tính đủ tháng, phần làm thêm cần trả thêm (nhập vào Thưởng)',
  no_insurance_long_leave: 'Nghỉ ốm / không lương từ 14 ngày: không đóng BHXH tháng này',
  net_negative: 'Thực lĩnh âm: tạm ứng / khấu trừ lớn hơn lương',
  missing_checkout: 'Có lần quên chấm ra: giờ của lần đó chưa được tính',
  holiday_worked: 'Có đi làm ngày lễ: phải trả thêm ít nhất 300% lương ngày đó (Điều 98), nhập vào Thưởng',
}
export const monthLabel = (month) => `Tháng ${month.slice(5)}/${month.slice(0, 4)}`
export const hours = (minutes) => `${Math.round((minutes / 60) * 10) / 10} giờ`

function Row({ label, value, minus, strong, hint }) {
  return (
    <div className={`flex items-baseline justify-between gap-3 py-1 ${strong ? 'font-semibold text-slate-900' : 'text-slate-700'}`}>
      <span>{label}{hint && <span className="ml-1 text-xs font-normal text-slate-400">{hint}</span>}</span>
      <span className="tabular-nums">{minus && value ? '−' : ''}{vnd(value)}</span>
    </div>
  )
}

/** One payslip: days, what was earned, what was taken off, net pay. */
export default function Payslip({ slip, showEmployer = false }) {
  const t = slip.terms
  const days = slip.terms.pay_type === 'hourly'
    ? `${hours(slip.worked_minutes)} · ${slip.worked_days} ngày đi làm`
    : `${Math.min(slip.paid_days, slip.standard_days)}/${slip.standard_days} công`
  const off = [
    slip.paid_leave_days && `${slip.paid_leave_days} ngày phép có lương`,
    slip.holiday_days && `${slip.holiday_days} ngày lễ`,
    slip.sick_days && `${slip.sick_days} ngày ốm (BHXH trả)`,
    slip.unpaid_days && `${slip.unpaid_days} ngày không lương`,
  ].filter(Boolean)
  const ins = slip.insurance
  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
        <span>{PAY_TYPES[t.pay_type]}{t.pay_type === 'monthly' && ` ${vnd(t.base_salary_vnd)}`}{t.pay_type === 'hourly' && ` ${vnd(t.hourly_rate_vnd)}/giờ`}</span>
        <span>{days}</span>
        {off.length > 0 && <span>{off.join(' · ')}</span>}
        {slip.late_minutes > 0 && <span title="Không trừ lương: luật cấm phạt tiền, cắt lương (Điều 127)">Đi trễ {slip.late_minutes} phút (không trừ lương)</span>}
      </div>
      {slip.warnings.length > 0 && (
        <ul className="space-y-1">
          {slip.warnings.map((w) => <li key={w} className="rounded-md bg-amber-50 px-2 py-1 text-xs text-amber-800">{WARNINGS[w] || w}</li>)}
        </ul>
      )}
      <div className="grid gap-6 md:grid-cols-2">
        <div className="divide-y divide-slate-100">
          <div className="pb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Thu nhập</div>
          <Row label="Lương theo công" value={slip.base_pay_vnd} />
          {slip.allowance_vnd > 0 && <Row label="Phụ cấp cố định" value={slip.allowance_vnd} />}
          {slip.commission_vnd > 0 && <Row label="Hoa hồng" value={slip.commission_vnd} />}
          {slip.adjustments.filter((a) => ['bonus', 'allowance'].includes(a.kind)).map((a) => (
            <Row key={a.id} label={ADJUSTMENTS[a.kind]} hint={a.note} value={a.amount_vnd} />
          ))}
          <Row label="Tổng thu nhập" value={slip.gross_vnd} strong />
        </div>
        <div className="divide-y divide-slate-100">
          <div className="pb-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Khấu trừ</div>
          {slip.insurance_vnd > 0 ? (
            <>
              <Row label="BHXH 8%" value={ins.bhxh} minus />
              <Row label="BHYT 1,5%" value={ins.bhyt} minus />
              <Row label="BHTN 1%" value={ins.bhtn} minus />
            </>
          ) : <div className="py-1 text-slate-400">Không đóng bảo hiểm tháng này</div>}
          <Row label="Thuế TNCN" value={slip.tax_vnd} minus
               hint={t.tax_mode === 'progressive' ? `giảm trừ gia cảnh ${vnd(slip.family_deduction_vnd)}${t.dependents ? `, ${t.dependents} người phụ thuộc` : ''}` : TAX_MODES[t.tax_mode]} />
          {slip.adjustments.filter((a) => ['deduction', 'advance'].includes(a.kind)).map((a) => (
            <Row key={a.id} label={ADJUSTMENTS[a.kind]} hint={a.note} value={a.amount_vnd} minus />
          ))}
          <div className="flex items-baseline justify-between gap-3 pt-2 text-base font-semibold text-indigo-700">
            <span>Thực lĩnh</span><span className="tabular-nums">{vnd(slip.net_vnd)}</span>
          </div>
        </div>
      </div>
      {showEmployer && slip.employer_insurance_vnd > 0 && (
        <p className="text-xs text-slate-500">
          Công ty đóng thêm: BHXH {vnd(slip.employer_insurance.bhxh)}, BHYT {vnd(slip.employer_insurance.bhyt)},
          BHTN {vnd(slip.employer_insurance.bhtn)}. Chi phí cho người này: {vnd(slip.cost_vnd)}.
        </p>
      )}
    </div>
  )
}
