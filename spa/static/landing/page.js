// Sends the form of a landing page. The page itself is complete without this script.
(function () {
  'use strict'
  var form = document.getElementById('lead')
  if (!form) return
  var error = document.getElementById('error')
  var button = form.querySelector('button')
  var query = new URLSearchParams(location.search)
  var TEXT = {
    invalid_phone: 'Số điện thoại chưa đúng, anh/chị kiểm tra lại giúp.', name_required: 'Anh/chị điền họ tên giúp.',
    privacy_required: 'Anh/chị cần đồng ý với cách sử dụng thông tin trước khi gửi.',
    too_many_attempts: 'Anh/chị đã gửi nhiều lần. Vui lòng thử lại sau ít phút hoặc gọi trực tiếp.',
  }

  function fail(text) { error.textContent = text; error.hidden = false; error.focus() }

  form.addEventListener('submit', function (event) {
    event.preventDefault()
    error.hidden = true
    var data = new FormData(form)
    if (!data.get('agree')) return fail(TEXT.privacy_required)
    button.disabled = true
    fetch('/api/v1/public/landing/' + encodeURIComponent(form.dataset.slug) + '/lead', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        full_name: data.get('full_name') || '', phone: data.get('phone') || '', message: data.get('message') || null,
        service_id: data.get('service_id') || null, agree_privacy: true, marketing_consent: Boolean(data.get('marketing')),
        website: data.get('website') || '', utm_source: query.get('utm_source'), utm_medium: query.get('utm_medium'),
        utm_campaign: query.get('utm_campaign'),
      }),
    }).then(function (response) {
      return response.json().catch(function () { return {} }).then(function (body) {
        if (!response.ok) throw new Error(TEXT[(body.error || {}).code] || 'Chưa gửi được. Anh/chị thử lại hoặc gọi trực tiếp giúp.')
        var done = document.getElementById('done')
        done.textContent = body.message
        form.hidden = true
        done.hidden = false
        done.focus()
      })
    }).catch(function (problem) {
      button.disabled = false
      fail(problem instanceof TypeError ? 'Mất kết nối mạng. Anh/chị thử lại giúp.' : problem.message)
    })
  })
})()
