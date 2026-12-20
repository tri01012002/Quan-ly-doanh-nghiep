// Who does what with e-invoices (the server checks the same lists).
export const INVOICE_ROLES = ['owner', 'manager', 'accountant', 'chief_accountant', 'receptionist']
export const CORRECTOR_ROLES = ['owner', 'manager', 'accountant', 'chief_accountant']
export const TAX_ROLES = ['owner', 'manager', 'accountant', 'chief_accountant']

export const VAT_RATES = {
  KCT: 'Không chịu thuế (KCT)',
  KKKNT: 'Không kê khai, nộp thuế (KKKNT)',
  0: '0%',
  5: '5%',
  8: '8%',
  10: '10%',
}
export const rateText = (rate) => (/^\d+$/.test(rate) ? `${rate}%` : rate)

export const STATUS = {
  draft: { label: 'Đang soạn', badge: 'bg-slate-100 text-slate-700' },
  signed: { label: 'Đã ký, chờ mã', badge: 'bg-amber-50 text-amber-800' },
  sent: { label: 'Đã gửi, chờ mã', badge: 'bg-amber-50 text-amber-800' },
  coded: { label: 'Có mã CQT', badge: 'bg-emerald-50 text-emerald-700' },
  rejected: { label: 'CQT từ chối', badge: 'bg-rose-50 text-rose-700' },
  replaced: { label: 'Đã bị thay thế', badge: 'bg-slate-100 text-slate-500 line-through' },
}
export const ISSUED = ['signed', 'sent', 'coded']
export const STATUS_FILTERS = [
  ['', 'Tất cả'], ['draft', 'Đang soạn'], ['waiting', 'Chờ mã / bị từ chối'], ['coded', 'Có mã CQT'], ['replaced', 'Đã bị thay thế'],
]

export const thisMonth = (today) => today.slice(0, 7)
