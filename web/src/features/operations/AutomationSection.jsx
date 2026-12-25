import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, ROLES } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, SectionHeader, Td, Th, Toggle, useAction, useLoad } from '../settings/common.jsx'

const MANUAL = ['booking_reminders', 'follow_ups', 'recalls', 'feedback', 'lead_assign', 'callback_alert', 'auto_invoices', 'accounting_sync']
const STATUS = {
  done: ['Đã xử lý', 'bg-emerald-50 text-emerald-700'], sent: ['Đã gửi', 'bg-emerald-50 text-emerald-700'],
  skipped: ['Bỏ qua', 'bg-slate-100 text-slate-600'], pending: ['Đang chờ', 'bg-amber-50 text-amber-800'],
  failed: ['Lỗi', 'bg-rose-50 text-rose-700'],
}
const REASONS = {
  zns_not_configured: 'Chưa có mẫu ZNS', do_not_contact: 'Khách yêu cầu không liên hệ', booking_changed: 'Lịch đã đổi hoặc hủy',
  public_url_not_set: 'Chưa có địa chỉ công khai của hệ thống',
}
const LANGS = { en: 'Tiếng Anh', ko: 'Tiếng Hàn', ja: 'Tiếng Nhật', zh: 'Tiếng Trung' }

export default function AutomationSection({ me, branch }) {
  const [data, error, reload] = useLoad(() => api('/automations'), [])
  const [filter, setFilter] = useState({ key: '', status: '' })
  const [log, logError, reloadLog] = useLoad(() => api('/automation-log', { params: filter }), [filter.key, filter.status])
  const [dialog, setDialog] = useState(null)
  const [notice, setNotice] = useState(null)
  const { busy, error: actError, setError, run } = useAction()
  const editable = can(me, 'automation.manage')
  const refresh = () => { reload(); reloadLog() }
  const patch = (rule, body) => run(async () => { await api(`/automations/${rule.key}`, { method: 'PATCH', body }); setDialog(null); refresh() })
  const start = (rule) => run(async () => { setNotice((await api(`/automations/${rule.key}/run`, { method: 'POST' })).message); refresh() })
  const retry = (row) => run(async () => { await api(`/automation-log/messages/${row.id}/retry`, { method: 'POST' }); reloadLog() })

  return (
    <>
      <SectionHeader title="Tự động hóa"
        description="Mọi việc hệ thống tự làm. Tạm dừng thì không phát sinh gì mới và tin đang chờ được giữ lại; bật lại thì việc còn kịp sẽ chạy tiếp, mỗi việc chỉ một lần." />
      <ErrorBanner error={error || actError} onClose={actError ? () => setError(null) : undefined} />
      {notice && <p role="status" className="mb-3 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{notice}</p>}
      <Card className="divide-y divide-slate-100">
        {(data?.rules || []).map((r) => {
          const m = r.messages
          return (
            <div key={r.key} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
              <Toggle checked={r.enabled} disabled={!editable || busy} label={r.enabled ? 'Đang chạy' : 'Tạm dừng'}
                      onChange={(on) => (on ? patch(r, { enabled: true }) : setDialog({ type: 'pause', rule: r }))} />
              <div className="min-w-0 flex-1 basis-72">
                <div className="font-medium text-slate-900">{r.label}</div>
                <div className="text-xs text-slate-500">{r.hint}</div>
                {r.left_to_care && <div className="text-xs text-sky-800">Đang do <a className="underline" href="#/settings/care">Chăm sóc tự động</a> làm thay.</div>}
                {!r.enabled && r.pause_reason && <div className="text-xs text-amber-800">Lý do dừng: {r.pause_reason}{r.changed_by && ` (${r.changed_by})`}</div>}
              </div>
              <div className="text-right text-xs text-slate-600">
                {m && <div>{m.sent} đã gửi · {m.pending} đang chờ{m.failed > 0 && <span className="text-rose-700"> · {m.failed} lỗi</span>}</div>}
                {r.runs && <div>{r.runs.done} đã xử lý{r.runs.failed > 0 && <span className="text-rose-700"> · {r.runs.failed} lỗi</span>}</div>}
                {!m && !r.runs && <div className="text-slate-400">7 ngày qua chưa có gì</div>}
              </div>
              {editable && (
                <div className="flex gap-2">
                  {['lead_assign', 'callback_alert'].includes(r.key) && <Button onClick={() => setDialog({ type: 'config', rule: r })}>Quy tắc</Button>}
                  {MANUAL.includes(r.key) && <Button disabled={busy || !r.enabled || r.left_to_care} onClick={() => start(r)}>Chạy ngay</Button>}
                </div>
              )}
            </div>
          )
        })}
      </Card>

      <div className="mb-2 mt-6 flex flex-wrap items-center gap-2">
        <h2 className="mr-auto text-sm font-semibold text-slate-900">Nhật ký chạy</h2>
        <div className="w-56"><select className={inputClass} value={filter.key} onChange={(e) => setFilter({ ...filter, key: e.target.value })} aria-label="Quy trình">
          <option value="">Mọi quy trình</option>{(data?.rules || []).map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}
        </select></div>
        <div className="w-40"><select className={inputClass} value={filter.status} onChange={(e) => setFilter({ ...filter, status: e.target.value })} aria-label="Kết quả">
          <option value="">Mọi kết quả</option><option value="done">Đã xử lý</option><option value="pending">Đang chờ</option><option value="skipped">Bỏ qua</option><option value="failed">Lỗi</option>
        </select></div>
      </div>
      <ErrorBanner error={logError} />
      <Card className="overflow-x-auto">
        {log?.length === 0 ? <p className="p-4 text-sm text-slate-500">Chưa có gì trong nhật ký.</p> : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50"><tr><Th>Lúc</Th><Th>Quy trình</Th><Th>Khách</Th><Th>Kết quả</Th><Th>Chi tiết</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {(log || []).map((r) => (
                <tr key={r.id}>
                  <Td className="whitespace-nowrap tabular-nums">{fmtDateTime(r.at, branch.timezone)}</Td>
                  <Td>{r.label}</Td>
                  <Td>{r.customer_name || '—'}</Td>
                  <Td><Badge className={STATUS[r.status]?.[1]}>{STATUS[r.status]?.[0] || r.status}</Badge></Td>
                  <Td className="text-slate-600">{REASONS[r.detail] || r.detail}{r.attempts > 1 && ` (đã thử ${r.attempts} lần)`}</Td>
                  <Td className="text-right">{r.type === 'message' && r.status === 'failed' && editable && <Button className="!py-0.5 text-xs" disabled={busy} onClick={() => retry(r)}>Gửi lại</Button>}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      {dialog?.type === 'pause' && <PauseDialog rule={dialog.rule} busy={busy} onClose={() => setDialog(null)} onPause={(reason) => patch(dialog.rule, { enabled: false, reason })} />}
      {dialog?.type === 'config' && <ConfigDialog rule={dialog.rule} roles={data.assignable_roles} busy={busy} error={actError} onClose={() => setDialog(null)} onSave={(config) => patch(dialog.rule, { config })} />}
    </>
  )
}

function PauseDialog({ rule, busy, onClose, onPause }) {
  const [reason, setReason] = useState('')
  return (
    <Modal title={`Tạm dừng: ${rule.label}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="danger" disabled={busy} onClick={() => onPause(reason)}>Tạm dừng</Button></>}>
      <Field label="Lý do" hint="Người khác mở trang này sẽ biết vì sao đang dừng.">
        <input className={inputClass} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} placeholder="VD: đang đổi mẫu tin nhắn" />
      </Field>
    </Modal>
  )
}

function ConfigDialog({ rule, roles, busy, error, onClose, onSave }) {
  const [config, setConfig] = useState(rule.config)
  const [people] = useLoad(() => api('/customers/assignees'), [])
  const speakers = config.language_users || {}
  return (
    <Modal title={`Quy tắc: ${rule.label}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy} onClick={() => onSave(config)}>Lưu</Button></>}>
      {rule.key === 'lead_assign' && (
        <>
          <fieldset>
            <legend className="mb-1 text-sm font-medium text-slate-700">Chia cho vai trò</legend>
            <div className="flex flex-wrap gap-4 text-sm">
              {roles.map((r) => (
                <label key={r} className="flex items-center gap-2">
                  <input type="checkbox" checked={config.roles.includes(r)}
                         onChange={(e) => setConfig({ ...config, roles: e.target.checked ? [...config.roles, r] : config.roles.filter((x) => x !== r) })} />{ROLES[r]}
                </label>
              ))}
            </div>
            <p className="mt-1 text-xs text-slate-500">Khách mới vào tay người đang giữ ít khách chưa chốt nhất, cùng chi nhánh.</p>
          </fieldset>
          {Object.entries(LANGS).map(([k, label]) => (
            <Field key={k} label={`Khách nói ${label} giao cho`}>
              <select className={inputClass} value={speakers[k]?.[0] || ''}
                      onChange={(e) => setConfig({ ...config, language_users: { ...speakers, [k]: e.target.value ? [e.target.value] : [] } })}>
                <option value="">Chia như khách khác</option>
                {(people || []).map((p) => <option key={p.user_id} value={p.user_id}>{p.full_name}</option>)}
              </select>
            </Field>
          ))}
        </>
      )}
      {rule.key === 'callback_alert' && (
        <Field label="Trễ bao nhiêu ngày thì giao người khác" hint="0: chỉ cảnh báo, không tự chuyển khách.">
          <input type="number" min={0} max={60} className={inputClass} value={config.reassign_after_days}
                 onChange={(e) => setConfig({ reassign_after_days: Number(e.target.value) })} />
        </Field>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}
