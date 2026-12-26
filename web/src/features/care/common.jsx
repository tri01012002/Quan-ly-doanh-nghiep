// Same roles as the server (spa/services/care.py WORKERS; guides.py READERS).
import { can } from '../../lib/labels.js'

export const seesGuides = (me) => can(me, 'guides.view')
export const canSeeCare = (me) => can(me, 'care.view')

export const TASK_KINDS = {
  call_back: 'Gọi lại', consult: 'Nhắc tư vấn', confirm_booking: 'Nhắc xác nhận lịch hẹn', after_visit: 'Hỏi thăm sau dịch vụ', other: 'Việc khác',
}
export const RESULTS = [
  ['reached', 'Đã nói chuyện'], ['booked', 'Đã đặt lịch'], ['no_answer', 'Không nghe máy'], ['wrong_number', 'Sai số'],
  ['refused', 'Từ chối dịch vụ'], ['stop', 'Yêu cầu ngừng liên hệ'], ['other', 'Khác'],
]
