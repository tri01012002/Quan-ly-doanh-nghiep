import { useState } from 'react'

import { api } from '../../lib/api.js'
import { Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'
import { Card, StatusBadge, Td, Th, useAction } from './common.jsx'

const FIELDS = [
  ['name', 'Tên công ty', 'VD: Công ty TNHH Danama', 200], ['brand', 'Thương hiệu', 'VD: Danama', 200],
  ['tax_code', 'Mã số thuế', '10 hoặc 13 số', 20], ['address', 'Địa chỉ trụ sở', '', 500], ['phone', 'Điện thoại', '', 32],
  ['email', 'Email', '', 254], ['website', 'Website', 'https://…', 300],
]

/** The companies and brands behind the branches; reports can be read per company (contract 2.2). */
export default function CompaniesCard({ companies, isOwner, onChanged }) {
  const [editing, setEditing] = useState(null)
  const { busy, error, setError, run } = useAction()
  const setActive = (c, active) => run(async () => { await api(`/companies/${c.id}`, { method: 'PATCH', body: { is_active: active } }); await onChanged() })
  return (
    <>
      <div className="mb-2 mt-8 flex items-end justify-between gap-3">
        <div>
          <h2 className="font-semibold text-slate-900">Công ty và thương hiệu</h2>
          <p className="text-sm text-slate-500">Gắn mỗi chi nhánh với một công ty để xem báo cáo riêng từng công ty, thương hiệu.</p>
        </div>
        {isOwner && <Button className="shrink-0 whitespace-nowrap" onClick={() => setEditing('new')}>Thêm công ty</Button>}
      </div>
      <ErrorBanner error={error} onClose={() => setError(null)} />
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50"><tr><Th>Công ty</Th><Th>Liên hệ</Th><Th>Chi nhánh</Th><Th>Trạng thái</Th><Th /></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {!companies?.length && <tr><Td colSpan={5} className="text-center text-slate-500">Chưa khai báo công ty nào.</Td></tr>}
            {companies?.map((c) => (
              <tr key={c.id}>
                <Td><div className="font-medium">{c.brand || c.name}</div><div className="text-xs text-slate-500">{c.brand && c.name}{c.tax_code && ` · MST ${c.tax_code}`}</div></Td>
                <Td className="text-slate-600">{[c.phone, c.email].filter(Boolean).join(' · ') || '–'}<div className="text-xs">{c.address}</div></Td>
                <Td>{c.branches.map((b) => b.name).join(', ') || <span className="text-slate-500">Chưa có</span>}</Td>
                <Td><StatusBadge active={c.is_active} /></Td>
                <Td className="whitespace-nowrap text-right">{isOwner && <>
                  <Button onClick={() => setEditing(c)}>Sửa</Button>
                  <Button variant="ghost" className="ml-1" disabled={busy} onClick={() => setActive(c, !c.is_active)}>{c.is_active ? 'Tắt' : 'Bật lại'}</Button></>}</Td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {editing && <CompanyDialog company={editing === 'new' ? null : editing} onClose={() => setEditing(null)} onSaved={async () => { setEditing(null); await onChanged() }} />}
    </>
  )
}

function CompanyDialog({ company, onClose, onSaved }) {
  const [form, setForm] = useState(() => Object.fromEntries(FIELDS.map(([k]) => [k, company?.[k] || ''])))
  const { busy, error, run } = useAction()
  const save = () => run(async () => {
    const body = Object.fromEntries(FIELDS.map(([k]) => [k, form[k].trim() || null]))
    await api(company ? `/companies/${company.id}` : '/companies', { method: company ? 'PATCH' : 'POST', body })
    await onSaved()
  })
  return (
    <Modal title={company ? `Sửa ${company.name}` : 'Thêm công ty'} onClose={onClose}
           footer={<><Button variant="ghost" onClick={onClose}>Thôi</Button><Button variant="primary" disabled={busy || !form.name.trim()} onClick={save}>Lưu</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        {FIELDS.map(([key, label, placeholder, max]) => (
          <div key={key} className={['name', 'address'].includes(key) ? 'sm:col-span-2' : ''}>
            <Field label={label}><input className={inputClass} value={form[key]} maxLength={max} placeholder={placeholder} onChange={(e) => setForm({ ...form, [key]: e.target.value })} /></Field>
          </div>
        ))}
      </div>
      <ErrorBanner error={error} />
    </Modal>
  )
}
