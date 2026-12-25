import { can } from '../../lib/labels.js'
import { inputClass } from '../../components/ui.jsx'

const COMMENT_ROLES = ['owner', 'manager', 'receptionist', 'telesale']
export const seesPlans = (me) => ['manage', 'approve', 'review'].some((k) => can(me, `marketing.${k}`))
export const seesComments = (me) => COMMENT_ROLES.includes(me.role) || can(me, 'marketing.manage')
const SOURCE_ROLES = ['owner', 'manager', 'marketing', 'telesale', 'receptionist', 'accountant', 'chief_accountant']
export const seesSources = (me) => SOURCE_ROLES.includes(me.role)
export const seesForms = (me) => can(me, 'customers.edit')
export const canSeeMarketing = (me) => seesPlans(me) || seesComments(me)

export const PLATFORMS = {
  facebook: 'Facebook', tiktok: 'TikTok', youtube: 'YouTube', instagram: 'Instagram', website: 'Website', zalo: 'Zalo', google: 'Google',
  landing_page: 'Trang đăng ký', print: 'Ấn phẩm in',
}
export const KINDS = { article: 'Bài viết', image: 'Hình ảnh', short_video: 'Video ngắn', video: 'Video dài', ad: 'Mẫu quảng cáo', landing_page: 'Trang đăng ký', other: 'Khác' }
export const CONTENT_BADGE = {
  idea: 'bg-slate-100 text-slate-700', in_progress: 'bg-sky-50 text-sky-700', review: 'bg-violet-50 text-violet-700', approval: 'bg-amber-50 text-amber-800',
  approved: 'bg-emerald-50 text-emerald-700', published: 'bg-emerald-50 text-emerald-700', revise: 'bg-rose-50 text-rose-700',
}
export const CAMPAIGN_BADGE = {
  draft: 'bg-slate-100 text-slate-700', pending: 'bg-amber-50 text-amber-800', approved: 'bg-sky-50 text-sky-700', running: 'bg-emerald-50 text-emerald-700',
  done: 'bg-slate-100 text-slate-700', cancelled: 'bg-rose-50 text-rose-700',
}
export const go = (hash) => { window.location.hash = hash }
export const num = (n) => Number(n || 0).toLocaleString('vi-VN')
export const platformText = (list) => list.map((p) => PLATFORMS[p] || p).join(', ')

/** Several platforms, as check boxes. */
export function PlatformPicker({ value, onChange }) {
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium text-slate-700">Kênh</legend>
      <div className="flex flex-wrap gap-x-4 gap-y-1.5">
        {Object.entries(PLATFORMS).map(([key, label]) => (
          <label key={key} className="flex items-center gap-1.5 text-sm">
            <input type="checkbox" checked={value.includes(key)} onChange={(e) => onChange(e.target.checked ? [...value, key] : value.filter((p) => p !== key))} />{label}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

export function PersonSelect({ people, value, onChange, empty = 'Chưa giao', label }) {
  return (
    <select className={inputClass} value={value || ''} aria-label={label} onChange={(e) => onChange(e.target.value || null)}>
      <option value="">{empty}</option>
      {people.map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}</option>)}
    </select>
  )
}

/** A long text of a plan or a script, shown only when it was written. */
export function TextBlock({ label, children }) {
  if (!children) return null
  return <div><dt className="text-xs font-medium text-slate-500">{label}</dt><dd className="mt-0.5 whitespace-pre-wrap text-sm text-slate-800">{children}</dd></div>
}
