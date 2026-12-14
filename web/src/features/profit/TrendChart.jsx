import { useState } from 'react'

import { vnd } from '../../lib/time.js'

// Two series on one axis: revenue and net profit (which can be below zero).
const SERIES = [
  { key: 'revenue_vnd', label: 'Doanh thu', color: '#257de0' },
  { key: 'net_profit_vnd', label: 'Lãi ròng', color: '#f47230' },
]
const W = 560
const H = 220
const PAD = { top: 12, right: 8, bottom: 26, left: 56 }
const BAR = 14
const GAP = 2

function niceStep(span) {
  const raw = span / 4
  const mag = 10 ** Math.floor(Math.log10(raw || 1))
  return [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || mag * 10
}

const short = (n) => {
  const a = Math.abs(n)
  const s = a >= 1e9 ? `${+(a / 1e9).toFixed(1)} tỷ` : a >= 1e6 ? `${+(a / 1e6).toFixed(1)} tr` : a >= 1e3 ? `${Math.round(a / 1e3)} k` : `${a}`
  return `${n < 0 ? '−' : ''}${s.replace('.', ',')}`
}
const monthLabel = (m) => `T${Number(m.slice(5))}/${m.slice(2, 4)}`

export function TrendChart({ months }) {
  const [hover, setHover] = useState(null)
  const [asTable, setAsTable] = useState(false)
  const values = months.flatMap((m) => SERIES.map((s) => m[s.key]))
  const step = niceStep(Math.max(...values, 0) - Math.min(...values, 0) || 1)
  const top = Math.ceil(Math.max(...values, 0) / step) * step || step
  const bottom = Math.floor(Math.min(...values, 0) / step) * step
  const y = (v) => PAD.top + ((top - v) * (H - PAD.top - PAD.bottom)) / (top - bottom)
  const ticks = []
  for (let t = bottom; t <= top + 1e-6; t += step) ticks.push(t)
  const band = (W - PAD.left - PAD.right) / months.length
  const zero = y(0)

  return (
    <div className="mt-2">
      <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
        {SERIES.map((s) => (
          <span key={s.key} className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: s.color }} aria-hidden="true" />{s.label}
          </span>
        ))}
        <button type="button" className="ml-auto text-indigo-700 hover:underline" onClick={() => setAsTable((v) => !v)}>
          {asTable ? 'Xem biểu đồ' : 'Xem bảng số'}
        </button>
      </div>
      {asTable ? (
        <table className="mt-2 w-full text-sm">
          <thead><tr className="text-left text-xs text-slate-500"><th className="py-1">Tháng</th><th className="py-1 text-right">Doanh thu</th><th className="py-1 text-right">Lãi gộp</th><th className="py-1 text-right">Chi phí</th><th className="py-1 text-right">Lãi ròng</th><th className="py-1 text-right">Tiền thu</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {months.map((m) => (
              <tr key={m.month}>
                <td className="py-1">{monthLabel(m.month)}{m.partial ? ' (đến hôm nay)' : ''}</td>
                <td className="py-1 text-right tabular-nums">{vnd(m.revenue_vnd)}</td>
                <td className="py-1 text-right tabular-nums">{vnd(m.gross_profit_vnd)}</td>
                <td className="py-1 text-right tabular-nums">{vnd(m.expenses_vnd)}</td>
                <td className="py-1 text-right tabular-nums">{vnd(m.net_profit_vnd)}</td>
                <td className="py-1 text-right tabular-nums">{vnd(m.collected_vnd)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="relative">
          <svg viewBox={`0 0 ${W} ${H}`} className="mt-1 w-full" role="img"
               aria-label="Doanh thu và lãi ròng theo tháng; bấm Xem bảng số để đọc số liệu">
            {ticks.map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} stroke={t === 0 ? '#94a3b8' : '#e2e8f0'} strokeWidth="1" />
                <text x={PAD.left - 6} y={y(t)} dy="0.32em" textAnchor="end" className="fill-slate-500" fontSize="10">{short(t)}</text>
              </g>
            ))}
            {months.map((m, i) => {
              const cx = PAD.left + band * i + band / 2
              return (
                <g key={m.month}>
                  {SERIES.map((s, j) => {
                    const v = m[s.key]
                    const x = cx - BAR - GAP / 2 + j * (BAR + GAP)
                    const h = Math.max(Math.abs(y(v) - zero), v ? 1 : 0)
                    const r = Math.min(4, h)
                    // Rounded at the data end only, square on the zero line.
                    const d = v >= 0
                      ? `M${x},${zero} V${zero - h + r} Q${x},${zero - h} ${x + r},${zero - h} H${x + BAR - r} Q${x + BAR},${zero - h} ${x + BAR},${zero - h + r} V${zero} Z`
                      : `M${x},${zero} V${zero + h - r} Q${x},${zero + h} ${x + r},${zero + h} H${x + BAR - r} Q${x + BAR},${zero + h} ${x + BAR},${zero + h - r} V${zero} Z`
                    return <path key={s.key} d={d} fill={s.color} opacity={hover == null || hover === i ? 1 : 0.45} />
                  })}
                  <text x={cx} y={H - 8} textAnchor="middle" fontSize="10" className="fill-slate-500">{monthLabel(m.month)}{m.partial ? '*' : ''}</text>
                  <rect x={PAD.left + band * i} y={PAD.top} width={band} height={H - PAD.top - PAD.bottom} fill="transparent"
                        onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} />
                </g>
              )
            })}
          </svg>
          {hover != null && (
            <div className="pointer-events-none absolute top-2 z-10 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow-md"
                 style={{ left: `${Math.min(((PAD.left + band * hover + band) / W) * 100, 62)}%` }}>
              <div className="font-medium text-slate-900">{monthLabel(months[hover].month)}{months[hover].partial ? ' (đến hôm nay)' : ''}</div>
              {SERIES.map((s) => (
                <div key={s.key} className="flex items-center gap-1.5 text-slate-700">
                  <span className="h-2 w-2 rounded-sm" style={{ background: s.color }} aria-hidden="true" />
                  {s.label}: <span className="tabular-nums">{vnd(months[hover][s.key])}</span>
                </div>
              ))}
              <div className="text-slate-500">Chi phí vận hành: {vnd(months[hover].expenses_vnd)}</div>
            </div>
          )}
          <p className="text-xs text-slate-500">* tháng hiện tại, tính đến hôm nay.</p>
        </div>
      )}
    </div>
  )
}
