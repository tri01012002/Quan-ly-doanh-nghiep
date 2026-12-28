{
// Website APEC: nền trắng, xanh dương và xanh navy, tiêu đề chữ có chân. Đường dẫn, form và chat dùng chung cách làm với
// websites/danama-v2/app.js. Nội dung dịch vụ, bài viết ở websites/shared; phần phòng khám tự điền ở noi-dung.js.
const $ = id => document.getElementById(id)
const P = { 'rang-su': "photos/rang-su.jpg", veneer: "photos/veneer.jpg", 'nieng-rang': "photos/nieng-rang.jpg", implant: "photos/implant.jpg", 'tay-trang': "photos/tay-trang.jpg", 'tong-quat': "photos/tong-quat.jpg",
  sanh: "photos/sanh.jpg", phong: "photos/phong-dieu-tri.jpg", cho: "photos/phong-cho.jpg", 'bac-si': "photos/bac-si.jpg", 'tu-van': "photos/tu-van.jpg", tru: "photos/tru-implant.jpg", su: "photos/su-doi.jpg",
  ct: "photos/may-ct.jpg", itero: "photos/may-itero.jpg", piezo: "photos/may-piezotome.jpg", xq: "photos/may-x-quang.jpg", ghe: "photos/may-ghe.jpg" }
Object.assign(P, { 'noi-nha': P.ghe, 'rang-khon': P.xq, 'thao-lap': P.cho, 'dinh-da': P.veneer })
const MACHINES = [P.ct, P.itero, P.piezo, P.xq, P.ghe]
const ICON = {
  phone: 'M22 16.9v3a2 2 0 0 1-2.2 2A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z',
  pin: 'M12 22s7-6.5 7-12a7 7 0 0 0-14 0c0 5.5 7 12 7 12zM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z', clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2', cal: 'M4 5h16v16H4zM4 10h16M8 3v4M16 3v4M9 15l2 2 4-4',
  users: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-6 7-6s7 2 7 6M16 3.5a4 4 0 0 1 0 7.5M18.5 15.5c2 .8 3.5 2.5 3.5 5.5', go: 'M5 12h14M13 6l6 6-6 6', check: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12l3 3 5-6',
  shield: 'M12 22s8-3.5 8-10V5l-8-3-8 3v7c0 6.5 8 10 8 10zM8.5 12l2.5 2.5 4.5-5', heart: 'M12 20.5S3 15 3 8.8A4.8 4.8 0 0 1 12 6.5a4.8 4.8 0 0 1 9 2.3C21 15 12 20.5 12 20.5z',
  tooth: 'M7 3C4 3 3 6 4 9.5c.7 2.5 1.5 3.5 2 7C6.3 19 7 21 8.3 21c1.9 0 1.3-6 3.7-6s1.8 6 3.7 6c1.3 0 2-2 2.3-4.5.5-3.5 1.3-4.5 2-7C21 6 20 3 17 3c-2 0-3 1.2-5 1.2S9 3 7 3z', screen: 'M3 4h18v12H3zM8 21h8M12 16v5M7 11l3-3 2 2 4-4',
  photo: 'M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 5M15.5 9.500v.1',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-5-5', play: 'M8 5l11 7-11 7z', pause: 'M8 5v14M16 5v14', chat: 'M4 4h16v12H10l-6 5z', prev: 'M14 6l-6 6 6 6', next: 'M10 6l6 6-6 6', plus: 'M12 5v14M5 12h14', mail: 'M3 5h18v14H3zM3 7l9 6 9-6', both: 'M9 6l-6 6 6 6M15 6l6 6-6 6',
  facebook: 'M14 22v-8h3l.5-4H14V7.5c0-1.2.4-2 2-2h1.8V2.2C17.4 2.1 16.4 2 15.2 2 12.6 2 11 3.6 11 6.9V10H8v4h3v8', tiktok: 'M14 3v11.5a4 4 0 1 1-4-4M14 3c.3 3 2.200 5 5 5.200', youtube: 'M3 6h18v12H3zM10 9.500l5 2.500-5 2.500z' }
const ic = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`)
const pic = (id, alt = '', at = '') => P[id] ? `<img class="pic" src="${P[id]}" alt="${alt}"${at ? ` style="object-position:${at}"` : ''} loading="lazy">` : art(id, alt).replace('class="art"', 'class="pic"')
// LIVE: máy chủ (spa/website.py) đứng sau. Mở như tệp xem trước thì form chỉ mô phỏng và địa chỉ dùng #.
const LIVE = document.documentElement.hasAttribute('data-live'), API = '/api/v1/site', BRAND = 'Nha Khoa Quốc Tế APEC'
const STILL = matchMedia('(prefers-reduced-motion:reduce)').matches
// Thông tin chung lấy từ website APEC cũ; điền ở Cấu hình của CRM thì trang dùng theo CRM.
const C = { phone: '076 546 8899', address: '14 Nguyễn Hữu Thọ, phường Hòa Cường, Đà Nẵng', hours: '7:30 đến 17:30, tất cả các ngày', email: 'nhakhoaquocteapec@gmail.com', company: 'Công ty TNHH Thành Long Holdings', tax_code: '', bookable: [], days_ahead: 14, chat: null, policy: null }
const NET = [['facebook', 'Facebook', 'https://www.facebook.com/nhakhoaapec/'], ['tiktok', 'TikTok', 'https://www.tiktok.com/@nhakhoaapec'], ['youtube', 'YouTube', 'https://www.youtube.com/@nhakhoaapec']]
const ZALO = 'https://zalo.me/0765468899'
const X = typeof CONTENT === 'object' ? CONTENT : {}, list = k => Array.isArray(X[k]) ? X[k].filter(Boolean) : []
const tel = () => C.phone.replace(/[^\d+]/g, '')
const mapUrl = () => 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(`${BRAND} ${C.address}`)
const path = h => '/' + (h === 'trang-chu' ? '' : h.replace(/^dv-/, 'dich-vu/').replace(/^bv-/, 'kien-thuc/'))
const here = () => (LIVE ? location.pathname.replace(/^\/|\/$/g, '').replace(/^dich-vu\//, 'dv-').replace(/^kien-thuc\//, 'bv-') : location.hash.slice(1)) || 'trang-chu'

const book = (t = 'Đặt lịch hẹn', c = '', id = '') => `<button type="button" class="btn ${c}" data-dialog="${id}">${t}${ic('go')}</button>`
const more = (h, t = 'Xem tất cả') => `<a class="link" href="#${h}">${t}${ic('go')}</a>`
const head = (t, p = '', right = '') => `<div class="row"><div><h2>${t}</h2>${p ? `<p>${p}</p>` : ''}</div>${right}</div>`
const GO = `<span class="go">${ic('go')}</span>`
const card = (s, line) => `<a class="cd" href="#dv-${s.id}">${pic(s.id, s.name)}<div><h3>${s.name}</h3><p>${line || s.text}</p></div>${GO}</a>`
const post = a => `<a class="cd" href="#bv-${a.id}">${pic(a.pic, '')}<div><small>${a.group}</small><h3>${a.title}</h3><p>${a.min} phút đọc</p></div>${GO}</a>`
const checks = a => `<ul class="fit">${a.map(x => `<li>${ic('check')}<span>${x}</span></li>`).join('')}</ul>`
const order = a => `<ol class="ord">${a.map(([t, d]) => `<li><h3>${t}</h3><p>${d}</p></li>`).join('')}</ol>`
const crumb = (...a) => `<nav class="crumb" aria-label="Đường dẫn"><a href="#trang-chu">Trang chủ</a>${a.map(([t, h]) => `<span aria-hidden="true">/</span>${h ? `<a href="#${h}">${t}</a>` : `<b>${t}</b>`}`).join('')}</nav>`
const sub = (c, h, p = '', photo = 'phong') => `<section class="sub"><img src="${P[photo]}" alt=""><div class="w">${crumb([c])}<h1>${h}</h1>${p ? `<p class="lead">${p}</p>` : ''}</div></section>`

const F = { name: '', phone: '', service: '', day: '', time: '', note: '', ok: '' }
const newKey = () => self.crypto?.randomUUID ? crypto.randomUUID() : Date.now() + Math.random().toString(16).slice(2)
let opened = Date.now(), key = newKey()
const days = () => [...Array(C.days_ahead)].map((_, i) => { const d = new Date(); d.setDate(d.getDate() + i + 1); return [`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`, `${['Chủ nhật', 'Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7'][d.getDay()]}, ${d.getDate()}/${d.getMonth() + 1}`] })
const WISH = ['Buổi sáng', 'Buổi chiều'].map(t => `<option value="${t}">${t}</option>`).join('')
const opt = (v, t, k) => `<option value="${v}"${F[k] === v ? ' selected' : ''}>${t}</option>`
const form = (title, text, p = 'f') => `<div class="form" data-form><h2>${title}</h2><p>${text}</p><form novalidate>
  <div class="fld"><label for="${p}-name">Họ và tên</label><input id="${p}-name" data-k="name" autocomplete="name" maxlength="120" value="${esc(F.name)}"><p class="err" data-e="name" role="alert"></p></div>
  <div class="fld"><label for="${p}-phone">Số điện thoại</label><input id="${p}-phone" data-k="phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="20" value="${esc(F.phone)}"><p class="err" data-e="phone" role="alert"></p></div>
  <div class="fld full"><label for="${p}-service">Dịch vụ</label><select id="${p}-service" data-k="service"><option value="">Khám và tư vấn, chưa rõ dịch vụ</option>${SERVICES.map(s => opt(s.id, s.name, 'service')).join('')}${opt('khac', 'Tư vấn dịch vụ khác', 'service')}</select></div>
  <div class="fld"><label for="${p}-day">Ngày đến khám</label><select id="${p}-day" data-k="day"><option value="">Chọn ngày</option>${days().map(([v, t]) => opt(v, t, 'day')).join('')}</select></div>
  <div class="fld"><label for="${p}-time">Giờ đến khám</label><select id="${p}-time" data-k="time"><option value="">Chọn buổi mong muốn</option>${WISH}</select><p class="err" data-e="time" role="alert"></p></div>
  <div class="fld full"><label for="${p}-note">Ghi chú (không bắt buộc)</label><textarea id="${p}-note" data-k="note" rows="2" maxlength="500">${esc(F.note)}</textarea></div>
  <div class="hp" aria-hidden="true"><label for="${p}-web">Website</label><input id="${p}-web" name="website" tabindex="-1" autocomplete="off"></div>
  <div class="full"><label class="check"><input type="checkbox" id="${p}-ok" data-k="ok"${F.ok ? ' checked' : ''}><span>Tôi đồng ý để APEC lưu thông tin này để liên hệ, theo <a href="#chinh-sach">chính sách dữ liệu</a>.</span></label><p class="err" data-e="ok" role="alert"></p></div>
  <div class="full send"><button class="btn" type="submit">Gửi yêu cầu đặt lịch${ic('go')}</button><p class="fine">APEC sẽ gọi lại để xác nhận giờ hẹn.</p></div></form></div>`
const booking = () => `<section class="sec" id="dat-lich"><div class="w"><div class="bk"><img src="${P['tu-van']}" alt="Bác sĩ APEC tư vấn cho khách" loading="lazy">${form('Đặt lịch hẹn', 'Để lại thông tin, đội ngũ APEC sẽ liên hệ lại với bạn.')}</div></div></section>`

// ------------------------------------------------------------ trang chủ
const SLIDES = list('hero').filter(h => h.photo)
let at = 0, rest = STILL, since = Date.now()
const two = n => String(n).padStart(2, '0')
const hero = () => `<section class="hero"><div class="w"><div class="tx"><p class="eye">Nha khoa tại Đà Nẵng</p><h1>Kiến tạo nụ cười, <em>nâng tầm cuộc sống</em></h1>
  <p class="lead">Thăm khám kỹ, tư vấn rõ ràng và chọn phương án phù hợp với tình trạng răng miệng của bạn.</p>
  <div class="do">${book()}${watch(0, 'tour')}<i>${ic(VIDEO ? 'play' : 'photo')}</i>${VIDEO ? 'Xem video giới thiệu' : 'Tham quan phòng khám'}</button></div>
  <a class="call" href="tel:${tel()}"><i>${ic('phone')}</i><span><b>${esc(C.phone)}</b><small>Điện thoại và Zalo</small></span></a></div>
  ${SLIDES.length ? `<div class="stage" id="stage" role="group" aria-roledescription="carousel" aria-label="Hình ảnh APEC">${SLIDES.map((h, i) => `<img src="${esc(h.photo)}" alt="${esc(h.title || '')}"${h.focus ? ` style="object-position:${esc(h.focus)}"` : ''} class="${i ? '' : 'on'}">`).join('')}</div>
  <div class="rail"><p><b id="hn">01</b><span>/ ${two(SLIDES.length)}</span></p>${SLIDES.map((h, i) => `<button type="button" class="th" data-slide="${i}" aria-label="Ảnh ${i + 1}: ${esc(h.title || '')}"><img src="${esc(h.photo)}" alt="" style="object-position:${esc(h.focus || '50% 50%')}"></button>`).join('')}<button type="button" class="ps" id="hp"></button></div>
  <div class="note1"><i>${ic('tooth')}</i><p id="ht"></p><button type="button" class="nx" data-slide="next" aria-label="Ảnh kế tiếp">${ic('go')}</button></div>` : ''}</div></section>`
const slide = n => { if (!$('stage')) return; at = (n + SLIDES.length) % SLIDES.length; since = Date.now()
  ;[...$('stage').children].forEach((x, i) => x.classList.toggle('on', i === at)); $('hn').textContent = two(at + 1)
  document.querySelectorAll('.th').forEach((x, i) => x.toggleAttribute('aria-current', i === at))
  $('ht').innerHTML = `<b>${esc(SLIDES[at].title || '')}</b><span>${esc(SLIDES[at].text || '')}</span>`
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
const moments = () => MOMENTS.length ? `<section class="sec"><div class="w">${head('Khách hàng tại APEC', 'Hình ảnh thực tế tại phòng khám.')}<div class="g3">${MOMENTS.map(m => `<figure class="mo"><img src="${esc(m.photo)}" alt="${esc(m.text || 'Khách hàng tại APEC')}" loading="lazy">${m.text ? `<figcaption>${esc(m.text)}</figcaption>` : ''}</figure>`).join('')}</div></div></section>` : ''
const sponsors = () => { const a = list('sponsors').filter(o => o.name && o.photos?.length)
  return a.length ? `<section class="sec" id="tai-tro"><div class="w">${head('Đồng hành cùng cộng đồng', 'Những chương trình APEC góp mặt và tài trợ.')}${a.map(o => `<div class="spon"><img class="big" src="${esc(o.photos[0])}" alt="${esc(o.name)}" loading="lazy"><div class="inf"><span>${esc(o.role || 'Tài trợ')}</span><h3>${esc(o.name)}</h3><p>${esc(o.text || '')}</p>${o.date ? `<small>${esc(o.date)}</small>` : ''}</div>${o.photos.length > 1 ? `<div class="ths">${o.photos.map((p, i) => `<button type="button" data-shot="${esc(p)}" aria-label="Ảnh ${i + 1}, ${esc(o.name)}" aria-pressed="${!i}"><img src="${esc(p)}" alt="" loading="lazy"></button>`).join('')}</div>` : ''}</div>`).join('')}</div></section>` : '' }
const RESULTS = list('results').filter(r => r.before && r.after), SAID = list('feedback').filter(q => q.text)
const results = (n, link = true) => RESULTS.length ? `<section class="sec"><div class="w">${head('Kết quả thực tế', 'Kéo thanh ở giữa để xem trước và sau điều trị.', link ? more('cam-nhan') : '')}<div class="g3">${RESULTS.slice(0, n).map(compare).join('')}</div><p class="fine">Kết quả khác nhau tùy tình trạng răng miệng của mỗi người.</p></div></section>` : ''
const STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.6l2.9 6 6.5.9-4.7 4.6 1.1 6.5-5.8-3.1-5.8 3.1 1.1-6.5L2.6 9.500l6.500-.9z"/></svg>'
const said = (n, link = true) => SAID.length ? `<section class="sec"><div class="w">${head('Khách hàng nói về APEC', '', link ? more('cam-nhan') : '')}<div class="g3">${SAID.slice(0, n).map(q => `<figure class="tile say">${q.stars ? `<div class="st" role="img" aria-label="${+q.stars} trên 5 sao">${STAR.repeat(Math.max(0, Math.min(5, +q.stars || 0)))}</div>` : ''}<blockquote>${esc(q.text)}</blockquote><figcaption>${q.photo ? `<img src="${esc(q.photo)}" alt="">` : ''}<span><b>${esc(q.name || 'Khách hàng')}</b><small>${esc(q.service || '')}</small></span></figcaption></figure>`).join('')}</div></div></section>` : ''
const tech = () => `<section class="sec"><div class="w">${head('Công nghệ tại APEC', 'Giúp bác sĩ thấy rõ hơn và bạn thoải mái hơn.', more('cong-nghe'))}<div class="g3">${[0, 1, 2].map(i => `<a class="shot" href="#cong-nghe"><img src="${MACHINES[i]}" alt="" loading="lazy"><span><b>${TECH[i][0]}</b>${TECH[i][1]}</span></a>`).join('')}</div></div></section>`
const care = () => `<section class="w"><div class="care"><img src="${P['nieng-rang']}" alt="" loading="lazy"><div><h2>Chăm sóc đúng cách, bắt đầu từ hiểu đúng</h2><p>Hướng dẫn ngắn về răng sứ, Implant, niềng răng và vệ sinh răng miệng hằng ngày.</p><a class="btn" href="#kien-thuc">Đọc kiến thức nha khoa${ic('go')}</a></div></div></section>`
const faq = () => `<section class="sec"><div class="w">${head('Câu hỏi thường gặp', 'Giải đáp nhanh trước khi bạn đến khám.')}<div class="faq">${FAQ.map(([q, a]) => `<details><summary>${q}${ic('plus')}</summary><p>${a}</p></details>`).join('')}</div></div></section>`

const S = id => byId(id), GEN = ['tong-quat', 'noi-nha', 'rang-khon', 'thao-lap'], AES = ['rang-su', 'veneer', 'nieng-rang', 'implant', 'tay-trang', 'dinh-da']
const POINTS = [['Khảo sát mật độ xương hàm, dây thần kinh và xoang hàm', 'Hỗ trợ lập kế hoạch cấy ghép Implant và nhổ răng khôn', 'Hỗ trợ đánh giá răng ngầm và bệnh lý vùng chóp'], ['Quét toàn hàm trong vài phút, không cần vật liệu lấy dấu', 'Dùng cho khay niềng trong suốt, răng sứ và Veneer', 'Xem hướng dịch chuyển răng ngay trên màn hình'], ['Tác động lên mô cứng, hạn chế ảnh hưởng mô mềm', 'Giúp giảm chảy máu và sưng sau tiểu phẫu', 'Hỗ trợ quá trình lành thương'], ['Hiển thị hình ảnh chỉ sau vài giây chụp', 'Liều tia X ở mức thấp', 'Hỗ trợ phát hiện sâu kẽ, viêm quanh chóp và theo dõi điều trị'], ['Nệm ghế nâng đỡ tư thế trong những ca điều trị kéo dài', 'Đèn chiếu không hắt bóng, tay khoan giảm rung', 'Bố trí trong phòng điều trị riêng']]
const group = (t, d, ids, photo) => sub(t, t, d, photo) + `<section class="sec"><div class="w g3">${ids.map(id => card(S(id))).join('')}</div></section>${booking()}`
const VIEW = {
  'trang-chu': () => `${hero()}${perks()}${about()}
    <section class="sec"><div class="w">${head('Dịch vụ của APEC', 'Chăm sóc nha khoa toàn diện cho cả gia đình.', more('dich-vu'))}<div class="g4">${[['tong-quat', 'Khám, lấy cao răng và điều trị các bệnh răng miệng thường gặp.'], ['rang-su', 'Khôi phục hình dáng và màu sắc răng bằng vật liệu sứ.'], ['nieng-rang', 'Mắc cài hoặc khay trong suốt cho răng đều và khớp cắn đúng.'], ['implant', 'Phục hồi răng đã mất mà không mài răng bên cạnh.']].map(([id, t]) => card(S(id), t)).join('')}</div></div></section>${strip()}
    <section class="sec"><div class="w">${head('Vì sao chọn APEC', 'Chuyên môn, công nghệ và sự tận tâm trong từng lần khám.', more('gioi-thieu', 'Về chúng tôi'))}${why()}</div></section>
    <section class="sec"><div class="w">${head('Đội ngũ bác sĩ', 'Người trực tiếp khám và đồng hành cùng bạn.', list('doctors').length ? more('gioi-thieu') : '')}${doctors()}</div></section>${offer()}
    <section class="sec"><div class="w">${head('Dịch vụ khác tại APEC', 'Xem thời gian và cách thực hiện của từng dịch vụ.', more('dich-vu'))}<div class="g4">${[['veneer', S('veneer').time], ['tay-trang', S('tay-trang').time], ['noi-nha', 'Trám răng cùng màu, giữ răng thật tối đa'], ['rang-khon', 'Tiểu phẫu dựa trên phim X-quang']].map(([id, t]) => card(S(id), t)).join('')}</div></div></section>
    ${results(3)}${moments()}${tech()}${said(3)}${sponsors()}${booking()}${care()}${faq()}`,
  'tong-quat': () => group('Nha khoa tổng quát', 'Khám, phòng ngừa và điều trị bệnh lý răng miệng.', GEN, 'ghe'),
  'tham-my': () => group('Nha khoa thẩm mỹ', 'Phục hình, chỉnh nha và cải thiện thẩm mỹ nụ cười.', AES, 'sanh'),
  'gioi-thieu': () => sub('Giới thiệu', 'Chăm sóc tận tâm, kiến tạo nụ cười', `${BRAND} ở ${esc(C.address)}, chăm sóc sức khỏe răng miệng, phục hình và thẩm mỹ nha khoa.`, 'sanh') + about().replace(/<a class="btn"[\s\S]*?<\/a>/, '') +
    `<section class="sec"><div class="w g2"><div class="tile"><h3>Tầm nhìn</h3><p>Trở thành địa chỉ nha khoa đáng tin cậy tại Đà Nẵng nhờ chất lượng chuyên môn, sự minh bạch và trải nghiệm chăm sóc chu đáo.</p></div><div class="tile"><h3>Sứ mệnh</h3><p>Đồng hành cùng khách hàng bảo vệ sức khỏe răng miệng, cải thiện ăn nhai và gìn giữ nụ cười tự tin.</p></div></div></section>
    <section class="sec"><div class="w">${head('Giá trị cốt lõi', 'Nền tảng phục vụ tại APEC.')}<div class="g4">${VALUES.map(([t, d], i) => `<div class="tile">${ic(['tooth', 'heart', 'check', 'screen'][i])}<h3>${t}</h3><p>${d}</p></div>`).join('')}</div></div></section>
    <section class="sec"><div class="w">${head('Đội ngũ bác sĩ', 'Người trực tiếp khám và đồng hành cùng bạn.')}${doctors()}</div></section>
    <section class="sec"><div class="w">${head('Không gian phòng khám', 'Bấm vào ảnh để xem lớn.')}<div class="g3">${TOUR.slice(0, 3).map(([src, t], i) => `<button type="button" class="shot" data-tour="${i}"><img src="${src}" alt="" loading="lazy"><span><b>${t}</b></span></button>`).join('')}</div></div></section>${sponsors()}${booking()}`,
  'dich-vu': () => sub('Dịch vụ', 'Giải pháp nha khoa toàn diện', 'Mỗi phương án được tư vấn theo tình trạng răng miệng và nhu cầu thực tế của bạn.', 'phong') + `<section class="sec"><div class="w g3">${SERVICES.filter(s => s.steps).map(s => card(s)).join('')}</div></section><section class="sec"><div class="w">${head('Dịch vụ chuyên sâu khác')}<div class="g4">${SERVICES.filter(s => !s.steps).map(s => card(s)).join('')}</div></div></section>${booking()}`,
  'cong-nghe': () => sub('Công nghệ', 'Công nghệ nha khoa tại APEC', 'Năm công nghệ đang dùng để chẩn đoán và điều trị.', 'ct') + `<section class="sec"><div class="w">${TECH.map(([t, o, d], i) => `<div class="mach"><img src="${MACHINES[i]}" alt="${t}" loading="lazy"><div><h2>${t}</h2><p>Xuất xứ ${o}. ${d}</p>${checks(POINTS[i])}</div></div>`).join('')}</div></section>
    <section class="sec"><div class="w">${head('Quy trình vô trùng khép kín', 'Áp dụng cho từng bộ dụng cụ.')}<ol class="g4 num">${STERILE.map(([t, d]) => `<li class="tile"><h3>${t}</h3><p>${d}</p></li>`).join('')}</ol></div></section>${booking()}`,
  'cam-nhan': () => sub('Cảm nhận', 'Cảm nhận khách hàng', RESULTS.length || SAID.length || MOMENTS.length ? 'Hình ảnh và chia sẻ của khách tại APEC.' : 'APEC đang xin phép khách hàng để đăng cảm nhận và hình ảnh điều trị. Trong lúc chờ, mời bạn xem các chia sẻ trên Facebook.', 'cho') + results(99, false) + moments() + said(99, false) + (RESULTS.length || SAID.length || MOMENTS.length ? '' : `<section class="sec"><div class="w"><a class="btn" href="${NET[0][2]}" target="_blank" rel="noopener">Xem Facebook của APEC${ic('go')}</a></div></section>`) + booking(),
  'kien-thuc': () => sub('Kiến thức', 'Kiến thức nha khoa', 'Các vấn đề răng miệng thường gặp và cách chăm sóc.', 'tong-quat') +
    `<section class="sec"><div class="w"><div class="tools"><div class="tabs" id="atabs" role="group" aria-label="Chủ đề">${['Tất cả', ...new Set(POSTS.map(a => a.group))].map((g, i) => `<button type="button" data-g="${i ? g : ''}" aria-pressed="${!i}">${g}</button>`).join('')}</div><label class="sr" for="find">Tìm bài viết</label><input id="find" type="search" placeholder="Tìm bài viết"></div><div class="g3" id="alist"></div></div></section>`,
  'chinh-sach': () => sub('Chính sách', C.policy?.title || 'Chính sách dữ liệu cá nhân', '', 'cho') + `<section class="sec"><div class="w read">${(C.policy?.text || 'Nội dung chính sách hiện khi website chạy thật.').split('\n').filter(t => t.trim()).map(t => `<p>${esc(t)}</p>`).join('')}</div></section>`,
  'lien-he': () => sub('Liên hệ', 'Chủ động chăm sóc nụ cười của bạn', 'Để lại thông tin hoặc liên hệ trực tiếp để được APEC hỗ trợ.', 'sanh') +
    `<section class="sec"><div class="w g4">${[['pin', 'Địa chỉ', `<a href="${mapUrl()}" target="_blank" rel="noopener">${esc(C.address)}</a>`], ['phone', 'Điện thoại', `<a href="tel:${tel()}">${esc(C.phone)}</a>`], ['clock', 'Giờ mở cửa', esc(C.hours)], ['mail', 'Email', `<a href="mailto:${esc(C.email)}">${esc(C.email)}</a>`]].map(([i, t, d]) => `<div class="tile">${ic(i)}<h3>${t}</h3><p>${d}</p></div>`).join('')}</div></section>${booking()}${faq()}`,
}
const detail = s => { F.service = s.id; return `<section class="sub"><img src="${P[s.id]}" alt=""><div class="w">${crumb(['Dịch vụ', 'dich-vu'], [s.name])}<h1>${s.name}</h1><p class="lead">${s.text}</p>${s.time ? `<dl class="fact"><div><dt>Thời gian dự kiến</dt><dd>${s.time}</dd></div><div><dt>Chính sách</dt><dd>${s.policy}</dd></div></dl>` : ''}${book('Đặt lịch dịch vụ này', '', s.id)}</div></section>
  <section class="sec"><div class="w dg"><div>${s.steps ? `<h2>Trường hợp phù hợp</h2>${checks(s.fit)}<h2>Quy trình tại APEC</h2>${order(s.steps)}<div class="hint"><h3>Lưu ý từ bác sĩ</h3><p>${s.note}</p></div>` : `<h2>Trước khi điều trị</h2>${checks(['Bác sĩ khám và chụp phim khi cần', 'Bác sĩ giải thích các lựa chọn, thời gian và chi phí', 'Bạn quyết định rồi mới bắt đầu điều trị'])}`}</div><div class="paper">${form('Đăng ký tư vấn', 'Bác sĩ sẽ khám trực tiếp và tư vấn phương án phù hợp.')}</div></div></section>
  <section class="sec"><div class="w">${head('Dịch vụ khác', '', more('dich-vu'))}<div class="g3">${SERVICES.filter(x => x.steps && x !== s).slice(0, 3).map(x => card(x)).join('')}</div></div></section>` }
const reading = a => `<section class="sub"><img src="${P[a.pic] || P.cho}" alt=""><div class="w">${crumb(['Kiến thức', 'kien-thuc'], [a.title])}<h1>${a.title}</h1><p class="lead">${a.summary}</p><p class="fine">${a.group}, ${a.min} phút đọc</p></div></section>
  <section class="sec"><div class="w dg"><article class="read">${a.body.map(([h, ps]) => `<h2>${h}</h2>${ps.map(p => `<p>${p}</p>`).join('')}`).join('')}<p class="fine">Bài viết chỉ để tham khảo, không thay cho thăm khám trực tiếp.${a.source ? ` Nguồn: <a href="${a.source[1]}" target="_blank" rel="noopener">${a.source[0]}</a>.` : ''}</p></article><div class="paper">${form('Đăng ký tư vấn', 'Để lại thông tin, APEC sẽ gọi lại để tư vấn cho bạn.')}</div></div></section>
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
const frame = () => {
  $('addr').innerHTML = `${ic('pin')}<a href="${mapUrl()}" target="_blank" rel="noopener">${esc(C.address)}</a>`
  $('hours').innerHTML = `${ic('clock')}${esc(C.hours)}`; $('social').innerHTML = net()
  $('nav').innerHTML = PAGES.map(([h, t, d]) => `<div><a href="#${h}">${t}</a>${d ? `<div class="dd">${d}</div>` : ''}</div>`).join('')
  $('mnav').innerHTML = PAGES.map(([h, t]) => `<a href="#${h}">${t}</a>`).join('')
  $('find0').innerHTML = `${ic('search')}<span class="sr">Tìm bài viết</span>`
  document.querySelector('.top .btn').innerHTML = `Đặt lịch hẹn${ic('go')}`
  const col = (t, a) => `<div><h2>${t}</h2><ul>${a.map(x => `<li>${x}</li>`).join('')}</ul></div>`
  $('bottom').innerHTML = `<footer class="foot"><div class="w"><div>${document.querySelector('.logo').outerHTML}<p>Kiến tạo nụ cười, nâng tầm chất lượng cuộc sống.</p><p class="net">${net()}</p></div>
    ${col('Trang', PAGES.map(([h, t]) => `<a href="#${h}">${t}</a>`))}${col('Dịch vụ', SERVICES.filter(s => s.steps).map(s => item(s.id)))}
    ${col('Liên hệ', [`<a href="${mapUrl()}" target="_blank" rel="noopener">${esc(C.address)}</a>`, `<a href="tel:${tel()}">${esc(C.phone)}</a>`, `<a href="mailto:${esc(C.email)}">${esc(C.email)}</a>`, esc(C.hours)])}
    <div class="end"><span>© 2026 ${BRAND}. Đơn vị vận hành: ${esc(C.company)}${C.tax_code ? `, mã số ${esc(C.tax_code)}` : ''}${X.licence ? `. Giấy phép hoạt động: ${esc(X.licence)}` : ''}</span><a href="#chinh-sach">Chính sách dữ liệu cá nhân</a></div></div></footer>
    <div class="fl"><a href="tel:${tel()}" class="ph">${ic('phone')}<span>Gọi</span></a>${C.chat ? `<button type="button" data-chat>${ic('chat')}<span>Chat</span></button>` : `<a href="${ZALO}" target="_blank" rel="noopener">${ic('chat')}<span>Zalo</span></a>`}<button type="button" class="hot" data-dialog>${ic('cal')}<span>Đặt lịch</span></button></div>
    <dialog id="dlg" aria-label="Đặt lịch hẹn"><button type="button" class="x" data-close aria-label="Đóng">×</button><div id="dform"></div></dialog><dialog id="tour" class="tourbox" aria-label="Tham quan phòng khám"></dialog>`
}
let timer
const toast = t => { $('toast').textContent = t; $('toast').hidden = false; clearTimeout(timer); timer = setTimeout(() => { $('toast').hidden = true }, 3500) }
const articles = () => { const g = document.querySelector('#atabs [aria-pressed=true]').dataset.g, q = $('find').value.trim().toLowerCase()
  $('alist').innerHTML = POSTS.filter(a => (!g || a.group === g) && `${a.title} ${a.summary}`.toLowerCase().includes(q)).map(post).join('') || '<p>Không tìm thấy bài viết phù hợp.</p>'; links($('alist')) }
// Mỗi liên kết giữ tên trang trong data-h; có máy chủ thì hiện địa chỉ thật (/dich-vu/implant).
const links = root => { for (const a of root.querySelectorAll('a[href^="#"]')) { const h = a.getAttribute('href').slice(1); if (h === 'view') continue; a.dataset.h = h; if (LIVE) a.setAttribute('href', path(h)) } }
const route = first => { if (first !== true) F.service = ''
  const h = here(), s = h.startsWith('dv-') && byId(h.slice(3)), b = h.startsWith('bv-') && POSTS.find(x => x.id === h.slice(3)), k = VIEW[h] ? h : b ? 'kien-thuc' : 'trang-chu'
  $('view').innerHTML = s ? detail(s) : b ? reading(b) : VIEW[k](); links($('view'))
  for (const a of document.querySelectorAll('#nav>div>a')) a.toggleAttribute('aria-current', a.dataset.h === (s || ['tong-quat', 'tham-my'].includes(k) ? 'dich-vu' : k))
  document.querySelector('.menu').open = false
  for (const d of document.querySelectorAll('dialog[open]')) d.close()
  if (k === 'kien-thuc' && !s && !b) articles()
  if (first !== true) { document.title = k === 'trang-chu' && !s ? BRAND : `${$('view').querySelector('h1').textContent} | ${BRAND}`; scrollTo(0, 0) }
  times(); slide(0) }
// Ảnh khách không nằm trên GitHub: máy nào chưa chép ảnh thì ẩn ô đó thay vì hiện ảnh vỡ.
document.addEventListener('error', e => { const m = e.target.closest?.('.mo'); if (!m) return; const s = m.closest('section'); m.remove(); if (!s.querySelector('.mo')) s.remove() }, true)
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
  const on = q => e.target.closest(q)
  const sl = on('[data-slide]'); if (sl) slide(sl.dataset.slide === 'next' ? at + 1 : +sl.dataset.slide)
  if (on('#hp')) { rest = !rest; slide(at) }
  const tr = on('[data-tour]'); if (tr) visit(+tr.dataset.tour)
  if (on('[data-video]')) { $('tour').innerHTML = `<button type="button" class="x" data-close aria-label="Đóng">×</button><video src="${esc(VIDEO.file)}" poster="${esc(VIDEO.poster || '')}" controls autoplay muted playsinline></video>`; $('tour').showModal() }
  const sh = on('[data-shot]'); if (sh) { sh.closest('.spon').querySelector('.big').src = sh.dataset.shot; for (const b of sh.parentNode.children) b.setAttribute('aria-pressed', b === sh) }
  const dl = on('[data-dialog]'); if (dl) { F.service = dl.dataset.dialog || (here().startsWith('dv-') ? here().slice(3) : ''); $('dform').innerHTML = form('Đặt lịch hẹn', 'Chọn dịch vụ và ngày để xem giờ còn trống.', 'd'); links($('dform')); times(); $('dlg').showModal() }
  if (on('[data-close]') || e.target.tagName === 'DIALOG') e.target.closest('dialog').close()
  if (on('[data-chat]')) { if (self.SpaWebchat) SpaWebchat.open(); else toast('Khung chat chưa sẵn sàng, vui lòng gọi điện.') }
  const a = on('a[data-h]'); if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); if (a.dataset.h === here()) { document.querySelector('.menu').open = false; scrollTo(0, 0) } else go(a.dataset.h); if (a.id === 'find0') $('find')?.focus() }
  const t = on('#atabs button'); if (t) { for (const b of t.parentNode.children) b.setAttribute('aria-pressed', b === t); articles() } })
document.addEventListener('input', e => { const t = e.target
  if (t.dataset.k) { F[t.dataset.k] = t.type === 'checkbox' ? (t.checked ? '1' : '') : t.value; if (['service', 'day'].includes(t.dataset.k)) times() }
  if (t.id === 'find') articles()
  if (t.closest('.ba')) t.parentNode.style.setProperty('--x', t.value + '%') })
const thanks = (box, booked) => {
  const s = byId(F.service), when = booked ? new Date(booked).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', weekday: 'long', day: 'numeric', month: 'numeric' }) : [days().find(d => d[0] === F.day)?.[1], F.time.includes('T') ? '' : F.time].filter(Boolean).join(', ')
  box.innerHTML = `<div class="ok" role="status" tabindex="-1">${ic('check')}<h3>${booked ? 'Đã giữ giờ hẹn cho bạn' : 'Đã nhận yêu cầu của bạn'}</h3><p>${esc(F.name.trim())}, ${s ? s.name : 'khám và tư vấn'}${when ? ', ' + when : ''}.</p><p>APEC sẽ gọi lại để xác nhận.</p>${LIVE ? '' : '<p class="fine">Đây là bản xem trước: thông tin chưa được gửi hay lưu lại.</p>'}</div>`
  box.firstChild.focus(); for (const k in F) F[k] = ''; key = newKey(); opened = Date.now() }
document.addEventListener('submit', async e => { e.preventDefault()
  const box = e.target.closest('[data-form]'), btn = box.querySelector('[type=submit]')
  if (btn.disabled) return
  const say = bad => { for (const k of ['name', 'phone', 'time', 'ok']) { box.querySelector(`[data-e=${k}]`).textContent = bad[k] || ''; box.querySelector(`[data-k=${k}]`).setAttribute('aria-invalid', !!bad[k]) }
    const x = Object.keys(bad).find(k => bad[k]); if (x) box.querySelector(`[data-k=${x}]`).focus(); return !!x }
  if (say({ name: F.name.trim().length > 1 ? '' : 'Nhập họ và tên', phone: /^((0|\+84)\d{9}|\+(?!84)[1-9]\d{7,14})$/.test(F.phone.replace(/[\s.()-]/g, '').replace(/^00/, '+')) ? '' : 'Nhập số điện thoại 10 chữ số', ok: F.ok ? '' : 'Cần bạn đồng ý để APEC liên hệ lại' })) return
  if (!LIVE) return thanks(box)
  const slot = F.time.includes('T') ? F.time : null, q = new URLSearchParams(location.search), label = btn.innerHTML
  btn.disabled = true; btn.textContent = 'Đang gửi…'
  try {
    const r = await fetch(`${API}/requests`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      submission_key: key, language: 'vi', full_name: F.name, phone: F.phone, consent: true, service: F.service || null, interest: byId(F.service)?.name || null, start_at: slot,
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
    const j = await (await fetch(API + '/info', { signal: AbortSignal.timeout(4000) })).json()
    for (const k in C) if (j[k]) C[k] = j[k]
    if (C.chat) { const c = document.createElement('script'); c.src = '/api/v1/public/webchat/widget.js'; c.dataset.widget = C.chat; c.dataset.launcher = 'none'; document.body.append(c) }
  } catch { /* trang vẫn dùng được với thông tin có sẵn */ }
  frame(); links(document.body); route(true) }
start()
}
