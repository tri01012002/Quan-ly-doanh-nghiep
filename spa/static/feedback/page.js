// Feedback page: reads the token from the address, shows the visit's services, sends the scores once.
(function () {
  'use strict'
  var token = decodeURIComponent(location.pathname.split('/').filter(Boolean).pop() || '')
  var api = '/api/v1/public/feedback/' + encodeURIComponent(token)
  var WORDS = { 1: 'Rất không hài lòng', 2: 'Không hài lòng', 3: 'Bình thường', 4: 'Hài lòng', 5: 'Rất hài lòng' }
  var $ = function (id) { return document.getElementById(id) }
  var chosen = {}

  function el(tag, attrs, text) {
    var node = document.createElement(tag)
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]) })
    if (text != null) node.textContent = text
    return node
  }
  function dmy(day) { return day.split('-').reverse().join('/') }
  function stars(n) { return '★★★★★'.slice(0, n) + '☆☆☆☆☆'.slice(0, 5 - n) }

  function show(state) {
    $('spa').textContent = state.spa + ' · ' + state.branch
    var name = state.customer_first_name ? ' ' + state.customer_first_name : ''
    $('lead').textContent = 'Chào' + name + ', cảm ơn bạn đã ghé spa ngày ' + dmy(state.visit_day) + '. Bạn thấy dịch vụ thế nào?'
    $('status').hidden = true
    if (state.answered) return thanks(state)
    if (state.expired) {
      $('status').hidden = false
      $('status').textContent = 'Link đánh giá này đã hết hạn. Cảm ơn bạn!'
      return
    }
    var box = $('items')
    state.items.forEach(function (item, index) {
      var card = el('div', { class: 'item' })
      card.appendChild(el('h2', null, item.service))
      card.appendChild(el('p', { class: 'who' }, 'Thực hiện: ' + item.employee))
      var group = el('fieldset')
      group.appendChild(el('legend', null, 'Chấm điểm ' + item.service))
      var row = el('div', { class: 'stars' })
      var hint = el('p', { class: 'hint', 'aria-live': 'polite' })
      var labels = []
      for (var n = 1; n <= 5; n++) {
        var id = 'r' + index + '_' + n
        var input = el('input', { type: 'radio', name: 'r' + index, id: id, value: String(n) })
        var label = el('label', { for: id, title: WORDS[n] }, '★')
        label.setAttribute('aria-label', n + ' sao: ' + WORDS[n])
        input.addEventListener('change', (function (score) {
          return function () {
            chosen[item.id] = score
            labels.forEach(function (l, i) { l.className = i < score ? 'on' : '' })
            hint.textContent = WORDS[score]
            $('error').hidden = true
          }
        })(n))
        row.appendChild(input)
        row.appendChild(label)
        labels.push(label)
      }
      group.appendChild(row)
      card.appendChild(group)
      card.appendChild(hint)
      var note = el('textarea', { maxlength: '1000', placeholder: 'Góp ý thêm (không bắt buộc)', 'aria-label': 'Góp ý cho ' + item.service })
      note.dataset.id = item.id
      card.appendChild(note)
      box.appendChild(card)
    })
    $('form').hidden = false
  }

  function thanks(state) {
    $('form').hidden = true
    $('thanks').hidden = false
    var low = false
    var list = $('given')
    list.textContent = ''
    state.items.forEach(function (item) {
      if (item.rating == null) return
      if (item.rating <= 3) low = true
      var li = el('li')
      li.appendChild(el('span', { class: 'score', 'aria-label': item.rating + ' sao' }, stars(item.rating)))
      li.appendChild(document.createTextNode(' ' + item.service + ' · ' + item.employee))
      list.appendChild(li)
    })
    $('sorry').hidden = !low
    if (state.google_review_url) {
      $('google').hidden = false
      $('google-link').href = state.google_review_url
    }
  }

  function fail(text) {
    $('status').hidden = false
    $('status').textContent = text
  }

  $('form').addEventListener('submit', function (event) {
    event.preventDefault()
    var notes = document.querySelectorAll('textarea[data-id]')
    var ratings = []
    var missing = false
    notes.forEach(function (t) {
      var score = chosen[t.dataset.id]
      if (!score) { missing = true; return }
      ratings.push({ id: t.dataset.id, rating: score, comment: t.value.trim() || null })
    })
    if (missing) {
      $('error').hidden = false
      $('error').textContent = 'Bạn chấm giúp số sao cho từng dịch vụ nhé.'
      return
    }
    $('send').disabled = true
    fetch(api, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ratings: ratings }) })
      .then(function (res) { return res.json().then(function (body) { return { ok: res.ok, body: body } }) })
      .then(function (r) {
        if (r.ok) return thanks(r.body)
        $('send').disabled = false
        $('error').hidden = false
        var code = r.body && r.body.error && r.body.error.code
        $('error').textContent = code === 'feedback_already_answered' ? 'Lượt ghé này đã được đánh giá. Cảm ơn bạn!'
          : code === 'feedback_expired' ? 'Link đánh giá đã hết hạn.' : 'Chưa gửi được, bạn thử lại giúp.'
      })
      .catch(function () {
        $('send').disabled = false
        $('error').hidden = false
        $('error').textContent = 'Không kết nối được, bạn thử lại giúp.'
      })
  })

  fetch(api)
    .then(function (res) { if (!res.ok) throw new Error(String(res.status)); return res.json() })
    .then(show)
    .catch(function () { fail('Link đánh giá không đúng hoặc đã bị xóa.') })
})()
