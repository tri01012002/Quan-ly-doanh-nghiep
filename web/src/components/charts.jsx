import { useEffect, useRef, useState } from 'react'

// One hue for a single series; the title says what is plotted. Same blue as the revenue bars of Lãi lỗ.
export const SERIES_COLOR = '#257de0'
const H = 190
const PAD = { top: 14, right: 8, bottom: 24, left: 46 }
const MAX_BAR = 24

function niceStep(span) {
  const raw = span / 4
  const mag = 10 ** Math.floor(Math.log10(raw || 1))
  return Math.max([1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || mag * 10, 1)
}

export const shortNumber = (n) => {
  const a = Math.abs(n)
  const s = a >= 1e9 ? `${+(a / 1e9).toFixed(1)} tỷ` : a >= 1e6 ? `${+(a / 1e6).toFixed(1)} tr` : a >= 1e4 ? `${Math.round(a / 1e3)} k` : a.toLocaleString('vi-VN')
  return `${n < 0 ? '−' : ''}${a >= 1e6 ? s.replace('.', ',') : s}`
}

/** The width the chart really has, so its text keeps its size on a phone. */
function useWidth() {
  const ref = useRef(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    observer.observe(ref.current)
    return () => observer.disconnect()
  }, [])
  return [ref, width]
}

/** Columns of one series. ``rows``: [{ key, label, title, value }]; ``format`` writes a value in the tooltip. */
export function ColumnChart({ title, rows, format }) {
  const [ref, width] = useWidth()
  const [hover, setHover] = useState(null)
  const max = Math.max(...rows.map((r) => r.value), 0)
  const step = niceStep(max || 4)
  const top = Math.max(Math.ceil(max / step) * step, step)
  const plot = Math.max(width - PAD.left - PAD.right, 10)
  const base = H - PAD.bottom
  const y = (v) => PAD.top + ((top - v) * (base - PAD.top)) / top
  const band = plot / Math.max(rows.length, 1)
  const bar = Math.max(Math.min(MAX_BAR, band - 2), 2)
  const every = Math.ceil(44 / band)
  const ticks = []
  for (let t = 0; t <= top + 1e-6; t += step) ticks.push(t)
  const best = max > 0 ? rows.findIndex((r) => r.value === max) : -1

  return (
    <figure className="min-w-0">
      <figcaption className="text-sm font-medium text-slate-900">{title}</figcaption>
      <div ref={ref} className="relative" style={{ height: H }} onMouseLeave={() => setHover(null)}>
        {width > 0 && (
          <svg width={width} height={H} role="img" aria-label={`${title}: cao nhất ${best >= 0 ? `${format(max)}, ${rows[best].title}` : 'chưa có số liệu'}`}>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={PAD.left} x2={width - PAD.right} y1={y(t)} y2={y(t)} stroke={t === 0 ? '#94a3b8' : '#e2e8f0'} strokeWidth="1" />
                <text x={PAD.left - 6} y={y(t)} dy="0.32em" textAnchor="end" className="fill-slate-500 tabular-nums" fontSize="11">{shortNumber(t)}</text>
              </g>
            ))}
            {rows.map((r, i) => {
              const cx = PAD.left + band * i + band / 2
              const h = r.value > 0 ? Math.max(base - y(r.value), 1) : 0
              const x = cx - bar / 2
              const c = Math.min(4, h, bar / 2)
              return (
                <g key={r.key}>
                  {h > 0 && (
                    <path d={`M${x},${base} V${base - h + c} Q${x},${base - h} ${x + c},${base - h} H${x + bar - c} Q${x + bar},${base - h} ${x + bar},${base - h + c} V${base} Z`}
                          fill={SERIES_COLOR} opacity={hover == null || hover === i ? 1 : 0.45} />
                  )}
                  {i % every === 0 && cx > PAD.left + 8 && (
                    <text x={cx} y={H - 7} textAnchor="middle" fontSize="11" className="fill-slate-500">{r.label}</text>
                  )}
                  <rect x={PAD.left + band * i} y={PAD.top} width={band} height={base - PAD.top} fill="transparent"
                        onMouseEnter={() => setHover(i)} onClick={() => setHover(i)} />
                </g>
              )
            })}
          </svg>
        )}
        {hover != null && rows[hover] && (
          <div className="pointer-events-none absolute top-1 z-10 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs shadow-md"
               style={hover > rows.length / 2 ? { right: width - (PAD.left + band * hover) + 4 } : { left: PAD.left + band * (hover + 1) + 4 }}>
            <div className="text-slate-500">{rows[hover].title}</div>
            <div className="font-medium tabular-nums text-slate-900">{format(rows[hover].value)}</div>
          </div>
        )}
      </div>
    </figure>
  )
}

/** A number in a table with a thin bar behind it, to compare rows at a glance. */
export function BarCell({ value, max, children }) {
  return (
    <div className="min-w-[7rem]">
      <div className="text-right tabular-nums">{children}</div>
      <div className="mt-1 h-1 rounded-full bg-slate-100" aria-hidden="true">
        <div className="h-1 rounded-full" style={{ width: `${max > 0 ? Math.max((100 * value) / max, value > 0 ? 2 : 0) : 0}%`, background: SERIES_COLOR }} />
      </div>
    </div>
  )
}
