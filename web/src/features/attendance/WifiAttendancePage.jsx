import { useState } from 'react'

import { Badge, Button, ConfirmDialog, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { api } from '../../lib/api.js'
import { can } from '../../lib/labels.js'
import { addDays, fmtDay, fmtTime, todayIn } from '../../lib/time.js'
import { Card, LIVE, Td, Th, useAction, useLoad } from '../settings/common.jsx'

const STATUS = {
  open: ['Đang ghi', 'bg-slate-100 text-slate-700'],
  auto: ['Đã tính công', 'bg-emerald-100 text-emerald-800'],
  approved: ['Đã tính công', 'bg-emerald-100 text-emerald-800'],
  check: ['Chờ nhân viên xác nhận', 'bg-amber-100 text-amber-800'],
  sent: ['Chờ quản lý duyệt', 'bg-indigo-100 text-indigo-800'],
  rejected: ['Không tính công', 'bg-rose-100 text-rose-700'],
}
const ISSUES = {
  unseen: () => 'Không thấy điện thoại', once: () => 'Chỉ thấy một lần', half: () => 'Chỉ thấy một buổi',
  late: (m) => `Trễ ${m} phút`, early: (m) => `Về sớm ${m} phút`, gap: (m) => `Mất sóng ${m} phút`,
  other_phone: () => 'Bấm bằng điện thoại khác',
}
// What the scanner answers when it sends the phone back here.
const RESULTS = {
  'da-gan': [true, 'Đã kết nối điện thoại. Từ giờ đến làm chỉ cần nối Wi-Fi công ty.'],
  'co-mat': [true, 'Đã ghi giờ có mặt.'],
  'khong-wifi': [false, 'Điện thoại chưa ở trên Wi-Fi công ty. Hãy nối Wi-Fi, tắt 4G và VPN rồi thử lại.'],
  'may-nguoi-khac': [false, 'Điện thoại này đã đăng ký cho người khác.'],
  'het-han': [false, 'Đã quá 3 phút, hãy bấm lại.'],
  loi: [false, 'Chưa ghi được, hãy thử lại sau ít phút.'],
}

const issueText = (issues) => issues.map((i) => ISSUES[i.code]?.(i.minutes)).filter(Boolean).join(', ')
const range = (a, b, tz) => (a ? `${fmtTime(a, tz)} đến ${fmtTime(b, tz)}` : 'Không thấy')
const units = (n) => String(n).replace('.', ',')

export default function WifiAttendancePage({ me, branch, result }) {
  const mine = Boolean(me.employee_id) && can(me, 'attendance.self')
  const staff = can(me, 'attendance.view')
  const [ok, message] = RESULTS[result] || []
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-5xl space-y-8 p-4 sm:p-6">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Chấm công Wi-Fi</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-600">Ngày đủ giờ tự vào bảng công vào sáng hôm sau. Ngày trễ, về sớm hoặc mất sóng thì nhân viên xác nhận, rồi quản lý duyệt.</p>
        </div>
        {message && (ok
          ? <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{message}</div>
          : <ErrorBanner error={message} />)}
        {mine && <Mine tz={branch.timezone} />}
        {staff && <Staff branch={branch} />}
      </div>
    </div>
  )
}

function Mine({ tz }) {
  const [data, error, reload] = useLoad(() => api('/wifi-attendance/me'), [], LIVE)
  const [linking, setLinking] = useState(null)
  const [leaving, setLeaving] = useState(null)
  const [asking, setAsking] = useState(null)
  const action = useAction()
  if (error) return <ErrorBanner error={error} />
  if (!data) return <p className="text-sm text-slate-500">Đang tải…</p>
  const today = data.days.find((d) => d.day === data.today)
  const past = data.days.filter((d) => d.day !== data.today)
  const waiting = past.filter((d) => d.status === 'check')
  const go = (site, purpose, consent) => action.run(async () => {
    const { url } = await api('/wifi-attendance/me/start', { method: 'POST', body: { branch_id: site.branch_id, purpose, consent } })
    window.location.assign(url)
  })
  return (
    <section className="space-y-3">
      <h2 className="font-medium text-slate-900">Giờ của tôi</h2>
      <ErrorBanner error={action.error} onClose={() => action.setError(null)} />
      {data.sites.length === 0 && <Card className="p-4 text-sm text-slate-600">Chưa có cơ sở nào bật chấm công Wi-Fi.</Card>}
      {data.sites.map((site) => (
        <Card key={site.branch_id} className="space-y-3 p-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-medium text-slate-900">Wi-Fi {site.branch_name}</span>
            {!site.working && <Badge className="bg-rose-100 text-rose-700">Bộ dò đang tắt, hãy báo quản lý</Badge>}
          </div>
          {site.linked ? (
            <>
              <p className="text-slate-700">{today?.first_seen_at
                ? <>Hôm nay thấy lần đầu <b>{fmtTime(today.first_seen_at, tz)}</b>, gần nhất <b>{fmtTime(today.last_seen_at, tz)}</b>.</>
                : 'Hôm nay chưa ghi nhận điện thoại của bạn.'}</p>
              <div className="flex flex-wrap gap-2">
                <Button variant="primary" disabled={action.busy} onClick={() => go(site, 'here', true)}>Ghi giờ có mặt ngay</Button>
                <Button onClick={() => setLinking(site)}>Kết nối lại điện thoại</Button>
                <Button variant="ghost" onClick={() => setLeaving(site)}>Ngừng dùng</Button>
              </div>
              <p className="text-xs text-slate-500">Nếu điện thoại hay tắt Wi-Fi khi khóa màn hình, hãy bấm "Ghi giờ có mặt ngay" lúc vừa đến và trước khi về.</p>
            </>
          ) : (
            <>
              <p className="text-slate-700">Mở trang này trên điện thoại của bạn, nối Wi-Fi {site.branch_name}, rồi bấm nút dưới. Chỉ cần làm một lần.</p>
              <Button variant="primary" onClick={() => setLinking(site)}>Kết nối điện thoại này</Button>
            </>
          )}
        </Card>
      ))}
      {waiting.length > 0 && (
        <div role="status" className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">Có {waiting.length} ngày cần bạn xác nhận giờ để được tính công.</div>
      )}
      <Card>
        <ul className="divide-y divide-slate-100 text-sm">
          {past.length === 0 && <li className="p-4 text-slate-500">Chưa có ngày nào.</li>}
          {past.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 p-3 sm:p-4">
              <div className="min-w-44 flex-1">
                <div className="font-medium text-slate-900">{fmtDay(d.day)}</div>
                <div className="text-slate-600">{d.check_in_at ? `${range(d.check_in_at, d.check_out_at, tz)}, ${units(d.units)} công` : range(d.first_seen_at, d.last_seen_at, tz)}</div>
                {d.issues.length > 0 && <div className="text-amber-800">{issueText(d.issues)}</div>}
                {d.status === 'sent' && <div className="text-slate-600">Bạn báo: {range(d.asked_in_at, d.asked_out_at, tz)}. {d.reason}</div>}
                {d.decision_note && <div className="text-slate-600">Quản lý: {d.decision_note}</div>}
              </div>
              <StatusBadge status={d.status} />
              {(d.status === 'check' || d.status === 'sent') && d.day >= data.ask_from && (
                <Button variant={d.status === 'check' ? 'primary' : 'secondary'} onClick={() => setAsking(d)}>{d.status === 'check' ? 'Xác nhận giờ' : 'Sửa'}</Button>
              )}
            </li>
          ))}
        </ul>
      </Card>
      {data.sites.length > 0 && <Button onClick={() => setAsking({ day: '' })}>Báo ngày quên bật Wi-Fi</Button>}
      {asking && <AskDialog row={asking} data={data} tz={tz} onClose={() => setAsking(null)} onSaved={() => { setAsking(null); reload() }} />}
      {linking && <LinkDialog site={linking} busy={action.busy} onCancel={() => setLinking(null)} onConfirm={() => go(linking, 'link', true)} />}
      {leaving && (
        <ConfirmDialog title="Ngừng chấm công bằng Wi-Fi?" confirmLabel="Ngừng dùng" variant="danger" busy={action.busy} onCancel={() => setLeaving(null)}
                       onConfirm={() => action.run(async () => { await api(`/wifi-attendance/me/phone/${leaving.branch_id}`, { method: 'DELETE' }); reload(); setLeaving(null) })}>
          Bộ dò sẽ quên điện thoại này. Công đã tính vẫn giữ nguyên. Muốn dùng lại thì kết nối lần nữa.
        </ConfirmDialog>
      )}
    </section>
  )
}

function LinkDialog({ site, busy, onCancel, onConfirm }) {
  const [agree, setAgree] = useState(false)
  return (
    <Modal title="Kết nối điện thoại" onClose={onCancel}
           footer={<><Button variant="ghost" onClick={onCancel}>Thôi</Button><Button variant="primary" disabled={!agree || busy} onClick={onConfirm}>Kết nối</Button></>}>
      <ol className="list-decimal space-y-2 pl-5 text-sm text-slate-700">
        <li>Nối Wi-Fi {site.branch_name}, tắt 4G và VPN.</li>
        <li><b>iPhone:</b> Cài đặt, Wi-Fi, bấm chữ i cạnh mạng này, mục "Địa chỉ Wi-Fi riêng tư" chọn "Cố định". <b>Android:</b> chọn mạng này, mục "Quyền riêng tư", chọn "Dùng MAC của điện thoại".</li>
        <li>Bật "Tự động kết nối" cho mạng này.</li>
      </ol>
      <label className="flex items-start gap-2 text-sm text-slate-800">
        <input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
        <span>Tôi đồng ý cho công ty ghi giờ điện thoại này có mặt trên Wi-Fi để chấm công. Hệ thống không xem được nội dung hay trang web tôi mở.</span>
      </label>
    </Modal>
  )
}

function AskDialog({ row, data, tz, onClose, onSaved }) {
  const action = useAction()
  const [form, setForm] = useState({
    day: row.day, check_in: fmtTime(row.asked_in_at || row.first_seen_at || `${data.today}T01:00:00Z`, tz),
    check_out: fmtTime(row.asked_out_at || row.last_seen_at || `${data.today}T10:30:00Z`, tz), reason: row.reason || '',
  })
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = () => action.run(async () => {
    const { day, ...body } = form
    await api(`/wifi-attendance/me/days/${day}`, { method: 'PUT', body })
    onSaved()
  })
  return (
    <Modal title="Xác nhận giờ làm" onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" onClick={save} disabled={action.busy || !form.day || !form.check_in || !form.check_out || form.reason.trim().length < 3}>Gửi quản lý</Button></>}>
      <ErrorBanner error={action.error} />
      {row.day ? <p className="text-sm text-slate-700">{fmtDay(row.day)}. Wi-Fi ghi: {range(row.first_seen_at, row.last_seen_at, tz)}.</p> : (
        <Field label="Ngày"><input type="date" className={inputClass} value={form.day} min={data.ask_from} max={addDays(data.today, -1)} onChange={set('day')} /></Field>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Giờ đến thật"><input type="time" className={inputClass} value={form.check_in} onChange={set('check_in')} /></Field>
        <Field label="Giờ về thật"><input type="time" className={inputClass} value={form.check_out} onChange={set('check_out')} /></Field>
      </div>
      <Field label="Lý do" hint="Ví dụ: điện thoại hết pin, đi trễ do kẹt xe, chỉ làm buổi sáng"><input className={inputClass} maxLength={300} value={form.reason} onChange={set('reason')} /></Field>
    </Modal>
  )
}

function StatusBadge({ status }) {
  const [label, style] = STATUS[status] || [status, '']
  return <Badge className={style}>{label}</Badge>
}

function Staff({ branch }) {
  const tz = branch.timezone
  const today = todayIn(tz)
  const [day, setDay] = useState(today)
  const [data, error, reload] = useLoad(() => api('/wifi-attendance/staff', { params: { branch_id: branch.id, day } }), [branch.id, day], LIVE)
  const [skip, setSkip] = useState([]) // unticked rows
  const [open, setOpen] = useState(null)
  const [failed, setFailed] = useState(null)
  const action = useAction()
  if (error) return <ErrorBanner error={error} />
  const waiting = data?.waiting || []
  const ready = waiting.filter((r) => r.status === 'sent' && !r.own)
  const chosen = ready.filter((r) => !skip.includes(r.id))
  const approve = () => action.run(async () => {
    const result = await api('/wifi-attendance/approve', { method: 'POST', body: { ids: chosen.map((r) => r.id) } })
    setFailed(result.failed.length ? `Chưa duyệt được: ${result.failed.map((f) => f.name).filter(Boolean).join(', ')}. Mở từng ngày để xem.` : null)
    reload()
  })
  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="font-medium text-slate-900">Cần xem, {branch.name}</h2>
        {data?.can_decide && ready.length > 0 && (
          <Button variant="primary" className="ml-auto" disabled={action.busy || chosen.length === 0} onClick={approve}>Duyệt {chosen.length} ngày đã chọn</Button>
        )}
      </div>
      <ErrorBanner error={action.error || failed} onClose={() => { action.setError(null); setFailed(null) }} />
      {data?.sites.filter((s) => !s.working).map((s) => (
        <ErrorBanner key={s.branch_id} error={`Bộ dò Wi-Fi ${s.branch_name} đang tắt${s.last_seen_at ? `, lần cuối ${fmtTime(s.last_seen_at, tz)}` : ''}. Hãy bật lại máy tính ở quầy.`} />
      ))}
      <Card>
        <ul className="divide-y divide-slate-100 text-sm">
          {!data && <li className="p-4 text-slate-500">Đang tải…</li>}
          {data && waiting.length === 0 && <li className="p-4 text-slate-500">Không có ngày nào cần xem.</li>}
          {waiting.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 p-3 sm:p-4">
              {data.can_decide && <input type="checkbox" className="h-5 w-5" aria-label={`Chọn ${r.full_name} ${fmtDay(r.day)}`} disabled={r.status !== 'sent' || r.own} checked={r.status === 'sent' && !r.own && !skip.includes(r.id)}
                     onChange={(e) => setSkip((s) => (e.target.checked ? s.filter((x) => x !== r.id) : [...s, r.id]))} />}
              <div className="min-w-52 flex-1">
                <div><span className="font-medium text-slate-900">{r.full_name}</span> <span className="text-slate-600">{fmtDay(r.day)}</span></div>
                <div className="text-slate-600">Wi-Fi: {range(r.first_seen_at, r.last_seen_at, tz)}. <span className="text-amber-800">{issueText(r.issues)}</span></div>
                {r.asked_in_at && <div className="text-slate-800">Nhân viên báo: <b>{range(r.asked_in_at, r.asked_out_at, tz)}</b>. {r.reason}</div>}
              </div>
              <StatusBadge status={r.status} />
              {data.can_decide && (r.own ? <span className="text-xs text-slate-500">Người khác duyệt</span> : <Button onClick={() => setOpen(r)}>Xem</Button>)}
            </li>
          ))}
        </ul>
      </Card>

      <div className="flex flex-wrap items-center gap-3 pt-3">
        <h2 className="font-medium text-slate-900">Theo ngày</h2>
        <input type="date" className="rounded-lg border border-slate-300 px-2 py-1 text-sm" value={day} max={today} aria-label="Ngày"
               onChange={(e) => e.target.value && setDay(e.target.value)} />
        <span className="text-sm text-slate-600">{fmtDay(day)}</span>
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50"><tr><Th>Nhân viên</Th><Th>Giờ</Th><Th className="text-right">Công</Th><Th>Trạng thái</Th><Th /></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data?.people.map(({ employee_id: id, full_name: name, linked, day: d }) => (
              <tr key={id}>
                <Td className="font-medium text-slate-900">{name}</Td>
                <Td className="whitespace-nowrap">{d ? (d.check_in_at ? range(d.check_in_at, d.check_out_at, tz) : range(d.first_seen_at, d.last_seen_at, tz)) : '–'}</Td>
                <Td className="text-right">{d?.check_in_at ? units(d.units) : '–'}</Td>
                <Td>{d ? <StatusBadge status={d.status} /> : <span className="text-slate-500">{linked ? 'Không thấy' : 'Chưa kết nối điện thoại'}</span>}</Td>
                <Td className="text-right">{data.can_decide && d && ['auto', 'approved', 'rejected'].includes(d.status) && <Button className="!py-1 text-xs" onClick={() => setOpen(d)}>Mở lại</Button>}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {open && <DecideDialog row={open} tz={tz} onClose={() => setOpen(null)} onSaved={() => { setOpen(null); reload() }} />}
    </section>
  )
}

function DecideDialog({ row, tz, onClose, onSaved }) {
  const action = useAction()
  const decided = !['check', 'sent'].includes(row.status)
  const [form, setForm] = useState({
    check_in: row.asked_in_at || row.first_seen_at ? fmtTime(row.asked_in_at || row.first_seen_at, tz) : '',
    check_out: row.asked_out_at || row.last_seen_at ? fmtTime(row.asked_out_at || row.last_seen_at, tz) : '', note: '',
  })
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const send = (body) => action.run(async () => { await api(`/wifi-attendance/days/${row.id}`, { method: 'POST', body: { ...body, note: form.note } }); onSaved() })
  const noNote = form.note.trim().length < 3
  return (
    <Modal title={`${row.full_name}, ${fmtDay(row.day)}`} onClose={onClose} footer={decided
      ? <><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="danger" disabled={action.busy || noNote} onClick={() => send({ action: 'reopen' })}>Mở lại ngày này</Button></>
      : <><Button variant="danger" disabled={action.busy || noNote} onClick={() => send({ action: 'reject' })}>Không tính công</Button>
        <Button variant="primary" disabled={action.busy || !form.check_in || !form.check_out} onClick={() => send({ action: 'approve', check_in: form.check_in, check_out: form.check_out })}>Duyệt giờ này</Button></>}>
      <ErrorBanner error={action.error} />
      <p className="text-sm text-slate-700">Wi-Fi ghi: {range(row.first_seen_at, row.last_seen_at, tz)}.{row.issues.length > 0 && ` ${issueText(row.issues)}.`}</p>
      {row.asked_in_at && <p className="text-sm text-slate-700">Nhân viên báo: {range(row.asked_in_at, row.asked_out_at, tz)}. {row.reason}</p>}
      {decided ? <p className="text-sm text-slate-700">Mở lại sẽ bỏ giờ của ngày này khỏi bảng công cho tới khi duyệt lần nữa.</p> : (
        <div className="grid grid-cols-2 gap-3">
          <Field label="Giờ vào"><input type="time" className={inputClass} value={form.check_in} onChange={set('check_in')} /></Field>
          <Field label="Giờ ra"><input type="time" className={inputClass} value={form.check_out} onChange={set('check_out')} /></Field>
        </div>
      )}
      <Field label="Ghi chú" hint={decided ? 'Bắt buộc ghi lý do.' : 'Bắt buộc khi không tính công.'}><input className={inputClass} maxLength={300} value={form.note} onChange={set('note')} /></Field>
    </Modal>
  )
}
