import { useEffect, useState } from 'react'

import { api } from '../../lib/api.js'

const phone = () => window.matchMedia('(pointer: coarse) and (max-width: 767px)').matches
const installed = () => window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true
const iPhone = () => /iPhone|iPad|iPod/.test(navigator.userAgent)

/** Using the system on a phone: on a computer, a code to scan; on the phone, how to keep it on the home screen. */
export default function PhoneSection() {
  const address = window.location.origin
  const local = ['localhost', '127.0.0.1'].includes(window.location.hostname)
  const onPhone = phone()
  const [code, setCode] = useState(null)
  useEffect(() => {
    if (!onPhone && !local) api('/auth/phone-code', { params: { address } }).then((r) => setCode(r.svg)).catch(() => {})
  }, [address, local, onPhone])
  if (installed()) return null

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5">
      <h2 className="font-medium text-slate-900">{onPhone ? 'Đưa ra màn hình chính' : 'Dùng trên điện thoại'}</h2>
      {onPhone ? (
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-slate-600">
          {iPhone() ? (
            <>
              <li>Mở trang này bằng Safari, bấm nút <b>Chia sẻ</b> (hình vuông có mũi tên lên).</li>
              <li>Chọn <b>Thêm vào MH chính</b>, bấm <b>Thêm</b>.</li>
            </>
          ) : (
            <>
              <li>Mở trang này bằng Chrome, bấm nút <b>⋮</b> ở góc trên.</li>
              <li>Chọn <b>Thêm vào màn hình chính</b> hoặc <b>Cài đặt ứng dụng</b>.</li>
            </>
          )}
          <li>Lần sau mở từ biểu tượng Danama QL màu xanh dương, không cần gõ địa chỉ.</li>
        </ol>
      ) : local ? (
        <p className="mt-1 text-sm text-slate-600">
          Bạn đang mở bằng địa chỉ riêng của máy này ({address}), điện thoại không vào được. Mở lại trang này bằng địa chỉ mạng
          của máy chủ, ví dụ http://192.168.1.10:8010, để hiện mã QR cho điện thoại quét.
        </p>
      ) : (
        <div className="mt-2 flex flex-wrap items-center gap-5">
          {code && <img alt={`Mã QR mở ${address}`} className="h-40 w-40 rounded-lg ring-1 ring-slate-200" src={`data:image/svg+xml;utf8,${encodeURIComponent(code)}`} />}
          <ol className="min-w-0 flex-1 basis-60 list-decimal space-y-1 pl-5 text-sm text-slate-600">
            <li>Điện thoại vào cùng Wi-Fi với máy chủ (không cần nếu hệ thống có tên miền riêng).</li>
            <li>Mở máy ảnh, quét mã này, hoặc gõ <b className="break-all">{address}</b>.</li>
            <li>Đăng nhập bằng tài khoản của mình, rồi xem mục <b>Tài khoản</b> để đưa ra màn hình chính.</li>
          </ol>
        </div>
      )}
    </section>
  )
}
