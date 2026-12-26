import { useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { CHANNELS, SERVICE_CATEGORIES } from '../../lib/labels.js'
import { addDays, fmtDay, fmtTime, todayIn, zonedParts } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Modal, usePolling } from '../../components/ui.jsx'

const hours = (minutes) => (minutes ? `${Math.floor(minutes / 60)}g${minutes % 60 ? String(minutes % 60).padStart(2, '0') : ''} đã có lịch` : 'chưa có lịch')

/** "Phân việc": for category leads (and the owner, managers, front desk). Bookings customers made
 *  themselves with "ai cũng được", to keep or give to someone else; bookings starting within a day
 *  that the person doing them has not accepted yet; and every coming booking of a day, to change who does it. */
export default function WorkPage({ me, branch, categories }) {
  // Technicians and doctors see only their own column on the calendar: no link for them.
  const seesCalendar = !['technician', 'doctor'].includes(me.role)
  const tz = branch.timezone
  const today = todayIn(tz)
  const [day, setDay] = useState(today)
  const [data, loadError, reload] = usePolling(() => api('/work/queue', { params: { branch_id: branch.id, day } }), 30000, [branch.id, day])
  const [choosing, setChoosing] = useState(null)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const [done, setDone] = useState(null)

  const assign = async (item, employeeId, name) => {
    setBusy(item.id)
    setError(null)
    try {
      await api(`/work/bookings/${item.id}/assign`, { method: 'POST', body: { employee_id: employeeId, expected_version: item.version } })
      setChoosing(null)
      setDone(`${item.service_name} ${fmtTime(item.start_at, tz)}: đã giao cho ${name}, ${name} vừa được báo.`)
      reload()
    } catch (err) {
      setError(errorText(err))
      reload()
    } finally {
      setBusy(null)
    }
  }

  const scope = categories === null ? 'mọi hạng mục' : categories.map((c) => SERVICE_CATEGORIES[c] || c).join(', ')
  const when = (item) => {
    const day = zonedParts(item.start_at, tz).day
    const label = day === today ? 'Hôm nay' : `${day.slice(8, 10)}/${day.slice(5, 7)}`
    return `${fmtTime(item.start_at, tz)} · ${label}`
  }

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-4xl space-y-5 p-4">
        <div>
          <h1 className="text-lg font-semibold text-slate-900">Phân việc</h1>
          <p className="text-sm text-slate-700">Quyết định ai làm lịch nào: chốt người cho khách tự đặt, đổi người khi ai đó bận hoặc quá tải, và xem ai chưa nhận việc.</p>
          <p className="text-sm text-slate-500">Hạng mục bạn phụ trách: <span className="font-medium text-slate-700">{scope}</span>. Tự cập nhật mỗi 30 giây.</p>
        </div>
        <ErrorBanner error={error || (loadError && errorText(loadError))} onClose={() => setError(null)} />
        {done && (
          <div role="status" className="flex items-start justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            <span>{done}</span>
            <button type="button" onClick={() => setDone(null)} className="text-emerald-600" aria-label="Đóng">✕</button>
          </div>
        )}
        {!data && !loadError && <p className="text-sm text-slate-500">Đang tải…</p>}
        {data && (<>
          <section aria-labelledby="to-assign" className="space-y-2">
            <div className="flex items-baseline gap-2">
              <h2 id="to-assign" className="font-semibold text-slate-900">Cần chốt người làm</h2>
              <Badge className="bg-violet-100 text-violet-800">{data.to_assign.length}</Badge>
            </div>
            <p className="text-xs text-slate-500">Khách tự đặt trên app hoặc qua chat và chọn “Ai cũng được”: hệ thống đã tạm xếp người rảnh, ít lịch nhất. Giữ người đó hoặc đổi cho người phù hợp hơn.</p>
            {data.to_assign.length === 0 && <Empty>Không có lịch nào chờ chốt người.</Empty>}
            {data.to_assign.map((item) => (
              <Card key={item.id} item={item} when={when(item)} tz={tz}>
                <div className="text-sm text-slate-600">Tạm xếp: <span className="font-medium text-slate-900">{item.employee_name}</span></div>
                <div className="flex gap-2">
                  <Button variant="success" disabled={busy === item.id} onClick={() => assign(item, item.employee_id, item.employee_name)}>Giữ {item.employee_name}</Button>
                  <Button disabled={busy === item.id} onClick={() => setChoosing(item)}>Đổi người…</Button>
                </div>
              </Card>
            ))}
          </section>

          <section aria-labelledby="not-accepted" className="space-y-2">
            <div className="flex items-baseline gap-2">
              <h2 id="not-accepted" className="font-semibold text-slate-900">Chưa bấm “Đã nhận việc”</h2>
              <Badge className="bg-amber-100 text-amber-800">{data.not_accepted.length}</Badge>
            </div>
            <p className="text-xs text-slate-500">Lịch trong {data.window_hours} giờ tới mà người làm chưa xác nhận đã thấy. Nhắc trực tiếp hoặc gọi điện nếu sắp tới giờ.</p>
            {data.not_accepted.length === 0 && <Empty>Mọi người đã nhận việc.</Empty>}
            {data.not_accepted.map((item) => (
              <Card key={item.id} item={item} when={when(item)} tz={tz}>
                <div className="text-sm text-slate-600">Người làm: <span className="font-medium text-slate-900">{item.employee_name}</span></div>
                <div className="flex gap-2">
                  <Button disabled={busy === item.id} onClick={() => setChoosing(item)}>Đổi người…</Button>
                  {seesCalendar && <a href={`#/calendar?day=${zonedParts(item.start_at, tz).day}&booking=${item.id}`} className="inline-flex items-center rounded-lg px-3 py-1.5 text-sm text-indigo-700 hover:bg-indigo-50">Xem trên lịch</a>}
                </div>
              </Card>
            ))}
          </section>

          <section aria-labelledby="planned" className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <h2 id="planned" className="font-semibold text-slate-900">Lịch sắp tới và người làm</h2>
              <Badge className="bg-indigo-100 text-indigo-800">{data.day === day ? data.planned.length : '…'}</Badge>
              <div className="ml-auto flex items-center gap-1">
                <Button className="!px-2" disabled={day <= today} onClick={() => setDay(addDays(day, -1))} aria-label="Ngày trước">‹</Button>
                <Button onClick={() => setDay(today)}>Hôm nay</Button>
                <Button onClick={() => setDay(addDays(today, 1))}>Ngày mai</Button>
                <Button className="!px-2" onClick={() => setDay(addDays(day, 1))} aria-label="Ngày sau">›</Button>
                <input type="date" className="rounded-lg border border-slate-300 px-2 py-1 text-sm" min={today} value={day}
                       onChange={(e) => e.target.value && setDay(e.target.value)} aria-label="Chọn ngày phân việc" />
              </div>
            </div>
            <p className="text-xs text-slate-500">{fmtDay(day)}: mọi lịch chưa tới giờ. Bấm “Đổi người…” để giao cho người khác đang trong ca và rảnh giờ đó.</p>
            {data.day === day && data.planned.length === 0 && <Empty>{day === today ? 'Hôm nay không còn lịch nào sắp tới. Xem ngày mai hoặc chọn ngày khác.' : 'Ngày này chưa có lịch nào.'}</Empty>}
            {data.day === day && data.planned.map((item) => (
              <Card key={item.id} item={item} when={when(item)} tz={tz}>
                <div className="text-sm text-slate-600">
                  Người làm: <span className="font-medium text-slate-900">{item.employee_name}</span>
                  <span className={`ml-2 text-xs ${item.accepted_at ? 'text-emerald-700' : 'text-amber-700'}`}>{item.needs_assignment ? 'chờ chốt người' : item.accepted_at ? '✓ đã nhận việc' : 'chưa nhận việc'}</span>
                </div>
                <div className="flex gap-2">
                  <Button disabled={busy === item.id} onClick={() => setChoosing(item)}>Đổi người…</Button>
                  {seesCalendar && <a href={`#/calendar?day=${day}&booking=${item.id}`} className="inline-flex items-center rounded-lg px-3 py-1.5 text-sm text-indigo-700 hover:bg-indigo-50">Xem trên lịch</a>}
                </div>
              </Card>
            ))}
          </section>
        </>)}
      </div>
      {choosing && <ChooseDialog item={choosing} tz={tz} busy={busy === choosing.id} onClose={() => setChoosing(null)} onChoose={(e) => assign(choosing, e.id, e.full_name)} />}
    </div>
  )
}

function Empty({ children }) {
  return <div className="rounded-xl border border-dashed border-slate-300 bg-white px-4 py-5 text-center text-sm text-slate-500">{children}</div>
}

function Card({ item, when, children }) {
  const channel = CHANNELS[item.channel]
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-slate-200 bg-white px-4 py-3">
      <div className="min-w-[220px] flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold tabular-nums text-slate-900">{when}</span>
          <Badge>{SERVICE_CATEGORIES[item.category] || item.category}</Badge>
          {channel && <Badge className={channel.className}>{channel.label}</Badge>}
        </div>
        <div className="text-sm text-slate-900">{item.service_name} <span className="text-slate-500">· {item.customer_name}</span></div>
        {item.note && <div className="text-xs text-slate-500">Ghi chú: {item.note}</div>}
      </div>
      <div className="flex flex-col items-start gap-2 sm:items-end">{children}</div>
    </div>
  )
}

function ChooseDialog({ item, tz, busy, onClose, onChoose }) {
  const [data, error] = usePolling(() => api(`/work/bookings/${item.id}/candidates`), 60000, [item.id])
  return (
    <Modal title={`Giao ${item.service_name} · ${fmtTime(item.start_at, tz)}`} onClose={onClose}>
      <p className="text-sm text-slate-600">Những người làm được dịch vụ này, đang trong ca và rảnh vào giờ đó. Người được giao sẽ nhận thông báo; người đang xếp cũng được báo là đã chuyển.</p>
      <ErrorBanner error={error && errorText(error)} />
      {!data && !error && <p className="text-sm text-slate-500">Đang tìm người rảnh…</p>}
      {data && data.length <= 1 && <p className="text-sm text-amber-700">Không còn ai khác rảnh vào giờ này. Muốn đổi giờ thì mở lịch trên màn Lịch hẹn.</p>}
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
        {data?.map((e) => (
          <li key={e.id} className="flex items-center justify-between gap-3 px-3 py-2">
            <div>
              <div className="text-sm font-medium text-slate-900">{e.full_name}{e.current && <span className="ml-2 text-xs font-normal text-slate-500">(đang xếp)</span>}</div>
              <div className="text-xs text-slate-500">Hôm đó {hours(e.day_minutes)}</div>
            </div>
            <Button variant={e.current ? 'secondary' : 'primary'} disabled={busy} onClick={() => onChoose(e)}>
              {e.current ? 'Giữ' : 'Giao'}
            </Button>
          </li>
        ))}
      </ul>
    </Modal>
  )
}
