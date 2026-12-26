import { can } from '../../lib/labels.js'
import { useRef, useState } from 'react'

import { api, apiText, saveText } from '../../lib/api.js'
import { fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { dmy, Tile } from '../cashier/common.jsx'
import { ISSUED, rateText, STATUS, STATUS_FILTERS, thisMonth } from './common.js'
import { AdjustDialog, AuthorityDialog, EditDraftDialog, ReplaceDialog } from './InvoiceDialogs.jsx'


export default function InvoicesPage({ me, branch, invoiceId, view }) {
  const canTax = can(me, 'tax.view') && me.all_branches
  const current = invoiceId ? 'detail' : view === 'day' ? 'day' : view === 'tax' && canTax ? 'tax' : 'list'
  const views = [['list', 'Danh sách'], ['day', 'Cuối ngày'], ...(canTax ? [['tax', 'Thuế']] : [])]
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">Hóa đơn điện tử</h1>
          <nav className="flex rounded-lg border border-slate-200 bg-white p-0.5 text-sm" aria-label="Xem">
            {views.map(([key, label]) => (
              <a key={key} href={`#/invoices?view=${key}`} aria-current={current === key ? 'page' : undefined}
                 className={`rounded-md px-3 py-1 ${current === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>{label}</a>
            ))}
          </nav>
        </div>
        {current === 'detail' && <Detail key={invoiceId} me={me} branch={branch} invoiceId={invoiceId} />}
        {current === 'list' && <List me={me} branch={branch} />}
        {current === 'day' && <EndOfDay me={me} branch={branch} />}
        {current === 'tax' && <Tax branch={branch} />}
      </div>
    </div>
  )
}

function Warnings({ settings, me }) {
  if (!settings) return null
  if (!settings.configured) {
    return (
      <Card className="p-4 text-sm text-slate-700">
        Chưa khai báo thông tin công ty để lập hóa đơn.{' '}
        {can(me, 'invoices.configure') ? <a className="text-indigo-700 hover:underline" href="#/settings/invoices">Vào Cấu hình → Hóa đơn & thuế</a>
          : 'Nhờ chủ spa vào Cấu hình → Hóa đơn & thuế.'}
      </Card>
    )
  }
  if (!settings.warnings?.length) return null
  return (
    <div role="status" className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
      {settings.warnings.map((w) => <p key={w}><span aria-hidden="true">▲ </span>{w}</p>)}
    </div>
  )
}

const SEND_OUTCOME = { accepted: 'Được nhận, có mã', rejected: 'Bị từ chối', already_accepted: 'Đã nhận trước đó, không phát hành lại', pending: 'Đã nhận, chờ cấp mã', error: 'Chưa gửi được, sẽ tự gửi lại' }

const StatusBadge = ({ status }) => <Badge className={STATUS[status]?.badge}>{STATUS[status]?.label || status}</Badge>

function List({ me, branch }) {
  const today = todayIn(branch.timezone)
  const [month, setMonth] = useState(thisMonth(today))
  const [status, setStatus] = useState('')
  const [data, error] = useLoad(() => api('/invoices', { params: { branch_id: branch.id, month, status } }), [branch.id, month, status], LIVE)
  const total = (data?.invoices || []).filter((i) => ISSUED.includes(i.status)).reduce((s, i) => s + i.total_vnd, 0)
  return (
    <>
      <Warnings settings={data?.settings} me={me} />
      <ErrorBanner error={error} />
      {data && (
        <div className="grid gap-3 sm:grid-cols-4">
          <Tile label="Đang soạn" value={data.drafts} sub="Chưa ký" />
          <Tile label="Chờ mã CQT" value={data.waiting} sub="Đã ký, chưa có mã" tone={data.waiting ? 'text-amber-700' : ''} />
          <Tile label="Bị từ chối" value={data.rejected} sub="Sửa rồi ký lại" tone={data.rejected ? 'text-rose-700' : ''} />
          <Tile label="Đã xuất trong tháng" value={vnd(total)} sub="Gồm thuế" />
        </div>
      )}
      {data?.settings?.configured && (
        <div role="status" className={`flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg px-3 py-2 text-sm ${data.unbilled.count ? 'bg-amber-50 text-amber-900' : 'bg-emerald-50 text-emerald-800'}`}>
          <span>{data.unbilled.count ? `Còn ${data.unbilled.count} dịch vụ đã làm chưa có hóa đơn, ${vnd(data.unbilled.amount_vnd)}.` : 'Mọi dịch vụ đã làm đều có hóa đơn.'}</span>
          <span>{data.settings.auto_issue === 'paid' ? 'Đang tự xuất khi khách trả đủ.' : data.settings.auto_issue === 'completed' ? 'Đang tự xuất khi làm xong dịch vụ.' : 'Chưa bật tự xuất hóa đơn.'}
            {data.settings.auto_summary && ` Phần còn lại tự gom lúc ${data.settings.auto_summary_time}.`}</span>
          {can(me, 'invoices.configure') && <a className="underline" href="#/settings/invoices">Đổi cách xuất</a>}
        </div>
      )}
      <Card className="overflow-x-auto">
        <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 p-3">
          <div className="w-40"><input type="month" className={inputClass} value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} aria-label="Tháng" /></div>
          <div className="w-52">
            <select className={inputClass} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Trạng thái">
              {STATUS_FILTERS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </select>
          </div>
          <a href="#/invoices?view=day" className="ml-auto text-sm text-indigo-700 hover:underline">Lập hóa đơn tổng cuối ngày →</a>
        </div>
        {data?.invoices.length === 0 ? (
          <p className="p-6 text-center text-sm text-slate-500">Chưa có hóa đơn nào. Xuất cho khách ở Thu ngân → hồ sơ khách, hoặc lập hóa đơn tổng cuối ngày.</p>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50"><tr><Th>Số</Th><Th>Ngày</Th><Th>Người mua</Th><Th>Loại</Th><Th className="text-right">Tổng tiền</Th><Th className="text-right">Thuế GTGT</Th><Th>Trạng thái</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.invoices || []).map((i) => (
                <tr key={i.id} className="cursor-pointer hover:bg-slate-50" onClick={() => { window.location.hash = `#/invoices/${i.id}` }}>
                  <Td><a href={`#/invoices/${i.id}`} className="font-medium text-indigo-700 hover:underline">{i.number ? i.number_text : 'Nháp'}</a>
                    {i.is_test && <Badge className="ml-1 bg-amber-100 text-amber-800">Thử</Badge>}</Td>
                  <Td className="tabular-nums">{dmy(i.issue_day) || '—'}</Td>
                  <Td>{i.buyer_company || i.buyer_name || '—'}{i.summary_day && <span className="block text-xs text-slate-500">Dịch vụ ngày {dmy(i.summary_day)}</span>}</Td>
                  <Td>{i.kind_text}{i.is_auto && <span className="block text-xs text-slate-500">Tự động</span>}</Td>
                  <Td className="text-right tabular-nums">{vnd(i.total_vnd)}</Td>
                  <Td className="text-right tabular-nums">{vnd(i.vat_vnd)}</Td>
                  <Td><StatusBadge status={i.status} /></Td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </>
  )
}

function Detail({ me, branch, invoiceId }) {
  const [inv, error, reload] = useLoad(() => api(`/invoices/${invoiceId}`), [invoiceId])
  const [page, pageError, reloadPage] = useLoad(() => apiText(`/invoices/${invoiceId}/html`), [invoiceId])
  const [dialog, setDialog] = useState(null)
  const [check, setCheck] = useState(null)
  const frame = useRef(null)
  const { busy, error: actError, run } = useAction()
  const tz = branch.timezone
  const corrector = can(me, 'invoices.correct')
  const refresh = () => { reload(); reloadPage(); setCheck(null) }
  const opened = (other) => { setDialog(null); window.location.hash = `#/invoices/${other.id}` }
  const saved = () => { setDialog(null); refresh() }

  if (error) return <ErrorBanner error={error} />
  if (!inv) return null
  const editable = ['draft', 'rejected'].includes(inv.status)
  const issued = ISSUED.includes(inv.status)
  const waiting = ['signed', 'sent'].includes(inv.status) && inv.gateway === 'manual'
  const pending = inv.corrections?.some((c) => c.status === 'draft')

  const issue = () => run(async () => { await api(`/invoices/${inv.id}/issue`, { method: 'POST' }); refresh() })
  const remove = () => run(async () => {
    if (!window.confirm('Xóa hóa đơn nháp này? Các dịch vụ trong đó quay lại danh sách chưa lập hóa đơn.')) return
    await api(`/invoices/${inv.id}`, { method: 'DELETE' })
    window.location.hash = '#/invoices'
  })
  const downloadXml = () => run(async () => saveText(await apiText(`/invoices/${inv.id}/xml`), `${inv.number_text}.xml`))
  const verify = () => run(async () => setCheck(await api(`/invoices/${inv.id}/verify`)))

  return (
    <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
      <div className="space-y-3">
        <a href="#/invoices" className="text-sm text-indigo-700 hover:underline">← Danh sách hóa đơn</a>
        <Card className="space-y-3 p-4 text-sm">
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="text-xs text-slate-500">{inv.kind_text}{inv.is_auto && ', hệ thống tự xuất'}</div>
              <div className="text-lg font-semibold text-slate-900">{inv.number ? inv.number_text : 'Chưa có số (nháp)'}</div>
            </div>
            <StatusBadge status={inv.status} />
          </div>
          <dl className="grid grid-cols-[7rem_1fr] gap-x-2 gap-y-1">
            <dt className="text-slate-500">Người mua</dt><dd>{inv.buyer_company || inv.buyer_name || '—'}</dd>
            {inv.buyer_tax_code && <><dt className="text-slate-500">MST</dt><dd>{inv.buyer_tax_code}</dd></>}
            <dt className="text-slate-500">Tổng tiền</dt><dd className="font-semibold tabular-nums">{vnd(inv.total_vnd)}</dd>
            <dt className="text-slate-500">Thuế GTGT</dt><dd className="tabular-nums">{vnd(inv.vat_vnd)}</dd>
            {inv.signed_at && <><dt className="text-slate-500">Ký lúc</dt><dd>{fmtDateTime(inv.signed_at, tz)}</dd></>}
            {inv.authority_code && <><dt className="text-slate-500">Mã CQT</dt><dd className="break-all font-mono text-xs">{inv.authority_code}</dd></>}
            {inv.lookup_code && issued && <><dt className="text-slate-500">Tra cứu</dt>
              <dd><a className="font-mono text-xs text-indigo-700 hover:underline" href={`/tra-cuu/${inv.lookup_code}`} target="_blank" rel="noreferrer">{inv.lookup_code}</a></dd></>}
            {inv.correction_reason && <><dt className="text-slate-500">Lý do</dt><dd>{inv.correction_reason}</dd></>}
          </dl>
          {inv.gateway_message && (
            <p className={`rounded-lg px-3 py-2 ${inv.status === 'rejected' ? 'bg-rose-50 text-rose-800' : 'bg-slate-50 text-slate-600'}`}>{inv.gateway_message}</p>
          )}
          {inv.send_history?.length > 0 && (
            <div>
              <div className="text-slate-500">Lịch sử gửi</div>
              <ol className="space-y-0.5 text-xs">
                {inv.send_history.map((h) => (
                  <li key={h.attempt} className={['rejected', 'error'].includes(h.outcome) ? 'text-rose-700' : 'text-emerald-700'}>
                    Lần {h.attempt} · {fmtDateTime(h.at, tz)} · {SEND_OUTCOME[h.outcome] || h.outcome}
                    {h.error_code && <> · mã lỗi <span className="font-mono">{h.error_code}</span></>}
                    {h.message && <span className="text-slate-600"> · {h.message}</span>}
                  </li>
                ))}
              </ol>
            </div>
          )}
          {inv.related && (
            <p>{inv.kind === 'replacement' ? 'Thay thế cho' : 'Điều chỉnh cho'}{' '}
              <a className="text-indigo-700 hover:underline" href={`#/invoices/${inv.related.id}`}>{inv.related.number_text}</a></p>
          )}
          {inv.corrections?.length > 0 && (
            <div>
              <div className="text-slate-500">Thay thế / điều chỉnh</div>
              {inv.corrections.map((c) => (
                <a key={c.id} className="mr-2 text-indigo-700 hover:underline" href={`#/invoices/${c.id}`}>
                  {c.kind_text} {c.number ? c.number_text : '(nháp)'}</a>
              ))}
            </div>
          )}
        </Card>

        <Card className="flex flex-wrap gap-2 p-3">
          {editable && can(me, 'invoices.issue') && <Button variant="primary" disabled={busy} onClick={issue}>{inv.status === 'rejected' ? 'Ký & gửi lại' : 'Ký & gửi'}</Button>}
          {editable && can(me, 'invoices.edit') && <Button disabled={busy} onClick={() => setDialog('edit')}>Sửa</Button>}
          {inv.status === 'draft' && can(me, 'invoices.edit') && <Button variant="danger" disabled={busy} onClick={remove}>Xóa nháp</Button>}
          {waiting && can(me, 'invoices.issue') && <Button variant="primary" onClick={() => setDialog('authority')}>Ghi kết quả CQT</Button>}
          {can(me, 'invoices.issue') && inv.gateway === 'api' && ['signed', 'sent'].includes(inv.status) && <Button variant="primary" disabled={busy} onClick={() => run(async () => { await api(`/invoices/${inv.id}/resend`, { method: 'POST' }); refresh() })}>Gửi lại ngay</Button>}
          <Button disabled={!page} onClick={() => frame.current?.contentWindow?.print()}>In</Button>
          {inv.has_xml && <Button disabled={busy} onClick={downloadXml}>Tải XML</Button>}
          {inv.has_xml && <Button disabled={busy} onClick={verify}>Kiểm tra chữ ký</Button>}
          {issued && corrector && !pending && inv.kind !== 'adjustment' && <Button onClick={() => setDialog('replace')}>Thay thế</Button>}
          {issued && corrector && !pending && <Button onClick={() => setDialog('adjust')}>Điều chỉnh</Button>}
        </Card>
        {waiting && (
          <p className="text-xs text-slate-500">Gửi tay: tải XML, nộp qua cổng của cơ quan thuế hoặc T-VAN, rồi ghi mã (hoặc lý do bị từ chối) vào đây.</p>
        )}
        {check && (
          <div role="status" className={`rounded-lg px-3 py-2 text-sm ${check.valid ? 'bg-emerald-50 text-emerald-800' : 'bg-rose-50 text-rose-800'}`}>
            {check.valid ? '✓ Chữ ký hợp lệ, nội dung chưa bị sửa sau khi ký.' : '✕ Chữ ký không khớp: nội dung đã bị sửa hoặc chữ ký hỏng.'}
            <span className="mt-1 block break-all text-xs opacity-80">{check.subject}</span>
          </div>
        )}
        <ErrorBanner error={actError} />
      </div>

      <Card className="overflow-hidden">
        <ErrorBanner error={pageError} />
        {page && (
          <iframe ref={frame} title={`Hóa đơn ${inv.number_text}`} srcDoc={page} sandbox="allow-same-origin allow-modals"
                  className="h-[60rem] w-full border-0 bg-white" />
        )}
      </Card>

      {dialog === 'edit' && <EditDraftDialog invoice={inv} onClose={() => setDialog(null)} onSaved={saved} />}
      {dialog === 'authority' && <AuthorityDialog invoice={inv} onClose={() => setDialog(null)} onSaved={saved} />}
      {dialog === 'replace' && <ReplaceDialog invoice={inv} onClose={() => setDialog(null)} onSaved={opened} />}
      {dialog === 'adjust' && <AdjustDialog invoice={inv} onClose={() => setDialog(null)} onSaved={opened} />}
    </div>
  )
}

/** Patients who take no invoice: one summary invoice per day for their work (điểm n khoản 4 Điều 9 NĐ 123). */
function EndOfDay({ me, branch }) {
  const [data, error, reload] = useLoad(() => api('/invoices/unbilled', { params: { branch_id: branch.id } }), [branch.id], LIVE)
  const [open, setOpen] = useState(null)
  const { busy, error: actError, run } = useAction()
  const summarize = (day) => run(async () => {
    const draft = await api('/invoices/day-summary', { method: 'POST', body: { branch_id: branch.id, day } })
    await api(`/invoices/${draft.id}/issue`, { method: 'POST' })
    reload()
    window.location.hash = `#/invoices/${draft.id}`
  })
  if (error) return <><Warnings settings={{ configured: false }} me={me} /><ErrorBanner error={error} /></>
  if (!data) return null
  return (
    <>
      <p className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600">
        Khách không lấy hóa đơn: cuối mỗi ngày lập <b>một hóa đơn tổng</b> cho các dịch vụ đã làm mà chưa xuất hóa đơn
        (người mua ghi "Người mua không lấy hóa đơn"). Khách cần hóa đơn riêng thì xuất ở Thu ngân → hồ sơ khách trước khi lập hóa đơn tổng.
      </p>
      <ErrorBanner error={actError} />
      {data.days.length === 0 ? (
        <Card className="p-6 text-center text-sm text-slate-500">Mọi dịch vụ đã làm đều đã có hóa đơn.</Card>
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50"><tr><Th>Ngày</Th><Th className="text-right">Số dịch vụ</Th><Th className="text-right">Tiền</Th><Th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {data.days.map((d) => (
                <DayRow key={d.day} row={d} work={data.work.filter((w) => w.work_day === d.day)} busy={busy}
                        open={open === d.day} onToggle={() => setOpen(open === d.day ? null : d.day)} onSummarize={() => summarize(d.day)} />
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </>
  )
}

function DayRow({ row, work, open, busy, onToggle, onSummarize }) {
  return (
    <>
      <tr>
        <Td><button type="button" className="text-indigo-700 hover:underline" onClick={onToggle} aria-expanded={open}>{open ? '▾' : '▸'} {dmy(row.day)}</button></Td>
        <Td className="text-right tabular-nums">{row.count}</Td>
        <Td className="text-right tabular-nums">{vnd(row.amount_vnd)}</Td>
        <Td className="text-right"><Button variant="primary" className="!py-1 text-xs" disabled={busy} onClick={onSummarize}>Lập & ký hóa đơn tổng</Button></Td>
      </tr>
      {open && work.map((w) => (
        <tr key={w.key} className="bg-slate-50/60 text-slate-600">
          <Td className="pl-8">{w.customer_name}</Td>
          <Td className="text-right">{w.name}</Td>
          <Td className="text-right tabular-nums">{vnd(w.amount_vnd)}</Td>
          <Td className="text-right text-xs">thuế {rateText(w.vat_rate)}{w.customer_id && <a className="ml-2 text-indigo-700 hover:underline" href={`#/cashier/${w.customer_id}`}>Xuất riêng</a>}</Td>
        </tr>
      ))}
    </>
  )
}

function quarterOf(day) {
  return `${day.slice(0, 4)}-Q${Math.floor((Number(day.slice(5, 7)) - 1) / 3) + 1}`
}

function Tax({ branch }) {
  const today = todayIn(branch.timezone)
  const [period, setPeriod] = useState(thisMonth(today))
  const [year, setYear] = useState(Number(today.slice(0, 4)))
  const [vat, vatError] = useLoad(() => api('/tax/vat', { params: { period } }), [period])
  const [cit, citError] = useLoad(() => api('/tax/income', { params: { year } }), [year])
  const months = Array.from({ length: 12 }, (_, i) => {
    const d = new Date(`${today.slice(0, 7)}-01T00:00:00Z`)
    d.setUTCMonth(d.getUTCMonth() - i)
    return d.toISOString().slice(0, 7)
  })
  const quarters = [...new Set(months.map((m) => quarterOf(`${m}-01`)))]
  return (
    <>
      <Card className="space-y-4 overflow-x-auto p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-base font-semibold text-slate-900">Thuế GTGT</h2>
          <div className="w-52">
            <select className={inputClass} value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Kỳ kê khai">
              <optgroup label="Theo tháng">{months.map((m) => <option key={m} value={m}>Tháng {m.slice(5)}/{m.slice(0, 4)}</option>)}</optgroup>
              <optgroup label="Theo quý">{quarters.map((q) => <option key={q} value={q}>Quý {q.slice(6)}/{q.slice(0, 4)}</option>)}</optgroup>
            </select>
          </div>
        </div>
        <ErrorBanner error={vatError} />
        {vat && (
          <>
            <div className="grid gap-3 sm:grid-cols-4">
              <Tile label="Thuế đầu ra" value={vnd(vat.output_vat_vnd)} sub={`${vat.invoices} hóa đơn`} />
              <Tile label="Thuế đầu vào được trừ" value={vnd(vat.deductible_input_vat_vnd)}
                    sub={vat.taxable_share_pct < 100 ? `${String(vat.taxable_share_pct).replace('.', ',')}% của ${vnd(vat.input_vat_vnd)}` : `Từ ${vnd(vat.input_vat_vnd)}`} />
              <Tile label="Phải nộp (ước tính)" value={vnd(vat.vat_payable_vnd)} tone={vat.vat_payable_vnd ? 'text-rose-700' : ''} />
              <Tile label="Còn được trừ kỳ sau" value={vnd(vat.vat_carried_forward_vnd)} />
            </div>
            <table className="w-full text-sm">
              <thead className="bg-slate-50"><tr><Th>Thuế suất</Th><Th className="text-right">Doanh thu chưa thuế</Th><Th className="text-right">Thuế GTGT</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {vat.by_rate.map((r) => (
                  <tr key={r.rate}><Td>{rateText(r.rate)}</Td><Td className="text-right tabular-nums">{vnd(r.net_vnd)}</Td><Td className="text-right tabular-nums">{vnd(r.tax_vnd)}</Td></tr>
                ))}
                <tr className="text-slate-600"><Td>Thuế đầu vào: hàng nhập kho / chi phí</Td><Td /><Td className="text-right tabular-nums">{vnd(vat.input_goods_vat_vnd)} / {vnd(vat.input_costs_vat_vnd)}</Td></tr>
              </tbody>
            </table>
            <Notes notes={vat.notes} />
          </>
        )}
      </Card>

      <Card className="space-y-4 overflow-x-auto p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-base font-semibold text-slate-900">Thuế thu nhập doanh nghiệp tạm tính</h2>
          <div className="w-32">
            <select className={inputClass} value={year} onChange={(e) => setYear(Number(e.target.value))} aria-label="Năm">
              {[0, 1, 2].map((n) => Number(today.slice(0, 4)) - n).map((y) => <option key={y} value={y}>{y}</option>)}
            </select>
          </div>
        </div>
        <ErrorBanner error={citError} />
        {cit && (
          <>
            <table className="w-full text-sm">
              <thead className="bg-slate-50"><tr><Th>Quý</Th><Th className="text-right">Doanh thu</Th><Th className="text-right">Lãi ròng</Th><Th className="text-right">Thuế {cit.rate_pct}%</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {cit.quarters.map((q) => (
                  <tr key={q.quarter}>
                    <Td>Quý {q.quarter}{q.partial && <span className="text-xs text-slate-500"> (đến {dmy(q.end_day)})</span>}</Td>
                    <Td className="text-right tabular-nums">{vnd(q.revenue_vnd)}</Td>
                    <Td className={`text-right tabular-nums ${q.profit_vnd < 0 ? 'text-rose-700' : ''}`}>{q.profit_vnd < 0 ? '−' : ''}{vnd(Math.abs(q.profit_vnd))}</Td>
                    <Td className="text-right tabular-nums">{vnd(q.tax_vnd)}</Td>
                  </tr>
                ))}
                <tr className="font-semibold">
                  <Td>Cả năm</Td><Td />
                  <Td className={`text-right tabular-nums ${cit.profit_vnd < 0 ? 'text-rose-700' : ''}`}>{cit.profit_vnd < 0 ? '−' : ''}{vnd(Math.abs(cit.profit_vnd))}</Td>
                  <Td className="text-right tabular-nums">{vnd(cit.tax_vnd)}</Td>
                </tr>
              </tbody>
            </table>
            <Notes notes={cit.notes} />
          </>
        )}
      </Card>
    </>
  )
}

function Notes({ notes }) {
  if (!notes?.length) return null
  return (
    <ul className="space-y-1 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
      {notes.map((n) => <li key={n}>• {n}</li>)}
    </ul>
  )
}
