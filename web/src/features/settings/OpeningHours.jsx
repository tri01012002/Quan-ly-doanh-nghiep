const DAYS = ['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'Chủ nhật']
const inputTime = 'rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm'

/** "Thứ 2 - Thứ 7: 08:00–20:00; Chủ nhật: nghỉ" for a branch's opening hours. */
export function hoursText(hours) {
  if (!hours) return ''
  const text = (d) => (hours[d]?.length ? hours[d].map((r) => r.join('–')).join(', ') : 'nghỉ')
  const groups = []
  DAYS.forEach((_, d) => {
    const last = groups[groups.length - 1]
    if (last && last.text === text(d)) last.to = d
    else groups.push({ from: d, to: d, text: text(d) })
  })
  return groups.map((g) => `${DAYS[g.from]}${g.to > g.from ? ` - ${DAYS[g.to]}` : ''}: ${g.text}`).join('; ')
}

/** Opening hours by weekday: ``value`` {"0": [["08:00", "20:00"]], …} with Monday = 0, or null when not entered. */
export function OpeningHours({ value, onChange, disabled }) {
  if (!value) {
    return (
      <div className="text-sm text-slate-600">
        Chưa khai báo.{' '}
        {!disabled && <button type="button" className="text-indigo-700 hover:underline" onClick={() => onChange(Object.fromEntries(DAYS.map((_, d) => [d, [['08:00', '20:00']]])))}>Nhập giờ mở cửa</button>}
      </div>
    )
  }
  const set = (day, ranges) => onChange({ ...value, [day]: ranges })
  return (
    <div className="space-y-1.5">
      {DAYS.map((label, d) => {
        const ranges = value[d] || []
        return (
          <div key={label} className="flex flex-wrap items-center gap-2 text-sm">
            <label className="flex w-24 items-center gap-2"><input type="checkbox" checked={ranges.length > 0} disabled={disabled} onChange={(e) => set(d, e.target.checked ? [['08:00', '20:00']] : [])} />{label}</label>
            {ranges.map((r, i) => (
              <span key={i} className="flex items-center gap-1">
                {[0, 1].map((side) => (
                  <input key={side} type="time" className={inputTime} disabled={disabled} value={r[side]} aria-label={`${label}, ${side ? 'đóng cửa' : 'mở cửa'} ca ${i + 1}`}
                         onChange={(e) => set(d, ranges.map((x, j) => (j === i ? x.map((v, s) => (s === side ? e.target.value : v)) : x)))} />
                ))}
              </span>
            ))}
            {!ranges.length && <span className="text-slate-500">Nghỉ</span>}
            {!disabled && ranges.length === 1 && <button type="button" className="text-xs text-indigo-700 hover:underline" onClick={() => set(d, [['08:00', '12:00'], ['13:30', '20:00']])}>Nghỉ trưa</button>}
            {!disabled && ranges.length > 1 && <button type="button" className="text-xs text-indigo-700 hover:underline" onClick={() => set(d, [[ranges[0][0], ranges[ranges.length - 1][1]]])}>Mở cả ngày</button>}
            {!disabled && d === 0 && <button type="button" className="text-xs text-indigo-700 hover:underline" onClick={() => onChange(Object.fromEntries(DAYS.map((_, x) => [x, x < 6 ? ranges.map((r) => [...r]) : value[6] || []])))}>Áp dụng đến Thứ 7</button>}
          </div>
        )
      })}
    </div>
  )
}
