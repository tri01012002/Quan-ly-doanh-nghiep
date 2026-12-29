// Cuộc trò chuyện với trợ lý, bằng chữ hoặc giọng nói. Hiểu câu: bot.js. Từ ngữ từng thứ tiếng: bot-lang.js.
// Có khóa AI (cfg.ai): Claude trò chuyện và cho biết khách muốn gì (spa/services/app_chat.py), còn giờ trống, lịch hẹn, phác đồ, số tiền vẫn do
// app tra và nói. Claude không trả lời được, hoặc chưa có khóa: trợ lý tự trả lời bằng câu soạn sẵn như trước.
let lang = LANGS[store.get('apec.lang')] ? store.get('apec.lang') : 'vi'
const L = () => TALK[lang], say = (html, chips = [], more = {}) => talk.push({ html, chips, lang, ...more }), mineSay = text => talk.push({ me: 1, html: esc(text), lang })
const chip = (text, act = 'say', data = {}) => ({ text, act, data }), chips = (...keys) => keys.map(k => chip(L().c[k]))
const lastChips = () => { const m = talk[talk.length - 1]; return (m && !m.me && m.chips) || [] }

// Tên dịch vụ, ngày, giờ, tiền theo thứ tiếng đang dùng. Bản "read" là để đọc thành tiếng.
const svcName = key => lang === 'vi' ? label(svc(key)).toLowerCase() : L().svc[key]
const locale = () => ({ en: 'en-GB', zh: 'zh-CN' })[lang] || LANGS[lang][1]
const dateIn = (key, opts) => new Intl.DateTimeFormat(locale(), { timeZone: TZ, ...opts }).format(noon(key))
const dayName = key => { const t = dayKey(); return key === t ? L().today : key === shift(t, 1) ? L().tomorrow : lang === 'vi' ? dayText(key) : dateIn(key, { weekday: 'long', day: 'numeric', month: 'long' }) }
const dayRead = key => lang === 'vi' && gapDays(key) > 1 ? `${wday(key)} ngày ${Number(key.slice(8))} tháng ${Number(key.slice(5, 7))}` : dayName(key)
const timeRead = t => { const h = Number(t.slice(0, 2)), m = Number(t.slice(3)); return lang === 'vi' ? `${h} giờ${m ? ' ' + m : ''}` : new Intl.DateTimeFormat(LANGS[lang][1], { hour: 'numeric', minute: 'numeric', hour12: true, timeZone: 'UTC' }).format(new Date(Date.UTC(2026, 0, 1, h, m))) }
const money = n => lang === 'vi' ? vnd(n) : new Intl.NumberFormat(locale()).format(n) + ' VND'
const dueDay = key => lang === 'vi' ? dmy(key) : dateIn(key, { day: 'numeric', month: 'long', year: 'numeric' })
const visitRead = b => L().at(svcName(b.key), dayRead(dayKey(b.start_at)), timeRead(hhmm(b.start_at)))
const visitCard = b => {
  if (lang === 'vi') return bookCard(b, 1)
  const k = dayKey(b.start_at)
  return `<article class="bk big"><div class="dt"><small>${dateIn(k, { weekday: 'short' })}</small><b>${Number(k.slice(8))}</b><small>${dateIn(k, { month: 'short' })}</small></div><div><b>${esc(b.key ? svcName(b.key) : b.service_name)}</b><span>${ic('clock', 16)}${hhmm(b.start_at)} – ${hhmm(b.end_at)}</span><span>${ic('user', 16)}${esc((b.staff_name || 'APEC').replace(/^BS\.\s*/, 'Dr. '))}</span></div></article>`
}
const withKey = b => ({ ...b, key: keyOf(b.service_id) })

function hello() { const [a, b] = L().hi(me.full_name.trim().split(/\s+/).pop()); say(`<h2>${esc(a)}<br><b>${b}</b></h2>${cfg.ai ? `<small class="ainote">${L().ai}</small>` : ''}`, chips('book', 'plan', 'pain', 'mine', 'hours', 'person'), { read: `${a} ${b}` }) }
const talkList = () => talk.map((m, i) => `<div class="m ${m.me ? 'me' : ''} ${i ? '' : 'first'}" lang="${m.lang}">${m.html}${m.chips?.length && i === talk.length - 1 ? `<div class="chips">${m.chips.map((c, n) => `<button data-do="chip" data-n="${n}">${esc(c.text)}</button>`).join('')}</div>` : ''}</div>`).join('') + (ask.busy ? '<div class="m dots"><i></i><i></i><i></i></div>' : '')
function showTalk() { const el = $('#talk'); if (!el) return; $('.orb').classList.toggle('sm', talk.length > 1); el.innerHTML = talkList(); $('#view').scrollTo({ top: 1e6, behavior: 'smooth' }) }
const settle = () => { ask.busy = false; showTalk(); Voice.turn() }

const sayBar = () => Voice.on ? `<div class="say live ${Voice.state}"><span class="orb sm" aria-hidden="true"><i></i></span><p aria-live="polite">${esc(Voice.heard || L().v[Voice.state] || '')}</p><button type="button" class="stop" data-do="voiceoff" aria-label="${L().v.stop}"><i></i></button></div>`
  : `<form class="say" data-form="say"><input name="q" autocomplete="off" placeholder="${esc(L().ask)}" aria-label="${esc(L().ask)}" maxlength="200" enterkeyhint="send" lang="${lang}"><button type="button" class="mic" data-do="voice" aria-label="${L().v.talk}">${ic('mic', 22)}</button><button class="snd" aria-label="${lang === 'vi' ? 'Gửi' : 'Send'}">${ic('send', 20)}</button></form>`
const showBar = () => { const el = $('#bar'); if (el) el.innerHTML = sayBar() }
const botPage = () => { if (!talk.length) hello(); return `<header class="top"><button class="sq" data-do="back" aria-label="Quay lại">${ic('back')}</button><button class="lang" data-do="langs" aria-label="Đổi ngôn ngữ, change language: ${LANGS[lang][0]}"><b>${L().title}</b><small>${LANGS[lang][0]}${ic('down2', 14)}</small></button><button class="sq" data-do="restart" aria-label="Bắt đầu lại">${ic('edit')}</button></header><section class="bot"><div class="orb ${talk.length > 1 ? 'sm' : ''}" aria-hidden="true"><i></i></div><div id="talk" aria-live="${Voice.on ? 'off' : 'polite'}">${talkList()}</div></section><div id="bar">${sayBar()}</div>` }
const langSheet = () => sheet(`<h2>Ngôn ngữ / Language</h2><div class="card list langs">${Object.entries(LANGS).map(([k, [n]]) => `<button data-do="lang" data-k="${k}" lang="${k}" aria-pressed="${k === lang}"><span><b>${n}</b></span>${k === lang ? ic('check', 20) : ''}</button>`).join('')}</div>`)
function setLang(k, quiet) { if (!LANGS[k] || k === lang) return; lang = k; store.set('apec.lang', k); if (quiet) return; if (talk.length <= 1) talk = []; else say(esc(L().hello), chips('book', 'plan')); draw() }

const failText = e => lang === 'vi' ? e.message : e.code === 'too_many_upcoming' ? L().err.many : /busy|unavailable|not_on_shift|too_soon|slot/.test(e.code || '') ? L().err.busy : L().err.other
const nameLang = () => { const t = $('.lang'); if (t) { t.querySelector('b').textContent = L().title; t.querySelector('small').innerHTML = LANGS[lang][0] + ic('down2', 14) } showBar() }
const moveLang = k => { if (k && k !== lang) { setLang(k, true); nameLang() } }
async function answer(text, preset) {
  if (!preset) moveLang(Bot.guess(text, lang))
  const q = preset || Bot.parse(text, dayKey(), lang)
  if (!preset) {
    const want = Bot.wantsLang(text)
    if (want && !q.service && !q.day && !q.time) { mineSay(text); moveLang(want); say(esc(L().switched), chips('book', 'plan', 'pain')); return settle() }
    // Nói đúng chữ trên nút, hoặc "có", "không", "giờ khác": làm như bấm nút.
    const last = lastChips(), flat = s => Bot.plain(s).replace(/[\s.,!?。、，？！]/g, ''), said = flat(text), fresh = !q.service && !q.day && !q.time && !q.part, has = a => last.find(c => c.act === a), brief = !cfg.ai || said.length <= 14
    const hit = last.find(c => c.act !== 'slot' && flat(c.text) === said) || (!cfg.ai && q.intent !== 'urgent' && has('pain') && q.kind && last.find(c => c.data.k === q.kind))
    const go = hit || (has('confirm') && q.no && brief ? { act: 'stop' } : fresh && brief && q.moreDay && ask.flow ? { act: 'other' } : fresh && brief && q.more && ask.flow ? { act: 'other-time' } : fresh && brief && q.yes && ['unknown', 'book', 'thanks', 'hello'].includes(q.intent) ? has('confirm') || (ask.flow ? { act: 'more' } : last[0]) : fresh && brief && q.no && ask.flow ? { act: 'stop' } : null)
    if (go) return ACT[go.act]({ data: {}, ...go, text })
  }
  mineSay(text); ask.busy = true; showTalk(); const mine = talk
  try { if (preset || !cfg.ai || q.intent === 'urgent' || !await converse(mine)) { if (mine === talk) await reply(q) } } catch (e) { if (mine === talk) say(esc(failText(e)), chips('book', 'person')) }
  if (mine === talk) settle()
}
/** Hỏi Claude. false: không trả lời được, để trợ lý tự trả lời. Phác đồ, tiền và lịch hẹn đã hiện không gửi đi (m.kept). */
const JOB = { appointments: 'mine', staff: 'person' }, PART = { morning: 'sang', noon: 'trua', afternoon: 'chieu' }
async function converse(mine) {
  const F = ask.flow, before = talk.slice(0, -1).reverse().find(m => !m.me), again = F && before ? before.chips : []
  const turns = talk.slice(1).slice(-16).map(m => ({ who: m.me ? 'customer' : 'assistant', text: m.me ? spoken(m.html) : m.kept || (m.read || spoken(m.html)) + (m.chips.length ? ` [buttons: ${m.chips.map(c => c.text).join(' | ')}]` : '') }))
  let r
  try {
    r = await Promise.race([api('/me/chat', { method: 'POST', body: { lang, turns, booking: F ? { service: F.key || null, day: F.day || null, time: F.time || null, waiting_for_yes: again.some(c => c.act === 'confirm') } : null } }), new Promise((_, no) => setTimeout(no, 32000))])
  } catch { return mine !== talk || !store.get(KEY) }
  if (mine !== talk) return true
  moveLang(r.lang)
  if (r.do === 'none') { say(esc(r.say).replace(/\n+/g, '<br>'), again); return true }
  await reply({ intent: JOB[r.do] || r.do, service: r.service, day: r.day, time: r.time, part: PART[r.part] || null })
  const m = talk[talk.length - 1]
  if (r.say && m && !m.me) { const own = m.read || spoken(m.html); m.html = `${esc(r.say)}<br>${m.html}`; m.read = `${r.say} ${own}` }
  return true
}
const btn = (text, attrs, soft) => `<button class="pill sm ${soft ? 'soft' : ''}" ${attrs}>${text}</button>`, acts = html => `<div class="acts">${html}</div>`
const callBtn = () => `<a class="pill sm" href="${tel()}">${L().b.call}</a>`
async function reply(q) {
  const T = L(), F = ask.flow
  if (F && ['service', 'book', 'unknown'].includes(q.intent) && (q.service || q.day || q.time || q.part)) return booking(q)
  switch (q.intent) {
    case 'urgent': return say(`<b>${T.urgent[0]}</b> ${T.urgent[1]}${acts(`<a class="pill sm red" href="tel:115">${T.b.call115}</a>${callBtn()}`)}`, [], { end: true })
    case 'change': case 'mine': {
      const l = upcoming().slice(0, 4).map(withKey); if (!l.length) return say(T.none, chips('book'))
      const kept = '[the app showed the upcoming appointments]'
      return say((q.intent === 'change' ? T.change : T.mine(upcoming().length)) + l.map(b => visitCard(b) + acts(b.can_change ? btn(T.b.cancel, `data-do="cancel" data-id="${b.id}"`, 1) + btn(T.b.move, `data-do="move" data-id="${b.id}"`) : callBtn())).join(''), [],
        { kept, read: `${q.intent === 'change' ? T.change : T.mine(upcoming().length)} ${l.map(b => b.key ? visitRead(b) + '. ' : '').join('')}` })
    }
    case 'plan': {
      if (careError) return say(T.off + acts(btn(T.b.open, 'data-go="/phac-do"')))
      const p = active(); if (!p) return say(T.noplan, chips('book'))
      const b = planBar(p), n = p.steps.find(s => s.status === 'doing') || p.steps.find(s => s.status === 'next'), name = lang === 'vi' ? p.title : svcName(planKey(p))
      return say(`<b>${esc(name)}</b>: ${T.plan(b.d, b.n)}${n ? ` ${T.next} <b lang="vi">${esc(n.name)}</b>.` : ''}${acts(btn(T.b.plan, `data-go="/phac-do/${p.id}"`))}`, [chip(T.c.again, 'svc', { key: planKey(p) }), chip(T.c.money)],
        { kept: '[the app showed the treatment plan and progress]', read: `${name}: ${T.plan(b.d, b.n)} ${n && lang === 'vi' ? `${T.next} ${n.name}.` : ''}` })
    }
    case 'money': {
      if (careError) return say(T.off + acts(btn(T.b.open, 'data-go="/phac-do"')))
      const l = care.plans.filter(p => p.status === 'accepted' && p.remaining_vnd > 0); if (!l.length) return say(T.nodebt)
      return say(l.map(p => `<b>${esc(lang === 'vi' ? p.title : svcName(planKey(p)))}</b>: ${T.left(money(p.remaining_vnd))}${p.overdue_vnd > 0 ? ' ' + T.over(money(p.overdue_vnd)) : p.next_due ? ' ' + T.due(money(p.next_due.amount_vnd), dueDay(p.next_due.day)) : ''}`).join('<br>') + acts(btn(T.b.plan, `data-go="/phac-do/${l[0].id}"`)), [], { kept: '[the app showed the remaining payments]' })
    }
    case 'pain': if (q.kind === 'gap') return reply({ intent: 'urgent' }); return q.kind && q.kind !== 'dau' ? tip(q.kind) : say(T.pain, Object.entries(T.kinds).map(([k, t]) => chip(t, 'pain', { k })), { read: `${T.pain} ${Object.values(T.kinds).join('. ')}.` })
    case 'price': return say(esc(T.price(q.service ? svcName(q.service) : '')), [chip(T.c.book, 'svc', { key: q.service || 'tong-quat' }), chip(T.c.person)])
    case 'care': {
      const guides = lang === 'vi' ? Object.fromEntries(Object.entries(CARE).map(([k, c]) => [k, [c.title, ...c.do.slice(0, 3)]])) : T.care, k = q.service === 'veneer' ? 'rang-su' : q.service
      if (!guides[k]) return say(T.careAsk, Object.keys(guides).map(x => chip(guides[x][0], 'care', { key: x })))
      const [title, ...lines] = guides[k]; return say(`<b>${title}</b><ul>${lines.map(x => `<li>${x}</li>`).join('')}</ul>${lang === 'vi' ? acts(btn(T.b.full, `data-go="/cham-soc/${k}"`)) : `<small>${T.general}</small>`}`, [], { read: [title + '.', ...lines].join(' ') })
    }
    case 'hours': return say(infoCard('clock', T.hours[0], esc((lang === 'vi' ? cfg.hours : cfg.hours_en) || T.hours[1])), chips('book'))
    case 'address': return say(infoCard('pin', esc(cfg.address), esc(cfg.name)) + acts(`<a class="pill sm" href="${MAP}" target="_blank" rel="noopener">${T.b.map}</a>`), [], { read: cfg.address })
    case 'person': return say(T.person + acts(`${callBtn()}<a class="pill sm soft" href="${ZALO}" target="_blank" rel="noopener">Zalo</a>`), [], { end: true })
    case 'service': { const s = svc(q.service); return say(`<b>${esc(lang === 'vi' ? s.name : svcName(s.id))}</b><br>${esc(lang === 'vi' ? s.text : T.info[s.id])}${acts(btn(T.b.more, `data-go="/dich-vu/${s.id}"`, 1))}`, [chip(T.c.svc, 'svc', { key: s.id }), chip(T.c.price, 'price', { key: s.id })]) }
    case 'hello': return say(T.hello, chips('book', 'plan'))
    case 'thanks': return say(T.thanks, [], { end: true })
    case 'book': return booking(q)
    default: return say(T.unknown, chips('book', 'plan', 'person'))
  }
}
const dayChips = (from, list) => list.map(n => shift(from, n)).map(d => chip(dayName(d), 'day', { day: d }))
async function booking(q) {
  const T = L(), f = ask.flow ||= {}, p = active()
  if (q.again && !q.service && p) f.key = planKey(p)
  if (q.service) f.key = q.service
  if (q.day) f.day = q.day
  if (q.time || q.part) { f.time = q.time; f.part = q.part }
  if (!f.key || !offer(f.key)) return say(T.which, ['tong-quat', 'nieng-rang', 'noi-nha', 'tay-trang', 'implant', 'rang-khon', 'rang-su', 'veneer'].map(k => chip(lang === 'vi' ? label(svc(k)) : T.svc[k], 'svc', { key: k })))
  const name = svcName(f.key), today = dayKey()
  if (!f.day) return say(esc(T.whichDay(name)), dayChips(today, [0, 1, 2, 3, 4, 5]))
  if (f.day < today) { f.day = null; return say(T.past, dayChips(today, [1, 2, 3])) }
  const all = gapDays(f.day) > 35 ? [] : (await free(f.key, f.day)).filter(s => /:(00|30)$/.test(hhmm(s.start_at)))
  if (!all.length) { const d = f.day; f.day = null; return say(gapDays(d) > 35 ? T.far : esc(T.full(dayName(d))), dayChips(d > shift(today, 30) ? today : d, [1, 2, 3, 4])) }
  if (f.time) { const hit = all.find(s => hhmm(s.start_at) === f.time); if (hit) return confirmIt(f, hit) }
  const min = t => Number(t.slice(0, 2)) * 60 + Number(t.slice(3)), want = f.time && min(f.time)
  let l = all.filter(s => { const t = hhmm(s.start_at); return !f.part || (f.part === 'sang' ? t < '12:00' : f.part === 'trua' ? t >= '11:00' && t < '14:00' : t >= '13:00') }), note = ''
  if (f.time) { note = T.gone(f.time); l = [...all].sort((a, b) => Math.abs(min(hhmm(a.start_at)) - want) - Math.abs(min(hhmm(b.start_at)) - want)).slice(0, 4).sort((a, b) => a.start_at.localeCompare(b.start_at)) } else if (!l.length) { note = T.partFull; l = all }
  if (l.length > 6) { const step = l.length / 6; l = Array.from({ length: 6 }, (_, i) => l[Math.floor(i * step)]) }
  say(`${esc(note || T.slots(dayName(f.day), name))} ${T.pick}`, [...l.map(s => chip(hhmm(s.start_at), 'slot', { s })), chip(T.c.day, 'other')],
    { read: `${f.time ? T.gone(timeRead(f.time)) : note || T.slots(dayRead(f.day), name)} ${l.map(s => timeRead(hhmm(s.start_at))).join(', ')}. ${T.pick}` })
}
function confirmIt(f, s) {
  const T = L(), b = { key: f.key, service_name: label(svc(f.key)), start_at: s.start_at, end_at: s.end_at, staff_name: s.staff[0]?.full_name }; f.slot = s
  say(`${T.sum}${visitCard(b)}${T.confirm}`, [chip(T.c.yes, 'confirm'), chip(T.c.time, 'other-time'), chip(T.c.no, 'stop')], { read: `${T.sum} ${visitRead(b)}. ${T.confirm}` })
}
const TIP_KEY = { dau: 'noi-nha', e: 'tong-quat', mau: 'tong-quat', me: 'noi-nha', khon: 'rang-khon' }
function tip(k) { const T = L(); ask.flow = { key: TIP_KEY[k] }; say(`${T.tips[k]}<br><small>${T.general}</small><br>${T.soon}`, dayChips(dayKey(), [0, 1, 2]), { read: `${T.tips[k]} ${T.general} ${T.soon}` }) }
const ACT = {
  say: c => answer(c.text, Bot.parse(c.text, dayKey(), lang)), svc: c => { ask.flow = { ...(ask.flow || {}), key: c.data.key }; return answer(c.text, { intent: 'book', service: c.data.key }) },
  day: c => answer(c.text, { intent: 'book', day: c.data.day }), price: c => answer(c.text, { intent: 'price', service: c.data.key }), care: c => answer(c.text, { intent: 'care', service: c.data.key }), more: c => answer(c.text, { intent: 'book' }),
  slot: c => { mineSay(c.text); confirmIt(ask.flow, c.data.s); settle() }, other: c => { ask.flow.day = null; return answer(c.text, { intent: 'book' }) }, 'other-time': c => { ask.flow.time = ask.flow.part = null; return answer(c.text, { intent: 'book' }) },
  stop: c => { mineSay(c.text); ask.flow = null; say(L().stop, chips('book'), { end: true }); settle() }, pain: c => { if (c.data.k === 'gap') return answer(c.text, { intent: 'urgent' }); mineSay(c.text); tip(c.data.k); settle() },
  confirm: async c => {
    const f = ask.flow, T = L(); mineSay(c.text); ask.busy = true; showTalk()
    try {
      const b = await makeBooking(f.key, f.slot.start_at, f.slot.staff[0]?.id, `Đặt qua trợ lý trong app${lang === 'vi' ? '' : `. Khách nói ${{ en: 'tiếng Anh', ko: 'tiếng Hàn', ja: 'tiếng Nhật', zh: 'tiếng Trung' }[lang]}`}`); ask.flow = null; await load(true)
      say(`<b>${T.done}</b>${visitCard(withKey(b))}${T.note(cfg.cancel_cutoff_hours)}`, chips('mine', 'address'), { read: `${T.done} ${visitRead(withKey(b))}. ${T.note(cfg.cancel_cutoff_hours)}`, end: true })
    } catch (e) { say(esc(failText(e)), e.code === 'too_many_upcoming' ? chips('mine') : [chip(T.c.time, 'other-time'), chip(T.c.day, 'other')]) }
    settle()
  },
}

// ---------------------------------------------------------------- giọng nói: nghe và đọc bằng trình duyệt của điện thoại, máy chủ APEC không nhận âm thanh
const Voice = {
  on: false, state: 'hear', heard: '', rec: null, from: 0,
  can: () => window.SpeechRecognition || window.webkitSpeechRecognition,
  set(state, heard = '') { this.state = state; this.heard = heard; showBar() },
  ask() {
    const v = L().v
    if (!isSecureContext) return sheet(`<h2>${v.talk}</h2><p>${cfg.secure_port ? v.secure : v.nohttps}</p>${cfg.secure_port ? `<button class="pill" data-do="secure">${v.open}</button>` : ''}`)
    if (!this.can()) return sheet(`<h2>${v.talk}</h2><p>${v.nosupport}</p>`)
    if (store.get('apec.voice') !== '1') return sheet(`<h2>${v.talk}</h2><p>${v.privacy}</p><button class="pill" data-do="voiceok">${v.start}</button>`)
    this.start()
  },
  start() {
    this.on = true; this.from = talk.length
    if (window.speechSynthesis) { speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(' ')) } // iPhone chỉ cho đọc sau một lần chạm
    this.listen()
  },
  stop(note) {
    const was = this.on; this.on = false; clearTimeout(this.timer); window.speechSynthesis?.cancel()
    const r = this.rec; this.rec = null; if (r) try { r.abort() } catch { /* đã dừng */ }
    if (was) showBar(); if (note) toast(note)
  },
  listen() {
    if (!this.on) return
    const v = L().v, r = this.rec = new (this.can())(); let final = '', error = ''
    r.lang = LANGS[lang][1]; r.interimResults = true; r.continuous = false; r.maxAlternatives = 1
    r.onresult = e => { let live = ''; final = ''; for (const x of e.results) x.isFinal ? final += x[0].transcript : live += x[0].transcript; if (this.rec === r) this.set('hear', (final + live).trim()) }
    r.onerror = e => { error = e.error }
    r.onend = () => {
      if (this.rec !== r) return
      this.rec = null; const text = (final || this.heard).trim()
      if (text) { this.set('wait', text); this.from = talk.length; answer(text.slice(0, 200)); return }
      this.stop(/not-allowed|service/.test(error) ? v.denied : error === 'network' ? ERR.network : v.none)
    }
    this.set('hear'); try { r.start() } catch { this.stop(v.none) }
  },
  /** Trả lời xong một lượt: đọc câu trả lời rồi nghe tiếp, trừ khi cuộc nói chuyện đã trọn. */
  turn() {
    if (!this.on) return
    const said = talk.slice(this.from).filter(m => !m.me), text = said.map(m => m.read || spoken(m.html)).join(' '), end = said.some(m => m.end); this.from = talk.length
    this.set('speak'); this.read(text, () => { if (!this.on) return; end ? this.stop() : this.listen() })
  },
  read(text, then) {
    const synth = window.speechSynthesis, tag = LANGS[lang][1], voices = synth?.getVoices() || [], near = v => v.lang.replace('_', '-').toLowerCase().startsWith(lang), voice = voices.find(v => near(v) && v.lang.replace('_', '-') === tag) || voices.find(near)
    if (!synth || (voices.length && !voice)) { if (!this.told) { this.told = true; toast(L().v.novoice) } this.timer = setTimeout(then, 1500); return }
    synth.cancel()
    const parts = (text.match(/[^.!?。！？]+[.!?。！？]*/g) || [text]).reduce((l, s) => { const n = l.length - 1; if (n >= 0 && (l[n] + s).length < 160) l[n] += s; else l.push(s); return l }, [])
    const run = i => {
      if (!this.on) return; if (i >= parts.length) return then()
      const u = new SpeechSynthesisUtterance(parts[i].trim()); let done = false; const next = () => { if (done) return; done = true; clearTimeout(this.timer); run(i + 1) }
      u.lang = tag; if (voice) u.voice = voice; u.onend = next; u.onerror = next; this.now = u // giữ lại, nếu không Chrome có thể bỏ mất onend
      this.timer = setTimeout(next, 3000 + parts[i].length * 160); synth.speak(u)
    }
    run(0)
  },
}
const spoken = html => { const d = document.createElement('div'); d.innerHTML = html.replace(/<br>|<\/(li|b|small|p)>/g, m => m + ' '); d.querySelectorAll('.acts,svg').forEach(x => x.remove()); return d.textContent.replace(/\s+/g, ' ').trim() }
addEventListener('pagehide', () => Voice.stop()); document.addEventListener('visibilitychange', () => { if (document.hidden) Voice.stop() })
/** Mở bản HTTPS mà không phải đăng nhập lại: chìa đăng nhập đi qua cookie tạm, chỉ có ở bản dùng thử. */
function goSecure() {
  const keep = (k, v) => { document.cookie = `${k}=${v}; max-age=180; path=/; samesite=strict` }, t = store.get(KEY)
  if (t && cfg.demo) keep('apec_move', t); keep('apec_lang', lang)
  location.href = `https://${location.hostname}:${cfg.secure_port}/#/bot`
}
function takeMove() {
  if (!isSecureContext) return
  const take = k => { const v = document.cookie.match(new RegExp(`(?:^|; )${k}=([\\w.-]+)`))?.[1]; if (v) document.cookie = `${k}=; max-age=0; path=/; samesite=strict`; return v }
  const t = take('apec_move'), l = take('apec_lang'); if (l) setLang(l, true); if (t && cfg.demo && !store.get(KEY)) store.set(KEY, t)
}

boot() // cuối cùng: app.js và file này đều đã sẵn sàng
