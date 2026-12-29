// Hình vẽ của app: biểu tượng, chiếc răng ở màn hình chào, sơ đồ răng.
const PATHS = {
  mic: 'M12 3.500a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0v-5a3 3 0 0 0-3-3zM5.500 11a6.500 6.500 0 0 0 13 0M12 17.500v3', down2: 'M6 9.500l6 6 6-6',
  home: 'M4 11 12 4l8 7v8a1.500 1.500 0 0 1-1.500 1.500H15v-6H9v6H5.500A1.500 1.500 0 0 1 4 19z', cal: 'M5 6.500h14A1.500 1.500 0 0 1 20.500 8v11A1.500 1.500 0 0 1 19 20.500H5A1.500 1.500 0 0 1 3.500 19V8A1.500 1.500 0 0 1 5 6.500zM3.500 11h17M8 3.500v5M16 3.500v5',
  plan: 'M6 3.500h8.500L19 8v12.500H6zM14 3.500V8.500h5M9 12.500l1.200 1.200L12.500 11.500M9 17h6.500M14 12.700h2', user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.500 20.500c.6-4 3.700-6 7.500-6s6.900 2 7.500 6',
  spark: 'M12 3c.8 5 3 7.500 8.500 9-5.500 1.500-7.700 4-8.500 9-.8-5-3-7.500-8.500-9C9 10.500 11.200 8 12 3z', bell: 'M6 16.500V11a6 6 0 0 1 12 0v5.500l1.500 1.500h-15zM10 20.500h4',
  back: 'M14.500 5 8 12l6.500 7', next: 'M9.500 5 16 12l-6.500 7', search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16.200 16.200 20.500 20.500', phone: 'M7 3.500h2.500l1.500 4-2 1.700a12 12 0 0 0 5.800 5.800l1.700-2 4 1.500V17a3 3 0 0 1-3.200 3C10 19.500 4.500 14 4 6.700A3 3 0 0 1 7 3.500z',
  chat: 'M5 5h14a1.500 1.500 0 0 1 1.500 1.500V15a1.500 1.500 0 0 1-1.500 1.500h-7L7.500 20v-3.500H5A1.500 1.500 0 0 1 3.500 15V6.500A1.500 1.500 0 0 1 5 5zM8 9.500h8M8 12.500h5', send: 'M12 19.500V5M5.500 11 12 4.500 18.500 11',
  clock: 'M12 20.500a8.500 8.500 0 1 0 0-17 8.500 8.500 0 0 0 0 17zM12 7.500V12l3 2', check: 'M5 12.500 10 17.500 19.500 7', close: 'M6 6l12 12M18 6 6 18', pin: 'M12 21c4.500-5 7-8.300 7-11.500a7 7 0 0 0-14 0C5 12.700 7.500 16 12 21zM12 12a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5z',
  money: 'M3.500 6.500h17v11h-17zM12 14.500a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5zM6.500 12h.01M17.500 12h.01', book: 'M12 6.500C10 5 7 4.500 4 4.700v13.500c3-.2 6 .3 8 1.800 2-1.500 5-2 8-1.800V4.700c-3-.2-6 .3-8 1.800zM12 6.500V20', brush: 'M13.500 10.500 5 19a1.800 1.800 0 0 1-2.500-2.500L11 8zM11 8l5-5 5 5-5 5zM16 3l-1.500-1M19 5.500l1.500-1.500M21 8l1.500 1.500',
  heart: 'M12 20C6.500 16 3.500 13 3.500 9.200A4.400 4.400 0 0 1 12 7.500a4.400 4.400 0 0 1 8.500 1.700C20.500 13 17.500 16 12 20z', shield: 'M12 3.500 19 6v5.500c0 4.500-3 7.500-7 9-4-1.500-7-4.500-7-9V6zM9 12l2.200 2.200L15.200 10', down: 'M12 4v11M7 10.500l5 5 5-5M5 20h14', out: 'M14 4.500H6v15h8M10.500 12H20M16.500 8.500 20 12l-3.500 3.500',
  tooth: 'M7.500 4C5 4 3.800 6 4 8.500c.2 2 1 3 1.400 5C6 16.500 6.200 20.500 8 20.500c1.900 0 1.700-6 4-6s2.100 6 4 6c1.800 0 2-4 2.600-7 .4-2 1.200-3 1.400-5C20.200 6 19 4 16.500 4c-2 0-2.800 1-4.500 1s-2.500-1-4.500-1z', alert: 'M12 4 21 19.500H3zM12 10v4.500M12 17h.01', edit: 'M5 19l1-4L16 5l3 3L9 18z', map: 'M9 5 3.500 7v12.500L9 17.500l6 2 5.500-2V5L15 7zM9 5v12.500M15 7v12.500', swap: 'M4 8.500h14L14.500 5M20 15.500H6L9.500 19',
}
const ic = (name, size = 22) => `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.700" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${PATHS[name]}"/></svg>`

/** Chiếc răng tươi cười đội bàn chải, vẽ riêng cho APEC. */
const mascot = () => `<svg class="masc" viewBox="0 0 320 380" role="img" aria-label="Chiếc răng tươi cười cầm bàn chải">
<defs><radialGradient id="m1" cx=".36" cy=".26" r=".85"><stop offset="0" stop-color="#fff"/><stop offset=".5" stop-color="#f3f8ff"/><stop offset=".82" stop-color="#cfe1f8"/><stop offset="1" stop-color="#a7c7ee"/></radialGradient>
<linearGradient id="m2" x1="0" x2="1"><stop offset="0" stop-color="#a9c0da"/><stop offset=".2" stop-color="#fff"/><stop offset=".45" stop-color="#b9cde4"/><stop offset=".75" stop-color="#f7fbff"/><stop offset="1" stop-color="#93afcf"/></linearGradient>
<linearGradient id="m3" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7dbbff"/><stop offset="1" stop-color="#1f74e8"/></linearGradient>
<radialGradient id="m4"><stop offset="0" stop-color="#0b3f86" stop-opacity=".4"/><stop offset="1" stop-color="#0b3f86" stop-opacity="0"/></radialGradient>
<filter id="m5" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="7"/></filter></defs>
<ellipse cx="160" cy="352" rx="132" ry="20" fill="url(#m4)"/>
<ellipse cx="160" cy="338" rx="104" ry="24" fill="url(#m2)"/><path d="M56 322v16a104 24 0 0 0 208 0v-16z" fill="url(#m2)"/><ellipse cx="160" cy="322" rx="104" ry="24" fill="#f4f9ff"/><ellipse cx="160" cy="322" rx="84" ry="17" fill="url(#m4)"/>
<g class="bob"><g class="arm"><rect x="246" y="66" width="15" height="172" rx="7.500" fill="url(#m3)"/><rect x="243" y="58" width="21" height="54" rx="8" fill="#eaf4ff"/><path d="M243 64h-17M243 72h-17M243 80h-17M243 88h-17M243 96h-17M243 104h-17" stroke="#5aa7ff" stroke-width="5" stroke-linecap="round"/></g>
<path d="M96 70c-34 2-52 32-48 72 3 30 15 45 20 74 7 42 10 104 38 104 29 0 22-84 54-84s25 84 54 84c28 0 31-62 38-104 5-29 17-44 20-74 4-40-14-70-48-72-26-2-38 12-64 12S122 68 96 70z" fill="url(#m1)"/>
<path d="M92 86c-20 4-29 24-26 48" stroke="#fff" stroke-width="13" stroke-linecap="round" fill="none" filter="url(#m5)"/><path d="M95 88c-15 4-22 18-21 34" stroke="#fff" stroke-width="7" stroke-linecap="round" fill="none"/>
<ellipse cx="124" cy="150" rx="12" ry="16" fill="#12294a"/><ellipse cx="196" cy="150" rx="12" ry="16" fill="#12294a"/><circle cx="128" cy="144" r="4.500" fill="#fff"/><circle cx="200" cy="144" r="4.500" fill="#fff"/>
<path d="M130 180c8 18 52 18 60 0-10 6-50 6-60 0z" fill="#12294a"/><path d="M146 191c7 5 21 5 28 0-5-6-23-6-28 0z" fill="#ff8fa3"/><circle cx="104" cy="176" r="11" fill="#ffb5c1" opacity=".55"/><circle cx="216" cy="176" r="11" fill="#ffb5c1" opacity=".55"/>
<path d="M264 186c-8 20-24 28-42 28" stroke="#dbe9fb" stroke-width="17" stroke-linecap="round" fill="none"/><circle cx="256" cy="184" r="15" fill="url(#m1)"/></g>
<g fill="#fff"><path class="tw" d="M36 60c2 12 5 15 16 18-11 3-14 6-16 18-2-12-5-15-16-18 11-3 14-6 16-18z"/><path class="tw b" d="M286 252c1 8 4 10 11 12-7 2-10 4-11 12-1-8-4-10-11-12 7-2 10-4 11-12z"/></g></svg>`

/** Sơ đồ 32 răng; done và next là các số răng cần tô. */
function chart(done, next) {
  const row = (ids, y, up) => ids.map((n, i) => {
    const pos = n % 10, w = pos > 5 ? 21 : pos > 3 ? 17 : 16, x = ids.slice(0, i).reduce((s, m) => s + (m % 10 > 5 ? 21 : m % 10 > 3 ? 17 : 16) + 2.500, 0) + (i > 7 ? 6 : 0)
    const kind = done.includes(n) ? 'd' : next.includes(n) ? 'n' : '', h = 26, curve = Math.pow(Math.abs(i - 7.500) / 7.500, 2) * 14
    const top = up ? y - curve * -1 : y - curve
    return `<g class="t ${kind}"><rect x="${x}" y="${top}" width="${w}" height="${h}" rx="6.500"/>${kind ? `<text x="${x + w / 2}" y="${up ? top - 5 : top + h + 12}">${n}</text>` : ''}</g>`
  }).join('')
  const q = (a, back) => Array.from({ length: 8 }, (_, i) => a * 10 + (back ? 8 - i : i + 1))
  return `<svg class="chart" viewBox="0 -14 344 124" role="img" aria-label="Sơ đồ răng. Đã làm: ${done.join(', ') || 'chưa có'}. Sắp làm: ${next.join(', ') || 'không có'}">${row([...q(1, 1), ...q(2)], 4, true)}${row([...q(4, 1), ...q(3)], 62, false)}</svg>`
}
const ring = (part, size = 92, inner = '') => { const r = size / 2 - 6, c = 2 * Math.PI * r; return `<span class="ring" style="width:${size}px;height:${size}px"><svg width="${size}" height="${size}" aria-hidden="true"><circle cx="${size / 2}" cy="${size / 2}" r="${r}"/><circle class="v" cx="${size / 2}" cy="${size / 2}" r="${r}" stroke-dasharray="${c * part} ${c}"/></svg><span>${inner}</span></span>` }
