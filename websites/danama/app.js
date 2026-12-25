{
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
const slot = (cls = '') => `<div class="slot ${cls}" aria-hidden="true"></div>`
const pic = (s, cls = 'pic') => PHOTO[s.id] ? `<img class="${cls}" src="${PHOTO[s.id]}" alt="${s.name}">` : art(s.art, s.name).replace('class="art"', `class="${cls}"`)
const PAGES = [['trang-chu', 'Trang chủ'], ['gioi-thieu', 'Giới thiệu'], ['dich-vu', 'Dịch vụ'], ['cong-nghe', 'Công nghệ'], ['cam-nhan', 'Cảm nhận khách hàng'], ['kien-thuc', 'Kiến thức'], ['lien-he', 'Liên hệ']]
// LIVE: máy chủ (spa/website.py) đứng sau. Mở như tệp xem trước thì form chỉ mô phỏng và địa chỉ dùng #.
const LIVE = document.documentElement.hasAttribute('data-live'), API = '/api/v1/site'
const C = { phone: '0935 668 313', address: '274 đường 2/9, Đà Nẵng', hours: '', email: '', company: '', tax_code: '', bookable: [], days_ahead: 14, chat: null, policy: null }
const val = k => C[k] ? esc(C[k]) : '<span class="empty"></span>'
const tel = () => C.phone.replace(/[^\d+]/g, '')
const path = h => h === 'trang-chu' ? '/' : '/' + h.replace(/^dv-/, 'dich-vu/').replace(/^bv-/, 'kien-thuc/')
const here = () => LIVE ? (location.pathname.replace(/^\/|\/$/g, '').replace(/^dich-vu\//, 'dv-').replace(/^kien-thuc\//, 'bv-') || 'trang-chu') : (location.hash.slice(1) || 'trang-chu')
const F = { name: '', phone: '', service: '', day: '', time: '', note: '', ok: '' }
let opened = Date.now()
const newKey = () => self.crypto?.randomUUID ? crypto.randomUUID() : Date.now() + Math.random().toString(16).slice(2)
let key = newKey()
const days = () => [...Array(C.days_ahead)].map((_, i) => { const d = new Date(); d.setDate(d.getDate() + i + 1); return [`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`, `${['Chủ nhật', 'Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7'][d.getDay()]}, ${d.getDate()}/${d.getMonth() + 1}`] })
const WISH = ['Buổi sáng', 'Buổi chiều', 'Buổi tối'].map(t => `<option>${t}</option>`).join('')
const esc = s => s.replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`)
const form = (title, text, note, p = 'f') => `<div class="form" data-form><h2 class="bar cap">${title}</h2><p>${text}</p><form novalidate>
  <div class="fld">${ic('user')}<label class="sr" for="${p}-name">Họ và tên</label><input id="${p}-name" data-k="name" placeholder="Họ và tên *" autocomplete="name" maxlength="120" value="${esc(F.name)}"><p class="err" data-e="name" role="alert"></p></div>
  <div class="fld">${ic('phone')}<label class="sr" for="${p}-phone">Số điện thoại</label><input id="${p}-phone" data-k="phone" type="tel" placeholder="Số điện thoại *" autocomplete="tel" maxlength="20" value="${esc(F.phone)}"><p class="err" data-e="phone" role="alert"></p></div>
  <div class="fld">${ic('grid')}<label class="sr" for="${p}-service">Dịch vụ</label><select id="${p}-service" data-k="service"><option value="">Chọn dịch vụ</option>${SERVICES.map(s => `<option value="${s.id}"${F.service === s.id ? ' selected' : ''}>${s.name}</option>`).join('')}<option value="khac"${F.service === 'khac' ? ' selected' : ''}>Tư vấn dịch vụ khác</option></select></div>
  <div class="fld">${ic('cal')}<label class="sr" for="${p}-day">Ngày đến khám</label><select id="${p}-day" data-k="day"><option value="">Chọn ngày</option>${days().map(([v, t]) => `<option value="${v}"${F.day === v ? ' selected' : ''}>${t}</option>`).join('')}</select></div>
  <div class="fld full">${ic('clock')}<label class="sr" for="${p}-time">Giờ đến khám</label><select id="${p}-time" data-k="time"><option value="">Chọn giờ</option>${WISH}</select><p class="err" data-e="time" role="alert"></p></div>
  ${note ? `<div class="full"><label class="sr" for="${p}-note">Ghi chú</label><textarea id="${p}-note" data-k="note" rows="3" maxlength="500" placeholder="Ghi chú (không bắt buộc): nhu cầu hoặc vấn đề răng miệng bạn đang quan tâm">${esc(F.note)}</textarea></div>` : ''}
  <div class="hp" aria-hidden="true"><label for="${p}-web">Website</label><input id="${p}-web" name="website" tabindex="-1" autocomplete="off"></div>
  <div class="full"><label class="check"><input type="checkbox" id="${p}-ok" data-k="ok"${F.ok ? ' checked' : ''}><span>Tôi đồng ý để Danama lưu thông tin này để liên hệ, theo <a href="#chinh-sach">chính sách dữ liệu</a>.</span></label><p class="err" data-e="ok" role="alert"></p></div>
  <button class="btn g full" type="submit">${ic('send')}Hẹn lịch tư vấn</button>
  <p class="fine full">Phòng khám sẽ gọi lại để xác nhận lịch hẹn với bạn.</p></form></div>`
const crumb = (...a) => `<nav class="crumb" aria-label="Đường dẫn"><a href="#trang-chu">Trang chủ</a>${a.map(([t, h]) => `<span>›</span>${h ? `<a href="#${h}">${t}</a>` : `<b>${t}</b>`}`).join('')}</nav>`
const sub = (c, eye, h, p, btn = '', cls = '') => `<section class="hero ${cls}"><div class="w sub">${crumb([c])}<div class="in"><p class="eye">${eye}</p><h1 class="bar">${h}</h1>${p ? `<p>${p}</p>` : ''}${btn}</div></div></section>`
const card = s => `<a class="svc" href="#dv-${s.id}">${pic(s)}<div><h3 class="bar">${s.name}</h3><p>${s.text}</p><span class="chip">Tìm hiểu chi tiết ${ic('go')}</span></div></a>`
const ppic = a => pic(PHOTO[a.pic] ? { id: a.pic, name: a.title } : { id: '-', art: a.pic, name: a.title })
const post = i => { const a = POSTS[i]; return `<a class="post" href="#bv-${a.id}">${ppic(a)}<div><h3>${a.title}</h3><small>${a.min} phút đọc</small><p>${a.summary}</p></div></a>` }
const article = a => `<a class="art-c" href="#bv-${a.id}">${ppic(a)}<div><p class="eye">${a.group}</p><h3>${a.title}</h3><p>${a.summary}</p><small>${ic('clock')}${a.min} phút đọc</small></div></a>`
const div = '<div class="dv" aria-hidden="true"><i></i>' + ic('tooth') + '<i></i></div>'
const head = t => div + `<h2 class="ct">${t}</h2>`
const book = t => `<button type="button" class="btn y" data-dialog="">${t}</button>`
const SHOW = [['rang-su', 'Bọc răng sứ', 'crown'], ['implant', 'Trồng Implant', 'implant'], ['nieng-rang', 'Niềng răng', 'braces'], ['tay-trang', 'Tẩy trắng', 'white'], ['tong-quat', 'Chăm sóc răng', 'scale']]
const show = id => { const s = byId(id); return `<a class="tile" href="#dv-${id}">${pic(s)}<b>${s.name}</b></a>` + slot('tile').repeat(7) }
const PLEDGE = [['shield', 'Quy trình vô trùng khép kín', 'Mỗi bộ dụng cụ qua bốn bước: ngâm khử khuẩn, rửa siêu âm, đóng gói chỉ thị màu, hấp tiệt trùng và lưu trữ.'], ['award', 'Bảo hành chính hãng minh bạch', 'Thẻ bảo hành theo vật liệu sứ và theo từng dòng trụ Implant.'], ['users', 'Bác sĩ tận tâm, tư vấn trực tiếp 1:1', 'Bác sĩ lắng nghe, giải thích lựa chọn điều trị và đồng hành chăm sóc sau điều trị.'], ['chat', 'Hội chẩn kỹ, tư vấn rõ ràng', 'Bạn được nghe lợi ích, giới hạn và những lưu ý cần thiết trước khi quyết định.'], ['tooth', 'Công nghệ nha khoa kỹ thuật số', 'CT Cone Beam OSSTEM, máy scan iTero (Invisalign), Piezotome và X-quang sensor kỹ thuật số.']]
const pledge = i => `<div><h3>${PLEDGE[i][1]}</h3><p>${PLEDGE[i][2]}</p>${book('Đăng ký tư vấn')}</div>${slot()}`
const cta = `<section class="cta"><div class="w"><div><h2>NỤ CƯỜI CỦA BẠN, SỰ QUAN TÂM CỦA CHÚNG TÔI</h2><p>Dù bạn muốn cải thiện thẩm mỹ nụ cười, phục hồi răng mất hay kiểm tra răng miệng định kỳ, Danama luôn sẵn sàng tiếp nhận nhu cầu tư vấn.</p></div>${book('Đặt lịch hẹn')}</div></section>`
const checks = a => a.map(x => `<li>${ic('check')}<span>${x}</span></li>`).join('')
const POINTS = [['Khảo sát mật độ xương hàm, dây thần kinh và xoang hàm', 'Hỗ trợ lập kế hoạch cấy ghép Implant và nhổ răng khôn', 'Hỗ trợ đánh giá răng ngầm và bệnh lý vùng chóp'], ['Quét toàn hàm trong vài phút, không cần vật liệu lấy dấu', 'Dùng cho khay niềng trong suốt, răng sứ và Veneer', 'Xem hướng dịch chuyển răng ngay trên màn hình'], ['Tác động lên mô cứng, hạn chế ảnh hưởng mô mềm', 'Giúp giảm chảy máu và sưng sau tiểu phẫu', 'Hỗ trợ quá trình lành thương'], ['Hiển thị hình ảnh chỉ sau vài giây chụp', 'Liều tia X ở mức thấp', 'Hỗ trợ phát hiện sâu kẽ, viêm quanh chóp và theo dõi điều trị'], ['Nệm ghế nâng đỡ tư thế trong những ca điều trị kéo dài', 'Đèn chiếu không hắt bóng, tay khoan giảm rung', 'Bố trí trong phòng điều trị riêng']]
const mapUrl = () => 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent('Nha khoa Danama ' + C.address)
const map = () => `<div class="map">${ic('pin')}<b>${esc(C.address)}</b><a class="more" target="_blank" rel="noopener" href="${mapUrl()}">Mở chỉ đường trên Google Maps</a></div>`

const GEN = ['tong-quat', 'noi-nha', 'rang-khon', 'thao-lap'], AES = ['rang-su', 'veneer', 'nieng-rang', 'implant', 'tay-trang', 'dinh-da']
const group = (t, d, ids) => sub(t, 'Dịch vụ', t, d) + `<section class="over"><div class="w"><div class="panel">${ids.map(id => card(byId(id))).join('')}</div></div></section>${cta}`
const VIEW = {
  'trang-chu': () => `<section class="ban"><div class="slides" id="slides" tabindex="0" aria-label="Banner">
      <div class="sl"><div class="w"><div><h1>Nha khoa Danama</h1><p class="q">Vững trong chuyên môn – Mềm trong chăm sóc</p>${book('Đặt lịch hẹn')}</div>${slot()}</div></div>
      <div class="sl b"><div class="w"><div><h2>Dịch vụ nha khoa</h2><ul class="lst">${SERVICES.filter(s => s.steps).map(s => `<li><a href="#dv-${s.id}">${s.name}<span>${s.time}</span></a></li>`).join('')}</ul></div>${slot()}</div></div></div>
      <button type="button" class="ar l" data-go="slides,-1" aria-label="Banner trước">‹</button><button type="button" class="ar r" data-go="slides,1" aria-label="Banner sau">›</button></section>
    <section class="sec"><div class="w why"><div><h2>Đội ngũ bác sĩ uy tín</h2><p class="s2">Tại sao nên chọn Nha khoa Danama</p><p>Mỗi khách hàng có tình trạng răng miệng và mong muốn khác nhau. Vì vậy, thăm khám kỹ lưỡng, tư vấn rõ ràng và lựa chọn phương án phù hợp luôn là nguyên tắc được đề cao, từ khâu tiếp đón, tư vấn đến điều trị và chăm sóc sau điều trị.</p>${book('Đặt lịch hẹn')}</div>${slot()}</div></section>
    <section class="pt"><div class="w">${head('Dịch vụ tại Nha khoa Danama')}<div class="big"><a href="#tong-quat">${pic(byId('tong-quat'))}<b>Nha khoa tổng quát</b></a><a href="#tham-my">${pic(byId('veneer'))}<b>Nha khoa thẩm mỹ</b></a></div></div></section>
    <section class="pt"><div class="w">${head('Nha khoa Danama')}<div class="stabs" id="stabs">${SHOW.map(([id, t, a], i) => `<button type="button" data-s="${id}" aria-pressed="${!i}">${t}${art(a, t)}</button>`).join('')}</div></div><div class="band"><div class="w"><div class="tiles" id="tiles">${show('rang-su')}</div>${book('Đăng ký tư vấn')}</div></div></section>
    <section class="pt grey"><div class="w">${head('Khách hàng tiêu biểu đã làm răng thẩm mỹ')}<div class="car"><button type="button" class="ar l" data-go="cus,-1" aria-label="Trước">‹</button><div class="cus" id="cus" tabindex="0" aria-label="Khách hàng tiêu biểu">${slot().repeat(6)}</div><button type="button" class="ar r" data-go="cus,1" aria-label="Sau">›</button></div></div></section>
    <section class="pt grey2"><div class="w">${head('Video khách hàng')}<div class="vid">${`<div class="slot" aria-hidden="true">${ic('play')}</div>`.repeat(6)}</div></div></section>
    <section class="pt"><div class="w">${div}<div class="pl"><div><h2>Cam kết của Nha khoa Danama</h2><div class="ptabs" id="ptabs">${PLEDGE.map(([ico, t], i) => `<button type="button" data-p="${i}" aria-pressed="${!i}" aria-label="${t}">${ic(ico)}</button>`).join('')}</div><div class="pbox" id="pbox">${pledge(0)}</div></div>${form('Đặt lịch hẹn qua hệ thống', esc(C.address), false)}</div></div></section>
    <section class="pt"><div class="w">${div}<div class="cols"><div><h2 class="ln">Tips chăm sóc răng – Kiến thức</h2>${[4, 5, 6, 8, 10].map(post).join('')}</div><div><h2 class="ln">Bài viết nổi bật</h2>${[1, 0, 2, 3, 9].map(post).join('')}</div></div></div></section>`,
  'tong-quat': () => group('Nha khoa tổng quát', 'Khám, phòng ngừa và điều trị bệnh lý răng miệng.', GEN),
  'tham-my': () => group('Nha khoa thẩm mỹ', 'Phục hình, chỉnh nha và cải thiện thẩm mỹ nụ cười.', AES),
  'gioi-thieu': () => sub('Giới thiệu', 'Nha khoa Danama', 'Chăm sóc tận tâm, kiến tạo nụ cười', 'Một nụ cười khỏe đẹp bắt đầu từ sự thấu hiểu, chăm sóc đúng cách và lựa chọn phương pháp điều trị phù hợp.', `<a class="btn y" href="#dich-vu">Khám phá dịch vụ</a>`, 'dark') +
    `<section class="sec"><div class="w about">${slot()}<div><h2 class="bar cap">Nơi sức khỏe và thẩm mỹ nụ cười được trân trọng</h2><p>Nha khoa Danama ở ${esc(C.address)}, cung cấp dịch vụ chăm sóc sức khỏe răng miệng, phục hình và thẩm mỹ nha khoa.</p><p>Danama lấy khách hàng làm trung tâm, chú trọng trải nghiệm thăm khám từ tiếp đón, tư vấn đến điều trị và chăm sóc sau điều trị.</p><p>Mỗi khách hàng có tình trạng răng miệng và mong muốn khác nhau. Vì vậy, thăm khám kỹ lưỡng, tư vấn rõ ràng và lựa chọn phương án phù hợp luôn là nguyên tắc được đề cao.</p></div></div></section>
    <section class="t" style="padding-block:40px"><div class="w"><div class="vm"><div><span class="ic">${ic('eye')}</span><div><h3>TẦM NHÌN</h3><b>Địa chỉ chăm sóc nha khoa đáng tin cậy tại Đà Nẵng.</b><p>Được khách hàng tin tưởng nhờ chất lượng chuyên môn, sự minh bạch và trải nghiệm chăm sóc chu đáo.</p></div></div><div><span class="ic">${ic('flag')}</span><div><h3>SỨ MỆNH</h3><b>Chăm sóc sức khỏe răng miệng, gìn giữ nụ cười tự tin.</b><p>Đồng hành cùng khách hàng bảo vệ sức khỏe răng miệng, cải thiện ăn nhai và thẩm mỹ nụ cười.</p></div></div></div></div></section>
    <section class="sec"><div class="w core"><div><h2 class="bar cap">Giá trị cốt lõi</h2><p style="margin-top:14px">Nền tảng phục vụ tại Nha khoa Danama.</p></div><ul>${VALUES.map(([t, d], i) => `<li><span class="ic">${ic(['award', 'heart', 'shield', 'up'][i])}</span><h3 class="cap">${t}</h3><p>${d}</p></li>`).join('')}</ul></div></section>
    <section class="sec t"><div class="w"><h2 class="bar cap">Đội ngũ bác sĩ</h2><div class="team">${slot()}<div><h2 class="bar">Bác sĩ Răng Hàm Mặt tận tâm</h2><p>Bác sĩ đánh giá tình trạng răng miệng, giải thích rõ các lựa chọn điều trị và hướng dẫn khách hàng chăm sóc lâu dài.</p><ul>${checks(['Răng sứ thẩm mỹ, dán sứ Veneer, cấy ghép Implant, chỉnh nha và nha khoa tổng quát', 'Cập nhật kỹ thuật và công nghệ điều trị', 'Tư vấn trực tiếp 1:1, minh bạch phác đồ và đồng hành sau điều trị'])}</ul><a class="btn y" href="#lien-he">Đặt lịch cùng bác sĩ</a></div></div></div></section>${cta}`,
  'dich-vu': () => `<section class="hero"><div class="w sub" style="padding-bottom:96px"><div class="in"><p class="eye">Dịch vụ nha khoa tại Danama</p><h1 class="bar">Giải pháp nha khoa toàn diện</h1><p>Khám phá các dịch vụ chăm sóc, phục hình và thẩm mỹ răng miệng. Mỗi phương án điều trị được tư vấn dựa trên tình trạng răng miệng và nhu cầu thực tế.</p><a class="btn y" href="#lien-he">Đặt lịch hẹn</a></div></div></section>
    <section class="over"><div class="w"><div class="panel">${SERVICES.filter(s => s.steps).map(card).join('')}</div><div class="oth"><h2 class="bar cap">Dịch vụ điều trị và chăm sóc chuyên sâu khác</h2><div class="tabs" id="tabs">${['Tất cả', ...new Set(SERVICES.filter(s => !s.steps).map(s => s.group))].map((g, i) => `<button type="button" aria-pressed="${!i}">${g}</button>`).join('')}</div></div><div class="two" id="others">${SERVICES.filter(s => !s.steps).map(card).join('')}</div></div></section>${cta}`,
  'cong-nghe': () => sub('Công nghệ', 'Công nghệ nha khoa', 'Công nghệ nha khoa hiện đại tại Danama', 'Hệ thống chẩn đoán và điều trị giúp bác sĩ thấy rõ hơn và giúp bạn thoải mái hơn.', `<a class="btn y" href="#lien-he">Đặt lịch thăm khám</a>`) +
    `<section class="sec"><div class="w"><div>${TECH.map(([t, o, d], i) => `<article class="mach"><div><h2><span class="no">${i + 1}</span>${t}</h2><span class="chip">Xuất xứ: <b>${o}</b></span><p>${d}</p><ul>${checks(POINTS[i])}</ul></div>${slot()}</article>`).join('')}</div><h2 class="bar cap" style="margin-top:56px">Quy trình kiểm soát vô trùng khép kín</h2><ol class="steps four">${STERILE.map(([t, d], i) => `<li><span class="no">${i + 1}</span><h3>${t}</h3><p>${d}</p></li>`).join('')}</ol></div></section>${cta}`,
  'cam-nhan': () => sub('Cảm nhận khách hàng', 'Khách hàng', 'Cảm nhận khách hàng', '') + `<section class="sec"><div class="w"><div class="tiles">${slot('tile').repeat(8)}</div></div></section>${cta}`,
  'kien-thuc': () => sub('Kiến thức nha khoa', 'Kiến thức nha khoa', 'Hiểu đúng về răng miệng, chăm sóc tốt hơn mỗi ngày', 'Tìm hiểu các vấn đề nha khoa thường gặp và giải pháp điều trị.') +
    `<section class="sec"><div class="w"><div class="tools"><div class="tabs" id="atabs">${['Tất cả', ...new Set(POSTS.map(a => a.group))].map((g, i) => `<button type="button" aria-pressed="${!i}">${g}</button>`).join('')}</div><div class="find">${ic('search')}<label class="sr" for="find">Tìm bài viết</label><input id="find" type="search" placeholder="Tìm kiếm bài viết"></div></div><div class="arts" id="alist"></div></div></section>`,
  'chinh-sach': () => sub(C.policy?.title || 'Chính sách dữ liệu cá nhân', 'Danama', C.policy?.title || 'Chính sách dữ liệu cá nhân', '') + `<section class="sec"><div class="w read">${C.policy ? C.policy.text.split('\n').filter(t => t.trim()).map(t => `<p>${esc(t)}</p>`).join('') : '<span class="empty"></span>'}</div></section>`,
  'lien-he': () => sub('Liên hệ', 'Liên hệ và đặt lịch tư vấn', 'Chủ động chăm sóc nụ cười của bạn', 'Để lại thông tin hoặc liên hệ trực tiếp để được đội ngũ Danama hỗ trợ.') +
    `<section class="sec"><div class="w cont"><div><div class="inf">${ic('pin')}<h3>ĐỊA CHỈ PHÒNG KHÁM</h3><b>${esc(C.address)}</b></div><div class="inf">${ic('phone')}<h3>ĐIỆN THOẠI</h3><b><a href="tel:${tel()}">${esc(C.phone)}</a></b></div><div class="inf">${ic('clock')}<h3>GIỜ MỞ CỬA</h3>${val('hours')}</div><div class="inf">${ic('shield')}<h3>ĐƠN VỊ VẬN HÀNH</h3>${val('company')}</div>${map()}</div>${form('Đăng ký tư vấn và đặt lịch', 'Điền thông tin bên dưới, Danama sẽ gọi lại để xác nhận khung giờ thuận tiện cho bạn.', true)}</div></section>`,
}
const reading = a => `<section class="hero"><div class="w sub">${crumb(['Kiến thức nha khoa', 'kien-thuc'], [a.title])}<div class="in"><p class="eye">${a.group} · ${a.min} phút đọc</p><h1 class="bar">${a.title}</h1><p>${a.summary}</p></div></div></section>
  <section class="sec"><div class="w dgrid"><article class="read">${ppic(a)}${a.body.map(([h, ps]) => `<h2>${h}</h2>${ps.map(p => `<p>${p}</p>`).join('')}`).join('')}<p class="fine">Bài viết chỉ để tham khảo, không thay cho thăm khám trực tiếp.${a.source ? ` Nguồn: <a href="${a.source[1]}" target="_blank" rel="noopener">${a.source[0]}</a>.` : ''}</p></article>${form('Đăng ký tư vấn', 'Để lại thông tin, Danama sẽ gọi lại để tư vấn cho bạn.', true)}</div></section>
  <section class="sec t"><div class="w"><h2 class="bar" style="margin-bottom:24px">Bài viết khác</h2><div class="arts">${POSTS.filter(x => x !== a && x.group === a.group).slice(0, 3).map(article).join('')}</div></div></section>`
const detail = s => { F.service = s.id; return `<section class="hero"><div class="w sub">${crumb(['Dịch vụ', 'dich-vu'], [s.name])}<div class="dtop"><div><span class="chip">${s.group}</span><h1 class="bar">${s.name}</h1><p class="txt">${s.text}</p>${s.time ? `<div class="fact"><div>${ic('clock')}<span><small>Thời gian dự kiến</small>${s.time}</span></div><div>${ic('shield')}<span><small>Chính sách</small>${s.policy}</span></div></div>` : ''}<a class="btn y" href="#lien-he">Đặt lịch dịch vụ này</a></div>${pic(s)}</div></div></section>
  <section class="sec"><div class="w dgrid"><div>${s.steps ? `<h2 class="bar">Trường hợp phù hợp thực hiện</h2><ul class="fit">${checks(s.fit)}</ul><h2 class="bar">Quy trình thực hiện tại Danama</h2><ol class="steps">${s.steps.map(([t, d], i) => `<li><span class="no">${i + 1}</span><h3>${t}</h3><p>${d}</p></li>`).join('')}</ol><div class="note">${ic('info')}<div><h3>Lưu ý chuyên môn từ bác sĩ</h3><p>${s.note}</p></div></div>` : `<h2 class="bar">Trước khi điều trị</h2><ul class="fit">${checks(['Bác sĩ khám và chụp phim khi cần', 'Bác sĩ giải thích các lựa chọn, thời gian và chi phí', 'Bạn quyết định rồi mới bắt đầu điều trị'])}</ul>`}</div>${form('Đăng ký tư vấn', 'Bác sĩ sẽ thăm khám trực tiếp, đánh giá tình trạng thực tế và tư vấn phương án phù hợp.', true)}</div></section>
  <section class="sec t"><div class="w"><h2 class="bar" style="margin-bottom:24px">Các dịch vụ khác tại Danama</h2><div class="panel" style="margin:0">${SERVICES.filter(x => x.steps && x !== s).slice(0, 3).map(card).join('')}</div></div></section>` }

const item = id => `<a href="#dv-${id}">${byId(id).name}</a>`
const MENU = [['Giới thiệu', 'gioi-thieu', '<a href="#gioi-thieu">Về chúng tôi</a><a href="#cong-nghe">Công nghệ</a><a href="#cam-nhan">Cảm nhận khách hàng</a>'], ['Nha khoa tổng quát', 'tong-quat', GEN.map(item).join('')], ['Nha khoa thẩm mỹ', 'tham-my', AES.map(item).join('')], ['Tips chăm sóc răng', 'kien-thuc', ''], ['Liên hệ', 'lien-he', '']]
const frame = () => {
$('nav').innerHTML = MENU.map(([t, h, d]) => `<div><a href="#${h}">${t}</a>${d ? `<div class="dd">${d}</div>` : ''}</div>`).join('')
$('mnav').innerHTML = MENU.map(([t, h, d]) => `<a href="#${h}"><b>${t}</b></a>${d}`).join('')
$('bottom').innerHTML = `<footer class="foot"><div class="w"><div class="fl1"><span class="plate"><img src="${document.querySelector('.logo img').src}" alt="Danama"></span><a class="btn line" target="_blank" rel="noopener" href="${mapUrl()}">${ic('pin')}Mở chỉ đường</a><p><a href="#chinh-sach">Chính sách dữ liệu cá nhân</a></p><p>© 2026 Nha khoa Danama</p></div>
  <div><h2>Nha khoa Danama</h2><p>Tư vấn: <a href="tel:${tel()}">${esc(C.phone)}</a></p><a class="btn y" href="tel:${tel()}">${ic('phone')}${esc(C.phone)}</a><hr><p>${ic('pin')}<b>Địa chỉ:</b> ${esc(C.address)}</p><p><b>Giờ mở cửa:</b> ${val('hours')}</p><p><b>Email:</b> ${val('email')}</p><p><b>Đơn vị vận hành:</b> ${val('company')}</p><p><b>Mã số doanh nghiệp:</b> ${val('tax_code')}</p><p><b>Giấy phép hoạt động:</b> <span class="empty"></span></p></div></div></footer>
  <div class="fl"><a href="tel:${tel()}"><span>${ic('phone')}</span><em>Gọi</em></a><button type="button" data-chat><span>${ic('chat')}</span><em>Chat</em></button><button type="button" class="hot" data-dialog=""><span>${ic('cal')}</span><em>Đặt lịch</em></button></div>
  <dialog id="dlg" aria-label="Đặt lịch hẹn"><button type="button" class="x" data-close aria-label="Đóng">×</button><div id="dform"></div></dialog>`
  $('hours').innerHTML = val('hours')
}

let timer
const toast = t => { $('toast').textContent = t; $('toast').hidden = false; clearTimeout(timer); timer = setTimeout(() => { $('toast').hidden = true }, 3500) }
const list = () => { const g = document.querySelector('#atabs [aria-pressed=true]').textContent, q = $('find').value.trim().toLowerCase()
  $('alist').innerHTML = POSTS.map(a => (g === 'Tất cả' || a.group === g) && (a.title + a.summary).toLowerCase().includes(q) ? article(a) : '').join('') || '<p>Không tìm thấy bài viết phù hợp.</p>'; links($('alist')) }
// Mỗi liên kết giữ tên trang trong data-h; có máy chủ thì hiện địa chỉ thật (/dich-vu/implant).
const links = root => { for (const a of root.querySelectorAll('a[href^="#"]')) { a.dataset.h = a.getAttribute('href').slice(1); if (LIVE) a.setAttribute('href', path(a.dataset.h)) } }
const title0 = document.title
const route = first => { if (first !== true) F.service = ''
  const h = here(), s = h.startsWith('dv-') && byId(h.slice(3)), b = h.startsWith('bv-') && POSTS.find(x => x.id === h.slice(3)), k = VIEW[h] ? h : b ? 'kien-thuc' : 'trang-chu'
  $('view').innerHTML = s ? detail(s) : b ? reading(b) : VIEW[k]()
  links($('view'))
  for (const a of document.querySelectorAll('#nav>div>a')) a.toggleAttribute('aria-current', a.dataset.h === (s ? (GEN.includes(s.id) ? 'tong-quat' : 'tham-my') : k))
  document.querySelector('.menu').open = false
  if ($('dlg').open) $('dlg').close()
  if (k === 'kien-thuc' && !s && !b) list()
  if (first !== true) { document.title = k === 'trang-chu' && !s ? 'Nha khoa Danama' : `${$('view').querySelector('h1').textContent} | Nha khoa Danama`; scrollTo(0, 0) }
  times() }
addEventListener(LIVE ? 'popstate' : 'hashchange', () => route())
const go = h => { if (LIVE) { history.pushState(null, '', path(h)); route() } else location.hash = h }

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
  const w = e.target.closest('[data-wait]'); if (w) toast(w.dataset.wait)
  if (e.target.closest('[data-dialog]')) { F.service = here().startsWith('dv-') ? here().slice(3) : ''; $('dform').innerHTML = form('Đặt lịch hẹn', 'Để lại thông tin, Danama sẽ gọi lại để xác nhận lịch.', false, 'd'); links($('dform')); times(); $('dlg').showModal() }
  if (e.target.closest('[data-close]') || e.target === $('dlg')) $('dlg').close()
  const g = e.target.closest('[data-go]'); if (g) { const [id, n] = g.dataset.go.split(','), b = $(id), end = b.scrollLeft + b.clientWidth > b.scrollWidth - 8, start = b.scrollLeft < 8; b.scrollTo({ left: n > 0 ? (end ? 0 : b.scrollLeft + b.clientWidth) : (start ? b.scrollWidth : b.scrollLeft - b.clientWidth), behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }) }
  const st = e.target.closest('[data-s],[data-p]'); if (st) { for (const b of st.parentNode.children) b.setAttribute('aria-pressed', b === st); if (st.dataset.s) { $('tiles').innerHTML = show(st.dataset.s); links($('tiles')) } else $('pbox').innerHTML = pledge(+st.dataset.p) }
  if (e.target.closest('[data-chat]')) { if (self.SpaWebchat) SpaWebchat.open(); else toast(LIVE ? 'Khung chat chưa sẵn sàng, vui lòng gọi điện.' : 'Chat hoạt động khi website chạy thật.') }
  const a = e.target.closest('a[data-h]'); if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); if (a.dataset.h === here()) { $('dlg').close(); scrollTo(0, 0) } else go(a.dataset.h) }
  const t = e.target.closest('.tabs button'); if (!t) return
  for (const b of t.parentNode.children) b.setAttribute('aria-pressed', b === t)
  if (t.parentNode.id === 'atabs') list(); else $('others').innerHTML = SERVICES.filter(s => !s.steps && (t.textContent === 'Tất cả' || s.group === t.textContent)).map(card).join(''), links($('others')) })
document.addEventListener('input', e => { if (e.target.dataset.k) { F[e.target.dataset.k] = e.target.type === 'checkbox' ? (e.target.checked ? '1' : '') : e.target.value; if (['service', 'day'].includes(e.target.dataset.k)) times(); self.claude?.hot?.snapshot(() => F) } if (e.target.id === 'find') list() })
const thanks = (box, booked) => {
  const s = byId(F.service), at = booked ? new Date(booked) : null
  const when = at ? at.toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', weekday: 'long', day: 'numeric', month: 'numeric' }) : [days().find(d => d[0] === F.day)?.[1], F.time.includes('T') ? '' : F.time].filter(Boolean).join(', ')
  box.innerHTML = `<div class="ok" role="status" tabindex="-1"><h3>${booked ? 'Đã giữ giờ hẹn cho bạn' : 'Đã nhận yêu cầu tư vấn'}</h3><p>${esc(F.name.trim())} · ${s ? s.name : 'Tư vấn chung'}${when ? ' · ' + when : ''}</p><p>Danama sẽ gọi lại để xác nhận.</p>${LIVE ? '' : '<p class="fine">Đây là bản xem trước: thông tin chưa được gửi hay lưu lại.</p>'}</div>`
  box.firstChild.focus(); for (const k in F) F[k] = ''; key = newKey(); opened = Date.now() }
document.addEventListener('submit', async e => { e.preventDefault()
  const box = e.target.closest('[data-form]'), btn = box.querySelector('[type=submit]')
  if (btn.disabled) return
  const say = bad => { for (const k of ['name', 'phone', 'time', 'ok']) { box.querySelector(`[data-e=${k}]`).textContent = bad[k] || ''; box.querySelector(`[data-k=${k}]`).setAttribute('aria-invalid', !!bad[k]) }
    const x = Object.keys(bad).find(k => bad[k]); if (x) box.querySelector(`[data-k=${x}]`).focus(); return !!x }
  if (say({ name: F.name.trim().length > 1 ? '' : 'Nhập họ và tên', phone: /^(0|\+84)\d{9}$/.test(F.phone.replace(/[\s.-]/g, '')) ? '' : 'Nhập số điện thoại 10 chữ số', ok: F.ok ? '' : 'Cần bạn đồng ý để Danama liên hệ lại' })) return
  if (!LIVE) return thanks(box)
  const slot = F.time.includes('T') ? F.time : null, q = new URLSearchParams(location.search), label = btn.innerHTML
  btn.disabled = true; btn.textContent = 'Đang gửi…'
  try {
    const r = await fetch(`${API}/requests`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      submission_key: key, full_name: F.name, phone: F.phone, consent: true, service: F.service || null, interest: byId(F.service)?.name || null, start_at: slot,
      wish: slot ? null : [days().find(d => d[0] === F.day)?.[1], F.time].filter(Boolean).join(', ') || null, message: F.note || null, website: box.querySelector('[name=website]').value || null,
      elapsed_seconds: Math.round((Date.now() - opened) / 1000), page: location.pathname, utm_source: q.get('utm_source'), utm_campaign: q.get('utm_campaign') }) })
    const j = await r.json()
    if (r.ok) return thanks(box, j.booked ? j.start_at : null)
    if (j.error?.code === 'slot_taken') { await times(); return say({ time: 'Giờ này vừa có người đặt, vui lòng chọn giờ khác' }) }
    const f = j.error?.details?.fields
    if (f) return say({ name: f.full_name ? 'Kiểm tra lại họ và tên' : '', phone: f.phone ? 'Số điện thoại chưa đúng' : '', ok: f.consent ? 'Cần bạn đồng ý để Danama liên hệ lại' : '' })
    toast(r.status === 429 ? 'Bạn đã gửi nhiều lần, vui lòng chờ ít phút.' : 'Chưa gửi được, vui lòng thử lại hoặc gọi điện.')
  } catch { toast('Mất kết nối, thông tin vẫn còn trên trang. Vui lòng thử lại.') } finally { btn.disabled = false; if (btn.isConnected) btn.innerHTML = label } })
const start = async d => { for (const k in F) if (typeof d?.[k] === 'string') F[k] = d[k]
  if (LIVE) try {
    const j = await (await fetch(API + '/info', { signal: AbortSignal.timeout(4000) })).json()
    for (const k in C) if (j[k]) C[k] = j[k]
    if (C.chat) { const w = document.createElement('script'); w.src = '/api/v1/public/webchat/widget.js'; w.dataset.widget = C.chat; w.dataset.launcher = 'none'; document.body.append(w) }
  } catch { /* trang vẫn dùng được với thông tin có sẵn */ }
  frame(); links(document.body); route(true) }
if (self.claude?.hot?.ready) self.claude.hot.ready(start); else start(self.claude?.hot?.data)
}
