// Form đặt lịch. Bản xem trước: kiểm tra và tóm tắt ngay trên trang, chưa gửi đi đâu.
function bookingForm(root, clinic, times) {
  const now = new Date(), days = [...Array(7)].map((_, i) => new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1 + i))
  const dow = ['Chủ nhật', 'Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7']
  const full = d => `${dow[d.getDay()]}, ${d.getDate()}/${d.getMonth() + 1}/${d.getFullYear()}`
  root.innerHTML = `<form novalidate>
    <div class="f"><label for="b-service">Dịch vụ</label><select id="b-service"><option value="">Khám và tư vấn, chưa rõ dịch vụ</option>${SERVICES.map(s => `<option value="${s.id}">${s.name}</option>`).join('')}</select></div>
    <fieldset><legend>Ngày đến khám</legend><div class="days">${days.map((d, i) => `<label><input type="radio" name="b-day" id="b-day-${i}" value="${i}"${i ? '' : ' checked'}><span>${dow[d.getDay()]}<b>${d.getDate()}/${d.getMonth() + 1}</b></span></label>`).join('')}</div></fieldset>
    <fieldset><legend>Giờ hẹn <small>(giờ mẫu)</small></legend><div class="times">${times.map((t, i) => `<label><input type="radio" name="b-time" id="b-time-${i}" value="${t}"><span>${t}</span></label>`).join('')}</div><p class="err" id="e-time" role="alert"></p></fieldset>
    <div class="two"><div class="f"><label for="b-name">Họ và tên</label><input id="b-name" autocomplete="name" maxlength="120"><p class="err" id="e-name" role="alert"></p></div>
    <div class="f"><label for="b-phone">Số điện thoại</label><input id="b-phone" type="tel" inputmode="tel" autocomplete="tel" maxlength="20"><p class="err" id="e-phone" role="alert"></p></div></div>
    <div class="f"><label for="b-note">Tình trạng răng hoặc lời nhắn (không bắt buộc)</label><textarea id="b-note" rows="2" maxlength="500"></textarea></div>
    <label class="check"><input type="checkbox" id="b-ok"><span>Tôi đồng ý để ${clinic} dùng thông tin này để liên hệ và tư vấn.</span></label><p class="err" id="e-ok" role="alert"></p>
    <button class="btn" type="submit">Gửi yêu cầu đặt lịch</button><p class="note">Gửi yêu cầu chưa phải là lịch đã xác nhận. Phòng khám sẽ gọi lại để chốt giờ.</p></form><div class="done" role="status" tabindex="-1" hidden></div>`
  const $ = id => root.querySelector('#' + id), form = root.querySelector('form'), done = root.querySelector('.done')
  form.addEventListener('submit', e => {
    e.preventDefault()
    const time = root.querySelector('[name=b-time]:checked'), name = $('b-name').value.trim(), phone = $('b-phone').value.replace(/[\s.-]/g, '')
    const bad = { time: time ? '' : 'Chọn một giờ hẹn', name: name.length > 1 ? '' : 'Nhập họ và tên', phone: /^(0|\+84)\d{9}$/.test(phone) ? '' : 'Nhập số điện thoại 10 chữ số', ok: $('b-ok').checked ? '' : 'Cần bạn đồng ý để phòng khám liên hệ lại' }
    for (const k in bad) $('e-' + k).textContent = bad[k]
    for (const k of ['name', 'phone', 'ok']) $('b-' + k).setAttribute('aria-invalid', !!bad[k])
    const first = Object.keys(bad).find(k => bad[k])
    if (first) return (first === 'time' ? $('b-time-0') : $('b-' + first)).focus()
    const s = byId($('b-service').value), day = days[+root.querySelector('[name=b-day]:checked').value]
    done.innerHTML = '<h3>Đã nhận yêu cầu của bạn</h3><p></p><p>Phòng khám sẽ gọi lại để xác nhận giờ hẹn.</p><p class="note">Đây là bản xem trước: thông tin chưa được gửi hay lưu lại.</p><button class="btn line" type="button">Đặt lịch khác</button>'
    done.querySelector('p').textContent = `${s ? s.name : 'Khám và tư vấn'}, ${time.value} ${full(day)}. Người đặt: ${name}.`
    form.hidden = true; done.hidden = false; done.focus()
    done.querySelector('button').onclick = () => { form.reset(); done.hidden = true; form.hidden = false; $('b-service').focus() }
  })
  // Nút "Đặt lịch" ở mọi nơi trên trang chọn sẵn dịch vụ.
  document.addEventListener('click', e => { const a = e.target.closest('[data-book]'); if (a) { done.hidden = true; form.hidden = false; $('b-service').value = a.dataset.book } })
}
