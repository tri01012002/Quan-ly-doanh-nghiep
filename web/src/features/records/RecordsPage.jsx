import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { branchModels, can } from '../../lib/labels.js'
import { relative } from '../../lib/time.js'
import { BackToList, Badge, Button, Empty, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { CustomerPicker } from '../calendar/NewBookingDialog.jsx'
import { useAction } from '../settings/common.jsx'
import RecordDetail from './RecordDetail.jsx'
import { MODEL_BADGE, RECORD_STATUS, dmy } from './common.js'

export const canSeeRecords = (me) => can(me, 'records.view')

const navigate = (hash) => { window.location.hash = hash }
const selectClass = 'rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm'

/** Hồ sơ dịch vụ: one record per course of care, its fields by business model, history, files, follow-ups. */
export default function RecordsPage({ me, branch, selectedId, view }) {
  const [filters, setFilters] = useState({ q: '', status: 'active', model: '' })
  const [rows, setRows] = useState(null)
  const [due, setDue] = useState(null)
  const [schema, setSchema] = useState(null)
  const [employees, setEmployees] = useState([])
  const [error, setError] = useState(null)
  const [creating, setCreating] = useState(false)
  const [tick, setTick] = useState(0)
  const showDue = view === 'follow-ups'
  const set = (key, value) => setFilters((f) => ({ ...f, [key]: value }))

  useEffect(() => {
    api('/records/schema').then(setSchema).catch((err) => setError(errorText(err)))
    api('/employees').then((list) => setEmployees(list.filter((e) => e.is_active !== false))).catch(() => setEmployees([]))
  }, [])
  useEffect(() => {
    let alive = true
    const timer = setTimeout(() => {
      Promise.all([
        api('/records', { params: { branch_id: branch.id, ...filters } }),
        api('/records/follow-ups', { params: { branch_id: branch.id, days: 7 } }),
      ]).then(([list, followUps]) => { if (alive) { setRows(list); setDue(followUps); setError(null) } })
        .catch((err) => alive && setError(errorText(err)))
    }, filters.q ? 250 : 0)
    return () => { alive = false; clearTimeout(timer) }
  }, [branch.id, filters, tick])

  const late = (due || []).filter((d) => d.days_left < 0).length
  return (
    <div className="flex h-full min-h-0">
      <aside className={`${selectedId ? 'hidden lg:flex' : 'flex'} w-full shrink-0 flex-col border-r border-slate-200 bg-white lg:w-[26rem]`}>
        <div className="space-y-2 border-b border-slate-100 p-3">
          <div className="flex gap-2">
            <input className={inputClass} placeholder="Tìm mã hồ sơ, tên khách, số điện thoại" value={filters.q}
                   onChange={(e) => set('q', e.target.value)} />
            {can(me, 'records.edit') && <Button variant="primary" className="shrink-0 whitespace-nowrap" onClick={() => setCreating(true)}>Mở hồ sơ</Button>}
          </div>
          <div className="flex flex-wrap gap-2">
            <select className={selectClass} value={filters.status} onChange={(e) => set('status', e.target.value)} aria-label="Trạng thái">
              <option value="active">Đang theo dõi</option>
              <option value="">Mọi trạng thái</option>
              {Object.entries(RECORD_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
            <select className={selectClass} value={filters.model} onChange={(e) => set('model', e.target.value)} aria-label="Mô hình">
              <option value="">Mọi mô hình</option>
              {schema && Object.entries(schema).filter(([k]) => branchModels(branch).includes(k)).map(([k, m]) => <option key={k} value={k}>{m.label}</option>)}
            </select>
            <a href={showDue ? '#/records' : '#/records?view=follow-ups'}
               className={`rounded-lg border px-2 py-1.5 text-sm ${showDue ? 'border-indigo-600 bg-indigo-600 text-white' : late ? 'border-rose-300 text-rose-700' : 'border-slate-300 text-slate-700'}`}>
              Tái khám 7 ngày tới {due ? due.length : ''}{late ? ` · ${late} trễ` : ''}
            </a>
          </div>
        </div>
        <ErrorBanner error={error} />
        <div className="min-h-0 flex-1 overflow-y-auto">
          {showDue ? <DueList rows={due} selectedId={selectedId} /> : <RecordList rows={rows} selectedId={selectedId} />}
        </div>
      </aside>
      <section className={`${selectedId ? '' : 'hidden lg:block'} min-h-0 min-w-0 flex-1 overflow-y-auto bg-slate-50`}>
        {selectedId && <BackToList href={showDue ? '#/records?view=follow-ups' : '#/records'} />}
        {selectedId && schema ? (
          <RecordDetail key={selectedId} me={me} recordId={selectedId} schema={schema} employees={employees} tz={branch.timezone}
                        onChanged={() => setTick((t) => t + 1)} />
        ) : <Empty>Chọn một hồ sơ, hoặc mở hồ sơ mới cho khách.</Empty>}
      </section>
      {creating && schema && (
        <NewRecordDialog branch={branch} schema={schema} employees={employees} onClose={() => setCreating(false)}
                         onSaved={(r) => { setCreating(false); setTick((t) => t + 1); navigate(`#/records/${r.id}`) }} />
      )}
    </div>
  )
}

function RecordList({ rows, selectedId }) {
  if (!rows) return null
  if (!rows.length) return <p className="p-4 text-sm text-slate-500">Không có hồ sơ nào.</p>
  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((r) => (
        <li key={r.id}>
          <a href={`#/records/${r.id}`} className={`block px-3 py-2.5 hover:bg-slate-50 ${selectedId === r.id ? 'bg-indigo-50' : ''}`}>
            <div className="flex items-center gap-2">
              <span className="mr-auto font-medium text-slate-900">{r.customer.full_name}</span>
              <Badge className={RECORD_STATUS[r.status].badge}>{RECORD_STATUS[r.status].label}</Badge>
            </div>
            <div className="text-sm text-slate-700">{r.title}</div>
            <div className="flex flex-wrap gap-x-2 text-xs text-slate-500">
              <span>{r.code}</span>
              <Badge className={MODEL_BADGE[r.model]}>{r.model_label}</Badge>
              {r.owner_name && <span>Phụ trách {r.owner_name}</span>}
              {r.next_follow_up_on && <span className="text-indigo-700">Tái khám {dmy(r.next_follow_up_on)}</span>}
              <span className="ml-auto">{relative(r.updated_at)}</span>
            </div>
          </a>
        </li>
      ))}
    </ul>
  )
}

function DueList({ rows, selectedId }) {
  if (!rows) return null
  if (!rows.length) return <p className="p-4 text-sm text-slate-500">Không có lịch tái khám nào trong 7 ngày tới.</p>
  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((d) => (
        <li key={d.id}>
          <a href={`#/records/${d.record.id}?view=follow-ups`}
             className={`block px-3 py-2.5 hover:bg-slate-50 ${selectedId === d.record.id ? 'bg-indigo-50' : ''}`}>
            <div className="flex items-center gap-2">
              <span className="mr-auto font-medium text-slate-900">{d.record.customer.full_name}</span>
              <span className={`text-sm font-medium ${d.days_left < 0 ? 'text-rose-700' : d.days_left === 0 ? 'text-amber-700' : 'text-slate-700'}`}>
                {dmy(d.due_on)} · {d.days_left < 0 ? `trễ ${-d.days_left} ngày` : d.days_left === 0 ? 'hôm nay' : `còn ${d.days_left} ngày`}
              </span>
            </div>
            <div className="text-sm text-slate-700">{d.record.title}{d.note && <span className="text-slate-500"> · {d.note}</span>}</div>
            <div className="text-xs text-slate-500">
              {d.record.customer.phone} · {d.status === 'paused' ? 'Tạm dừng nhắc' : d.status === 'reminded' ? 'Đã nhắc qua Zalo' : d.remind ? 'Sẽ nhắc trước 1 ngày' : 'Không nhắc'}
            </div>
          </a>
        </li>
      ))}
    </ul>
  )
}

function NewRecordDialog({ branch, schema, employees, onClose, onSaved }) {
  const [customer, setCustomer] = useState(null)
  const models = Object.keys(schema).filter((k) => branchModels(branch).includes(k))
  const [form, setForm] = useState({ model: models[0] || 'dental', title: '', owner_employee_id: '' })
  const { busy, error, run } = useAction()
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const save = () => run(async () => {
    onSaved(await api('/records', { method: 'POST', body: {
      customer_id: customer.id, branch_id: branch.id, model: form.model, title: form.title.trim(),
      owner_employee_id: form.owner_employee_id || null,
    } }))
  })
  const staff = employees.filter((e) => e.branch_id === branch.id && ['doctor', 'technician'].includes(e.department))
  return (
    <Modal title="Mở hồ sơ dịch vụ" onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button>
             <Button variant="primary" disabled={busy || !customer || !form.title.trim()} onClick={save}>Mở hồ sơ</Button></>}>
      <Field label="Khách"><CustomerPicker value={customer} onChange={setCustomer} desk={false} /></Field>
      <Field label="Mô hình" hint={`Chi nhánh ${branch.name} chạy: ${models.map((k) => schema[k].label).join(', ')}. Mỗi mô hình có trường hồ sơ riêng.`}>
        <select className={inputClass} value={form.model} onChange={set('model')}>
          {models.map((k) => <option key={k} value={k}>{schema[k].label}</option>)}
        </select>
      </Field>
      <Field label="Tên hồ sơ">
        <input className={inputClass} value={form.title} onChange={set('title')} maxLength={200} placeholder="VD: Trị mụn 10 buổi, Điều trị tủy răng 36" />
      </Field>
      <Field label="Người phụ trách chuyên môn">
        <select className={inputClass} value={form.owner_employee_id} onChange={set('owner_employee_id')}>
          <option value="">Chưa chọn</option>
          {staff.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
        </select>
      </Field>
      <ErrorBanner error={error} />
    </Modal>
  )
}
