// Per-trade charts on service records (phase 13): tooth chart for dental, pain scale and body areas for therapy,
// skin type and concerns for aesthetic, and the before / after photo compare. Labels come from the server
// (/crm/chart-options) so the form and the checks use one list.
import { useEffect, useState } from 'react'

import { api, apiBlob } from '../../lib/api.js'
import { Empty, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, useLoad } from '../settings/common.jsx'
import { dmy } from '../cashier/common.jsx'

let optionsCache = null
export function useChartOptions() {
  const [opts] = useLoad(() => (optionsCache ? Promise.resolve(optionsCache) : api('/crm/chart-options').then((o) => (optionsCache = o))), [])
  return opts
}

// Fill and a short code per tooth state; the code keeps the chart readable without color (and when printed).
const TOOTH_STYLE = {
  sound: ['bg-white border-slate-300 text-slate-500', ''],
  caries: ['bg-red-500 border-red-600 text-white', 'S'],
  filled: ['bg-sky-500 border-sky-600 text-white', 'T'],
  root_canal: ['bg-violet-500 border-violet-600 text-white', 'CT'],
  crown: ['bg-amber-400 border-amber-500 text-slate-900', 'BS'],
  veneer: ['bg-amber-100 border-amber-400 text-slate-800', 'MD'],
  bridge: ['bg-orange-300 border-orange-500 text-slate-900', 'CR'],
  implant: ['bg-emerald-500 border-emerald-600 text-white', 'IM'],
  missing: ['bg-slate-200 border-slate-400 text-slate-500 line-through', 'M'],
  extract: ['bg-rose-800 border-rose-900 text-white', 'N'],
  watch: ['bg-yellow-200 border-yellow-500 text-slate-900', '?'],
}
const UPPER = (q1, q2, n) => [...Array.from({ length: n }, (_, i) => `${q1}${n - i}`), ...Array.from({ length: n }, (_, i) => `${q2}${i + 1}`)]
const ROWS = {
  adult: [UPPER(1, 2, 8), UPPER(4, 3, 8)],
  milk: [UPPER(5, 6, 5), UPPER(8, 7, 5)],
}

function Tooth({ number, entry, selected, onClick }) {
  const [style, code] = TOOTH_STYLE[entry?.state] || ['bg-white border-slate-200 text-slate-400', '']
  const Tag = onClick ? 'button' : 'div'
  return (
    <Tag type={onClick ? 'button' : undefined} onClick={onClick}
      title={entry ? `${number}${entry.surfaces ? ` (${entry.surfaces})` : ''}${entry.note ? ` · ${entry.note}` : ''}` : number}
      className={`flex h-11 w-8 flex-col items-center justify-center rounded-md border text-[10px] leading-tight ${style} ${entry?.faded ? 'opacity-40' : ''} ${selected ? 'ring-2 ring-indigo-500 ring-offset-1' : ''} ${onClick ? 'hover:ring-2 hover:ring-indigo-300' : ''}`}>
      <span className="font-semibold">{number}</span>
      <span className="h-3">{code}{entry?.surfaces ? <sup>{entry.surfaces}</sup> : null}</span>
    </Tag>
  )
}

export function ToothChart({ teeth, opts, selected, onPick, showMilk }) {
  const sets = showMilk ? ['adult', 'milk'] : ['adult']
  return (
    <div className="space-y-3 overflow-x-auto">
      {sets.map((set) => (
        <div key={set} className="space-y-1">
          {set === 'milk' && <div className="text-xs text-slate-500">Răng sữa</div>}
          {ROWS[set].map((row, i) => (
            <div key={i} className={`flex gap-1 ${i === 0 ? 'border-b border-dashed border-slate-300 pb-1' : ''}`}>
              {row.map((n, j) => (
                <div key={n} className={`flex ${j === row.length / 2 ? 'ml-3 border-l border-dashed border-slate-300 pl-3' : ''}`}>
                  <Tooth number={n} entry={teeth?.[n]} selected={selected === n} onClick={onPick ? () => onPick(n) : undefined} />
                </div>
              ))}
            </div>
          ))}
        </div>
      ))}
      <ToothLegend opts={opts} teeth={teeth} />
    </div>
  )
}

function ToothLegend({ opts, teeth }) {
  if (!opts) return null
  const used = new Set(Object.values(teeth || {}).filter((t) => !t.faded).map((t) => t.state))
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600">
      {Object.entries(opts.tooth_states).filter(([k]) => k !== 'sound').map(([k, label]) => (
        <span key={k} className={`flex items-center gap-1 ${used.size && !used.has(k) ? 'opacity-50' : ''}`}>
          <span className={`inline-flex h-4 min-w-4 items-center justify-center rounded border px-0.5 text-[9px] ${TOOTH_STYLE[k][0]}`}>{TOOTH_STYLE[k][1]}</span>{label}
        </span>
      ))}
      <span className="text-slate-400">· Mặt răng: M gần, O nhai, D xa, B ngoài, L trong</span>
    </div>
  )
}

// --------------------------------------------------------------------------- editors (inside the record dialog)

export function ChartEditor({ category, value, onChange, current }) {
  const opts = useChartOptions()
  if (!opts || !['dental', 'therapy', 'aesthetic'].includes(category)) return null
  return (
    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
      {category === 'dental' && <DentalEditor opts={opts} value={value} onChange={onChange} current={current} />}
      {category === 'therapy' && <TherapyEditor opts={opts} value={value} onChange={onChange} />}
      {category === 'aesthetic' && <SkinEditor opts={opts} value={value} onChange={onChange} />}
    </div>
  )
}

function DentalEditor({ opts, value, onChange, current }) {
  const teeth = value?.teeth || {}
  const [picked, setPicked] = useState(null)
  const [milk, setMilk] = useState(Object.keys(teeth).some((n) => Number(n) > 50))
  const entry = picked ? teeth[picked] : null
  // onChange takes an updater so quick taps build on each other, not on a stale copy.
  const setTooth = (patch) => onChange((prev) => {
    const cur = prev?.teeth || {}
    const old = cur[picked] || { state: 'caries' }
    return { teeth: { ...cur, [picked]: { ...old, ...(typeof patch === 'function' ? patch(old) : patch) } } }
  })
  const clear = () => onChange((prev) => {
    const next = { ...(prev?.teeth || {}) }
    delete next[picked]
    return Object.keys(next).length ? { teeth: next } : null
  })
  const toggleSurface = (s) => setTooth((old) => {
    const have = old.surfaces || ''
    return { surfaces: have.includes(s) ? have.replace(s, '') : have + s }
  })
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3 text-sm">
        <span className="font-medium text-slate-800">Sơ đồ răng của lần này</span>
        <span className="text-xs text-slate-500">Bấm vào răng để ghi; răng chưa bấm giữ nguyên như lần trước.</span>
        <label className="ml-auto flex items-center gap-1 text-xs text-slate-600"><input type="checkbox" checked={milk} onChange={(e) => setMilk(e.target.checked)} /> Răng sữa</label>
      </div>
      <ToothChart teeth={{ ...dimmed(current), ...teeth }} opts={opts} selected={picked} onPick={setPicked} showMilk={milk} />
      {picked && (
        <div className="space-y-2 rounded-lg border border-indigo-200 bg-white p-3">
          <div className="flex items-center gap-2 text-sm">
            <span className="font-semibold">Răng {picked}</span>
            {current?.[picked] && !entry && <span className="text-xs text-slate-500">Lần trước: {opts.tooth_states[current[picked].state]} ({dmy(current[picked].day)})</span>}
            {entry && <button type="button" className="ml-auto text-xs text-rose-700 hover:underline" onClick={clear}>Bỏ răng này khỏi lần ghi</button>}
          </div>
          <div className="flex flex-wrap gap-1">
            {Object.entries(opts.tooth_states).map(([k, label]) => (
              <button key={k} type="button" onClick={() => setTooth({ state: k })}
                className={`rounded-full border px-2.5 py-1 text-xs ${entry?.state === k ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:border-indigo-400'}`}>{label}</button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-slate-600">Mặt răng:</span>
            {opts.surfaces.map((s) => (
              <button key={s} type="button" disabled={!entry} onClick={() => toggleSurface(s)}
                className={`h-7 w-7 rounded border font-semibold ${entry?.surfaces?.includes(s) ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300 bg-white text-slate-700'} disabled:opacity-40`}>{s}</button>
            ))}
            <input className={`${inputClass} !w-64`} placeholder="Ghi chú răng này (không bắt buộc)" disabled={!entry} maxLength={300}
              value={entry?.note || ''} onChange={(e) => setTooth({ note: e.target.value })} />
          </div>
        </div>
      )}
    </div>
  )
}

// Earlier state shown faded behind this visit's marks, so the doctor sees the whole mouth while writing.
const dimmed = (current) => Object.fromEntries(Object.entries(current || {}).map(([n, t]) => [n, { ...t, faded: true, note: t.note ? `Lần trước: ${t.note}` : 'Lần trước' }]))

function Scale({ label, value, onChange }) {
  return (
    <div className="space-y-1">
      <div className="text-xs font-medium text-slate-700">{label}{value != null && <span className="ml-1 text-slate-500">· {value}/10</span>}</div>
      <div className="flex gap-1">
        {Array.from({ length: 11 }, (_, i) => (
          <button key={i} type="button" onClick={() => onChange(value === i ? null : i)}
            className={`h-8 w-8 rounded border text-xs font-semibold ${value === i ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:border-indigo-400'}`}>{i}</button>
        ))}
      </div>
    </div>
  )
}

const tidy = (obj) => {
  const out = Object.fromEntries(Object.entries(obj).filter(([, v]) => v != null && !(Array.isArray(v) && !v.length) && !(typeof v === 'object' && !Array.isArray(v) && !Object.keys(v).length)))
  return Object.keys(out).length ? out : null
}

function Chips({ options, picked, onToggle }) {
  return (
    <div className="flex flex-wrap gap-1">
      {Object.entries(options).map(([k, label]) => (
        <button key={k} type="button" onClick={() => onToggle(k)}
          className={`rounded-full border px-2.5 py-1 text-xs ${picked(k) ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300 bg-white text-slate-700 hover:border-indigo-400'}`}>{label}</button>
      ))}
    </div>
  )
}

function TherapyEditor({ opts, value, onChange }) {
  const v = value || {}
  const set = (patch) => onChange((prev) => tidy({ ...(prev || {}), ...(typeof patch === 'function' ? patch(prev || {}) : patch) }))
  const areas = v.areas || []
  return (
    <div className="space-y-3">
      <div className="text-sm font-medium text-slate-800">Thang đau và vùng trị liệu</div>
      <div className="flex flex-wrap gap-4">
        <Scale label="Đau trước buổi (0 không đau – 10 đau nhất)" value={v.pain_before ?? null} onChange={(x) => set({ pain_before: x })} />
        <Scale label="Đau sau buổi" value={v.pain_after ?? null} onChange={(x) => set({ pain_after: x })} />
      </div>
      <div className="space-y-1">
        <div className="text-xs font-medium text-slate-700">Vùng làm</div>
        <Chips options={opts.body_areas} picked={(k) => areas.includes(k)} onToggle={(k) => set((p) => { const a = p.areas || []; return { areas: a.includes(k) ? a.filter((x) => x !== k) : [...a, k] } })} />
      </div>
      <div className="space-y-1">
        <div className="text-xs font-medium text-slate-700">Lực</div>
        <Chips options={opts.pressures} picked={(k) => v.pressure === k} onToggle={(k) => set({ pressure: v.pressure === k ? null : k })} />
      </div>
    </div>
  )
}

function SkinEditor({ opts, value, onChange }) {
  const v = value || {}
  const set = (patch) => onChange((prev) => tidy({ ...(prev || {}), ...(typeof patch === 'function' ? patch(prev || {}) : patch) }))
  const concerns = v.concerns || {}
  const setConcern = (k, level) => set((p) => {
    const next = { ...(p.concerns || {}) }
    if (level == null) delete next[k]
    else next[k] = level
    return { concerns: next }
  })
  return (
    <div className="space-y-3">
      <div className="text-sm font-medium text-slate-800">Tình trạng da</div>
      <div className="flex flex-wrap items-start gap-4">
        <div className="space-y-1">
          <div className="text-xs font-medium text-slate-700">Loại da</div>
          <Chips options={opts.skin_types} picked={(k) => v.skin_type === k} onToggle={(k) => set({ skin_type: v.skin_type === k ? null : k })} />
        </div>
        <div className="space-y-1">
          <div className="text-xs font-medium text-slate-700" title="Thang Fitzpatrick: I rất sáng, dễ cháy nắng – VI rất sẫm. Dùng để chọn mức laser, peel.">Fitzpatrick ⓘ</div>
          <Chips options={{ 1: 'I', 2: 'II', 3: 'III', 4: 'IV', 5: 'V', 6: 'VI' }} picked={(k) => v.fitzpatrick === Number(k)} onToggle={(k) => set({ fitzpatrick: v.fitzpatrick === Number(k) ? null : Number(k) })} />
        </div>
      </div>
      <div className="space-y-1">
        <div className="text-xs font-medium text-slate-700">Vấn đề và mức độ (1 nhẹ – 5 nặng)</div>
        <div className="grid gap-1 sm:grid-cols-2">
          {Object.entries(opts.skin_concerns).map(([k, label]) => (
            <div key={k} className="flex items-center gap-2 text-xs">
              <span className="w-28 text-slate-700">{label}</span>
              {[1, 2, 3, 4, 5].map((n) => (
                <button key={n} type="button" onClick={() => setConcern(k, concerns[k] === n ? null : n)}
                  className={`h-6 w-6 rounded border font-semibold ${concerns[k] === n ? 'border-indigo-600 bg-indigo-600 text-white' : 'border-slate-300 bg-white text-slate-600'}`}>{n}</button>
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

// --------------------------------------------------------------------------- compact view on a record card

export function ChartView({ category, chart }) {
  const opts = useChartOptions()
  if (!chart || !opts) return null
  if (category === 'dental') {
    return (
      <div className="flex flex-wrap gap-1 text-xs">
        {Object.entries(chart.teeth).map(([n, t]) => (
          <span key={n} className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-slate-700">
            <b>{n}</b> {opts.tooth_states[t.state]}{t.surfaces && ` (${t.surfaces})`}{t.note && ` · ${t.note}`}
          </span>
        ))}
      </div>
    )
  }
  const parts = []
  if (category === 'therapy') {
    if (chart.pain_before != null || chart.pain_after != null) parts.push(`Đau ${chart.pain_before ?? '?'} → ${chart.pain_after ?? '?'} /10`)
    if (chart.areas) parts.push(chart.areas.map((a) => opts.body_areas[a]).join(', '))
    if (chart.pressure) parts.push(`Lực ${opts.pressures[chart.pressure].toLowerCase()}`)
  } else {
    if (chart.skin_type) parts.push(`Da ${opts.skin_types[chart.skin_type].toLowerCase()}`)
    if (chart.fitzpatrick) parts.push(`Fitzpatrick ${['I', 'II', 'III', 'IV', 'V', 'VI'][chart.fitzpatrick - 1]}`)
    if (chart.concerns) parts.push(Object.entries(chart.concerns).map(([k, n]) => `${opts.skin_concerns[k]} ${n}/5`).join(', '))
  }
  return <div className="text-sm text-slate-700"><span className="font-medium">Phiếu: </span>{parts.join(' · ')}</div>
}

// --------------------------------------------------------------------------- the customer's charts tab

export function CustomerCharts({ customerId }) {
  const opts = useChartOptions()
  const [data, error] = useLoad(() => api(`/crm/customers/${customerId}/charts`), [customerId])
  if (error) return <ErrorBanner error={error} />
  if (!data || !opts) return <Empty>Đang tải…</Empty>
  const hasTeeth = Object.keys(data.teeth).length > 0
  const nothing = !hasTeeth && !data.therapy.length && !data.aesthetic.length && !data.photos.length
  if (nothing) return <Card className="p-6 text-center text-sm text-slate-500">Chưa có phiếu nào. Khi ghi hồ sơ nha khoa, trị liệu hoặc thẩm mỹ, phần phiếu sẽ hiện ở đây theo thời gian.</Card>
  return (
    <div className="space-y-4">
      {hasTeeth && (
        <Card className="space-y-2 p-4">
          <div className="flex items-baseline gap-2"><h3 className="font-semibold text-slate-900">Sơ đồ răng hiện tại</h3><span className="text-xs text-slate-500">tình trạng mới nhất của từng răng qua mọi lần khám</span></div>
          <ToothChart teeth={data.teeth} opts={opts} showMilk={Object.keys(data.teeth).some((n) => Number(n) > 50)} />
          <ToothTable teeth={data.teeth} opts={opts} />
        </Card>
      )}
      {data.therapy.length > 0 && <PainTrend visits={data.therapy} areas={data.therapy_areas} opts={opts} />}
      {data.aesthetic.length > 0 && <SkinTrend visits={data.aesthetic} opts={opts} />}
      {data.photos.length > 0 && <PhotoCompare photos={data.photos} />}
    </div>
  )
}

function ToothTable({ teeth, opts }) {
  const rows = Object.entries(teeth).filter(([, t]) => t.state !== 'sound')
  if (!rows.length) return null
  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-xs text-indigo-700">Xem dạng bảng ({rows.length} răng)</summary>
      <table className="mt-2 w-full text-left text-xs">
        <thead className="text-slate-500"><tr><th className="py-1">Răng</th><th>Tình trạng</th><th>Mặt</th><th>Ghi chú</th><th>Ngày ghi</th></tr></thead>
        <tbody>
          {rows.map(([n, t]) => (
            <tr key={n} className="border-t border-slate-100">
              <td className="py-1 font-semibold">{n}</td><td>{opts.tooth_states[t.state]}</td><td>{t.surfaces || '—'}</td><td>{t.note || ''}</td><td>{dmy(t.day)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  )
}

const BEFORE = '#d97706'
const AFTER = '#4f46e5'

function PainTrend({ visits, areas, opts }) {
  const [hover, setHover] = useState(null)
  const points = visits.filter((v) => v.pain_before != null || v.pain_after != null)
  const W = 560, H = 200, L = 32, R = 64, T = 12, B = 28
  const x = (i) => L + (points.length === 1 ? (W - L - R) / 2 : (i * (W - L - R)) / (points.length - 1))
  const y = (v) => T + ((10 - v) * (H - T - B)) / 10
  const line = (key) => points.map((p, i) => (p[key] == null ? null : `${x(i)},${y(p[key])}`)).filter(Boolean).join(' ')
  const last = points[points.length - 1]
  const topAreas = Object.entries(areas).sort((a, b) => b[1] - a[1])
  return (
    <Card className="space-y-3 p-4">
      <div className="flex flex-wrap items-baseline gap-2">
        <h3 className="font-semibold text-slate-900">Mức đau qua các buổi</h3>
        <span className="flex items-center gap-3 text-xs text-slate-600">
          <span className="flex items-center gap-1"><span className="inline-block h-0.5 w-4" style={{ background: BEFORE }} />Trước buổi</span>
          <span className="flex items-center gap-1"><span className="inline-block h-0.5 w-4" style={{ background: AFTER }} />Sau buổi</span>
        </span>
      </div>
      {points.length > 0 && (
        <div className="relative">
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-2xl" role="img" aria-label="Mức đau trước và sau từng buổi trị liệu">
            {[0, 5, 10].map((v) => (
              <g key={v}>
                <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="#e2e8f0" strokeWidth="1" />
                <text x={L - 6} y={y(v) + 3} textAnchor="end" fontSize="10" fill="#64748b">{v}</text>
              </g>
            ))}
            {points.map((p, i) => <text key={p.record_id} x={x(i)} y={H - 8} textAnchor="middle" fontSize="10" fill="#64748b">{dmy(p.day).slice(0, 5)}</text>)}
            {hover != null && <line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="#94a3b8" strokeWidth="1" />}
            {[['pain_before', BEFORE, 'Trước'], ['pain_after', AFTER, 'Sau']].map(([key, color, label]) => (
              <g key={key}>
                <polyline points={line(key)} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" />
                {points.map((p, i) => p[key] != null && <circle key={i} cx={x(i)} cy={y(p[key])} r="4" fill={color} stroke="#fff" strokeWidth="2" />)}
                {last[key] != null && <text x={x(points.length - 1) + 8} y={y(last[key]) + (key === 'pain_before' ? -2 : 10)} fontSize="11" fill="#334155">{label} {last[key]}</text>}
              </g>
            ))}
            {points.map((p, i) => (
              <rect key={p.record_id} x={x(i) - 20} y={T} width="40" height={H - T - B} fill="transparent"
                onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} />
            ))}
          </svg>
          {hover != null && (
            <div className="pointer-events-none absolute top-0 whitespace-nowrap rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs shadow"
              style={{ left: `${(x(hover) / W) * 100}%`, transform: `translateX(${x(hover) > W * 0.7 ? '-100%' : x(hover) < W * 0.3 ? '0' : '-50%'})` }}>
              <div className="font-medium text-slate-800">{dmy(points[hover].day)} · {points[hover].title}</div>
              <div className="text-slate-600">Trước {points[hover].pain_before ?? '—'} → sau {points[hover].pain_after ?? '—'}</div>
            </div>
          )}
        </div>
      )}
      {topAreas.length > 0 && (
        <div className="text-sm text-slate-700"><span className="font-medium">Vùng hay làm: </span>{topAreas.map(([k, n]) => `${opts.body_areas[k]} (${n} buổi)`).join(', ')}</div>
      )}
    </Card>
  )
}

function SkinTrend({ visits, opts }) {
  const used = Object.keys(opts.skin_concerns).filter((k) => visits.some((v) => v.concerns?.[k]))
  const latest = [...visits].reverse().find((v) => v.skin_type)
  return (
    <Card className="space-y-3 p-4">
      <div className="flex flex-wrap items-baseline gap-2">
        <h3 className="font-semibold text-slate-900">Tình trạng da qua các lần</h3>
        {latest && <span className="text-xs text-slate-500">Loại da gần nhất: {opts.skin_types[latest.skin_type]}{latest.fitzpatrick ? ` · Fitzpatrick ${['I', 'II', 'III', 'IV', 'V', 'VI'][latest.fitzpatrick - 1]}` : ''}</span>}
      </div>
      {used.length > 0 && (
        <div className="overflow-x-auto">
          <table className="text-left text-xs">
            <thead><tr><th className="pr-4 font-medium text-slate-500">Vấn đề (1–5)</th>{visits.map((v) => <th key={v.record_id} className="px-2 font-medium text-slate-500">{dmy(v.day).slice(0, 5)}</th>)}</tr></thead>
            <tbody>
              {used.map((k) => (
                <tr key={k} className="border-t border-slate-100">
                  <td className="py-1.5 pr-4 text-slate-700">{opts.skin_concerns[k]}</td>
                  {visits.map((v) => {
                    const n = v.concerns?.[k]
                    return (
                      <td key={v.record_id} className="px-2">
                        {n ? (
                          <span className="flex items-center gap-1">
                            <span className="inline-block h-2 rounded-sm bg-indigo-500" style={{ width: `${n * 8}px` }} />
                            <span className="text-slate-700">{n}</span>
                          </span>
                        ) : <span className="text-slate-300">—</span>}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

function Photo({ photo }) {
  const [url, setUrl] = useState(null)
  useEffect(() => {
    if (!photo) return undefined
    let alive = true
    let made = null
    apiBlob(`/crm/record-files/${photo.id}/content`).then((b) => {
      made = URL.createObjectURL(b)
      if (alive) setUrl(made)
    }).catch(() => {})
    return () => { alive = false; setUrl(null); if (made) URL.revokeObjectURL(made) }
  }, [photo?.id])
  if (!photo) return <div className="flex aspect-[4/5] items-center justify-center rounded-lg bg-slate-100 text-xs text-slate-400">Chọn ảnh</div>
  return (
    <figure className="space-y-1">
      <div className="flex aspect-[4/5] items-center justify-center overflow-hidden rounded-lg bg-slate-100">
        {url ? <img src={url} alt={photo.name} className="h-full w-full object-contain" /> : <span className="text-xs text-slate-400">Đang tải…</span>}
      </div>
      <figcaption className="text-xs text-slate-600">{dmy(photo.day)} · {photo.title}</figcaption>
    </figure>
  )
}

function PhotoCompare({ photos }) {
  const [a, setA] = useState(photos[0]?.id)
  const [b, setB] = useState(photos[photos.length - 1]?.id)
  const pick = (id) => photos.find((p) => p.id === id)
  const select = (value, onChange) => (
    <select className={inputClass} value={value || ''} onChange={(e) => onChange(e.target.value)}>
      {photos.map((p) => <option key={p.id} value={p.id}>{dmy(p.day)} · {p.title} · {p.name}</option>)}
    </select>
  )
  return (
    <Card className="space-y-3 p-4">
      <div className="flex items-baseline gap-2"><h3 className="font-semibold text-slate-900">So sánh ảnh trước / sau</h3><span className="text-xs text-slate-500">{photos.length} ảnh trong các hồ sơ</span></div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2"><div className="text-xs font-medium text-slate-700">Trước</div>{select(a, setA)}<Photo photo={pick(a)} /></div>
        <div className="space-y-2"><div className="text-xs font-medium text-slate-700">Sau</div>{select(b, setB)}<Photo photo={pick(b)} /></div>
      </div>
      <p className="text-xs text-slate-500">Ảnh là thông tin sức khỏe: chỉ xem trong hệ thống, không gửi ra ngoài khi chưa có sự đồng ý của khách.</p>
    </Card>
  )
}
