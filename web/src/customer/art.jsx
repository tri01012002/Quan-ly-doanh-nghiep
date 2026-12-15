// Illustrations of the customers' app (drawn as SVG: sharp on every phone, no image files to load).
// Each group of services has its colours and a picture; the owner can later swap them for real photos.

const Spark = ({ x, y, s = 1, fill = '#fff' }) => (
  <path transform={`translate(${x} ${y}) scale(${s})`} fill={fill} d="M0-9C1-3 3-1 9 0 3 1 1 3 0 9-1 3-3 1-9 0-3-1-1-3 0-9z" />
)

export function ToothArt({ className }) {
  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true">
      <circle cx="84" cy="84" r="62" fill="#fff" opacity=".18" />
      <circle cx="84" cy="84" r="44" fill="#fff" opacity=".18" />
      <path d="M60 50c-14 0-22 12-20 28 2 14 8 22 10 36 2 13 5 24 13 24 9 0 9-18 21-18s12 18 21 18c8 0 11-11 13-24 2-14 8-22 10-36 2-16-6-28-20-28-10 0-15 6-24 6s-14-6-24-6z"
            fill="#fff" stroke="#0c4a6e" strokeOpacity=".15" strokeWidth="3" />
      <path d="M56 66c3-5 8-7 13-7" stroke="#bae6fd" strokeWidth="5" strokeLinecap="round" fill="none" />
      <Spark x={126} y={44} s={1.2} />
      <Spark x={40} y={120} s={0.7} />
      <Spark x={134} y={112} s={0.55} />
    </svg>
  )
}

export function BeautyArt({ className }) {
  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true">
      <circle cx="80" cy="84" r="62" fill="#fff" opacity=".18" />
      {/* serum bottle */}
      <rect x="66" y="58" width="40" height="70" rx="12" fill="#fff" />
      <rect x="74" y="44" width="24" height="16" rx="4" fill="#fde68a" />
      <rect x="80" y="30" width="12" height="16" rx="6" fill="#fff" />
      <rect x="72" y="84" width="28" height="26" rx="6" fill="#fecdd3" />
      <circle cx="86" cy="97" r="5" fill="#fff" />
      {/* leaves */}
      <path d="M40 118c0-26 16-40 34-42-2 22-14 38-34 42z" fill="#bbf7d0" />
      <path d="M44 114c8-12 16-20 26-32" stroke="#16a34a" strokeOpacity=".35" strokeWidth="2.5" fill="none" />
      {/* drop */}
      <path d="M128 64c6 8 9 13 9 18a9 9 0 01-18 0c0-5 3-10 9-18z" fill="#fff" />
      <Spark x={124} y={36} s={1.1} />
      <Spark x={42} y={52} s={0.7} />
    </svg>
  )
}

export function MassageArt({ className }) {
  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true">
      <circle cx="80" cy="84" r="62" fill="#fff" opacity=".18" />
      {/* bamboo */}
      <rect x="118" y="26" width="9" height="104" rx="4" fill="#bbf7d0" />
      <rect x="117" y="58" width="11" height="4" rx="2" fill="#86efac" />
      <rect x="117" y="92" width="11" height="4" rx="2" fill="#86efac" />
      <path d="M127 60c12-10 20-10 26-6-8 8-16 10-26 6z" fill="#86efac" />
      {/* stones */}
      <ellipse cx="72" cy="124" rx="44" ry="12" fill="#44403c" opacity=".85" />
      <ellipse cx="72" cy="102" rx="34" ry="11" fill="#57534e" />
      <ellipse cx="72" cy="82" rx="25" ry="9" fill="#78716c" />
      <ellipse cx="72" cy="65" rx="16" ry="7" fill="#a8a29e" />
      <ellipse cx="64" cy="99" rx="10" ry="3" fill="#fff" opacity=".18" />
      {/* steam */}
      <path d="M60 50c-6-8 6-12 0-20M74 46c-6-8 6-12 0-20M88 50c-6-8 6-12 0-20" stroke="#fff" strokeWidth="3.5" strokeLinecap="round" fill="none" opacity=".8" />
    </svg>
  )
}

export function MedicalArt({ className }) {
  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true">
      <circle cx="80" cy="84" r="62" fill="#fff" opacity=".18" />
      <rect x="44" y="40" width="72" height="92" rx="12" fill="#fff" />
      <rect x="62" y="32" width="36" height="16" rx="6" fill="#c7d2fe" />
      <path d="M80 62v28M66 76h28" stroke="#6366f1" strokeWidth="8" strokeLinecap="round" />
      <rect x="58" y="104" width="44" height="5" rx="2.5" fill="#e0e7ff" />
      <rect x="58" y="116" width="30" height="5" rx="2.5" fill="#e0e7ff" />
      <path d="M118 104c0-10 14-10 14 0 0 8-14 16-14 16s-14-8-14-16c0-10 14-10 14 0z" fill="#fda4af" />
      <Spark x={36} y={44} s={0.8} />
    </svg>
  )
}

export function LotusArt({ className, color = '#fff' }) {
  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true">
      <g fill="none" stroke={color} strokeWidth="5" strokeLinecap="round" strokeLinejoin="round">
        <path d="M80 40c-14 15-21 30-21 45s7 26 21 32c14-6 21-17 21-32s-7-30-21-45z" />
        <path d="M59 94c-15-3-29 1-36 10 8 14 29 19 57 13" />
        <path d="M101 94c15-3 29 1 36 10-8 14-29 19-57 13" />
        <path d="M60 70c-10-6-22-6-30-2 2 12 10 20 22 24" />
        <path d="M100 70c10-6 22-6 30-2-2 12-10 20-22 24" />
      </g>
    </svg>
  )
}

/** Service groups shown to customers: which service categories each one holds, its colours and picture. */
export const GROUPS = [
  { key: 'dental', title: 'Nha khoa', sub: 'Khám, lấy cao răng, tẩy trắng, răng sứ, Implant, niềng răng',
    cats: ['dental'], bg: 'from-sky-500 to-cyan-400', soft: 'bg-sky-50 text-sky-800', Art: ToothArt },
  { key: 'beauty', title: 'Thẩm mỹ', sub: 'Chăm sóc da, trẻ hóa, triệt lông công nghệ cao',
    cats: ['aesthetic', 'spa'], bg: 'from-rose-400 to-orange-300', soft: 'bg-rose-50 text-rose-800', Art: BeautyArt },
  { key: 'body', title: 'Massage - Vật lý trị liệu', sub: 'Thư giãn, giảm đau mỏi cơ, phục hồi vận động',
    cats: ['massage', 'therapy'], bg: 'from-emerald-600 to-teal-400', soft: 'bg-emerald-50 text-emerald-800', Art: MassageArt },
  { key: 'medical', title: 'Khám bệnh', sub: 'Khám tổng quát, tư vấn với bác sĩ',
    cats: ['medical'], bg: 'from-indigo-500 to-violet-400', soft: 'bg-indigo-50 text-indigo-800', Art: MedicalArt },
  { key: 'other', title: 'Dịch vụ khác', sub: 'Các dịch vụ khác của chúng tôi',
    cats: ['other'], bg: 'from-stone-500 to-stone-400', soft: 'bg-stone-100 text-stone-700', Art: LotusArt },
]

export const groupOf = (category) => GROUPS.find((g) => g.cats.includes(category)) || GROUPS[GROUPS.length - 1]

/** The group a package belongs to: the one most of its services are in. */
export function packageGroup(pkg, services) {
  const count = {}
  for (const item of pkg.items) {
    const service = services.find((s) => s.id === item.service_id)
    const key = groupOf(service?.category).key
    count[key] = (count[key] || 0) + item.sessions
  }
  const best = Object.entries(count).sort((a, b) => b[1] - a[1])[0]?.[0]
  return GROUPS.find((g) => g.key === best) || GROUPS[GROUPS.length - 1]
}
