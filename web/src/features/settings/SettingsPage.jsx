import AccountsSection from './AccountsSection.jsx'
import BranchesSection from './BranchesSection.jsx'
import BusinessModelsSection from './BusinessModelsSection.jsx'
import CallCenterSection from './CallCenterSection.jsx'
import CareSection from './CareSection.jsx'
import CategoryLeadsSection from './CategoryLeadsSection.jsx'
import ChangesSection from './ChangesSection.jsx'
import PermissionsSection from './PermissionsSection.jsx'
import CustomerAppSection from './CustomerAppSection.jsx'
import ChannelsSection from './ChannelsSection.jsx'
import CommissionSection from './CommissionSection.jsx'
import DailyReportSection from './DailyReportSection.jsx'
import GuidesSection from './GuidesSection.jsx'
import InvoiceSection from './InvoiceSection.jsx'
import RecallSection from './RecallSection.jsx'
import KnowledgeSection from './KnowledgeSection.jsx'
import PackagesSection from './PackagesSection.jsx'
import ResourcesSection from './ResourcesSection.jsx'
import SecuritySection from './SecuritySection.jsx'
import AiSection from './AiSection.jsx'
import ServicesSection from './ServicesSection.jsx'
import ShiftsSection from './ShiftsSection.jsx'
import StaffSection from './StaffSection.jsx'
import TimeClockSection from './TimeClockSection.jsx'
import AutomationSection from '../operations/AutomationSection.jsx'
import SystemSection from '../operations/SystemSection.jsx'
import { canAny } from '../../lib/labels.js'
import { inputClass } from '../../components/ui.jsx'

// Which permissions open a section, and which let the account change something in it. Things everybody may look up
// elsewhere (services, rooms, branches) have a screen here only for whoever arranges them.
const ARRANGES = 'accounts.view'
const ACCESS = {
  branches: [['branches.add', 'branches.edit', 'branches.delete', 'branches.restore', 'companies.add', 'companies.edit'], [ARRANGES]],
  'business-models': [['business_models.configure'], ['business_models.view']],
  services: [['services.add', 'services.edit', 'services.price', 'services.commission', 'services.deactivate', 'services.restore'], [ARRANGES]],
  packages: [['packages.add', 'packages.edit'], [ARRANGES]],
  'customer-app': [['customer_app.configure'], ['customer_app.view']],
  resources: [['resources.add', 'resources.lock', 'resources.unlock'], [ARRANGES]],
  staff: [['staff.add', 'staff.edit', 'staff.title', 'staff.department', 'staff.transfer', 'staff.skills', 'staff.lock', 'teams.add', 'teams.edit', 'teams.assign'], ['staff.view']],
  shifts: [['shifts.add', 'shifts.cancel'], []],
  work: [['category_leads.assign'], ['category_leads.view']],
  'time-clock': [['attendance.configure'], ['attendance.import']],
  commission: [['commissions.configure'], ['commissions.policy_view']],
  care: [['care.configure'], ['care.settings_view']],
  guides: [['guides.edit', 'guides.approve', 'guides.delete'], []],
  recalls: [['recalls.configure'], [ARRANGES]],
  invoices: [['invoices.configure'], [ARRANGES]],
  'daily-report': [['daily_report.configure'], ['daily_report.view']],
  accounts: [['accounts.create', 'accounts.edit', 'accounts.lock', 'accounts.role', 'accounts.password'], ['accounts.view', 'logins.view']],
  permissions: [['permissions.configure'], ['permissions.view']],
  'call-center': [['calls.configure'], ['calls.settings_view']],
  channels: [['channels.configure'], ['channels.view']],
  knowledge: [['knowledge.configure'], [ARRANGES]],
  ai: [['ai.settings'], []],
  automation: [['automation.manage'], ['automation.view']],
  system: [['system.backup'], ['system.view']],
  security: [['security.configure'], ['security.view']],
  changes: [['audit.view'], ['audit.view']],
}
const canChange = (me, s) => canAny(me, ...ACCESS[s.key][0])
const visible = (me, s) => canChange(me, s) || canAny(me, ...ACCESS[s.key][1])
export const canSeeSettings = (me) => SECTIONS.some((s) => visible(me, s))

const SECTIONS = [
  { key: 'branches', label: 'Spa & chi nhánh', hint: 'Công ty, địa chỉ, giờ mở cửa', Component: BranchesSection },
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
  { key: 'care', label: 'Chăm sóc tự động', hint: 'Chia khách, tạo việc, báo quá hạn, chấm điểm', Component: CareSection },
  { key: 'guides', label: 'Kịch bản cuộc gọi', hint: 'Lời thoại, câu hỏi, xử lý từ chối', Component: GuidesSection },
  { key: 'recalls', label: 'Nhắc tái khám', hint: 'Chu kỳ khám định kỳ, tự gửi ZNS', Component: RecallSection },
  { key: 'invoices', label: 'Hóa đơn & thuế', hint: 'Công ty, chữ ký số, thuế suất', Component: InvoiceSection },
  { key: 'daily-report', label: 'Báo cáo hằng ngày', hint: 'Gửi chủ spa qua Zalo mỗi tối', Component: DailyReportSection },
  { key: 'accounts', label: 'Tài khoản đăng nhập', hint: 'Vai trò, khóa, đổi mật khẩu', Component: AccountsSection },
  { key: 'permissions', label: 'Phân quyền', hint: 'Vai trò nào được xem, sửa, xuất gì', Component: PermissionsSection },
  { key: 'call-center', label: 'Tổng đài', hint: 'Telesale: cuộc gọi, ghi âm, chấm điểm', Component: CallCenterSection },
  { key: 'channels', label: 'Kênh chat & ZNS', hint: 'Messenger, Zalo, web chat', Component: ChannelsSection },
  { key: 'knowledge', label: 'Tri thức cho AI', hint: 'Chính sách, chăm sóc sau, ưu đãi', Component: KnowledgeSection },
  { key: 'ai', label: 'Trợ lý AI', hint: 'Khóa AI, bật tắt từng phần, tự gọi điện', Component: AiSection },
  { key: 'automation', label: 'Tự động hóa', hint: 'Tạm dừng, chạy lại, nhật ký', Component: AutomationSection },
  { key: 'system', label: 'Tình trạng hệ thống', hint: 'Sao lưu, kết nối kênh, lỗi', Component: SystemSection },
  { key: 'security', label: 'Truy cập dữ liệu', hint: 'Ai mở dữ liệu khách, cảnh báo', Component: SecuritySection },
  { key: 'changes', label: 'Nhật ký thay đổi', hint: 'Ai đổi gì, lúc nào', Component: ChangesSection },
]

export default function SettingsPage({ me, branch, branches, section, onBranchesChanged }) {
  const sections = SECTIONS.filter((s) => visible(me, s))
  const current = sections.find((s) => s.key === section) || sections[0]
  const { Component } = current
  return (
    <div className="flex h-full flex-col md:flex-row">
      <div className="border-b border-slate-200 bg-white p-3 md:hidden">
        <select className={inputClass} value={current.key} aria-label="Mục cấu hình"
                onChange={(e) => { window.location.hash = `#/settings/${e.target.value}` }}>
          {sections.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
        </select>
      </div>
      <aside className="hidden w-60 shrink-0 md:block overflow-y-auto border-r border-slate-200 bg-white p-3">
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
        <div className="mx-auto max-w-6xl p-3 sm:p-6">
          {!canChange(me, current) && !['system', 'security'].includes(current.key) && (
            <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              Bạn đang xem cấu hình, chưa được cấp quyền sửa mục này. Cần đổi gì hãy báo chủ spa.
            </p>
          )}
          <Component key={`${current.key}:${branch.id}`} me={me} branch={branch} branches={branches}
                     onBranchesChanged={onBranchesChanged} />
        </div>
      </div>
    </div>
  )
}
