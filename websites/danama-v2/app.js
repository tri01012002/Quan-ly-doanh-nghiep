{
// Bản thiết kế 2. Nội dung, đường dẫn và phần gửi form giống bản 1 (websites/danama/app.js), chỉ giao diện khác.
const $ = id => document.getElementById(id)
const PHOTO = { 'rang-su': "photos/rang-su.jpg", veneer: "photos/veneer.jpg", 'nieng-rang': "photos/nieng-rang.jpg", implant: "photos/implant.jpg", 'tay-trang': "photos/tay-trang.jpg", 'tong-quat': "photos/tong-quat.jpg" }
const ICON = {
  phone: 'M22 16.9v3a2 2 0 0 1-2.2 2A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z',
  pin: 'M12 22s7-6.5 7-12a7 7 0 0 0-14 0c0 5.5 7 12 7 12zM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z', clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2', cal: 'M4 5h16v16H4zM4 10h16M8 3v4M16 3v4',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 3.5-6 8-6s8 2 8 6', users: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-6 7-6s7 2 7 6M16 3.5a4 4 0 0 1 0 7.5M18.5 15.5c2 .8 3.5 2.5 3.5 5.5', grid: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  send: 'M21 3L10 14M21 3l-7 18-4-7-7-4z', go: 'M5 12h14M13 6l6 6-6 6', check: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM8 12l3 3 5-6', shield: 'M12 22s8-3.5 8-10V5l-8-3-8 3v7c0 6.5 8 10 8 10zM8.5 12l2.5 2.5 4.5-5',
  tooth: 'M7 3C4 3 3 6 4 9.5c.7 2.5 1.5 3.5 2 7C6.3 19 7 21 8.3 21c1.9 0 1.3-6 3.7-6s1.8 6 3.7 6c1.3 0 2-2 2.3-4.5.5-3.5 1.3-4.5 2-7C21 6 20 3 17 3c-2 0-3 1.2-5 1.2S9 3 7 3z',
  heart: 'M12 20.5S3 15 3 8.8A4.8 4.8 0 0 1 12 6.5a4.8 4.8 0 0 1 9 2.3C21 15 12 20.5 12 20.5z', eye: 'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', flag: 'M5 22V3h13l-3 5 3 5H5', award: 'M12 15a6 6 0 1 0 0-12 6 6 0 0 0 0 12zM8.5 14L7 22l5-3 5 3-1.5-8',
  up: 'M3 17l6-6 4 4 8-9M15 6h6v6', search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-5-5', info: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 8v5M12 16v.1', play: 'M8 5l11 7-11 7z', photo: 'M3 5h18v14H3zM3 16l5-5 4 4 3-3 6 5M15.5 9.5v.1', chat: 'M4 4h16v12H10l-6 5z' }
const ic = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`
const PIC = (id, alt, cls = 'pic') => PHOTO[id] ? `<img class="${cls}" src="${PHOTO[id]}" alt="${alt}">` : art(byId(id)?.art || id, alt).replace('class="art"', `class="${cls}"`)
const PAGES = [['trang-chu', 'Trang chủ'], ['gioi-thieu', 'Giới thiệu'], ['dich-vu', 'Dịch vụ'], ['cong-nghe', 'Công nghệ'], ['cam-nhan', 'Cảm nhận khách hàng'], ['kien-thuc', 'Kiến thức'], ['lien-he', 'Liên hệ']]
const slot = () => '<div class="slot" aria-hidden="true"></div>'
// LIVE: máy chủ (spa/website.py) đứng sau. Mở như tệp xem trước thì form chỉ mô phỏng và địa chỉ dùng #.
const LIVE = document.documentElement.hasAttribute('data-live'), API = '/api/v1/site'
// Bản tiếng Anh (/en): trang vẽ bằng tiếng Việt như thường, rồi từng câu được đổi theo en.js trước khi hiện ra. Câu chưa có
// trong en.js thì giữ tiếng Việt. Form gửi về CRM vẫn bằng tiếng Việt cho nhân viên đọc.
const EN = typeof ENGLISH === 'object' && (LIVE ? document.documentElement.lang === 'en' : location.hash.startsWith('#en/')) ? ENGLISH : null
const BRAND = EN ? 'Danama Dental Clinic' : 'Nha khoa Danama'
const PATTERNS = EN ? EN.patterns.map(([a, b]) => [new RegExp(a), b]) : []
const w = s => { if (!EN || !s) return s; const k = s.trim(); if (!k) return s
  const p = Object.hasOwn(EN.words, k) ? null : PATTERNS.find(([r]) => r.test(k))
  return s.replace(k, () => p ? k.replace(p[0], (...m) => p[1].replace(/\$(\d)/g, (_, n) => w(m[n]))) : EN.words[k] ?? k) }
const ATTR = ['aria-label', 'placeholder', 'alt']
const put = n => { if (n.nodeType === 3) { const t = w(n.data); if (t !== n.data) n.data = t } else if (n.nodeType === 1) for (const a of ATTR) { const v = n.getAttribute(a), t = w(v); if (t !== v) n.setAttribute(a, t) } }
const english = root => { put(root); const all = document.createTreeWalker(root, 5); while (all.nextNode()) put(all.currentNode) }
const C = { phone: '0935 668 313', address: '274 đường 2/9, Đà Nẵng', hours: '', email: '', company: '', tax_code: '', bookable: [], days_ahead: 14, chat: null, policy: null }
const val = k => C[k] ? esc(C[k]) : '<span class="empty"></span>'
const tel = () => C.phone.replace(/[^\d+]/g, '')
// Địa chỉ của một trang ở mỗi ngôn ngữ: /dich-vu/implant và /en/services/implants (en-links.js).
const pathOf = (h, en) => { const p = h === 'trang-chu' ? '' : h.replace(/^dv-/, 'dich-vu/').replace(/^bv-/, 'kien-thuc/'); return en ? '/en' + (p && '/' + (LINKS[p] || p)) : '/' + p }
const path = h => pathOf(h, EN)
const here = () => { if (!LIVE) return location.hash.slice(1).replace(/^en\//, '') || 'trang-chu'
  let p = location.pathname.replace(/^\/|\/$/g, ''); if (EN) { p = p.replace(/^en\/?/, ''); p = Object.keys(LINKS).find(k => LINKS[k] === p) || p }
  return p.replace(/^dich-vu\//, 'dv-').replace(/^kien-thuc\//, 'bv-') || 'trang-chu' }
const F = { name: '', phone: '', service: '', day: '', time: '', note: '', ok: '' }
let opened = Date.now()
const newKey = () => self.crypto?.randomUUID ? crypto.randomUUID() : Date.now() + Math.random().toString(16).slice(2)
let key = newKey()
const days = () => [...Array(C.days_ahead)].map((_, i) => { const d = new Date(); d.setDate(d.getDate() + i + 1); return [`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`, `${['Chủ nhật', 'Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7'][d.getDay()]}, ${d.getDate()}/${d.getMonth() + 1}`, EN ? d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }) : ''] })
const WISH = ['Buổi sáng', 'Buổi chiều', 'Buổi tối'].map(t => `<option value="${t}">${t}</option>`).join('')
const esc = s => s.replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`)
const UP = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 17L17 7M8 7h9v9"/></svg>', DOWN = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>'
const TWO = '<i><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l6 6-6 6M12 6l6 6-6 6"/></svg></i>'
const book = (t = 'Đặt lịch hẹn', c = '') => `<button type="button" class="btn ${c}" data-dialog><span>${t}</span>${TWO}</button>`
const cut = on => `<span class="cut"${on ? ` style="--on:var(--${on})"` : ''}><span>${UP}</span></span>`
const chip = (icon, t) => `<span class="chip">${ic(icon)}${t}</span>`
const opt = (v, t, k) => `<option value="${v}"${F[k] === v ? ' selected' : ''}>${t}</option>`
const form = (title, text, p = 'f') => `<div class="form" data-form><h2>${title}</h2><p>${text}</p><form novalidate>
  <div class="fld"><label for="${p}-name">Họ và tên</label><input id="${p}-name" data-k="name" autocomplete="name" maxlength="120" value="${esc(F.name)}"><p class="err" data-e="name" role="alert"></p></div>
  <div class="fld"><label for="${p}-phone">Số điện thoại</label><input id="${p}-phone" data-k="phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="20" value="${esc(F.phone)}"><p class="err" data-e="phone" role="alert"></p></div>
  <div class="fld full"><label for="${p}-service">${EN ? 'Service' : 'Dịch vụ'}</label><select id="${p}-service" data-k="service"><option value="">Khám và tư vấn, chưa rõ dịch vụ</option>${SERVICES.map(s => opt(s.id, s.name, 'service')).join('')}${opt('khac', 'Tư vấn dịch vụ khác', 'service')}</select></div>
  <div class="fld"><label for="${p}-day">Ngày đến khám</label><select id="${p}-day" data-k="day"><option value="">Chọn ngày</option>${days().map(([v, t, en]) => opt(v, en || t, 'day')).join('')}</select></div>
  <div class="fld"><label for="${p}-time">Giờ đến khám</label><select id="${p}-time" data-k="time"><option value="">Chọn giờ</option>${WISH}</select><p class="err" data-e="time" role="alert"></p></div>
  <div class="fld full"><label for="${p}-note">Ghi chú (không bắt buộc)</label><textarea id="${p}-note" data-k="note" rows="2" maxlength="500">${esc(F.note)}</textarea></div>
  <div class="hp" aria-hidden="true"><label for="${p}-web">Website</label><input id="${p}-web" name="website" tabindex="-1" autocomplete="off"></div>
  <div class="full"><label class="check"><input type="checkbox" id="${p}-ok" data-k="ok"${F.ok ? ' checked' : ''}><span>Tôi đồng ý để Danama lưu thông tin này để liên hệ, theo <a href="#chinh-sach">chính sách dữ liệu</a>.</span></label><p class="err" data-e="ok" role="alert"></p></div>
  <button class="btn wide full" type="submit"><span>Gửi yêu cầu đặt lịch</span>${TWO}</button>
  <p class="fine full">Phòng khám sẽ gọi lại để xác nhận lịch hẹn với bạn.</p></form></div>`
const POINTS = [['Khảo sát mật độ xương hàm, dây thần kinh và xoang hàm', 'Hỗ trợ lập kế hoạch cấy ghép Implant và nhổ răng khôn', 'Hỗ trợ đánh giá răng ngầm và bệnh lý vùng chóp'], ['Quét toàn hàm trong vài phút, không cần vật liệu lấy dấu', 'Dùng cho khay niềng trong suốt, răng sứ và Veneer', 'Xem hướng dịch chuyển răng ngay trên màn hình'], ['Tác động lên mô cứng, hạn chế ảnh hưởng mô mềm', 'Giúp giảm chảy máu và sưng sau tiểu phẫu', 'Hỗ trợ quá trình lành thương'], ['Hiển thị hình ảnh chỉ sau vài giây chụp', 'Liều tia X ở mức thấp', 'Hỗ trợ phát hiện sâu kẽ, viêm quanh chóp và theo dõi điều trị'], ['Nệm ghế nâng đỡ tư thế trong những ca điều trị kéo dài', 'Đèn chiếu không hắt bóng, tay khoan giảm rung', 'Bố trí trong phòng điều trị riêng']]
const PLEDGE = [['shield', 'Quy trình vô trùng khép kín', 'Mỗi bộ dụng cụ qua bốn bước: ngâm khử khuẩn, rửa siêu âm, đóng gói chỉ thị màu, hấp tiệt trùng và lưu trữ.'], ['award', 'Bảo hành chính hãng minh bạch', 'Thẻ bảo hành theo vật liệu sứ và theo từng dòng trụ Implant.'], ['users', 'Bác sĩ tận tâm, tư vấn trực tiếp 1:1', 'Bác sĩ lắng nghe, giải thích lựa chọn điều trị và đồng hành chăm sóc sau điều trị.'], ['chat', 'Hội chẩn kỹ, tư vấn rõ ràng', 'Bạn được nghe lợi ích, giới hạn và những lưu ý cần thiết trước khi quyết định.'], ['tooth', 'Công nghệ nha khoa kỹ thuật số', 'CT Cone Beam OSSTEM, máy scan iTero (Invisalign), Piezotome và X-quang sensor kỹ thuật số.']]
const mapUrl = () => 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent('Nha khoa Danama ' + C.address)
const GEN = ['tong-quat', 'noi-nha', 'rang-khon', 'thao-lap'], AES = ['rang-su', 'veneer', 'nieng-rang', 'implant', 'tay-trang', 'dinh-da']
const checks = a => `<ul class="fit">${a.map(x => `<li>${ic('check')}<span>${x}</span></li>`).join('')}</ul>`
const order = a => a.map(([t, d], i) => `<li><span class="n">${i + 1}</span><h3>${t}</h3><p>${d}</p></li>`).join('')
const card = s => `<a class="svc" href="#dv-${s.id}">${PIC(s.id, s.name)}<div><small>${s.group}</small><h3>${s.name}</h3><p>${s.text}</p></div>${cut()}</a>`
const ppic = a => PIC(a.pic, a.title)
const article = a => `<a class="post" href="#bv-${a.id}">${ppic(a)}<div><small>${a.group}, ${a.min} phút đọc</small><h3>${a.title}</h3><p>${a.summary}</p></div>${cut()}</a>`
const crumb = (...a) => `<nav class="crumb" aria-label="Đường dẫn"><a href="#trang-chu">Trang chủ</a>${a.map(([t, h]) => `<span>/</span>${h ? `<a href="#${h}">${t}</a>` : `<b>${t}</b>`}`).join('')}</nav>`
const sub = (c, h, p, btn = '') => `<section class="sub"><div class="w">${crumb([c])}<div class="hd"><h1>${h}</h1><div>${p ? `<p>${p}</p>` : ''}${btn}</div></div></div></section>`
const booking = () => `<section class="sec flat"><div class="w"><div class="bk"><div>${chip('cal', 'Đặt lịch')}<h2>Nụ cười của bạn, sự quan tâm của chúng tôi</h2><p>Dù bạn muốn cải thiện thẩm mỹ nụ cười, phục hồi răng mất hay kiểm tra răng miệng định kỳ, Danama luôn sẵn sàng tiếp nhận nhu cầu tư vấn.</p>
  <dl><div><dt>Điện thoại</dt><dd><a href="tel:${tel()}">${esc(C.phone)}</a></dd></div><div><dt>Địa chỉ</dt><dd>${esc(C.address)}</dd></div><div><dt>Giờ mở cửa</dt><dd>${val('hours')}</dd></div></dl></div>${form('Đặt lịch hẹn', 'Chọn dịch vụ và ngày để xem giờ còn trống.')}</div></div></section>`

// Dãy dịch vụ dưới băng chuyền: bấm vào một ô thì ô đó mở rộng. Implant mở sẵn để không trùng ảnh với băng chuyền.
const PANS = [['tong-quat', 'Nha khoa tổng quát', '68% 50%'], ['nieng-rang', 'Niềng răng', '78% 50%'], ['rang-su', 'Răng sứ thẩm mỹ', '60% 50%'], ['implant', 'Trồng Implant', '50% 50%']]
const pans = () => `<div class="pans" id="pans">${PANS.map(([id, t, at]) => { const s = byId(id); return `<div class="pan${id === 'implant' ? ' on' : ''}"><img src="${PHOTO[id]}" alt="" style="object-position:${at}">
  <button type="button" class="v" aria-label="Mở ${t}"><span>${t}</span></button><div class="in"><h2>${t}</h2><p>${s.text}</p><small>${s.time}</small><span class="cut"><a href="#dv-${id}" aria-label="Xem ${t}">${UP}</a></span></div></div>` }).join('')}</div>`
const numbers = () => [[SERVICES.length, 'dịch vụ, từ khám tổng quát đến phục hình và thẩm mỹ'], [TECH.length, 'thiết bị chẩn đoán và điều trị'], [STERILE.length, 'bước vô trùng cho mỗi bộ dụng cụ'], ['1:1', 'bác sĩ tư vấn trực tiếp với từng khách']].map(([n, t]) => `<div><b>${n}</b><span>${t}</span></div>`).join('')
const photoBox = (id, tag, cls = '') => { const s = byId(id); return `<a class="box ph ${cls}" href="#dv-${id}"><img src="${PHOTO[id]}" alt=""><div>${tag ? `<span class="chip w1">${tag}</span>` : ''}<h3>${s.name}</h3><p>${s.time}</p></div>${cut()}</a>` }
const bento = () => `<div class="bento"><div class="box y2"><h3>Bạn đang cần chăm sóc điều gì?</h3><p>Chọn nhanh để xem thời gian, quy trình và lưu ý.</p><div class="pills">${['tong-quat', 'noi-nha', 'rang-khon', 'thao-lap', 'dinh-da', 'tay-trang', 'rang-su'].map(id => `<a href="#dv-${id}">${byId(id).name}</a>`).join('')}</div></div>
  ${photoBox('nieng-rang', 'Chỉnh nha')}<a class="box side x2" href="#dv-implant"><div><h3>${byId('implant').name}</h3><p>${byId('implant').text}</p></div><img src="${PHOTO.implant}" alt="">${cut()}</a>
  <a class="box ring" href="#tham-my"><h3>Nha khoa thẩm mỹ</h3><p>Phục hình, chỉnh nha và cải thiện thẩm mỹ nụ cười.</p><span class="big">${AES.length}<small>dịch vụ</small></span>${cut()}</a>${photoBox('veneer', '')}${photoBox('tay-trang', '')}</div>`
// Ảnh và lời của khách, bác sĩ... nằm trong noi-dung.js. Danh sách rỗng thì hiện n ô trống.
// Gõ sai noi-dung.js thì trang vẫn chạy, chỉ hiện ô trống.
const X = typeof CONTENT === 'object' ? CONTENT : {}, fill = (list, n, f, blank) => list?.length ? list.map(f).join('') : blank.repeat(n)
const photo = (src, alt = '') => src ? `<img class="slot" src="${esc(src)}" alt="${esc(alt)}" loading="lazy">` : slot()
const E0 = '<span class="empty"></span>'
const team = () => `<div class="team">${fill(X.doctors, 4, d => `<div class="doc">${photo(d.photo, d.name)}<b>${esc(d.name || '')}</b><span class="mut">${esc(d.role || '')}</span></div>`, `<div class="doc">${slot()}${E0}${E0}</div>`)}</div>`
const teamText = checks(['Răng sứ thẩm mỹ, dán sứ Veneer, cấy ghép Implant, chỉnh nha và nha khoa tổng quát', 'Cập nhật kỹ thuật và công nghệ điều trị', 'Tư vấn trực tiếp 1:1, minh bạch phác đồ và đồng hành sau điều trị'])
const person = c => `<figure class="cu">${photo(c.photo, c.name)}${c.name || c.service ? `<figcaption><b>${esc(c.name || '')}</b><span class="mut">${esc(c.service || '')}</span></figcaption>` : ''}</figure>`
const people = n => fill(X.customers, n, person, `<figure class="cu">${slot()}</figure>`)
const star = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.6l2.9 6 6.5.9-4.7 4.6 1.1 6.5-5.8-3.1-5.8 3.1 1.1-6.5L2.6 9.5l6.5-.9z"/></svg>'
const quotes = n => fill(X.feedback, n, q => `<figure class="box say"><div class="st"${q.stars ? ` role="img" aria-label="${+q.stars} trên 5 sao"` : ''}>${star.repeat(Math.max(0, Math.min(5, +q.stars || 0)))}</div><blockquote>${esc(q.text || '')}</blockquote><figcaption>${q.photo ? photo(q.photo, q.name) : ''}<span><b>${esc(q.name || '')}</b><small class="mut">${esc(q.service || '')}</small></span></figcaption></figure>`,
  `<div class="box say" aria-hidden="true"><i class="l"></i><i class="l"></i><i class="l s"></i><div class="who">${slot()}<span>${E0}</span></div></div>`)
const clips = n => fill(X.videos, n, v => `<a class="clip" href="${/^https:/.test(v.link) ? esc(v.link) : '#cam-nhan'}" target="_blank" rel="noopener">${photo(v.photo)}<i>${ic('play')}</i><b>${esc(v.title || '')}</b></a>`, `<div class="clip" aria-hidden="true">${slot()}<i>${ic('play')}</i></div>`)
const arrows = id => `<div class="ars"><button type="button" data-go="${id},-1" aria-label="Trước"><svg class="i" viewBox="0 0 24 24"><path d="M14 6l-6 6 6 6"/></svg></button><button type="button" data-go="${id},1" aria-label="Sau"><svg class="i" viewBox="0 0 24 24"><path d="M10 6l6 6-6 6"/></svg></button></div>`
const headRow = (icon, tag, title, right = '') => `<div class="row"><div>${chip(icon, tag)}<h2>${title}</h2></div>${right}</div>`
const SHOW = [['rang-su', 'Bọc răng sứ', 'crown'], ['implant', 'Trồng Implant', 'implant'], ['nieng-rang', 'Niềng răng', 'braces'], ['tay-trang', 'Tẩy trắng', 'white'], ['tong-quat', 'Chăm sóc răng', 'scale']]
const tiles = id => `<a class="box ph" href="#dv-${id}"><img src="${PHOTO[id]}" alt=""><div><h3>${byId(id).name}</h3></div>${cut()}</a>` + ((a => a.length ? a.map(p => photo(p, byId(id).name)).join('') : slot().repeat(6))(X.gallery?.[id] || []))
const showcase = () => `<section class="sec flat"><div class="w">${headRow('photo', 'Hình ảnh', 'Kết quả theo từng dịch vụ', book('Đăng ký tư vấn'))}<div class="tabs" id="stabs">${SHOW.map(([id, t], i) => `<button type="button" data-s="${id}" aria-pressed="${!i}">${t}</button>`).join('')}</div><div class="tiles" id="tiles">${tiles('rang-su')}</div></div></section>`
const customers = () => `<section class="sec flat"><div class="w">${headRow('heart', 'Khách hàng', 'Khách hàng tiêu biểu đã làm răng thẩm mỹ', arrows('cus'))}<div class="cus" id="cus" tabindex="0" aria-label="Khách hàng tiêu biểu">${people(6)}</div></div></section>
  <section class="sec flat"><div class="w">${headRow('chat', 'Feedback', 'Khách hàng nói về Danama', `<a class="link" href="#cam-nhan">Xem tất cả ${ic('go')}</a>`)}<div class="grid">${quotes(3)}</div></div></section>
  <section class="sec flat"><div class="w">${headRow('play', 'Video', 'Video khách hàng', arrows('vid'))}<div class="cus vid" id="vid" tabindex="0" aria-label="Video khách hàng">${clips(6)}</div></div></section>`
// Tài trợ cuộc thi sắc đẹp (sponsors trong noi-dung.js): lần đang xem hiện như bìa tạp chí, các lần khác là ảnh đen trắng bên phải.
const own = (o, k) => (EN && o[k + '_en']) || o[k] || ''
const tags = o => { const a = own(o, 'tags'); return `<p class="tg">${(Array.isArray(a) ? a : [a]).filter(Boolean).map(t => `<span>#${esc(String(t))}</span>`).join('')}</p>` }
const shot = o => `<img src="${esc(o.photo)}" alt=""${o.focus ? ` style="object-position:${esc(o.focus)}"` : ''} loading="lazy">`
const sponsors = (at = 0) => { const a = (Array.isArray(X.sponsors) ? X.sponsors : []).filter(o => o?.photo && o.name), o = a[at]
  if (!o) return `<div class="cov">${slot()}</div><div class="ab">${E0}${E0}</div><div class="li">${`<div class="it" aria-hidden="true">${slot()}<div>${E0}${E0}</div></div>`.repeat(3)}</div>`
  return `<figure class="cov">${shot(o)}<div class="ma"><span>${esc(own(o, 'role'))}</span><img src="${document.querySelector('.logo img').src}" alt="Danama"></div><figcaption><b>${esc(own(o, 'cover') || own(o, 'name'))}</b>${o.date ? `<span>${esc(own(o, 'date'))}</span>` : ''}</figcaption></figure>
  <div class="ab" aria-live="polite">${tags(o)}<h3>${esc(own(o, 'name'))}</h3>${o.role ? `<p class="mut">${esc(own(o, 'role'))}</p>` : ''}${o.text ? `<p>${esc(own(o, 'text'))}</p>` : ''}${/^https:/.test(o.link) ? `<a class="link" href="${esc(o.link)}" target="_blank" rel="noopener">Xem bài viết ${ic('go')}</a>` : ''}</div>
  ${a.length > 1 ? `<div class="li" tabindex="0" role="group" aria-label="Các lần tài trợ khác">${a.map((s, i) => i === at ? '' : `<button type="button" class="it" data-sp="${i}">${shot(s)}<div>${tags(s)}<b>${esc(own(s, 'name'))}</b><small class="mut">${esc([own(s, 'role'), own(s, 'date')].filter(Boolean).join(', '))}</small></div></button>`).join('')}</div>` : ''}` }
const sponsoring = () => `<section class="sec flat"><div class="w">${headRow('award', 'Tài trợ', 'Đồng hành cùng sinh viên và cộng đồng')}<div class="sp" id="sp">${sponsors()}</div></div></section>`
const pledge = i => `<div><h3>${PLEDGE[i][1]}</h3><p>${PLEDGE[i][2]}</p>${book('Đăng ký tư vấn')}</div>${photo(X.pledges?.[i], PLEDGE[i][1])}`
const pledges = () => `<section class="sec flat"><div class="w">${headRow('shield', 'Cam kết', 'Cam kết của Nha khoa Danama')}<div class="pl"><div class="ptabs" id="ptabs">${PLEDGE.map(([ico, t], i) => `<button type="button" data-p="${i}" aria-pressed="${!i}">${ic(ico)}<span>${t}</span></button>`).join('')}</div><div class="pbox" id="pbox" aria-live="polite">${pledge(0)}</div></div></div></section>`
// Video giới thiệu: tự chạy không tiếng khi lướt tới; bản xem trước (không có máy chủ) chỉ hiện ảnh.
const POSTER = EN ? "video/poster-en.jpg" : "video/poster.jpg"
const film = () => `<section class="sec film"><div class="w"><div class="fm">${LIVE ? `<video id="film" muted loop playsinline preload="none" poster="${POSTER}" aria-label="Video giới thiệu Nha khoa Danama"><source src="video/${EN ? 'danama-en' : 'gioi-thieu'}.mp4" type="video/mp4"></video><button type="button" id="fbtn" aria-label="Phát video">${ic('play')}</button>` : `<img src="${POSTER}" alt="Video giới thiệu Nha khoa Danama">`}</div></div></section>`
const more = i => { const a = POSTS[i]; return `<a class="mo" href="#bv-${a.id}">${ppic(a)}<span><b>${a.title}</b><small>${a.group}, ${a.min} phút đọc</small></span></a>` }
const sterile = () => `<ol class="stp">${order(STERILE)}</ol>`
const group = (t, d, ids) => sub(t, t, d, book()) + `<section class="sec flat"><div class="w grid">${ids.map(id => card(byId(id))).join('')}</div></section>${booking()}`

// Băng chuyền đầu trang (banners trong noi-dung.js). Ưu đãi hết hạn, hoặc ghi sai ngày, thì không hiện.
const lastDay = s => { const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(String(s).trim()), d = m && new Date(Date.UTC(m[3], m[2] - 1, m[1])); return d && d.getUTCDate() === +m[1] && d.getUTCMonth() === m[2] - 1 ? d : null }
const running = b => { if (!b?.photo || !b.title) return false; if (!b.until) return true
  const d = lastDay(b.until); return !!d && Date.now() < d.getTime() + 17 * 36e5 } // hết ngày theo giờ Việt Nam
// Hoa sen nét vàng sau chữ của băng chuyền. Mỗi cánh vẽ riêng, gốc ở 0,0, để khép lại rồi nở ra: [góc nghiêng của cánh, viền, nét trong].
const PETALS = [
  [-10, 'M-8 -34C-54 -72 -58 -124 -40 -180C-32 -152 16 -122 10 -34Z', 'M-28 -158C-22 -128 -12 -100 -6 -78'],
  [13, 'M0 -34C-14 -92 -2 -150 32 -180C40 -166 80 -130 46 -34Z', 'M32 -180C16 -152 34 -132 60 -116M22 -92C26 -108 24 -120 20 -132'],
  [-40, 'M-18 -26C-74 -44 -112 -88 -96 -136C-78 -132 -26 -112 -2 -36Z', 'M-84 -118C-66 -98 -46 -82 -34 -66'],
  [38, 'M16 -14C34 -58 40 -126 126 -170C106 -140 152 -66 30 -8Z', 'M108 -146C106 -108 82 -70 58 -46'],
  [-56, 'M-12 -10C-60 -6 -112 -36 -154 -118C-116 -98 -42 -108 -4 -26Z', 'M-122 -92C-96 -76 -72 -56 -54 -40'],
  null,
  [-44, 'M-2 -2C-46 0 -84 -32 -114 -104C-84 -86 -14 -84 4 -8Z', 'M-78 -70C-64 -44 -40 -26 -18 -18M-60 -62C-46 -48 -34 -36 -24 -30'],
  [26, 'M2 -2C-18 -46 6 -96 60 -124C58 -110 92 -44 8 0Z', 'M48 -96C50 -66 34 -40 18 -22M34 -84C32 -66 26 -50 18 -38'],
  [-86, 'M-4 0C-50 -46 -108 -50 -198 -52C-156 -32 -146 32 -92 32C-54 32 -24 18 -4 0Z', 'M-150 -26C-112 -26 -76 -16 -46 -4M-112 -14C-92 -10 -76 -4 -64 2'],
  [84, 'M8 2C38 -44 100 -62 146 -50C160 -46 176 -52 194 -50C160 -24 132 36 12 10Z', 'M150 -32C112 -34 76 -22 44 -8M116 -18C98 -16 80 -10 66 -4'],
  [-106, 'M2 2C-38 -10 -92 -2 -128 44C-112 40 -44 66 6 10Z', 'M-98 34C-70 22 -44 16 -22 14'],
  [62, 'M2 4C16 -22 40 -46 78 -48C72 -38 78 34 18 38C4 32 -2 18 2 4Z', 'M62 -30C58 -6 44 12 26 20M50 -18C46 -6 38 4 30 10']]
const seeds = a => a.map(([x, y, r]) => `<ellipse class="hat" cx="${x}" cy="${y}" rx="${r}" ry="${r * .68}"/>`).join('')
const HEART = `<g class="nhuy"><path class="cp" d="M-42 -92C-40 -70 -28 -50 -8 -40C14 -46 24 -66 24 -88Z"/><ellipse class="cp" cx="-9" cy="-92" rx="34" ry="16"/>${seeds([[-28, -93, 4.4], [-16, -99, 4], [-15, -88, 4.6], [-2, -95, 4.4], [2, -85, 4.2], [11, -95, 3.8]])}</g>`
const bloom = (x, y, s) => `<g transform="translate(${x} ${y}) scale(${s})">${PETALS.map((q, i) => q ? `<g class="pt" style="--c:${R(-q[0] * .86)}deg;--k:${i}"><g class="br"><path class="cp" pathLength="1" d="${q[1]}"/><path class="cn" pathLength="1" d="${q[2]}"/></g></g>` : HEART).join('')}</g>`
const R = n => Math.round(n * 10) / 10
// Viền kín mềm đi qua giữa các điểm, dùng cho lá
const soft = p => { const m = (a, b) => `${R((a[0] + b[0]) / 2)} ${R((a[1] + b[1]) / 2)}`; return `M${m(p[p.length - 1], p[0])}` + p.map((a, i) => `Q${a[0]} ${a[1]} ${m(a, p[(i + 1) % p.length])}`).join('') + 'Z' }
const stem = d => `<path class="cu" d="${d}"/><path class="cs" d="${d}"/>`
const LEAF1 = `<g class="la1"><path class="la" d="${soft([[14, 640], [8, 616], [34, 604], [58, 584], [104, 572], [156, 566], [206, 572], [244, 568], [262, 590], [250, 606], [226, 618], [206, 646], [170, 664], [128, 656], [92, 672], [52, 662], [34, 668]])}"/><path class="gan" d="M150 632C128 622 84 614 40 624M150 632C124 612 96 598 66 600M96 604C90 598 86 594 84 588M150 632C140 606 128 590 112 582M150 632C152 606 158 592 170 580M154 604C160 596 164 588 164 578M150 632C172 608 200 594 240 588M194 600C202 594 206 588 208 582M150 632C178 624 202 616 222 610M150 632C122 632 92 640 66 654M104 640C94 638 82 638 72 640M150 632C146 644 140 652 130 656M150 632C164 642 176 648 188 648"/></g>`
const LEAF2 = `<g class="la2"><path class="la" d="${soft([[222, 640], [232, 618], [264, 612], [290, 604], [326, 610], [362, 604], [398, 614], [428, 612], [446, 630], [476, 640], [470, 658], [436, 660], [410, 676], [364, 676], [330, 666], [286, 670], [246, 662]])}"/><path class="gan" d="M346 652C318 640 286 634 250 638M296 638C286 632 280 628 276 622M346 652C326 630 308 620 288 616M346 652C340 634 334 624 326 618M346 652C352 634 362 622 374 616M356 630C356 624 354 618 352 614M346 652C372 632 396 624 422 624M390 630C400 632 412 632 424 634M346 652C378 644 412 642 448 648M346 652C320 652 296 654 272 656M346 652C366 658 388 664 404 666"/></g>`
const POD = `<g class="dai"><path class="cu" d="M66 528C76 556 96 580 124 612"/><path class="cs" d="M66 528C76 556 96 580 124 612"/><g transform="translate(58 508) rotate(-14)"><path class="cp" d="M-31 -6C-32 14 -16 26 2 26C20 26 33 14 32 -6Z"/><path class="cp" d="${soft([[-34, -6], [-28, -18], [-14, -19], [0, -24], [14, -19], [28, -18], [35, -6], [26, 4], [14, 6], [0, 11], [-14, 6], [-28, 5]])}"/>${seeds([[-20, -9, 4.6], [-8, -14, 4.2], [6, -14, 4.4], [19, -9, 4.4], [-12, -2, 4.8], [2, -4, 4.8], [14, 0, 4.4]])}</g></g>`
const NUB = `<g class="nu"><path class="cu" d="M452 556C444 584 430 600 414 626"/><path class="cs" d="M452 556C444 584 430 600 414 626"/><g transform="translate(453 560) rotate(16)"><path class="cp" d="M-2 0C-24 -14 -20 -44 2 -70C4 -60 26 -30 8 -2Z"/><path class="cp" d="M-2 0C-20 -12 -20 -32 -10 -46C-2 -34 8 -20 4 0Z"/><path class="cp" d="M4 0C2 -16 8 -32 18 -40C22 -24 20 -8 8 0Z"/></g></g>`
// Bốn kiểu nền, mỗi ảnh một kiểu theo thứ tự: lụa viền chỉ vàng, nắng sớm, sóng nước vàng, lụa mềm
const wave = (y, a, l, p) => { const q = Array.from({ length: 9 }, (_, i) => [i * 100 - 100, y + Math.sin(i * l + p) * a + Math.sin(i * l * .47 + p * 2) * a * .5]); return `M${q[0][0]} ${R(q[0][1])}` + q.slice(1, -1).map((c, i) => `Q${c[0]} ${R(c[1])} ${(c[0] + q[i + 2][0]) / 2} ${R((c[1] + q[i + 2][1]) / 2)}`).join('') }
const silk = id => `<svg viewBox="0 0 600 680" preserveAspectRatio="none"><defs><linearGradient id="${id}n" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7fa08d"/><stop offset=".16" stop-color="#3b6a54"/><stop offset="1" stop-color="#1b3d2e"/></linearGradient></defs><g transform="rotate(-24 300 340) translate(-60 -90) scale(1.25)">${[-60, 60, 175, 300, 430, 560].map((y, i) => `<path class="fold" style="--k:${i};fill:url(#${id}n)" d="${wave(y, 34, .85, i * 1.3)}V${y + 260}H-100Z"/>`).join('')}</g></svg>`
const water = () => `<svg viewBox="0 0 600 680" preserveAspectRatio="none"><g class="lines">${Array.from({ length: 26 }, (_, i) => `<path style="opacity:${(.16 + .3 * Math.abs(Math.sin(i * .33))).toFixed(2)}" d="${wave(i * 29 - 40, 26 + i * .8, .72, i * .16)}"/>`).join('')}</g></svg>`
const GROUND = [id => `<div class="nen vien">${silk(id)}<b class="quang"></b></div>`, () => '<div class="nen"><b class="quang"></b><b class="tia"></b></div>', () => `<div class="nen">${water()}</div>`, id => `<div class="nen">${silk(id)}</div>`]
const lotus = (id, i) => `<div class="lot" aria-hidden="true"><i></i><i></i>${GROUND[i % 4](id)}<svg class="sen" viewBox="0 0 540 680" preserveAspectRatio="xMinYMax meet"><defs>
  <radialGradient id="${id}g" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="190"><stop offset=".08" class="g3"/><stop offset=".5" class="g2"/><stop offset=".95" class="g1"/></radialGradient>
  <linearGradient id="${id}v" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff0c9"/><stop offset=".45" stop-color="#d9b56f"/><stop offset=".7" stop-color="#f7e2ac"/><stop offset="1" stop-color="#b98f4a"/></linearGradient>
  <radialGradient id="${id}l" cx=".56" cy=".55" r=".62"><stop offset="0" stop-color="#f0d28c"/><stop offset=".5" stop-color="#cda256"/><stop offset="1" stop-color="#a67c3c"/></radialGradient>
  <linearGradient id="${id}s"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".6"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <mask id="${id}a" style="mask-type:alpha" maskUnits="userSpaceOnUse" x="150" y="420" width="380" height="230"><use href="#${id}f"/></mask></defs>
  <g style="--g:url(#${id}g);--v:url(#${id}v);--l:url(#${id}l)">${POD}${NUB}<g class="hoa">${stem('M326 592C336 616 334 640 322 660')}<g id="${id}f">${bloom(326, 588, .74)}</g><g mask="url(#${id}a)"><path class="gl" fill="url(#${id}s)" d="M340 420h70l-90 240h-70Z"/></g></g>${LEAF1}${LEAF2}<g class="bui">${[[262, 520, 2.2], [300, 486, 1.6], [338, 500, 2.4], [372, 478, 1.7], [402, 526, 2], [228, 552, 1.5]].map(([x, y, r], i) => `<circle cx="${x}" cy="${y}" r="${r}" style="--k:${i}"/>`).join('')}</g></g></svg></div>`
const slide = (b, i) => { const s = byId(b.service), h = i ? 'h2' : 'h1', d = b.until && lastDay(b.until)
  return `<div class="sl${b.color === 'hong' ? ' pk' : ''}${i ? '' : ' on'}"${i ? ' inert' : ''}><img ${i ? 'data-src' : 'src'}="${esc(b.photo)}" alt=""${b.focus ? ` style="object-position:${esc(b.focus)}"` : ''}>${lotus('lo' + i, i)}<div class="w"><div class="tx">
  <p class="eye">${s ? s.name : 'Vững trong chuyên môn, mềm trong chăm sóc'}</p><${h}>${esc(b.title)}</${h}>${b.offer ? `<p class="of">${esc(b.offer)}</p>` : ''}<p>${esc(b.text || s?.text || '')}</p>${d ? `<p class="til">Ưu đãi đến ${d.toLocaleDateString(EN ? 'en-GB' : 'vi-VN', { timeZone: 'UTC', day: 'numeric', month: EN ? 'long' : 'numeric', year: 'numeric' })}</p>` : ''}
  <div class="do"><button type="button" class="btn light" data-dialog="${s ? s.id : ''}"><span>Đặt lịch hẹn</span>${TWO}</button>${s ? `<a class="link" href="#dv-${s.id}">Tìm hiểu dịch vụ ${ic('go')}</a>` : ''}</div></div></div></div>` }
const PAUSE = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14"/></svg>'
const banners = () => { const a = (Array.isArray(X.banners) ? X.banners : []).filter(running); if (!a.length) return ''
  return `<section class="ban" id="ban" aria-roledescription="carousel" aria-label="Ưu đãi và dịch vụ nổi bật">${a.map(slide).join('')}${a.length > 1 ? `
  <button type="button" class="ar" data-ban="-1" aria-label="Trước"><svg class="i" viewBox="0 0 24 24"><path d="M14 6l-6 6 6 6"/></svg></button><button type="button" class="ar nx" data-ban="1" aria-label="Sau"><svg class="i" viewBox="0 0 24 24"><path d="M10 6l6 6-6 6"/></svg></button>
  <div class="dots"><div class="w">${a.map((_, i) => `<button type="button" data-at="${i}" aria-label="Ảnh ${i + 1}"${i ? '' : ' aria-current="true"'}><i></i></button>`).join('')}<button type="button" class="ps" id="bpause"></button></div></div>` : ''}</section>` }
const opening = () => { const b = banners(); return b ? `${b}<section class="hero"><div class="w">${pans()}</div></section>` : `<section class="hero"><div class="w"><div class="hd"><div><p class="eye">Vững trong chuyên môn, mềm trong chăm sóc</p><h1>Chăm sóc tận tâm, kiến tạo nụ cười</h1></div><div><p>Một nụ cười khỏe đẹp bắt đầu từ sự thấu hiểu, chăm sóc đúng cách và lựa chọn phương pháp điều trị phù hợp.</p>${book()}</div></div>${pans()}</div></section>` }

const VIEW = {
  'trang-chu': () => `${opening()}${film()}
    <section class="sec flat"><div class="w about"><div>${chip('tooth', 'Về Danama')}<h2>Nơi sức khỏe và thẩm mỹ nụ cười được trân trọng</h2><p class="lead">Thăm khám kỹ lưỡng, tư vấn rõ ràng và lựa chọn phương án phù hợp luôn là nguyên tắc được đề cao, từ khâu tiếp đón đến chăm sóc sau điều trị.</p><div class="nums">${numbers()}</div></div>
      <div class="blob"><img src="${PHOTO['tay-trang']}" alt="Khách hàng đang tẩy trắng răng"><div class="tag a"><small>Trước khi quyết định</small>Nghe rõ lợi ích, giới hạn và lưu ý</div><div class="tag b">Vô trùng khép kín</div></div></div></section>
    <section class="sec flat"><div class="w"><div class="sh">${chip('grid', 'Dịch vụ')}<h2>Khám, điều trị và thẩm mỹ răng miệng tại một nơi</h2></div>${bento()}</div></section>${sponsoring()}${showcase()}
    <section class="band"><div class="w"><div class="blob"><img src="${PHOTO['tong-quat']}" alt="Bác sĩ khám răng cho khách"></div><div>${chip('eye', 'Công nghệ')}<h2>Bác sĩ thấy rõ hơn, bạn thoải mái hơn</h2><ul class="dev">${TECH.slice(0, 4).map(([t, o, d]) => `<li><b>${t}</b><span>${o}</span><p>${d}</p></li>`).join('')}</ul><a class="btn light" href="#cong-nghe"><span>Xem công nghệ</span>${TWO}</a></div></div></section>
    <section class="sec"><div class="w"><div class="row"><div>${chip('users', 'Đội ngũ')}<h2>Bác sĩ Răng Hàm Mặt tận tâm</h2></div><a class="link" href="#gioi-thieu">Về chúng tôi ${ic('go')}</a></div>${team()}</div></section>${customers()}${pledges()}
    <section class="sec flat"><div class="w faq"><div>${chip('chat', 'Hỏi đáp')}<h2 style="margin-top:18px">Giải đáp trước khi bạn đến khám</h2><img class="pic" src="${PHOTO['rang-su']}" alt="Mão răng sứ"></div><div>${FAQ.map(([q, a], i) => `<details class="q"${i ? '' : ' open'}><summary>${q}${DOWN}</summary><p>${a}</p></details>`).join('')}</div></div></section>
    <section class="sec flat"><div class="w"><div class="row"><div>${chip('info', 'Kiến thức')}<h2>Hiểu đúng để chăm răng tốt hơn</h2></div><a class="link" href="#kien-thuc">Tất cả bài viết ${ic('go')}</a></div><div class="arts">${[1, 0, 2].map(i => article(POSTS[i])).join('')}</div><div class="mos"><div><h3>Tips chăm sóc răng</h3>${[4, 5, 6, 8, 10].map(more).join('')}</div><div><h3>Bài viết nổi bật</h3>${[3, 9, 7, 11].map(more).join('')}</div></div></div></section>${booking()}`,
  'tong-quat': () => group('Nha khoa tổng quát', 'Khám, phòng ngừa và điều trị bệnh lý răng miệng.', GEN),
  'tham-my': () => group('Nha khoa thẩm mỹ', 'Phục hình, chỉnh nha và cải thiện thẩm mỹ nụ cười.', AES),
  'gioi-thieu': () => sub('Giới thiệu', 'Nơi sức khỏe và thẩm mỹ nụ cười được trân trọng', `Nha khoa Danama ở ${esc(C.address)}, cung cấp dịch vụ chăm sóc sức khỏe răng miệng, phục hình và thẩm mỹ nha khoa.`, book()) +
    `<section class="sec flat"><div class="w about"><div class="blob"><img src="${X.clinicPhoto ? esc(X.clinicPhoto) : PHOTO['tong-quat']}" alt="Nha khoa Danama"><div class="tag b">Tư vấn trực tiếp 1:1</div></div><div>${chip('heart', 'Khách hàng là trung tâm')}<h2>Mỗi người một tình trạng răng miệng, một mong muốn</h2><p class="lead">Danama chú trọng trải nghiệm thăm khám từ tiếp đón, tư vấn đến điều trị và chăm sóc sau điều trị. Thăm khám kỹ lưỡng, tư vấn rõ ràng và lựa chọn phương án phù hợp luôn là nguyên tắc được đề cao.</p></div></div></section>
    <section class="sec flat"><div class="w vals two"><div class="box ring"><h3>Tầm nhìn</h3><p>Địa chỉ chăm sóc nha khoa đáng tin cậy tại Đà Nẵng, được khách hàng tin tưởng nhờ chất lượng chuyên môn, sự minh bạch và trải nghiệm chăm sóc chu đáo.</p></div><div class="box"><h3>Sứ mệnh</h3><p>Đồng hành cùng khách hàng bảo vệ sức khỏe răng miệng, cải thiện ăn nhai và gìn giữ nụ cười tự tin.</p></div></div></section>
    ${sponsoring()}<section class="sec flat"><div class="w"><div class="sh">${chip('award', 'Giá trị')}<h2>Nền tảng phục vụ tại Danama</h2></div><div class="vals">${VALUES.map(([t, d]) => `<div class="box"><h3>${t}</h3><p>${d}</p></div>`).join('')}</div></div></section>
    <section class="sec flat"><div class="w"><div class="sh">${chip('shield', 'Cam kết')}<h2>Điều bạn nhận được ở mỗi lần đến khám</h2></div><div class="grid">${PLEDGE.map(([, t, d]) => `<div class="box"><h3>${t}</h3><p>${d}</p></div>`).join('')}</div></div></section>
    <section class="sec flat"><div class="w"><div class="sh">${chip('users', 'Đội ngũ')}<div><h2>Bác sĩ Răng Hàm Mặt tận tâm</h2><p class="lead" style="margin:14px 0 18px">Bác sĩ đánh giá tình trạng răng miệng, giải thích rõ các lựa chọn điều trị và hướng dẫn khách hàng chăm sóc lâu dài.</p>${teamText}</div></div>${team()}</div></section>${booking()}`,
  'dich-vu': () => sub('Dịch vụ', 'Giải pháp nha khoa toàn diện', 'Mỗi phương án điều trị được tư vấn dựa trên tình trạng răng miệng và nhu cầu thực tế.', book()) + `<section class="sec flat"><div class="w grid">${SERVICES.filter(s => s.steps).map(card).join('')}</div></section><section class="sec flat"><div class="w"><div class="row"><h2>Dịch vụ điều trị và chăm sóc chuyên sâu khác</h2><div class="tabs" id="tabs">${['Tất cả', ...new Set(SERVICES.filter(s => !s.steps).map(s => s.group))].map((g, i) => `<button type="button" data-g="${i ? g : ''}" aria-pressed="${!i}">${g}</button>`).join('')}</div></div><div class="grid g4" id="others">${SERVICES.filter(s => !s.steps).map(card).join('')}</div></div></section>${booking()}`,
  'cong-nghe': () => sub('Công nghệ', 'Công nghệ nha khoa tại Danama', 'Hệ thống chẩn đoán và điều trị giúp bác sĩ thấy rõ hơn và giúp bạn thoải mái hơn.', book()) +
    `<section class="sec flat"><div class="w">${TECH.map(([t, o, d], i) => `<div class="mach">${photo(X.machines?.[i], t)}<article><h2>${t}</h2><p class="mut">Xuất xứ ${o}. ${d}</p>${checks(POINTS[i])}</article></div>`).join('')}</div></section><section class="sec flat"><div class="w"><div class="sh">${chip('shield', 'Vô trùng')}<h2>Quy trình kiểm soát vô trùng khép kín</h2></div>${sterile()}</div></section>${booking()}`,
  'cam-nhan': () => sub('Cảm nhận khách hàng', 'Cảm nhận khách hàng', '') + `<section class="sec flat"><div class="w"><div class="cus all">${people(8)}</div></div></section><section class="sec flat"><div class="w">${headRow('chat', 'Feedback', 'Khách hàng nói về Danama')}<div class="grid">${quotes(6)}</div></div></section><section class="sec flat"><div class="w">${headRow('play', 'Video', 'Video khách hàng')}<div class="cus vid all">${clips(6)}</div></div></section>${booking()}`,
  'kien-thuc': () => sub('Kiến thức nha khoa', 'Hiểu đúng về răng miệng, chăm sóc tốt hơn mỗi ngày', 'Các vấn đề nha khoa thường gặp và giải pháp điều trị.') +
    `<section class="sec flat"><div class="w"><div class="tools"><div class="tabs" id="atabs">${['Tất cả', ...new Set(POSTS.map(a => a.group))].map((g, i) => `<button type="button" data-g="${i ? g : ''}" aria-pressed="${!i}">${g}</button>`).join('')}</div><label class="sr" for="find">Tìm bài viết</label><input id="find" type="search" placeholder="Tìm bài viết"></div><div class="arts" id="alist"></div></div></section>`,
  'chinh-sach': () => sub(C.policy?.title || 'Chính sách dữ liệu cá nhân', C.policy?.title || 'Chính sách dữ liệu cá nhân', '') + `<section class="sec flat"><div class="w read">${C.policy ? C.policy.text.split('\n').filter(t => t.trim()).map(t => `<p>${esc(t)}</p>`).join('') : '<span class="empty"></span>'}</div></section>`,
  'lien-he': () => sub('Liên hệ', 'Chủ động chăm sóc nụ cười của bạn', 'Để lại thông tin hoặc liên hệ trực tiếp để được đội ngũ Danama hỗ trợ.') + booking() +
    `<section class="sec flat"><div class="w vals two"><div class="box ring"><h3>Đường đến Danama</h3><p>${esc(C.address)}</p><a class="link" target="_blank" rel="noopener" href="${mapUrl()}">Mở chỉ đường trên Google Maps ${ic('go')}</a></div><div class="box"><h3>Đơn vị vận hành</h3><p>Tên công ty: ${val('company')}</p><p>Mã số doanh nghiệp: ${val('tax_code')}</p><p>Email: ${val('email')}</p></div></div></section>`,
}
const reading = a => `<section class="sub"><div class="w">${crumb(['Kiến thức nha khoa', 'kien-thuc'], [a.title])}<div class="hd"><h1>${a.title}</h1><div><p class="eye">${a.group}</p><p>${a.summary}</p><p class="fine">${a.min} phút đọc</p></div></div></div></section>
  <section class="sec flat"><div class="w dg"><article class="read">${ppic(a)}${a.body.map(([h, ps]) => `<h2>${h}</h2>${ps.map(p => `<p>${p}</p>`).join('')}`).join('')}<p class="fine">Bài viết chỉ để tham khảo, không thay cho thăm khám trực tiếp.${a.source ? ` Nguồn: <a href="${a.source[1]}" target="_blank" rel="noopener">${a.source[0]}</a>.` : ''}</p></article><div class="paper">${form('Đăng ký tư vấn', 'Để lại thông tin, Danama sẽ gọi lại để tư vấn cho bạn.')}</div></div></section>
  <section class="sec flat"><div class="w"><div class="row"><h2>Bài viết khác</h2></div><div class="arts">${POSTS.filter(x => x !== a && x.group === a.group).slice(0, 3).map(article).join('')}</div></div></section>`
const detail = s => { F.service = s.id; return `<section class="sub"><div class="w">${crumb(['Dịch vụ', 'dich-vu'], [s.name])}<div class="dt"><div>${chip('tooth', s.group)}<h1>${s.name}</h1><p class="lead">${s.text}</p>${s.time ? `<div class="fact"><div><small>Thời gian dự kiến</small><span>${s.time}</span></div><div><small>Chính sách</small><span>${s.policy}</span></div></div>` : '<br>'}${book('Đặt lịch dịch vụ này')}</div>${PIC(s.id, s.name)}</div></div></section>
  <section class="sec flat"><div class="w dg"><div>${s.steps ? `<h2>Trường hợp phù hợp</h2>${checks(s.fit)}<h2>Quy trình tại Danama</h2><ol class="ord">${order(s.steps)}</ol><div class="note"><h3>Lưu ý từ bác sĩ</h3><p>${s.note}</p></div>` : `<h2>Trước khi điều trị</h2>${checks(['Bác sĩ khám và chụp phim khi cần', 'Bác sĩ giải thích các lựa chọn, thời gian và chi phí', 'Bạn quyết định rồi mới bắt đầu điều trị'])}`}</div><div class="paper">${form('Đăng ký tư vấn', 'Bác sĩ sẽ thăm khám trực tiếp, đánh giá tình trạng thực tế và tư vấn phương án phù hợp.')}</div></div></section>
  <section class="sec flat"><div class="w"><div class="row"><h2>Dịch vụ khác tại Danama</h2><a class="link" href="#dich-vu">Tất cả dịch vụ ${ic('go')}</a></div><div class="grid">${SERVICES.filter(x => x.steps && x !== s).slice(0, 3).map(card).join('')}</div></div></section>` }

const item = id => `<a href="#dv-${id}">${byId(id).name}</a>`
const MENU = [['Giới thiệu', 'gioi-thieu', '<a href="#gioi-thieu">Về chúng tôi</a><a href="#cong-nghe">Công nghệ</a><a href="#cam-nhan">Cảm nhận khách hàng</a>'], ['Tổng quát', 'tong-quat', GEN.map(item).join('')], ['Thẩm mỹ', 'tham-my', AES.map(item).join('')], ['Kiến thức', 'kien-thuc', ''], ['Liên hệ', 'lien-he', '']]
const frame = () => {
$('hours').innerHTML = `<span class="lbl">Giờ mở cửa: </span>${val('hours')}`
$('lang').innerHTML = EN ? '<a data-lang lang="vi" hreflang="vi" href="/">Tiếng Việt</a> <i>|</i> <b>English</b>' : '<b>Tiếng Việt</b> <i>|</i> <a data-lang lang="en" hreflang="en" href="/en">English</a>'
$('addr').innerHTML = `${esc(C.address)} <i>|</i> <a href="tel:${tel()}">${esc(C.phone)}</a>`
$('nav').innerHTML = MENU.map(([t, h, d]) => `<div><a href="#${h}">${t}</a>${d ? `<div class="dd">${d}</div>` : ''}</div>`).join('')
$('mnav').innerHTML = MENU.map(([t, h, d]) => `<a href="#${h}"><b>${t}</b></a>${d}`).join('')
$('bottom').innerHTML = `<footer class="foot"><div class="w"><div><img src="${document.querySelector('.logo img').src}" width="136" alt="Danama"><p class="say">Vững trong chuyên môn, mềm trong chăm sóc</p></div>
  <div><h2>Danama</h2><ul>${PAGES.slice(1).map(([h, t]) => `<li><a href="#${h}">${t}</a></li>`).join('')}</ul></div>
  <div><h2>Dịch vụ</h2><ul>${SERVICES.filter(s => s.steps).map(s => `<li>${item(s.id)}</li>`).join('')}</ul></div>
  <div><h2>Liên hệ</h2><a class="t" href="tel:${tel()}">${esc(C.phone)}</a><ul style="margin-top:8px"><li>${esc(C.address)}</li><li>Giờ mở cửa: ${val('hours')}</li><li>Email: ${val('email')}</li><li>Mã số doanh nghiệp: ${val('tax_code')}</li><li>Giấy phép hoạt động: ${X.licence ? esc(X.licence) : E0}</li></ul><a class="link" target="_blank" rel="noopener" href="${mapUrl()}">${ic('pin')}Mở chỉ đường</a></div>
  <div class="end"><span>© 2026 Nha khoa Danama. Đơn vị vận hành: ${val('company')}</span><a href="#chinh-sach">Chính sách dữ liệu cá nhân</a></div></div></footer>
  <div class="fl"><a class="call" href="tel:${tel()}">${ic('phone')}Gọi</a><button type="button" data-chat>${ic('chat')}Chat</button><button type="button" class="hot" data-dialog>${ic('cal')}Đặt lịch</button></div>
  <dialog id="dlg" aria-label="Đặt lịch hẹn"><button type="button" class="x" data-close aria-label="Đóng">×</button><div id="dform"></div></dialog>`
}

const openPan = p => { for (const x of p.parentNode.children) x.classList.toggle('on', x === p) }
const STILL = matchMedia('(prefers-reduced-motion:reduce)').matches
// Video chỉ tải và chạy khi hiện trên màn hình; người xem bấm dừng thì không tự chạy lại.
let held = STILL
const watch = new IntersectionObserver(a => { for (const { target: v, isIntersecting: on } of a) if (!on) v.pause(); else if (!held) v.play().catch(() => {}) }, { threshold: .35 })
const setFilm = () => { watch.disconnect(); const v = $('film'), b = $('fbtn'); if (!v) return
  const mark = () => { b.innerHTML = v.paused ? ic('play') : '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14M16 5v14"/></svg>'; b.setAttribute('aria-label', v.paused ? 'Phát video' : 'Dừng video') }
  v.muted = true; v.onplay = v.onpause = mark; watch.observe(v) }
// Băng chuyền cứ 5 giây trượt sang ảnh kế tiếp; dừng khi bấm nút dừng, khi dùng bàn phím trong băng chuyền, hoặc khi máy tắt hiệu ứng động.
const EVERY = 5000, GLIDE = { duration: 700, easing: 'cubic-bezier(.4,0,.2,1)' }
let rest = STILL, since = Date.now()
// Chỉ tải ảnh đang xem và hai ảnh kề bên, để đầu trang mở nhanh
const near = i => { const a = document.querySelectorAll('#ban .sl>img'); for (const k of [i, i + 1, i - 1]) { const m = a[(k + a.length) % a.length]; if (m?.dataset.src) { m.src = m.dataset.src; delete m.dataset.src } } }
const turn = (n, to) => { const b = $('ban'); if (!b) return
  const a = [...b.querySelectorAll('.sl')], was = a.findIndex(x => x.classList.contains('on')), i = to ?? (was + n + a.length) % a.length
  since = Date.now(); if (i === was) return
  near(i)
  const way = to === undefined ? n : i > was ? 1 : -1
  for (const x of a) for (const m of x.getAnimations()) m.cancel()
  a.forEach((x, k) => { x.classList.toggle('on', k === i); x.inert = k !== i })
  b.querySelectorAll('[data-at]').forEach((x, k) => k === i ? x.setAttribute('aria-current', 'true') : x.removeAttribute('aria-current'))
  if (STILL) return
  a[was].animate([{ visibility: 'visible', transform: 'none' }, { visibility: 'visible', transform: `translateX(${-100 * way}%)` }], GLIDE)
  a[i].animate([{ transform: `translateX(${100 * way}%)` }, { transform: 'none' }], GLIDE) }
const setBan = () => { since = Date.now(); const p = $('bpause'); if (!p) return
  near([...document.querySelectorAll('#ban .sl')].findIndex(x => x.classList.contains('on'))); $('ban').classList.toggle('rest', rest)
  p.innerHTML = rest ? ic('play') : PAUSE; p.setAttribute('aria-label', rest ? 'Tự chuyển ảnh' : 'Dừng chuyển ảnh') }
setInterval(() => { const b = $('ban'); if (!b || !$('bpause') || rest || document.hidden || $('dlg')?.open || b.querySelector(':focus-visible')) { since = Date.now(); return } if (Date.now() - since >= EVERY) turn(1) }, 100)
let from = null
document.addEventListener('touchstart', e => { from = e.target.closest('#ban') && $('bpause') ? [e.touches[0].clientX, e.touches[0].clientY] : null }, { passive: true })
document.addEventListener('touchend', e => { if (!from) return; const x = e.changedTouches[0].clientX - from[0], y = e.changedTouches[0].clientY - from[1]; from = null; if (Math.abs(x) > 45 && Math.abs(x) > Math.abs(y) * 1.5) turn(x < 0 ? 1 : -1) }, { passive: true })
let timer
const toast = t => { $('toast').textContent = t; $('toast').hidden = false; clearTimeout(timer); timer = setTimeout(() => { $('toast').hidden = true }, 3500) }
const list = () => { const t = document.querySelector('#atabs [aria-pressed=true]'), g = t.dataset.g, q = $('find').value.trim().toLowerCase()
  $('alist').innerHTML = POSTS.map(a => (!g || a.group === g) && w(a.title).concat(' ', w(a.summary)).toLowerCase().includes(q) ? article(a) : '').join('') || '<p>Không tìm thấy bài viết phù hợp.</p>'; links($('alist')) }
// Mỗi liên kết giữ tên trang trong data-h; có máy chủ thì hiện địa chỉ thật (/dich-vu/implant).
const links = root => { for (const a of root.querySelectorAll('a[href^="#"]')) { a.dataset.h = a.getAttribute('href').slice(1); if (LIVE) a.setAttribute('href', path(a.dataset.h)) } }
// Nút đổi ngôn ngữ luôn dẫn tới đúng trang đang xem.
const other = () => { const a = document.querySelector('[data-lang]'); if (a) a.setAttribute('href', LIVE ? pathOf(here(), !EN) : '#' + (EN ? '' : 'en/') + here()) }
const route = first => { if (first !== true) F.service = ''
  const h = here(), s = h.startsWith('dv-') && byId(h.slice(3)), b = h.startsWith('bv-') && POSTS.find(x => x.id === h.slice(3)), k = VIEW[h] ? h : b ? 'kien-thuc' : 'trang-chu'
  $('view').innerHTML = s ? detail(s) : b ? reading(b) : VIEW[k]()
  links($('view')); if (EN) english($('view'))
  other()
  for (const a of document.querySelectorAll('#nav>div>a')) a.toggleAttribute('aria-current', a.dataset.h === (s ? (GEN.includes(s.id) ? 'tong-quat' : 'tham-my') : k))
  document.querySelector('.menu').open = false
  if ($('dlg').open) $('dlg').close()
  if (k === 'kien-thuc' && !s && !b) list()
  if (first !== true) { document.title = k === 'trang-chu' && !s ? BRAND : `${$('view').querySelector('h1').textContent} | ${BRAND}`; scrollTo(0, 0) }
  times(); setFilm(); setBan() }
addEventListener(LIVE ? 'popstate' : 'hashchange', () => route())
const go = h => { if (LIVE) { history.pushState(null, '', path(h)); route() } else location.hash = (EN ? 'en/' : '') + h }

// Giờ trống thật của dịch vụ và ngày đã chọn, từ lịch của phòng khám. Dịch vụ chưa đặt được thì hỏi buổi mong muốn.
let asked = 0
const times = async (keep = '') => {
  const boxes = document.querySelectorAll('[data-k=time]'), real = LIVE && F.day && C.bookable.includes(F.service), n = ++asked
  F.time = ''
  const fill = t => boxes.forEach(b => { b.innerHTML = t; if (keep && [...b.options].some(o => o.value === keep)) { b.value = keep; F.time = keep } })
  if (!real) return fill('<option value="">Chọn buổi mong muốn</option>' + WISH)
  fill('<option value="">Đang tìm giờ trống…</option>')
  try {
    const r = await fetch(`${API}/slots?service=${F.service}&day=${F.day}`), j = await r.json()
    if (n !== asked) return
    if (!r.ok) throw 0
    fill(j.slots.length ? '<option value="">Chọn giờ trống</option>' + j.slots.map(s => `<option value="${s.start_at}">${s.time}</option>`).join('') : '<option value="">Ngày này hết giờ trống, chọn ngày khác hoặc buổi</option>' + WISH)
  } catch { if (n === asked) fill('<option value="">Chọn buổi mong muốn</option>' + WISH) } }

document.addEventListener('click', e => {
  if (!LIVE && e.target.closest('[data-lang]')) { e.preventDefault(); location.hash = e.target.closest('[data-lang]').getAttribute('href'); location.reload() }
  const ar = e.target.closest('[data-ban]'), at = e.target.closest('[data-at]'); if (ar) turn(+ar.dataset.ban); if (at) turn(0, +at.dataset.at)
  if (e.target.closest('#bpause')) { rest = !rest; setBan() }
  const dl = e.target.closest('[data-dialog]'); if (dl) { F.service = dl.dataset.dialog || (here().startsWith('dv-') ? here().slice(3) : ''); $('dform').innerHTML = form('Đặt lịch hẹn', 'Chọn dịch vụ và ngày để xem giờ còn trống.', 'd'); links($('dform')); times(); $('dlg').showModal() }
  if (e.target.closest('[data-close]') || e.target === $('dlg')) $('dlg').close()
  const sp = e.target.closest('[data-sp]'); if (sp) { $('sp').innerHTML = sponsors(+sp.dataset.sp); $('sp').querySelector('.li')?.focus({ preventScroll: true }) }
  const g = e.target.closest('[data-go]'); if (g) { const [id, n] = g.dataset.go.split(','), b = $(id), end = b.scrollLeft + b.clientWidth > b.scrollWidth - 8, start = b.scrollLeft < 8; b.scrollTo({ left: n > 0 ? (end ? 0 : b.scrollLeft + b.clientWidth) : (start ? b.scrollWidth : b.scrollLeft - b.clientWidth), behavior: STILL ? 'auto' : 'smooth' }) }
  const st = e.target.closest('[data-s],[data-p]'); if (st) { for (const b of st.parentNode.children) b.setAttribute('aria-pressed', b === st); if (st.dataset.s) { $('tiles').innerHTML = tiles(st.dataset.s); links($('tiles')) } else $('pbox').innerHTML = pledge(+st.dataset.p); return }
  if (e.target.closest('#fbtn')) { const v = $('film'); held = !v.paused; v.paused ? v.play() : v.pause() }
  const pan = e.target.closest('.pan'); if (pan && !pan.classList.contains('on')) openPan(pan)
  if (e.target.closest('[data-chat]')) { if (self.SpaWebchat) SpaWebchat.open(); else toast(LIVE ? 'Khung chat chưa sẵn sàng, vui lòng gọi điện.' : 'Chat hoạt động khi website chạy thật.') }
  const a = e.target.closest('a[data-h]'); if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); if (a.dataset.h === here()) { $('dlg').close(); scrollTo(0, 0) } else go(a.dataset.h) }
  const t = e.target.closest('.tabs button'); if (!t) return
  for (const b of t.parentNode.children) b.setAttribute('aria-pressed', b === t)
  if (t.parentNode.id === 'atabs') list(); else if (t.parentNode.id === 'tabs') $('others').innerHTML = SERVICES.filter(s => !s.steps && (!t.dataset.g || s.group === t.dataset.g)).map(card).join(''), links($('others')) })
document.addEventListener('input', e => { if (e.target.dataset.k) { F[e.target.dataset.k] = e.target.type === 'checkbox' ? (e.target.checked ? '1' : '') : e.target.value; if (['service', 'day'].includes(e.target.dataset.k)) times(); self.claude?.hot?.snapshot(() => F) } if (e.target.id === 'find') list() })
const thanks = (box, booked) => {
  const s = byId(F.service), at = booked ? new Date(booked) : null
  const when = at ? at.toLocaleString(EN ? 'en-GB' : 'vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', weekday: 'long', day: 'numeric', month: EN ? 'long' : 'numeric' }) : [(d => d && (d[2] || d[1]))(days().find(d => d[0] === F.day)), F.time.includes('T') ? '' : w(F.time)].filter(Boolean).join(', ')
  box.innerHTML = `<div class="ok" role="status" tabindex="-1"><h3>${booked ? 'Đã giữ giờ hẹn cho bạn' : 'Đã nhận yêu cầu tư vấn'}</h3><p>${esc(F.name.trim())} · ${w(s ? s.name : 'Tư vấn chung')}${when ? ' · ' + when : ''}</p><p>Danama sẽ gọi lại để xác nhận.</p>${LIVE ? '' : '<p class="fine">Đây là bản xem trước: thông tin chưa được gửi hay lưu lại.</p>'}</div>`
  box.firstChild.focus(); for (const k in F) F[k] = ''; key = newKey(); opened = Date.now() }
document.addEventListener('submit', async e => { e.preventDefault()
  const box = e.target.closest('[data-form]'), btn = box.querySelector('[type=submit]')
  if (btn.disabled) return
  const say = bad => { for (const k of ['name', 'phone', 'time', 'ok']) { box.querySelector(`[data-e=${k}]`).textContent = bad[k] || ''; box.querySelector(`[data-k=${k}]`).setAttribute('aria-invalid', !!bad[k]) }
    const x = Object.keys(bad).find(k => bad[k]); if (x) box.querySelector(`[data-k=${x}]`).focus(); return !!x }
  if (say({ name: F.name.trim().length > 1 ? '' : 'Nhập họ và tên', phone: /^((0|\+84)\d{9}|\+(?!84)[1-9]\d{7,14})$/.test(F.phone.replace(/[\s.()-]/g, '').replace(/^00/, '+')) ? '' : 'Nhập số điện thoại 10 chữ số', ok: F.ok ? '' : 'Cần bạn đồng ý để Danama liên hệ lại' })) return
  if (!LIVE) return thanks(box)
  const slot = F.time.includes('T') ? F.time : null, q = new URLSearchParams(location.search), label = btn.innerHTML
  btn.disabled = true; btn.textContent = 'Đang gửi…'
  try {
    const r = await fetch(`${API}/requests`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      submission_key: key, language: EN ? 'en' : 'vi', full_name: F.name, phone: F.phone, consent: true, service: F.service || null, interest: byId(F.service)?.name || null, start_at: slot,
      wish: slot ? null : [days().find(d => d[0] === F.day)?.[1], F.time].filter(Boolean).join(', ') || null, message: F.note || null, website: box.querySelector('[name=website]').value || null,
      elapsed_seconds: Math.round((Date.now() - opened) / 1000), page: location.pathname, utm_source: q.get('utm_source'), utm_campaign: q.get('utm_campaign') }) })
    const j = await r.json()
    if (r.ok) return thanks(box, j.booked ? j.start_at : null)
    if (j.error?.code === 'slot_taken') { await times(); return say({ time: 'Giờ này vừa có người đặt, vui lòng chọn giờ khác' }) }
    const f = j.error?.details?.fields
    if (f) return say({ name: f.full_name ? 'Kiểm tra lại họ và tên' : '', phone: f.phone ? 'Số điện thoại chưa đúng' : '', ok: f.consent ? 'Cần bạn đồng ý để Danama liên hệ lại' : '' })
    toast(r.status === 429 ? 'Bạn đã gửi nhiều lần, vui lòng chờ ít phút.' : 'Chưa gửi được, vui lòng thử lại hoặc gọi điện.')
  } catch { toast('Mất kết nối, thông tin vẫn còn trên trang. Vui lòng thử lại.') } finally { btn.disabled = false; if (btn.isConnected) btn.innerHTML = label } })
if (EN) {
  // Chữ tiếng Anh ghi kèm trong noi-dung.js: { role: "Chỉnh nha", role_en: "Orthodontics" }
  for (const o of ['banners', 'doctors', 'customers', 'feedback', 'videos'].flatMap(k => X[k] || [])) for (const k in o) if (typeof o[k + '_en'] === 'string') EN.words[String(o[k]).trim()] = o[k + '_en']
  english(document.body)
  new MutationObserver(all => { for (const m of all) if (m.type === 'childList') m.addedNodes.forEach(english); else put(m.target) })
    .observe(document.body, { subtree: true, childList: true, characterData: true, attributeFilter: ATTR })
}
const start = async d => { for (const k in F) if (typeof d?.[k] === 'string') F[k] = d[k]
  if (LIVE) try {
    const j = await (await fetch(API + '/info' + (EN ? '?lang=en' : ''), { signal: AbortSignal.timeout(4000) })).json()
    for (const k in C) if (j[k]) C[k] = j[k]
    if (C.chat) { const c = document.createElement('script'); c.src = '/api/v1/public/webchat/widget.js'; c.dataset.widget = C.chat; c.dataset.launcher = 'none'; if (EN) c.dataset.lang = 'en'; document.body.append(c) }
  } catch { /* trang vẫn dùng được với thông tin có sẵn */ }
  if (EN) C.phone = C.phone.replace(/^0/, '+84 ')
  frame(); links(document.body); route(true) }
if (self.claude?.hot?.ready) self.claude.hot.ready(start); else start(self.claude?.hot?.data)
}
