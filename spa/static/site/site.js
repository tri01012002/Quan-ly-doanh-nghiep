// The contact form: one key per form, so pressing Send twice or refreshing never makes two enquiries.
(function () {
  var form = document.getElementById('lead')
  var words = JSON.parse(form.dataset.words)
  var button = form.querySelector('button')
  var result = document.getElementById('result')
  var opened = Date.now()
  var newKey = function () {
    return (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2)
  }
  var key = newKey()
  var query = new URLSearchParams(location.search)

  function show(fields) {
    form.querySelectorAll('.err').forEach(function (p) {
      var name = p.id.replace(/-err$/, '')
      var problem = fields[name]
      var input = document.getElementById(name)
      p.textContent = problem ? (words[problem] || words.invalid) : ''
      if (input) input.setAttribute('aria-invalid', problem ? 'true' : 'false')
    })
    var first = Object.keys(fields)[0]
    if (first && document.getElementById(first)) document.getElementById(first).focus()
  }

  form.addEventListener('submit', function (event) {
    event.preventDefault()
    if (button.disabled) return
    var data = new FormData(form)
    var body = { submission_key: key, language: form.dataset.lang, page: location.pathname,
      elapsed_seconds: Math.round((Date.now() - opened) / 1000), consent: data.has('consent'),
      marketing_consent: data.has('marketing_consent'),
      utm_source: query.get('utm_source'), utm_campaign: query.get('utm_campaign') }
    ;['full_name', 'phone', 'email', 'country', 'interest', 'branch_id', 'message', 'website'].forEach(function (name) {
      body[name] = (data.get(name) || '').trim() || null
    })
    button.disabled = true
    button.textContent = words.sending
    result.className = ''
    result.textContent = ''
    fetch(form.dataset.url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (res) { return res.json().then(function (json) { return { res: res, json: json } }) })
      .then(function (r) {
        if (r.res.ok) {
          show({})
          form.reset()
          key = newKey()
          opened = Date.now()
          result.textContent = words.ok
          return
        }
        var error = r.json.error || {}
        if (error.details && error.details.fields) { show(error.details.fields); return }
        result.className = 'bad'
        result.textContent = r.res.status === 429 ? words.busy : words.failed
      })
      .catch(function () { result.className = 'bad'; result.textContent = words.failed })
      .finally(function () { button.disabled = false; button.textContent = words.send })
  })
})()
