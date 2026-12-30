// Everything on screen is in the branch's timezone, whatever the browser's timezone is.

const partsCache = new Map()

function formatter(tz) {
  if (!partsCache.has(tz)) {
    partsCache.set(tz, new Intl.DateTimeFormat('en-CA', {
      timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }))
  }
  return partsCache.get(tz)
}

export function zonedParts(value, tz) {
  const parts = Object.fromEntries(formatter(tz).formatToParts(new Date(value)).map((p) => [p.type, p.value]))
  return { day: `${parts.year}-${parts.month}-${parts.day}`, hour: Number(parts.hour), minute: Number(parts.minute) }
}

export const todayIn = (tz) => zonedParts(Date.now(), tz).day

export function addDays(day, n) {
  const d = new Date(`${day}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + n)
  return d.toISOString().slice(0, 10)
}

/** Minutes from local midnight of `day` (negative before it, above 1440 after it). */
export function minutesInDay(value, day, tz) {
  const p = zonedParts(value, tz)
  const dayDiff = Math.round((Date.parse(`${p.day}T00:00:00Z`) - Date.parse(`${day}T00:00:00Z`)) / 86400000)
  return dayDiff * 1440 + p.hour * 60 + p.minute
}

export const pad = (n) => String(n).padStart(2, '0')
export const hhmm = (minutes) => `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}`

export function fmtTime(value, tz) {
  const p = zonedParts(value, tz)
  return `${pad(p.hour)}:${pad(p.minute)}`
}

export function fmtDateTime(value, tz) {
  const p = zonedParts(value, tz)
  const [y, m, d] = p.day.split('-')
  return `${pad(p.hour)}:${pad(p.minute)} ${d}/${m}/${y}`
}

const WEEKDAYS = ['Chủ Nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy']

export function fmtDay(day) {
  const d = new Date(`${day}T00:00:00Z`)
  const [y, m, dd] = day.split('-')
  return `${WEEKDAYS[d.getUTCDay()]}, ${dd}/${m}/${y}`
}

/** ISO string with the branch's UTC offset for a local day + minutes, e.g. 2026-12-14T09:00:00+07:00. */
export function zonedIso(day, minutes, tz) {
  const guess = Date.parse(`${day}T${hhmm(minutes)}:00Z`)
  const name = new Intl.DateTimeFormat('en-US', { timeZone: tz, timeZoneName: 'longOffset' })
    .formatToParts(new Date(guess)).find((p) => p.type === 'timeZoneName').value
  const offset = name === 'GMT' ? '+00:00' : name.replace('GMT', '')
  return `${day}T${hhmm(minutes)}:00${offset}`
}

/** <input type="datetime-local"> in the branch's time zone, both ways. */
export const toLocalInput = (value, tz) => {
  if (!value) return ''
  const p = zonedParts(value, tz)
  return `${p.day}T${pad(p.hour)}:${pad(p.minute)}`
}
export const fromLocalInput = (text, tz) => {
  if (!text) return null
  const [day, time] = text.split('T')
  const [h, m] = time.split(':').map(Number)
  return zonedIso(day, h * 60 + m, tz)
}

export function relative(value) {
  if (!value) return ''
  const seconds = Math.max(0, (Date.now() - Date.parse(value)) / 1000)
  // "vừa xong" already says when: no "trước" after it.
  if (seconds < 60) return 'vừa xong'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} phút trước`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} giờ trước`
  return `${Math.floor(seconds / 86400)} ngày trước`
}

/** What a service costs in a list to choose from; without a fixed price the desk enters one with each booking. */
export const servicePrice = (s) => (s.price_varies ? 'nhập giá khi đặt' : vnd(s.price_vnd))
export const vnd = (amount) => `${Number(amount || 0).toLocaleString('vi-VN')}đ`
