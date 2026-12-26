import { can } from '../../lib/labels.js'
import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime, todayIn } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, Toggle, useAction, useLoad } from './common.jsx'
import { VAT_RATES } from '../invoices/common.js'

const TEXT = ['legal_name', 'tax_code', 'address', 'phone', 'email', 'bank_account', 'bank_name', 'series_letters']
const CATEGORIES = [['vat_dental', 'Nha khoa, khám bệnh'], ['vat_spa', 'Spa, massage, trị liệu'], ['vat_aesthetic', 'Thẩm mỹ'], ['vat_other', 'Khác']]

function formFrom(data, today) {
  return {
    ...Object.fromEntries(TEXT.map((k) => [k, data[k] || ''])),
    series_letters: data.series_letters || 'AA',
    prices_include_vat: data.prices_include_vat ?? true,
    vat_dental: data.vat_dental || 'KCT', vat_spa: data.vat_spa || '10', vat_aesthetic: data.vat_aesthetic || '10', vat_other: data.vat_other || '10',
    cit_rate: data.cit_rate ?? 20, gateway: data.gateway || 'manual', start_day: data.start_day || today,
    auto_issue: data.auto_issue || 'off', auto_summary: data.auto_summary ?? false, auto_summary_time: data.auto_summary_time || '21:30',
    api_url: data.api_url || '', api_token: '',
  }
}

/** Reads a .p12 / .pfx file as base64 (the certificate never leaves this spa's own server). */
const readBase64 = (file) => new Promise((resolve, reject) => {
  const reader = new FileReader()
  reader.onload = () => resolve(String(reader.result).split(',')[1] || '')
  reader.onerror = () => reject(reader.error)
  reader.readAsDataURL(file)
})

export default function InvoiceSection({ me, branch }) {
  const [data, error, reload] = useLoad(() => api('/invoice-settings'), [])
  const [form, setForm] = useState(null)
  const [file, setFile] = useState(null)
  const [password, setPassword] = useState('')
  const action = useAction()
  const editable = can(me, 'invoices.configure')
  const today = todayIn(branch.timezone)
  useEffect(() => { if (data) setForm(formFrom(data, today)) }, [data, today])
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))

  const save = () => action.run(async () => {
    const body = { ...form, cit_rate: Number(form.cit_rate), series_letters: form.series_letters.toUpperCase() }
    for (const k of ['phone', 'email', 'bank_account', 'bank_name']) body[k] = body[k].trim() || null
    if (!body.api_token) delete body.api_token
    await api('/invoice-settings', { method: 'PUT', body })
    reload()
  })
  const upload = () => action.run(async () => {
    await api('/invoice-settings/certificate', { method: 'PUT', body: { p12_base64: await readBase64(file), password: password || null } })
    setFile(null)
    setPassword('')
    reload()
  })
  const makeTest = () => action.run(async () => { await api('/invoice-settings/test-certificate', { method: 'POST' }); reload() })
  const removeCert = () => action.run(async () => {
    if (!window.confirm('Gỡ chứng thư số? Sau đó không ký được hóa đơn cho tới khi tải chứng thư khác lên.')) return
    await api('/invoice-settings/certificate', { method: 'DELETE' })
    reload()
  })

  const cert = data?.certificate
  return (
    <>
      <SectionHeader
        title="Hóa đơn & thuế"
        description="Hệ thống tự lập, đánh số, ký số và lưu hóa đơn điện tử ngay trên máy chủ của spa. Bước duy nhất ra ngoài là gửi hóa đơn cho cơ quan thuế cấp mã: luật yêu cầu đi qua một tổ chức T-VAN (hoặc kết nối trực tiếp, chỉ dành cho doanh nghiệp rất lớn)."
      />
      <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
      {data?.warnings?.length > 0 && (
        <div role="status" className="mb-4 space-y-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {data.warnings.map((w) => <p key={w}><span aria-hidden="true">▲ </span>{w}</p>)}
        </div>
      )}
      {form && (
        <div className="space-y-6">
          <Card className="space-y-4 p-4">
            <h2 className="text-sm font-semibold text-slate-900">Người bán trên hóa đơn</h2>
            <fieldset disabled={!editable} className="grid gap-3 sm:grid-cols-2">
              <div className="sm:col-span-2"><Field label="Tên công ty (đúng giấy đăng ký kinh doanh)"><input className={inputClass} value={form.legal_name} onChange={set('legal_name')} maxLength={400} /></Field></div>
              <Field label="Mã số thuế"><input className={inputClass} value={form.tax_code} onChange={set('tax_code')} maxLength={14} inputMode="numeric" /></Field>
              <Field label="Điện thoại"><input className={inputClass} value={form.phone} onChange={set('phone')} maxLength={32} /></Field>
              <div className="sm:col-span-2"><Field label="Địa chỉ trụ sở"><input className={inputClass} value={form.address} onChange={set('address')} maxLength={400} /></Field></div>
              <Field label="Email"><input type="email" className={inputClass} value={form.email} onChange={set('email')} maxLength={200} /></Field>
              <Field label="Số tài khoản · ngân hàng">
                <div className="flex gap-2">
                  <input className={inputClass} value={form.bank_account} onChange={set('bank_account')} maxLength={64} aria-label="Số tài khoản" />
                  <input className={inputClass} value={form.bank_name} onChange={set('bank_name')} maxLength={200} aria-label="Ngân hàng" />
                </div>
              </Field>
            </fieldset>

            <h2 className="pt-2 text-sm font-semibold text-slate-900">Ký hiệu và thuế</h2>
            <fieldset disabled={!editable} className="grid gap-3 sm:grid-cols-3">
              <Field label="Ký hiệu (2 chữ)" hint={`Năm nay: 1${data.symbol_now || `C${today.slice(2, 4)}T${form.series_letters.toUpperCase()}`}`}>
                <input className={`${inputClass} uppercase`} value={form.series_letters} onChange={set('series_letters')} maxLength={2} />
              </Field>
              <Field label="Bắt đầu lập hóa đơn từ ngày" hint="Dịch vụ làm trước ngày này không đưa vào hóa đơn">
                <input type="date" className={inputClass} value={form.start_day} onChange={set('start_day')} />
              </Field>
              <Field label="Thuế TNDN (%)" hint="Phổ biến 20%; DN nhỏ có thể thấp hơn">
                <input type="number" min={0} max={50} className={inputClass} value={form.cit_rate} onChange={set('cit_rate')} />
              </Field>
              {CATEGORIES.map(([key, label]) => (
                <Field key={key} label={`Thuế GTGT mặc định · ${label}`}>
                  <select className={inputClass} value={form[key]} onChange={set(key)}>
                    {Object.entries(VAT_RATES).map(([r, text]) => <option key={r} value={r}>{text}</option>)}
                  </select>
                </Field>
              ))}
              <div className="flex items-end pb-2">
                <Toggle checked={form.prices_include_vat} disabled={!editable} label="Giá dịch vụ đã gồm thuế GTGT"
                        onChange={(v) => setForm((f) => ({ ...f, prices_include_vat: v }))} />
              </div>
            </fieldset>
            <p className="text-xs text-slate-500">
              Khám chữa bệnh (gồm nha khoa điều trị) không chịu thuế GTGT; làm đẹp (spa, thẩm mỹ, tẩy trắng răng) chịu thuế.
              Từng dịch vụ có thể đặt thuế riêng ở Dịch vụ & bảng giá. Mức 8% (giảm thuế) chỉ áp dụng khi còn chính sách giảm: hỏi kế toán.
            </p>

            <h2 className="pt-2 text-sm font-semibold text-slate-900">Tự động xuất hóa đơn</h2>
            <fieldset disabled={!editable} className="space-y-2 text-sm">
              {[['off', 'Không tự xuất', 'nhân viên bấm xuất từng hóa đơn.'],
                ['paid', 'Khi khách trả đủ', 'dịch vụ đã làm xong và khách không còn nợ thì hệ thống tự lập, đánh số, ký và gửi ngay.'],
                ['completed', 'Khi làm xong dịch vụ', 'xuất ngay lúc hoàn thành, kể cả khách chưa trả tiền.']].map(([k, label, text]) => (
                <label key={k} className="flex items-start gap-2">
                  <input type="radio" name="auto_issue" className="mt-1" checked={form.auto_issue === k} onChange={() => setForm((f) => ({ ...f, auto_issue: k }))} />
                  <span><b>{label}</b>: {text}</span>
                </label>
              ))}
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Toggle checked={form.auto_summary} disabled={!editable} label="Mỗi tối tự xuất một hóa đơn tổng cho phần còn lại, lúc"
                        onChange={(v) => setForm((f) => ({ ...f, auto_summary: v }))} />
                <input type="time" className="rounded-lg border border-slate-300 px-2 py-1" value={form.auto_summary_time} onChange={set('auto_summary_time')} aria-label="Giờ xuất hóa đơn tổng" />
              </div>
              <p className="text-xs text-slate-500">Mỗi dịch vụ chỉ vào một hóa đơn. Khách cần hóa đơn công ty: nhập thông tin một lần ở Thu ngân → hồ sơ khách → Thông tin hóa đơn.</p>
            </fieldset>

            <h2 className="pt-2 text-sm font-semibold text-slate-900">Gửi cơ quan thuế</h2>
            <fieldset disabled={!editable} className="space-y-2 text-sm">
              <label className="flex items-start gap-2">
                <input type="radio" className="mt-1" checked={form.gateway === 'manual'} onChange={() => setForm((f) => ({ ...f, gateway: 'manual' }))} />
                <span><b>Gửi tay</b>: ký xong, kế toán tải tệp XML, nộp qua tổ chức T-VAN của công ty rồi ghi mã cơ quan thuế vào hóa đơn.</span>
              </label>
              <label className="flex items-start gap-2">
                <input type="radio" className="mt-1" checked={form.gateway === 'api'} onChange={() => setForm((f) => ({ ...f, gateway: 'api' }))} />
                <span><b>Gửi tự động</b>: ký xong hệ thống tự gửi XML đến địa chỉ kết nối, tự gửi lại khi mất mạng và tự ghi mã trả về.
                  Địa chỉ này do cơ quan thuế cấp khi chấp thuận kết nối trực tiếp, hoặc do tổ chức truyền nhận (T-VAN) cấp.</span>
              </label>
              {form.gateway === 'api' && (
                <div className="ml-6 grid gap-3 sm:grid-cols-2">
                  <Field label="Địa chỉ kết nối (https)"><input className={inputClass} value={form.api_url} onChange={set('api_url')} maxLength={300} /></Field>
                  <Field label="Mã truy cập" hint={data.has_api_token ? 'Đã lưu. Để trống nếu không đổi.' : undefined}><input type="password" autoComplete="off" className={inputClass} value={form.api_token} onChange={set('api_token')} /></Field>
                </div>
              )}
              <label className="flex items-start gap-2">
                <input type="radio" className="mt-1" checked={form.gateway === 'demo'} onChange={() => setForm((f) => ({ ...f, gateway: 'demo' }))} />
                <span><b>Giả lập</b>: cấp mã thử ngay để chạy thử quy trình. Hóa đơn không được gửi thật.</span>
              </label>
              <label className="flex items-start gap-2">
                <input type="radio" className="mt-1" checked={form.gateway === 'sandbox'} onChange={() => setForm((f) => ({ ...f, gateway: 'sandbox' }))} />
                <span><b>Nhà cung cấp thử (sandbox)</b>: kiểm tra dữ liệu như nhà cung cấp thật (mã số thuế người mua, tổng tiền…),
                  từ chối kèm mã lỗi để sửa và gửi lại. Mã cấp ra là mã thử.</span>
              </label>
            </fieldset>
            {editable && (
              <div className="flex justify-end">
                <Button variant="primary" disabled={action.busy || !form.legal_name.trim() || !form.tax_code.trim() || !form.address.trim()} onClick={save}>Lưu</Button>
              </div>
            )}
          </Card>

          {data.configured && (
            <Card className="space-y-3 p-4">
              <h2 className="text-sm font-semibold text-slate-900">Chứng thư số (chữ ký số của công ty)</h2>
              {cert ? (
                <dl className="grid grid-cols-[8rem_1fr] gap-x-2 gap-y-1 text-sm">
                  <dt className="text-slate-500">Chủ chứng thư</dt><dd className="break-all">{cert.subject} {cert.is_test && <Badge className="bg-amber-100 text-amber-800">Chứng thư thử</Badge>}</dd>
                  <dt className="text-slate-500">Nơi cấp</dt><dd className="break-all">{cert.issuer}</dd>
                  <dt className="text-slate-500">Số serial</dt><dd className="font-mono text-xs">{cert.serial}</dd>
                  <dt className="text-slate-500">Hết hạn</dt><dd>{fmtDateTime(cert.not_after, branch.timezone)}</dd>
                </dl>
              ) : <p className="text-sm text-slate-600">Chưa có chứng thư: chưa ký được hóa đơn.</p>}
              {editable && (
                <div className="space-y-3 border-t border-slate-100 pt-3">
                  <div className="grid gap-3 sm:grid-cols-[1fr_14rem_auto] sm:items-end">
                    <Field label="Tệp chứng thư (.p12 / .pfx)" hint="Mua của một nhà cung cấp chữ ký số được cấp phép; chọn loại xuất được tệp, không phải USB token">
                      <input type="file" accept=".p12,.pfx,application/x-pkcs12" className="block w-full text-sm" onChange={(e) => setFile(e.target.files?.[0] || null)} />
                    </Field>
                    <Field label="Mật khẩu tệp"><input type="password" autoComplete="off" className={inputClass} value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
                    <Button variant="primary" disabled={action.busy || !file} onClick={upload}>Tải lên</Button>
                  </div>
                  <p className="text-xs text-slate-500">Tệp và mật khẩu được mã hóa khi lưu trên máy chủ của spa, không gửi đi đâu.</p>
                  <div className="flex flex-wrap gap-2">
                    <Button disabled={action.busy} onClick={makeTest}>Tạo chứng thư thử</Button>
                    {cert && <Button variant="danger" disabled={action.busy} onClick={removeCert}>Gỡ chứng thư</Button>}
                  </div>
                </div>
              )}
            </Card>
          )}
        </div>
      )}
    </>
  )
}
