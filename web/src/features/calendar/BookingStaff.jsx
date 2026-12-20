import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { DEPARTMENTS } from '../../lib/labels.js'
import { Button, ErrorBanner, inputClass } from '../../components/ui.jsx'
import { COMMISSION_ROLES } from '../settings/CommissionSection.jsx'

/**
 * Nhân viên tham gia một lượt dịch vụ (Excel nghiệp vụ kế toán KT-004…KT-008): tư vấn, thực hiện, giới thiệu, phụ tá,
 * CTV. Nhiều người một vai trò thì nhập tỷ lệ % hoặc số phần; một người có thể giữ nhiều vai trò. Hoa hồng tính theo đây.
 */
export function BookingStaff({ booking, staff, canEdit, onChanged }) {
  const [data, setData] = useState(null)
  const [rows, setRows] = useState(null) // editing: [{ role, employee_id, share }]
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const load = () => api(`/bookings/${booking.id}/staff`).then(setData).catch((e) => setError(errorText(e)))
  useEffect(() => { setData(null); setRows(null); load() }, [booking.id, booking.version]) // eslint-disable-line react-hooks/exhaustive-deps

  const start = () => setRows(data.roles.flatMap((r) => r.people.map((p) => ({
    role: r.role, employee_id: p.employee_id, share: String(p.share_pct).replace('.', ','),
  }))))
  const set = (i, field, value) => setRows(rows.map((r, j) => (j === i ? { ...r, [field]: value } : r)))
  const save = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = rows.filter((r) => r.employee_id).map((r) => ({
        role: r.role, employee_id: r.employee_id,
        ...(r.share.trim() ? { share: Number(r.share.replace(',', '.')) } : {}),
      }))
      const out = await api(`/bookings/${booking.id}/staff`, { method: 'PUT', body: { staff: body } })
      setData(out)
      setRows(null)
      onChanged?.()
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }
  const people = (role) => staff.filter((e) => (role === 'collaborator' ? e.department === 'collaborator' : e.department !== 'collaborator'))

  if (!data) return error ? <ErrorBanner error={error} /> : null
  return (
    <div className="space-y-2 rounded-lg border border-slate-200 p-3" data-testid="booking-staff">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-slate-800">Nhân viên tham gia (tính hoa hồng)</span>
        {canEdit && !rows && <Button className="!py-0.5 text-xs" onClick={start}>Sửa</Button>}
      </div>
      {!rows && (
        <dl className="space-y-1 text-sm">
          {data.roles.filter((r) => r.people.length).map((r) => (
            <div key={r.role} className="flex gap-2">
              <dt className="w-28 shrink-0 text-slate-500">{r.label}</dt>
              <dd className="text-slate-800">
                {r.people.map((p) => `${p.full_name}${p.code ? ` (${p.code})` : ''}${r.people.length > 1 ? ` ${String(p.share_pct).replace('.', ',')}%` : ''}`).join(', ')}
              </dd>
            </div>
          ))}
          {data.roles.every((r) => !r.people.length) && <p className="text-slate-500">Chưa ghi nhận ai.</p>}
        </dl>
      )}
      {rows && (
        <div className="space-y-2">
          {rows.map((r, i) => (
            <div key={i} className="flex gap-1.5">
              <select className={`${inputClass} w-36`} value={r.role} aria-label="Vai trò"
                      onChange={(e) => set(i, 'role', e.target.value)}>
                {Object.entries(COMMISSION_ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <select className={inputClass} value={r.employee_id} aria-label="Nhân viên"
                      onChange={(e) => set(i, 'employee_id', e.target.value)}>
                <option value="">Chọn…</option>
                {people(r.role).map((e) => (
                  <option key={e.id} value={e.id}>{e.code ? `${e.code} · ` : ''}{e.full_name} · {DEPARTMENTS[e.department] || e.department}</option>
                ))}
              </select>
              <input className={`${inputClass} w-20`} inputMode="decimal" value={r.share} placeholder="%"
                     aria-label="Tỷ lệ hoặc số phần" onChange={(e) => set(i, 'share', e.target.value)} />
              <button type="button" className="px-1 text-slate-400 hover:text-rose-600" aria-label="Bỏ dòng"
                      onClick={() => setRows(rows.filter((_, j) => j !== i))}>×</button>
            </div>
          ))}
          <button type="button" className="text-sm text-indigo-600 hover:underline"
                  onClick={() => setRows([...rows, { role: 'seller', employee_id: '', share: '' }])}>+ Thêm người</button>
          <p className="text-xs text-slate-500">
            Nhiều người cùng vai trò: nhập tỷ lệ (60 và 40) hoặc số phần (2 và 1), hệ thống quy về 100%. Một người làm hai
            vai trò thì thêm hai dòng. Mã CTV của khách được tính tự động nếu không ghi ở đây.
          </p>
          <div className="flex gap-2">
            <Button variant="success" disabled={busy} onClick={save}>Lưu</Button>
            <Button variant="ghost" onClick={() => { setRows(null); setError(null) }}>Thôi</Button>
          </div>
        </div>
      )}
      <ErrorBanner error={error} onClose={() => setError(null)} />
    </div>
  )
}
