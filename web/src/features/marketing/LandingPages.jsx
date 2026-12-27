import { useState } from 'react'

import { api } from '../../lib/api.js'
import { LEAD_STATUS } from '../../lib/labels.js'
import { addDays, fmtDateTime, todayIn } from '../../lib/time.js'
import { ColumnChart } from '../../components/charts.jsx'
import { Badge, Button, Empty, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Phone } from '../../components/guard.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { customerHref, dayText } from '../dashboard/common.jsx'
import { num } from './common.jsx'

const THEMES = { dental: 'Nha khoa (xanh lá)', aesthetic: 'Thẩm mỹ (hồng)', therapy: 'Massage (nâu đất)' }

/** Sign-up pages on the web: text, services, contact and a form that creates a customer (contract 6.2). */
export default function LandingPages({ me, options, branches, branch, tz }) {
  const [data, error, reload] = useLoad(() => api('/marketing/pages'), [])
  const [dialog, setDialog] = useState(null)
  const [asked, setAsked] = useState(null)
  const { busy, error: actionError, setError, run } = useAction()
  const act = (p, path, body) => run(async () => { await api(`/marketing/pages/${p.id}/${path}`, { method: 'POST', body }); if (path === 'request-approval') setAsked(p.id); await reload() })
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <p className="mr-auto max-w-2xl text-sm text-slate-600">Trang để khách tự đăng ký. Mỗi đơn gửi về thành một khách trong hệ thống, kèm nguồn quảng cáo. Trang chỉ mở sau khi được duyệt.</p>
        <Button variant="primary" onClick={() => setDialog({ type: 'edit' })}>Tạo trang</Button>
      </div>
      <ErrorBanner error={error || actionError} onClose={actionError ? () => setError(null) : undefined} />
      {data && !data.pages.length && <Card className="p-8"><Empty>Chưa có trang đăng ký nào.</Empty></Card>}
      {data?.pages.map((p) => (
        <Card key={p.id} className="p-4">
          <div className="flex flex-wrap items-start gap-3">
            <div className="min-w-0 flex-1 basis-72">
              <div className="flex flex-wrap items-center gap-2"><span className="font-medium text-slate-900">{p.title}</span><Badge className={p.is_published ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-700'}>{p.is_published ? 'Đang mở' : 'Chưa mở'}</Badge></div>
              <p className="break-all text-sm text-slate-500">{p.is_published ? <a className="text-indigo-700 hover:underline" href={p.path} target="_blank" rel="noreferrer">{window.location.origin}{p.path}</a> : `${window.location.origin}${p.path}`}</p>
              <p className="mt-1 text-sm tabular-nums text-slate-700">{data.days} ngày qua: {num(p.views)} lượt xem, {num(p.leads)} đơn đăng ký</p>
              {p.sources.length > 0 && <p className="text-xs text-slate-500">{p.sources.slice(0, 5).map((s) => `${s.source}: ${num(s.views)} xem, ${num(s.leads)} đơn`).join(' · ')}</p>}
            </div>
            <div className="flex flex-wrap gap-2">
              {!p.is_published && (data.can_publish ? <Button variant="primary" disabled={busy} onClick={() => act(p, 'publish', { on: true })}>Duyệt và mở trang</Button>
                : <Button variant="primary" disabled={busy || asked === p.id} onClick={() => act(p, 'request-approval')}>{asked === p.id ? 'Đã gửi duyệt' : 'Gửi duyệt'}</Button>)}
              {p.is_published && <Button disabled={busy} onClick={() => act(p, 'publish', { on: false })}>Tạm đóng</Button>}
              <Button onClick={() => setDialog({ type: 'preview', page: p })}>Xem trước</Button>
              <Button onClick={() => setDialog({ type: 'leads', page: p })}>Đơn đăng ký</Button>
              <Button onClick={() => setDialog({ type: 'edit', page: p })}>Sửa</Button>
            </div>
          </div>
        </Card>
      ))}
      {data?.pages.length > 0 && <Traffic tz={tz} />}
      {dialog?.type === 'edit' && <PageDialog page={dialog.page} mustAsk={!data.can_publish} options={options} branches={branches} branch={branch} onClose={() => setDialog(null)} onSaved={() => { setDialog(null); reload() }} />}
      {dialog?.type === 'leads' && <Leads me={me} page={dialog.page} tz={tz} onClose={() => setDialog(null)} />}
      {dialog?.type === 'preview' && <Preview page={dialog.page} onClose={() => setDialog(null)} />}
    </div>
  )
}

function Traffic({ tz }) {
  const today = todayIn(tz)
  const start = addDays(today, -29)
  const [rows, error] = useLoad(() => api('/marketing/traffic', { params: { start, end: today } }), [start])
  const byDay = {}
  rows?.forEach((r) => { byDay[r.day] ||= [0, 0]; byDay[r.day][0] += r.views; byDay[r.day][1] += r.leads })
  const days = Array.from({ length: 30 }, (_, i) => addDays(start, i))
  const series = (i) => days.map((d) => ({ key: d, label: `${d.slice(8)}/${d.slice(5, 7)}`, title: dayText(d), value: byDay[d]?.[i] || 0 }))
  return (
    <Card className="p-4">
      <ErrorBanner error={error} />
      {rows && <>
        <div className="grid gap-6 md:grid-cols-2">
          <ColumnChart title="Lượt xem mỗi ngày, 30 ngày qua" rows={series(0)} format={(v) => `${num(v)} lượt xem`} />
          <ColumnChart title="Đơn đăng ký mỗi ngày, 30 ngày qua" rows={series(1)} format={(v) => `${num(v)} đơn`} />
        </div>
        <details className="mt-2 text-sm"><summary className="cursor-pointer text-indigo-700">Xem bảng số liệu</summary>
          {!rows.length ? <p className="mt-2 text-slate-500">Chưa có lượt xem nào.</p> : (
            <table className="mt-2 w-full"><thead><tr><Th>Ngày</Th><Th>Trang</Th><Th className="text-right">Lượt xem</Th><Th className="text-right">Đơn</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">{[...rows].reverse().map((r) => <tr key={`${r.day}${r.page}`}><Td>{dayText(r.day)}</Td><Td>{r.page}</Td><Td className="text-right tabular-nums">{num(r.views)}</Td><Td className="text-right tabular-nums">{num(r.leads)}</Td></tr>)}</tbody></table>)}
        </details>
      </>}
    </Card>
  )
}

function Leads({ me, page, tz, onClose }) {
  const [rows, error] = useLoad(() => api(`/marketing/pages/${page.id}/leads`), [page.id])
  return (
    <Modal wide title={`Đơn đăng ký · ${page.title}`} onClose={onClose} footer={<Button variant="ghost" onClick={onClose}>Đóng</Button>}>
      <ErrorBanner error={error} />
      <div className="overflow-x-auto"><table className="w-full text-sm">
        <thead><tr><Th>Lúc</Th><Th>Khách</Th><Th>Lời nhắn</Th><Th>Nguồn</Th><Th>Trạng thái khách</Th></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {rows && !rows.length && <tr><Td colSpan={5} className="text-center text-slate-500">Chưa có đơn nào.</Td></tr>}
          {rows?.map((r) => (
            <tr key={r.id}><Td className="whitespace-nowrap">{fmtDateTime(r.at, tz)}</Td>
              <Td>{r.customer_id ? <a className="font-medium text-indigo-700 hover:underline" href={customerHref(me, r.customer_id)}>{r.customer_name}</a> : r.customer_name}<div className="text-xs text-slate-500"><Phone id={r.customer_id} phone={r.phone} />{!r.is_new_customer && ' · khách cũ'}</div></Td>
              <Td>{r.message || '–'}</Td><Td>{[r.utm_source, r.utm_medium, r.utm_campaign].filter(Boolean).join(' / ') || 'Trực tiếp'}</Td><Td>{LEAD_STATUS[r.lead_status]?.label || r.lead_status}</Td></tr>
          ))}
        </tbody></table></div>
    </Modal>
  )
}

function Preview({ page, onClose }) {
  const [d, error] = useLoad(() => api(`/marketing/pages/${page.id}/preview`), [page.id])
  const heading = (text) => <h3 className="text-sm font-semibold text-slate-900">{text}</h3>
  return (
    <Modal wide title={`Xem trước · ${page.path}`} onClose={onClose} footer={<Button variant="ghost" onClick={onClose}>Đóng</Button>}>
      <ErrorBanner error={error} />
      {d && (
        <div className="space-y-4 text-sm text-slate-800">
          <p className="text-slate-500">Đây là phần nội dung khách sẽ thấy; màu và cách trình bày hiện đúng sau khi mở trang.</p>
          <div><p className="font-medium text-slate-500">{d.brand}</p><h2 className="text-xl font-semibold text-slate-900">{d.title}</h2>{d.intro && <p className="mt-1">{d.intro}</p>}</div>
          {d.body && <p className="whitespace-pre-wrap">{d.body}</p>}
          {d.services.length > 0 && <div>{heading('Dịch vụ')}<ul className="mt-1 list-disc pl-5">{d.services.map((s) => <li key={s.id}>{s.name}{s.price_vnd != null && `, ${num(s.price_vnd)}đ`}</li>)}</ul></div>}
          {d.team.length > 0 && <div>{heading('Đội ngũ')}<ul className="mt-1 list-disc pl-5">{d.team.map((p) => <li key={p.name}>{p.name}, {p.role}</li>)}</ul></div>}
          {d.places.length > 0 && <div>{heading('Địa chỉ và liên hệ')}<ul className="mt-1 list-disc pl-5">{d.places.map((p) => <li key={p.name}>{[p.name, p.address, p.phone, p.hours].filter(Boolean).join(' · ')}</li>)}</ul></div>}
          <div>{heading(`Mẫu đăng ký: ${d.button_label}`)}<p>Họ tên, số điện thoại, dịch vụ quan tâm, lời nhắn, ô đồng ý dùng thông tin.</p><p className="mt-1 whitespace-pre-wrap text-xs text-slate-500">{d.privacy_text}</p></div>
          <div>{heading('Cuối trang')}<p>{d.company ? [d.company.name, d.company.tax_code && `MST ${d.company.tax_code}`, d.company.address].filter(Boolean).join(' · ') : 'Chưa gắn công ty: vào Cấu hình, mục Chi nhánh để khai báo.'}</p>{d.legal_text && <p className="whitespace-pre-wrap">{d.legal_text}</p>}</div>
        </div>
      )}
    </Modal>
  )
}

const slugOf = (text) => text.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 80)

function PageDialog({ page, mustAsk, branches, branch, onClose, onSaved }) {
  const [services] = useLoad(() => api('/services'), [])
  const [companies] = useLoad(() => api('/companies').catch(() => []), [])
  const [campaigns] = useLoad(() => api('/marketing/campaigns'), [])
  const [form, setForm] = useState(() => ({
    title: page?.title || '', slug: page?.slug || '', brand: page?.brand || '', intro: page?.intro || '', body: page?.body || '', theme: page?.theme || 'aesthetic',
    branch_id: page ? page.branch_id || '' : branch.id, company_id: page?.company_id || '', campaign_id: page?.campaign_id || '', service_ids: page?.service_ids || [],
    show_prices: page?.show_prices ?? false, show_team: page?.show_team ?? false, legal_text: page?.legal_text || '', privacy_text: page?.privacy_text || '',
    button_label: page?.button_label || 'Đăng ký tư vấn', thank_you: page?.thank_you || '',
  }))
  const [ownSlug, setOwnSlug] = useState(Boolean(page))
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))
  const save = () => run(async () => {
    const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, typeof v === 'string' ? v.trim() || null : v]))
    await api(page ? `/marketing/pages/${page.id}` : '/marketing/pages', { method: page ? 'PATCH' : 'POST', body })
    onSaved()
  })
  return (
    <Modal wide title={page ? `Sửa ${page.title}` : 'Tạo trang đăng ký'} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.title.trim() || !form.slug.trim() || !form.privacy_text.trim() || !(form.branch_id || form.company_id)} onClick={save}>Lưu</Button></>}>
      {page?.is_published && mustAsk && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Trang đang mở. Lưu thay đổi thì trang tạm đóng cho đến khi được duyệt lại.</p>}
      <Field label="Tiêu đề"><input className={inputClass} maxLength={200} value={form.title} onChange={(e) => { const title = e.target.value; setForm((f) => ({ ...f, title, slug: ownSlug ? f.slug : slugOf(title) })) }} /></Field>
      <Field label="Địa chỉ trang" hint={`${window.location.origin}/l/${form.slug || '…'}`}><input className={inputClass} maxLength={80} value={form.slug} onChange={(e) => { setOwnSlug(true); setForm({ ...form, slug: e.target.value }) }} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Chi nhánh"><select className={inputClass} value={form.branch_id} onChange={set('branch_id')}><option value="">Theo công ty</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></Field>
        <Field label="Công ty" hint="Thông tin pháp lý ở cuối trang"><select className={inputClass} value={form.company_id} onChange={set('company_id')}><option value="">Theo chi nhánh</option>{companies?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
        <Field label="Màu trang"><select className={inputClass} value={form.theme} onChange={set('theme')}>{Object.entries(THEMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        <Field label="Chiến dịch" hint="Khách từ trang được tính cho chiến dịch này"><select className={inputClass} value={form.campaign_id} onChange={set('campaign_id')}><option value="">Không gắn</option>{campaigns?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
      </div>
      <Field label="Tên thương hiệu trên trang" hint="Để trống thì lấy theo công ty"><input className={inputClass} maxLength={200} value={form.brand} onChange={set('brand')} /></Field>
      <Field label="Lời giới thiệu ngắn"><textarea rows={2} className={inputClass} maxLength={1000} value={form.intro} onChange={set('intro')} /></Field>
      <Field label="Nội dung" hint="Cách đoạn bằng một dòng trống. Không cam kết kết quả điều trị."><textarea rows={6} className={inputClass} maxLength={20000} value={form.body} onChange={set('body')} /></Field>
      <fieldset><legend className="mb-1 text-sm font-medium text-slate-700">Dịch vụ hiện trên trang</legend>
        <div className="grid max-h-44 gap-1 overflow-y-auto rounded-lg border border-slate-300 p-2 sm:grid-cols-2">
          {services?.filter((s) => s.is_active !== false).map((s) => <label key={s.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.service_ids.includes(s.id)} onChange={(e) => setForm((f) => ({ ...f, service_ids: e.target.checked ? [...f.service_ids, s.id] : f.service_ids.filter((x) => x !== s.id) }))} />{s.name}</label>)}
        </div></fieldset>
      <div className="flex flex-wrap gap-4 text-sm">
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.show_prices} onChange={set('show_prices')} />Hiện giá dịch vụ</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={form.show_team} onChange={set('show_team')} />Hiện tên bác sĩ, kỹ thuật viên</label>
      </div>
      <Field label="Thông báo về dữ liệu cá nhân" hint="Bắt buộc. Nói rõ dùng thông tin để làm gì, giữ bao lâu, khách liên hệ ai để xem hoặc xóa."><textarea rows={4} className={inputClass} maxLength={5000} value={form.privacy_text} onChange={set('privacy_text')} /></Field>
      <Field label="Thông tin pháp lý thêm" hint="VD: số giấy phép hoạt động khám chữa bệnh"><textarea rows={2} className={inputClass} maxLength={5000} value={form.legal_text} onChange={set('legal_text')} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Chữ trên nút gửi"><input className={inputClass} maxLength={60} value={form.button_label} onChange={set('button_label')} /></Field>
        <Field label="Lời cảm ơn sau khi gửi"><input className={inputClass} maxLength={500} value={form.thank_you} onChange={set('thank_you')} /></Field>
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}
