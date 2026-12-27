import { useState } from 'react'

import { api } from '../../lib/api.js'
import { Badge, Button, ConfirmDialog, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, toInt, Toggle, useAction, useLoad } from './common.jsx'

const PROBLEM = { key: 'Khóa không đúng hoặc đã bị thu hồi.', limit: 'Tài khoản Claude hết hạn mức hoặc hết tiền.', network: 'Không gọi được dịch vụ AI: kiểm tra Internet của máy chủ.' }

/** The AI key, what it may be used for (each says what it sends out), and the line the automatic calls use. */
export default function AiSection() {
  const [data, error, reload] = useLoad(() => api('/ai/settings'), [])
  const { busy, error: actError, run } = useAction()
  const [key, setKey] = useState('')
  const [tested, setTested] = useState(null)
  const [removing, setRemoving] = useState(false)
  const [phone, setPhone] = useState(null)
  const save = (body, after) => run(async () => { await api('/ai/settings', { method: 'PATCH', body }); after?.(); await reload() })
  if (!data) return <ErrorBanner error={error} />
  const line = phone || { call_account_id: data.call_account_id || '', caller_number: data.caller_number || '', staff_number: data.staff_number || '', voice: data.voice }
  const on = data.uses.filter((u) => u.on).map((u) => u.key)
  return (
    <div className="space-y-5">
      <SectionHeader title="Trợ lý AI" description="Gợi ý gọi, rà sổ, đối chiếu sao kê và bản tin chạy bằng dữ liệu trong phần mềm, không cần khóa AI. Khóa AI chỉ thêm phần viết lời và nhận xét." />
      <ErrorBanner error={actError} />
      <Card className="space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2"><h2 className="font-medium text-slate-900">Khóa Claude</h2><Badge className={data.ready ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-600'}>{data.has_key ? 'Đã có khóa' : data.server_key ? 'Dùng khóa của máy chủ' : 'Chưa có khóa'}</Badge></div>
        <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); save({ api_key: key.trim() }, () => { setKey(''); setTested(null) }) }}>
          <input type="password" autoComplete="off" className={inputClass} value={key} onChange={(e) => setKey(e.target.value)} placeholder={data.has_key ? 'Dán khóa mới để thay' : 'sk-ant-…'} aria-label="Khóa Claude" />
          <Button type="submit" variant="primary" className="shrink-0" disabled={busy || key.trim().length < 20}>Lưu khóa</Button>
        </form>
        <p className="text-sm text-slate-600">Tạo khóa ở console.anthropic.com, mục API keys. Khóa được mã hóa, không hiện lại, và Anthropic tính tiền theo lượng dùng.</p>
        {data.ready && (
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <Button disabled={busy} onClick={() => run(async () => setTested(await api('/ai/settings/test', { method: 'POST' })))}>Thử kết nối</Button>
            {data.has_key && <Button variant="ghost" disabled={busy} onClick={() => setRemoving(true)}>Gỡ khóa</Button>}
            {tested && <span className={tested.ok ? 'text-emerald-700' : 'text-rose-700'}>{tested.ok ? 'Kết nối được.' : PROBLEM[tested.problem]}</span>}
          </div>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Mô hình"><select className={inputClass} value={data.model} disabled={busy} onChange={(e) => save({ model: e.target.value })}>{data.models.map((m) => <option key={m.key} value={m.key}>{m.label}</option>)}</select></Field>
          <Field label="Giới hạn mỗi ngày (lượt)" hint={`Hôm nay đã dùng ${data.used_today}. Quá giới hạn thì phần AI nghỉ, phần còn lại vẫn chạy.`}>
            <input type="number" min={1} max={10000} className={inputClass} defaultValue={data.daily_limit} key={data.daily_limit} onBlur={(e) => { const n = toInt(e.target.value); if (n && n !== data.daily_limit) save({ daily_limit: n }) }} />
          </Field>
        </div>
      </Card>
      <Card className="divide-y divide-slate-100">
        <h2 className="px-4 py-3 font-medium text-slate-900">Dùng AI cho việc gì</h2>
        {data.uses.map((u) => (
          <div key={u.key} className="flex items-start gap-4 px-4 py-3 text-sm">
            <div className="min-w-0 flex-1"><div className="font-medium text-slate-900">{u.label}</div><div className="text-slate-600">Gửi ra ngoài: {u.sends}.</div></div>
            <Toggle checked={u.on} disabled={busy} label={u.on ? 'Bật' : 'Tắt'} onChange={(v) => save({ uses: v ? [...on, u.key] : on.filter((k) => k !== u.key) })} />
          </div>
        ))}
      </Card>
      <Card className="space-y-4 p-4">
        <h2 className="font-medium text-slate-900">AI tự gọi điện</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Tổng đài Stringee" hint={data.call_accounts.length ? '' : 'Khai tổng đài ở mục Tổng đài trước.'}><select className={inputClass} value={line.call_account_id} onChange={(e) => setPhone({ ...line, call_account_id: e.target.value })}><option value="">Chưa chọn</option>{data.call_accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>
          <Field label="Giọng đọc"><select className={inputClass} value={line.voice} onChange={(e) => setPhone({ ...line, voice: e.target.value })}>{data.voices.map((v) => <option key={v.key} value={v.key}>{v.label}</option>)}</select></Field>
          <Field label="Số hiện cho khách" hint="Số đã đăng ký với Stringee"><input className={inputClass} inputMode="tel" value={line.caller_number} onChange={(e) => setPhone({ ...line, caller_number: e.target.value })} /></Field>
          <Field label="Số nhân viên nghe khi khách bấm 0" hint="Để trống: tạo việc gọi lại trong 10 phút"><input className={inputClass} inputMode="tel" value={line.staff_number} onChange={(e) => setPhone({ ...line, staff_number: e.target.value })} /></Field>
        </div>
        <Button variant="primary" disabled={busy || !phone} onClick={() => save({ ...phone, call_account_id: phone.call_account_id || null }, () => setPhone(null))}>Lưu tổng đài</Button>
      </Card>
      {removing && <ConfirmDialog title="Gỡ khóa AI?" confirmLabel="Gỡ khóa" variant="danger" busy={busy} onConfirm={() => save({ api_key: '' }, () => { setRemoving(false); setTested(null) })} onCancel={() => setRemoving(false)}>Phần viết lời và nhận xét của AI sẽ dừng. Các danh sách và số liệu vẫn chạy.</ConfirmDialog>}
    </div>
  )
}
