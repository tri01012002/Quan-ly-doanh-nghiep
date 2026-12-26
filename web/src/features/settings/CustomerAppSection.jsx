import { can } from '../../lib/labels.js'
import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { Button, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, Toggle, toInt, useAction, useLoad } from './common.jsx'

export default function CustomerAppSection({ me }) {
  const [data, error, reload] = useLoad(() => api('/customer-app/settings'), [])
  const action = useAction()
  const [cutoff, setCutoff] = useState('')
  const [max, setMax] = useState('')
  const [qr, setQr] = useState(null)
  const [copied, setCopied] = useState(false)
  const edit = can(me, 'customer_app.configure')
  useEffect(() => { if (data) { setCutoff(String(data.cancel_cutoff_hours)); setMax(String(data.max_upcoming_bookings)) } }, [data])

  const link = data ? `${window.location.origin}/app.html?spa=${data.organization_id}` : ''
  useEffect(() => {
    if (!link) return
    api('/customer-app/qr', { method: 'POST', body: { url: link } }).then((r) => setQr(r.data_uri)).catch(() => {})
  }, [link])

  const save = (body) => action.run(async () => { await api('/customer-app/settings', { method: 'PATCH', body }); reload() })
  const copy = async () => { await navigator.clipboard.writeText(link).catch(() => {}); setCopied(true); setTimeout(() => setCopied(false), 1500) }

  return (
    <>
      <SectionHeader
        title="App khách hàng"
        description="Khách đăng nhập bằng số điện thoại và mã SMS, xem dịch vụ, gói ưu đãi, gói đã mua (còn bao nhiêu buổi, hạn dùng), tự đặt, đổi, hủy lịch. Lịch đặt từ app vào thẳng lịch hẹn, kênh “App khách”, nhân viên được xếp theo ca và kỹ năng như lịch đặt ở quầy."
      />
      <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
      {data && (
        <div className="space-y-4">
          <Card className="p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <Toggle checked={data.enabled} disabled={!edit || action.busy} onChange={(v) => save({ enabled: v })}
                      label={data.enabled ? 'Đang mở cho khách' : 'Đang tắt: khách chưa đăng nhập được'} />
              <p className="text-sm text-slate-500">{data.accounts} khách đã đăng ký · {data.bookings_30_days} lịch đặt qua app trong 30 ngày</p>
            </div>
          </Card>

          <Card className="p-4">
            <h3 className="mb-3 font-medium">Quy định đặt lịch</h3>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Khách tự hủy / đổi lịch trước giờ hẹn (tiếng)" hint="Sau mốc này khách phải gọi spa. 0 = cho đến lúc bắt đầu.">
                <input className={inputClass} type="number" min="0" max="72" value={cutoff} disabled={!edit} onChange={(e) => setCutoff(e.target.value)} />
              </Field>
              <Field label="Số lịch sắp tới tối đa mỗi khách" hint="Chống giữ chỗ rồi không đến.">
                <input className={inputClass} type="number" min="1" max="20" value={max} disabled={!edit} onChange={(e) => setMax(e.target.value)} />
              </Field>
            </div>
            {edit && (
              <Button variant="primary" className="mt-3" disabled={action.busy}
                      onClick={() => save({ cancel_cutoff_hours: toInt(cutoff), max_upcoming_bookings: toInt(max) })}>Lưu quy định</Button>
            )}
          </Card>

          <Card className="p-4">
            <h3 className="mb-1 font-medium">Đưa app cho khách</h3>
            <p className="mb-3 text-sm text-slate-500">
              Gửi link qua Zalo hoặc in mã QR đặt ở quầy. Khách mở link trên điện thoại, chọn “Thêm vào màn hình chính” (iPhone: nút Chia sẻ trong Safari) là dùng như một app.
            </p>
            <div className="flex flex-wrap items-start gap-4">
              {qr && <img src={qr} alt="Mã QR mở app khách hàng" className="h-40 w-40 rounded-lg border border-slate-200 bg-white p-2" />}
              <div className="min-w-0 flex-1 space-y-2">
                <input className={`${inputClass} font-mono text-xs`} readOnly value={link} onFocus={(e) => e.target.select()} />
                <div className="flex gap-2">
                  <Button onClick={copy}>{copied ? 'Đã chép' : 'Chép link'}</Button>
                  <Button onClick={() => window.open(link, '_blank', 'noopener')}>Mở thử</Button>
                </div>
                {!data.sms_ready && (
                  <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
                    Chưa cài nhà cung cấp SMS (SMS_PROVIDER, SMS_API_URL trong .env): bản chạy thử hiện mã ngay trên màn hình, bản chính thức sẽ không cho đăng nhập.
                    Gửi OTP cần đăng ký brandname với nhà mạng.
                  </p>
                )}
              </div>
            </div>
          </Card>
        </div>
      )}
    </>
  )
}
