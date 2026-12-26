import { can } from '../../lib/labels.js'
import { useState } from 'react'

import { api } from '../../lib/api.js'
import { fmtDateTime, relative } from '../../lib/time.js'
import { Badge, Button, ErrorBanner, Field, Modal, inputClass } from '../../components/ui.jsx'
import { Card, SectionHeader, StatusBadge, Toggle, useAction, useLoad } from './common.jsx'

/** Where the device must send its punches: this server, at the fixed /iclock path the firmware uses. */
function serverAddress() {
  const { protocol, hostname, port } = window.location
  return { host: hostname, port: port || (protocol === 'https:' ? '443' : '80'), https: protocol === 'https:' }
}

const ago = relative

export function deviceHealth(d) {
  if (!d.is_active) return ['Đã tắt', 'bg-slate-100 text-slate-500']
  if (!d.last_seen_at) return ['Chưa liên lạc lần nào', 'bg-amber-100 text-amber-800']
  if (Date.now() - Date.parse(d.last_seen_at) > 60 * 60 * 1000) return [`Mất liên lạc từ ${ago(d.last_seen_at)}`, 'bg-rose-100 text-rose-700']
  return [`Liên lạc ${ago(d.last_seen_at)}`, 'bg-emerald-100 text-emerald-800']
}

export default function TimeClockSection({ me, branch }) {
  const canEdit = can(me, 'attendance.configure')
  const [devices, error, reload] = useLoad(() => api('/attendance-devices'), [])
  const [editing, setEditing] = useState(null) // device, or {} for a new one
  const mine = (devices || []).filter((d) => d.branch_id === branch.id)

  return (
    <>
      <SectionHeader
        title={`Máy chấm công · ${branch.name}`}
        description="Máy vân tay / khuôn mặt ZKTeco (và máy cùng chuẩn) tự gửi từng lần chấm về hệ thống. Lần chấm đầu là vào, lần sau là ra; giờ được so với ca đã xếp để tính đi trễ, về sớm. Máy không nối mạng được thì quản lý chép file từ máy bằng USB rồi tải lên ở trang Chấm công."
      >
        {canEdit && <Button variant="primary" onClick={() => setEditing({})}>+ Thêm máy</Button>}
      </SectionHeader>
      <ErrorBanner error={error} />
      <AppNetwork branch={branch} canEdit={canEdit} />
      <SetupHelp />
      <div className="space-y-4">
        {devices && mine.length === 0 && <Card className="p-4 text-sm text-slate-500">Chi nhánh {branch.name} chưa có máy chấm công.</Card>}
        {mine.map((d) => <DeviceCard key={d.id} device={d} branch={branch} canEdit={canEdit} onEdit={() => setEditing(d)} />)}
      </div>
      {editing && (
        <DeviceDialog device={editing} branch={branch} onClose={() => setEditing(null)}
                      onSaved={() => { setEditing(null); reload() }} />
      )}
    </>
  )
}

/** The Internet addresses staff may check in from with the Danama Staff app. */
function AppNetwork({ branch, canEdit }) {
  const [data, loadError, reload] = useLoad(() => api('/attendance/networks', { params: { branch_id: branch.id } }), [branch.id])
  const [text, setText] = useState(null)
  const action = useAction()
  const value = text ?? data?.addresses ?? ''
  const save = () => action.run(async () => {
    await api('/attendance/networks', { method: 'PUT', body: { branch_id: branch.id, addresses: value } })
    setText(null)
    reload()
  })
  return (
    <Card className="mb-4 space-y-3 p-4 text-sm">
      <div>
        <div className="font-medium text-slate-900">Mạng công ty cho ứng dụng Danama Staff</div>
        <p className="mt-0.5 text-slate-500">Nhân viên chỉ chấm công được khi truy cập từ các địa chỉ IP này. Để trống thì ứng dụng khóa chấm công.</p>
      </div>
      <ErrorBanner error={loadError || action.error} onClose={action.error ? () => action.setError(null) : undefined} />
      <Field label="Địa chỉ IP Internet" hint={data?.your_ip ? `Máy bạn đang dùng: ${data.your_ip}. Chỉ thêm khi máy này đang nối Wi-Fi của chi nhánh.` : 'Cách nhau bằng dấu phẩy.'}>
        <input className={`${inputClass} font-mono`} value={value} onChange={(e) => setText(e.target.value)} disabled={!canEdit} placeholder="VD: 113.161.10.20" />
      </Field>
      {canEdit && (
        <div className="flex gap-2">
          <Button variant="primary" disabled={text === null || action.busy} onClick={save}>Lưu</Button>
          {data?.your_ip && !value.includes(data.your_ip) && <Button onClick={() => setText([value, data.your_ip].filter(Boolean).join(', '))}>Thêm mạng đang dùng</Button>}
        </div>
      )}
    </Card>
  )
}

function SetupHelp() {
  const [open, setOpen] = useState(false)
  const server = serverAddress()
  return (
    <Card className="mb-4 p-4 text-sm">
      <button type="button" className="font-medium text-indigo-700 hover:underline" onClick={() => setOpen(!open)}>
        {open ? '▾' : '▸'} Cài đặt trên máy chấm công
      </button>
      {open && (
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-slate-700">
          <li>Trên máy: <b>Menu → Liên lạc (COMM.) → Cài đặt máy chủ đám mây (Cloud Server / ADMS)</b>.</li>
          <li>Địa chỉ máy chủ: <code className="rounded bg-slate-100 px-1">{server.host}</code>, cổng <code className="rounded bg-slate-100 px-1">{server.port}</code>{server.https ? ', bật HTTPS nếu máy có' : ''}. Tắt proxy. Đường dẫn <code className="rounded bg-slate-100 px-1">/iclock/</code> máy tự thêm.</li>
          <li>Xem <b>số serial</b> ở Menu → Thông tin hệ thống → Thông tin thiết bị (hoặc tem dán sau máy), rồi bấm "Thêm máy" ở đây.</li>
          <li>Gán mã nhân viên: mã là số thứ tự (ID / PIN) của người đó trên máy. Mã chưa gán hiện bên dưới sau lần chấm đầu tiên; gán xong, các lần chấm trước đó được tính luôn.</li>
          <li>Đặt đúng giờ trên máy: giờ máy sai thì giờ vào/ra sai theo.</li>
          <li>Máy chỉ gửi kèm số serial, không có mật khẩu: nếu spa có IP tĩnh, nhập vào "Chỉ nhận từ IP" để chặn máy lạ giả danh.</li>
        </ol>
      )}
    </Card>
  )
}

function DeviceCard({ device, branch, canEdit, onEdit }) {
  const [users, error, reload] = useLoad(() => api(`/attendance-devices/${device.id}/users`), [device.id])
  const [employees] = useLoad(() => api('/employees', { params: { branch_id: branch.id } }), [branch.id])
  const action = useAction()
  const [pin, setPin] = useState('')
  const [employee, setEmployee] = useState('')
  const link = (p, employeeId) => action.run(async () => {
    await api(`/attendance-devices/${device.id}/users`, { method: 'PUT', body: { pin: p, employee_id: employeeId } })
    setPin('')
    setEmployee('')
    reload()
  })
  const unlink = (u) => action.run(async () => {
    if (!window.confirm(`Bỏ mã ${u.pin} của ${u.employee_name}? Các lần chấm đã tính vẫn giữ.`)) return
    await api(`/attendance-device-users/${u.id}`, { method: 'DELETE' })
    reload()
  })
  const options = (employees || []).filter((e) => e.is_active)
  const [health, healthStyle] = deviceHealth(device)

  return (
    <Card className="space-y-4 p-4 text-sm">
      <div className="flex items-start gap-3">
        <div>
          <div className="font-medium text-slate-900">{device.display_name}</div>
          <div className="text-xs text-slate-500">
            Số serial <span className="font-mono">{device.serial_number}</span>
            {device.last_seen_ip && <> · IP {device.last_seen_ip}</>}
            {device.allowed_ips ? <> · chỉ nhận từ {device.allowed_ips}</> : <> · nhận từ mọi IP</>}
          </div>
          {device.rejected_count > 0 && (
            <div className="mt-1 text-xs text-rose-600">
              Đã chặn {device.rejected_count} lần gửi từ IP ngoài danh sách (gần nhất {device.last_rejected_ip}). Nếu IP của spa vừa đổi, sửa lại danh sách.
            </div>
          )}
        </div>
        <Badge className={healthStyle}>{health}</Badge>
        <StatusBadge active={device.is_active} />
        {canEdit && <Button className="ml-auto" onClick={onEdit}>Sửa</Button>}
      </div>

      <div>
        <div className="mb-1 font-medium text-slate-900">Mã nhân viên trên máy</div>
        <ErrorBanner error={error || action.error} onClose={() => action.setError(null)} />
        <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {users && users.users.length === 0 && users.unmapped.length === 0 && (
            <div className="px-3 py-2 text-slate-500">Chưa gán mã nào.</div>
          )}
          {users?.users.map((u) => (
            <div key={u.id} className="flex items-center gap-3 px-3 py-2">
              <span className="w-16 font-mono text-xs">{u.pin}</span><span>→ {u.employee_name}</span>
              {canEdit && <button type="button" className="ml-auto text-xs text-rose-600 hover:underline" onClick={() => unlink(u)}>Bỏ</button>}
            </div>
          ))}
          {users?.unmapped.map((u) => (
            <div key={u.pin} className="flex items-center gap-3 bg-amber-50 px-3 py-2">
              <span className="w-16 font-mono text-xs">{u.pin}</span>
              <span className="text-xs text-amber-800">{u.punches} lần chấm chưa gán, gần nhất {fmtDateTime(u.last_punch_at, branch.timezone)}</span>
              {canEdit && (
                <select className="ml-auto rounded-lg border border-slate-300 px-2 py-1" defaultValue="" aria-label={`Gán mã ${u.pin}`}
                        onChange={(e) => e.target.value && link(u.pin, e.target.value)}>
                  <option value="">Gán cho…</option>
                  {options.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
                </select>
              )}
            </div>
          ))}
          {canEdit && (
            <div className="flex items-center gap-2 px-3 py-2">
              <input className="w-28 rounded-lg border border-slate-300 px-2 py-1 font-mono text-xs" placeholder="Mã trên máy" value={pin}
                     onChange={(e) => setPin(e.target.value)} aria-label="Mã trên máy" />
              <select className="rounded-lg border border-slate-300 px-2 py-1" value={employee} onChange={(e) => setEmployee(e.target.value)} aria-label="Nhân viên">
                <option value="">Nhân viên…</option>
                {options.map((e) => <option key={e.id} value={e.id}>{e.full_name}</option>)}
              </select>
              <Button disabled={!pin.trim() || !employee || action.busy} onClick={() => link(pin.trim(), employee)}>Thêm</Button>
            </div>
          )}
        </div>
      </div>
    </Card>
  )
}

function DeviceDialog({ device, branch, onClose, onSaved }) {
  const isNew = !device.id
  const [form, setForm] = useState({
    serial_number: '', display_name: device.display_name || '', allowed_ips: device.allowed_ips || '',
    is_active: device.is_active ?? true,
  })
  const action = useAction()
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const save = () => action.run(async () => {
    const body = { display_name: form.display_name.trim(), allowed_ips: form.allowed_ips.trim() || null }
    if (isNew) await api('/attendance-devices', { method: 'POST', body: { ...body, branch_id: branch.id, serial_number: form.serial_number.trim() } })
    else await api(`/attendance-devices/${device.id}`, { method: 'PATCH', body: { ...body, is_active: form.is_active } })
    onSaved()
  })
  return (
    <Modal title={isNew ? 'Thêm máy chấm công' : `Sửa ${device.display_name}`} onClose={onClose}
           footer={<><Button onClick={onClose}>Hủy</Button><Button variant="primary" disabled={!form.display_name.trim() || (isNew && form.serial_number.trim().length < 4) || action.busy} onClick={save}>Lưu</Button></>}>
      <ErrorBanner error={action.error} onClose={() => action.setError(null)} />
      {isNew && (
        <Field label="Số serial" hint="Menu → Thông tin hệ thống → Thông tin thiết bị, hoặc tem dán sau máy.">
          <input className={`${inputClass} font-mono`} value={form.serial_number} onChange={set('serial_number')} placeholder="VD: CQZ7230160047" autoComplete="off" />
        </Field>
      )}
      <Field label="Tên"><input className={inputClass} value={form.display_name} onChange={set('display_name')} placeholder="Máy cửa chính" /></Field>
      <Field label="Chỉ nhận từ IP" hint="IP internet của spa (hoặc dải IP), cách nhau bằng dấu phẩy. Để trống: nhận từ mọi nơi.">
        <input className={`${inputClass} font-mono`} value={form.allowed_ips} onChange={set('allowed_ips')} placeholder="VD: 113.161.10.20" />
      </Field>
      {!isNew && <Toggle checked={form.is_active} onChange={(v) => setForm({ ...form, is_active: v })} label="Đang dùng" />}
    </Modal>
  )
}
