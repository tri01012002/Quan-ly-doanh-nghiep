// Web chat page shown inside the iframe that widget.js adds to the spa's website.
// Runs on the API's own origin: the conversation token stays here and never reaches the host page.
// Messages are inserted as text only (never HTML).
(function () {
  'use strict'

  var match = location.pathname.match(/^(.*)\/([^/]+)\/frame$/)
  if (!match) return
  var BASE = match[1]
  var KEY = decodeURIComponent(match[2])
  var STORE = 'spa-webchat:' + KEY
  var EMBEDDED = window.parent !== window
  var WAIT_MS = 60000
  var EN = new URLSearchParams(location.search).get('lang') === 'en'
  var T = EN ? {
    ai: 'AI assistant', staff: 'Our staff', sending: 'Sending…', typing: 'Replying', quick: ['Price list', 'I would like to book', 'Talk to a person'],
    fast: 'That was a little fast. Wait a moment, then tap to send again.', failed: 'Not sent. Tap to send again.',
    subAi: 'AI assistant · our staff help when needed', noticeAi: 'You are chatting with an AI assistant. Messages are stored so we can advise you and book your visit. ',
    notice: 'Messages are stored so we can advise you and book your visit. ', privacy: 'Privacy policy',
  } : {
    ai: 'Trợ lý ảo (AI)', staff: 'Nhân viên tư vấn', sending: 'Đang gửi…', typing: 'Đang trả lời', quick: ['Bảng giá dịch vụ', 'Tôi muốn đặt lịch', 'Gặp nhân viên tư vấn'],
    fast: 'Anh/chị nhắn hơi nhanh, chờ một chút rồi bấm để gửi lại.', failed: 'Chưa gửi được. Bấm để gửi lại.',
    subAi: 'Trợ lý ảo (AI) · nhân viên hỗ trợ khi cần', noticeAi: 'Bạn đang chat với trợ lý ảo (AI). Tin nhắn được lưu để spa tư vấn và đặt lịch. ',
    notice: 'Tin nhắn được lưu để spa tư vấn và đặt lịch. ', privacy: 'Chính sách bảo mật',
  }

  var $ = function (id) { return document.getElementById(id) }
  var log = $('log'); var input = $('input'); var sendButton = $('send'); var quick = $('quick')

  var state = {
    cfg: null,
    conv: readStore(),
    messages: [],
    ids: {},
    pending: [],
    open: !EMBEDDED,
    unread: 0,
    loaded: false,
    waitingSince: 0,
    timer: null,
  }

  // ------------------------------------------------------------------ storage / api

  function readStore() {
    try { return JSON.parse(localStorage.getItem(STORE)) || null } catch (e) { return null }
  }
  function writeStore(conv) {
    try { conv ? localStorage.setItem(STORE, JSON.stringify(conv)) : localStorage.removeItem(STORE) } catch (e) { /* storage blocked: keep in memory */ }
  }

  function call(path, options) {
    options = options || {}
    var headers = {}
    if (options.body) headers['Content-Type'] = 'application/json'
    if (state.conv) headers['X-Chat-Token'] = state.conv.token
    return fetch(BASE + path, {
      method: options.method || 'GET', headers: headers, credentials: 'omit', cache: 'no-store',
      body: options.body ? JSON.stringify(options.body) : undefined,
    }).then(function (res) {
      if (!res.ok) { var err = new Error('HTTP ' + res.status); err.status = res.status; throw err }
      return res.json()
    })
  }

  function newClientId() {
    var bytes = new Uint8Array(12)
    crypto.getRandomValues(bytes)
    return 'w' + Array.prototype.map.call(bytes, function (b) { return ('0' + b.toString(16)).slice(-2) }).join('')
  }

  function tell(type, extra) {
    if (!EMBEDDED) return
    var data = { source: 'spa-webchat', type: type }
    for (var k in extra) data[k] = extra[k]
    // Nothing private goes to the host page: only ready/unread/close signals.
    window.parent.postMessage(data, '*')
  }

  // ------------------------------------------------------------------ rendering

  function el(tag, className, text) {
    var node = document.createElement(tag)
    if (className) node.className = className
    if (text != null) node.textContent = text
    return node
  }

  function timeOf(iso) {
    var date = new Date(iso)
    if (isNaN(date)) return ''
    return date.toLocaleTimeString(EN ? 'en-GB' : 'vi-VN', { hour: '2-digit', minute: '2-digit' })
  }

  var WHO = { ai: T.ai, staff: T.staff }

  function render() {
    var nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 80
    log.textContent = ''
    var greeting = el('div', 'row')
    greeting.appendChild(el('div', 'who', state.cfg.ai_enabled ? WHO.ai : state.cfg.title))
    greeting.appendChild(el('div', 'bubble', state.cfg.greeting))
    log.appendChild(greeting)

    var previous = state.cfg.ai_enabled ? 'ai' : 'staff'
    state.messages.forEach(function (m) {
      var mine = m.direction === 'in'
      var row = el('div', 'row' + (mine ? ' mine' : '') + (m.sender_type === 'system' ? ' system' : ''))
      if (!mine && WHO[m.sender_type] && m.sender_type !== previous) row.appendChild(el('div', 'who', WHO[m.sender_type]))
      row.appendChild(el('div', 'bubble', m.text))
      row.appendChild(el('div', 'meta', timeOf(m.created_at)))
      log.appendChild(row)
      previous = mine ? previous : m.sender_type
    })
    state.pending.forEach(function (p) {
      var row = el('div', 'row mine pending')
      row.appendChild(el('div', 'bubble', p.text))
      if (p.status === 'failed') {
        var retry = el('button', 'meta failed', p.error)
        retry.type = 'button'
        retry.addEventListener('click', function () { deliver(p) })
        row.appendChild(retry)
      } else {
        row.appendChild(el('div', 'meta', T.sending))
      }
      log.appendChild(row)
    })
    if (isWaiting()) {
      var typing = el('div', 'row')
      var dots = el('div', 'bubble typing')
      dots.setAttribute('aria-label', T.typing)
      dots.appendChild(el('i')); dots.appendChild(el('i')); dots.appendChild(el('i'))
      typing.appendChild(dots)
      log.appendChild(typing)
    }
    renderQuick()
    if (nearBottom || state.pending.length) log.scrollTop = log.scrollHeight
  }

  function isWaiting() {
    if (!state.cfg.ai_enabled || !state.waitingSince || Date.now() - state.waitingSince > WAIT_MS) return false
    var last = state.messages[state.messages.length - 1]
    if (!last || last.direction !== 'in') return false
    // After a staff member has joined, replies come from people: no "typing" promise.
    return !state.messages.some(function (m) { return m.sender_type === 'staff' })
  }

  function renderQuick() {
    quick.textContent = ''
    if (!state.cfg.ai_enabled || state.messages.length || state.pending.length) return
    T.quick.forEach(function (text) {
      var button = el('button', null, text)
      button.type = 'button'
      button.addEventListener('click', function () { send(text) })
      quick.appendChild(button)
    })
  }

  // ------------------------------------------------------------------ messages

  function add(list, countUnread) {
    var added = false
    list.forEach(function (m) {
      if (state.ids[m.id]) return
      state.ids[m.id] = true
      state.messages.push(m)
      added = true
      if (m.direction === 'out') {
        state.waitingSince = 0
        if (countUnread && !state.open) state.unread += 1
      }
    })
    if (added) {
      render()
      tell('unread', { count: state.unread })
    }
  }

  function resetConversation() {
    state.conv = null
    writeStore(null)
    state.messages = []
    state.ids = {}
    render()
  }

  function send(text) {
    text = text.trim()
    if (!text) return
    var item = { cid: newClientId(), text: text, status: 'sending' }
    state.pending.push(item)
    deliver(item)
  }

  function deliver(item) {
    item.status = 'sending'
    render()
    var ready = state.conv ? Promise.resolve() : call('/' + encodeURIComponent(KEY) + '/conversations', { method: 'POST', body: {} })
      .then(function (c) { state.conv = { id: c.conversation_id, token: c.token }; writeStore(state.conv) })
    ready.then(function () {
      return call('/conversations/' + encodeURIComponent(state.conv.id) + '/messages', {
        method: 'POST', body: { text: item.text, client_message_id: item.cid },
      })
    }).then(function (message) {
      state.pending = state.pending.filter(function (p) { return p !== item })
      state.waitingSince = Date.now()
      add([message], false)
      render()
      schedule(1200)
    }).catch(function (err) {
      if (err.status === 401) resetConversation()
      item.status = 'failed'
      item.error = err.status === 429
        ? T.fast
        : T.failed
      render()
    })
  }

  function poll() {
    if (!state.conv) return Promise.resolve()
    var last = state.messages[state.messages.length - 1]
    var query = last ? '?after=' + encodeURIComponent(last.id) : ''
    return call('/conversations/' + encodeURIComponent(state.conv.id) + '/messages' + query)
      .then(function (list) { add(list, state.loaded); state.loaded = true })
      .catch(function (err) { if (err.status === 401 || err.status === 404) resetConversation() })
  }

  function delay() {
    if (document.hidden) return 30000
    if (state.open && isWaiting()) return 1500
    return state.open ? 4000 : 15000
  }

  function schedule(ms) {
    clearTimeout(state.timer)
    if (!state.conv) return
    state.timer = setTimeout(function () {
      poll().then(function () {
        if (state.waitingSince && !isWaiting()) render()  // drop the typing dots after WAIT_MS
        schedule(delay())
      })
    }, ms)
  }

  // ------------------------------------------------------------------ open / close

  function setOpen(open) {
    state.open = open
    if (open) {
      state.unread = 0
      tell('unread', { count: 0 })
      setTimeout(function () { grow(); input.focus() }, 50)  // measured now: while hidden the page has no width
      log.scrollTop = log.scrollHeight
    }
    schedule(open ? 300 : delay())
  }

  window.addEventListener('message', function (event) {
    if (event.source !== window.parent || !event.data || event.data.source !== 'spa-webchat') return
    if (event.data.type === 'open') setOpen(true)
    if (event.data.type === 'close') setOpen(false)
  })

  document.addEventListener('visibilitychange', function () { if (!document.hidden) schedule(300) })

  $('close').addEventListener('click', function () { tell('close') })
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') tell('close') })
  if (!EMBEDDED) $('close').hidden = true

  // ------------------------------------------------------------------ compose

  function grow() {
    input.style.height = 'auto'
    input.style.height = Math.min(input.scrollHeight + 2, 96) + 'px'
    input.style.overflowY = input.scrollHeight > 94 ? 'auto' : 'hidden'
    sendButton.disabled = !input.value.trim()
  }
  input.addEventListener('input', grow)
  input.addEventListener('keydown', function (e) {
    // Vietnamese keyboards compose characters: Enter while composing is not "send".
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
      e.preventDefault()
      $('compose').requestSubmit()
    }
  })
  $('compose').addEventListener('submit', function (e) {
    e.preventDefault()
    var text = input.value
    if (!text.trim()) return
    input.value = ''
    grow()
    send(text)
  })

  // ------------------------------------------------------------------ start

  if (EN) {
    document.documentElement.lang = 'en'
    document.title = 'Chat'
    input.placeholder = 'Type a message…'
    input.setAttribute('aria-label', 'Message')
    sendButton.setAttribute('aria-label', 'Send')
    log.setAttribute('aria-label', 'Messages')
    $('close').setAttribute('aria-label', 'Close the chat')
    $('unavailable').textContent = 'The chat is closed at the moment. Please call us.'
  }

  call('/' + encodeURIComponent(KEY) + '/config' + (EN ? '?lang=en' : '')).then(function (cfg) {
    state.cfg = cfg
    if (/^#[0-9a-f]{6}$/i.test(cfg.color)) document.documentElement.style.setProperty('--accent', cfg.color)
    $('title').textContent = cfg.title
    $('sub').textContent = cfg.ai_enabled ? T.subAi : T.staff
    var notice = $('notice')
    notice.appendChild(document.createTextNode(cfg.ai_enabled
      ? T.noticeAi
      : T.notice))
    if (cfg.privacy_url && /^https?:\/\//.test(cfg.privacy_url)) {
      var link = el('a', null, T.privacy)
      link.href = cfg.privacy_url
      link.target = '_blank'
      link.rel = 'noopener noreferrer'
      notice.appendChild(link)
    }
    $('chat').hidden = false
    grow()
    render()
    tell('ready', { color: cfg.color, title: cfg.title })
    if (state.conv) poll().then(function () { schedule(delay()) })
    else state.loaded = true
  }).catch(function () {
    $('unavailable').hidden = false
    tell('unavailable')
  })
})()
