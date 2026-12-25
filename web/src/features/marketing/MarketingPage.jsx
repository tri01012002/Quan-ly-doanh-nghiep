import { useState } from 'react'

import { api } from '../../lib/api.js'
import { can, CUSTOMER_SOURCES, LEAD_STATUS, sourceLabel } from '../../lib/labels.js'
import { fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import ContentView from './ContentView.jsx'
import { COUNTRY_NAMES, LANGUAGES } from './common.js'

const canContent = (me) => ['content.edit', 'content.approve', 'content.medical'].some((p) => can(me, p))
const canSources = (me) => ['owner', 'manager', 'marketing', 'telesale', 'receptionist', 'accountant', 'chief_accountant'].includes(me.role)
export const canSeeMarketing = (me) => canContent(me) || (canSources(me) && ['marketing', 'telesale'].includes(me.role))

export default function MarketingPage({ me, branch, view, itemId }) {
  const views = [['content', 'Nội dung', canContent(me)], ['sources', 'Nguồn khách & chi phí', canSources(me)], ['forms', 'Form website', can(me, 'customers.edit')]].filter((v) => v[2])
  const current = views.some(([k]) => k === view) ? view : views[0][0]
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">Marketing</h1>
          <nav className="flex rounded-lg border border-slate-200 bg-white p-0.5 text-sm" aria-label="Phần marketing">
            {views.map(([k, label]) => <a key={k} href={`#/marketing?view=${k}`} aria-current={k === current ? 'page' : undefined}
              className={`rounded-md px-3 py-1 ${k === current ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>{label}</a>)}
          </nav>
          <a href="/site" target="_blank" rel="noreferrer" className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">Mở trang web</a>
        </div>
        {current === 'content' && <ContentView me={me} branch={branch} itemId={itemId} />}
        {current === 'sources' && <Sources branch={branch} />}
        {current === 'forms' && <Forms branch={branch} />}
      </div>
    </div>
  )
}

const pct = (a, b) => (b ? `${Math.round((100 * a) / b)}%` : '—')

function Sources({ branch }) {
  const [month, setMonth] = useState(todayIn(branch.timezone).slice(0, 7))
  const [data, error, reload] = useLoad(() => api('/marketing/report', { params: { month } }), [month])
  const [editing, setEditing] = useState(null)
  const t = data?.totals
  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <div className="w-44"><input type="month" className={inputClass} value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} aria-label="Tháng" /></div>
        {data?.can_edit && <Button onClick={() => setEditing({ source: 'facebook', reach: 0, visits: 0, cost_vnd: 0 })}>Nhập chi phí quảng cáo</Button>}
      </div>
      <ErrorBanner error={error} />
      {data && (
        <>
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50"><tr><Th>Nguồn</Th><Th className="text-right">Tiếp cận</Th><Th className="text-right">Lượt xem</Th><Th className="text-right">Chi phí</Th><Th className="text-right">Khách mới</Th><Th className="text-right">Đặt lịch</Th><Th className="text-right">Đến làm</Th><Th className="text-right">Giá mỗi khách</Th><Th className="text-right">Doanh thu</Th><Th className="text-right">Thu / chi</Th></tr></thead>
              <tbody className="divide-y divide-slate-100 tabular-nums">
                {data.sources.map((r) => (
                  <tr key={r.key} className={data.can_edit ? 'cursor-pointer hover:bg-slate-50' : ''} onClick={() => data.can_edit && setEditing({ ...r, source: r.key })}>
                    <Td className="font-medium">{sourceLabel(r.key)}</Td><Td className="text-right">{r.reach.toLocaleString('vi-VN')}</Td><Td className="text-right">{r.visits.toLocaleString('vi-VN')}</Td>
                    <Td className="text-right">{r.cost_vnd ? vnd(r.cost_vnd) : '—'}</Td><Td className="text-right">{r.leads}</Td><Td className="text-right">{r.booked} <span className="text-xs text-slate-500">{pct(r.booked, r.leads)}</span></Td>
                    <Td className="text-right">{r.came} <span className="text-xs text-slate-500">{pct(r.came, r.leads)}</span></Td><Td className="text-right">{r.cost_per_lead_vnd ? vnd(r.cost_per_lead_vnd) : '—'}</Td>
                    <Td className="text-right">{vnd(r.revenue_vnd)}</Td><Td className="text-right">{r.revenue_per_cost != null ? `${String(r.revenue_per_cost).replace('.', ',')} lần` : '—'}</Td>
                  </tr>
                ))}
                <tr className="bg-slate-50 font-medium"><Td>Tổng</Td><Td className="text-right">{t.reach.toLocaleString('vi-VN')}</Td><Td className="text-right">{t.visits.toLocaleString('vi-VN')}</Td><Td className="text-right">{vnd(t.cost_vnd)}</Td><Td className="text-right">{t.leads}</Td><Td className="text-right">{t.booked}</Td><Td className="text-right">{t.came}</Td><Td /><Td className="text-right">{vnd(t.revenue_vnd)}</Td><Td /></tr>
              </tbody>
            </table>
          </Card>
          <p className="text-xs text-slate-500">Khách, đặt lịch, doanh thu đếm từ hệ thống (khách tạo trong tháng, tiền đã thu đến nay). Tiếp cận, lượt xem, chi phí nhập từ báo cáo của từng nền tảng.</p>
          <div className="grid gap-4 lg:grid-cols-3">
            <Breakdown title="Theo quốc gia" rows={data.countries} name={(k) => COUNTRY_NAMES[k] || k} />
            <Breakdown title="Theo ngôn ngữ" rows={data.languages} name={(k) => LANGUAGES[k] || k} />
            <Breakdown title="Theo chiến dịch" rows={data.campaigns} name={(k) => k} />
          </div>
          <Card className="flex flex-wrap gap-x-6 gap-y-1 p-3 text-sm">
            {Object.entries(data.statuses).map(([k, n]) => <span key={k}><span className="text-slate-500">{LEAD_STATUS[k].label}</span> <b className="tabular-nums">{n}</b></span>)}
          </Card>
        </>
      )}
      {editing && <MetricDialog month={month} row={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); reload() }} />}
    </div>
  )
}

function Breakdown({ title, rows, name }) {
  return (
    <Card>
      <h2 className="border-b border-slate-100 px-4 py-2 text-sm font-semibold text-slate-900">{title}</h2>
      {rows.length === 0 ? <p className="p-4 text-sm text-slate-500">Chưa có dữ liệu.</p> : (
        <table className="w-full text-sm"><thead><tr><Th /><Th className="text-right">Khách</Th><Th className="text-right">Đặt lịch</Th><Th className="text-right">Doanh thu</Th></tr></thead>
          <tbody className="divide-y divide-slate-100 tabular-nums">{rows.map((r) => <tr key={r.key}><Td>{name(r.key)}</Td><Td className="text-right">{r.leads}</Td><Td className="text-right">{r.booked}</Td><Td className="text-right">{vnd(r.revenue_vnd)}</Td></tr>)}</tbody></table>
      )}
    </Card>
  )
}

function MetricDialog({ month, row, onClose, onSaved }) {
  const [form, setForm] = useState({ source: row.source, reach: row.reach, visits: row.visits, cost_vnd: row.cost_vnd })
  const { busy, error, run } = useAction()
  const num = (k) => (e) => setForm({ ...form, [k]: Math.max(0, Number(e.target.value) || 0) })
  return (
    <Modal title={`Chi phí quảng cáo tháng ${month.split('-').reverse().join('/')}`} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy} onClick={() => run(async () => { await api('/marketing/metrics', { method: 'PUT', body: { month, ...form } }); onSaved() })}>Lưu</Button></>}>
      <Field label="Nguồn"><select className={inputClass} value={form.source} onChange={(e) => setForm({ ...form, source: e.target.value })}>{CUSTOMER_SOURCES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      <Field label="Chi phí (đồng)"><input type="number" min={0} className={inputClass} value={form.cost_vnd} onChange={num('cost_vnd')} /></Field>
      <Field label="Số người tiếp cận"><input type="number" min={0} className={inputClass} value={form.reach} onChange={num('reach')} /></Field>
      <Field label="Lượt xem trang"><input type="number" min={0} className={inputClass} value={form.visits} onChange={num('visits')} /></Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}

const FORM_STATUS = { accepted: ['Khách mới', 'bg-emerald-50 text-emerald-700'], existing: ['Khách cũ', 'bg-sky-50 text-sky-800'], spam: ['Nghi rác', 'bg-slate-100 text-slate-600'] }
const SPAM = { hidden_field: 'máy tự điền', too_fast: 'gửi quá nhanh', links: 'nhiều đường link' }

function Forms({ branch }) {
  const [status, setStatus] = useState('')
  const [data, error, reload] = useLoad(() => api('/web-leads', { params: { status } }), [status])
  const { busy, error: actError, run } = useAction()
  const real = (id) => run(async () => { await api(`/web-leads/${id}/not-spam`, { method: 'POST' }); reload() })
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {[['', 'Tất cả 30 ngày'], ...Object.entries(FORM_STATUS).map(([k, [l]]) => [k, `${l} (${data?.counts[k] ?? 0})`])].map(([k, l]) => (
          <button key={k} type="button" aria-pressed={status === k} onClick={() => setStatus(k)} className={`rounded-lg px-2.5 py-1 text-xs font-medium ${status === k ? 'bg-indigo-600 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{l}</button>
        ))}
      </div>
      <ErrorBanner error={error || actError} />
      <Card className="overflow-x-auto">
        {data?.items.length === 0 ? <p className="p-6 text-center text-sm text-slate-500">Chưa có ai gửi form. Bấm “Mở trang web” để gửi thử.</p> : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50"><tr><Th>Lúc</Th><Th>Khách</Th><Th>Quan tâm</Th><Th>Nguồn</Th><Th>Kết quả</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.items || []).map((r) => (
                <tr key={r.id}>
                  <Td className="whitespace-nowrap tabular-nums">{fmtDateTime(r.created_at, branch.timezone)}</Td>
                  <Td><div className="font-medium">{r.full_name}</div><div className="text-xs text-slate-500">{r.phone} · {COUNTRY_NAMES[r.country] || r.country} · {LANGUAGES[r.language]}</div></Td>
                  <Td><div>{r.interest || '—'}</div>{r.message && <div className="max-w-md truncate text-xs text-slate-500" title={r.message}>{r.message}</div>}</Td>
                  <Td>{sourceLabel(r.source)}{r.campaign && <div className="text-xs text-slate-500">{r.campaign}</div>}</Td>
                  <Td><Badge className={FORM_STATUS[r.status][1]}>{FORM_STATUS[r.status][0]}</Badge>{r.spam_reason && <div className="text-xs text-slate-500">{SPAM[r.spam_reason]}</div>}</Td>
                  <Td className="text-right">{r.customer_id ? <a className="text-indigo-700 hover:underline" href={`#/customers/${r.customer_id}`}>Mở hồ sơ</a>
                    : r.status === 'spam' && <Button className="!py-0.5 text-xs" disabled={busy} onClick={() => real(r.id)}>Không phải rác</Button>}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  )
}
