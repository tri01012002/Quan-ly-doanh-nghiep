import { apiText, saveText } from '../../lib/api.js'
import { addDays, vnd } from '../../lib/time.js'

// Same roles as the server (spa/services/reports.py REPORT_ROLES).
export const DASHBOARD_ROLES = ['owner', 'manager', 'marketing', 'accountant', 'chief_accountant']
export const canSeeDashboard = (me) => DASHBOARD_ROLES.includes(me.role)
const CRM = ['owner', 'manager', 'receptionist', 'telesale', 'marketing', 'doctor']

/** The customer's page this account can open. */
export const customerHref = (me, id) => `#/${CRM.includes(me.role) ? 'crm' : 'customers'}/${id}`

export const pctText = (v) => (v == null ? '–' : `${String(v).replace('.', ',')}%`)
export const count = (v) => (v == null ? '–' : Number(v).toLocaleString('vi-VN'))
export const metricText = (unit, value) => (value == null ? '–' : unit === 'vnd' ? vnd(value) : unit === 'pct' ? pctText(value) : count(value))

export const dayText = (day) => (day ? day.split('-').reverse().join('/') : '')
const monthStart = (day) => `${day.slice(0, 7)}-01`

/** [key, label, start, end] for a day in the branch's time zone. */
export function presets(today) {
  const lastMonthEnd = addDays(monthStart(today), -1)
  const [y, m] = today.split('-').map(Number)
  const quarter = `${y}-${String(3 * Math.floor((m - 1) / 3) + 1).padStart(2, '0')}-01`
  const monday = addDays(today, -((new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7))
  return [
    ['today', 'Hôm nay', today, today], ['week', 'Tuần này', monday, today], ['month', 'Tháng này', monthStart(today), today],
    ['last_month', 'Tháng trước', monthStart(lastMonthEnd), lastMonthEnd], ['quarter', 'Quý này', quarter, today],
    ['year', 'Năm nay', `${y}-01-01`, today],
  ]
}

export const daysBetween = (start, end) => Math.round((Date.parse(end) - Date.parse(start)) / 86400000) + 1

export async function downloadCsv(view, params) {
  const query = new URLSearchParams(Object.entries({ ...params, view }).filter(([, v]) => v))
  saveText(await apiText(`/dashboard/export?${query}`), `dieu-hanh-${view.replace(':', '-')}-${params.start}-${params.end}.csv`, 'text/csv;charset=utf-8')
}
