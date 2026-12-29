// Trợ lý đặt lịch. Hiểu câu hỏi bằng từ khóa tiếng Việt (có dấu hoặc không dấu), lấy giờ trống và đặt lịch thật qua máy chủ.
// Trợ lý không chẩn đoán bệnh: các câu về đau, sưng chỉ hướng dẫn chung và mời khách đi khám.
const Bot = (() => {
  const plain = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/\s+/g, ' ').trim()
  const WORDS = [
    ['rang-khon', /rang khon|nho rang|rang so 8/], ['nieng-rang', /nieng|mac cai|invisalign|chinh nha|siet rang|khay trong/], ['implant', /implant|trong rang|cay ghep|mat rang/],
    ['veneer', /veneer|dan su/], ['rang-su', /boc su|rang su|boc rang|mao su/], ['tay-trang', /tay trang|lam trang|trang rang|o vang|xin mau/],
    ['dinh-da', /dinh da|gan da|da rang|gan kim cuong/], ['thao-lap', /thao lap|ham gia|rang gia/], ['noi-nha', /\btram\b|noi nha|\btuy\b|sau rang|rang sau|lo sau/],
    ['tong-quat', /cao rang|voi rang|cao voi|lay cao|tong quat|kham rang|kiem tra rang|danh bong/],
  ]
  const DAYNAMES = { hai: 1, ba: 2, tu: 3, nam: 4, sau: 5, bay: 6 }
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

  function dayOf(t, today) {
    const base = new Date(`${today}T12:00:00`), plus = n => { const d = new Date(base); d.setDate(d.getDate() + n); return iso(d) }
    let m
    if (/hom nay|toi nay|chieu nay|sang nay|bay gio/.test(t)) return plus(0)
    if (/ngay kia|ngay mot/.test(t)) return plus(2)
    if (/ngay mai|sang mai|chieu mai|trua mai|\bmai\b/.test(t)) return plus(1)
    const now = (base.getDay() + 6) % 7, next = /tuan sau|tuan toi/.test(t) // 0 là thứ 2
    let want = null
    if (/chu nhat|\bcn\b/.test(t)) want = 6
    else if ((m = t.match(/\bthu (\d|hai|ba|tu|nam|sau|bay)\b/))) want = (DAYNAMES[m[1]] || Number(m[1]) - 1) - 1
    else if (/cuoi tuan/.test(t)) want = 5
    if (want !== null && want >= 0 && want <= 6) return plus(next ? 7 - now + want : (want - now + 7) % 7)
    if (next) return plus(7 - now)
    if ((m = t.match(/\b(\d{1,2})\s*[/-]\s*(\d{1,2})\b/) || t.match(/\bngay (\d{1,2}) thang (\d{1,2})\b/)) || (m = t.match(/\bngay (\d{1,2})\b/))) {
      const month = m[2] ? Number(m[2]) - 1 : base.getMonth(), d = new Date(base.getFullYear(), month, Number(m[1]), 12)
      if (d.getMonth() !== month) return null
      if (iso(d) < today) m[2] ? d.setFullYear(d.getFullYear() + 1) : d.setMonth(d.getMonth() + 1)
      return iso(d)
    }
    return null
  }
  function timeOf(t) {
    const part = /\bsang\b/.test(t) ? 'sang' : /\bchieu\b|\btoi\b/.test(t) ? 'chieu' : /\btrua\b/.test(t) ? 'trua' : null
    const m = t.match(/\b(\d{1,2})\s*(?:h|:|gio)\s*(\d{2}|ruoi)?\b/)
    if (!m) return { part, time: null }
    let hour = Number(m[1]); const minute = m[2] === 'ruoi' ? 30 : Number(m[2] || 0)
    if (hour > 23 || minute > 59) return { part, time: null }
    if (hour < 12 && (part === 'chieu' || (hour < 7 && part !== 'sang'))) hour += 12
    return { part, time: `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}` }
  }
  const VI = {
    yes: /^(co|dung|dung roi|ok|oke|okay|xac nhan|dong y|dat di|dat luon|duoc|vang|da|u|chot)\b/, no: /^(thoi|khong|bo qua|khong dat nua|dung lai|huy)$|^(thoi|khong can)\b/, more: /(gio|luc) khac/, moreDay: /(ngay|hom|bua) khac/,
    kind: [['gap', /\bsot\b|sung/], ['mau', /chay mau|nuou/], ['khon', /rang khon|trong cung/], ['me', /\bme\b|\bnut\b|\bbung\b|\bvo\b|\bgay\b/], ['e', /\bbuot\b|lanh|ngot/], ['dau', /nhuc|ve dem|ban dem|\bdau\b/]],
  }
  /** Chữ viết cho biết thứ tiếng: gõ tiếng Hàn khi đang chọn tiếng Việt thì trả lời bằng tiếng Hàn. */
  const guess = (text, now) => /[\uac00-\ud7a3]/.test(text) ? 'ko' : /[\u3040-\u30ff]/.test(text) ? 'ja' : /[\u4e00-\u9fff]/.test(text) ? (now === 'ja' ? 'ja' : 'zh')
    : /[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]/i.test(text) ? 'vi' : now !== 'en' && /\b(the|my|is|are|want|would|book|appointment|tooth|teeth|hello|please|can|how|what|when|where)\b/i.test(text) ? 'en' : now
  // "Can you speak Vietnamese?", "nói tiếng Hàn đi", "日本語で": muốn đổi sang thứ tiếng nào.
  const NAMES = [['vi', /viet ?nam|vn ?mese|\bviet\b|\bvn\b|베트남|ベトナム|越南/], ['en', /\benglish\b|tieng anh|영어|英語|英语|英文/], ['ko', /\bkorean\b|tieng han|한국(어|말)|韓国語|韩语|韓語|韩国话/], ['ja', /\bjapanese\b|tieng nhat|일본(어|말)|日本語|日语|日語|日文/], ['zh', /\bchinese\b|\bmandarin\b|tieng (trung|hoa)|중국(어|말)|中国語|中国话|中文|汉语|漢語|普通话/]]
  const TALKS = /\b(speak|talk|switch|change|use|say|reply|answer|language|noi|biet|doi|chuyen|dung|tra loi|giao tiep)\b|말|할 ?(줄|수)|바꿔|대답|話|しゃべ|使|切り?替|变成|换|換|说|說|讲|講|会|會|回答/
  function wantsLang(text) {
    const t = plain(text).normalize('NFC'), hit = NAMES.filter(([, re]) => re.test(t))
    if (!hit.length || !(TALKS.test(t) || t.replace(/[^\p{L} ]/gu, '').trim().split(/\s+/).length <= 3)) return null
    return hit[hit.length - 1][0]
  }
  const kindOf = (t, list) => (list.find(([, re]) => re.test(t)) || [null])[0]

  function parseIn(text, today, lang) {
    const H = HEARS()[lang], t = text.normalize('NFKC').toLowerCase().replace(/[’`]/g, "'").replace(/[。、，！？!?]+$/g, '').replace(/\s+/g, ' ').trim()
    const service = kindOf(t, H.svc), base = new Date(`${today}T12:00:00`), plus = n => { const d = new Date(base); d.setDate(d.getDate() + n); return iso(d) }, now = (base.getDay() + 6) % 7
    let day = null
    const d = H.date(t), w = H.week.findIndex(re => re.test(t)), next = H.nextWeek.test(t)
    if (H.after.test(t)) day = plus(2)
    else if (H.tomorrow.test(t)) day = plus(1)
    else if (d) { const x = new Date(base.getFullYear(), d[0] ? d[0] - 1 : base.getMonth(), d[1], 12); if (x.getDate() === d[1]) { if (iso(x) < today) d[0] ? x.setFullYear(x.getFullYear() + 1) : x.setMonth(x.getMonth() + 1); day = iso(x) } }
    else if (w >= 0) day = plus(next ? 7 - now + w : (w - now + 7) % 7)
    else if (H.weekend.test(t)) day = plus(next ? 12 - now : (5 - now + 7) % 7)
    else if (next) day = plus(7 - now)
    else if (H.today.test(t)) day = plus(0)
    const part = H.part[2].test(t) && !/afternoon/.test(t) ? 'trua' : H.part[0].test(t) ? 'sang' : H.part[1].test(t) ? 'chieu' : null, m = H.time(t)
    let time = null
    if (m && m[0] < 24 && m[1] < 60) { let h = m[0]; if (h < 12 && (part === 'chieu' || (h < 7 && part !== 'sang'))) h += 12; time = `${String(h).padStart(2, '0')}:${String(m[1]).padStart(2, '0')}` }
    let intent = kindOf(t, H.intents) || 'unknown'
    if (['unknown', 'hours', 'hello'].includes(intent) && (day || time)) intent = 'book'
    if (['unknown', 'hello'].includes(intent) && service) intent = 'service'
    return { text: t, intent, service: service || (intent === 'book' && /check|검진|検診|检查|see (a|the) (dentist|doctor)/.test(t) ? 'tong-quat' : null), day, part, time, kind: kindOf(t, H.kind), yes: H.yes.test(t), no: H.no.test(t), more: H.more.test(t), moreDay: H.moreDay.test(t), again: /follow.?up|재진|再診|复诊|複診/.test(t) }
  }
  const HEARS = () => typeof HEAR !== 'undefined' ? HEAR : require('./bot-lang.js').HEAR
  function parse(text, today, lang = 'vi') {
    if (lang !== 'vi') return parseIn(text, today, lang)
    const t = plain(text), service = (WORDS.find(([, re]) => re.test(t)) || [null])[0], day = dayOf(t, today), { part, time } = timeOf(t)
    const is = re => re.test(t)
    const intent =
      is(/kho tho|kho nuot|khong cam mau|chay mau (nhieu|khong)|sung (ca )?(mat|ham|co)|sot cao|tai nan|gay ham|rang (bi )?(roi|vang) ra/) ? 'urgent'
        : is(/\b(huy|doi|doi lai|chuyen|hoan)\b.*\b(lich|hen|gio|ngay)\b/) ? 'change'
          : is(/phac do|tien (do|trinh)|buoc (tiep|nao)|dieu tri (den|toi|cua)|lieu trinh/) ? 'plan'
            : is(/con no|phai (tra|dong)|thanh toan|dot (tiep|toi)|tra gop|da dong|cong no/) ? 'money'
              : is(/lich (hen )?(cua (toi|minh|em)|sap toi|da dat)|(toi|minh|em) (co|dang co) lich|khi nao (toi|minh|em) (kham|den)|xem lich/) ? 'mine'
                : is(/(sau (khi )?(nho|tram|tay|cay|boc|dan|nieng|gan|lay)|kieng|cham soc sau|nen an gi)/) ? 'care'
                  : is(/dau (rang|nhuc|buot|qua)|rang .*\bdau\b(?!.*khong)|nhuc|\bbuot\b|chay mau|\bsung\b|\bme\b|\bnut\b|viem|hoi mieng/) && !is(/dat (lich|hen)/) ? 'pain'
                    : is(/bao nhieu tien|\bgia\b|chi phi|\bphi\b|bang gia|het bao nhieu/) ? 'price'
                      : is(/dat (lich|hen|cho)|muon (dat|kham|hen)|\bhen\b|con (gio|cho|lich) (trong|nao)|gio trong|lich trong|tai kham/) || day || time ? 'book'
                        : is(/mo cua|dong cua|gio lam|may gio|lam viec/) ? 'hours'
                          : is(/dia chi|\bo dau|duong nao|chi duong|ban do/) ? 'address'
                            : is(/nhan vien|nguoi that|tu van vien|goi (dien|cho)|hotline|so dien thoai|\bzalo\b/) ? 'person'
                              : service ? 'service' : is(/\bkham\b/) ? 'book'
                                : is(/^(xin )?(chao|hello|hi|alo)\b/) ? 'hello' : is(/cam on|thank/) ? 'thanks' : 'unknown'
    return { text: t, intent, service: service || (intent === 'book' && is(/\bkham\b/) && !is(/tai kham/) ? 'tong-quat' : null), day, part, time, kind: kindOf(t, VI.kind), yes: is(VI.yes), no: is(VI.no), more: is(VI.more), moreDay: is(VI.moreDay), again: is(/tai kham/) }
  }
  return { parse, plain, guess, wantsLang }
})()
if (typeof module !== 'undefined') module.exports = Bot
