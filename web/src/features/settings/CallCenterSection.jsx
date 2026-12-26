import { can } from '../../lib/labels.js'
import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { Badge, Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Toggle, toInt, useAction, useLoad } from './common.jsx'

const PROVIDERS = { stringee: 'Stringee', generic: 'Tổng đài khác (định dạng chung)' }

export default function CallCenterSection({ me, branch }) {
  const [accounts, error, reload] = useLoad(() => api('/call-accounts'), [])
  const [setup] = useLoad(() => api('/calls/setup-status'), [])
  const [editing, setEditing] = useState(null) // account, or {} for a new one
  const mine = (accounts || []).filter((a) => a.branch_id === branch.id)

  return (
    <>
      <SectionHeader
        title="Tổng đài & chấm cuộc gọi"
        description="Tổng đài gửi bản ghi mỗi cuộc gọi về hệ thống: thống kê theo nhân viên (gọi, nghe máy, lịch đặt được, khách đến). Có ghi âm thì hệ thống chuyển giọng nói thành chữ và AI chấm theo kịch bản bên dưới; mỗi tiêu chí chấm đạt phải trích đúng câu trong cuộc gọi."
      >
        {can(me, 'calls.configure') && <Button variant="primary" onClick={() => setEditing({})}>Kết nối tổng đài</Button>}
      </SectionHeader>
      <ErrorBanner error={error} />
      {setup && (
        <div className="mb-4 flex flex-wrap gap-4 text-sm">
          <span>Chuyển giọng nói: {setup.stt_provider ? <Badge className="bg-emerald-100 text-emerald-800">{setup.stt_provider}</Badge> : <Badge className="bg-amber-100 text-amber-800">chưa cấu hình</Badge>}</span>
          <span>AI chấm điểm: {setup.ai_configured ? <Badge className="bg-emerald-100 text-emerald-800">sẵn sàng</Badge> : <Badge className="bg-amber-100 text-amber-800">chưa cấu hình</Badge>}</span>
          <span className="text-xs text-slate-500">Đặt trong file .env của máy chủ (STT_PROVIDER, LLM_PROVIDER). Cuộc gọi đến trước vẫn được chấm khi cấu hình xong.</span>
        </div>
      )}
      <div className="space-y-4">
        {accounts && mine.length === 0 && (
          <Card className="p-4 text-sm text-slate-500">Chi nhánh {branch.name} chưa kết nối tổng đài.</Card>
        )}
        {mine.map((a) => <AccountCard key={a.id} account={a} branch={branch} canEdit={can(me, 'calls.configure')} onEdit={() => setEditing(a)} />)}
      </div>
      <Script me={me} />
      {editing && (
        <AccountDialog account={editing} branch={branch} onClose={() => setEditing(null)}
                       onSaved={() => { setEditing(null); reload() }} />
      )}
    </>
  )
}

function AccountCard({ account, branch, canEdit, onEdit }) {
  const [agents, error, reload] = useLoad(() => api(`/call-accounts/${account.id}/agents`), [account.id])
  const [employees] = useLoad(() => api('/employees', { params: { branch_id: branch.id } }), [branch.id])
  const action = useAction()
  const [ref, setRef] = useState('')
  const [employee, setEmployee] = useState('')
  const url = `${window.location.origin}${account.webhook_path}`
  const link = (agentRef, employeeId) => action.run(async () => {
    await api(`/call-accounts/${account.id}/agents`, { method: 'PUT', body: { agent_ref: agentRef, employee_id: employeeId } })
    setRef('')
    setEmployee('')
    reload()
  })
  const unlink = (a) => action.run(async () => {
    await api(`/call-agents/${a.id}`, { method: 'DELETE' })
    reload()
  })
  const options = (employees || []).filter((e) => e.is_active)

  return (
    <Card className="space-y-4 p-4 text-sm">
      <div className="flex items-start gap-3">
        <div>
          <div className="font-medium text-slate-900">{account.display_name}</div>
          <div className="text-xs text-slate-500">
            {PROVIDERS[account.provider]} · ghi âm lưu {account.recording_retention_days} ngày ·
            {account.scoring_enabled ? ' có chấm điểm' : ' không chấm điểm'}
            {!account.has_signing_secret && <span className="text-rose-600"> · thiếu khóa ký, mọi cuộc gọi gửi về sẽ bị từ chối</span>}
          </div>
        </div>
        <StatusBadge active={account.is_active} />
        {canEdit && <Button className="ml-auto" onClick={onEdit}>Sửa</Button>}
      </div>
      <div>
        <div className="mb-1 text-xs font-medium text-slate-600">
          {account.provider === 'stringee' ? 'Event URL (nhập trong Project và trong Number của Stringee, và làm eventUrl của lệnh record)' : 'Địa chỉ nhận bản ghi cuộc gọi (POST, xem README)'}
        </div>
        <div className="flex gap-2">
          <input readOnly className={`${inputClass} font-mono text-xs`} value={url} aria-label="Địa chỉ webhook" onFocus={(e) => e.target.select()} />
          <Button onClick={() => navigator.clipboard?.writeText(url)}>Sao chép</Button>
        </div>
        <p className="mt-1 text-xs text-slate-500">Địa chỉ này phải truy cập được từ Internet (máy chủ thật hoặc tên miền có HTTPS).</p>
      </div>

      <div>
        <div className="mb-1 font-medium text-slate-900">Mã nhân viên trên tổng đài</div>
        <p className="mb-2 text-xs text-slate-500">
          {account.provider === 'stringee' ? 'User id của nhân viên trên Stringee (request_from_user_id), hoặc số / alias máy nhánh.' : 'Giá trị "agent" mà tổng đài gửi (máy nhánh, tài khoản SIP).'}
          {' '}Cuộc gọi trước đó của mã này cũng được tính cho nhân viên khi gán.
        </p>
        <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
        <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {agents?.agents.map((a) => (
            <div key={a.id} className="flex items-center gap-3 px-3 py-2">
              <span className="font-mono text-xs">{a.agent_ref}</span><span>→ {a.employee_name}</span>
              {canEdit && <button type="button" className="ml-auto text-xs text-rose-600 hover:underline" onClick={() => unlink(a)}>Bỏ</button>}
            </div>
          ))}
          {agents?.unmapped.map((u) => (
            <div key={u.agent_ref} className="flex items-center gap-3 bg-amber-50 px-3 py-2">
              <span className="font-mono text-xs">{u.agent_ref}</span>
              <span className="text-xs text-amber-800">{u.calls} cuộc gọi chưa gán</span>
              {canEdit && <select className="ml-auto rounded-lg border border-slate-300 px-2 py-1" defaultValue="" aria-label={`Gán ${u.agent_ref}`}
                      onChange={(e) => e.target.value && link(u.agent_ref, e.target.value)}>
                <option value="">Gán cho…</option>
                {options.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
              </select>}
            </div>
          ))}
          {canEdit && <div className="flex items-center gap-2 px-3 py-2">
            <input className="w-40 rounded-lg border border-slate-300 px-2 py-1 font-mono text-xs" placeholder="Mã trên tổng đài" value={ref}
                   onChange={(e) => setRef(e.target.value)} aria-label="Mã trên tổng đài" />
            <select className="rounded-lg border border-slate-300 px-2 py-1" value={employee} onChange={(e) => setEmployee(e.target.value)} aria-label="Nhân viên">
              <option value="">Nhân viên…</option>
              {options.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
            </select>
            <Button disabled={!ref.trim() || !employee || action.busy} onClick={() => link(ref.trim(), employee)}>Thêm</Button>
          </div>}
        </div>
      </div>
    </Card>
  )
}

function AccountDialog({ account, branch, onClose, onSaved }) {
  const isNew = !account.id
  const [form, setForm] = useState({
    provider: account.provider || 'stringee', display_name: account.display_name || '', signing_secret: '',
    api_key_sid: account.api_key_sid || '', api_key_secret: '', recording_url_prefix: account.recording_url_prefix || '',
    recording_retention_days: account.recording_retention_days ?? 90, scoring_enabled: account.scoring_enabled ?? true,
    is_active: account.is_active ?? true,
  })
  const action = useAction()
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const stringee = form.provider === 'stringee'
  const save = () => action.run(async () => {
    const body = {
      display_name: form.display_name.trim(), signing_secret: form.signing_secret || null,
      api_key_sid: form.api_key_sid.trim() || null, api_key_secret: form.api_key_secret || null,
      recording_url_prefix: form.recording_url_prefix.trim() || null,
      recording_retention_days: toInt(form.recording_retention_days) || 90, scoring_enabled: form.scoring_enabled,
    }
    if (isNew) await api('/call-accounts', { method: 'POST', body: { ...body, branch_id: branch.id, provider: form.provider } })
    else await api(`/call-accounts/${account.id}`, { method: 'PATCH', body: { ...body, is_active: form.is_active } })
    onSaved()
  })
  const keep = isNew ? '' : 'Để trống: giữ khóa đang lưu'
  return (
    <Modal title={isNew ? 'Kết nối tổng đài' : `Sửa ${account.display_name}`} onClose={onClose}
           footer={<><Button onClick={onClose}>Hủy</Button><Button variant="primary" disabled={!form.display_name.trim() || action.busy} onClick={save}>Lưu</Button></>}>
      <ErrorBanner error={action.error} onClose={() => action.setError(null)} />
      {isNew && (
        <Field label="Nhà cung cấp">
          <select className={inputClass} value={form.provider} onChange={set('provider')}>
            {Object.entries(PROVIDERS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </Field>
      )}
      <Field label="Tên"><input className={inputClass} value={form.display_name} onChange={set('display_name')} placeholder="Hotline 1900…" /></Field>
      <Field label={stringee ? 'Signing secret key của Project' : 'Khóa bí mật chung'} hint={stringee ? `Stringee ký mỗi request bằng khóa này (X-STRINGEE-SIGNATURE). ${keep}` : `Dùng để ký bản ghi gửi về (X-Signature). ${keep}`}>
        <input type="password" className={inputClass} value={form.signing_secret} onChange={set('signing_secret')} autoComplete="off" />
      </Field>
      {stringee && (
        <>
          <Field label="API Key SID" hint="Để tải ghi âm qua REST API của Stringee.">
            <input className={inputClass} value={form.api_key_sid} onChange={set('api_key_sid')} autoComplete="off" />
          </Field>
          <Field label="API Key Secret" hint={keep}>
            <input type="password" className={inputClass} value={form.api_key_secret} onChange={set('api_key_secret')} autoComplete="off" />
          </Field>
        </>
      )}
      <Field label="Chỉ tải ghi âm từ địa chỉ bắt đầu bằng" hint="Hệ thống không tải file từ địa chỉ nào khác (chống bị lợi dụng tải file lạ). Để trống: không tải ghi âm.">
        <input className={inputClass} value={form.recording_url_prefix} onChange={set('recording_url_prefix')} placeholder={stringee ? 'https://api.stringee.com/' : 'https://…'} />
      </Field>
      <Field label="Giữ file ghi âm (ngày)" hint="Quá hạn thì xóa file ghi âm; bản ghi lời nói và điểm vẫn giữ. Stringee chỉ giữ ghi âm 30 ngày.">
        <input type="number" min={1} max={3650} className={inputClass} value={form.recording_retention_days} onChange={set('recording_retention_days')} />
      </Field>
      <Toggle checked={form.scoring_enabled} onChange={(v) => setForm({ ...form, scoring_enabled: v })} label="Chuyển ghi âm thành chữ và chấm điểm" />
      {!isNew && <Toggle checked={form.is_active} onChange={(v) => setForm({ ...form, is_active: v })} label="Đang dùng" />}
    </Modal>
  )
}

const slug = (label, taken) => {
  const base = label.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd')
    .replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 30) || 'muc'
  let key = /^[a-z]/.test(base) ? base : `m_${base}`
  for (let i = 2; taken.has(key); i += 1) key = `${base}_${i}`
  return key.length >= 2 ? key : `${key}_1`
}

function Script({ me }) {
  const [data, error, reload] = useLoad(() => api('/call-script'), [])
  const [rows, setRows] = useState(null)
  const [minTalk, setMinTalk] = useState(30)
  const action = useAction()
  useEffect(() => { if (data) { setRows(data.criteria); setMinTalk(data.min_talk_seconds) } }, [data])
  const canEdit = can(me, 'calls.configure')
  const change = (i, k, v) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: v } : r)))
  const add = () => setRows([...rows, { key: '', label: '', description: '', weight: 1 }])
  const save = () => action.run(async () => {
    const taken = new Set(rows.filter((r) => r.key).map((r) => r.key))
    const criteria = rows.map((r) => {
      if (r.key) return { ...r, weight: Number(r.weight) }
      const key = slug(r.label, taken)
      taken.add(key)
      return { ...r, key, weight: Number(r.weight) }
    })
    await api('/call-script', { method: 'PUT', body: { criteria, min_talk_seconds: toInt(minTalk) ?? 30 } })
    reload()
  })
  const total = (rows || []).reduce((n, r) => n + Number(r.weight || 0), 0)
  return (
    <div className="mt-8">
      <div className="mb-2 flex items-center gap-3">
        <h2 className="font-medium text-slate-900">Kịch bản chấm cuộc gọi</h2>
        {data?.is_default && <Badge>Mặc định</Badge>}
        {canEdit && rows && <Button className="ml-auto" disabled={action.busy} onClick={save}>Lưu kịch bản</Button>}
      </div>
      <p className="mb-2 text-xs text-slate-500">
        Điểm = tổng trọng số các tiêu chí đạt (một phần tính nửa) / tổng trọng số các tiêu chí có áp dụng. Đổi kịch bản chỉ áp dụng cho cuộc gọi chấm sau đó; muốn chấm lại cuộc cũ, mở cuộc gọi và bấm "Chấm lại".
      </p>
      <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
      {rows && (
        <Card className="divide-y divide-slate-100">
          {rows.map((r, i) => (
            <div key={r.key || `new-${i}`} className="grid grid-cols-[1fr_2fr_5rem_2rem] items-start gap-2 px-3 py-2 text-sm">
              <input className={inputClass} value={r.label} disabled={!canEdit} onChange={(e) => change(i, 'label', e.target.value)} aria-label="Tiêu chí" placeholder="Tiêu chí" />
              <textarea className={inputClass} rows={2} value={r.description} disabled={!canEdit} onChange={(e) => change(i, 'description', e.target.value)} aria-label="Mô tả" placeholder="Thế nào là đạt" />
              <select className={inputClass} value={r.weight} disabled={!canEdit} onChange={(e) => change(i, 'weight', e.target.value)} aria-label="Trọng số">
                {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>×{n}</option>)}
              </select>
              {canEdit && <button type="button" className="pt-2 text-rose-600" aria-label="Xóa tiêu chí" onClick={() => setRows(rows.filter((_, j) => j !== i))}>✕</button>}
            </div>
          ))}
          <div className="flex items-center gap-3 px-3 py-2 text-sm">
            {canEdit && rows.length < 15 && <Button variant="ghost" onClick={add}>+ Thêm tiêu chí</Button>}
            <span className="text-xs text-slate-500">Tổng trọng số {total}</span>
            <label className="ml-auto flex items-center gap-2 text-slate-700">
              Không chấm cuộc gọi nói dưới
              <input type="number" min={0} max={600} className="w-20 rounded-lg border border-slate-300 px-2 py-1" value={minTalk}
                     disabled={!canEdit} onChange={(e) => setMinTalk(e.target.value)} aria-label="Thời gian nói tối thiểu" />
              giây
            </label>
          </div>
        </Card>
      )}
    </div>
  )
}
