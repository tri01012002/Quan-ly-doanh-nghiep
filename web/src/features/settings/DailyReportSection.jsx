import { can } from '../../lib/labels.js'
import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime, todayIn } from '../../lib/time.js'
import { Badge, Button, ErrorBanner } from '../../components/ui.jsx'
import { Card, SectionHeader, Toggle, useAction, useLoad } from './common.jsx'

const fmtDay = (iso) => iso.split('-').reverse().join('/')

export default function DailyReportSection({ me, branch }) {
  const [data, error, reload] = useLoad(() => api('/daily-report/settings'), [])
  const action = useAction()
  const [time, setTime] = useState('')
  const [code, setCode] = useState(null)
  const [tested, setTested] = useState(null)
  useEffect(() => { if (data) setTime(data.time) }, [data])

  // While a code is shown, watch for the Zalo message that uses it.
  useEffect(() => {
    if (!code) return undefined
    const timer = setInterval(async () => {
      const fresh = await api('/daily-report/settings').catch(() => null)
      if (fresh?.recipients.some((r) => r.is_me && r.is_active && Date.parse(r.linked_at) >= code.requested)) {
        setCode(null)
      }
      reload()
    }, 4000)
    const expire = setTimeout(() => setCode(null), Date.parse(code.expires_at) - Date.now())
    return () => { clearInterval(timer); clearTimeout(expire) }
  }, [code, reload])

  const save = (body) => action.run(async () => { await api('/daily-report/settings', { method: 'PATCH', body }); reload() })
  const link = () => action.run(async () => {
    const requested = Date.now() - 1000
    setCode({ ...(await api('/daily-report/link-code', { method: 'POST' })), requested })
  })
  const remove = (r) => action.run(async () => {
    if (!window.confirm(`Ngừng gửi báo cáo cho ${r.full_name}?`)) return
    await api(`/daily-report/recipients/${r.id}`, { method: 'DELETE' })
    reload()
  })
  const sendTest = () => action.run(async () => {
    setTested(await api('/daily-report/send-test', { method: 'POST' }))
  })

  const owner = can(me, 'daily_report.configure')
  const active = (data?.recipients || []).filter((r) => r.is_active)
  const mine = active.find((r) => r.is_me)

  return (
    <>
      <SectionHeader
        title="Báo cáo hằng ngày"
        description="Mỗi tối hệ thống tổng hợp doanh thu thực thu, lịch hoàn thành / không đến / hủy, lịch mới, chat AI, lịch ngày mai và việc tồn đọng, rồi gửi qua Zalo cho người đã liên kết. Số liệu do hệ thống tính; nếu đã cấu hình AI, trợ lý viết thêm vài câu nhận xét, và nhận xét chỉ được gửi khi mọi con số trong đó khớp số liệu."
      />
      <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
      {data && !data.can_link && (
        <p className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          Báo cáo gồm mọi chi nhánh nên chỉ chủ spa hoặc quản lý toàn hệ thống cài đặt và nhận được.
        </p>
      )}
      {data && (
        <div className="space-y-6">
          <Card className="space-y-4 p-4">
            <div className="flex flex-wrap items-center gap-6">
              <Toggle checked={data.enabled} disabled={!can(me, 'daily_report.configure') || action.busy} label="Gửi báo cáo mỗi tối"
                      onChange={(enabled) => save({ enabled })} />
              <label className="flex items-center gap-2 text-sm text-slate-700">
                Lúc
                <input type="time" className="rounded-lg border border-slate-300 px-2 py-1" value={time}
                       disabled={!can(me, 'daily_report.configure')} onChange={(e) => setTime(e.target.value)} aria-label="Giờ gửi" />
                <span className="text-slate-500">({data.timezone.replace('Asia/Ho_Chi_Minh', 'giờ Việt Nam')})</span>
              </label>
              {time !== data.time && <Button variant="primary" disabled={action.busy} onClick={() => save({ time })}>Lưu giờ</Button>}
            </div>
            <p className="text-xs text-slate-500">
              Nên đặt sau giờ đóng cửa để số liệu trong ngày đã đủ. Báo cáo luôn được lưu ở lịch sử bên dưới, kể cả khi chưa ai nhận qua Zalo.
            </p>
          </Card>

          <div>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="font-medium text-slate-900">Người nhận qua Zalo</h2>
              <div className="flex gap-2">
                {can(me, 'daily_report.configure') && active.length > 0 && <Button disabled={action.busy} onClick={sendTest}>Gửi thử ngay</Button>}
                {data.can_link && !code && (
                  <Button variant="primary" disabled={action.busy || data.zalo_accounts.length === 0} onClick={link}>
                    {mine ? 'Liên kết lại Zalo của tôi' : 'Nhận qua Zalo của tôi'}
                  </Button>
                )}
              </div>
            </div>
            {data.zalo_accounts.length === 0 && (
              <p className="mb-2 rounded-lg bg-slate-100 px-3 py-2 text-sm text-slate-700">
                Cần kết nối Zalo OA của spa trước (mục <a className="text-indigo-600 underline" href="#/settings/channels">Kênh chat & ZNS</a>).
              </p>
            )}
            {code && (
              <Card className="mb-3 border-indigo-200 bg-indigo-50 p-4 text-sm">
                <p className="text-slate-800">
                  Mở Zalo trên điện thoại <b>của bạn</b>, vào Zalo OA <b>{code.oa_name}</b> và gửi tin nhắn:
                </p>
                <p className="my-3 select-all text-center font-mono text-2xl font-semibold tracking-widest text-indigo-800">{code.send_text}</p>
                <p className="text-xs text-slate-600">
                  Mã dùng một lần, hết hạn lúc {fmtDateTime(code.expires_at, branch.timezone).split(' ')[0]}. Trang này tự cập nhật khi đã liên kết.
                  Muốn ngừng nhận: nhắn "HỦY BC" cho OA.
                </p>
                <div className="mt-2 text-right"><Button variant="ghost" onClick={() => setCode(null)}>Đóng</Button></div>
              </Card>
            )}
            <Card className="divide-y divide-slate-100">
              {data.recipients.length === 0 && <p className="px-4 py-3 text-sm text-slate-500">Chưa ai liên kết Zalo.</p>}
              {data.recipients.map((r) => (
                <div key={r.id} className="flex items-center gap-3 px-4 py-2.5 text-sm">
                  <span className="font-medium text-slate-900">{r.full_name}{r.is_me && ' (bạn)'}</span>
                  <span className="text-xs text-slate-500">qua {r.oa_name} · liên kết {fmtDateTime(r.linked_at, branch.timezone)}</span>
                  {!r.is_active && <Badge className="bg-slate-100 text-slate-600">Đã nhắn HỦY BC</Badge>}
                  {(owner || r.is_me) && (
                    <button type="button" className="ml-auto text-xs text-rose-600 hover:underline" onClick={() => remove(r)}>Bỏ</button>
                  )}
                </div>
              ))}
            </Card>
            {tested && (
              <p className="mt-2 text-sm text-emerald-700">
                Đã xếp {tested.queued} tin gửi thử{tested.comment_source === 'ai' ? ' (có nhận xét AI)' : ' (chỉ số liệu)'}. Tin đi khi job nền chạy (vài giây tới nửa phút).
              </p>
            )}
            <p className="mt-2 text-xs text-slate-500">
              Zalo chỉ cho OA nhắn tin tư vấn tới người đã tương tác với OA trong một khoảng thời gian gần đây. Nếu tin báo cáo
              bị Zalo từ chối, hãy nhắn bất kỳ tin nào cho OA để mở lại; báo cáo vẫn xem được ở lịch sử bên dưới.
            </p>
          </div>

          {data.can_link && <Preview tz={branch.timezone} />}
          {data.can_link && <History />}
        </div>
      )}
    </>
  )
}

function Preview({ tz }) {
  const [day, setDay] = useState(() => todayIn(tz))
  const [preview, error] = useLoad(() => api('/daily-report/preview', { params: { day } }), [day])
  return (
    <div>
      <div className="mb-2 flex items-center gap-3">
        <h2 className="font-medium text-slate-900">Xem trước</h2>
        <input type="date" className="rounded-lg border border-slate-300 px-2 py-1 text-sm" value={day}
               onChange={(e) => e.target.value && setDay(e.target.value)} aria-label="Ngày xem trước" />
        <span className="text-xs text-slate-500">Số liệu tới lúc này, chưa có nhận xét AI</span>
      </div>
      <ErrorBanner error={error} />
      <ZaloBubble text={preview?.text} />
    </div>
  )
}

function History() {
  const [rows, error] = useLoad(() => api('/daily-report/history'), [])
  const [open, setOpen] = useState(null)
  return (
    <div>
      <h2 className="mb-2 font-medium text-slate-900">Báo cáo đã gửi</h2>
      <ErrorBanner error={error} />
      <Card className="divide-y divide-slate-100">
        {rows && rows.length === 0 && <p className="px-4 py-3 text-sm text-slate-500">Chưa có báo cáo nào.</p>}
        {rows?.map((r) => {
          const sent = r.sends.sent || 0
          const failed = r.sends.failed || 0
          const pending = r.sends.pending || 0
          return (
            <div key={r.id}>
              <button type="button" className="flex w-full items-center gap-3 px-4 py-2.5 text-left text-sm hover:bg-slate-50"
                      onClick={() => setOpen(open === r.id ? null : r.id)} aria-expanded={open === r.id}>
                <span className="w-24 font-medium text-slate-900">{fmtDay(r.day)}</span>
                {r.comment_source === 'ai'
                  ? <Badge className="bg-indigo-100 text-indigo-800">Có nhận xét AI</Badge>
                  : <Badge className="bg-slate-100 text-slate-600" title={r.comment_note || ''}>Chỉ số liệu</Badge>}
                <span className="text-xs text-slate-500">
                  {sent + failed + pending === 0 ? 'Không gửi Zalo (chưa có người nhận)'
                    : [sent && `${sent} đã gửi`, pending && `${pending} đang chờ`, failed && `${failed} lỗi`].filter(Boolean).join(' · ')}
                </span>
                <span className="ml-auto text-slate-400">{open === r.id ? '▾' : '▸'}</span>
              </button>
              {open === r.id && <div className="px-4 pb-3"><ZaloBubble text={r.text} /></div>}
            </div>
          )
        })}
      </Card>
    </div>
  )
}

function ZaloBubble({ text }) {
  return (
    <div className="max-w-xl rounded-2xl rounded-tl-sm bg-white px-4 py-3 text-sm leading-relaxed text-slate-800 shadow-sm ring-1 ring-slate-200">
      {text ? <div className="whitespace-pre-wrap">{text}</div> : <span className="text-slate-400">Đang tải…</span>}
    </div>
  )
}
