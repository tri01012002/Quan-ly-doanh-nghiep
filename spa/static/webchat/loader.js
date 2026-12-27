// Spa web chat loader. Add to the website (before </body>):
//   <script src="https://<api-domain>/api/v1/public/webchat/widget.js" data-widget="wc_..." async></script>
// Optional: data-position="left", data-launcher="none", data-lang="en" (chat window in English). The site can open the chat from its own button with window.SpaWebchat.open().
// The chat itself runs in an iframe on the API's domain; this script only draws the launcher button.
(function () {
  'use strict'
  var script = document.currentScript
  if (!script || window.SpaWebchat) return
  var key = script.getAttribute('data-widget')
  if (!key) return

  var src = new URL(script.src, location.href)
  var ORIGIN = src.origin
  var BASE = src.href.replace(/widget\.js(\?.*)?$/, '')
  var SIDE = script.getAttribute('data-position') === 'left' ? 'left' : 'right'
  var HIDDEN = script.getAttribute('data-launcher') === 'none'  // the site opens the chat from its own button
  var EN = script.getAttribute('data-lang') === 'en'
  var OPEN = EN ? 'Open the chat' : 'Mở khung chat tư vấn'
  var mobile = window.matchMedia('(max-width: 480px)')

  function css(node, styles) { for (var k in styles) node.style.setProperty(k, styles[k]); return node }

  var host = document.createElement('div')
  host.setAttribute('data-spa-webchat', '')
  var root = host.attachShadow ? host.attachShadow({ mode: 'closed' }) : host

  var panel = css(document.createElement('div'), {
    position: 'fixed', 'z-index': '2147483000', display: 'none', overflow: 'hidden', background: '#fff',
    'box-shadow': '0 12px 40px rgba(15, 23, 42, .25)',
  })
  var frame = css(document.createElement('iframe'), { width: '100%', height: '100%', border: '0', display: 'block' })
  frame.title = EN ? 'Chat' : 'Khung chat tư vấn'
  frame.src = BASE + encodeURIComponent(key) + '/frame' + (EN ? '?lang=en' : '')
  frame.setAttribute('referrerpolicy', 'no-referrer')
  panel.appendChild(frame)

  var launcher = css(document.createElement('button'), {
    position: 'fixed', bottom: '20px', 'z-index': '2147483000', width: '58px', height: '58px', padding: '0',
    border: '0', 'border-radius': '50%', cursor: 'pointer', color: '#fff', background: '#4f46e5',
    'box-shadow': '0 6px 20px rgba(15, 23, 42, .3)', display: 'none', 'align-items': 'center',
    'justify-content': 'center',
  })
  launcher.style.setProperty(SIDE, '20px')
  launcher.type = 'button'
  launcher.setAttribute('aria-label', OPEN)
  launcher.setAttribute('aria-expanded', 'false')
  var NS = 'http://www.w3.org/2000/svg'
  var icon = document.createElementNS(NS, 'svg')
  icon.setAttribute('viewBox', '0 0 24 24')
  icon.setAttribute('width', '28')
  icon.setAttribute('height', '28')
  icon.setAttribute('aria-hidden', 'true')
  var path = document.createElementNS(NS, 'path')
  path.setAttribute('fill', 'currentColor')
  path.setAttribute('d', 'M12 3C6.5 3 2 6.6 2 11c0 2.4 1.3 4.5 3.4 6L4.6 21l4.3-2.3c1 .2 2 .3 3.1.3 5.5 0 10-3.6 10-8s-4.5-8-10-8Z')
  icon.appendChild(path)
  launcher.appendChild(icon)
  var badge = css(document.createElement('span'), {
    position: 'absolute', top: '-2px', right: '-2px', 'min-width': '20px', height: '20px', padding: '0 5px',
    'border-radius': '10px', background: '#e11d48', color: '#fff', font: '600 12px/20px system-ui, sans-serif',
    'text-align': 'center', display: 'none', 'box-sizing': 'border-box',
  })
  launcher.appendChild(badge)

  root.appendChild(panel)
  root.appendChild(launcher)

  var isOpen = false

  function layout() {
    if (mobile.matches) {
      // On a phone the keyboard covers part of the page: fill only what is left, so the title and the field both stay visible.
      var view = window.visualViewport
      css(panel, { top: (view ? view.offsetTop : 0) + 'px', bottom: 'auto', left: '0', right: '0', width: '100%',
        height: view ? view.height + 'px' : '100%', 'border-radius': '0' })
      launcher.style.display = HIDDEN ? 'none' : isOpen || !ready ? 'none' : 'flex'
    } else {
      css(panel, {
        top: 'auto', bottom: '90px', width: '370px', height: 'min(600px, calc(100vh - 110px))', 'border-radius': '16px',
      })
      panel.style.setProperty(SIDE, '20px')
      panel.style.setProperty(SIDE === 'right' ? 'left' : 'right', 'auto')
      launcher.style.display = HIDDEN ? 'none' : ready ? 'flex' : 'none'
    }
  }

  function post(type) { if (frame.contentWindow) frame.contentWindow.postMessage({ source: 'spa-webchat', type: type }, ORIGIN) }

  function open() {
    if (!ready) return
    isOpen = true
    panel.style.display = 'block'
    launcher.setAttribute('aria-expanded', 'true')
    launcher.setAttribute('aria-label', EN ? 'Close the chat' : 'Thu nhỏ khung chat')
    layout()
    post('open')
  }

  function close() {
    isOpen = false
    panel.style.display = 'none'
    launcher.setAttribute('aria-expanded', 'false')
    launcher.setAttribute('aria-label', OPEN)
    layout()
    post('close')
    launcher.focus()
  }

  var ready = false
  window.addEventListener('message', function (event) {
    if (event.source !== frame.contentWindow || event.origin !== ORIGIN) return
    var data = event.data
    if (!data || data.source !== 'spa-webchat') return
    if (data.type === 'ready') {
      ready = true
      if (/^#[0-9a-f]{6}$/i.test(data.color)) launcher.style.background = data.color
      if (typeof data.title === 'string') launcher.title = (EN ? 'Chat with ' : 'Chat với ') + data.title
      layout()
    } else if (data.type === 'unread') {
      var count = Math.max(0, Math.min(99, Number(data.count) || 0))
      badge.textContent = String(count)
      badge.style.display = count && !isOpen ? 'block' : 'none'
    } else if (data.type === 'close') {
      close()
    } else if (data.type === 'unavailable') {
      ready = false
      layout()
    }
  })

  launcher.addEventListener('click', function () { isOpen ? close() : open() })
  if (mobile.addEventListener) mobile.addEventListener('change', layout)
  if (window.visualViewport) ['resize', 'scroll'].forEach(function (type) {
    window.visualViewport.addEventListener(type, function () { if (isOpen && mobile.matches) layout() })
  })
  layout()

  window.SpaWebchat = { open: open, close: close }
  if (document.body) document.body.appendChild(host)
  else document.addEventListener('DOMContentLoaded', function () { document.body.appendChild(host) })
})()
