import { useState } from 'react'

import { api } from '../../lib/api.js'
import { addDays, fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ConfirmDialog, Empty, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { dmy, MoneyInput } from '../cashier/common.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { ContentDialog, ContentTable } from './Contents.jsx'
import { CAMPAIGN_BADGE, go, num, PersonSelect, PlatformPicker, platformText, TextBlock } from './common.jsx'

const pct = (v) => (v == null ? '' : `${String(v).replace('.', ',')}%`)

/** "12 / 50 (24%)": what came in against the target of the plan. */
function Against({ value, target, share, format = num }) {
  return (
    <span className="tabular-nums"><span className="font-medium">{format(value)}</span>
      {target ? <span className="text-slate-500"> / {format(target)} ({pct(share)})</span> : <span className="text-slate-400"> · chưa đặt mục tiêu</span>}</span>
  )
}

export default function Campaigns({ options, branches, branch, tz }) {
  const [rows, error] = useLoad(() => api('/marketing/campaigns'), [])
  const [creating, setCreating] = useState(false)
  const names = Object.fromEntries(branches.map((b) => [b.id, b.name]))
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <p className="mr-auto text-sm text-slate-600">Mỗi chiến dịch có kế hoạch, ngân sách và mục tiêu được duyệt trước khi chạy. Kết quả lấy từ khách, lịch hẹn và doanh thu thật.</p>
        {options.can.manage && <Button variant="primary" onClick={() => setCreating(true)}>Lập kế hoạch</Button>}
      </div>
      <ErrorBanner error={error} />
      {rows && !rows.length && <Card className="p-8"><Empty>Chưa có chiến dịch nào.</Empty></Card>}
      {rows?.length > 0 && (
        <Card className="overflow-x-auto">
          <table className="w-full min-w-[52rem] text-sm">
            <thead className="bg-slate-50"><tr><Th>Chiến dịch</Th><Th>Trạng thái</Th><Th>Khách mới</Th><Th>Lịch hẹn</Th><Th>Doanh thu</Th><Th>Chi phí / ngân sách</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((c) => (
                <tr key={c.id}>
                  <Td><a className="font-medium text-indigo-700 hover:underline" href={`#/marketing/${c.id}?view=campaigns`}>{c.name}</a>
                    <div className="text-xs text-slate-500">{c.code} · {dmy(c.start_day)} đến {dmy(c.end_day)} · {names[c.branch_id] || 'Mọi chi nhánh'}</div></Td>
                  <Td><Badge className={CAMPAIGN_BADGE[c.status]}>{c.status_label}</Badge></Td>
                  <Td><Against value={c.results.leads} target={c.target_leads} share={c.results.leads_pct} /></Td>
                  <Td><Against value={c.results.bookings} target={c.target_bookings} share={c.results.bookings_pct} /></Td>
                  <Td><Against value={c.results.revenue_vnd} target={c.target_revenue_vnd} share={c.results.revenue_pct} format={vnd} /></Td>
                  <Td className="tabular-nums">{vnd(c.results.cost_vnd)}<span className="text-slate-500"> / {vnd(c.budget_vnd)}</span></Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
      {creating && <CampaignDialog options={options} branches={branches} branch={branch} tz={tz} onClose={() => setCreating(false)} onSaved={(c) => go(`#/marketing/${c.id}?view=campaigns`)} />}
    </div>
  )
}

const TEXTS = [
  ['objective', 'Mục tiêu', 'VD: 50 khách mới hỏi về niềng răng trong tháng'], ['audience', 'Khách hướng tới', 'VD: 18–30 tuổi, sống gần chi nhánh'],
  ['positioning', 'Định vị', 'Khác gì nơi khác'], ['message', 'Thông điệp', 'Điều khách cần nhớ'], ['resources', 'Nguồn lực', 'Người làm, thiết bị, đơn vị thuê ngoài'],
]

function CampaignDialog({ campaign, options, branches, branch, tz, onClose, onSaved }) {
  const today = todayIn(tz)
  const [form, setForm] = useState(() => ({
    name: '', branch_id: branch.id, objective: '', audience: '', positioning: '', message: '', resources: '', platforms: [], start_day: today,
    end_day: addDays(today, 30), budget_vnd: 0, target_leads: '', target_bookings: '', target_revenue_vnd: 0, owner_user_id: null,
    ...Object.fromEntries(Object.entries(campaign || {}).filter(([, v]) => v != null)), ...(campaign ? { branch_id: campaign.branch_id || '' } : {}),
  }))
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const put = (key) => (value) => setForm((f) => ({ ...f, [key]: value }))
  const save = () => run(async () => {
    const body = {
      ...Object.fromEntries(['name', ...TEXTS.map(([k]) => k)].map((k) => [k, form[k].trim() || null])),
      branch_id: form.branch_id || null, platforms: form.platforms, start_day: form.start_day, end_day: form.end_day, budget_vnd: form.budget_vnd || 0,
      target_leads: Number(form.target_leads) || null, target_bookings: Number(form.target_bookings) || null, target_revenue_vnd: form.target_revenue_vnd || null,
    }
    if (form.owner_user_id) body.owner_user_id = form.owner_user_id
    onSaved(await api(campaign ? `/marketing/campaigns/${campaign.id}` : '/marketing/campaigns', { method: campaign ? 'PATCH' : 'POST', body }))
  })
  return (
    <Modal wide title={campaign ? `Sửa ${campaign.name}` : 'Lập kế hoạch truyền thông'} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.name.trim() || !form.start_day || !form.end_day} onClick={save}>Lưu</Button></>}>
      {campaign && !['draft'].includes(campaign.status) && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Kế hoạch này đã gửi duyệt. Sửa xong phải duyệt lại.</p>}
      <Field label="Tên chiến dịch"><input className={inputClass} value={form.name} maxLength={200} onChange={set('name')} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Chi nhánh"><select className={inputClass} value={form.branch_id} onChange={set('branch_id')}><option value="">Mọi chi nhánh</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></Field>
        <Field label="Người phụ trách"><PersonSelect people={options.people} value={form.owner_user_id} onChange={put('owner_user_id')} empty="Tôi" /></Field>
        <Field label="Từ ngày"><input type="date" className={inputClass} value={form.start_day} onChange={set('start_day')} /></Field>
        <Field label="Đến ngày"><input type="date" className={inputClass} min={form.start_day} value={form.end_day} onChange={set('end_day')} /></Field>
      </div>
      <PlatformPicker value={form.platforms} onChange={put('platforms')} />
      {TEXTS.map(([key, label, placeholder]) => <Field key={key} label={label}><textarea rows={2} className={inputClass} maxLength={5000} placeholder={placeholder} value={form[key]} onChange={set(key)} /></Field>)}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Ngân sách"><MoneyInput value={form.budget_vnd} onChange={put('budget_vnd')} /></Field>
        <Field label="Mục tiêu doanh thu"><MoneyInput value={form.target_revenue_vnd} onChange={put('target_revenue_vnd')} /></Field>
        <Field label="Mục tiêu khách mới"><input type="number" min={0} className={inputClass} value={form.target_leads} onChange={set('target_leads')} /></Field>
        <Field label="Mục tiêu lịch hẹn"><input type="number" min={0} className={inputClass} value={form.target_bookings} onChange={set('target_bookings')} /></Field>
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}

export function CampaignDetail({ id, options, branches, branch, tz }) {
  const [c, error, reload] = useLoad(() => api(`/marketing/campaigns/${id}`), [id])
  const [dialog, setDialog] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  if (!c) return <><ErrorBanner error={error} />{!error && <p className="text-sm text-slate-500">Đang tải…</p>}</>
  const act = (path, body = {}) => run(async () => { await api(`/marketing/campaigns/${id}/${path}`, { method: 'POST', body }); setDialog(null); await reload() })
  const r = c.results
  const manage = options.can.manage
  const open = !['done', 'cancelled'].includes(c.status)
  const facts = [['Nội dung đã đăng', `${r.published} / ${r.contents}`], ['Tiếp cận', num(r.reach)], ['Lượt xem video', num(r.video_views)], ['Tương tác', num(r.interactions)],
    ['Lượt truy cập', num(r.visits)], ['Khách dùng dịch vụ', `${num(r.converted)}${r.conversion_rate_pct == null ? '' : ` (${pct(r.conversion_rate_pct)})`}`],
    ['Chi phí mỗi khách mới', r.cost_per_lead_vnd == null ? '–' : vnd(r.cost_per_lead_vnd)], ['Đã chi so với ngân sách', `${vnd(r.cost_vnd)}${r.budget_used_pct == null ? '' : ` (${pct(r.budget_used_pct)})`}`]]
  return (
    <div className="space-y-4">
      <a className="text-sm text-indigo-700 hover:underline" href="#/marketing?view=campaigns">Tất cả chiến dịch</a>
      <ErrorBanner error={!dialog && actionError} onClose={() => setError(null)} />
      <Card className="p-4">
        <div className="flex flex-wrap items-start gap-3">
          <div className="min-w-0 flex-1 basis-72">
            <div className="flex flex-wrap items-center gap-2"><h2 className="font-semibold text-slate-900">{c.name}</h2><Badge className={CAMPAIGN_BADGE[c.status]}>{c.status_label}</Badge></div>
            <p className="text-sm text-slate-500">{c.code} · {dmy(c.start_day)} đến {dmy(c.end_day)} · {branches.find((b) => b.id === c.branch_id)?.name || 'Mọi chi nhánh'} · phụ trách {c.owner_name || 'chưa giao'}</p>
            {c.decided_by && <p className="text-sm text-slate-500">{c.status === 'draft' ? 'Trả lại' : 'Duyệt'} bởi {c.decided_by} lúc {fmtDateTime(c.decided_at, tz)}{c.decision_note && `: ${c.decision_note}`}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            {c.status === 'pending' && options.can.approve && <><Button variant="primary" disabled={busy} onClick={() => act('approve', { note: null })}>Duyệt</Button><Button onClick={() => setDialog({ type: 'reject', note: '' })}>Yêu cầu sửa</Button></>}
            {manage && c.status === 'draft' && <Button variant="primary" disabled={busy} onClick={() => act('submit')}>Gửi duyệt</Button>}
            {manage && c.status === 'approved' && <Button variant="primary" disabled={busy} onClick={() => act('status', { status: 'running' })}>Bắt đầu chạy</Button>}
            {manage && c.status === 'running' && <Button disabled={busy} onClick={() => setDialog({ type: 'done' })}>Kết thúc</Button>}
            {manage && open && <Button onClick={() => setDialog({ type: 'edit' })}>Sửa kế hoạch</Button>}
            {manage && open && <Button variant="ghost" onClick={() => setDialog({ type: 'cancel' })}>Hủy</Button>}
          </div>
        </div>
      </Card>
      <Card className="overflow-x-auto">
        <h3 className="px-4 pt-3 text-sm font-semibold text-slate-900">Kết quả so với mục tiêu</h3>
        <table className="w-full text-sm">
          <thead><tr><Th>Chỉ tiêu</Th><Th className="text-right">Mục tiêu</Th><Th className="text-right">Đạt được</Th><Th className="text-right">Tỷ lệ</Th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {[['Khách mới', c.target_leads, r.leads, r.leads_pct, num], ['Lịch hẹn', c.target_bookings, r.bookings, r.bookings_pct, num], ['Doanh thu', c.target_revenue_vnd, r.revenue_vnd, r.revenue_pct, vnd]].map(([label, target, value, share, format]) => (
              <tr key={label}><Td>{label}</Td><Td className="text-right tabular-nums">{target ? format(target) : 'Chưa đặt'}</Td><Td className="text-right font-medium tabular-nums">{format(value)}</Td><Td className="text-right tabular-nums">{pct(share) || '–'}</Td></tr>
            ))}
          </tbody>
        </table>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-3 border-t border-slate-100 p-4 sm:grid-cols-4">
          {facts.map(([label, value]) => <div key={label}><dt className="text-xs text-slate-500">{label}</dt><dd className="text-sm font-medium tabular-nums text-slate-900">{value}</dd></div>)}
        </dl>
      </Card>
      <Card className="p-4">
        <h3 className="mb-3 text-sm font-semibold text-slate-900">Kế hoạch</h3>
        <dl className="grid gap-4 md:grid-cols-2">
          <TextBlock label="Kênh">{platformText(c.platforms)}</TextBlock>
          <TextBlock label="Ngân sách">{vnd(c.budget_vnd)}</TextBlock>
          {TEXTS.map(([key, label]) => <TextBlock key={key} label={label}>{c[key]}</TextBlock>)}
        </dl>
      </Card>
      <div className="flex items-center justify-between gap-3"><h3 className="text-sm font-semibold text-slate-900">Nội dung của chiến dịch</h3>
        {manage && open && <Button onClick={() => setDialog({ type: 'content' })}>Thêm nội dung</Button>}</div>
      <ContentTable rows={c.contents} empty="Chưa có nội dung nào trong chiến dịch này." />
      {dialog?.type === 'edit' && <CampaignDialog campaign={c} options={options} branches={branches} branch={branch} tz={tz} onClose={() => setDialog(null)} onSaved={() => { setDialog(null); reload() }} />}
      {dialog?.type === 'content' && <ContentDialog initial={{ campaign_id: c.id, branch_id: c.branch_id }} options={options} branches={branches} branch={branch} onClose={() => setDialog(null)} onSaved={(x) => go(`#/marketing/${x.id}?view=contents`)} />}
      {dialog?.type === 'reject' && (
        <Modal title="Yêu cầu sửa kế hoạch" onClose={() => setDialog(null)}
               footer={<><Button variant="ghost" onClick={() => setDialog(null)}>Thôi</Button><Button variant="primary" disabled={busy || !dialog.note.trim()} onClick={() => act('reject', { note: dialog.note.trim() })}>Gửi</Button></>}>
          <Field label="Cần sửa gì"><textarea rows={3} className={inputClass} maxLength={500} value={dialog.note} onChange={(e) => setDialog({ ...dialog, note: e.target.value })} /></Field>
          <ErrorBanner error={actionError} />
        </Modal>
      )}
      {['done', 'cancel'].includes(dialog?.type) && (
        <ConfirmDialog title={dialog.type === 'done' ? 'Kết thúc chiến dịch' : 'Hủy chiến dịch'} confirmLabel={dialog.type === 'done' ? 'Kết thúc' : 'Hủy chiến dịch'} variant={dialog.type === 'done' ? 'primary' : 'danger'}
                       busy={busy} onCancel={() => setDialog(null)} onConfirm={() => act('status', { status: dialog.type === 'done' ? 'done' : 'cancelled' })}>
          Sau bước này kế hoạch không sửa được nữa. Kết quả vẫn được tính tiếp theo khách của chiến dịch.
        </ConfirmDialog>
      )}
    </div>
  )
}
