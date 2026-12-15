// API of the customers' app. Its own token (never the staff one), its own storage keys.
import { ApiError } from '../lib/api.js'

const TOKEN_KEY = 'spa.customer.token'
const SPA_KEY = 'spa.customer.spa'

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

/** The spa this app belongs to: ?spa=<id> in the link given by the spa (QR at the desk), remembered after. */
export function spaId() {
  const fromLink = new URLSearchParams(window.location.search).get('spa')
  if (fromLink) localStorage.setItem(SPA_KEY, fromLink)
  return fromLink || localStorage.getItem(SPA_KEY)
}

export async function call(path, { method = 'GET', body, params, token } = {}) {
  const url = new URL(`/api/v1${path}`, window.location.origin)
  for (const [k, v] of Object.entries(params || {})) if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v)
  const headers = {}
  const bearer = token || getToken()
  if (bearer) headers.Authorization = `Bearer ${bearer}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  let res
  try {
    res = await fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  } catch {
    throw new ApiError(0, 'network', 'Không có mạng, thử lại sau')
  }
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (res.status === 401 && bearer && !token) {
    clearToken()
    window.dispatchEvent(new Event('app:logout'))
  }
  if (!res.ok) {
    const err = data?.error
    throw new ApiError(res.status, err?.code || `http_${res.status}`, err?.message || res.statusText, err?.details)
  }
  return data
}

const MESSAGES = {
  network: 'Không có mạng, thử lại sau',
  app_disabled: 'Spa chưa mở đặt lịch qua app',
  spa_not_found: 'Không tìm thấy spa. Hãy mở lại đường link spa gửi cho bạn',
  invalid_phone: 'Số điện thoại chưa đúng',
  otp_rate_limited: 'Bạn đã yêu cầu nhiều mã quá, thử lại sau ít phút',
  otp_wrong: 'Mã chưa đúng',
  otp_expired: 'Mã đã hết hạn hoặc nhập sai quá nhiều lần, hãy lấy mã mới',
  sms_not_configured: 'Spa chưa cài gửi SMS, vui lòng gọi spa',
  sms_failed: 'Chưa gửi được SMS, thử lại sau một phút',
  consent_required: 'Bạn cần đồng ý điều khoản để dùng app',
  too_many_upcoming: 'Bạn đang có nhiều lịch hẹn chưa tới, hãy hủy bớt hoặc gọi spa',
  too_late_to_change: 'Đã quá hạn hủy/đổi trên app, vui lòng gọi spa',
  customer_busy: 'Bạn đã có lịch khác trùng giờ này',
  employee_busy: 'Giờ này vừa có người đặt, hãy chọn giờ khác',
  resource_unavailable: 'Giờ này vừa hết phòng, hãy chọn giờ khác',
  employee_not_on_shift: 'Giờ này không còn nhân viên, hãy chọn giờ khác',
  start_too_soon: 'Giờ này đã qua, hãy chọn giờ khác',
  start_too_far: 'Chỉ đặt được trong vòng 90 ngày tới',
  session_ended: 'Phiên đăng nhập đã hết, hãy đăng nhập lại',
}

export function errorText(e) {
  if (e?.code === 'otp_wrong' && e.details?.attempts_left !== undefined) return `Mã chưa đúng, còn ${e.details.attempts_left} lần thử`
  if (e?.code === 'too_late_to_change' && e.details?.hours !== undefined) return `Chỉ hủy/đổi trên app trước giờ hẹn ${e.details.hours} tiếng. Vui lòng gọi spa`
  return MESSAGES[e?.code] || e?.message || 'Có lỗi, thử lại sau'
}
