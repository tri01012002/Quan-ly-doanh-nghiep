import { useEffect, useRef, useState } from 'react'

import { api, errorText, fileSize, openFile } from '../../lib/api.js'
import { ROLES } from '../../lib/labels.js'
import { Badge, Button, ErrorBanner, Field, inputClass, Modal } from '../../components/ui.jsx'

const pad = (n) => String(n).padStart(2, '0')
const day = (value) => { const d = new Date(value); return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}/${d.getFullYear()}` }

function icon(type = '') {
  if (type.startsWith('image/')) return '🖼️'
  if (type === 'application/pdf') return '📕'
  if (type.includes('spreadsheet') || type.includes('excel') || type === 'text/csv') return '📗'
  if (type.includes('word') || type.includes('document')) return '📘'
  if (type.includes('presentation') || type.includes('powerpoint')) return '📙'
  if (type.startsWith('video/')) return '🎞️'
  if (type.startsWith('audio/')) return '🎵'
  if (type.includes('zip') || type.includes('compressed')) return '🗜️'
  return '📄'
}

const SPACES = [
  { key: 'shared', label: 'Tài liệu chung', hint: 'Thư mục chia sẻ theo bộ phận' },
  { key: 'mine', label: 'Tài liệu của tôi', hint: 'Chỉ mình bạn thấy' },
  { key: 'trash', label: 'Thùng rác', hint: 'Khôi phục trong 30 ngày' },
]

/** Documents: shared folders with an access list per top folder, a personal space, search and a trash. */
export default function DrivePage({ me, space = 'shared', folderId }) {
  const [data, setData] = useState(null)
  const [usage, setUsage] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [q, setQ] = useState('')
  const [results, setResults] = useState(null)
  const [dialog, setDialog] = useState(null)
  const [dragging, setDragging] = useState(false)
  const fileInput = useRef(null)

  const load = () => {
    setError(null)
    if (space === 'trash') return api('/drive/trash').then(setData).catch((err) => setError(errorText(err)))
    return api('/drive', { params: { space, folder_id: folderId } }).then(setData).catch((err) => setError(errorText(err)))
  }
  const loadUsage = () => api('/drive/usage').then(setUsage).catch(() => {})
  useEffect(() => { setData(null); load(); loadUsage() }, [space, folderId]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (q.trim().length < 2) { setResults(null); return undefined }
    const t = setTimeout(() => api('/drive/search', { params: { q } }).then(setResults).catch(() => {}), 300)
    return () => clearTimeout(t)
  }, [q])

  const go = (s, id) => { setQ(''); window.location.hash = `#/drive/${s}${id ? `/${id}` : ''}` }
  const isTrash = space === 'trash'
  const canUpload = !isTrash && data?.level === 'edit' && (space === 'mine' || folderId)
  const canFolder = !isTrash && (space === 'mine' ? true : folderId ? data?.level === 'edit' : data?.can_create_top)

  const upload = async (files) => {
    if (!canUpload) { setError(space === 'shared' && !folderId ? 'Mở một thư mục rồi mới tải tệp lên' : 'Bạn chỉ có quyền xem thư mục này'); return }
    setBusy(true); setError(null)
    try {
      for (const file of files) {
        await api('/drive/files', { method: 'POST', body: file, params: { space, folder_id: folderId, name: file.name } })
      }
      await load(); loadUsage()
    } catch (err) { setError(errorText(err)); load() } finally { setBusy(false) }
  }
  const act = async (fn, after = load) => {
    setError(null)
    try { await fn(); await after(); loadUsage() } catch (err) { setError(errorText(err)) }
  }
  const open = (f) => openFile(f, { preview: f.previewable }).catch((err) => setError(errorText(err)))

  return (
    <div className="flex h-full">
      <aside className="w-60 shrink-0 space-y-1 border-r border-slate-200 bg-white p-3">
        {SPACES.map((s) => (
          <button key={s.key} type="button" onClick={() => go(s.key)}
                  className={`block w-full rounded-lg px-3 py-2 text-left ${space === s.key ? 'bg-indigo-50 text-indigo-800' : 'text-slate-700 hover:bg-slate-50'}`}>
            <span className="block text-sm font-medium">{s.label}</span>
            <span className="block text-[11px] text-slate-500">{s.hint}</span>
          </button>
        ))}
        {usage && (
          <div className="px-3 pt-4 text-[11px] text-slate-500">
            <div className="mb-1 h-1.5 overflow-hidden rounded-full bg-slate-100">
              <div className="h-full rounded-full bg-indigo-500" style={{ width: `${Math.min(100, (usage.used_bytes / usage.quota_bytes) * 100)}%` }} />
            </div>
            Đã dùng {fileSize(usage.used_bytes)} / {fileSize(usage.quota_bytes)} của cả spa. Mỗi tệp tối đa {fileSize(usage.max_file_bytes)}.
          </div>
        )}
      </aside>

      <section className="relative min-w-0 flex-1 overflow-y-auto p-5"
               onDragOver={(e) => { if (canUpload) { e.preventDefault(); setDragging(true) } }}
               onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false) }}
               onDrop={(e) => { e.preventDefault(); setDragging(false); if (e.dataTransfer.files.length) upload([...e.dataTransfer.files]) }}>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <nav className="flex min-w-0 flex-1 flex-wrap items-center gap-1 text-sm">
            <button type="button" className="font-semibold text-slate-900 hover:underline" onClick={() => go(space)}>
              {SPACES.find((s) => s.key === space)?.label}
            </button>
            {(data?.path || []).map((c) => (
              <span key={c.id} className="flex items-center gap-1">
                <span className="text-slate-400">/</span>
                <button type="button" className="text-slate-700 hover:underline" onClick={() => go(space, c.id)}>{c.name}</button>
              </span>
            ))}
            {data?.level === 'view' && <Badge className="ml-2 bg-amber-50 text-amber-800">Chỉ xem</Badge>}
          </nav>
          {!isTrash && <input className={`${inputClass} w-56`} placeholder="Tìm tệp theo tên" value={q} onChange={(e) => setQ(e.target.value)} />}
          {data?.can_manage_access && <Button onClick={() => setDialog({ kind: 'access', folder: data.folder })}>Ai được xem</Button>}
          {canFolder && <Button onClick={() => setDialog({ kind: 'folder' })}>+ Thư mục</Button>}
          {canUpload && (
            <>
              <input ref={fileInput} type="file" multiple className="hidden"
                     onChange={(e) => { const files = [...e.target.files]; e.target.value = ''; if (files.length) upload(files) }} />
              <Button variant="primary" disabled={busy} onClick={() => fileInput.current.click()}>{busy ? 'Đang tải lên…' : 'Tải tệp lên'}</Button>
            </>
          )}
        </div>
        {error && <div className="mb-3"><ErrorBanner error={error} onClose={() => setError(null)} /></div>}

        {results ? (
          <FileTable files={results} showPath empty="Không tìm thấy tệp nào." onOpen={open} />
        ) : isTrash ? (
          <FileTable files={data || []} trash empty="Thùng rác trống."
                     onRestore={(f) => act(() => api(`/drive/files/${f.id}/restore`, { method: 'POST' }))} />
        ) : data && (
          <>
            {space === 'shared' && !folderId && data.folders.length === 0 && (
              <p className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-sm text-slate-500">
                {data.can_create_top ? 'Chưa có thư mục chung. Tạo thư mục cho từng bộ phận, ví dụ “Quy trình & biểu mẫu”, “Kế toán”, rồi chọn ai được xem.'
                  : 'Chưa có thư mục nào được chia sẻ cho bạn.'}
              </p>
            )}
            {data.folders.length > 0 && (
              <div className="mb-5 grid grid-cols-[repeat(auto-fill,minmax(13rem,1fr))] gap-2">
                {data.folders.map((f) => (
                  <div key={f.id} className="group flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2.5 hover:border-indigo-300">
                    <button type="button" className="flex min-w-0 flex-1 items-center gap-2 text-left" onClick={() => go(space, f.id)}>
                      <span aria-hidden="true">📁</span>
                      <span className="truncate text-sm font-medium text-slate-800">{f.name}</span>
                    </button>
                    {space === 'shared' && !folderId && f.level === 'view' && <Badge className="bg-slate-100 text-slate-600">Xem</Badge>}
                    {f.level === 'edit' && (
                      <FolderMenu onRename={() => setDialog({ kind: 'rename-folder', item: f })}
                                  onDelete={() => window.confirm(`Xóa thư mục “${f.name}”? Thư mục phải trống.`) &&
                                    act(() => api(`/drive/folders/${f.id}`, { method: 'DELETE' }))} />
                    )}
                  </div>
                ))}
              </div>
            )}
            {(space === 'mine' || folderId) && (
              <FileTable files={data.files} onOpen={open}
                         empty={canUpload ? 'Chưa có tệp. Bấm “Tải tệp lên” hoặc kéo thả tệp vào đây.' : 'Thư mục trống.'}
                         onRename={(f) => setDialog({ kind: 'rename-file', item: f })}
                         onDelete={(f) => window.confirm(`Chuyển “${f.name}” vào thùng rác? Khôi phục được trong 30 ngày.`) &&
                           act(() => api(`/drive/files/${f.id}`, { method: 'DELETE' }))} />
            )}
          </>
        )}
        {dragging && (
          <div className="pointer-events-none absolute inset-3 flex items-center justify-center rounded-xl border-2 border-dashed border-indigo-400 bg-indigo-50/80 text-sm font-medium text-indigo-700">
            Thả tệp vào đây để tải lên
          </div>
        )}
      </section>

      {dialog?.kind === 'folder' && (
        <NameDialog title={space === 'shared' && !folderId ? 'Thư mục chung mới' : 'Thư mục mới'} label="Tên thư mục"
                    hint={space === 'shared' && !folderId ? 'Tạo xong, bấm vào thư mục rồi “Ai được xem” để chia sẻ. Lúc đầu chỉ bạn và chủ spa thấy.' : null}
                    onClose={() => setDialog(null)}
                    onSave={(name) => api('/drive/folders', { method: 'POST', body: { space, name, parent_id: folderId || null } })}
                    onDone={() => { setDialog(null); load() }} />
      )}
      {dialog?.kind === 'rename-folder' && (
        <NameDialog title="Đổi tên thư mục" label="Tên thư mục" initial={dialog.item.name} onClose={() => setDialog(null)}
                    onSave={(name) => api(`/drive/folders/${dialog.item.id}`, { method: 'PATCH', body: { name } })}
                    onDone={() => { setDialog(null); load() }} />
      )}
      {dialog?.kind === 'rename-file' && (
        <NameDialog title="Đổi tên tệp" label="Tên tệp" initial={dialog.item.name} onClose={() => setDialog(null)}
                    onSave={(name) => api(`/drive/files/${dialog.item.id}`, { method: 'PATCH', body: { name } })}
                    onDone={() => { setDialog(null); load() }} />
      )}
      {dialog?.kind === 'access' && <AccessDialog me={me} folder={dialog.folder} onClose={() => setDialog(null)} />}
    </div>
  )
}

function FolderMenu({ onRename, onDelete }) {
  return (
    <span className="invisible flex gap-1 group-hover:visible pointer-coarse:visible">
      <button type="button" className="text-xs text-slate-500 hover:text-slate-800" onClick={onRename}>Đổi tên</button>
      <button type="button" className="text-xs text-rose-500 hover:text-rose-700" onClick={onDelete}>Xóa</button>
    </span>
  )
}

function FileTable({ files, empty, onOpen, onRename, onDelete, onRestore, trash = false, showPath = false }) {
  if (!files.length) return <p className="py-6 text-center text-sm text-slate-500">{empty}</p>
  return (
    <table className="w-full table-fixed overflow-hidden rounded-lg bg-white text-sm shadow-sm ring-1 ring-slate-200">
      <thead className="bg-slate-50 text-left text-xs text-slate-500">
        <tr>
          <th className="px-3 py-2 font-medium">Tên</th>
          {showPath && <th className="w-56 px-3 py-2 font-medium">Nằm ở</th>}
          <th className="w-44 px-3 py-2 font-medium">Người tải lên</th>
          <th className="w-28 px-3 py-2 font-medium">{trash ? 'Xóa ngày' : 'Ngày'}</th>
          <th className="w-24 px-3 py-2 text-right font-medium">Dung lượng</th>
          <th className="w-44 px-3 py-2" />
        </tr>
      </thead>
      <tbody className="divide-y divide-slate-100">
        {files.map((f) => (
          <tr key={f.id} className="group hover:bg-slate-50">
            <td className="px-3 py-2">
              {trash ? (
                <span className="flex items-center gap-2 text-slate-600"><span aria-hidden="true">{icon(f.content_type)}</span><span className="truncate">{f.name}</span></span>
              ) : (
                <button type="button" onClick={() => onOpen(f)} className="flex max-w-full items-center gap-2 text-left text-slate-800 hover:text-indigo-700 hover:underline">
                  <span aria-hidden="true">{icon(f.content_type)}</span><span className="truncate">{f.name}</span>
                </button>
              )}
            </td>
            {showPath && <td className="truncate px-3 py-2 text-xs text-slate-500">{f.space === 'mine' ? 'Tài liệu của tôi' : 'Tài liệu chung'}{f.path ? ` / ${f.path}` : ''}</td>}
            <td className="truncate px-3 py-2 text-slate-600">{f.uploaded_by || '—'}</td>
            <td className="px-3 py-2 text-slate-600">{day(trash ? f.deleted_at : f.created_at)}</td>
            <td className="px-3 py-2 text-right text-slate-600">{fileSize(f.size_bytes)}</td>
            <td className="px-3 py-2 text-right">
              {trash ? (
                <Button className="text-xs" onClick={() => onRestore(f)}>Khôi phục</Button>
              ) : (
                <span className="invisible inline-flex gap-2 group-hover:visible pointer-coarse:visible">
                  <button type="button" className="text-xs text-slate-500 hover:text-slate-800" onClick={() => openFile(f)}>Tải về</button>
                  {f.level === 'edit' && onRename && <button type="button" className="text-xs text-slate-500 hover:text-slate-800" onClick={() => onRename(f)}>Đổi tên</button>}
                  {f.level === 'edit' && onDelete && <button type="button" className="text-xs text-rose-500 hover:text-rose-700" onClick={() => onDelete(f)}>Xóa</button>}
                </span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function NameDialog({ title, label, hint, initial = '', onClose, onSave, onDone }) {
  const [name, setName] = useState(initial)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const save = async () => {
    setBusy(true); setError(null)
    try { await onSave(name.trim()); onDone() } catch (err) { setError(errorText(err)); setBusy(false) }
  }
  return (
    <Modal title={title} onClose={onClose}
           footer={<><Button onClick={onClose}>Hủy</Button><Button variant="primary" disabled={busy || !name.trim()} onClick={save}>Lưu</Button></>}>
      {error && <ErrorBanner error={error} />}
      <Field label={label} hint={hint}>
        <input className={inputClass} value={name} maxLength={200} onChange={(e) => setName(e.target.value)}
               onKeyDown={(e) => e.key === 'Enter' && name.trim() && save()} />
      </Field>
    </Modal>
  )
}

const LEVELS = { view: 'Chỉ xem', edit: 'Xem và sửa' }

function AccessDialog({ me, folder, onClose }) {
  const [data, setData] = useState(null)
  const [entries, setEntries] = useState([])
  const [people, setPeople] = useState([])
  const [add, setAdd] = useState('')
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(false)
  useEffect(() => {
    api(`/drive/folders/${folder.id}/access`).then((d) => { setData(d); setEntries(d.entries) }).catch((err) => setError(errorText(err)))
    api('/chat/people').then(setPeople).catch(() => {})
  }, [folder.id])

  const label = (e) => (e.kind === 'everyone' ? 'Mọi người trong spa' : e.kind === 'role' ? `Vai trò: ${ROLES[e.value] || e.value}`
    : e.label || people.find((p) => p.user_id === e.value)?.full_name || 'Một người')
  const addEntry = () => {
    if (!add) return
    const [kind, value] = add.split(':')
    const entry = { kind, value: kind === 'everyone' ? null : value, level: 'view' }
    if (!entries.some((e) => e.kind === entry.kind && (e.value || null) === entry.value)) setEntries([...entries, entry])
    setAdd('')
  }
  const save = async () => {
    setError(null)
    try {
      const d = await api(`/drive/folders/${folder.id}/access`, { method: 'PUT', body: { entries: entries.map(({ kind, value, level }) => ({ kind, value, level })) } })
      setEntries(d.entries); setSaved(true)
    } catch (err) { setError(errorText(err)) }
  }
  const can = data?.can_manage
  return (
    <Modal title={`Ai được xem “${folder.name}”`} onClose={onClose}
           footer={<><Button onClick={onClose}>Đóng</Button>{can && <Button variant="primary" onClick={save}>Lưu</Button>}</>}>
      {error && <ErrorBanner error={error} />}
      {saved && <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">Đã lưu. Áp dụng cho mọi thư mục con và tệp bên trong.</p>}
      <p className="text-sm text-slate-600">
        Luôn có quyền sửa: <b>chủ spa</b> và người tạo thư mục{data?.created_by ? ` (${data.created_by})` : ''}.
        {me.role !== 'owner' && ' Người khác chỉ thấy thư mục khi có tên trong danh sách dưới.'}
      </p>
      <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
        {entries.length === 0 && <li className="px-3 py-2 text-sm text-slate-500">Chưa chia sẻ cho ai.</li>}
        {entries.map((e, i) => (
          <li key={`${e.kind}:${e.value}`} className="flex items-center gap-2 px-3 py-2 text-sm">
            <span className="flex-1 text-slate-800">{label(e)}</span>
            <select className="rounded-md border border-slate-300 px-2 py-1 text-xs" value={e.level} disabled={!can}
                    onChange={(ev) => setEntries(entries.map((x, j) => (j === i ? { ...x, level: ev.target.value } : x)))}>
              {Object.entries(LEVELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            {can && <button type="button" className="text-xs text-rose-500 hover:text-rose-700" onClick={() => setEntries(entries.filter((_, j) => j !== i))}>Bỏ</button>}
          </li>
        ))}
      </ul>
      {can && (
        <div className="flex gap-2">
          <select className={inputClass} value={add} onChange={(e) => setAdd(e.target.value)}>
            <option value="">Thêm người hoặc nhóm…</option>
            <option value="everyone:">Mọi người trong spa</option>
            <optgroup label="Theo vai trò">
              {Object.entries(ROLES).filter(([k]) => k !== 'owner').map(([k, v]) => <option key={k} value={`role:${k}`}>{v}</option>)}
            </optgroup>
            <optgroup label="Từng người">
              {people.map((p) => <option key={p.user_id} value={`user:${p.user_id}`}>{p.full_name}{p.job_title ? ` · ${p.job_title}` : ''}</option>)}
            </optgroup>
          </select>
          <Button onClick={addEntry} disabled={!add}>Thêm</Button>
        </div>
      )}
    </Modal>
  )
}
