// App khách hàng Nha Khoa Quốc Tế APEC. Mọi dữ liệu lấy từ máy chủ, chỉ của chính khách đang đăng nhập.
const $ = (q, el = document) => el.querySelector(q)
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])
const TZ = 'Asia/Ho_Chi_Minh', KEY = 'apec.token'
const PHOTO = { 'rang-su': 'rang-su', veneer: 'veneer', 'nieng-rang': 'nieng-rang', implant: 'implant', 'tay-trang': 'tay-trang', 'tong-quat': 'tong-quat', 'noi-nha': 'phong-dieu-tri', 'rang-khon': 'phong-cho', 'thao-lap': 'su-doi', 'dinh-da': 'tu-van' }
const GROUPS = [['Tất cả', () => 1], ['Tổng quát', s => ['tong-quat', 'noi-nha', 'rang-khon'].includes(s.id)], ['Thẩm mỹ', s => ['rang-su', 'veneer', 'tay-trang', 'dinh-da'].includes(s.id)], ['Chỉnh nha', s => s.id === 'nieng-rang'], ['Trồng răng', s => ['implant', 'thao-lap'].includes(s.id)]]
const ZALO = 'https://zalo.me/0765468899', MAP = 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent('14 Nguyễn Hữu Thọ, Hòa Cường, Đà Nẵng')
const HOURS = '7:30 đến 19:30, tất cả các ngày'
const SHORT = { 'tong-quat': 'Khám và lấy cao răng', 'noi-nha': 'Trám răng, chữa tủy', 'rang-khon': 'Nhổ răng khôn', 'thao-lap': 'Hàm tháo lắp', 'dinh-da': 'Gắn đá răng' }
const installed = navigator.standalone || matchMedia('(display-mode: standalone)').matches
const isIos = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
let cfg = null, me = null, bookings = null, care = null, careError = null, group = 0, find = '', B = null, sign = {}, talk = [], ask = {}
const store = { get: k => { try { return localStorage.getItem(k) } catch { return null } }, set: (k, v) => { try { localStorage.setItem(k, v) } catch { /* chế độ riêng tư */ } }, del: k => { try { localStorage.removeItem(k) } catch { /* */ } } }

// ---------------------------------------------------------------- máy chủ
const ERR = {
  network: 'Không kết nối được phòng khám. Kiểm tra mạng rồi thử lại.', invalid_phone: 'Số điện thoại chưa đúng.', otp_rate_limited: 'Bạn lấy mã nhiều lần quá, thử lại sau ít phút.',
  otp_wrong: 'Mã chưa đúng, kiểm tra lại giúp mình.', otp_expired: 'Mã đã hết hạn, hãy lấy mã mới.', sms_not_configured: 'Phòng khám chưa bật gửi mã, vui lòng gọi điện.', sms_failed: 'Chưa gửi được mã, thử lại sau một phút.',
  consent_required: 'Bạn cần đồng ý điều khoản để dùng app.', too_many_upcoming: 'Bạn đang có nhiều lịch hẹn chưa tới. Hủy bớt hoặc gọi phòng khám nhé.', too_late_to_change: 'Lịch sát giờ quá, vui lòng gọi phòng khám để đổi.',
  customer_busy: 'Bạn đã có lịch khác trùng giờ này.', employee_busy: 'Giờ này vừa có người đặt, chọn giờ khác nhé.', resource_unavailable: 'Giờ này vừa hết ghế, chọn giờ khác nhé.', employee_not_on_shift: 'Giờ này bác sĩ không có ca.', start_too_soon: 'Giờ này đã qua.', app_disabled: 'Phòng khám đang tạm đóng đặt lịch qua app.',
}
async function api(path, { method = 'GET', body, token } = {}) {
  const auth = token || store.get(KEY)
  let res
  try {
    res = await fetch('/api/v1/app' + path, { method, headers: { ...(auth ? { Authorization: 'Bearer ' + auth } : {}), ...(body ? { 'Content-Type': 'application/json' } : {}) }, body: body && JSON.stringify(body) })
  } catch { throw Object.assign(new Error(ERR.network), { code: 'network' }) }
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (res.ok) return data
  const code = data?.error?.code || (res.status === 422 ? 'invalid' : 'http_' + res.status)
  if (res.status === 401 && !token && auth) { leave(); go('/chao') }
  throw Object.assign(new Error(ERR[code] || (code === 'invalid' ? 'Thông tin chưa đúng, kiểm tra lại giúp mình.' : 'Có lỗi xảy ra, thử lại sau nhé.')), { code })
}
const leave = () => { store.del(KEY); me = bookings = care = careError = null; talk = []; ask = {}; ['apec.brush'].forEach(store.del) }
async function load(force) {
  if (bookings && !force) return
  const plans = api('/me/treatments').then(d => [d, null], e => [null, e])
  ;[me, bookings, [care, careError]] = await Promise.all([api('/me'), api('/me/bookings'), plans])
  if (careError && careError.code !== 'health_consent_required') { const e = careError; bookings = null; throw e }
}

// ---------------------------------------------------------------- ngày giờ, tiền
const dayKey = (d = new Date()) => new Date(d).toLocaleDateString('en-CA', { timeZone: TZ })
const shift = (key, n) => { const d = new Date(key + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10) }
const hhmm = d => new Date(d).toLocaleTimeString('vi-VN', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const noon = key => new Date(key + 'T12:00:00+07:00')
const WD = ['Chủ nhật', 'Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7']
const wday = key => WD[new Date(key + 'T12:00:00Z').getUTCDay()]
const dm = key => `${Number(key.slice(8))}/${Number(key.slice(5, 7))}`
const dmy = v => { const k = v.length > 10 ? dayKey(v) : v; return `${k.slice(8)}/${k.slice(5, 7)}/${k.slice(0, 4)}` }
const dayText = key => { const t = dayKey(); return key === t ? 'Hôm nay' : key === shift(t, 1) ? 'Ngày mai' : `${wday(key)}, ${dm(key)}` }
const when = d => `${hhmm(d)} · ${dayText(dayKey(d))}`
const vnd = n => new Intl.NumberFormat('vi-VN').format(n) + 'đ'
const gapDays = key => Math.round((noon(key) - noon(dayKey())) / 864e5)

const svc = key => byId(key), label = s => SHORT[s.id] || s.name
const offer = key => cfg.services.find(s => s.key === key), keyOf = id => cfg.services.find(s => s.id === id)?.key
const upcoming = () => (bookings || []).filter(b => ['held', 'confirmed'].includes(b.status) && new Date(b.end_at) > new Date()).sort((a, b) => a.start_at.localeCompare(b.start_at))
const active = () => care?.plans.find(p => p.status === 'accepted')
const doneOf = p => p.steps.filter(s => s.status === 'done').length
const tel = () => 'tel:' + cfg.phone.replace(/\D/g, '')

// ---------------------------------------------------------------- khung màn hình
const go = path => { if (location.hash === '#' + path) draw(); else location.hash = path }
const toast = text => { const t = $('#toast'); t.textContent = text; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true }, 3600) }
const top_ = (title, right = '') => `<header class="top"><button class="sq" data-do="back" aria-label="Quay lại">${ic('back')}</button><h1>${esc(title)}</h1>${right || '<span class="sq ghost"></span>'}</header>`
const demoNote = () => cfg?.demo ? '<p class="demo">Bản dùng thử: bác sĩ, phác đồ và số tiền là dữ liệu mẫu.</p>' : ''
const empty = (icon, title, text, button = '') => `<div class="empty"><i>${ic(icon, 28)}</i><b>${title}</b><p>${text}</p>${button}</div>`
const bookCard = (b, big) => { const k = dayKey(b.start_at); return `<article class="bk ${big ? 'big' : ''}"><div class="dt"><small>${wday(k).replace('Chủ nhật', 'CN')}</small><b>${k.slice(8)}</b><small>Th ${Number(k.slice(5, 7))}</small></div><div><b>${esc(b.service_name)}</b><span>${ic('clock', 16)}${hhmm(b.start_at)} đến ${hhmm(b.end_at)}</span><span>${ic('user', 16)}${esc(b.staff_name || 'Bác sĩ APEC')}</span></div></article>` }
const planBar = p => { const d = doneOf(p), n = p.steps.length; return { d, n, part: n ? d / n : 0 } }
const TABS = [['nha', 'home', 'Trang chủ'], ['phac-do', 'plan', 'Phác đồ'], ['lich', 'cal', 'Lịch hẹn'], ['toi', 'user', 'Tài khoản']]

function notices() {
  const out = []
  for (const b of upcoming().slice(0, 3)) { const n = gapDays(dayKey(b.start_at)); if (n <= 7) out.push(['cal', n < 1 ? 'Hôm nay bạn có lịch khám' : n === 1 ? 'Ngày mai bạn có lịch khám' : `Còn ${n} ngày tới lịch khám`, `${b.service_name}, ${hhmm(b.start_at)} ${dayText(dayKey(b.start_at)).toLowerCase()}`, '/lich']) }
  for (const p of care?.plans || []) {
    if (p.overdue_vnd > 0) out.push(['money', 'Có đợt thanh toán đã tới hạn', `${p.title}: ${vnd(p.overdue_vnd)}`, '/phac-do/' + p.id])
    else if (p.next_due && gapDays(p.next_due.day) <= 35) out.push(['money', 'Sắp tới đợt thanh toán', `${p.title}: ${vnd(p.next_due.amount_vnd)}, hạn ${dmy(p.next_due.day)}`, '/phac-do/' + p.id])
    if (p.status === 'quote' && !p.expired) out.push(['plan', 'Có báo giá chờ bạn xem', `${p.title}${p.valid_until ? `, còn hiệu lực tới ${dmy(p.valid_until)}` : ''}`, '/phac-do/' + p.id])
  }
  for (const f of care?.follow_ups || []) if (gapDays(f.due_on) <= 35) out.push(['clock', 'Bác sĩ hẹn tái khám', `Khoảng ngày ${dmy(f.due_on)}. Đặt giờ sớm để chọn được khung giờ đẹp.`, '/phac-do'])
  return out
}

const PAGES = {
  chao: () => `<section class="hello"><img class="brand" src="/logo.png" alt="Nha Khoa Quốc Tế APEC" width="46" height="43"><h1>Nụ cười tự tin<br>Chăm sóc tận tâm.</h1><p>Đặt lịch, hỏi trợ lý và theo dõi điều trị tại Nha Khoa Quốc Tế APEC.</p>${mascot()}
    <div class="foot"><button class="pill" data-go="/vao">Bắt đầu</button>${installed ? '' : `<button class="pill glass" data-go="/cai-dat">${ic('down', 19)}Thêm vào màn hình chính</button>`}</div></section>`,

  vao: () => `${top_('')}<section class="auth"><h2>Số điện thoại<br><b>của bạn là gì?</b></h2><p>APEC dùng số này để tìm lịch hẹn và phác đồ của bạn.</p>
    <form data-form="phone"><label for="phone">Số điện thoại</label><input id="phone" name="phone" type="tel" inputmode="tel" autocomplete="tel" placeholder="0912 345 678" required maxlength="16" value="${esc(sign.phone || '')}"><p class="err" role="alert" hidden></p><button class="pill">Nhận mã</button></form>${cfg?.demo ? '<p class="demo">Bản dùng thử: nhập số nào cũng được, mã sẽ hiện ngay trên màn hình.</p>' : ''}</section>`,

  ma: () => !sign.phone ? go('/vao') : `${top_('')}<section class="auth"><h2>Nhập mã<br><b>6 chữ số</b></h2><p>Mã dùng một lần cho số ${esc(sign.phone)}, hết hạn sau 5 phút.</p>${sign.dev ? `<p class="code">Mã dùng thử của bạn <b>${esc(sign.dev)}</b></p>` : ''}
    <form data-form="code"><label for="code">Mã xác nhận</label><input id="code" class="otp" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" required><p class="err" role="alert" hidden></p><button class="pill">Xác nhận</button><button type="button" class="link" data-do="resend">Gửi lại mã</button></form></section>`,

  ten: () => !sign.token ? go('/vao') : `${top_('')}<section class="auth"><h2>Chào bạn,<br><b>mình xưng hô thế nào?</b></h2>
    <form data-form="name"><label for="name">Họ và tên</label><input id="name" name="name" autocomplete="name" required maxlength="100" placeholder="Nguyễn Văn A" value="${esc(sign.name || '')}">
    <label class="ck"><input type="checkbox" name="consent" required><span>Tôi đồng ý để APEC dùng tên, số điện thoại và lịch hẹn của tôi để phục vụ việc khám.</span></label>
    <label class="ck"><input type="checkbox" name="health"><span>Tôi cho phép hiện thông tin điều trị (phác đồ, răng đã làm) trong app. Có thể tắt bất cứ lúc nào.</span></label>
    <p class="err" role="alert" hidden></p><button class="pill">Vào app</button></form></section>`,

  nha: () => {
    const h = Number(hhmm(new Date()).slice(0, 2)), hi = h < 11 ? 'Chào buổi sáng' : h < 14 ? 'Chào buổi trưa' : h < 18 ? 'Chào buổi chiều' : 'Chào buổi tối'
    const next = upcoming()[0], p = active(), bar = p && planBar(p), n = notices().length
    return `<header class="hi"><button class="ava" data-go="/toi" aria-label="Tài khoản">${esc(initials(me.full_name))}</button><div><small>${hi}</small><b>${esc(me.full_name)}</b></div><button class="sq" data-go="/thong-bao" aria-label="Thông báo${n ? `, ${n} mục` : ''}">${ic('bell')}${n ? '<i class="dot"></i>' : ''}</button></header>
    <h2 class="big">Hôm nay bạn cần<br><b>chăm sóc gì?</b></h2>
    <label class="find">${ic('search', 20)}<input id="find" type="search" placeholder="Tìm dịch vụ, ví dụ: niềng răng" value="${esc(find)}" aria-label="Tìm dịch vụ"></label>
    ${next ? `<button class="up" data-go="/lich">${bookCard(next)}<span class="go">${ic('next', 20)}</span></button>` : ''}
    ${p ? `<button class="prog" data-go="/phac-do/${p.id}">${ring(bar.part, 66, `${Math.round(bar.part * 100)}%`)}<span><small>Phác đồ đang điều trị</small><b>${esc(p.title)}</b><small>${bar.d}/${bar.n} bước đã xong</small></span><span class="go">${ic('next', 20)}</span></button>` : ''}
    <div class="tools"><button data-go="/bot"><i class="b">${ic('spark')}</i>Hỏi trợ lý</button><button data-go="/chai-rang"><i>${ic('brush')}</i>Chải răng</button><button data-go="/cham-soc"><i>${ic('heart')}</i>Chăm sóc</button><button data-go="/cam-nang"><i>${ic('book')}</i>Cẩm nang</button></div>
    <div class="cats" role="group" aria-label="Nhóm dịch vụ">${GROUPS.map(([g], i) => `<button data-do="group" data-i="${i}" aria-pressed="${i === group}">${g}</button>`).join('')}</div><div id="list">${services()}</div>`
  },

  'dich-vu': key => {
    if (!key) return `${top_('Chọn dịch vụ')}<div class="cats" role="group">${GROUPS.map(([g], i) => `<button data-do="group" data-i="${i}" aria-pressed="${i === group}">${g}</button>`).join('')}</div><div id="list">${services()}</div>`
    const s = svc(key); if (!s) return go('/nha')
    return `<section class="hero"><img src="/photos/${PHOTO[key]}.jpg" alt="">${top_('')}</section><section class="sheet"><h2>${esc(s.name)}</h2><p class="mut">${esc(s.group)}</p>
      <div class="stats"><span><i>${ic('clock', 18)}</i><small>Thời gian</small><b>${esc(s.time || `Khoảng ${offer(key)?.minutes || 30} phút`)}</b></span><span><i>${ic('shield', 18)}</i><small>Sau điều trị</small><b>${esc(s.policy || 'Có hướng dẫn chăm sóc')}</b></span></div>
      <p>${esc(s.text)}</p>${s.fit ? `<h3>Phù hợp khi</h3><ul class="ticks">${s.fit.map(f => `<li>${ic('check', 18)}${esc(f)}</li>`).join('')}</ul>` : ''}${s.steps ? `<h3>Các bước</h3><ol class="steps">${s.steps.map(([a, b]) => `<li><b>${esc(a)}</b><span>${esc(b)}</span></li>`).join('')}</ol>` : ''}${s.note ? `<p class="note">${ic('alert', 20)}<span>${esc(s.note)}</span></p>` : ''}</section>
      <div class="bar">${offer(key) ? `<button class="pill" data-go="/dat/${key}">Đặt lịch</button>` : `<a class="pill" href="${tel()}">Gọi đặt lịch</a>`}<a class="rd" href="${tel()}" aria-label="Gọi phòng khám">${ic('phone')}</a><button class="rd" data-go="/bot" aria-label="Hỏi trợ lý">${ic('chat')}</button></div>`
  },

  dat: key => {
    if (!B || B.key !== key || (!B.move && location.hash.includes('/doi/'))) B = { key, day: dayKey(), week: 0, staff: '' }
    const s = svc(key); if (!s || !offer(key)) return go('/dich-vu')
    if (B.slots === undefined) { B.slots = null; slots() }
    return `<section class="hero low"><img src="/photos/${PHOTO[key]}.jpg" alt="">${top_('')}</section><section class="sheet"><h2>${esc(B.move ? 'Đổi giờ hẹn' : label(s))}</h2><p class="mut">${B.move ? esc(label(s)) + ', lịch cũ ' + when(B.move.start_at) : esc(cfg.address)}</p>
      <div class="stats"><span><i>${ic('clock', 18)}</i><small>Mỗi lần hẹn</small><b>${offer(key).minutes} phút</b></span><span><i>${ic('swap', 18)}</i><small>Đổi, hủy trong app</small><b>Trước ${cfg.cancel_cutoff_hours} giờ</b></span></div>
      <div class="row"><h3>Chọn ngày</h3><span class="wk"><button data-do="week" data-n="-1" aria-label="Tuần trước" ${B.week ? '' : 'disabled'}>${ic('back', 18)}</button><button data-do="week" data-n="1" aria-label="Tuần sau" ${B.week < 3 ? '' : 'disabled'}>${ic('next', 18)}</button></span></div>
      <div class="days">${Array.from({ length: 7 }, (_, i) => { const d = shift(dayKey(), B.week * 7 + i); return `<button data-do="day" data-d="${d}" aria-pressed="${d === B.day}" aria-label="${wday(d)} ${dm(d)}"><small>${wday(d).replace('Chủ nhật', 'CN').replace('Thứ ', 'T')}</small><b>${Number(d.slice(8))}</b></button>` }).join('')}</div>
      <div id="slots">${slotList()}</div></section>
      <div class="bar"><button class="pill" data-do="book" ${B.start ? '' : 'disabled'}>${B.start ? `${B.move ? 'Đổi sang' : 'Đặt lịch'} ${hhmm(B.start)}, ${dm(B.day)}` : 'Chọn giờ hẹn'}</button><a class="rd" href="${tel()}" aria-label="Gọi phòng khám">${ic('phone')}</a><button class="rd" data-go="/bot" aria-label="Hỏi trợ lý">${ic('chat')}</button></div>`
  },

  lich: () => {
    const up = upcoming(), old = bookings.filter(b => !up.includes(b)).slice(0, 20)
    const S = { completed: 'Đã khám', cancelled: 'Đã hủy', no_show: 'Không đến', in_service: 'Đang khám', checked_in: 'Đã tới', expired: 'Hết hạn', held: 'Chờ', confirmed: 'Đã qua giờ' }
    return `<header class="ttl"><h1>Lịch hẹn</h1><button class="sq" data-go="/dich-vu" aria-label="Đặt lịch mới">${ic('cal')}</button></header>
      ${up.length ? up.map(b => `<div class="card">${bookCard(b, 1)}<div class="two">${b.can_change ? `<button class="pill sm soft" data-do="cancel" data-id="${b.id}">Hủy lịch</button><button class="pill sm" data-do="move" data-id="${b.id}">Đổi giờ</button>` : `<p class="mut">Sát giờ hẹn, vui lòng gọi để đổi hoặc hủy.</p><a class="pill sm" href="${tel()}">Gọi</a>`}</div></div>`).join('') : empty('cal', 'Chưa có lịch hẹn', 'Chọn dịch vụ và giờ trống, chỉ mất khoảng một phút.', '<button class="pill sm" data-go="/dich-vu">Đặt lịch</button>')}
      ${up.length ? '<button class="pill soft" data-go="/dich-vu">Đặt thêm lịch</button>' : ''}
      ${old.length ? `<h3>Trước đây</h3><div class="card list">${old.map(b => `<div><span><b>${esc(b.service_name)}</b><small>${when(b.start_at)}</small></span><em>${S[b.status] || ''}</em></div>`).join('')}</div>` : ''}`
  },

  'phac-do': id => {
    if (careError) return `<header class="ttl"><h1>Phác đồ điều trị</h1></header>${empty('shield', 'Cần bạn cho phép', 'Phác đồ là thông tin sức khỏe, nên app chỉ hiện khi bạn đồng ý. Bạn có thể tắt lại trong Tài khoản.', '<button class="pill sm" data-do="health" data-v="1">Cho phép hiện</button>')}`
    if (id) return plan(care.plans.find(p => p.id === id))
    const sec = (title, st) => { const l = care.plans.filter(p => p.status === st); return l.length ? `<h3>${title}</h3>${l.map(planCard).join('')}` : '' }
    const f = care.follow_ups[0]
    return `<header class="ttl"><h1>Phác đồ điều trị</h1></header>${demoNote()}${care.plans.length ? '' : empty('plan', 'Chưa có phác đồ', 'Sau khi khám, bác sĩ lập phác đồ và bạn sẽ thấy từng bước ở đây.', '<button class="pill sm" data-go="/dat/tong-quat">Đặt lịch khám</button>')}
      ${f ? `<div class="card fu"><i>${ic('clock')}</i><span><small>Bác sĩ hẹn tái khám</small><b>Khoảng ${dmy(f.due_on)}</b></span><button class="pill sm" data-do="follow" data-d="${f.due_on}">Đặt giờ</button></div>` : ''}${sec('Đang điều trị', 'accepted')}${sec('Báo giá chờ bạn xem', 'quote')}${sec('Đã hoàn thành', 'completed')}`
  },

  bot: () => botPage(),

  'thong-bao': () => { const l = notices(); return `${top_('Thông báo')}${l.length ? `<div class="card list">${l.map(([i, a, b, to]) => `<button data-go="${to}"><i>${ic(i, 20)}</i><span><b>${esc(a)}</b><small>${esc(b)}</small></span>${ic('next', 18)}</button>`).join('')}</div>` : empty('bell', 'Chưa có gì mới', 'Lịch khám, đợt thanh toán và lịch tái khám sắp tới sẽ hiện ở đây.')}` },

  'chai-rang': () => { const b = brushLog(); return `${top_('Chải răng 2 phút')}<section class="brush"><div id="tim">${ring(0, 230, '<b>2:00</b><small>Sẵn sàng</small>')}</div><p id="zone">Chia miệng làm 4 vùng, mỗi vùng 30 giây.</p><button class="pill" data-do="brush">Bắt đầu</button></section>
    <div class="card wkb"><b>7 ngày gần đây</b><div>${Array.from({ length: 7 }, (_, i) => { const d = shift(dayKey(), i - 6), n = b[d] || 0; return `<span class="${n > 1 ? 'two' : n ? 'one' : ''}"><i>${n ? ic('check', 16) : ''}</i><small>${wday(d).replace('Chủ nhật', 'CN').replace('Thứ ', 'T')}</small></span>` }).join('')}</div><p class="mut">Ô nhạt: đã chải một lần. Ô đậm: hai lần trở lên. Chỉ lưu trên máy của bạn.</p></div>` },

  'cham-soc': key => key ? guide(key) : `${top_('Chăm sóc tại nhà')}<p class="lead">Chọn việc bạn vừa làm để xem cách giữ gìn. Luôn ưu tiên lời dặn riêng của bác sĩ.</p><div class="card list">${Object.keys(CARE).map(k => `<button data-go="/cham-soc/${k}"><i>${ic('tooth', 20)}</i><span><b>${CARE[k].title}</b></span>${ic('next', 18)}</button>`).join('')}</div><button class="card red" data-go="/khan-cap"><i>${ic('alert')}</i><span><b>Đau nhiều, sưng hoặc chảy máu?</b><small>Xem khi nào cần tới ngay</small></span></button>`,

  'khan-cap': () => `${top_('Khi cần gấp')}<div class="card red tall"><b>Gọi 115 hoặc tới bệnh viện ngay nếu</b><ul><li>Khó thở, khó nuốt</li><li>Sưng lan ra mặt, cổ hoặc mắt</li><li>Chảy máu nhiều, ép gạc 20 phút không ngừng</li><li>Chấn thương mặt, nghi gãy hàm</li></ul><a class="pill sm" href="tel:115">Gọi 115</a></div>
    <div class="card txt"><b>Gọi APEC trong ngày nếu</b><ul><li>Đau tăng dần sau 2 đến 3 ngày nhổ răng</li><li>Sốt, sưng nướu có mủ</li><li>Răng gãy, răng lung lay sau va chạm</li><li>Bung mắc cài, dây cung đâm vào má</li></ul><a class="pill sm" href="${tel()}">Gọi phòng khám</a></div>
    <div class="card txt"><b>Răng người lớn rơi ra ngoài</b><p>Cầm phần thân răng, không chạm chân răng. Rửa nhẹ nếu bẩn, giữ răng trong sữa rồi tới nha sĩ càng sớm càng tốt, tốt nhất trong vòng một giờ.</p></div>`,

  'cam-nang': id => { const p = id && POSTS.find(x => x.id === id); return p ? `<section class="hero low"><img src="/photos/${postPic(p)}.jpg" alt="">${top_('')}</section><section class="sheet"><p class="mut">${esc(p.group)} · ${p.min} phút đọc</p><h2>${esc(p.title)}</h2><p class="lead">${esc(p.summary)}</p>${p.body.map(([h, ps]) => `<h3>${esc(h)}</h3>${ps.map(x => `<p>${esc(x)}</p>`).join('')}`).join('')}${p.source ? `<p class="mut">Tham khảo: ${esc(p.source[0])}</p>` : ''}</section>`
    : `${top_('Cẩm nang')}${POSTS.map(x => `<button class="post" data-go="/cam-nang/${x.id}"><img src="/photos/${postPic(x)}.jpg" alt="" loading="lazy"><span><small>${esc(x.group)}</small><b>${esc(x.title)}</b><small>${x.min} phút đọc</small></span></button>`).join('')}` },

  'phong-kham': () => `<section class="hero"><img src="/photos/sanh.jpg" alt="Sảnh phòng khám">${top_('')}</section><section class="sheet"><h2>${esc(cfg.name)}</h2><div class="card list flat"><a href="${MAP}" target="_blank" rel="noopener"><i>${ic('pin', 20)}</i><span><b>${esc(cfg.address)}</b><small>Mở bản đồ chỉ đường</small></span>${ic('next', 18)}</a><div><i>${ic('clock', 20)}</i><span><b>${esc(cfg.hours || HOURS)}</b><small>Giờ làm việc</small></span></div><a href="${tel()}"><i>${ic('phone', 20)}</i><span><b>${esc(phoneText(cfg.phone))}</b><small>Gọi điện</small></span>${ic('next', 18)}</a><a href="${ZALO}" target="_blank" rel="noopener"><i>${ic('chat', 20)}</i><span><b>Zalo</b><small>Nhắn cho nhân viên</small></span>${ic('next', 18)}</a></div>
    <h3>Không gian</h3><div class="pics">${['phong-dieu-tri', 'phong-cho', 'tu-van'].map(p => `<img src="/photos/${p}.jpg" alt="" loading="lazy">`).join('')}</div></section>`,

  toi: () => `<header class="ttl"><h1>Tài khoản</h1></header><div class="card me"><span class="ava lg">${esc(initials(me.full_name))}</span><span><b>${esc(me.full_name)}</b><small>${esc(phoneText(me.phone))}</small></span><button class="sq" data-do="rename" aria-label="Sửa tên">${ic('edit')}</button></div>
    <div class="card list"><button data-go="/phong-kham"><i>${ic('pin', 20)}</i><span><b>Phòng khám APEC</b><small>Địa chỉ, giờ làm, Zalo</small></span>${ic('next', 18)}</button>${installed ? '' : `<button data-go="/cai-dat"><i>${ic('down', 20)}</i><span><b>Thêm vào màn hình chính</b><small>iPhone và Android</small></span>${ic('next', 18)}</button>`}<button data-go="/khan-cap"><i>${ic('alert', 20)}</i><span><b>Khi cần gấp</b><small>Đau nhiều, sưng, chảy máu</small></span>${ic('next', 18)}</button></div>
    <h3>Quyền riêng tư</h3><div class="card list"><div><i>${ic('shield', 20)}</i><span><b>Hiện thông tin điều trị</b><small>Phác đồ và răng đã làm</small></span><button class="sw" role="switch" aria-checked="${!!me.health_consent}" aria-label="Hiện thông tin điều trị" data-do="health" data-v="${me.health_consent ? '' : 1}"><i></i></button></div><button data-do="outall"><i>${ic('out', 20)}</i><span><b>Đăng xuất mọi thiết bị</b></span></button><button data-do="close" class="dg"><i>${ic('close', 20)}</i><span><b>Đóng tài khoản app</b><small>Rút lại đồng ý dùng dữ liệu</small></span></button></div>
    <button class="pill soft" data-do="out">Đăng xuất</button>${demoNote()}`,

  'cai-dat': () => `${top_('Thêm vào màn hình')}${isIos ? iosSteps() + droidSteps() : droidSteps() + iosSteps()}`,
}
const initials = n => (n || 'A').trim().split(/\s+/).slice(-2).map(w => w[0]).join('').toUpperCase()
const phoneText = p => (p || '').replace(/\D/g, '').replace(/^(\d{4})(\d{3})(\d{3})$/, '$1 $2 $3')
const postPic = p => ['implant', 'nieng-rang', 'rang-su', 'tay-trang', 'veneer', 'tu-van'].includes(p.pic) ? p.pic : /nieng/.test(p.id) ? 'nieng-rang' : /su-/.test(p.id) ? 'rang-su' : /trang/.test(p.id) ? 'tay-trang' : /khon/.test(p.id) ? 'phong-cho' : /tuy|nha-chu/.test(p.id) ? 'phong-dieu-tri' : 'tong-quat'
const iosSteps = () => `<div class="card txt"><b>iPhone, iPad</b><ol><li>Mở địa chỉ <strong>${esc(location.host)}</strong> bằng Safari.</li><li>Bấm nút Chia sẻ (ô vuông có mũi tên lên).</li><li>Chọn <strong>Thêm vào MH chính</strong>, rồi bấm Thêm.</li></ol></div>`
const droidSteps = () => `<div class="card txt"><b>Android</b><ol><li>Mở địa chỉ <strong>${esc(location.host)}</strong> bằng Chrome.</li><li>Bấm nút ba chấm ở góc phải.</li><li>Chọn <strong>Thêm vào màn hình chính</strong>.</li></ol></div>`

function services() {
  const q = Bot.plain(find), hit = q && Bot.parse(find, dayKey()).service
  const l = [byId('tong-quat'), ...SERVICES.filter(s => s.id !== 'tong-quat')].filter(s => q ? s.id === hit || Bot.plain(`${s.name} ${label(s)} ${s.group}`).includes(q) : GROUPS[group][1](s))
  return l.map(s => `<article class="sv"><img src="/photos/${PHOTO[s.id]}.jpg" alt="" loading="lazy"><button class="ov" data-go="/dich-vu/${s.id}" aria-label="Xem ${esc(label(s))}"></button><div><b>${esc(label(s))}</b><small>${esc(s.group)}</small><span>${ic('clock', 16)}${offer(s.id)?.minutes || 30} phút mỗi lần</span></div><button class="fr" data-go="/dat/${s.id}">Đặt lịch ${ic('next', 16)}</button></article>`).join('') || empty('search', 'Chưa tìm thấy', 'Thử từ khác, hoặc hỏi trợ lý.', '<button class="pill sm" data-go="/bot">Hỏi trợ lý</button>')
}

// ---------------------------------------------------------------- phác đồ
const teeth = steps => { const all = t => (t || '').match(/\b[1-4][1-8]\b/g)?.map(Number) || [], jaw = t => /2 hàm/i.test(t || '') ? [1, 2, 3, 4] : /hàm trên/i.test(t || '') ? [1, 2] : /hàm dưới/i.test(t || '') ? [3, 4] : []; const nums = s => [...all(s.tooth), ...jaw(s.tooth).flatMap(q => [1, 2, 3, 4, 5, 6, 7].map(n => q * 10 + n))]; const d = [...new Set(steps.filter(s => s.status === 'done').flatMap(nums))]; return [d, [...new Set(steps.filter(s => s.status !== 'done').flatMap(nums))].filter(n => !d.includes(n))] }
const planCard = p => { const b = planBar(p); return `<button class="card pl" data-go="/phac-do/${p.id}">${p.status === 'quote' ? `<i class="q">${ic('plan')}</i>` : ring(b.part, 62, p.status === 'completed' ? ic('check', 22) : Math.round(b.part * 100) + '%')}<span><b>${esc(p.title)}</b><small>${esc(p.doctor_name || '')}</small><small>${p.status === 'quote' ? vnd(p.value_vnd) : `${b.d}/${b.n} bước đã xong`}</small></span><span class="go">${ic('next', 20)}</span></button>` }
function plan(p) {
  if (!p) return go('/phac-do')
  const b = planBar(p), [d, n] = teeth(p.steps), quote = p.status === 'quote', cur = p.steps.find(s => s.status === 'doing') || p.steps.find(s => s.status === 'next')
  const single = [...d, ...n].length < 8, METHOD = { cash: 'Tiền mặt', bank_transfer: 'Chuyển khoản', card: 'Thẻ', ewallet: 'Ví điện tử' }
  let left = p.paid_vnd
  return `${top_(quote ? 'Báo giá' : 'Phác đồ')}<section class="ph">${quote ? '' : ring(b.part, 104, `<b>${Math.round(b.part * 100)}%</b>`)}<div><h2>${esc(p.title)}</h2><p>${esc(p.doctor_name || '')}</p><p>${quote ? (p.expired ? 'Báo giá đã hết hạn' : p.valid_until ? 'Hiệu lực tới ' + dmy(p.valid_until) : '') : `${b.d}/${b.n} bước, bắt đầu ${dmy(p.started_at)}`}</p></div></section>${demoNote()}
    ${!quote && cur ? `<div class="card nx"><small>Bước tiếp theo</small><b>${esc(cur.name)}</b><button class="pill sm" data-do="next" data-id="${p.id}">Đặt lịch cho bước này</button></div>` : ''}
    ${d.length + n.length ? `<div class="card"><b>Răng trong phác đồ</b>${chart(d, n)}<p class="leg">${d.length ? `<span class="d"></span>Đã làm` : ""}${n.length ? `<span class="n"></span>Sắp làm` : ""}</p></div>` : ''}
    <h3>${quote ? 'Nội dung điều trị' : 'Từng bước'}</h3><ol class="tl">${p.steps.map(s => `<li class="${s.status}"><i>${s.status === 'done' ? ic('check', 15) : ''}</i><span><b>${esc(s.name)}</b><small>${s.status === 'done' ? `${dmy(s.done_at)}${s.staff_name ? ', ' + esc(s.staff_name) : ''}` : s.status === 'doing' ? 'Đang thực hiện' : quote ? '' : 'Chưa tới'}${s.tooth ? `${quote ? '' : ' · '}${/^\d/.test(s.tooth) && single ? 'Răng ' : ''}${esc(s.tooth)}` : ''}</small></span><em>${vnd(s.amount_vnd)}</em></li>`).join('')}</ol>
    <h3>Chi phí</h3><div class="card mo"><div><small>Tổng phác đồ</small><b>${vnd(p.value_vnd)}</b></div>${quote ? '' : `<div class="pb" role="img" aria-label="Đã trả ${Math.round(p.paid_vnd / p.value_vnd * 100)} phần trăm"><i style="width:${Math.min(100, p.paid_vnd / p.value_vnd * 100)}%"></i></div><div><small>Đã trả</small><b>${vnd(p.paid_vnd)}</b></div><div><small>Còn lại</small><b>${vnd(Math.max(0, p.remaining_vnd))}</b></div>`}</div>
    ${p.installments.length ? `<div class="card list pay">${p.installments.map(i => { const ok = left >= i.amount_vnd; left -= i.amount_vnd; const late = !ok && i.due_day <= dayKey(); return `<div><span><b>${esc(i.note || 'Đợt thanh toán')}</b><small>Hạn ${dmy(i.due_day)}</small></span><span class="r"><b>${vnd(i.amount_vnd)}</b><small class="${ok ? 'ok' : late ? 'bad' : ''}">${ok ? 'Đã trả' : late ? 'Đã tới hạn' : 'Sắp tới'}</small></span></div>` }).join('')}</div>` : ''}
    ${p.payments.length ? `<details class="card"><summary>Biên nhận (${p.payments.length})</summary><div class="list">${p.payments.map(x => `<div><span><b>${vnd(x.amount_vnd)}</b><small>${dmy(x.at)}, ${METHOD[x.method] || ''}</small></span><small>${esc(x.receipt_no)}</small></div>`).join('')}</div></details>` : ''}
    <div class="two"><a class="pill sm soft" href="${tel()}">Gọi hỏi bác sĩ</a>${quote ? `<button class="pill sm" data-do="next" data-id="${p.id}">Đặt lịch tư vấn</button>` : `<button class="pill sm soft" data-go="/cham-soc/${CARE[planKey(p)] ? planKey(p) : 'tong-quat'}">Cách chăm sóc</button>`}</div>`
}
const planKey = p => Bot.parse(p.title, dayKey()).service || Bot.parse(p.steps[0]?.service_name || '', dayKey()).service || 'tong-quat'

// ---------------------------------------------------------------- chăm sóc tại nhà: hướng dẫn chung, không thay lời bác sĩ
const CARE = {
  'rang-khon': { title: 'Sau nhổ răng', do: ['Cắn chặt gạc 30 đến 45 phút.', 'Chườm lạnh ngoài má trong ngày đầu, mỗi lần 10 đến 15 phút.', 'Ăn đồ mềm, nguội, nhai bên còn lại.', 'Từ ngày hôm sau, súc miệng nhẹ bằng nước muối ấm.'], no: ['Không khạc nhổ mạnh, không dùng ống hút trong 24 giờ.', 'Không hút thuốc, uống rượu bia ít nhất 3 ngày.', 'Không chạm lưỡi hoặc tay vào vết nhổ.'], call: 'Đau tăng dần sau 2 đến 3 ngày, sốt, hoặc máu vẫn chảy nhiều.' },
  'nieng-rang': { title: 'Khi đang niềng răng', do: ['Chải răng sau mỗi bữa ăn, dùng thêm bàn chải kẽ.', 'Ăn mềm 2 đến 3 ngày sau mỗi lần siết răng.', 'Dùng sáp nha khoa nếu mắc cài cọ vào má.', 'Tái khám đúng hẹn, thường 4 đến 6 tuần một lần.'], no: ['Không nhai đồ cứng, dai, dính như đá lạnh, kẹo dẻo.', 'Không tự bẻ hoặc cắt dây cung.'], call: 'Mắc cài bung, dây cung đâm vào má, hoặc đau kéo dài hơn một tuần.' },
  implant: { title: 'Sau đặt trụ Implant', do: ['Chườm lạnh ngoài má trong hai ngày đầu.', 'Ăn mềm, nhai bên còn lại theo lời dặn của bác sĩ.', 'Uống thuốc đúng đơn, đủ ngày.', 'Giữ sạch vùng đặt trụ bằng bàn chải mềm.'], no: ['Không hút thuốc trong thời gian lành thương.', 'Không tự súc miệng mạnh trong 24 giờ đầu.'], call: 'Sưng, đau tăng sau ngày thứ 3, chảy mủ hoặc trụ lung lay.' },
  'tay-trang': { title: 'Sau tẩy trắng răng', do: ['Trong 48 giờ đầu, chọn thức ăn sáng màu.', 'Dùng kem đánh răng dành cho răng nhạy cảm nếu ê.', 'Uống nước lọc sau khi ăn.'], no: ['Kiêng trà, cà phê, rượu vang, nước tương, nghệ trong 48 giờ.', 'Không hút thuốc lá.'], call: 'Ê buốt nhiều không giảm sau vài ngày, hoặc nướu bỏng rát.' },
  'rang-su': { title: 'Sau bọc sứ, dán sứ', do: ['Nhai nhẹ trong ngày đầu.', 'Dùng chỉ nha khoa quanh cổ răng mỗi tối.', 'Mang máng chống nghiến nếu bác sĩ chỉ định.', 'Kiểm tra lại 6 tháng một lần.'], no: ['Không cắn đá, xương, nắp chai.', 'Không dùng răng để xé bao bì.'], call: 'Răng sứ cộm khi cắn, lung lay hoặc ê buốt kéo dài.' },
  'noi-nha': { title: 'Sau trám răng, chữa tủy', do: ['Đợi hết tê rồi mới ăn để tránh cắn vào môi.', 'Nhai nhẹ bên vừa làm trong 24 giờ.', 'Quay lại đúng hẹn nếu việc chữa tủy chưa xong.'], no: ['Không ăn đồ quá cứng, quá nóng hoặc quá lạnh trong ngày đầu.'], call: 'Đau khi cắn không giảm sau vài ngày, miếng trám cộm hoặc bong.' },
  'tong-quat': { title: 'Giữ răng khỏe mỗi ngày', do: ['Chải răng 2 lần mỗi ngày, mỗi lần 2 phút.', 'Dùng kem đánh răng có fluor và chỉ nha khoa.', 'Thay bàn chải 3 tháng một lần.', 'Khám và lấy cao răng định kỳ 6 tháng.'], no: ['Hạn chế ăn vặt đồ ngọt giữa các bữa.', 'Không chải quá mạnh theo chiều ngang.'], call: 'Chảy máu nướu kéo dài, răng ê buốt hoặc có lỗ đen.' },
}
CARE.veneer = CARE['rang-su']; Object.defineProperty(CARE, 'veneer', { enumerable: false })
const guide = k => { const c = CARE[k]; if (!c) return go('/cham-soc'); return `${top_(c.title)}<div class="card txt"><b>Nên làm</b><ul class="ticks">${c.do.map(x => `<li>${ic('check', 18)}${x}</li>`).join('')}</ul></div><div class="card txt"><b>Nên tránh</b><ul class="ticks no">${c.no.map(x => `<li>${ic('close', 18)}${x}</li>`).join('')}</ul></div><div class="card red tall"><b>Gọi phòng khám nếu</b><p>${c.call}</p><a class="pill sm" href="${tel()}">Gọi ${esc(phoneText(cfg.phone))}</a></div><p class="mut c">Hướng dẫn chung. Bác sĩ của bạn dặn khác thì làm theo bác sĩ.</p>` }

// ---------------------------------------------------------------- giờ trống
const free = (key, day) => api(`/me/availability?branch_id=${cfg.branch_id}&service_id=${offer(key).id}&day=${day}`)
async function slots() {
  const mine = B
  try { const l = await free(B.key, B.day); if (B === mine) B.slots = l } catch (e) { if (B === mine) { B.slots = []; toast(e.message) } }
  if (B === mine && $('#slots')) $('#slots').innerHTML = slotList()
}
function slotList() {
  if (!B.slots) return '<div class="wait"><i></i><i></i><i></i></div>'
  const staff = [...new Map(B.slots.flatMap(s => s.staff).map(x => [x.id, x.full_name]))], ok = new Set(B.slots.filter(s => !B.staff || s.staff.some(x => x.id === B.staff)).map(s => s.start_at))
  const at = new Map([...ok].map(t => [hhmm(t), t])), grid = Array.from({ length: 20 }, (_, i) => { const m = 450 + i * 30; return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}` })
  if (!B.slots.length) return empty('cal', 'Ngày này đã kín', 'Chọn ngày khác hoặc gọi phòng khám.')
  const part = (title, l) => `<h3>${title}</h3><div class="slots">${l.map(t => `<button data-do="slot" data-t="${at.get(t) || ''}" ${at.has(t) ? '' : 'disabled'} aria-pressed="${!!B.start && at.get(t) === B.start}">${t}</button>`).join('')}</div>`
  return `<h3>Bác sĩ</h3><div class="cats in"><button data-do="staff" data-id="" aria-pressed="${!B.staff}">Ai trống cũng được</button>${staff.map(([id, n]) => `<button data-do="staff" data-id="${id}" aria-pressed="${B.staff === id}">${esc(n)}</button>`).join('')}</div>${part('Buổi sáng', grid.filter(t => t < '12:00'))}${part('Buổi chiều', grid.filter(t => t >= '12:00'))}`
}
const refreshBook = () => { const y = $('#view').scrollTop; draw(true); $('#view').scrollTop = y }
const uid = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), b => b.toString(16).padStart(2, '0')).join('')
const makeBooking = (key, start, staff, note) => api('/me/bookings', { method: 'POST', body: { branch_id: cfg.branch_id, service_id: offer(key).id, start_at: start, employee_id: staff || null, note: note || null, idempotency_key: uid() } })
const infoCard = (icon, title, text) => `<div class="ic1"><i>${ic(icon, 20)}</i><span><b>${title}</b><small>${text}</small></span></div>`
const success = b => sheet(`<div class="okk"><i>${ic('check', 34)}</i><h2>Đã đặt lịch</h2></div>${bookCard(b, 1)}<p class="mut c">${esc(cfg.address)}. Nhớ tới sớm 10 phút nhé.</p><button class="pill" data-do="done" data-to="/lich">Xem lịch hẹn</button>`)

// ---------------------------------------------------------------- chải răng
const brushLog = () => { try { return JSON.parse(store.get('apec.brush') || '{}') } catch { return {} } }
let brush = null
const ZONES = ['Hàm trên bên phải', 'Hàm trên bên trái', 'Hàm dưới bên trái', 'Hàm dưới bên phải']
function brushStop() { if (brush) { clearInterval(brush.t); brush.lock?.release?.().catch(() => {}); brush = null } }
function brushGo(btn) {
  if (brush) { brushStop(); return draw() }
  const end = Date.now() + 120000; let zone = -1; btn.textContent = 'Dừng lại'; brush = {}
  navigator.wakeLock?.request('screen').then(l => { if (brush) brush.lock = l; else l.release() }).catch(() => {})
  const tick = () => {
    const left = Math.max(0, Math.ceil((end - Date.now()) / 1000)), z = Math.min(3, Math.floor((120 - left) / 30)); if (!$('#tim')) return brushStop()
    $('#tim').innerHTML = ring(1 - left / 120, 230, `<b>${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}</b><small>Vùng ${z + 1}/4</small>`); if (z !== zone) { zone = z; $('#zone').textContent = ZONES[z]; navigator.vibrate?.(z ? 200 : 60) }
    if (!left) { brushStop(); const b = brushLog(), k = dayKey(); b[k] = (b[k] || 0) + 1; store.set('apec.brush', JSON.stringify(Object.fromEntries(Object.entries(b).sort().slice(-30)))); navigator.vibrate?.([200, 100, 200]); draw(); toast('Tuyệt vời, bạn đã chải đủ 2 phút!') }
  }
  brush.t = setInterval(tick, 250); tick()
}

// ---------------------------------------------------------------- thao tác
const sheet = html => { const d = $('#sheet'); d.innerHTML = `<div>${html}</div>`; if (!d.open) d.showModal() }
const shut = () => { if ($('#sheet').open) $('#sheet').close() }
async function busy(el, fn) { if (el?.disabled) return; if (el) { el.disabled = true; el.classList.add('load') } try { await fn() } catch (e) { toast(e.message) } finally { if (el?.isConnected) { el.disabled = false; el.classList.remove('load') } } }
const confirmSheet = (title, text, yes, act, data = '') => sheet(`<h2>${title}</h2><p>${text}</p><div class="two"><button class="pill sm soft" data-do="shut">Để sau</button><button class="pill sm red" data-do="${act}" ${data}>${yes}</button></div>`)
const DO = {
  back: () => { if (history.state?.n > 0) history.back(); else go(me ? '/nha' : '/chao') }, shut, done: el => { shut(); go(el.dataset.to) },
  group: el => { group = Number(el.dataset.i); find = ''; if ($('#find')) $('#find').value = ''; document.querySelectorAll('[data-do=group]').forEach((b, i) => b.setAttribute('aria-pressed', i === group)); $('#list').innerHTML = services() },
  week: el => { B.week += Number(el.dataset.n); B.day = shift(dayKey(), B.week * 7); B.start = null; B.slots = undefined; refreshBook() },
  day: el => { B.day = el.dataset.d; B.start = null; B.slots = undefined; refreshBook() }, staff: el => { B.staff = el.dataset.id; B.start = null; refreshBook() }, slot: el => { B.start = el.dataset.t; refreshBook() },
  book: el => busy(el, async () => {
    const b = B
    try {
      if (b.move) { await api(`/me/bookings/${b.move.id}/reschedule`, { method: 'POST', body: { start_at: b.start, employee_id: b.staff || null } }); await load(true); B = null; toast('Đã đổi giờ hẹn'); history.back(); setTimeout(draw, 60) } else { const out = await makeBooking(b.key, b.start, b.staff); await load(true); B = null; success(out) }
    } catch (e) { if (B) { B.start = null; B.slots = undefined; refreshBook() } throw e }
  }),
  move: el => { const b = bookings.find(x => x.id === el.dataset.id), key = keyOf(b.service_id); if (!key) return location.assign(tel()); const g = gapDays(dayKey(b.start_at)); B = { key, move: b, week: Math.min(3, Math.floor(g / 7)), day: dayKey(b.start_at), staff: '' }; go('/dat/' + key) },
  cancel: el => { const b = bookings.find(x => x.id === el.dataset.id); confirmSheet('Hủy lịch này?', `${esc(b.service_name)}, ${when(b.start_at)}. Giờ này sẽ được nhường cho người khác.`, 'Hủy lịch', 'cancel2', `data-id="${b.id}"`) },
  cancel2: el => busy(el, async () => { await api(`/me/bookings/${el.dataset.id}/cancel`, { method: 'POST', body: { reason: 'Khách hủy trên app' } }); await load(true); shut(); toast('Đã hủy lịch'); if (location.hash === '#/bot') { say(L().cancelled, chips('book')); showTalk() } else draw() }),
  next: el => { const key = planKey(care.plans.find(p => p.id === el.dataset.id)); B = { key, day: dayKey(), week: 0, staff: '' }; go('/dat/' + key) },
  follow: el => { const p = active(), key = p ? planKey(p) : 'tong-quat', g = Math.max(0, gapDays(el.dataset.d)), week = Math.min(3, Math.floor(g / 7)); B = { key, week, day: g < 28 ? el.dataset.d : shift(dayKey(), 27), staff: '' }; go('/dat/' + key) },
  health: el => busy(el, async () => { me = await api('/me', { method: 'PATCH', body: { health_consent: !!el.dataset.v } }); await load(true); draw(); toast(el.dataset.v ? 'Đã bật thông tin điều trị' : 'Đã tắt thông tin điều trị') }),
  rename: () => sheet(`<h2>Sửa tên</h2><form data-form="rename"><label for="nn">Họ và tên</label><input id="nn" name="name" required maxlength="100" value="${esc(me.full_name)}"><div class="two"><button type="button" class="pill sm soft" data-do="shut">Để sau</button><button class="pill sm">Lưu</button></div></form>`),
  out: () => { leave(); shut(); go('/chao') }, outall: () => confirmSheet('Đăng xuất mọi thiết bị?', 'Các điện thoại khác đang mở tài khoản này sẽ phải đăng nhập lại.', 'Đăng xuất', 'outall2'), outall2: el => busy(el, async () => { await api('/me/logout-all', { method: 'POST' }); DO.out() }),
  close: () => confirmSheet('Đóng tài khoản app?', 'App sẽ thôi dùng dữ liệu của bạn. Hồ sơ khám tại phòng khám vẫn được giữ theo quy định.', 'Đóng tài khoản', 'close2'), close2: el => busy(el, async () => { await api('/me/close', { method: 'POST' }); DO.out(); toast('Đã đóng tài khoản') }),
  resend: el => busy(el, async () => { await sendCode(sign.phone); draw(); toast('Đã tạo mã mới') }), brush: el => brushGo(el), restart: () => { Voice.stop(); talk = []; ask = {}; draw() }, voice: () => Voice.ask(), voiceoff: () => Voice.stop(), voiceok: () => { store.set('apec.voice', '1'); shut(); Voice.start() }, secure: () => goSecure(), langs: () => { Voice.stop(); langSheet() }, lang: el => { shut(); setLang(el.dataset.k) }, reload: () => boot(),
  chip: el => { if (ask.busy) return; const c = lastChips()[Number(el.dataset.n)]; if (!c) return; if (Voice.on) { const r = Voice.rec; Voice.rec = null; r?.abort(); speechSynthesis.cancel(); clearTimeout(Voice.timer); Voice.from = talk.length; Voice.set('wait', c.text) } ACT[c.act](c) },
}
async function sendCode(phone) { const r = await api(`/spa/${cfg.organization_id}/otp`, { method: 'POST', body: { phone } }); sign = { phone: r.phone, dev: r.dev_code } }
async function enter(token) { store.set(KEY, token); sign = {}; bookings = null; await load(true); go('/nha') }
const FORM = {
  phone: async f => { await sendCode(f.phone.value.trim()); go('/ma') },
  code: async f => { const r = await api(`/spa/${cfg.organization_id}/otp/verify`, { method: 'POST', body: { phone: sign.phone, code: f.code.value.trim() } }); if (r.token) return enter(r.token); sign = { ...sign, token: r.signup_token, name: r.full_name }; go('/ten') },
  name: async f => { const r = await api('/signup', { method: 'POST', token: sign.token, body: { full_name: f.name.value.trim(), consent: f.consent.checked, health_consent: f.health.checked } }); await enter(r.token) },
  rename: async f => { me = await api('/me', { method: 'PATCH', body: { full_name: f.name.value.trim() } }); shut(); draw() },
  say: async f => { const q = f.q.value.trim(); if (!q || ask.busy) return; f.q.value = ''; await answer(q) },
}
document.addEventListener('click', e => {
  const el = e.target.closest('[data-go],[data-do]'); if (e.target === $('#sheet')) return shut()
  if (!el || el.disabled) return
  if (el.dataset.go) { shut(); go(el.dataset.go) } else DO[el.dataset.do]?.(el)
})
document.addEventListener('submit', async e => {
  e.preventDefault(); const f = e.target, btn = f.querySelector('button:not([type=button])'), err = $('.err', f); if (btn.disabled) return
  if (err) err.hidden = true
  btn.disabled = true
  try { await FORM[f.dataset.form](f.elements) } catch (x) { if (err) { err.textContent = x.message; err.hidden = false } else toast(x.message) } finally { btn.disabled = false }
})
document.addEventListener('input', e => { if (e.target.id === 'find') { find = e.target.value; $('#list').innerHTML = services() } })

// ---------------------------------------------------------------- chuyển màn hình
const OPEN = ['chao', 'vao', 'ma', 'ten', 'cai-dat']
let depth = 0
async function draw(same) {
  const [name = '', arg] = location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent), v = $('#view')
  if (!PAGES[name]) return location.replace('#/' + (store.get(KEY) ? 'nha' : 'chao'))
  if (!cfg) return
  if (!OPEN.includes(name)) {
    if (!store.get(KEY)) return location.replace('#/chao')
    if (!bookings) { v.innerHTML = '<div class="wait pg"><i></i><i></i><i></i></div>'; try { await load() } catch (e) { if (store.get(KEY)) v.innerHTML = empty('alert', 'Chưa tải được', esc(e.message), '<button class="pill sm" data-do="reload">Thử lại</button>'); return } return draw() }
  } else if (['chao', 'vao'].includes(name) && store.get(KEY)) return location.replace('#/nha')
  if (name !== 'chai-rang') brushStop()
  if (name !== 'bot') Voice.stop()
  if (name === 'dat' && !same && B?.key !== arg) B = null
  const html = PAGES[name](arg); if (typeof html !== 'string') return
  v.innerHTML = html; v.className = 'p-' + name; if (!same) { v.scrollTop = 0; v.classList.add('in') }
  const tabs = TABS.some(t => t[0] === name) && !arg; $('#nav').hidden = !tabs
  if (tabs) $('#nav').innerHTML = `<div>${TABS.map(([k, i, t]) => `<button data-go="/${k}" aria-label="${t}" ${k === name ? 'aria-current="page"' : ''}>${ic(i)}</button>`).join('')}</div><button class="ai" data-go="/bot" aria-label="Trợ lý APEC">${ic('spark')}</button>`
  if (name === 'bot' && talk.length > 1) v.scrollTop = 1e6
}
addEventListener('hashchange', () => { if (!history.state) history.replaceState({ n: ++depth }, ''); else depth = history.state.n; shut(); draw() })
$('#view').addEventListener('animationend', e => { if (e.target.id === 'view') e.target.classList.remove('in') })
async function boot() {
  $('#view').innerHTML = '<div class="wait pg"><i></i><i></i><i></i></div>'
  try { cfg = await api('/config'); takeMove() } catch (e) { $('#view').innerHTML = empty('alert', 'Chưa kết nối được', esc(e.message), '<button class="pill sm" data-do="reload">Thử lại</button>'); return }
  if (!history.state) history.replaceState({ n: 0 }, ''); else depth = history.state.n
  $('#side').innerHTML = `<img src="/logo.png" alt="" width="52" height="48"><h2>APEC Dental<br>trên điện thoại của bạn</h2><p>Quét mã bằng camera điện thoại. Điện thoại cần dùng cùng Wi-Fi với phòng khám.</p><img class="qr" src="/qr.svg" alt="Mã QR mở app" width="190" height="190"><p><b>${esc(location.host)}</b></p>`
  draw()
}
document.addEventListener('visibilitychange', () => { if (!document.hidden && bookings && Date.now() - (load.at || 0) > 60000) { load.at = Date.now(); load(true).then(() => { if (TABS.some(t => location.hash === '#/' + t[0])) draw(true) }).catch(() => {}) } })
