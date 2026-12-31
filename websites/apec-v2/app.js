{
// Website APEC: nền trắng, xanh dương và xanh navy, tiêu đề chữ có chân. Đường dẫn, form và chat dùng chung cách làm với
// websites/danama-v2/app.js. Nội dung dịch vụ, bài viết ở websites/shared; phần phòng khám tự điền ở noi-dung.js.
const $ = id => document.getElementById(id)
const P = { 'rang-su': "photos/rang-su.jpg", veneer: "photos/veneer.jpg", 'nieng-rang': "photos/nieng-rang.jpg", implant: "photos/implant.jpg", 'tay-trang': "photos/tay-trang.jpg", 'tong-quat': "photos/tong-quat.jpg",
  sanh: "photos/sanh.jpg", phong: "photos/phong-dieu-tri.jpg", cho: "photos/phong-cho.jpg", 'bac-si': "photos/bac-si.jpg", 'tu-van': "photos/tu-van.jpg", tru: "photos/tru-implant.jpg", su: "photos/su-doi.jpg",
  ct: "photos/may-ct.jpg", itero: "photos/may-itero.jpg", piezo: "photos/may-piezotome.jpg", xq: "photos/may-x-quang.jpg", ghe: "photos/may-ghe.jpg" }
Object.assign(P, { 'thoi-quen': "photos/bai-thoi-quen.jpg", 'mac-cai': "photos/bai-mac-cai.jpg", 'so-mau': "photos/bai-so-mau.jpg", 'lay-cao': "photos/bai-lay-cao-rang.jpg", 'trang-hon': "photos/bai-trang-hon.jpg" })
// Ảnh của từng bài viết: [ảnh ở danh sách và đầu bài, ảnh trong bài]. Bài không có ở đây thì dùng "pic" trong shared/posts.js.
const SHOTS = { 'so-sanh-dan-su-veneer-va-boc-rang-su': ['veneer', 'so-mau'], 'trong-rang-implant-quy-trinh-va-luu-y': ['implant', 'tru'], 'nieng-rang-invisalign-va-mac-cai-nen-chon-loai-nao': ['nieng-rang', 'itero'],
  'rang-su-tham-my-nhung-dieu-can-biet': ['rang-su', 'tu-van'], '5-thoi-quen-cham-soc-rang-mieng-moi-ngay': ['thoi-quen', 'tong-quat'], 'cach-giu-mau-rang-sau-khi-tay-trang': ['tay-trang', 'trang-hon'],
  'huong-dan-ve-sinh-rang-khi-dang-nieng': ['mac-cai', 'mo-hinh'], 'cham-soc-rang-su-ben-dep-hon-15-nam': ['su', 'so-mau'], 'viem-nuou-va-cach-phong-ngua-som': ['tong-quat', 'lay-cao'],
  'rang-khon-moc-lech-khi-nao-can-nho': ['ct', 'piezo'], 'sau-rang-va-viem-tuy-dau-hieu-canh-bao': ['xq', 'ghe'], 'viem-nha-chu-nguyen-nhan-gay-lung-lay-rang': ['lay-cao', 'mo-hinh'] }
P['mo-hinh'] = "photos/dau-9.jpg"
const shotFor = (a, n = 0) => SHOTS[a.id]?.[n] || (n ? '' : a.pic)
Object.assign(P, { 'noi-nha': P.ghe, 'rang-khon': P.xq, 'thao-lap': P.cho, 'dinh-da': P.veneer })
const MACHINES = [P.ct, P.itero, P.piezo, P.xq, P.ghe]
const ICON = {
  ct: 'M12 2.500l8.500 4.750v9.500L12 21.500l-8.500-4.750v-9.500zM3.500 7.250L12 12l8.500-4.750M12 12v9.500', scan: 'M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M4 12h16', wave: 'M2 12h3l2-7 4 14 4-11 2 4h5',
  film: 'M4 3h16v18H4zM9.500 8c-1.500 0-2 1.500-1.500 3.200.4 1.200.7 1.800 1 3.500.2 1.200.6 2.300 1.200 2.300.9 0 .7-3 1.800-3s.9 3 1.800 3c.6 0 1-1.100 1.200-2.300.3-1.700.6-2.300 1-3.500.5-1.700 0-3.200-1.500-3.200-1 0-1.500.6-2.500.6S10.500 8 9.500 8z', chair: 'M6 4l2 9h7l4 3M8 13l-1 4h9M11.500 17v4M8 21h7',
  up: 'M7 17L17 7M9 7h8v8',
  drop: 'M12 3s6.500 7 6.500 11.500a6.500 6.500 0 0 1-13 0C5.500 10 12 3 12 3zM9 15a3 3 0 0 0 3 3', pack: 'M6 3h12v18H6zM6 7h12M9 17l1.500-2 1.500 2 1.500-2 1.500 2', heat: 'M4 4h16v16H4zM12 16.500a4.500 4.500 0 1 0 0-9 4.500 4.500 0 0 0 0 9zM12 10.500v3',
  phone: 'M22 16.9v3a2 2 0 0 1-2.2 2A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z',
  pin: 'M12 22s7-6.5 7-12a7 7 0 0 0-14 0c0 5.5 7 12 7 12zM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z', clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2', cal: 'M4 5h16v16H4zM4 10h16M8 3v4M16 3v4M9 15l2 2 4-4',
  users: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-6 7-6s7 2 7 6M16 3.5a4 4 0 0 1 0 7.5M18.5 15.5c2 .8 3.5 2.5 3.5 5.5', go: 'M5 12h14M13 6l6 6-6 6', check: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12l3 3 5-6',
  shield: 'M12 22s8-3.5 8-10V5l-8-3-8 3v7c0 6.5 8 10 8 10zM8.5 12l2.5 2.5 4.5-5', heart: 'M12 20.5S3 15 3 8.8A4.8 4.8 0 0 1 12 6.5a4.8 4.8 0 0 1 9 2.3C21 15 12 20.5 12 20.5z',
  tooth: 'M7 3C4 3 3 6 4 9.5c.7 2.5 1.5 3.5 2 7C6.3 19 7 21 8.3 21c1.9 0 1.3-6 3.7-6s1.8 6 3.7 6c1.3 0 2-2 2.3-4.5.5-3.5 1.3-4.5 2-7C21 6 20 3 17 3c-2 0-3 1.2-5 1.2S9 3 7 3z', screen: 'M3 4h18v12H3zM8 21h8M12 16v5M7 11l3-3 2 2 4-4',
  photo: 'M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 5M15.5 9.500v.1',
  globe: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c5 5.500 5 12.500 0 18-5-5.500-5-12.500 0-18z', out: 'M10 5H5v14h14v-5M14 4h6v6M20 4l-9 9', send: 'M21 3L3 10l7 3 3 7zM21 3L10 13',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-5-5', play: 'M8 5l11 7-11 7z', pause: 'M8 5v14M16 5v14', chat: 'M4 4h16v12H10l-6 5z', whatsapp: 'M3.500 20.500l1.300-4.400A8.700 8.700 0 1 1 8 19.300zM9 7.800c-1.500 1-.8 3.200 1.200 5.200s4.200 2.700 5.200 1.200l-2-1.500-1 .8c-1-.4-1.900-1.300-2.300-2.300l.8-1z', wechat: 'M15.800 8.200C15 5.800 12.300 4 9 4 5 4 2 6.600 2 9.900c0 1.900 1 3.500 2.600 4.600L4 17l2.700-1.400M22 15c0-2.900-2.800-5.200-6.200-5.200S9.600 12.100 9.600 15s2.800 5.200 6.200 5.200c.7 0 1.400-.1 2-.3l2.300 1.200-.6-2C21.100 18.200 22 16.700 22 15zM6.600 8.300v.1M11.200 8.300v.1M13.700 13.800v.1M17.900 13.800v.1', messenger: 'M12 3c5.200 0 9 3.700 9 8.500S17.200 20 12 20c-1 0-2-.1-2.900-.4L6 21.500v-3.200a8.300 8.300 0 0 1-3-6.800C3 6.700 6.800 3 12 3zM7.500 13.500l3-3.500 3 2.500 3-3', prev: 'M14 6l-6 6 6 6', next: 'M10 6l6 6-6 6', plus: 'M12 5v14M5 12h14', mail: 'M3 5h18v14H3zM3 7l9 6 9-6', both: 'M9 6l-6 6 6 6M15 6l6 6-6 6',
  facebook: 'M14 22v-8h3l.5-4H14V7.5c0-1.2.4-2 2-2h1.8V2.2C17.4 2.1 16.4 2 15.2 2 12.6 2 11 3.6 11 6.9V10H8v4h3v8', tiktok: 'M14 3v11.5a4 4 0 1 1-4-4M14 3c.3 3 2.200 5 5 5.200', youtube: 'M3 6h18v12H3zM10 9.500l5 2.500-5 2.500z' }
const ic = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`)
const pic = (id, alt = '', at = '') => P[id] ? `<img class="pic" src="${P[id]}" alt="${alt}"${at ? ` style="object-position:${at}"` : ''} loading="lazy">` : art(id, alt).replace('class="art"', 'class="pic"')
// LIVE: máy chủ (spa/website.py) đứng sau. Mở như tệp xem trước thì form chỉ mô phỏng và địa chỉ dùng #.
const LIVE = document.documentElement.hasAttribute('data-live'), API = '/api/v1/site'
// NGÔN NGỮ: trang luôn vẽ bằng tiếng Việt, rồi từng câu được đổi theo tệp <mã>.js (en, ko, zh, ja, ru) trước khi hiện ra.
// Câu chưa có trong tệp thì giữ tiếng Việt. Form gửi về CRM vẫn bằng tiếng Việt cho nhân viên đọc. Địa chỉ: /en/..., /ko/...
const LANGS = [['vi', 'Tiếng Việt', 'vi-VN'], ['en', 'English', 'en-GB'], ['ko', '한국어', 'ko-KR'], ['zh', '中文', 'zh-CN'], ['ja', '日本語', 'ja-JP'], ['ru', 'Русский', 'ru-RU']]
const TR = LIVE && typeof WORDS === 'object' ? WORDS : null, LANG = TR ? document.documentElement.lang.slice(0, 2) : 'vi', LOCALE = LANGS.find(l => l[0] === LANG)[2]
const RULES = TR ? TR.patterns.map(([a, b]) => [new RegExp(a), b]) : [], ATTR = ['aria-label', 'placeholder', 'alt']
const w = s => { if (!TR || !s) return s; const k = s.trim(); if (!k) return s
  const p = Object.hasOwn(TR.words, k) ? null : RULES.find(([r]) => r.test(k))
  return s.replace(k, () => p ? k.replace(p[0], (...m) => p[1].replace(/\$(\d)/g, (_, n) => w(m[n]))) : TR.words[k] ?? k) }
const put = n => { if (n.nodeType === 3) { const t = w(n.data); if (t !== n.data) n.data = t } else if (n.nodeType === 1) for (const a of ATTR) { const v = n.getAttribute(a), t = w(v); if (t !== v) n.setAttribute(a, t) } }
const translate = root => { put(root); const all = document.createTreeWalker(root, 5); while (all.nextNode()) put(all.currentNode) }
const NAME = 'Nha Khoa Quốc Tế APEC', BRAND = w(NAME)
const STILL = matchMedia('(prefers-reduced-motion:reduce)').matches
// Thông tin chung lấy từ website APEC cũ; điền ở Cấu hình của CRM thì trang dùng theo CRM.
const C = { phone: '076 546 8899', address: '14 Nguyễn Hữu Thọ, phường Hòa Cường, Đà Nẵng', hours: '7:30 đến 19:30, tất cả các ngày', email: 'nhakhoaquocteapec@gmail.com', company: 'Công ty TNHH Thành Long Holdings', tax_code: '', bookable: [], days_ahead: 14, chat: null, policy: null }
const NET = [['facebook', 'Facebook', 'https://www.facebook.com/nhakhoaapec/'], ['tiktok', 'TikTok', 'https://www.tiktok.com/@nhakhoaapec'], ['youtube', 'YouTube', 'https://www.youtube.com/@apecdentaldanang']]
const ZALO = 'https://zalo.me/0765468899'
// Máy tính (có chuột): Messenger mở thẳng khung chat trên facebook.com, vì m.me đưa sang messenger.com bắt đăng nhập lại rồi đẩy ra;
// email mở Gmail, vì nhiều máy không cài phần mềm thư. Điện thoại: mở ứng dụng Messenger và ứng dụng thư.
// Số 1243765078816241 là mã trang Facebook nhakhoaapec, đổi trang thì đổi cả số này.
const PC = matchMedia('(hover:hover) and (pointer:fine)').matches
const MESSENGER = PC ? 'https://www.facebook.com/messages/t/1243765078816241' : 'https://m.me/nhakhoaapec'
const mailUrl = () => PC ? 'https://mail.google.com/mail/?view=cm&fs=1&to=' + encodeURIComponent(C.email) : 'mailto:' + C.email
const mailLink = () => `<a href="${esc(mailUrl())}"${PC ? ' target="_blank" rel="noopener"' : ''}>${esc(C.email)}</a>`
const X = typeof CONTENT === 'object' ? CONTENT : {}, list = k => Array.isArray(X[k]) ? X[k].filter(Boolean) : []
// Kênh nhắn tin: [lớp màu, tên, tài khoản, số hoặc ID, chữ được sao chép, đường dẫn, cách kết bạn].
// Bấm là mở thẳng kênh. Link và mã QR lấy ở channels trong noi-dung.js. Hai chỗ ứng dụng không cho mở bằng link: KakaoTalk trên máy tính
// (hiện mã để quét) và WeChat (máy tính: quét mã; điện thoại: lưu ảnh mã, nút mở phần quét của WeChat). Thiếu cả link và mã mới phải sao chép số.
const LINK = X.channels || {}, QR = LINK.qr || {}, qrOf = c => (PC || c === 'wechat') && QR[c]
const WAYS = [['messenger', 'Messenger', 'Nha Khoa Apec', '', '', MESSENGER], ['zalo', 'Zalo', '', '076 546 8899', '0765468899', ZALO],
  ['wa', 'WhatsApp', 'Apec Dental Clinic', '+84 76 546 8899', '+84765468899', 'https://wa.me/84765468899'], ['line', 'LINE', '', 'ID: apecdental', 'apecdental', LINK.line || 'https://line.me/R/ti/p/~apecdental'],
  ['wechat', 'WeChat', 'Apec Dental', '+84 76 546 8899', '+84765468899', '', QR.wechat ? 'Nhấn giữ mã QR để lưu ảnh. Mở WeChat, chọn Quét, rồi chọn ảnh vừa lưu.' : 'Mở WeChat, chọn Thêm liên hệ rồi dán số này để tìm.'],
  ['kakao', 'KakaoTalk', 'Apec Dental', '+84 76 546 8899', '765468899', PC ? '' : LINK.kakao, 'Mở KakaoTalk, chọn Thêm bằng số điện thoại, mã nước +84 rồi dán số này.']]
const sign = c => ({ zalo: '<b>Zalo</b>', line: '<b>LINE</b>', kakao: '<b>Talk</b>' })[c] || ic({ wa: 'whatsapp' }[c] || c)
const act = (c, copy, url) => url ? `<div class="act"><a class="btn" href="${esc(url)}" target="_blank" rel="noopener">Nhắn tin</a></div>`
  : !qrOf(c) ? `<div class="act"><button type="button" class="btn" data-copy="${copy}">Sao chép</button></div>` : PC ? '' : '<div class="act"><a class="btn" href="weixin://dl/scan">Mở WeChat</a></div>'
const ways = () => `<div class="ways">${WAYS.map(([c, name, who, id, copy, url, how]) => `<div class="way"><i class="${c}">${sign(c)}</i><div><h3>${name}</h3><p>${who}${who && id ? '<br>' : ''}${id ? `<b>${id}</b>` : ''}</p>${PC && qrOf(c) ? '<p class="how">Quét mã QR bằng điện thoại để nhắn tin.</p>' : how && !url ? `<p class="how">${how}</p>` : ''}</div>
  ${qrOf(c) ? `<img class="qr" src="${esc(qrOf(c))}" alt="Mã QR" width="480" height="480" loading="lazy">` : ''}${act(c, copy, url)}</div>`).join('')}</div>`
const tel = () => C.phone.replace(/[^\d+]/g, '')
const mapUrl = () => 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(`${NAME} ${C.address}`)
// Địa chỉ một trang ở mỗi ngôn ngữ: /dich-vu/implant, /en/services/dental-implants, /ko/services/dental-implants (en-links.js).
const pathOf = (h, lang) => { const p = h === 'trang-chu' ? '' : h.replace(/^dv-/, 'dich-vu/').replace(/^bv-/, 'kien-thuc/'); return lang === 'vi' ? '/' + p : `/${lang}` + (p && '/' + (LINKS[p] || p)) }
const path = h => pathOf(h, LANG)
const here = () => { if (!LIVE) return location.hash.slice(1) || 'trang-chu'
  let p = location.pathname.replace(/^\/|\/$/g, ''); if (TR) { p = p.slice(3); p = Object.keys(LINKS).find(k => LINKS[k] === p) || p }
  return p.replace(/^dich-vu\//, 'dv-').replace(/^kien-thuc\//, 'bv-') || 'trang-chu' }

const book = (t = 'Đặt lịch hẹn', c = '', id = '') => `<button type="button" class="btn ${c}" data-dialog="${id}">${t}${ic('go')}</button>`
const more = (h, t = 'Xem tất cả') => `<a class="link" href="#${h}">${t}${ic('go')}</a>`
const head = (t, p = '', right = '') => `<div class="row"><div><h2>${t}</h2>${p ? `<p>${p}</p>` : ''}</div>${right}</div>`
const GO = `<span class="go">${ic('go')}</span>`
const card = (s, line) => `<a class="cd" href="#dv-${s.id}">${pic(s.id, s.name)}<div><h3>${s.name}</h3><p>${line || s.text}</p></div>${GO}</a>`
const post = a => `<a class="cd" href="#bv-${a.id}">${pic(shotFor(a), '')}<div><small>${a.group}</small><h3>${a.title}</h3><p>${a.min} phút đọc</p></div>${GO}</a>`
const checks = a => `<ul class="fit">${a.map(x => `<li>${ic('check')}<span>${x}</span></li>`).join('')}</ul>`
const order = a => `<ol class="ord">${a.map(([t, d]) => `<li><h3>${t}</h3><p>${d}</p></li>`).join('')}</ol>`
const crumb = (...a) => `<nav class="crumb" aria-label="Đường dẫn"><a href="#trang-chu">Trang chủ</a>${a.map(([t, h]) => `<span aria-hidden="true">/</span>${h ? `<a href="#${h}">${t}</a>` : `<b>${t}</b>`}`).join('')}</nav>`
const sub = (c, h, p = '', photo = 'phong') => `<section class="sub"><img src="${P[photo]}" alt=""><div class="w">${crumb([c])}<h1>${h}</h1>${p ? `<p class="lead">${p}</p>` : ''}</div></section>`

const F = { name: '', phone: '', service: '', day: '', time: '', note: '', ok: '' }
const PHONE = /^((0|\+84)\d{9}|\+(?!84)[1-9]\d{7,14})$/, digits = v => v.replace(/[\s.()-]/g, '').replace(/^00/, '+')
const newKey = () => self.crypto?.randomUUID ? crypto.randomUUID() : Date.now() + Math.random().toString(16).slice(2)
let opened = Date.now(), key = newKey()
const days = () => [...Array(C.days_ahead)].map((_, i) => { const d = new Date(); d.setDate(d.getDate() + i + 1); return [`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`, `${['Chủ nhật', 'Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7'][d.getDay()]}, ${d.getDate()}/${d.getMonth() + 1}`, TR && d.toLocaleDateString(LOCALE, { weekday: 'long', day: 'numeric', month: 'long' })] })
const WISH = ['Buổi sáng', 'Buổi chiều'].map(t => `<option value="${t}">${t}</option>`).join('')
const opt = (v, t, k) => `<option value="${v}"${F[k] === v ? ' selected' : ''}>${t}</option>`
const form = (title, text, p = 'f') => `<div class="form" data-form><h2>${title}</h2><p>${text}</p><form novalidate>
  <div class="fld"><label for="${p}-name">Họ và tên <i class="rq" aria-hidden="true">*</i></label><input id="${p}-name" data-k="name" aria-required="true" autocomplete="name" maxlength="120" value="${esc(F.name)}"><p class="err" data-e="name" role="alert"></p></div>
  <div class="fld"><label for="${p}-phone">Số điện thoại <i class="rq" aria-hidden="true">*</i></label><input id="${p}-phone" data-k="phone" aria-required="true" type="tel" inputmode="tel" autocomplete="tel" maxlength="20" value="${esc(F.phone)}"><p class="err" data-e="phone" role="alert"></p></div>
  <div class="fld full"><label for="${p}-service">Dịch vụ</label><select id="${p}-service" data-k="service"><option value="">Khám và tư vấn, chưa rõ dịch vụ</option>${SERVICES.map(s => opt(s.id, s.name, 'service')).join('')}${opt('khac', 'Tư vấn dịch vụ khác', 'service')}</select></div>
  <div class="fld"><label for="${p}-day">Ngày đến khám</label><select id="${p}-day" data-k="day"><option value="">Chọn ngày</option>${days().map(([v, t, own]) => opt(v, own || t, 'day')).join('')}</select></div>
  <div class="fld"><label for="${p}-time">Giờ đến khám</label><select id="${p}-time" data-k="time"><option value="">Chọn buổi mong muốn</option>${WISH}</select><p class="err" data-e="time" role="alert"></p></div>
  <div class="fld full"><label for="${p}-note">Ghi chú (không bắt buộc)</label><textarea id="${p}-note" data-k="note" rows="2" maxlength="500">${esc(F.note)}</textarea></div>
  <div class="hp" aria-hidden="true"><label for="${p}-web">Website</label><input id="${p}-web" name="website" tabindex="-1" autocomplete="off"></div>
  <div class="full"><label class="check"><input type="checkbox" id="${p}-ok" data-k="ok"${F.ok ? ' checked' : ''}><span>Tôi đồng ý để APEC lưu thông tin này để liên hệ, theo <a href="#chinh-sach">chính sách dữ liệu</a>. <i class="rq" aria-hidden="true">*</i></span></label><p class="err" data-e="ok" role="alert"></p></div>
  <div class="full send"><button class="btn" type="submit">Gửi yêu cầu đặt lịch${ic('go')}</button><p class="fine">APEC sẽ gọi lại để xác nhận giờ hẹn.</p></div></form></div>`
const booking = () => `<section class="sec" id="dat-lich"><div class="w"><div class="bk"><img src="${P['tu-van']}" alt="Bác sĩ APEC tư vấn cho khách" loading="lazy">${form('Đặt lịch hẹn', 'Để lại thông tin, đội ngũ APEC sẽ liên hệ lại với bạn.')}</div></div></section>`

// ------------------------------------------------------------ trang chủ
const SLIDES = list('hero').filter(h => h.photo)
let at = 0, rest = STILL, since = Date.now()
// Khung kính ở giữa: lớp dưới là ảnh nền mờ, lớp trên là ảnh nét chỉ hiện trong khung. Có lens thì khung dùng ảnh cắt riêng (tỉ lệ 1:1,17) cho rõ;
// không có thì dùng luôn phần giữa của ảnh nền. Ảnh chỉ tải khi sắp tới lượt.
const shots = c => `<div class="${c}">${SLIDES.map((h, i) => `<picture class="${i ? '' : 'on'}${c === 'clr' && h.lens ? ' k' : ''}">${h.tall ? `<source media="(max-width:820px)" data-srcset="${esc(h.tall)}">` : ''}<img data-src="${esc(c === 'clr' && h.lens || h.photo)}" alt=""></picture>`).join('')}</div>`
const fetchShot = i => document.querySelectorAll('#stage picture').forEach((p, n) => { if (n % SLIDES.length === i % SLIDES.length) for (const x of p.children) for (const k of ['srcset', 'src']) if (x.dataset[k]) { x[k] = x.dataset[k]; delete x.dataset[k] } })
const hero = () => `<section class="hero" aria-label="Giới thiệu">${SLIDES.length ? `<div class="stage" id="stage">${shots('dim')}${shots('clr')}</div>` : ''}
  <div class="w"><i class="lens"></i><h1><span>Kiến tạo <em>nụ cười</em></span> <span>Nâng tầm <em>cuộc sống</em></span></h1>
  <div class="mid"><button type="button" class="pill" data-dialog>${ic('cal')}Đặt lịch hẹn</button><p>Thăm khám kỹ, tư vấn rõ ràng và chọn phương án phù hợp với tình trạng răng miệng của bạn.</p></div>
  <div class="low">${watch(0, 'tour')}<i>${ic(VIDEO ? 'play' : 'photo')}</i>${VIDEO ? 'Xem video' : 'Tham quan phòng khám'}</button>
  ${SLIDES.length > 1 ? `<div class="dots" role="group" aria-label="Chuyển ảnh">${SLIDES.map((h, i) => `<button type="button" class="th" data-slide="${i}" aria-label="Ảnh ${i + 1}: ${esc(h.title || '')}"><i></i></button>`).join('')}<button type="button" class="ps" id="hp"></button><span id="ht"></span></div>` : ''}</div></div></section>`
const slide = n => { if (!$('stage')) return; at = (n + SLIDES.length) % SLIDES.length; since = Date.now(); fetchShot(at); fetchShot(at + 1)
  ;document.querySelectorAll('#stage picture').forEach((x, i) => x.classList.toggle('on', i % SLIDES.length === at)); if (!$('hp')) return
  document.querySelectorAll('.th').forEach((x, i) => { x.removeAttribute('aria-current'); x.offsetWidth; x.toggleAttribute('aria-current', i === at) })
  document.querySelector('.dots').classList.toggle('held', rest); $('ht').textContent = SLIDES[at].title || ''
  $('hp').innerHTML = ic(rest ? 'play' : 'pause'); $('hp').setAttribute('aria-label', rest ? 'Tự chuyển ảnh' : 'Dừng chuyển ảnh') }
setInterval(() => { if (!$('stage') || rest || document.hidden || SLIDES.length < 2 || $('dlg')?.open || $('tour')?.open) { since = Date.now(); return } if (Date.now() - since >= 5000) slide(at + 1) }, 200)

const PERKS = [['screen', 'Công nghệ hiện đại', 'CT 3D, máy scan iTero'], ['shield', 'Vô trùng khép kín', 'Mỗi bộ dụng cụ một túi riêng'], ['heart', 'Tư vấn 1:1', 'Trực tiếp cùng bác sĩ'], ['cal', 'Mở cửa cả tuần', 'Kể cả thứ 7 và chủ nhật']]
const perks = () => `<section class="perks"><div class="w">${PERKS.map(([i, t, d]) => `<div>${ic(i)}<p><b>${t}</b><span>${d}</span></p></div>`).join('')}</div></section>`
const NUMBERS = [[SERVICES.length, 'dịch vụ nha khoa'], [TECH.length, 'công nghệ chẩn đoán và điều trị'], [STERILE.length, 'bước vô trùng dụng cụ'], ['7/7', 'ngày mở cửa trong tuần']]
const about = () => `<section class="sec"><div class="w about">${watch(1, 'room', 1)}<img src="${P.phong}" alt="Phòng điều trị tại APEC" loading="lazy"><i>${ic(VIDEO ? 'play' : 'photo')}</i><span><b>Phòng điều trị riêng</b>Thoáng, sáng và kiểm soát vô trùng cho từng lượt khám.</span></button>
  <div><p class="eye">Về APEC</p><h2>Nơi sức khỏe và thẩm mỹ nụ cười <em>được trân trọng</em></h2><p>Nha Khoa Quốc Tế APEC chăm sóc sức khỏe răng miệng, phục hình và thẩm mỹ nha khoa. Mỗi người có tình trạng và mong muốn khác nhau, nên bác sĩ luôn khám kỹ và giải thích rõ trước khi bạn quyết định.</p><a class="btn" href="#gioi-thieu">Tìm hiểu thêm${ic('go')}</a></div>
  <dl class="nums">${NUMBERS.map(([n, t]) => `<div><dt>${n}</dt><dd>${t}</dd></div>`).join('')}</dl></div></section>`
const strip = () => `<section class="w"><div class="strip"><img src="${P['rang-su']}" alt="" loading="lazy"><div><h2>Răng khỏe hơn,<br>tự tin hơn mỗi ngày</h2><p>Đặt lịch hôm nay để bác sĩ kiểm tra và tư vấn hướng chăm sóc phù hợp.</p><div class="do">${book('Đặt lịch hẹn', 'white')}<ul>${[['heart', 'Điều trị nhẹ nhàng'], ['screen', 'Thiết bị hiện đại'], ['shield', 'Vô trùng khép kín']].map(([i, t]) => `<li>${ic(i)}${t}</li>`).join('')}</ul></div></div></div></section>`
const WHY = [['users', 'Tư vấn trực tiếp', 'Bác sĩ lắng nghe, giải thích lợi ích, giới hạn và những lưu ý cần thiết.'], ['screen', 'Công nghệ số', 'Hình ảnh 3D giúp bác sĩ thấy rõ xương hàm, dây thần kinh và chân răng.'], ['shield', 'An toàn, vô trùng', 'Dụng cụ qua bốn bước: khử khuẩn, rửa siêu âm, đóng gói và hấp tiệt trùng.'], ['heart', 'Đồng hành sau điều trị', 'Hướng dẫn chăm sóc tại nhà và nhắc lịch tái khám định kỳ.']]
const why = () => `<div class="g4">${WHY.map(([i, t, d]) => `<div class="tile">${ic(i)}<h3>${t}</h3><p>${d}</p></div>`).join('')}</div>`
// Có bác sĩ trong noi-dung.js thì hiện từng người; chưa có thì hiện ảnh chung.
const doctors = () => { const a = list('doctors').filter(d => d.name)
  return a.length ? `<div class="g4">${a.map(d => `<div class="cd doc">${d.photo ? `<img class="pic" src="${esc(d.photo)}" alt="${esc(d.name)}" loading="lazy">` : ''}<div><h3>${esc(d.name)}</h3><p>${esc(d.role || '')}</p>${d.text ? `<p>${esc(d.text)}</p>` : ''}</div></div>`).join('')}</div>`
    : `<div class="team"><figure><img src="${P['bac-si']}" alt="Đội ngũ APEC" loading="lazy"><figcaption>Ảnh minh họa</figcaption></figure><div><h3>Bác sĩ Răng Hàm Mặt trực tiếp thăm khám</h3>${checks(['Đánh giá tình trạng răng, nướu và khớp cắn', 'Phối hợp hội chẩn khi ca điều trị cần', 'Giải thích rõ các lựa chọn, thời gian và chi phí'])}${book('Đặt lịch cùng bác sĩ')}</div></div>` }
const lastDay = s => { const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(String(s).trim()), d = m && new Date(Date.UTC(m[3], m[2] - 1, m[1])); return d && d.getUTCDate() === +m[1] && d.getUTCMonth() === m[2] - 1 ? d : null }
const running = o => { if (!o?.title) return false; if (!o.until) return true; const d = lastDay(o.until); return !!d && Date.now() < d.getTime() + 17 * 36e5 } // hết ngày theo giờ Việt Nam
const offer = () => { const o = running(X.offer) ? X.offer : null
  return `<section class="sec"><div class="w"><div class="offer"><img src="${P.sanh}" alt="" loading="lazy"><div><span class="tag">${o ? 'Ưu đãi' : 'Lần đầu đến APEC'}</span><h2>${o ? esc(o.title) : 'Bắt đầu bằng một buổi khám và tư vấn 1:1'}</h2><p>${o ? esc(o.text || '') : 'Bác sĩ kiểm tra răng miệng, chụp phim khi cần và cùng bạn lên kế hoạch điều trị.'}</p>${o?.until ? `<p class="til">Áp dụng đến ${esc(o.until)}</p>` : ''}${book(o ? 'Nhận ưu đãi' : 'Hẹn buổi tư vấn', '', o?.service || '')}</div></div></div></section>` }
const compare = r => `<figure class="ba"><div><img src="${esc(r.after)}" alt="Sau điều trị" loading="lazy"><img class="be" src="${esc(r.before)}" alt="Trước điều trị" loading="lazy"><span>Trước</span><span>Sau</span><i>${ic('both')}</i><input type="range" min="0" max="100" value="50" aria-label="So sánh trước và sau: ${esc(r.title || '')}"></div>${r.title ? `<figcaption>${esc(r.title)}</figcaption>` : ''}</figure>`
const VIDEO = X.video?.file ? X.video : null
const watch = (n, c, t) => `<button type="button" class="${c}" ${VIDEO ? 'data-video' : `data-tour="${n}"`}${t ? ` aria-label="${VIDEO ? 'Xem video giới thiệu' : 'Xem ảnh phòng khám'}"` : ''}>`
const MOMENTS = list('moments').filter(m => m.photo)
// Ảnh có ai: true (ảnh tạo bằng AI, ảnh mẫu) luôn mang nhãn "Ảnh minh họa" để khách không nhầm với khách thật.
const drawn = o => o.ai ? '<span class="ai">Ảnh minh họa</span>' : ''
const moments = (n, link = true) => MOMENTS.length ? `<section class="sec"><div class="w">${head('Khách hàng tại APEC', MOMENTS.some(m => m.ai) ? '' : 'Hình ảnh thực tế tại phòng khám.', link && MOMENTS.length > n ? more('cam-nhan') : '')}<div class="g3">${MOMENTS.slice(0, n).map(m => `<figure class="mo"><img src="${esc(m.photo)}" alt="${esc(m.text || 'Khách hàng tại APEC')}" loading="lazy">${drawn(m)}${m.text ? `<figcaption>${esc(m.text)}</figcaption>` : ''}</figure>`).join('')}</div></div></section>` : ''
// Ảnh tài trợ: chỉ tên tệp, hoặc { photo, focus } khi cần giữ một phần riêng của ảnh.
const shotOf = p => typeof p === 'string' ? { photo: p } : p, keep = p => shotOf(p).focus ? ` style="object-position:${esc(shotOf(p).focus)}"` : ''
const sponsors = () => { const a = list('sponsors').filter(o => o.name && o.photos?.length)
  return a.length ? `<section class="sec" id="tai-tro"><div class="w">${head('Đồng hành cùng cộng đồng', 'Những chương trình APEC góp mặt và tài trợ.')}${a.map(o => `<div class="spon"><img class="big" src="${esc(shotOf(o.photos[0]).photo)}"${keep(o.photos[0])} alt="${esc(o.name)}" loading="lazy"><div class="inf"><span>${esc(o.role || 'Tài trợ')}</span><h3>${esc(o.name)}</h3><p>${esc(o.text || '')}</p>${o.date ? `<small>${esc(o.date)}</small>` : ''}</div>${o.photos.length > 1 ? `<div class="ths">${o.photos.map((p, i) => `<button type="button" data-shot="${esc(shotOf(p).photo)}" data-keep="${esc(shotOf(p).focus || '')}" aria-label="Ảnh ${i + 1}, ${esc(o.name)}" aria-pressed="${!i}"><img src="${esc(shotOf(p).photo)}"${keep(p)} alt="" loading="lazy"></button>`).join('')}</div>` : ''}</div>`).join('')}</div></section>` : '' }
const RESULTS = list('results').filter(r => r.before && r.after), SAID = list('feedback').filter(q => q.text)
const results = (n, link = true) => RESULTS.length ? `<section class="sec"><div class="w">${head('Kết quả thực tế', 'Kéo thanh ở giữa để xem trước và sau điều trị.', link ? more('cam-nhan') : '')}<div class="g3">${RESULTS.slice(0, n).map(compare).join('')}</div><p class="fine">Kết quả khác nhau tùy tình trạng răng miệng của mỗi người.</p></div></section>` : ''
const STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.6l2.9 6 6.5.9-4.7 4.6 1.1 6.5-5.8-3.1-5.8 3.1 1.1-6.5L2.6 9.500l6.500-.9z"/></svg>'
const said = (n, link = true) => SAID.length ? `<section class="sec"><div class="w">${head('Khách hàng nói về APEC', '', link ? more('cam-nhan') : '')}<div class="g3">${SAID.slice(0, n).map(q => `<figure class="tile say">${q.photo ? `<div class="ph"><img src="${esc(q.photo)}" alt="" loading="lazy">${drawn(q)}</div>` : ''}${q.stars ? `<div class="st" role="img" aria-label="${+q.stars} trên 5 sao">${STAR.repeat(Math.max(0, Math.min(5, +q.stars || 0)))}</div>` : ''}<blockquote>${esc(q.text)}</blockquote><figcaption><span><b>${esc(q.name || 'Khách hàng')}</b><small>${esc(q.service || '')}</small></span></figcaption></figure>`).join('')}</div></div></section>` : ''
const care = () => `<section class="w"><div class="care"><img src="${P['nieng-rang']}" alt="" loading="lazy"><div><h2>Chăm sóc đúng cách, bắt đầu từ hiểu đúng</h2><p>Hướng dẫn ngắn về răng sứ, Implant, niềng răng và vệ sinh răng miệng hằng ngày.</p><a class="btn" href="#kien-thuc">Đọc kiến thức nha khoa${ic('go')}</a></div></div></section>`
const faq = () => `<section class="sec"><div class="w">${head('Câu hỏi thường gặp', 'Giải đáp nhanh trước khi bạn đến khám.')}<div class="faq">${FAQ.map(([q, a]) => `<details><summary>${q}${ic('plus')}</summary><p>${a}</p></details>`).join('')}</div></div></section>`

const S = id => byId(id), GEN = ['tong-quat', 'noi-nha', 'rang-khon', 'thao-lap'], AES = ['rang-su', 'veneer', 'nieng-rang', 'implant', 'tay-trang', 'dinh-da']
const POINTS = [['Khảo sát mật độ xương hàm, dây thần kinh và xoang hàm', 'Hỗ trợ lập kế hoạch cấy ghép Implant và nhổ răng khôn', 'Hỗ trợ đánh giá răng ngầm và bệnh lý vùng chóp'], ['Quét toàn hàm trong vài phút, không cần vật liệu lấy dấu', 'Dùng cho khay niềng trong suốt, răng sứ và Veneer', 'Xem hướng dịch chuyển răng ngay trên màn hình'], ['Tác động lên mô cứng, hạn chế ảnh hưởng mô mềm', 'Giúp giảm chảy máu và sưng sau tiểu phẫu', 'Hỗ trợ quá trình lành thương'], ['Hiển thị hình ảnh chỉ sau vài giây chụp', 'Liều tia X ở mức thấp', 'Hỗ trợ phát hiện sâu kẽ, viêm quanh chóp và theo dõi điều trị'], ['Nệm ghế nâng đỡ tư thế trong những ca điều trị kéo dài', 'Đèn chiếu không hắt bóng, tay khoan giảm rung', 'Bố trí trong phòng điều trị riêng']]
// Công nghệ: như màn hình đa nhiệm của iPhone, mỗi máy là một thẻ ứng dụng xếp chồng.
// Thẻ sau nằm lớp dưới bên trái; vuốt sang phải thì thẻ trên trượt đi và thẻ sau trồi lên.
// [chữ mảnh, chữ đậm, tên ứng dụng, biểu tượng, phần ảnh cần giữ]
const APPS = [['CT Cone Beam', 'OSSTEM', 'CT 3D', 'ct', '76%'], ['Máy scan', 'iTero Invisalign', 'iTero', 'scan', '52%'], ['Phẫu thuật siêu âm', 'Piezotome', 'Piezotome', 'wave', '76%'], ['X-quang và sensor', 'kỹ thuật số', 'X-quang số', 'film', '46%'], ['Ghế nha khoa', 'OSSTEM', 'Ghế OSSTEM', 'chair', '52%']]
// Quy trình vô trùng: bốn thẻ nối tiếp phần công nghệ. Thẻ đang chạy mở rộng và diễn lại đúng bước đó,
// thanh trên cùng đầy thì sang bước kế, hết bước 4 quay lại bước 1. Chạm vào thẻ để xem riêng một bước.
const KIT = '<g class="kit" fill="none" stroke-linecap="round"><g stroke="#73869e" stroke-width="5"><path d="M172 70v92M200 162V86c0-14 11-16 12-32M231 162l-6-104M231 162l7-104"/><circle cx="172" cy="56" r="13" fill="#eef7ff" stroke-width="4"/></g><path d="M172 112v34M200 112v34" stroke="#2f7fd6" stroke-width="9"/></g>'
const MARK = '<g class="mk" fill="none" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"><path d="M160 184l7-8 7 8M182 184l7-8 7 8M204 184l7-8 7 8M226 184l7-8 7 8"/></g>'
const scene = (n, x) => `<svg class="sc s${n}" viewBox="-40 -22 480 264" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${x}</svg>`
const SCENES = [
  scene(1, `<clipPath id="q1"><rect x="112" y="62" width="176" height="146" rx="18"/></clipPath><rect x="112" y="62" width="176" height="146" rx="18" fill="#ffffff80"/><g transform="translate(0 32)">${KIT}</g><g clip-path="url(#q1)"><path class="wv" d="M12 104q25-12 50 0t50 0 50 0 50 0 50 0 50 0 50 0 50 0V220H12z" fill="#4fa6f5" fill-opacity=".45"/><path class="wv w2" d="M12 110q25-12 50 0t50 0 50 0 50 0 50 0 50 0 50 0 50 0V220H12z" fill="#2f8be6" fill-opacity=".28"/><g class="bub" fill="#fff">${[[134, 5], [152, 3], [186, 4], [216, 6], [246, 3], [268, 5], [170, 3], [258, 4]].map(([x, r], i) => `<circle cx="${x}" cy="204" r="${r}" style="animation-delay:${-i * .37}s"/>`).join('')}</g></g><rect x="112" y="62" width="176" height="146" rx="18" fill="none" stroke="#fff" stroke-width="4"/><path d="M126 84v70" stroke="#fff" stroke-width="5" stroke-linecap="round" opacity=".7"/>`),
  scene(2, `<g class="rng" fill="none" stroke="#1a9cc4" stroke-width="3">${[0, 1, 2, 3].map(i => `<circle cx="200" cy="112" r="96" style="animation-delay:${-i * .55}s"/>`).join('')}</g>${KIT}<g class="dst" fill="#1286b8">${[[-70, -40], [-50, -74], [62, -58], [78, -18], [-84, 4], [40, -84]].map(([x, y], i) => `<circle cx="200" cy="106" r="${3 + i % 2}" style="--x:${x}px;--y:${y}px;animation-delay:${-i * .3}s"/>`).join('')}</g><path d="M104 138h192l-12 62a14 14 0 0 1-14 10H130a14 14 0 0 1-14-10z" fill="#f5fbff"/><path d="M96 134h208" stroke="#a9c3da" stroke-width="9" stroke-linecap="round"/><path class="bz" d="M140 176h16l8-14 12 28 12-32 12 30 10-18 8 6h42" fill="none" stroke="#1286b8" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>`),
  scene(3, `<clipPath id="q3"><rect x="138" y="14" width="124" height="196" rx="10"/></clipPath><rect x="138" y="14" width="124" height="196" rx="10" fill="#ffffffd9" stroke="#a9b8f0" stroke-width="3"/><g clip-path="url(#q3)"><g transform="translate(0 4)">${KIT}</g><rect x="138" y="14" width="124" height="196" fill="#cfdcff" opacity=".3"/><path class="sh" d="M120 220L190 0h26l-70 220z" fill="#fff" opacity=".7"/></g><rect class="sl" x="141" y="22" width="118" height="13" fill="#5f79e6"/><rect class="hd" x="252" y="12" width="14" height="33" rx="5" fill="#3f55c9"/>${MARK}`),
  scene(4, `<rect x="86" y="8" width="228" height="204" rx="28" fill="#f7faff" stroke="#c9d7e8" stroke-width="3"/><circle cx="200" cy="110" r="84" fill="#dfe9fb"/><circle class="uv" cx="200" cy="110" r="80" fill="#8d7bff"/><g transform="translate(80 44) scale(.6)"><rect x="138" y="14" width="124" height="196" rx="10" fill="#fffffff0" stroke="#a9b8f0" stroke-width="3"/><rect x="141" y="22" width="118" height="13" fill="#5f79e6"/><g transform="translate(0 4)">${KIT}</g>${MARK}</g><g class="stm" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round">${[146, 200, 254].map((x, i) => `<path d="M${x} 168q-12-14 0-28t0-28" style="animation-delay:${-i * .7}s"/>`).join('')}</g><circle cx="200" cy="110" r="84" fill="none" stroke="#cbd8ea" stroke-width="9"/><circle class="rg" cx="200" cy="110" r="84" pathLength="100" fill="none" stroke="#5a5fe0" stroke-width="9" stroke-linecap="round" transform="rotate(-90 200 110)"/>`)]
const flow = () => `<div class="flow"><div class="thr" aria-hidden="true"><i></i><b>${ic('shield')}</b></div><div class="w"><div class="aph"><div><p class="no">( <b id="qn">01</b> / 0${STERILE.length} )</p><h2>Quy trình vô trùng <b>khép kín</b></h2><p>Áp dụng cho từng bộ dụng cụ.</p></div>${STILL ? '' : `<div class="arr"><button type="button" class="sq" data-halt aria-label="Tạm dừng">${ic('pause')}</button></div>`}</div>
  <ol class="pr${STILL ? '' : ' wait'}" id="pr">${STERILE.map(([t, d], i) => `<li data-step="${i}"${i ? '' : ' class="on"'} style="--i:${i}"><span class="br"><i></i></span>${SCENES[i]}<div class="tx nm"><i class="c${[0, 1, 2, 3][i]}">${ic(['drop', 'wave', 'pack', 'heat'][i])}</i><h3><button type="button" aria-expanded="${!i}">${t}</button></h3><p>${d}</p></div></li>`).join('')}</ol></div></div>`
const step = n => { const p = $('pr'); if (!p) return; n %= STERILE.length; $('qn').textContent = '0' + (n + 1)
  ;[...p.children].forEach((c, i) => { c.classList.toggle('on', i === n); c.classList.toggle('done', i < n); c.querySelector('button').setAttribute('aria-expanded', i === n) }) }
document.addEventListener('animationend', e => { if (e.animationName === 'fill' && e.target.closest('#pr')) step(+e.target.closest('li').dataset.step + 1) })
const work = () => { const p = $('pr'); if (!p || STILL) return
  new IntersectionObserver(x => { const v = x[x.length - 1].isIntersecting; p.classList.toggle('run', v); if (v) p.classList.remove('wait') }, { threshold: .25 }).observe(p) }
const tech = (all = true) => `<section class="ap${all ? '' : ' top0'}" aria-label="Công nghệ tại APEC"><img class="wall" src="${P.sanh}" alt="" loading="lazy">
  <div class="w aph"><div>${all ? '' : crumb(['Công nghệ'])}<p class="no">( <b id="an">01</b> / 0${TECH.length} )</p><${all ? 'h2' : 'h1'}>${TR ? 'Công nghệ tại APEC' : 'Công nghệ <b>tại APEC</b>'}</${all ? 'h2' : 'h1'}><p>Vuốt qua lại hoặc bấm vào một công nghệ để xem.</p></div>
    <div class="arr"><button type="button" class="sq" data-app="-1" aria-label="Công nghệ trước">${ic('prev')}</button><button type="button" class="sq" data-app="+1" aria-label="Công nghệ kế tiếp">${ic('next')}</button>${all ? '<a class="gl" href="#cong-nghe">Xem trang công nghệ</a>' : ''}</div></div>
  <div class="deck" id="sw" tabindex="0" role="group" aria-label="${TECH.length} công nghệ, dùng phím mũi tên để chuyển">${TECH.map(([n, o, d], i) => `<article data-card="${i}" aria-label="${n}"><p class="nm"><i class="c${i}">${ic(APPS[i][3])}</i><span>${APPS[i][2]}</span></p>
    <div class="cdv"><img src="${MACHINES[i]}" alt="${n}" style="object-position:${APPS[i][4]} 50%" loading="lazy" draggable="false"><span class="tag2">Xuất xứ <b>${o}</b></span>
    <div><h3>${APPS[i][0]} <b>${APPS[i][1]}</b></h3><p>${d}</p><ul>${POINTS[i].map(x => `<li>${ic('check')}${x}</li>`).join('')}</ul><button type="button" class="cta" data-dialog><span>Đặt lịch khám</span><i>${ic('up')}</i></button></div></div></article>`).join('')}</div>${all ? '' : flow()}</section>`
// pos: vị trí đang vẽ (có thể lẻ khi đang vuốt), aim: thẻ sẽ dừng lại. Các thẻ xoay vòng, không có thẻ cuối:
// far(i) là khoảng cách tới thẻ giữa, số âm nằm bên trái, số dương nằm bên phải.
const turn = n => ((n % TECH.length) + TECH.length) % TECH.length, HALF = TECH.length / 2, far = (i, p) => turn(i - p + HALF) - HALF
let pos = 0, aim = 0, run = 0, then = 0, hold = null
// Thẻ giữa đủ cỡ và mở thông tin; càng xa giữa càng nhỏ, chỉ còn ảnh và tên (--t: 0 ở giữa, 1 ở bên).
const paint = () => { const s = $('sw'); if (!s) return
  const w = s.firstElementChild.offsetWidth
  ;[...s.children].forEach((c, i) => { const r = far(i, pos), a = Math.abs(r), t = Math.min(1, a), b = Math.max(0, a - 1)
    c.style.transform = `translate3d(${Math.sign(r) * (t * .8 + b * .5) * w}px,0,0) scale(${1 - t * .28 - b * .16})`
    c.style.zIndex = 50 - Math.round(a * 10); c.style.opacity = Math.min(1, (HALF - a) * 2); c.style.setProperty('--t', t.toFixed(3)) }) }
const roll = now => { const k = 1 - Math.exp(-Math.min(50, now - then) / 95); then = now; pos += (aim - pos) * k
  if (Math.abs(aim - pos) < .002) { pos = aim; run = 0 } else run = requestAnimationFrame(roll)
  paint() }
const glide = n => { aim = n; const at = turn(n); if (!$('sw')) return
  $('an').textContent = '0' + (at + 1)
  document.querySelectorAll('#sw>article').forEach((c, i) => { c.setAttribute('aria-hidden', i !== at); c.querySelector('.cta').tabIndex = i === at ? 0 : -1 })
  if (STILL) { pos = aim; return paint() }
  if (!run) { then = performance.now(); run = requestAnimationFrame(roll) } }
const pull = p => { cancelAnimationFrame(run); run = 0; pos = p; paint() }
document.addEventListener('pointerdown', e => { const s = e.target.closest?.('#sw'); if (s && e.isPrimary && !e.button) hold = { s, x: e.clientX, at: pos, n: aim, w: s.firstElementChild.offsetWidth * .8, lx: e.clientX, lt: e.timeStamp, v: 0, on: false } })
document.addEventListener('pointermove', e => { const h = hold; if (!h || !e.isPrimary) return
  const d = e.clientX - h.x; if (!h.on) { if (Math.abs(d) < 7) return; h.on = true; h.s.setPointerCapture(e.pointerId); h.s.classList.add('drag') }
  const dt = Math.max(1, e.timeStamp - h.lt); h.v = h.v * .6 + (e.clientX - h.lx) / dt * .4; h.lx = e.clientX; h.lt = e.timeStamp; pull(h.at - d / h.w) })
for (const k of ['pointerup', 'pointercancel']) document.addEventListener(k, e => { const h = hold; if (!h || !e.isPrimary) return; hold = null; if (!h.on) return
  h.s.classList.remove('drag'); const d = e.clientX - h.x, v = e.timeStamp - h.lt > 90 ? 0 : Math.max(-2.5, Math.min(2.5, h.v))
  let n = Math.round(pos - v * 110 / h.w); if (n === h.n && k === 'pointerup' && Math.abs(d) > 45) n -= Math.sign(d); glide(n)
  const no = x => { x.stopPropagation(); x.preventDefault() }; addEventListener('click', no, { capture: true, once: true }); setTimeout(() => removeEventListener('click', no, true)) })
let rolled
document.addEventListener('wheel', e => { if (!e.target.closest?.('#sw') || Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return
  e.preventDefault(); pull(pos + e.deltaX / 420); clearTimeout(rolled); rolled = setTimeout(() => glide(Math.round(pos)), 110) }, { passive: false })
document.addEventListener('keydown', e => { if (e.target.id === 'sw' && ['ArrowLeft', 'ArrowRight'].includes(e.key)) { e.preventDefault(); glide(aim + (e.key === 'ArrowLeft' ? -1 : 1)) } })
addEventListener('resize', paint)
// Lần đầu cuộn tới: các thẻ lướt nhẹ một nhịp để khách biết là vuốt được.
const greet = () => { pos = 0; glide(0); paint(); const s = $('sw'); if (!s || STILL) return
  new IntersectionObserver((x, o) => { if (!x[0].isIntersecting) return; o.disconnect(); if (!aim && !hold) { pos = -1.7; glide(0) } }, { threshold: .35 }).observe(s) }
const group = (t, d, ids, photo) => sub(t, t, d, photo) + `<section class="sec"><div class="w g3">${ids.map(id => card(S(id))).join('')}</div></section>${booking()}`
const VIEW = {
  'trang-chu': () => `${hero()}${perks()}${about()}
    <section class="sec"><div class="w">${head('Dịch vụ của APEC', 'Chăm sóc nha khoa toàn diện cho cả gia đình.', more('dich-vu'))}<div class="g4">${[['tong-quat', 'Khám, lấy cao răng và điều trị các bệnh răng miệng thường gặp.'], ['rang-su', 'Khôi phục hình dáng và màu sắc răng bằng vật liệu sứ.'], ['nieng-rang', 'Mắc cài hoặc khay trong suốt cho răng đều và khớp cắn đúng.'], ['implant', 'Phục hồi răng đã mất mà không mài răng bên cạnh.']].map(([id, t]) => card(S(id), t)).join('')}</div></div></section>${strip()}
    <section class="sec"><div class="w">${head('Vì sao chọn APEC', 'Chuyên môn, công nghệ và sự tận tâm trong từng lần khám.', more('gioi-thieu', 'Về chúng tôi'))}${why()}</div></section>
    <section class="sec"><div class="w">${head('Đội ngũ bác sĩ', 'Người trực tiếp khám và đồng hành cùng bạn.', list('doctors').length ? more('gioi-thieu') : '')}${doctors()}</div></section>${offer()}
    <section class="sec"><div class="w">${head('Dịch vụ khác tại APEC', 'Xem thời gian và cách thực hiện của từng dịch vụ.', more('dich-vu'))}<div class="g4">${[['veneer', S('veneer').time], ['tay-trang', S('tay-trang').time], ['noi-nha', 'Trám răng cùng màu, giữ răng thật tối đa'], ['rang-khon', 'Tiểu phẫu dựa trên phim X-quang']].map(([id, t]) => card(S(id), t)).join('')}</div></div></section>
    ${results(3)}${moments(3)}${tech()}${said(3)}${sponsors()}${booking()}${care()}${faq()}`,
  'tong-quat': () => group('Nha khoa tổng quát', 'Khám, phòng ngừa và điều trị bệnh lý răng miệng.', GEN, 'ghe'),
  'tham-my': () => group('Nha khoa thẩm mỹ', 'Phục hình, chỉnh nha và cải thiện thẩm mỹ nụ cười.', AES, 'sanh'),
  'gioi-thieu': () => sub('Giới thiệu', 'Chăm sóc tận tâm, kiến tạo nụ cười', `${NAME} ở ${esc(C.address)}, chăm sóc sức khỏe răng miệng, phục hình và thẩm mỹ nha khoa.`, 'sanh') + about().replace(/<a class="btn"[\s\S]*?<\/a>/, '') +
    `<section class="sec"><div class="w g2"><div class="tile"><h3>Tầm nhìn</h3><p>Trở thành địa chỉ nha khoa đáng tin cậy tại Đà Nẵng nhờ chất lượng chuyên môn, sự minh bạch và trải nghiệm chăm sóc chu đáo.</p></div><div class="tile"><h3>Sứ mệnh</h3><p>Đồng hành cùng khách hàng bảo vệ sức khỏe răng miệng, cải thiện ăn nhai và gìn giữ nụ cười tự tin.</p></div></div></section>
    <section class="sec"><div class="w">${head('Giá trị cốt lõi', 'Nền tảng phục vụ tại APEC.')}<div class="g4">${VALUES.map(([t, d], i) => `<div class="tile">${ic(['tooth', 'heart', 'check', 'screen'][i])}<h3>${t}</h3><p>${d}</p></div>`).join('')}</div></div></section>
    <section class="sec"><div class="w">${head('Đội ngũ bác sĩ', 'Người trực tiếp khám và đồng hành cùng bạn.')}${doctors()}</div></section>
    <section class="sec"><div class="w">${head('Không gian phòng khám', 'Bấm vào ảnh để xem lớn.')}<div class="g3">${TOUR.slice(0, 3).map(([src, t], i) => `<button type="button" class="shot" data-tour="${i}"><img src="${src}" alt="" loading="lazy"><span><b>${t}</b></span></button>`).join('')}</div></div></section>${sponsors()}${booking()}`,
  'dich-vu': () => sub('Dịch vụ', 'Giải pháp nha khoa toàn diện', 'Mỗi phương án được tư vấn theo tình trạng răng miệng và nhu cầu thực tế của bạn.', 'phong') + `<section class="sec"><div class="w g3">${SERVICES.filter(s => s.steps).map(s => card(s)).join('')}</div></section><section class="sec"><div class="w">${head('Dịch vụ chuyên sâu khác')}<div class="g4">${SERVICES.filter(s => !s.steps).map(s => card(s)).join('')}</div></div></section>${booking()}`,
  'cong-nghe': () => tech(false) + booking(),
  'cam-nhan': () => sub('Cảm nhận', 'Cảm nhận khách hàng', RESULTS.length || SAID.length || MOMENTS.length ? 'Hình ảnh và chia sẻ của khách tại APEC.' : 'APEC đang xin phép khách hàng để đăng cảm nhận và hình ảnh điều trị. Trong lúc chờ, mời bạn xem các chia sẻ trên Facebook.', 'cho') + results(99, false) + moments(99, false) + said(99, false) + (RESULTS.length || SAID.length || MOMENTS.length ? '' : `<section class="sec"><div class="w"><a class="btn" href="${NET[0][2]}" target="_blank" rel="noopener">Xem Facebook của APEC${ic('go')}</a></div></section>`) + booking(),
  'kien-thuc': () => sub('Kiến thức', 'Kiến thức nha khoa', 'Các vấn đề răng miệng thường gặp và cách chăm sóc.', 'tong-quat') +
    `<section class="sec"><div class="w"><div class="tools"><div class="tabs" id="atabs" role="group" aria-label="Chủ đề">${['Tất cả', ...new Set(POSTS.map(a => a.group))].map((g, i) => `<button type="button" data-g="${i ? g : ''}" aria-pressed="${!i}">${g}</button>`).join('')}</div><label class="sr" for="find">Tìm bài viết</label><input id="find" type="search" placeholder="Tìm bài viết"></div><div class="g3" id="alist"></div></div></section>`,
  'quy-trinh': () => sub('Quy trình thăm khám', 'Quy trình thăm khám tại APEC', 'Năm bước rõ ràng, bạn luôn biết mình đang ở đâu và sẽ làm gì tiếp theo.', 'tu-van') + `<section class="sec"><div class="w narrow">${order(VISIT)}</div></section>${booking()}`,
  'bao-hanh': () => sub('Chính sách bảo hành', 'Chính sách bảo hành', 'Mỗi dịch vụ có cách bảo hành và theo dõi riêng sau điều trị.', 'sanh') + `<section class="sec"><div class="w"><div class="g3">${SERVICES.filter(s => s.policy).map(s => `<a class="tile go2" href="#dv-${s.id}">${ic('shield')}<h3>${s.name}</h3><p>${s.policy}</p></a>`).join('')}</div><div class="hint"><h3>Nên hỏi trước khi điều trị</h3><p>Thời hạn và điều kiện bảo hành tùy vật liệu và tình trạng răng. Bác sĩ sẽ giải thích cụ thể cho trường hợp của bạn trước khi bắt đầu.</p></div></div></section>${booking()}`,
  'vo-trung': () => sub('Tiêu chuẩn vô trùng', 'Tiêu chuẩn vô trùng', 'Dụng cụ qua bốn bước: khử khuẩn, rửa siêu âm, đóng gói và hấp tiệt trùng.', 'phong') + `<section class="ap vt" aria-label="Quy trình vô trùng">${flow()}</section>${booking()}`,
  'chinh-sach': () => sub('Chính sách', C.policy?.title || 'Chính sách dữ liệu cá nhân', '', 'cho') + `<section class="sec"><div class="w read">${(C.policy?.text || 'Nội dung chính sách hiện khi website chạy thật.').split('\n').filter(t => t.trim()).map(t => `<p>${esc(t)}</p>`).join('')}</div></section>`,
  'lien-he': () => sub('Liên hệ', 'Chủ động chăm sóc nụ cười của bạn', 'Để lại thông tin hoặc liên hệ trực tiếp để được APEC hỗ trợ.', 'sanh') +
    `<section class="sec"><div class="w g4">${[['pin', 'Địa chỉ', `<a href="${mapUrl()}" target="_blank" rel="noopener">${esc(C.address)}</a>`], ['phone', 'Điện thoại', `<a href="tel:${tel()}">${esc(C.phone)}</a>`], ['clock', 'Giờ mở cửa', esc(C.hours)], ['mail', 'Email', mailLink()]].map(([i, t, d]) => `<div class="tile">${ic(i)}<h3>${t}</h3><p>${d}</p></div>`).join('')}</div></section>
    <section class="sec" id="nhan-tin"><div class="w">${head('Nhắn tin cho APEC', 'Chọn ứng dụng bạn đang dùng.')}${ways()}</div></section>${booking()}${faq()}`,
}
const VISIT = [['Đặt lịch hẹn', 'Để lại thông tin, APEC sẽ gọi lại để xác nhận giờ hẹn.'], ['Khám răng và nướu', 'Kiểm tra kẽ răng, túi nướu, chụp phim khi cần.'], ['Tư vấn 1:1 cùng bác sĩ', 'Bác sĩ giải thích các lựa chọn, thời gian và chi phí'], ['Điều trị', 'Bạn quyết định rồi mới bắt đầu điều trị'], ['Theo dõi sau điều trị', 'Hướng dẫn chăm sóc tại nhà và nhắc lịch tái khám định kỳ.']].map(([t, d]) => [t, d.replace(/\.?$/, '.')])
const detail = s => { F.service = s.id; return `<section class="sub"><img src="${P[s.id]}" alt=""><div class="w">${crumb(['Dịch vụ', 'dich-vu'], [s.name])}<h1>${s.name}</h1><p class="lead">${s.text}</p>${s.time ? `<dl class="fact"><div><dt>Thời gian dự kiến</dt><dd>${s.time}</dd></div><div><dt>Chính sách</dt><dd>${s.policy}</dd></div></dl>` : ''}${book('Đặt lịch dịch vụ này', '', s.id)}</div></section>
  <section class="sec"><div class="w dg"><div>${s.steps ? `<h2>Trường hợp phù hợp</h2>${checks(s.fit)}<h2>Quy trình tại APEC</h2>${order(s.steps)}<div class="hint"><h3>Lưu ý từ bác sĩ</h3><p>${s.note}</p></div>` : `<h2>Trước khi điều trị</h2>${checks(['Bác sĩ khám và chụp phim khi cần', 'Bác sĩ giải thích các lựa chọn, thời gian và chi phí', 'Bạn quyết định rồi mới bắt đầu điều trị'])}`}</div><div class="paper">${form('Đăng ký tư vấn', 'Bác sĩ sẽ khám trực tiếp và tư vấn phương án phù hợp.')}</div></div></section>
  <section class="sec"><div class="w">${head('Dịch vụ khác', '', more('dich-vu'))}<div class="g3">${SERVICES.filter(x => x.steps && x !== s).slice(0, 3).map(x => card(x)).join('')}</div></div></section>` }
const reading = a => `<section class="sub"><img src="${P[shotFor(a)] || P.cho}" alt=""><div class="w">${crumb(['Kiến thức', 'kien-thuc'], [a.title])}<h1>${a.title}</h1><p class="lead">${a.summary}</p><p class="fine">${a.group}, ${a.min} phút đọc</p></div></section>
  <section class="sec"><div class="w dg"><article class="read">${a.body.map(([h, ps], i) => `<h2>${h}</h2>${ps.map(p => `<p>${p}</p>`).join('')}${!i && P[shotFor(a, 1)] ? `<figure class="ill"><img src="${P[shotFor(a, 1)]}" alt="" loading="lazy"><figcaption>Ảnh minh họa</figcaption></figure>` : ''}`).join('')}<p class="fine">Bài viết chỉ để tham khảo, không thay cho thăm khám trực tiếp.${a.source ? ` Nguồn: <a href="${a.source[1]}" target="_blank" rel="noopener">${a.source[0]}</a>.` : ''}</p></article><div class="paper">${form('Đăng ký tư vấn', 'Để lại thông tin, APEC sẽ gọi lại để tư vấn cho bạn.')}</div></div></section>
  <section class="sec"><div class="w">${head('Bài viết khác', '', more('kien-thuc'))}<div class="g3">${POSTS.filter(x => x !== a && x.group === a.group).slice(0, 3).map(post).join('')}</div></div></section>`

// ------------------------------------------------------------ khung trang
const TOUR = [[P.sanh, 'Sảnh đón khách'], [P.phong, 'Phòng điều trị'], [P.cho, 'Khu vực chờ và tư vấn'], [P.ghe, 'Ghế nha khoa OSSTEM'], [P.ct, 'Phòng chụp CT Cone Beam']]
let stop = 0
const visit = n => { stop = (n + TOUR.length) % TOUR.length; const [src, t] = TOUR[stop]
  $('tour').innerHTML = `<button type="button" class="x" data-close aria-label="Đóng">×</button><img src="${src}" alt="${t}"><div><button type="button" class="rd" data-tour="${stop - 1}" aria-label="Ảnh trước">${ic('prev')}</button><p aria-live="polite"><b>${t}</b><span>Ảnh minh họa, ${stop + 1} / ${TOUR.length}</span></p><button type="button" class="rd" data-tour="${stop + 1}" aria-label="Ảnh sau">${ic('next')}</button></div>`
  if (!$('tour').open) $('tour').showModal() }
const item = id => `<a href="#dv-${id}">${S(id).name}</a>`
const CARED = RESULTS.length || SAID.length || MOMENTS.length
const PAGES = [['trang-chu', 'Trang chủ'], ['dich-vu', 'Dịch vụ', [...AES, ...GEN].map(item).join('')], ['gioi-thieu', 'Giới thiệu'], ['cong-nghe', 'Công nghệ'], ...(CARED ? [['cam-nhan', 'Cảm nhận']] : []), ['kien-thuc', 'Kiến thức'], ['lien-he', 'Liên hệ']]
const net = () => NET.map(([i, t, h]) => `<a href="${h}" target="_blank" rel="noopener" aria-label="${t}">${ic(i)}</a>`).join('')
const ABOUT = 'Nha Khoa Quốc Tế APEC là địa chỉ chăm sóc và thẩm mỹ răng miệng uy tín tại Đà Nẵng với quy trình thăm khám bài bản, chăm sóc hậu phẫu chu đáo và chính sách bảo hành minh bạch. Khách hàng đến với APEC luôn được bác sĩ chuyên khoa trực tiếp thăm khám, tư vấn rõ ràng trước khi điều trị cùng chi phí hợp lý.'
const MAP = `https://www.google.com/maps?q=${encodeURIComponent('Nha Khoa Quốc Tế APEC, 14 Nguyễn Hữu Thọ, Đà Nẵng')}&z=17&hl=${LANG === 'zh' ? 'zh-CN' : LANG}&output=embed`
// Nút chọn ngôn ngữ: chỉ hiện cờ của ngôn ngữ đang xem, đưa chuột vào (hoặc chạm) thì mở danh sách. Cờ vẽ bằng SVG vì Windows không có hình cờ.
const star = (x, y, r, t = 0) => `<path transform="translate(${x} ${y}) rotate(${t}) scale(${r})" d="M0-1L.588.809-.951-.309H.951L-.588.809z"/>`
const FLAG = { vi: `<path fill="#da251d" d="M0 0h30v20H0z"/><g fill="#ff0">${star(15, 10.4, 6)}</g>`,
  en: `<path fill="#fff" d="M0 0h30v20H0z"/><path stroke="#b22234" stroke-width="1.540" d="M0 .77h30M0 3.850h30M0 6.920h30M0 10h30M0 13.080h30M0 16.150h30M0 19.230h30"/><path fill="#3c3b6e" d="M0 0h13v10.770H0z"/><g fill="#fff">${[1.8, 4.2, 6.6, 9].map((y, j) => [0, 1, 2, 3, 4].map(i => `<circle cx="${1.5 + i * 2.4 + (j % 2 ? .3 : 0)}" cy="${y}" r=".55"/>`).join('')).join('')}</g>`,
  ko: `<path fill="#fff" d="M0 0h30v20H0z"/><g transform="rotate(33.700 15 10)"><path fill="#cd2e3a" d="M10 10a5 5 0 0 1 10 0z"/><path fill="#0047a0" d="M10 10a5 5 0 0 0 10 0z"/><circle cx="12.500" cy="10" r="2.500" fill="#cd2e3a"/><circle cx="17.500" cy="10" r="2.500" fill="#0047a0"/></g><g stroke="#000" stroke-width=".8">${[[5.7, 3.8, -56, ''], [24.3, 16.2, -56, '1'], [24.3, 3.8, 56, '02'], [5.7, 16.2, 56, '1']].map(([x, y, a, cut]) => `<path transform="translate(${x} ${y}) rotate(${a})" d="${[-1.2, 0, 1.2].map((v, i) => cut.includes(i) ? `M-2 ${v}h1.700M.3 ${v}H2` : `M-2 ${v}h4`).join('')}"/>`).join('')}</g>`,
  zh: `<path fill="#ee1c25" d="M0 0h30v20H0z"/><g fill="#ff0">${star(5, 5, 3)}${star(10, 2, 1, 23)}${star(12, 4, 1, 46)}${star(12, 7, 1)}${star(10, 9, 1, 20)}</g>`,
  ja: '<path fill="#fff" d="M0 0h30v20H0z"/><circle cx="15" cy="10" r="6" fill="#bc002d"/>',
  ru: '<path fill="#fff" d="M0 0h30v7H0z"/><path fill="#0039a6" d="M0 6.670h30v6.670H0z"/><path fill="#d52b1e" d="M0 13.330h30V20H0z"/>' }
const flag = l => `<svg class="fg" viewBox="0 0 30 20" aria-hidden="true">${FLAG[l]}</svg>`
const langs = () => { if (!LIVE) return
  const lg = document.querySelector('.lg'), all = LANGS.map(([l, t]) => `<a href="${pathOf(here(), l)}" hreflang="${l}" lang="${l}"${l === LANG ? ' aria-current="true"' : ''}>${flag(l)}<span>${t}</span></a>`).join('')
  lg.innerHTML = `<summary aria-label="${LANGS.find(l => l[0] === LANG)[1]}, Language">${flag(LANG)}</summary><div>${all}</div>`; lg.open = false
  // Chuột: đưa vào là mở, đưa ra là đóng. Chạm và bàn phím: bấm để mở như thường.
  lg.onpointerenter = e => { if (e.pointerType === 'mouse') lg.open = true }; lg.onpointerleave = e => { if (e.pointerType === 'mouse') lg.open = false }
  // Safari trên iPhone ghi cú chạm là 'mouse' ở sự kiện click, nên phải xem loại con trỏ lúc nhấn xuống. detail = 0 là bấm bằng bàn phím.
  let by = ''; lg.onpointerdown = e => { by = e.pointerType }
  lg.onclick = e => { if (by === 'mouse' && e.detail && e.target.closest('summary')) e.preventDefault() }
  lg.onkeydown = e => { if (e.key === 'Escape' && lg.open) { lg.open = false; lg.firstChild.focus() } } }
// Các nút liên lạc nổi: cột tròn bên phải trên máy tính, thanh dưới cùng trên điện thoại (nút có class far chỉ hiện trên máy tính).
const touch = (c, h, icon, t) => `<a class="${c}" href="${h}"${h.startsWith('http') ? ' target="_blank" rel="noopener"' : ''}>${icon}<span>${t}</span></a>`
// Nút nổi: ứng dụng quen dùng của từng ngôn ngữ đứng trước. Các ứng dụng còn lại chỉ hiện trên máy tính, thanh dưới của điện thoại không đủ chỗ.
const NEAR = { ko: 'kakao', ja: 'line', zh: 'wechat' }[LANG] || 'zalo'
const app = (c, far = '') => { const [, t, , , , h] = WAYS.find(x => x[0] === c)
  return h ? touch(c + far, h, sign(c), t) : `<button type="button" class="${c}${far}" data-ways="${c}">${sign(c)}<span>${t}</span></button>` }
const frame = () => {
  $('addr').innerHTML = `${ic('pin')}<a href="${mapUrl()}" target="_blank" rel="noopener">${esc(C.address)}</a>`
  $('ct').innerHTML = `<a href="tel:${tel()}">${esc(C.phone)}</a><a class="ad" href="${mapUrl()}" target="_blank" rel="noopener">${esc(C.address)}</a>`
  $('hours').innerHTML = `${ic('clock')}${esc(C.hours)}`; $('social').innerHTML = net()
  $('nav').innerHTML = PAGES.map(([h, t, d]) => `<div><a href="#${h}">${t}</a>${d ? `<div class="dd">${d}</div>` : ''}</div>`).join('')
  $('mnav').innerHTML = PAGES.map(([h, t]) => `<a href="#${h}">${t}</a>`).join('')
  $('find0').innerHTML = `${ic('search')}<span class="sr">Tìm bài viết</span>`
  document.querySelector('.top .btn').innerHTML = `Đặt lịch hẹn${ic('go')}`
  const quick = [['gioi-thieu', 'Giới thiệu APEC'], ['dich-vu', 'Dịch vụ nha khoa'], ['cong-nghe', 'Công nghệ hiện đại'], ['cam-nhan', 'Cảm nhận khách hàng'], ['kien-thuc', 'Kiến thức nha khoa'], ['lien-he', 'Liên hệ – Đặt lịch']]
  // CRM chưa điền địa chỉ, giờ mở cửa thì cuối trang dùng cách ghi đầy đủ này.
  const full = t => ({ '14 Nguyễn Hữu Thọ, phường Hòa Cường, Đà Nẵng': 'Số nhà 14, đường Nguyễn Hữu Thọ, Phường Hòa Cường, TP. Đà Nẵng, Việt Nam', '7:30 đến 19:30, tất cả các ngày': 'T2 – CN: 7h30 – 19h30' })[t] || t
  const legal = [['quy-trinh', 'Quy trình thăm khám'], ['bao-hanh', 'Chính sách bảo hành'], ['vo-trung', 'Tiêu chuẩn vô trùng'], ['chinh-sach', 'Chính sách bảo mật']]
  const out = (h, t, c) => `<a class="${c}" href="${h}" target="_blank" rel="noopener">${t}</a>`
  $('bottom').innerHTML = `<footer class="foot"><div class="w cols"><div class="who"><a class="brand" href="#trang-chu"><img src="logo.png" width="52" height="49" alt=""><span><small>Nha Khoa Quốc Tế</small>APEC</span></a>
      <h2>${NAME}</h2><p class="co">${esc(C.company)}</p>
      <ul><li>${ic('phone')}<a href="tel:${tel()}"><b>${esc(C.phone)}</b></a></li><li>${ic('mail')}${mailLink()}</li><li>${ic('pin')}<a href="${mapUrl()}" target="_blank" rel="noopener">${esc(full(C.address))}</a></li><li>${ic('globe')}<a href="#trang-chu">apecdental.com</a></li><li>${ic('clock')}<span>${esc(full(C.hours))}</span></li></ul>
      <p class="soc">${NET.slice(0, 2).map(([i, t, h]) => `<a class="${i}" href="${h}" target="_blank" rel="noopener" aria-label="${t}">${ic(i)}</a>`).join('')}${out(ZALO, 'Zalo', 'zalo')}${NET.slice(2).map(([i, t, h]) => `<a class="${i}" href="${h}" target="_blank" rel="noopener" aria-label="${t}">${ic(i)}</a>`).join('')}${WAYS.slice(2).map(([c, t, , , , h]) => h ? `<a class="${c}" href="${h}" target="_blank" rel="noopener" aria-label="${t}">${sign(c)}</a>` : `<button type="button" class="${c}" data-ways="${c}" aria-label="${t}">${sign(c)}</button>`).join('')}</p></div>
    <div><h2 class="hd2">Về nha khoa APEC</h2><p>${ABOUT}</p><h3>Danh mục nhanh</h3><ul class="quick">${quick.map(([h, t]) => `<li><a href="#${h}">${t}</a></li>`).join('')}</ul></div>
    <div><h2 class="hd2">Bản đồ chỉ đường</h2><div class="map"><iframe src="${MAP}" title="Google Maps" loading="lazy" referrerpolicy="no-referrer-when-downgrade" allowfullscreen></iframe></div><a class="route" href="${mapUrl()}" target="_blank" rel="noopener"><span>Mở chỉ đường trên Google Maps</span>${ic('out')}</a></div>
    <div><h2 class="hd2">Kết nối &amp; nhận ưu đãi</h2><div class="fan"><i><img src="logo.png" width="42" height="39" alt=""></i><p><b>${NAME}</b><span>14 Nguyễn Hữu Thọ · Đà Nẵng</span></p>${out(NET[0][2], ic('facebook') + '<span>Theo dõi Trang</span>', 'fb')}${out(ZALO, 'Zalo', 'za')}</div>
      <form class="news" id="news" novalidate><label class="sr" for="n-contact">Số điện thoại hoặc email</label><input id="n-contact" name="contact" maxlength="200" autocomplete="tel" placeholder="Nhập SĐT hoặc email nhận ưu đãi..." aria-describedby="n-err"><div class="hp" aria-hidden="true"><label for="n-web">Website</label><input id="n-web" name="website" tabindex="-1" autocomplete="off"></div>
      <p class="err" id="n-err" role="alert"></p><button type="submit">${ic('send')}<span>Đăng ký nhận tin</span></button><p class="agree"><span>Khi đăng ký, bạn đồng ý để APEC lưu liên hệ này và gửi tin ưu đãi. Bạn có thể ngừng nhận bất cứ lúc nào.</span> <a href="#chinh-sach">Chính sách bảo mật</a></p></form></div></div>
    <div class="end"><div class="w"><ul>${legal.map(([h, t]) => `<li><a href="#${h}">${t}</a></li>`).join('')}</ul><p>Copyright © 2026 <b>${NAME}</b> · <span>${esc(C.company)}</span>${C.tax_code ? ` · <span>Mã số thuế</span> ${esc(C.tax_code)}` : ''}${X.licence ? ` · <span>Giấy phép hoạt động</span> ${esc(X.licence)}` : ''}</p></div></div></footer>
    <nav class="fl" aria-label="Liên hệ">${touch('messenger', MESSENGER, ic('messenger'), 'Messenger')}${app(NEAR)}${app('wa')}${['zalo', 'kakao', 'line', 'wechat'].filter(c => c !== NEAR).map(c => app(c, ' far')).join('')}${C.chat ? `<button type="button" data-chat>${ic('chat')}<span>Chat</span></button>` : ''}${touch('ph', `tel:${tel()}`, ic('phone'), 'Gọi')}${touch('far', esc(mailUrl()), ic('mail'), 'Email')}${touch('far', mapUrl(), ic('pin'), 'Chỉ đường')}<button type="button" class="hot" data-dialog>${ic('cal')}<span>Đặt lịch</span></button></nav>
    <dialog id="dlg" aria-label="Đặt lịch hẹn"><button type="button" class="x" data-close aria-label="Đóng">×</button><div id="dform"></div></dialog><dialog id="ways" aria-label="Nhắn tin cho APEC"><button type="button" class="x" data-close aria-label="Đóng">×</button><div class="form"><h2>Nhắn tin cho APEC</h2>${ways()}</div></dialog><dialog id="tour" class="tourbox" aria-label="Tham quan phòng khám"></dialog>`
}
let timer
const toast = t => { $('toast').textContent = t; $('toast').hidden = false; clearTimeout(timer); timer = setTimeout(() => { $('toast').hidden = true }, 3500) }
const articles = () => { const g = document.querySelector('#atabs [aria-pressed=true]').dataset.g, q = $('find').value.trim().toLowerCase()
  $('alist').innerHTML = POSTS.filter(a => (!g || a.group === g) && `${w(a.title)} ${w(a.summary)}`.toLowerCase().includes(q)).map(post).join('') || '<p>Không tìm thấy bài viết phù hợp.</p>'; links($('alist')) }
// Mỗi liên kết giữ tên trang trong data-h; có máy chủ thì hiện địa chỉ thật (/dich-vu/implant).
const links = root => { for (const a of root.querySelectorAll('a[href^="#"]')) { const h = a.getAttribute('href').slice(1); if (h === 'view') continue; a.dataset.h = h; if (LIVE) a.setAttribute('href', path(h)) } }
// Trang chủ: đầu trang trong suốt nằm trên ảnh, cuộn xuống thì thành nền trắng.
const shade = () => document.body.classList.toggle('clear', document.body.classList.contains('home') && scrollY < 40)
addEventListener('scroll', shade, { passive: true })
const route = first => { if (first !== true) F.service = ''
  const h = here(), s = h.startsWith('dv-') && byId(h.slice(3)), b = h.startsWith('bv-') && POSTS.find(x => x.id === h.slice(3)), k = VIEW[h] ? h : b ? 'kien-thuc' : 'trang-chu'
  $('view').innerHTML = s ? detail(s) : b ? reading(b) : VIEW[k](); links($('view')); if (TR) translate($('view'))
  langs()
  for (const a of document.querySelectorAll('#nav>div>a')) a.toggleAttribute('aria-current', a.dataset.h === (s || ['tong-quat', 'tham-my'].includes(k) ? 'dich-vu' : k))
  document.body.classList.toggle('home', k === 'trang-chu' && !s); shade()
  document.querySelector('.menu').open = false
  for (const d of document.querySelectorAll('dialog[open]')) d.close()
  if (k === 'kien-thuc' && !s && !b) articles()
  if (first !== true) { document.title = k === 'trang-chu' && !s ? BRAND : `${$('view').querySelector('h1').textContent} | ${BRAND}`; scrollTo(0, 0) }
  times(); slide(0); greet(); work() }
// Ảnh khách không nằm trên GitHub: máy nào chưa chép ảnh thì ẩn ô đó thay vì hiện ảnh vỡ.
document.addEventListener('error', e => { const p = e.target.closest?.('.say .ph'); if (p) return p.remove(); const m = e.target.closest?.('.mo'); if (!m) return; const s = m.closest('section'); m.remove(); if (!s.querySelector('.mo')) s.remove() }, true)
addEventListener(LIVE ? 'popstate' : 'hashchange', () => { if (location.hash !== '#view') route() })
const go = h => { if (LIVE) { history.pushState(null, '', path(h)); route() } else location.hash = h }

// Giờ trống thật của dịch vụ và ngày đã chọn, từ lịch của phòng khám. Dịch vụ chưa đặt được thì hỏi buổi mong muốn.
let asked = 0
const times = async () => {
  const boxes = document.querySelectorAll('[data-k=time]'), n = ++asked, fill = t => boxes.forEach(b => { b.innerHTML = t }); F.time = ''
  const wish = '<option value="">Chọn buổi mong muốn</option>' + WISH
  if (!(LIVE && F.day && C.bookable.includes(F.service))) return fill(wish)
  fill('<option value="">Đang tìm giờ trống…</option>')
  try {
    const r = await fetch(`${API}/slots?service=${F.service}&day=${F.day}`), j = await r.json()
    if (n !== asked) return
    if (!r.ok) throw 0
    fill(j.slots.length ? '<option value="">Chọn giờ trống</option>' + j.slots.map(s => `<option value="${s.start_at}">${s.time}</option>`).join('') : '<option value="">Hết giờ trống, chọn ngày khác hoặc buổi</option>' + WISH)
  } catch { if (n === asked) fill(wish) } }

document.addEventListener('click', e => {
  const lg = document.querySelector('.lg'); if (lg?.open && !e.target.closest('.lg')) lg.open = false
  const on = q => e.target.closest(q)
  const sl = on('[data-slide]'); if (sl) slide(sl.dataset.slide === 'next' ? at + 1 : +sl.dataset.slide)
  const st = on('[data-step]'); if (st) return step(+st.dataset.step)
  const ha = on('[data-halt]'); if (ha) { const h = $('pr').classList.toggle('halt'); ha.innerHTML = ic(h ? 'play' : 'pause'); return ha.setAttribute('aria-label', h ? 'Chạy tiếp' : 'Tạm dừng') }
  const ap = on('[data-app]'); if (ap) glide(aim + +ap.dataset.app)
  const cd = on('[data-card]'); if (cd && +cd.dataset.card !== turn(aim)) return glide(aim + far(+cd.dataset.card, aim))
  if (on('#hp')) { rest = !rest; slide(at) }
  const tr = on('[data-tour]'); if (tr) visit(+tr.dataset.tour)
  if (on('[data-video]')) { $('tour').innerHTML = `<button type="button" class="x" data-close aria-label="Đóng">×</button><video src="${esc(VIDEO.file)}" poster="${esc(VIDEO.poster || '')}" controls autoplay muted playsinline></video>`; $('tour').showModal() }
  const sh = on('[data-shot]'); if (sh) { const g = sh.closest('.spon').querySelector('.big'); g.src = sh.dataset.shot; g.style.objectPosition = sh.dataset.keep; for (const b of sh.parentNode.children) b.setAttribute('aria-pressed', b === sh) }
  const dl = on('[data-dialog]'); if (dl) { F.service = dl.dataset.dialog || (here().startsWith('dv-') ? here().slice(3) : ''); $('dform').innerHTML = form('Đặt lịch hẹn', 'Chọn dịch vụ và ngày để xem giờ còn trống.', 'd'); links($('dform')); times(); $('dlg').showModal() }
  const wy = on('[data-ways]'); if (wy) { $('ways').querySelectorAll('.way').forEach(x => { x.hidden = !x.querySelector(`.${wy.dataset.ways}`) }); $('ways').showModal() }
  const cp = on('[data-copy]'); if (cp) { const v = cp.dataset.copy, was = cp.dataset.was ||= cp.textContent, say = ok => { cp.textContent = ok ? 'Đã sao chép' : v; setTimeout(() => { cp.textContent = was }, ok ? 2000 : 8000) }; 
    // Trình duyệt trong Facebook, Zalo... có thể chặn clipboard: thử cách cũ, không được nữa thì hiện số ngay trên nút để khách tự chép.
    const old = () => { const x = document.createElement('textarea'); x.value = v; x.readOnly = true; x.style.cssText = 'position:fixed;opacity:0'; cp.after(x); x.select(); let ok = false; try { ok = document.execCommand('copy') } catch { /* bị chặn */ } x.remove(); cp.focus(); say(ok) }
    navigator.clipboard ? navigator.clipboard.writeText(v).then(() => say(true), old) : old() }
  if (on('[data-close]') || e.target.tagName === 'DIALOG') e.target.closest('dialog').close()
  if (on('[data-chat]')) { if (self.SpaWebchat) SpaWebchat.open(); else toast('Khung chat chưa sẵn sàng, vui lòng gọi điện.') }
  const a = on('a[data-h]'); if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); if (a.dataset.h === here()) { document.querySelector('.menu').open = false; scrollTo(0, 0) } else go(a.dataset.h); if (a.id === 'find0') $('find')?.focus() }
  const t = on('#atabs button'); if (t) { for (const b of t.parentNode.children) b.setAttribute('aria-pressed', b === t); articles() } })
document.addEventListener('input', e => { const t = e.target
  if (t.dataset.k) { F[t.dataset.k] = t.type === 'checkbox' ? (t.checked ? '1' : '') : t.value; if (['service', 'day'].includes(t.dataset.k)) times() }
  if (t.id === 'find') articles()
  if (t.closest('.ba')) t.parentNode.style.setProperty('--x', t.value + '%') })
const thanks = (box, booked) => {
  const s = byId(F.service), when = booked ? new Date(booked).toLocaleString(LOCALE, { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', weekday: 'long', day: 'numeric', month: 'numeric' }) : [(d => d && (d[2] || d[1]))(days().find(d => d[0] === F.day)), F.time.includes('T') ? '' : w(F.time)].filter(Boolean).join(', ')
  box.innerHTML = `<div class="ok" role="status" tabindex="-1">${ic('check')}<h3>${booked ? 'Đã giữ giờ hẹn cho bạn' : 'Đã nhận yêu cầu của bạn'}</h3><p>${esc(F.name.trim())}, ${w(s ? s.name : 'khám và tư vấn')}${when ? ', ' + when : ''}.</p><p>APEC sẽ gọi lại để xác nhận.</p>${LIVE ? '' : '<p class="fine">Đây là bản xem trước: thông tin chưa được gửi hay lưu lại.</p>'}</div>`
  box.firstChild.focus(); for (const k in F) F[k] = ''; key = newKey(); opened = Date.now() }
// Đăng ký nhận tin ở cuối trang: số điện thoại hoặc email vào thẳng CRM, bộ phận chăm sóc nhận thông báo.
let newsKey = newKey()
const news = async f => { const v = f.contact.value.trim(), b = f.querySelector('button'), err = t => { $('n-err').textContent = t; f.contact.setAttribute('aria-invalid', !!t); if (t) f.contact.focus() }
  if (b.disabled) return
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v) && !PHONE.test(digits(v))) return err('Nhập số điện thoại hoặc email đúng')
  err('')
  const done = () => { f.innerHTML = `<p class="got" role="status" tabindex="-1">${ic('check')}<span>${LIVE ? 'Đã đăng ký. Cảm ơn bạn đã quan tâm đến APEC.' : 'Đây là bản xem trước: thông tin chưa được gửi hay lưu lại.'}</span></p>`; f.firstChild.focus() }
  if (!LIVE) return done()
  b.disabled = true
  try {
    const r = await fetch(`${API}/subscribe`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ submission_key: newsKey, language: LANG, contact: v, website: f.website.value || null, elapsed_seconds: Math.round((Date.now() - opened) / 1000), page: location.pathname }) })
    if (r.ok) return done()
    err(r.status === 429 ? 'Bạn đã gửi nhiều lần, vui lòng chờ ít phút.' : r.status === 422 || r.status === 400 ? 'Nhập số điện thoại hoặc email đúng' : 'Chưa gửi được, vui lòng thử lại hoặc gọi điện.')
  } catch { err('Mất kết nối, thông tin vẫn còn trên trang. Vui lòng thử lại.') } finally { b.disabled = false } }
document.addEventListener('submit', async e => { e.preventDefault()
  if (e.target.id === 'news') return news(e.target)
  const box = e.target.closest('[data-form]'), btn = box.querySelector('[type=submit]')
  if (btn.disabled) return
  const say = bad => { for (const k of ['name', 'phone', 'time', 'ok']) { box.querySelector(`[data-e=${k}]`).textContent = bad[k] || ''; box.querySelector(`[data-k=${k}]`).setAttribute('aria-invalid', !!bad[k]) }
    const x = Object.keys(bad).find(k => bad[k]); if (x) box.querySelector(`[data-k=${x}]`).focus(); return !!x }
  if (say({ name: F.name.trim().length > 1 ? '' : 'Nhập họ và tên', phone: PHONE.test(digits(F.phone)) ? '' : 'Nhập số điện thoại 10 chữ số', ok: F.ok ? '' : 'Cần bạn đồng ý để APEC liên hệ lại' })) return
  if (!LIVE) return thanks(box)
  const slot = F.time.includes('T') ? F.time : null, q = new URLSearchParams(location.search), label = btn.innerHTML
  btn.disabled = true; btn.textContent = 'Đang gửi…'
  try {
    const r = await fetch(`${API}/requests`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      submission_key: key, language: LANG, full_name: F.name, phone: F.phone, consent: true, service: F.service || null, interest: byId(F.service)?.name || null, start_at: slot,
      wish: slot ? null : [days().find(d => d[0] === F.day)?.[1], F.time].filter(Boolean).join(', ') || null, message: F.note || null, website: box.querySelector('[name=website]').value || null,
      elapsed_seconds: Math.round((Date.now() - opened) / 1000), page: location.pathname, utm_source: q.get('utm_source'), utm_campaign: q.get('utm_campaign') }) })
    const j = await r.json()
    if (r.ok) return thanks(box, j.booked ? j.start_at : null)
    if (j.error?.code === 'slot_taken') { await times(); return say({ time: 'Giờ này vừa có người đặt, vui lòng chọn giờ khác' }) }
    const f = j.error?.details?.fields
    if (f) return say({ name: f.full_name ? 'Kiểm tra lại họ và tên' : '', phone: f.phone ? 'Số điện thoại chưa đúng' : '', ok: f.consent ? 'Cần bạn đồng ý để APEC liên hệ lại' : '' })
    toast(r.status === 429 ? 'Bạn đã gửi nhiều lần, vui lòng chờ ít phút.' : 'Chưa gửi được, vui lòng thử lại hoặc gọi điện.')
  } catch { toast('Mất kết nối, thông tin vẫn còn trên trang. Vui lòng thử lại.') } finally { btn.disabled = false; if (btn.isConnected) btn.innerHTML = label } })
const start = async () => {
  if (LIVE) try {
    const j = await (await fetch(`${API}/info?lang=${LANG}`, { signal: AbortSignal.timeout(4000) })).json()
    for (const k in C) if (j[k]) C[k] = j[k]
    if (C.chat) { const c = document.createElement('script'); c.src = '/api/v1/public/webchat/widget.js'; c.dataset.widget = C.chat; c.dataset.launcher = 'none'; if (TR) c.dataset.lang = 'en'; document.body.append(c) }
  } catch { /* trang vẫn dùng được với thông tin có sẵn */ }
  if (TR) C.phone = C.phone.replace(/^0/, '+84 ')
  frame(); links(document.body); route(true) }
if (TR) {
  // Chữ ngôn ngữ khác ghi kèm trong noi-dung.js: { role: "Chỉnh nha", role_en: "Orthodontics", role_ko: "교정" }
  for (const o of [X.offer || {}, ...['hero', 'doctors', 'results', 'feedback', 'moments', 'sponsors'].flatMap(list)]) for (const k in o) if (typeof o[`${k}_${LANG}`] === 'string') TR.words[String(o[k]).trim()] = o[`${k}_${LANG}`]
  translate(document.body)
  new MutationObserver(all => { for (const m of all) if (m.type === 'childList') m.addedNodes.forEach(translate); else put(m.target) })
    .observe(document.body, { subtree: true, childList: true, characterData: true, attributeFilter: ATTR })
}
start()
}
