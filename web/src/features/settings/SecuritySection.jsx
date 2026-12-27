import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, SectionHeader, Td, Th, Toggle, toInt, useAction, useLoad } from './common.jsx'

const NUMBERS = [
  ['max_customers_per_hour', 'Số khách một người mở trong một giờ'], ['max_export_rows', 'Số dòng trong một lần xuất tệp'],
  ['max_failed_logins', 'Số lần đăng nhập sai của một tài khoản trong một giờ'], ['work_start_hour', 'Giờ làm việc bắt đầu'], ['work_end_hour', 'Giờ làm việc kết thúc'],
]
const GUARDS = [
  ['hide_phones', 'Che số điện thoại trong danh sách', 'Muốn xem số nào thì bấm "Hiện số", mỗi lần bấm được ghi vào nhật ký.'],
  ['watermark', 'Chữ chìm tên người dùng trên màn hình', 'Ảnh chụp màn hình bị lộ thì biết từ tài khoản nào, lúc nào.'],
  ['block_copy', 'Không cho chọn và chép ở màn hình khách', 'Áp dụng cho mọi người trừ chủ spa. Số điện thoại vẫn có nút Chép riêng, có ghi nhật ký.'],
]
const selectClass = 'min-w-0 rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm'

/** Who opened customer data, and alerts about unusual access (contract 8.2, 8.3). */
export default function SecuritySection({ branch }) {
  const tz = branch.timezone
  const [data, error, reload] = useLoad(() => api('/security'), [])
  const [resolving, setResolving] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  const resolve = () => run(async () => { await api(`/security/alerts/${resolving.id}/resolve`, { method: 'POST', body: { note: resolving.note.trim() } }); setResolving(null); await reload() })
  const patch = (body) => run(async () => { await api('/security/settings', { method: 'PATCH', body }); await reload() })
  return (
    <>
      <SectionHeader title="Truy cập dữ liệu" description="Ai mở hồ sơ, tệp, công nợ của khách hoặc xuất danh sách đều được ghi lại. Hệ thống báo khi có dấu hiệu bất thường." />
      <ErrorBanner error={error || (!resolving && actionError)} onClose={actionError ? () => setError(null) : undefined} />
      {data && (
        <>
          <Card className="overflow-x-auto">
            <h2 className="px-3 pt-3 text-sm font-semibold text-slate-900">Cảnh báo{data.open > 0 && ` (${data.open} chưa xử lý)`}</h2>
            <table className="w-full text-sm">
              <thead><tr><Th>Lúc</Th><Th>Cảnh báo</Th><Th>Người dùng</Th><Th>Xử lý</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {!data.alerts.length && <tr><Td colSpan={4} className="text-center text-slate-500">Chưa có cảnh báo nào.</Td></tr>}
                {data.alerts.map((a) => (
                  <tr key={a.id}>
                    <Td className="whitespace-nowrap">{fmtDateTime(a.created_at, tz)}</Td>
                    <Td><div className="font-medium">{a.kind_label}</div><div className="text-xs text-slate-500">{a.detail}</div></Td>
                    <Td>{a.user || '–'}</Td>
                    <Td>{a.resolved_at ? <><Badge className="bg-emerald-50 text-emerald-700">Đã xử lý</Badge><div className="text-xs text-slate-500">{a.resolved_by}: {a.resolution}</div></>
                      : <Button onClick={() => setResolving({ id: a.id, note: '' })}>Ghi kết quả kiểm tra</Button>}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
          <Guards data={data} busy={busy} onSave={patch} />
          <Rules data={data} busy={busy} onSave={patch} />
          <AccessLog data={data} tz={tz} />
        </>
      )}
      {resolving && (
        <Modal title="Kết quả kiểm tra" onClose={() => setResolving(null)}
               footer={<><Button variant="ghost" onClick={() => setResolving(null)}>Thôi</Button><Button variant="primary" disabled={busy || !resolving.note.trim()} onClick={resolve}>Lưu</Button></>}>
          <Field label="Đã kiểm tra thế nào" hint="VD: Lễ tân nhập liệu đầu tháng, đã xác nhận với quản lý."><textarea className={inputClass} rows={3} maxLength={500} value={resolving.note} onChange={(e) => setResolving({ ...resolving, note: e.target.value })} /></Field>
          <ErrorBanner error={actionError} />
        </Modal>
      )}
    </>
  )
}

/** What the screens do so that customer data stays on them. Works for everyone from their next page load. */
function Guards({ data, busy, onSave }) {
  const [minutes, setMinutes] = useState(data.settings.lock_minutes)
  useEffect(() => setMinutes(data.settings.lock_minutes), [data.settings.lock_minutes])
  const off = !data.can_edit || busy
  const value = toInt(minutes)
  return (
    <Card className="mt-4 p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-900">Bảo vệ trên màn hình</h2>
      <div className="space-y-3">
        {GUARDS.map(([key, label, hint]) => (
          <div key={key} className="flex items-start justify-between gap-4">
            <div className="min-w-0 text-sm"><div className="font-medium text-slate-800">{label}</div><div className="text-xs text-slate-500">{hint}</div></div>
            <Toggle checked={data.settings[key]} label={data.settings[key] ? 'Bật' : 'Tắt'} disabled={off} onChange={(v) => onSave({ [key]: v })} />
          </div>
        ))}
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Tự khóa màn hình sau (phút)" hint="0 là không tự khóa. Mở lại bằng mật khẩu, việc đang làm dở vẫn còn.">
            <input type="number" min={0} max={240} className={inputClass} disabled={off} value={minutes} onChange={(e) => setMinutes(e.target.value)} />
          </Field>
          {data.can_edit && <Button variant="primary" disabled={busy || value == null || value === data.settings.lock_minutes} onClick={() => onSave({ lock_minutes: value })}>Lưu</Button>}
        </div>
      </div>
      <p className="mt-3 border-t border-slate-100 pt-3 text-xs text-slate-500">Trình duyệt không chặn được chụp màn hình. Các lớp này làm giảm dữ liệu bị lộ và cho biết từ ai. Mọi tệp tải về đều phải ghi lý do.</p>
    </Card>
  )
}

function Rules({ data, busy, onSave }) {
  const [form, setForm] = useState(data.settings)
  useEffect(() => setForm(data.settings), [data.settings])
  const changed = NUMBERS.some(([k]) => Number(form[k]) !== data.settings[k])
  return (
    <Card className="mt-4 p-4">
      <div className="mb-3 flex items-center justify-between gap-3"><h2 className="text-sm font-semibold text-slate-900">Khi nào báo cho chủ spa</h2>
        <Toggle checked={data.settings.alerts_enabled} label="Bật cảnh báo" disabled={!data.can_edit || busy} onChange={(v) => onSave({ alerts_enabled: v })} /></div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {NUMBERS.map(([key, label]) => <Field key={key} label={label}><input type="number" className={inputClass} disabled={!data.can_edit} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} /></Field>)}
      </div>
      {data.can_edit && <Button variant="primary" className="mt-3" disabled={busy || !changed || NUMBERS.some(([k]) => toInt(form[k]) == null)} onClick={() => onSave(Object.fromEntries(NUMBERS.map(([k]) => [k, toInt(form[k])])))}>Lưu</Button>}
    </Card>
  )
}

function AccessLog({ data, tz }) {
  const [filter, setFilter] = useState({ user_id: '', action: '', days: 7 })
  const [rows, error] = useLoad(() => api('/security/access', { params: filter }), [JSON.stringify(filter)])
  const set = (key) => (e) => setFilter((f) => ({ ...f, [key]: e.target.value }))
  return (
    <Card className="mt-4 overflow-hidden">
      <div className="flex flex-wrap items-center gap-2 p-3">
        <h2 className="mr-auto text-sm font-semibold text-slate-900">Nhật ký truy cập</h2>
        <select className={selectClass} value={filter.user_id} onChange={set('user_id')} aria-label="Người dùng"><option value="">Mọi người dùng</option>{data.users.map((u) => <option key={u.user_id} value={u.user_id}>{u.full_name}</option>)}</select>
        <select className={selectClass} value={filter.action} onChange={set('action')} aria-label="Việc đã làm"><option value="">Mọi việc</option>{Object.entries(data.actions).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select className={selectClass} value={filter.days} onChange={set('days')} aria-label="Khoảng thời gian">{[[1, '24 giờ qua'], [7, '7 ngày qua'], [30, '30 ngày qua'], [366, 'Một năm qua']].map(([d, l]) => <option key={d} value={d}>{l}</option>)}</select>
      </div>
      <ErrorBanner error={error} />
      <div className="max-h-[32rem] overflow-auto">
        <table className="w-full text-sm">
          <thead className="sticky top-0 bg-white"><tr><Th>Lúc</Th><Th>Người dùng</Th><Th>Việc</Th><Th>Khách / nội dung</Th><Th>Địa chỉ mạng</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {rows && !rows.length && <tr><Td colSpan={5} className="text-center text-slate-500">Không có lượt truy cập nào.</Td></tr>}
            {rows?.map((r) => (
              <tr key={r.id}><Td className="whitespace-nowrap">{fmtDateTime(r.at, tz)}</Td><Td>{r.user}</Td><Td>{r.action_label}</Td>
                <Td>{r.customer}{r.customer && r.label && ' · '}{r.label}{r.rows != null && ` · ${r.rows} dòng`}</Td><Td className="text-slate-500">{r.ip}</Td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="border-t border-slate-100 p-3 text-xs text-slate-500">Hiện tối đa 500 dòng mới nhất. Nhật ký giữ {data.keep_days} ngày. Mở lại cùng một khách trong 10 phút chỉ ghi một lần.</p>
    </Card>
  )
}
