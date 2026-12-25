import { useState } from 'react'

import { api, apiText, saveText } from '../../lib/api.js'
import { fmtDateTime, todayIn, vnd } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, Td, Th, useAction, useLoad } from '../settings/common.jsx'
import { dmy, Tile } from '../cashier/common.jsx'
import { PeriodLock } from '../cashier/PeriodLock.jsx'
import ChangesSection from '../settings/ChangesSection.jsx'
import History from '../commission/History.jsx'
import { can } from '../../lib/labels.js'

// Owner, managers and accountants of the whole company see it; owner and accountants run it (server checks the same).
export const ACCOUNTING_ROLES = ['owner', 'manager', 'accountant', 'chief_accountant']
export const canSeeAccounting = (me) => ACCOUNTING_ROLES.includes(me.role) && (!me.branch_id || me.role === 'owner')

const STATUS_BADGE = {
  pending: 'bg-amber-50 text-amber-800', sent: 'bg-emerald-50 text-emerald-700', failed: 'bg-rose-50 text-rose-700',
  blocked: 'bg-orange-50 text-orange-800', superseded: 'bg-slate-100 text-slate-500',
}
const ISSUE_BADGE = {
  mismatch: 'bg-rose-50 text-rose-700', failed: 'bg-rose-50 text-rose-700', invalid: 'bg-orange-50 text-orange-800',
  blocked: 'bg-orange-50 text-orange-800', pending: 'bg-amber-50 text-amber-800', not_synced: 'bg-amber-50 text-amber-800',
  missing_remote: 'bg-rose-50 text-rose-700', orphan: 'bg-violet-50 text-violet-700', duplicate: 'bg-rose-50 text-rose-700',
}
const TAX_STATUS = {
  draft: ['Chưa lập', 'bg-slate-100 text-slate-700'], prepared: ['Đã lập, chờ kiểm tra', 'bg-amber-50 text-amber-800'],
  checked: ['Đã kiểm tra, chờ duyệt', 'bg-sky-50 text-sky-800'], approved: ['Đã duyệt, khóa số liệu', 'bg-emerald-50 text-emerald-700'],
}
const VIEWS = [['sync', 'Đồng bộ'], ['reconcile', 'Đối soát'], ['ledger', 'Sổ kế toán'], ['mapping', 'Ánh xạ trường'], ['tax', 'Khóa số liệu thuế'],
  ['period', 'Khóa sổ kỳ'], ['changes', 'Lịch sử thao tác']]
const money = (v) => (typeof v === 'number' ? vnd(v) : v ?? '—')

export default function AccountingPage({ me, branch, view, entryId }) {
  const current = entryId ? 'ledger' : VIEWS.some(([k]) => k === view) ? view : 'sync'
  const [conn, connError, reloadConn] = useLoad(() => api('/accounting/connection'), [])
  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-6xl space-y-4 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-lg font-semibold text-slate-900">Tích hợp kế toán</h1>
          <nav className="flex max-w-full overflow-x-auto rounded-lg border border-slate-200 bg-white p-0.5 text-sm" aria-label="Xem">
            {VIEWS.map(([key, label]) => (
              <a key={key} href={`#/accounting?view=${key}`} aria-current={current === key ? 'page' : undefined}
                 className={`whitespace-nowrap rounded-md px-3 py-1 ${current === key ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>{label}</a>
            ))}
          </nav>
        </div>
        <ErrorBanner error={connError} />
        {conn && current === 'sync' && <Sync me={me} conn={conn} onChanged={reloadConn} />}
        {conn && current === 'reconcile' && <Reconcile me={me} branch={branch} conn={conn} />}
        {conn && current === 'ledger' && <Ledger me={me} initial={entryId} />}
        {conn && current === 'mapping' && <Mapping conn={conn} onChanged={reloadConn} />}
        {current === 'tax' && <TaxLock me={me} branch={branch} />}
        {current === 'period' && <>
          {!can(me, 'books.lock') && (
            <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
              Bạn đang ở chế độ chỉ xem. Khóa / mở khóa sổ cần quyền <b>Khóa sổ</b> (mặc định kế toán, kế toán trưởng, chủ spa); chủ spa cấp
              tại Cài đặt → Phân quyền.
            </p>
          )}
          <PeriodLock me={me} />
        </>}
        {current === 'changes' && (can(me, 'audit.view') ? <ChangesSection branch={branch} /> : <>
          <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
            Toàn bộ nhật ký thao tác cần quyền <b>Xem lịch sử thao tác</b> (mặc định kế toán, kế toán trưởng, chủ spa); chủ spa cấp tại
            Cài đặt → Phân quyền. Dưới đây là lịch sử thao tác kế toán trong phạm vi bạn quản lý: bảng công, ghi nhận dịch vụ, người tham gia, chốt / duyệt /
            thanh toán / điều chỉnh hoa hồng, chính sách hoa hồng, CTV.
          </p>
          {can(me, 'reports.accounting') && <History branch={branch} />}
        </>)}
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ sync queue

function Sync({ me, conn, onChanged }) {
  const [status, setStatus] = useState('')
  const [items, error, reload] = useLoad(() => api('/accounting/queue', { params: { status: status || undefined } }), [status])
  const [result, setResult] = useState(null)
  const [open, setOpen] = useState(null)
  const { busy, error: actionError, run } = useAction()
  const syncNow = () => run(async () => { setResult(await api('/accounting/sync', { method: 'POST' })); reload(); onChanged() })
  const toggleOutage = () => run(async () => {
    await api('/accounting/connection', { method: 'PUT', body: { simulate_outage: !conn.simulate_outage } }); onChanged()
  })
  const c = conn.counts
  return (
    <>
      <Card className="space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="mr-auto">
            <div className="font-semibold text-slate-900">{conn.provider_label}</div>
            <div className="text-xs text-slate-500">
              Gửi khách hàng, dịch vụ, phiếu thu / chi và hóa đơn đã có mã từ ngày {dmy(conn.start_day)} ·{' '}
              {conn.last_run_at ? `lần chạy gần nhất ${fmtDateTime(conn.last_run_at)}` : 'chưa chạy lần nào'} · tự chạy cùng job nền
            </div>
          </div>
          {conn.can_operate && me.role === 'owner' && (
            <Button onClick={toggleOutage} disabled={busy} variant={conn.simulate_outage ? 'danger' : 'secondary'}>
              {conn.simulate_outage ? 'Khôi phục kết nối' : 'Mô phỏng mất kết nối'}
            </Button>
          )}
          {conn.can_operate && <Button variant="primary" onClick={syncNow} disabled={busy}>Đồng bộ ngay</Button>}
        </div>
        {conn.simulate_outage && (
          <p role="status" className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
            ▲ Đang mô phỏng mất kết nối với phần mềm kế toán: giao dịch mới được xếp hàng, lần gửi lỗi được ghi lại và tự thử lại.
          </p>
        )}
        <ErrorBanner error={actionError} />
        {result && (
          <p className="text-sm text-slate-600">
            {result.busy ? 'Một lần đồng bộ khác đang chạy, thử lại sau ít phút.' : <>Xếp hàng mới:{' '}
              {Object.entries(result.queued).map(([k, n]) => `${conn.entity_labels[k]} ${n}`).join(', ')} · đã gửi {result.sent} · lỗi {result.failed}</>}
          </p>
        )}
        <div className="grid gap-3 sm:grid-cols-4">
          <Tile label="Đã đồng bộ" value={c.sent} />
          <Tile label="Chờ gửi" value={c.pending} />
          <Tile label="Lỗi, sẽ thử lại" value={c.failed} tone={c.failed ? 'text-rose-700' : ''} />
          <Tile label="Bị giữ lại" value={c.blocked} tone={c.blocked ? 'text-orange-700' : ''} sub="thiếu / sai trường, kỳ thuế đã duyệt" />
        </div>
      </Card>
      <Card className="p-4">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-base font-semibold text-slate-900">Hàng đợi đồng bộ</h2>
          <select className={`${inputClass} w-56`} value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Trạng thái">
            <option value="">Tất cả (trừ bản đã thay)</option>
            <option value="problems">Cần xử lý (lỗi, bị giữ)</option>
            {Object.entries(conn.status_labels).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </div>
        <ErrorBanner error={error} />
        {items && (items.length === 0 ? <p className="text-sm text-slate-500">Chưa có gì trong hàng đợi.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50"><tr><Th>Loại</Th><Th>Chứng từ CRM</Th><Th>Bản</Th><Th>Trạng thái</Th><Th>Bút toán</Th><Th>Lần thử</Th><Th>Ghi chú</Th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((i) => (
                  <tr key={i.id} className="cursor-pointer hover:bg-slate-50" onClick={() => setOpen(i.id)}>
                    <Td>{i.entity_label}</Td>
                    <Td className="font-medium text-slate-900">{i.source_ref}{i.source_day && <span className="ml-1 text-xs text-slate-500">{dmy(i.source_day)}</span>}</Td>
                    <Td>{i.revision}</Td>
                    <Td><Badge className={STATUS_BADGE[i.status]}>{i.status_label}</Badge></Td>
                    <Td>{i.remote_id ? <a className="text-indigo-700 hover:underline" href={`#/accounting/${i.remote_id}`} onClick={(e) => e.stopPropagation()}>{i.remote_id}</a> : '—'}</Td>
                    <Td>{i.attempts}{i.next_attempt_at && i.status === 'failed' && <span className="block text-xs text-slate-500">thử lại {fmtDateTime(i.next_attempt_at)}</span>}</Td>
                    <Td className="max-w-sm text-xs text-slate-600">{i.error}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ))}
      </Card>
      {open && <ItemDialog id={open} canOperate={conn.can_operate} onClose={() => setOpen(null)} onChanged={() => { reload(); onChanged() }} />}
    </>
  )
}

function ItemDialog({ id, canOperate, onClose, onChanged }) {
  const [item, error, reload] = useLoad(() => api(`/accounting/queue/${id}`), [id])
  const { busy, error: actionError, run } = useAction()
  const resend = () => run(async () => { await api(`/accounting/queue/${id}/resend`, { method: 'POST' }); reload(); onChanged() })
  return (
    <Modal title={item ? `${item.entity_label} ${item.source_ref} · bản ${item.revision}` : 'Bản ghi đồng bộ'} onClose={onClose} wide
           footer={canOperate && item && ['sent', 'blocked'].includes(item.status) && <Button onClick={resend} disabled={busy}>Gửi lại bản mới</Button>}>
      <ErrorBanner error={error || actionError} />
      {item && (
        <div className="space-y-3 text-sm">
          <p><Badge className={STATUS_BADGE[item.status]}>{item.status_label}</Badge>{item.error && <span className="ml-2 text-slate-600">{item.error}</span>}</p>
          <Payload payload={item.payload} />
          <h3 className="font-medium text-slate-900">Nhật ký gửi</h3>
          {item.attempts_log.length === 0 ? <p className="text-slate-500">Chưa gửi lần nào.</p> : (
            <ul className="space-y-1">
              {item.attempts_log.map((a, n) => (
                <li key={n} className={a.ok ? 'text-emerald-700' : 'text-rose-700'}>
                  {fmtDateTime(a.at)} · {a.ok ? 'Thành công' : `Lỗi ${a.error_code}`} · {a.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Modal>
  )
}

function Payload({ payload }) {
  const { ButToan: lines, ...fields } = payload
  return (
    <>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 rounded-lg bg-slate-50 p-3 text-xs sm:grid-cols-3">
        {Object.entries(fields).map(([k, v]) => (
          <div key={k}><dt className="text-slate-500">{k}</dt><dd className="break-all font-medium text-slate-800">{v === null ? '—' : String(v)}</dd></div>
        ))}
      </dl>
      {Array.isArray(lines) && <JournalLines lines={lines} />}
    </>
  )
}

function JournalLines({ lines }) {
  if (!lines?.length) return <p className="text-xs text-slate-500">Không còn bút toán (chứng từ đã hủy).</p>
  return (
    <table className="w-full text-xs">
      <thead className="bg-slate-50"><tr><Th>Tài khoản</Th><Th>Diễn giải</Th><Th className="text-right">Nợ</Th><Th className="text-right">Có</Th></tr></thead>
      <tbody className="divide-y divide-slate-100">
        {lines.map((l, n) => (
          <tr key={n}><Td className="font-mono">{l.account}</Td><Td>{l.memo}</Td>
            <Td className="text-right tabular-nums">{l.debit ? vnd(l.debit) : ''}</Td><Td className="text-right tabular-nums">{l.credit ? vnd(l.credit) : ''}</Td></tr>
        ))}
      </tbody>
    </table>
  )
}

// ------------------------------------------------------------------ reconciliation

function Reconcile({ me, branch }) {
  const today = todayIn(branch.timezone)
  const [start, setStart] = useState(`${today.slice(0, 7)}-01`)
  const [end, setEnd] = useState(today)
  const [report, error, reload] = useLoad(() => api('/accounting/reconciliation', { params: { start, end } }), [start, end])
  const { busy, error: actionError, run } = useAction()
  const exportCsv = () => run(async () => saveText(await apiText(`/accounting/reconciliation/export?start=${start}&end=${end}`),
    `doi-soat-ke-toan-${start}-${end}.csv`, 'text/csv'))
  const resend = (itemId) => run(async () => { await api(`/accounting/queue/${itemId}/resend`, { method: 'POST' }); reload() })
  const canOperate = ['owner', 'accountant'].includes(me.role)
  return (
    <Card className="space-y-4 p-4">
      <div className="flex flex-wrap items-end gap-2">
        <h2 className="mr-auto text-base font-semibold text-slate-900">Đối soát CRM ↔ phần mềm kế toán</h2>
        <Field label="Từ ngày"><input type="date" className={inputClass} value={start} onChange={(e) => setStart(e.target.value)} /></Field>
        <Field label="Đến ngày"><input type="date" className={inputClass} value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
        <Button onClick={reload}>Chạy đối soát</Button>
        <Button onClick={exportCsv} disabled={busy}>Tải báo cáo ngoại lệ (CSV)</Button>
      </div>
      <p className="text-xs text-slate-500">
        So từng phiếu thu / chi và hóa đơn: CRM, bản đã gửi và bút toán bên kế toán (số tiền, tiền thuế, chiết khấu, trạng thái).
        Đối soát chỉ báo cáo, không tự sửa số liệu nào; số thuộc kỳ thuế đã duyệt không bị ghi đè.
      </p>
      <ErrorBanner error={error || actionError} />
      {report && (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            <Tile label="Chứng từ đã đối soát" value={report.checked} />
            <Tile label="Khớp" value={report.matched} tone="text-emerald-700" />
            <Tile label="Ngoại lệ" value={report.issues.length} tone={report.issues.length ? 'text-rose-700' : ''} />
          </div>
          {report.issues.length === 0 ? <p className="text-sm text-emerald-700">Không có sai lệch trong khoảng này.</p> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50"><tr><Th>Vấn đề</Th><Th>Chứng từ CRM</Th><Th>Bút toán</Th><Th>Chi tiết</Th><Th /></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {report.issues.map((i, n) => (
                    <tr key={n}>
                      <Td><Badge className={ISSUE_BADGE[i.kind]}>{i.label}</Badge></Td>
                      <Td>{i.entity_label} {i.link ? <a className="text-indigo-700 hover:underline" href={i.link}>{i.source_ref}</a> : i.source_ref}
                        {i.day && <span className="block text-xs text-slate-500">{dmy(i.day)}</span>}</Td>
                      <Td>{i.remote_id && !i.remote_id.includes(',') ? <a className="text-indigo-700 hover:underline" href={`#/accounting/${i.remote_id}`}>{i.remote_id}</a> : i.remote_id || '—'}</Td>
                      <Td className="max-w-md text-xs text-slate-700">
                        {i.diffs ? i.diffs.map((d) => (
                          <div key={d.field}>{d.label}: CRM <b>{money(d.crm)}</b> · kế toán <b>{money(d.accounting)}</b>{d.delta != null && ` (lệch ${d.delta > 0 ? '+' : '−'}${vnd(Math.abs(d.delta))})`}</div>
                        )) : i.detail}
                        {i.kind === 'mismatch' && <div className="text-slate-500">{i.changed_side === 'accounting' ? 'Bị sửa bên phần mềm kế toán' : 'CRM đã đổi sau lần gửi'}{i.locked_period && ` · kỳ thuế ${i.locked_period} đã duyệt`}</div>}
                      </Td>
                      <Td>{canOperate && i.item_id && i.kind === 'mismatch' && !i.locked_period && <Button onClick={() => resend(i.item_id)} disabled={busy}>Gửi lại số CRM</Button>}</Td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </Card>
  )
}

// ------------------------------------------------------------------ ledger and trace

function Ledger({ me, initial }) {
  const [entity, setEntity] = useState('')
  const [q, setQ] = useState('')
  const [rows, error] = useLoad(() => api('/accounting/ledger', { params: { entity: entity || undefined, q: q || undefined } }), [entity, q])
  const open = (id) => { window.location.hash = `#/accounting/${id}` }
  return (
    <>
      <Card className="p-4">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-base font-semibold text-slate-900">Sổ bên phần mềm kế toán</h2>
          <input className={`${inputClass} w-64`} placeholder="Tìm số bút toán, số phiếu, số hóa đơn…" value={q} onChange={(e) => setQ(e.target.value)} />
          <select className={`${inputClass} w-44`} value={entity} onChange={(e) => setEntity(e.target.value)} aria-label="Loại">
            <option value="">Tất cả</option><option value="payment">Phiếu thu / chi</option><option value="invoice">Hóa đơn</option>
            <option value="customer">Khách hàng</option><option value="service">Dịch vụ</option>
          </select>
        </div>
        <ErrorBanner error={error} />
        {rows && (rows.length === 0 ? <p className="text-sm text-slate-500">Chưa có bút toán nào.</p> : (
          <div className="overflow-x-auto"><table className="w-full text-sm">
            <thead className="bg-slate-50"><tr><Th>Mã bên kế toán</Th><Th>Loại</Th><Th>Chứng từ</Th><Th className="text-right">Số tiền</Th><Th>Bản</Th><Th>Cập nhật</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.remote_id} className="cursor-pointer hover:bg-slate-50" onClick={() => open(r.remote_id)}>
                  <Td className="font-mono font-medium text-indigo-700">{r.remote_id}</Td>
                  <Td>{r.entity_label}</Td>
                  <Td>{r.payload.SoChungTu || r.payload.SoHoaDon || r.payload.MaKH || r.payload.MaHang || '—'}</Td>
                  <Td className="text-right tabular-nums">{money(r.payload.SoTien ?? r.payload.TongTien ?? r.payload.DonGia)}</Td>
                  <Td>{r.revision}</Td>
                  <Td className="text-xs text-slate-500">{fmtDateTime(r.updated_at)}</Td>
                </tr>
              ))}
            </tbody>
          </table></div>
        ))}
      </Card>
      {initial && <TraceDialog me={me} remoteId={initial} onClose={() => { window.location.hash = '#/accounting?view=ledger' }} />}
    </>
  )
}

function TraceDialog({ me, remoteId, onClose }) {
  const [data, error, reload] = useLoad(() => api(`/accounting/ledger/${remoteId}`), [remoteId])
  const [editing, setEditing] = useState(false)
  return (
    <Modal title={`Bút toán ${remoteId}: truy xuất giao dịch gốc`} onClose={onClose} wide
           footer={me.role === 'owner' && data && <Button onClick={() => setEditing(true)}>Sửa bên kế toán (môi trường thử)</Button>}>
      <ErrorBanner error={error} />
      {data && (
        <div className="space-y-4 text-sm">
          <section className="space-y-2">
            <h3 className="font-medium text-slate-900">Bên phần mềm kế toán · bản {data.entry.revision}</h3>
            <Payload payload={data.entry.payload} />
          </section>
          <section className="space-y-1">
            <h3 className="font-medium text-slate-900">Giao dịch gốc trong CRM</h3>
            {data.source ? (
              <>
                <p><a className="font-medium text-indigo-700 hover:underline" href={data.source.link}>{data.source.ref} → mở trong CRM</a>
                  {data.source.day && <span className="text-slate-500"> · {dmy(data.source.day)}</span>}</p>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-3">
                  {Object.entries(data.source.values).map(([k, v]) => <div key={k}><dt className="text-slate-500">{k}</dt><dd className="font-medium">{v ?? '—'}</dd></div>)}
                </dl>
              </>
            ) : <p className="text-rose-700">Không còn giao dịch CRM tương ứng.</p>}
          </section>
          <section className="space-y-1">
            <h3 className="font-medium text-slate-900">Lịch sử đồng bộ</h3>
            <ul className="space-y-1 text-xs">
              {data.sync.map((s) => (
                <li key={s.id}>
                  <Badge className={STATUS_BADGE[s.status]}>Bản {s.revision}: {s.status_label}</Badge>{' '}
                  {s.attempts_log.map((a) => `${fmtDateTime(a.at)} ${a.ok ? '✓' : `✗ ${a.error_code}`}`).join(' · ')}
                  {s.error && <span className="text-slate-500"> · {s.error}</span>}
                </li>
              ))}
            </ul>
          </section>
          <section className="space-y-1">
            <h3 className="font-medium text-slate-900">Điều chỉnh</h3>
            {data.corrections.length === 0 && data.entry.history.length <= 1 ? <p className="text-xs text-slate-500">Chưa có điều chỉnh.</p> : (
              <ul className="space-y-1 text-xs">
                {data.corrections.map((c, n) => (
                  <li key={n}>{c.label}{c.ref && <> <a className="text-indigo-700 hover:underline" href={c.link}>{c.ref}</a></>}{c.at && ` · ${fmtDateTime(c.at)}`}{c.detail && ` · ${c.detail}`}</li>
                ))}
                {data.entry.history.map((h, n) => (
                  <li key={`h${n}`} className="text-slate-600">{fmtDateTime(h.at)} · {h.edited_in_accounting ? `Sửa trực tiếp bên kế toán: ${Object.entries(h.edited_in_accounting).map(([k, v]) => `${k} = ${v}`).join(', ')}` : `Nhận bản ${h.revision} từ CRM`}</li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
      {editing && data && <SandboxEdit remoteId={remoteId} payload={data.entry.payload} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload() }} />}
    </Modal>
  )
}

function SandboxEdit({ remoteId, payload, onClose, onSaved }) {
  const fields = Object.keys(payload).filter((k) => typeof payload[k] === 'number')
  const [field, setField] = useState(fields[0] || '')
  const [value, setValue] = useState(fields[0] ? String(payload[fields[0]]) : '')
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    await api(`/accounting/ledger/${remoteId}/sandbox-edit`, { method: 'POST', body: { field, value: Number(value) } }); onSaved()
  })
  return (
    <Modal title="Sửa số bên phần mềm kế toán thử" onClose={onClose}
           footer={<Button variant="primary" onClick={save} disabled={busy || !field}>Lưu bên kế toán</Button>}>
      <div className="space-y-3 text-sm">
        <p className="text-slate-600">Chỉ có ở phần mềm kế toán thử: giả lập kế toán sửa tay bên đó để thử đối soát. CRM không bị đổi.</p>
        <ErrorBanner error={error} />
        <Field label="Trường"><select className={inputClass} value={field} onChange={(e) => { setField(e.target.value); setValue(String(payload[e.target.value])) }}>
          {fields.map((f) => <option key={f} value={f}>{f}</option>)}</select></Field>
        <Field label="Giá trị mới"><input className={inputClass} inputMode="numeric" value={value} onChange={(e) => setValue(e.target.value.replace(/[^\d-]/g, ''))} /></Field>
      </div>
    </Modal>
  )
}

// ------------------------------------------------------------------ field mapping

function Mapping({ conn, onChanged }) {
  const [entity, setEntity] = useState('payment')
  const [rows, setRows] = useState(() => conn.mapping[entity])
  const [preview, previewError, reloadPreview] = useLoad(() => api('/accounting/preview', { params: { entity } }).catch((e) => {
    if (e.code === 'preview_empty') return null
    throw e
  }), [entity, conn])
  const { busy, error, run } = useAction()
  const choose = (e) => { setEntity(e); setRows(conn.mapping[e]) }
  const set = (n, patch) => setRows(rows.map((r, i) => (i === n ? { ...r, ...patch } : r)))
  const used = new Set(rows.map((r) => r.source))
  const free = Object.keys(conn.source_fields[entity]).filter((s) => !used.has(s))
  const save = () => run(async () => { await api('/accounting/mapping', { method: 'PUT', body: { mapping: { [entity]: rows } } }); onChanged(); reloadPreview() })
  const reset = () => run(async () => {
    if (!window.confirm('Trả toàn bộ ánh xạ về mặc định?')) return
    await api('/accounting/mapping/reset', { method: 'POST' }); onChanged()
  })
  return (
    <Card className="space-y-4 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="mr-auto text-base font-semibold text-slate-900">Ánh xạ trường CRM → phần mềm kế toán</h2>
        <select className={`${inputClass} w-48`} value={entity} onChange={(e) => choose(e.target.value)} aria-label="Loại bản ghi">
          {Object.entries(conn.entity_labels).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
      </div>
      <p className="text-xs text-slate-500">Trường bắt buộc mà để trống, hay sai định dạng, thì bản ghi bị giữ lại kèm lý do; dữ liệu gốc trong CRM không bị đổi.</p>
      <ErrorBanner error={error || previewError} />
      <div className="overflow-x-auto"><table className="w-full text-sm">
        <thead className="bg-slate-50"><tr><Th>Trường CRM</Th><Th>Trường bên kế toán</Th><Th>Bắt buộc</Th>{preview && <Th>Giá trị mẫu ({preview.source_ref})</Th>}<Th /></tr></thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r, n) => {
            const sample = preview?.fields.find((f) => f.source === r.source)
            const identity = conn.identity[entity] === r.source
            return (
              <tr key={r.source}>
                <Td>{conn.source_fields[entity][r.source]} <span className="text-xs text-slate-400">({r.source})</span></Td>
                <Td><input className={`${inputClass} font-mono`} value={r.target} disabled={!conn.can_operate} onChange={(e) => set(n, { target: e.target.value })} /></Td>
                <Td><input type="checkbox" checked={r.required || identity} disabled={!conn.can_operate || identity} onChange={(e) => set(n, { required: e.target.checked })} aria-label="Bắt buộc" /></Td>
                {preview && <Td className="max-w-xs truncate text-xs">{sample ? (
                  <span className={sample.problem ? 'text-rose-700' : 'text-slate-700'}>
                    {Array.isArray(sample.sent_value) ? `${sample.sent_value.length} dòng bút toán` : String(sample.sent_value ?? '—')}
                    {sample.problem === 'missing_required' && ' · thiếu'}{sample.problem === 'invalid_format' && ' · sai định dạng'}
                  </span>) : <span className="text-slate-400">lưu để xem</span>}</Td>}
                <Td>{conn.can_operate && !identity && <button type="button" className="text-xs text-rose-700 hover:underline" onClick={() => setRows(rows.filter((_, i) => i !== n))}>Bỏ</button>}</Td>
              </tr>
            )
          })}
        </tbody>
      </table></div>
      {conn.can_operate && (
        <div className="flex flex-wrap items-center gap-2">
          {free.length > 0 && (
            <select className={`${inputClass} w-56`} value="" onChange={(e) => e.target.value && setRows([...rows, { source: e.target.value, target: e.target.value.replace(/_(\w)/g, (_, c) => c.toUpperCase()), required: false }])} aria-label="Thêm trường">
              <option value="">+ Thêm trường CRM…</option>
              {free.map((s) => <option key={s} value={s}>{conn.source_fields[entity][s]}</option>)}
            </select>
          )}
          <Button variant="primary" onClick={save} disabled={busy} className="ml-auto">Lưu ánh xạ</Button>
          <Button onClick={reset} disabled={busy}>Về mặc định</Button>
        </div>
      )}
      {preview?.problems && <p className="text-sm text-orange-800">▲ Bản ghi mẫu {preview.source_ref}: {preview.problems}</p>}
    </Card>
  )
}

// ------------------------------------------------------------------ tax figures lock

function TaxLock({ me, branch }) {
  const today = todayIn(branch.timezone)
  const months = Array.from({ length: 6 }, (_, i) => {
    const d = new Date(`${today.slice(0, 7)}-01T00:00:00Z`)
    d.setUTCMonth(d.getUTCMonth() - i)
    return d.toISOString().slice(0, 7)
  })
  const [period, setPeriod] = useState(months[0])
  const [data, error, reload] = useLoad(() => api(`/tax/periods/${period}`), [period])
  const [reopening, setReopening] = useState(false)
  const { busy, error: actionError, run } = useAction()
  const act = (step) => run(async () => { await api(`/tax/periods/${period}/${step}`, { method: 'POST' }); reload() })
  const status = data && TAX_STATUS[data.status]
  return (
    <Card className="space-y-4 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="mr-auto text-base font-semibold text-slate-900">Khóa số liệu thuế GTGT</h2>
        <select className={`${inputClass} w-44`} value={period} onChange={(e) => setPeriod(e.target.value)} aria-label="Kỳ">
          {months.map((m) => <option key={m} value={m}>Tháng {m.slice(5)}/{m.slice(0, 4)}</option>)}
        </select>
      </div>
      <ErrorBanner error={error || actionError} />
      {data && (
        <>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge className={status[1]}>{status[0]}</Badge>
            {data.prepared && <span className="text-slate-600">Lập: {data.prepared.by} ({fmtDateTime(data.prepared.at)})</span>}
            {data.checked && <span className="text-slate-600">· Kiểm tra: {data.checked.by} ({fmtDateTime(data.checked.at)})</span>}
            {data.approved && <span className="text-slate-600">· Duyệt: {data.approved.by} ({fmtDateTime(data.approved.at)})</span>}
          </div>
          <p className="rounded-lg bg-sky-50 px-3 py-2 text-xs text-sky-900">{data.filing_note} Người lập, người kiểm tra và người duyệt phải là ba người khác nhau.</p>
          <table className="w-full text-sm">
            <thead className="bg-slate-50"><tr><Th>Chỉ tiêu</Th><Th className="text-right">Số đã lập / duyệt</Th><Th className="text-right">Số hiện tại</Th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {Object.entries(data.labels).map(([k, label]) => {
                const differs = data.figures && data.figures[k] !== data.live[k]
                return (
                  <tr key={k} className={differs ? 'bg-rose-50' : ''}>
                    <Td>{label}</Td>
                    <Td className="text-right tabular-nums">{data.figures ? (k === 'invoices' ? data.figures[k] : vnd(data.figures[k])) : '—'}</Td>
                    <Td className="text-right tabular-nums">{k === 'invoices' ? data.live[k] : vnd(data.live[k])}</Td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {data.differences.length > 0 && data.status === 'approved' && (
            <p className="text-sm text-rose-700">▲ Số hiện tại khác số đã duyệt. Số đã duyệt được giữ nguyên; điều chỉnh ở kỳ sau hoặc chủ spa mở lại kỳ có lý do.</p>
          )}
          <div className="flex flex-wrap gap-2">
            {data.can.prepare && <Button variant="primary" onClick={() => act('prepare')} disabled={busy}>{data.status === 'prepared' ? 'Lập lại số liệu' : 'Lập số liệu'}</Button>}
            {data.can.check && <Button variant="primary" onClick={() => act('check')} disabled={busy}>Xác nhận đã kiểm tra</Button>}
            {data.can.approve && <Button variant="primary" onClick={() => act('approve')} disabled={busy}>Duyệt và khóa</Button>}
            {data.can.reopen && <Button variant="danger" onClick={() => setReopening(true)} disabled={busy}>Mở lại kỳ</Button>}
            {data.status === 'approved' && me.role !== 'owner' && <span className="text-xs text-slate-500">Số đã khóa: chỉ chủ spa mở lại được.</span>}
          </div>
          <div>
            <h3 className="mb-1 text-sm font-medium text-slate-900">Nhật ký</h3>
            {data.events.length === 0 ? <p className="text-xs text-slate-500">Chưa có thao tác.</p> : (
              <ul className="space-y-1 text-xs">
                {data.events.map((e, n) => (
                  <li key={n} className={e.action.endsWith('refused') ? 'text-rose-700' : 'text-slate-700'}>
                    {fmtDateTime(e.at)} · {e.label} · {e.by}{e.reason && ` · ${e.reason}`}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
      {reopening && <ReopenDialog period={period} onClose={() => setReopening(false)} onDone={() => { setReopening(false); reload() }} />}
    </Card>
  )
}

function ReopenDialog({ period, onClose, onDone }) {
  const [reason, setReason] = useState('')
  const { busy, error, run } = useAction()
  const save = () => run(async () => { await api(`/tax/periods/${period}/reopen`, { method: 'POST', body: { reason } }); onDone() })
  return (
    <Modal title={`Mở lại kỳ ${period}`} onClose={onClose} footer={<Button variant="danger" onClick={save} disabled={busy}>Mở lại</Button>}>
      <ErrorBanner error={error} />
      <Field label="Lý do (được ghi vào nhật ký)">
        <textarea className={inputClass} rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
    </Modal>
  )
}
