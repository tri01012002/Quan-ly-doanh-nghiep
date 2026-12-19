export const RECORD_STATUS = {
  open: { label: 'Mới mở', badge: 'bg-slate-100 text-slate-700' },
  in_treatment: { label: 'Đang điều trị', badge: 'bg-indigo-50 text-indigo-700' },
  follow_up: { label: 'Chờ tái khám', badge: 'bg-sky-50 text-sky-700' },
  closed: { label: 'Đã đóng', badge: 'bg-emerald-50 text-emerald-700' },
}
export const MODEL_BADGE = {
  dental: 'bg-emerald-50 text-emerald-800',
  aesthetic: 'bg-pink-50 text-pink-700',
  therapy: 'bg-amber-50 text-amber-800',
}
export const FOLLOW_UP_STATUS = {
  scheduled: { label: 'Đã hẹn', badge: 'bg-sky-50 text-sky-700' },
  paused: { label: 'Tạm dừng nhắc', badge: 'bg-amber-50 text-amber-800' },
  reminded: { label: 'Đã nhắc', badge: 'bg-indigo-50 text-indigo-700' },
  done: { label: 'Khách đã đến', badge: 'bg-emerald-50 text-emerald-700' },
  cancelled: { label: 'Đã hủy', badge: 'bg-slate-100 text-slate-500' },
}
export const ENTRY_KIND = {
  created: 'Mở hồ sơ', visit: 'Buổi làm', note: 'Ghi chú', fields: 'Sửa thông tin', clinical: 'Chuyên môn',
  status: 'Trạng thái', transfer: 'Chuyển giao', file: 'Tệp', follow_up: 'Tái khám',
}
export const FILE_CATEGORY = {
  xray: 'Phim X-quang', photo_before: 'Ảnh trước', photo_after: 'Ảnh sau', consent: 'Cam kết đã ký',
  prescription: 'Đơn thuốc', other: 'Khác',
}
export const dmy = (day) => (day ? day.split('-').reverse().join('/') : '')
