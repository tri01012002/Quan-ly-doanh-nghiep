import { can } from '../../lib/labels.js'
import { useState } from 'react'

import { api } from '../../lib/api.js'
import { Badge, Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Toggle, useAction, useLoad } from './common.jsx'

const KINDS = {
  messenger: { label: 'Facebook Messenger', idLabel: 'Page ID', tokenLabel: 'Page access token', chat: true,
    help: 'Webhook: <domain API>/webhooks/messenger. Verify token và App secret đặt trong file .env của máy chủ (META_VERIFY_TOKEN, META_APP_SECRET), không nhập ở đây.' },
  zalo_oa: { label: 'Zalo OA', idLabel: 'OA ID', tokenLabel: 'OA access token', chat: true,
    help: 'Webhook: <domain API>/webhooks/zalo. OA secret key đặt trong .env (ZALO_OA_SECRET_KEY). Token Zalo hết hạn sau 25 giờ, cần làm mới.' },
  zns: { label: 'Zalo ZNS (nhắc lịch)', idLabel: 'OA ID', tokenLabel: 'OA access token', chat: false,
    help: 'Gửi tin nhắc lịch theo mẫu Zalo đã duyệt. Khách đã từ chối liên lạc sẽ không nhận tin.' },
  webchat: { label: 'Web chat', idLabel: null, tokenLabel: null, chat: true,
    help: 'Mã widget được tạo tự động, dùng để nhúng khung chat vào website của spa.' },
}
const DEFAULT_COLOR = '#4f46e5'
const BOOKING_FIELDS = {
  customer_name: 'Tên khách', service_name: 'Tên dịch vụ', booking_time: 'Giờ + ngày (14:00 12/12/2026)',
  booking_date: 'Ngày (12/12/2026)', booking_hour: 'Giờ (14:00)', branch_name: 'Tên chi nhánh',
  branch_address: 'Địa chỉ chi nhánh', booking_code: 'Mã lịch hẹn',
}
const FEEDBACK_FIELDS = {
  customer_name: 'Tên khách', service_name: 'Các dịch vụ đã làm', employee_name: 'Người làm', visit_date: 'Ngày ghé (12/12/2026)',
  branch_name: 'Tên chi nhánh', feedback_link: 'Link đánh giá đầy đủ', feedback_token: 'Mã link (phần sau /f/, cho nút trong mẫu)',
}
const FOLLOW_UP_FIELDS = {
  customer_name: 'Tên khách', record_title: 'Tên hồ sơ (liệu trình)', due_date: 'Ngày tái khám (16/12/2026)',
  branch_name: 'Tên chi nhánh', branch_address: 'Địa chỉ chi nhánh', branch_phone: 'Số điện thoại chi nhánh', record_code: 'Mã hồ sơ',
}
const RECALL_FIELDS = {
  customer_name: 'Tên khách', last_service: 'Dịch vụ lần trước', last_visit_date: 'Ngày làm lần trước', due_date: 'Ngày đến hạn',
  suggest_service: 'Dịch vụ mời làm', branch_name: 'Tên chi nhánh', branch_phone: 'Hotline chi nhánh', branch_address: 'Địa chỉ chi nhánh',
}
// ZNS templates the spa registers with Zalo, and what each parameter can be filled with.
const TEMPLATES = {
  recall: {
    label: 'Nhắc tái khám', fields: RECALL_FIELDS,
    hint: 'Chỉ gửi cho khách đã đồng ý nhận tin, từ 8:00 đến 20:00. Đây là tin mời quay lại nên mẫu cần có cách từ chối nhận tin (ví dụ "nhắn TUCHOI để ngừng nhận"). Để trống thì không gửi.',
  },
  day_before: { label: 'Nhắc trước 1 ngày', fields: BOOKING_FIELDS, hint: 'Để trống thì không gửi nhắc lịch này.' },
  two_hours: { label: 'Nhắc trước 2 giờ', fields: BOOKING_FIELDS, hint: 'Để trống thì không gửi nhắc lịch này.' },
  follow_up: {
    label: 'Nhắc lịch tái khám (Hồ sơ)', fields: FOLLOW_UP_FIELDS,
    hint: 'Gửi trước ngày tái khám 1 ngày (hẹn ở Hồ sơ → Tái khám), một lần mỗi ngày hẹn; đổi ngày thì nhắc lại, tạm dừng thì không nhắc. Để trống thì không nhắc.',
  },
  feedback: {
    label: 'Hỏi đánh giá sau khi làm', fields: FEEDBACK_FIELDS,
    hint: 'Gửi 2 giờ sau dịch vụ cuối của lượt ghé, một tin mỗi lượt. Đăng ký với Zalo loại chăm sóc khách hàng, không kèm khuyến mãi; nút trong mẫu trỏ tới https://<địa chỉ máy chủ>/f/<mã link> (PUBLIC_BASE_URL trong .env). Để trống thì không hỏi.',
  },
}

export default function ChannelsSection({ me, branch, branches }) {
  const canEdit = can(me, 'channels.configure')
  const [accounts, error, reload] = useLoad(() => api('/channel-accounts'), [])
  const [editing, setEditing] = useState(null)
  const [creating, setCreating] = useState(false)
  const [embedding, setEmbedding] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  const branchName = (id) => branches.find((b) => b.id === id)?.name || ''

  const patch = (account, body) => run(async () => {
    await api(`/channel-accounts/${account.id}`, { method: 'PATCH', body })
    await reload()
  })

  return (
    <>
      <SectionHeader
        title="Kênh chat & ZNS"
        description="AI chỉ trả lời tin khách chủ động nhắn tới, luôn tự giới thiệu là trợ lý ảo, và chuyển nhân viên khi khách hỏi về y khoa, khiếu nại hoặc muốn gặp người. Tắt AI thì mọi tin vào thẳng hộp thư cho nhân viên."
      >
        {canEdit && <Button variant="primary" onClick={() => setCreating(true)}>+ Kết nối kênh</Button>}
      </SectionHeader>
      <ErrorBanner error={error || actionError} onClose={actionError ? () => setError(null) : undefined} />
      {!accounts && <div className="text-sm text-slate-500">Đang tải…</div>}
      {accounts?.length === 0 && <Card className="p-6 text-sm text-slate-500">Chưa kết nối kênh nào.</Card>}
      <div className="grid gap-4 md:grid-cols-2">
        {accounts?.map((a) => {
          const kind = KINDS[a.channel] || { label: a.channel }
          const templates = a.config?.templates || {}
          return (
            <Card key={a.id} className={`p-4 ${a.is_active ? '' : 'opacity-70'}`}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{kind.label}</div>
                  <div className="font-semibold text-slate-900">{a.display_name}</div>
                  <div className="text-xs text-slate-500">{branchName(a.branch_id)}</div>
                </div>
                <StatusBadge active={a.is_active} on="Đang kết nối" off="Đã ngắt" />
              </div>
              <dl className="mt-3 space-y-1 text-sm">
                <div className="flex justify-between gap-2">
                  <dt className="text-slate-500">{a.channel === 'webchat' ? 'Mã widget' : kind.idLabel || 'ID'}</dt>
                  <dd className="truncate font-mono text-xs text-slate-700">{a.external_id}</dd>
                </div>
                {kind.tokenLabel && (
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-500">Token</dt>
                    <dd>{a.has_access_token ? <Badge className="bg-emerald-100 text-emerald-800">Đã lưu</Badge> : <Badge className="bg-rose-100 text-rose-700">Chưa có, chưa gửi được tin</Badge>}</dd>
                  </div>
                )}
                {a.channel === 'webchat' && (
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-500">Website được nhúng</dt>
                    <dd className="text-right text-xs">
                      {a.config?.widget?.allowed_origins?.length
                        ? a.config.widget.allowed_origins.join(', ')
                        : <span className="text-amber-700">mọi website (nên giới hạn)</span>}
                    </dd>
                  </div>
                )}
                {a.channel === 'zns' && Object.entries(TEMPLATES).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-2">
                    <dt className="text-slate-500">Mẫu {v.label.toLowerCase()}</dt>
                    <dd>{templates[k]?.template_id ? <span className="font-mono text-xs">{templates[k].template_id}</span> : <span className="text-xs text-slate-400">chưa cài, sẽ không gửi</span>}</dd>
                  </div>
                ))}
              </dl>
              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
                {kind.chat ? (
                  <Toggle checked={a.ai_enabled} disabled={busy || !canEdit} label="AI tự trả lời" onChange={(v) => patch(a, { ai_enabled: v })} />
                ) : <span />}
                <div className="flex gap-1">
                  {a.channel === 'webchat' && a.is_active && (
                    <Button variant="ghost" className="whitespace-nowrap !py-0.5 text-xs" onClick={() => setEmbedding(a)}>Mã nhúng</Button>
                  )}
                  {canEdit && <Button variant="ghost" className="whitespace-nowrap !py-0.5 text-xs" onClick={() => setEditing(a)}>Sửa</Button>}
                  {canEdit && <Button variant="ghost" className="whitespace-nowrap !py-0.5 text-xs" disabled={busy} onClick={() => patch(a, { is_active: !a.is_active })}>
                    {a.is_active ? 'Ngắt kết nối' : 'Kết nối lại'}
                  </Button>}
                </div>
              </div>
            </Card>
          )
        })}
      </div>
      {creating && (
        <NewChannelDialog branch={branch} onClose={() => setCreating(false)} onSaved={() => { setCreating(false); reload() }} />
      )}
      {embedding && <EmbedDialog account={embedding} onClose={() => setEmbedding(null)} />}
      {editing && (
        <EditChannelDialog account={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />
      )}
    </>
  )
}

function NewChannelDialog({ branch, onClose, onSaved }) {
  const [form, setForm] = useState({ channel: 'messenger', display_name: '', external_id: '', access_token: '', ai_enabled: true })
  const { busy, error, run } = useAction()
  const kind = KINDS[form.channel]
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = () => run(async () => {
    await api('/channel-accounts', {
      method: 'POST',
      body: {
        branch_id: branch.id, channel: form.channel, display_name: form.display_name.trim(),
        external_id: kind.idLabel ? form.external_id.trim() : null,
        access_token: kind.tokenLabel ? form.access_token.trim() || null : null,
        ai_enabled: kind.chat ? form.ai_enabled : false,
      },
    })
    onSaved()
  })
  return (
    <Modal
      title={`Kết nối kênh · ${branch.name}`}
      onClose={onClose}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || !form.display_name.trim() || (kind.idLabel && !form.external_id.trim())} onClick={save}>Kết nối</Button>
      </>}
    >
      <Field label="Kênh">
        <select className={inputClass} value={form.channel} onChange={set('channel')}>
          {Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
      </Field>
      <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">{kind.help}</p>
      <Field label="Tên hiển thị"><input className={inputClass} value={form.display_name} onChange={set('display_name')} placeholder="VD: Fanpage Danama" /></Field>
      {kind.idLabel && <Field label={kind.idLabel}><input className={inputClass} value={form.external_id} onChange={set('external_id')} /></Field>}
      {kind.tokenLabel && (
        <Field label={kind.tokenLabel} hint="Lưu trên máy chủ, không hiển thị lại. Có thể nhập sau.">
          <input className={inputClass} type="password" value={form.access_token} onChange={set('access_token')} autoComplete="off" />
        </Field>
      )}
      {kind.chat && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.ai_enabled} onChange={(e) => setForm((f) => ({ ...f, ai_enabled: e.target.checked }))} />
          Cho AI tự trả lời tin nhắn trên kênh này
        </label>
      )}
      <ErrorBanner error={error} />
    </Modal>
  )
}

function EditChannelDialog({ account, onClose, onSaved }) {
  const kind = KINDS[account.channel] || {}
  const [displayName, setDisplayName] = useState(account.display_name)
  const [token, setToken] = useState('')
  const [templates, setTemplates] = useState(() => {
    const current = account.config?.templates || {}
    return Object.fromEntries(Object.keys(TEMPLATES).map((k) => [k, {
      template_id: current[k]?.template_id || '',
      params: Object.entries(current[k]?.params || {}).map(([param, source]) => ({ param, source })),
    }]))
  })
  const [widget, setWidget] = useState(() => {
    const w = account.config?.widget || {}
    return { title: w.title || '', greeting: w.greeting || '', color: w.color || DEFAULT_COLOR,
      privacy_url: w.privacy_url || '', allowed_origins: (w.allowed_origins || []).join('\n') }
  })
  const setW = (key) => (e) => setWidget((w) => ({ ...w, [key]: e.target.value }))
  const { busy, error, run } = useAction()

  const updateTemplate = (kindKey, change) => setTemplates((t) => ({ ...t, [kindKey]: { ...t[kindKey], ...change(t[kindKey]) } }))

  const save = () => run(async () => {
    const body = { display_name: displayName.trim() }
    if (token.trim()) body.access_token = token.trim()
    if (account.channel === 'zns') {
      const out = {}
      for (const [k, t] of Object.entries(templates)) {
        if (!t.template_id.trim()) continue
        out[k] = { template_id: t.template_id.trim(),
          params: Object.fromEntries(t.params.filter((p) => p.param.trim()).map((p) => [p.param.trim(), p.source])) }
      }
      body.config = { ...(account.config || {}), templates: out }
    }
    if (account.channel === 'webchat') {
      body.config = { ...(account.config || {}), widget: {
        title: widget.title.trim(), greeting: widget.greeting.trim(),
        color: widget.color === DEFAULT_COLOR ? null : widget.color,
        privacy_url: widget.privacy_url.trim() || null,
        allowed_origins: widget.allowed_origins.split(/[\s,]+/).map((o) => o.trim()).filter(Boolean),
      } }
    }
    await api(`/channel-accounts/${account.id}`, { method: 'PATCH', body })
    onSaved()
  })

  return (
    <Modal
      title={`Sửa kênh · ${kind.label || account.channel}`}
      onClose={onClose}
      wide={account.channel === 'zns' || account.channel === 'webchat'}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Hủy</Button>
        <Button variant="primary" disabled={busy || !displayName.trim()} onClick={save}>Lưu</Button>
      </>}
    >
      <Field label="Tên hiển thị"><input className={inputClass} value={displayName} onChange={(e) => setDisplayName(e.target.value)} /></Field>
      {kind.tokenLabel && (
        <Field label={`${kind.tokenLabel} mới`} hint={account.has_access_token ? 'Đã có token. Để trống nếu không đổi.' : 'Chưa có token: kênh chưa gửi được tin.'}>
          <input className={inputClass} type="password" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="off" />
        </Field>
      )}
      {account.channel === 'webchat' && (
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Tiêu đề khung chat" hint="Để trống thì dùng tên spa.">
            <input className={inputClass} value={widget.title} maxLength={60} onChange={setW('title')} />
          </Field>
          <Field label="Màu chủ đạo">
            <div className="flex items-center gap-2">
              <input type="color" className="h-9 w-12 cursor-pointer rounded border border-slate-300" value={widget.color} onChange={setW('color')} aria-label="Chọn màu" />
              <span className="font-mono text-xs text-slate-600">{widget.color}</span>
            </div>
          </Field>
          <div className="sm:col-span-2">
            <Field label="Lời chào" hint='Để trống thì dùng lời chào mặc định. Dù viết gì, đầu khung chat luôn ghi "Trợ lý ảo (AI)" khi AI đang bật.'>
              <textarea className={inputClass} rows={2} maxLength={500} value={widget.greeting} onChange={setW('greeting')}
                placeholder="Xin chào! Em là trợ lý ảo (AI) của spa…" />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Link chính sách bảo mật" hint="Hiện dưới ô nhập tin, cạnh thông báo tin nhắn được lưu lại.">
              <input className={inputClass} value={widget.privacy_url} onChange={setW('privacy_url')} placeholder="https://spa.vn/chinh-sach-bao-mat" />
            </Field>
          </div>
          <div className="sm:col-span-2">
            <Field label="Website được phép nhúng khung chat" hint="Mỗi dòng một địa chỉ, chỉ gồm https:// và tên miền (VD: https://spa.vn). Để trống thì website nào cũng nhúng được.">
              <textarea className={`${inputClass} font-mono text-xs`} rows={3} value={widget.allowed_origins} onChange={setW('allowed_origins')}
                placeholder={'https://spa.vn\nhttps://www.spa.vn'} />
            </Field>
          </div>
        </div>
      )}
      {account.channel === 'zns' && Object.entries(TEMPLATES).map(([k, kind]) => {
        const t = templates[k]
        const fields = kind.fields
        return (
          <section key={k} className="rounded-lg border border-slate-200 p-3">
            <div className="mb-2 flex items-end gap-3">
              <div className="flex-1">
                <Field label={`Mẫu ${kind.label.toLowerCase()}`} hint={kind.hint}>
                  <input className={inputClass} value={t.template_id} placeholder="Template ID đã được Zalo duyệt"
                    onChange={(e) => updateTemplate(k, () => ({ template_id: e.target.value }))} />
                </Field>
              </div>
            </div>
            <div className="text-xs font-medium text-slate-600">Tham số trong mẫu → lấy từ</div>
            <div className="mt-1 space-y-1.5">
              {t.params.map((p, i) => (
                <div key={i} className="flex items-center gap-2">
                  <input className={`${inputClass} !py-1`} value={p.param} placeholder="tên tham số, VD: customer_name"
                    aria-label="Tên tham số"
                    onChange={(e) => updateTemplate(k, (cur) => ({ params: cur.params.map((x, j) => (j === i ? { ...x, param: e.target.value } : x)) }))} />
                  <span className="text-slate-400">→</span>
                  <select className={`${inputClass} !py-1`} value={p.source} aria-label="Lấy từ"
                    onChange={(e) => updateTemplate(k, (cur) => ({ params: cur.params.map((x, j) => (j === i ? { ...x, source: e.target.value } : x)) }))}>
                    {Object.entries(fields).map(([fk, fv]) => <option key={fk} value={fk}>{fv}</option>)}
                  </select>
                  <button type="button" className="text-slate-400 hover:text-rose-600" aria-label="Xóa tham số"
                    onClick={() => updateTemplate(k, (cur) => ({ params: cur.params.filter((_, j) => j !== i) }))}>✕</button>
                </div>
              ))}
              <Button className="!py-0.5 text-xs" onClick={() => updateTemplate(k, (cur) => ({ params: [...cur.params, { param: '', source: 'customer_name' }] }))}>
                + Tham số
              </Button>
            </div>
          </section>
        )
      })}
      <ErrorBanner error={error} />
    </Modal>
  )
}

function EmbedDialog({ account, onClose }) {
  const base = `${window.location.origin}/api/v1/public/webchat`
  const snippet = `<script src="${base}/widget.js" data-widget="${account.external_id}" async></script>`
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(snippet)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      setCopied(false)
    }
  }
  const origins = account.config?.widget?.allowed_origins || []
  return (
    <Modal title={`Nhúng khung chat · ${account.display_name}`} onClose={onClose} wide
      footer={<Button variant="primary" onClick={onClose}>Xong</Button>}>
      <p className="text-sm text-slate-600">
        Dán đoạn mã dưới đây vào website của spa, ngay trước thẻ <code className="font-mono">&lt;/body&gt;</code>. Nút chat hiện ở góc
        phải màn hình; tin khách nhắn vào Hộp thư như Messenger và Zalo.
      </p>
      <div className="relative">
        <pre className="whitespace-pre-wrap break-all rounded-lg bg-slate-900 p-3 pr-24 font-mono text-xs text-slate-100">{snippet}</pre>
        <Button className="absolute right-2 top-2 !py-0.5 text-xs" onClick={copy}>{copied ? 'Đã chép' : 'Chép mã'}</Button>
      </div>
      <ul className="list-disc space-y-1 pl-5 text-xs text-slate-600">
        <li>Muốn nút chat nằm bên trái: thêm <code className="font-mono">data-position="left"</code>.</li>
        <li>Mở khung chat từ nút riêng của website (VD "Chat với chúng tôi"): gọi <code className="font-mono">SpaWebchat.open()</code>.</li>
        <li>
          {origins.length
            ? <>Chỉ các website sau hiện được khung chat: <span className="font-mono">{origins.join(', ')}</span>.</>
            : <span className="text-amber-700">Chưa giới hạn website: trang nào chép mã này cũng hiện được khung chat của spa. Nên khai báo tên miền trong "Sửa".</span>}
        </li>
      </ul>
      <a className="inline-block text-sm font-medium text-indigo-700 hover:underline" target="_blank" rel="noreferrer"
        href={`${base}/${encodeURIComponent(account.external_id)}/frame`}>
        Mở thử khung chat trong tab mới ↗
      </a>
      <p className="text-xs text-slate-500">Tin nhắn gửi khi thử cũng vào Hộp thư như khách thật.</p>
    </Modal>
  )
}
