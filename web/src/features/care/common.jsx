// Same roles as the server (spa/services/care.py WORKERS; guides.py READERS).
export const CARE_ROLES = ['owner', 'manager', 'receptionist', 'telesale', 'doctor', 'marketing']
export const GUIDE_ROLES = [...CARE_ROLES, 'technician', 'assistant']
export const canSeeCare = (me) => CARE_ROLES.includes(me.role)

export const TASK_KINDS = {
  call_back: 'Gọi lại', consult: 'Nhắc tư vấn', confirm_booking: 'Nhắc xác nhận lịch hẹn', after_visit: 'Hỏi thăm sau dịch vụ', other: 'Việc khác',
}
export const RESULTS = [
  ['reached', 'Đã nói chuyện'], ['booked', 'Đã đặt lịch'], ['no_answer', 'Không nghe máy'], ['wrong_number', 'Sai số'],
  ['refused', 'Từ chối dịch vụ'], ['stop', 'Yêu cầu ngừng liên hệ'], ['other', 'Khác'],
]
