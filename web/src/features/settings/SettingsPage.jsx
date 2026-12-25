import AccountsSection from './AccountsSection.jsx'
import BranchesSection from './BranchesSection.jsx'
import BusinessModelsSection from './BusinessModelsSection.jsx'
import CallCenterSection from './CallCenterSection.jsx'
import CategoryLeadsSection from './CategoryLeadsSection.jsx'
import ChangesSection from './ChangesSection.jsx'
import PermissionsSection from './PermissionsSection.jsx'
import CustomerAppSection from './CustomerAppSection.jsx'
import ChannelsSection from './ChannelsSection.jsx'
import CommissionSection from './CommissionSection.jsx'
import DailyReportSection from './DailyReportSection.jsx'
import InvoiceSection from './InvoiceSection.jsx'
import RecallSection from './RecallSection.jsx'
import KnowledgeSection from './KnowledgeSection.jsx'
import PackagesSection from './PackagesSection.jsx'
import ResourcesSection from './ResourcesSection.jsx'
import ServicesSection from './ServicesSection.jsx'
import ShiftsSection from './ShiftsSection.jsx'
import StaffSection from './StaffSection.jsx'
import TimeClockSection from './TimeClockSection.jsx'
import AutomationSection from '../operations/AutomationSection.jsx'
import SystemSection from '../operations/SystemSection.jsx'
import { can } from '../../lib/labels.js'
import { canEditSettings, canManageStaff } from './common.jsx'

// Owners and managers open these screens; only the owner can change anything (canEditSettings). Accounting roles
// open only the sections their permissions cover (commission policies, the permission matrix, the change log).
export const SETTINGS_ROLES = ['owner', 'manager']
const ACCOUNTING_SECTIONS = {
  commission: (me) => can(me, 'commissions.configure') || can(me, 'reports.accounting'),
  permissions: (me) => me.role === 'chief_accountant',
  changes: (me) => can(me, 'audit.view'),
}
const visible = (me, s) => (s.key === 'changes' ? can(me, 'audit.view')
  : SETTINGS_ROLES.includes(me.role) || (ACCOUNTING_SECTIONS[s.key]?.(me) ?? false))
// An accountant who only reads commission sees it on the Hoa hồng page; Cấu hình opens for what they can change.
export const canSeeSettings = (me) => SETTINGS_ROLES.includes(me.role) || me.role === 'chief_accountant'
  || can(me, 'commissions.configure') || can(me, 'audit.view')

const SECTIONS = [
  { key: 'branches', label: 'Spa & chi nhánh', hint: 'Tên spa, địa chỉ, hotline', Component: BranchesSection },
  { key: 'business-models', label: 'Mô hình kinh doanh', hint: 'Nha khoa, thẩm mỹ, massage; trường hồ sơ', Component: BusinessModelsSection },
  { key: 'services', label: 'Dịch vụ & bảng giá', hint: 'AI chỉ báo giá theo bảng này', Component: ServicesSection },
  { key: 'packages', label: 'Gói dịch vụ', hint: 'Gói nhiều buổi, combo trị liệu', Component: PackagesSection },
  { key: 'customer-app', label: 'App khách hàng', hint: 'Khách tự đặt lịch, xem gói', Component: CustomerAppSection },
  { key: 'resources', label: 'Phòng & máy', hint: 'Phòng, giường, ghế, máy', Component: ResourcesSection },
  { key: 'staff', label: 'Nhân viên', hint: 'Kỹ năng, chứng chỉ', Component: StaffSection },
  { key: 'shifts', label: 'Xếp ca', hint: 'Lịch làm theo tuần', Component: ShiftsSection },
  { key: 'work', label: 'Phân việc theo hạng mục', hint: 'Trưởng massage, trị liệu, nha khoa…', Component: CategoryLeadsSection },
  { key: 'time-clock', label: 'Máy chấm công', hint: 'Vân tay, khuôn mặt (ZKTeco)', Component: TimeClockSection },
  { key: 'commission', label: 'Hoa hồng', hint: 'Mức theo dịch vụ, theo nhân viên', Component: CommissionSection },
  { key: 'recalls', label: 'Nhắc tái khám', hint: 'Chu kỳ khám định kỳ, tự gửi ZNS', Component: RecallSection },
  { key: 'invoices', label: 'Hóa đơn & thuế', hint: 'Công ty, chữ ký số, thuế suất', Component: InvoiceSection },
  { key: 'daily-report', label: 'Báo cáo hằng ngày', hint: 'Gửi chủ spa qua Zalo mỗi tối', Component: DailyReportSection },
  { key: 'accounts', label: 'Tài khoản đăng nhập', hint: 'Vai trò, khóa, đổi mật khẩu', Component: AccountsSection },
  { key: 'permissions', label: 'Phân quyền', hint: 'Vai trò nào được xem, sửa, xuất gì', Component: PermissionsSection },
  { key: 'call-center', label: 'Tổng đài', hint: 'Telesale: cuộc gọi, ghi âm, chấm điểm', Component: CallCenterSection },
  { key: 'channels', label: 'Kênh chat & ZNS', hint: 'Messenger, Zalo, web chat', Component: ChannelsSection },
  { key: 'knowledge', label: 'Tri thức cho AI', hint: 'Chính sách, chăm sóc sau, ưu đãi', Component: KnowledgeSection },
  { key: 'automation', label: 'Tự động hóa', hint: 'Tạm dừng, chạy lại, nhật ký', Component: AutomationSection },
  { key: 'system', label: 'Tình trạng hệ thống', hint: 'Sao lưu, kết nối kênh, lỗi', Component: SystemSection },
  { key: 'changes', label: 'Nhật ký thay đổi', hint: 'Ai đổi gì, lúc nào', Component: ChangesSection },
]

export default function SettingsPage({ me, branch, branches, section, onBranchesChanged }) {
  const sections = SECTIONS.filter((s) => visible(me, s))
  const current = sections.find((s) => s.key === section) || sections[0]
  const { Component } = current
  return (
    <div className="flex h-full">
      <aside className="w-60 shrink-0 overflow-y-auto border-r border-slate-200 bg-white p-3">
        <nav className="space-y-0.5" aria-label="Mục cấu hình">
          {sections.map((s) => (
            <a
              key={s.key}
              href={`#/settings/${s.key}`}
              aria-current={s.key === current.key ? 'page' : undefined}
              className={`block rounded-lg px-3 py-2 ${s.key === current.key ? 'bg-indigo-50 text-indigo-800' : 'text-slate-700 hover:bg-slate-50'}`}
            >
              <span className="block text-sm font-medium">{s.label}</span>
              <span className="block text-xs text-slate-500">{s.hint}</span>
            </a>
          ))}
        </nav>
      </aside>
      <div className="min-h-0 flex-1 overflow-y-auto bg-slate-50">
        <div className="mx-auto max-w-6xl p-6">
          {!canEditSettings(me) && !(current.key === 'shifts' && me.role === 'manager') && !['automation', 'system'].includes(current.key)
            && !(['staff', 'accounts'].includes(current.key) && canManageStaff(me)) && (
            <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              {current.key === 'commission' && can(me, 'commissions.configure')
                ? 'Bạn được cấu hình chính sách hoa hồng; các mục khác chỉ chủ spa sửa.'
                : 'Bạn đang xem cấu hình. Chỉ chủ spa sửa được (riêng Xếp ca thì quản lý cũng sửa được); cần đổi gì hãy báo chủ spa.'}
            </p>
          )}
          <Component key={`${current.key}:${branch.id}`} me={me} branch={branch} branches={branches}
                     onBranchesChanged={onBranchesChanged} />
        </div>
      </div>
    </div>
  )
}
