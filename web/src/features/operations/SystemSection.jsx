import { api, fileSize } from '../../lib/api.js'
import { CHANNELS } from '../../lib/labels.js'
import { fmtDateTime } from '../../lib/time.js'
import { Badge, Button, ErrorBanner } from '../../components/ui.jsx'
import { Card, SectionHeader, Td, Th, useAction, useLoad } from '../settings/common.jsx'

/** Is everything working: backups, channel connections, what is stuck. */
export default function SystemSection({ branch }) {
  const [data, error, reload] = useLoad(() => api('/system'), [])
  const { busy, error: actError, setError, run } = useAction()
  const tz = branch.timezone
  const backup = () => run(async () => { await api('/system/backup', { method: 'POST' }); reload() })
  return (
    <>
      <SectionHeader title="Tình trạng hệ thống" description="Sao lưu, kết nối các kênh và những việc đang kẹt. Khi sao lưu lỗi hoặc một kênh mất kết nối, chủ spa nhận thông báo ở chuông.">
        <Button onClick={reload}>Kiểm tra lại</Button>
      </SectionHeader>
      <ErrorBanner error={error || actError} onClose={actError ? () => setError(null) : undefined} />
      {data && (
        <div className="space-y-5">
          {data.problems.length > 0 ? (
            <ul role="status" className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              {data.problems.map((p) => <li key={p}>{p}</li>)}
            </ul>
          ) : <p role="status" className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">Mọi thứ đang hoạt động.</p>}
          <Card className="divide-y divide-slate-100">
            {data.queues.map((q) => (
              <div key={q.label} className="flex justify-between px-4 py-2 text-sm">
                <span>{q.label}</span><span className={`font-medium tabular-nums ${q.value ? 'text-amber-800' : 'text-slate-500'}`}>{q.value}</span>
              </div>
            ))}
            <div className="flex justify-between px-4 py-2 text-sm"><span>Dung lượng đĩa còn trống</span><span className="tabular-nums">{fileSize(data.disk_free_bytes)}</span></div>
            <div className="flex justify-between px-4 py-2 text-sm"><span>Phiên bản</span><span>{data.version} · {data.database}</span></div>
          </Card>
          <section>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Sao lưu dữ liệu</h2>
              {data.can_backup && <Button variant="primary" disabled={busy || !data.backup_configured} onClick={backup}>{busy ? 'Đang sao lưu…' : 'Sao lưu ngay'}</Button>}
            </div>
            {!data.backup_configured && <p className="mb-2 text-sm text-slate-600">Máy chủ chưa đặt khóa mã hóa bản sao lưu (BACKUP_ENCRYPTION_KEY).</p>}
            <Card className="overflow-x-auto">
              {data.backups.length === 0 ? <p className="p-4 text-sm text-slate-500">Chưa sao lưu lần nào.</p> : (
                <table className="w-full text-sm">
                  <thead className="bg-slate-50"><tr><Th>Lúc</Th><Th>Kết quả</Th><Th>Tệp</Th><Th className="text-right">Dung lượng</Th></tr></thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.backups.map((b) => (
                      <tr key={b.id}>
                        <Td className="whitespace-nowrap tabular-nums">{fmtDateTime(b.created_at, tz)}</Td>
                        <Td><Badge className={b.ok ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}>{b.ok ? 'Thành công' : 'Lỗi'}</Badge></Td>
                        <Td>{b.file && <div className="font-mono text-xs">{b.file}</div>}<div className="text-xs text-slate-500">{b.message}</div></Td>
                        <Td className="text-right tabular-nums">{b.size_bytes ? fileSize(b.size_bytes) : ''}</Td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>
          </section>
          <section>
            <h2 className="mb-2 text-sm font-semibold text-slate-900">Kết nối các kênh</h2>
            <Card className="overflow-x-auto">
              {data.channels.length === 0 ? <p className="p-4 text-sm text-slate-500">Chưa kết nối kênh nào.</p> : (
                <table className="w-full text-sm">
                  <thead className="bg-slate-50"><tr><Th>Kênh</Th><Th>Tình trạng</Th><Th>Tin đến gần nhất</Th><Th>Gửi đi gần nhất</Th><Th className="text-right">Đang chờ gửi</Th></tr></thead>
                  <tbody className="divide-y divide-slate-100">
                    {data.channels.map((c) => (
                      <tr key={c.id}>
                        <Td><div className="font-medium">{c.name}</div><div className="text-xs text-slate-500">{CHANNELS[c.channel]?.label || c.channel.toUpperCase()}</div></Td>
                        <Td>{c.token_expired ? <a href="#/settings/channels" className="text-rose-700 underline">Mã truy cập hết hạn, nhập mã mới</a>
                          : c.last_error ? <span className="text-amber-800">{c.last_error}</span> : <span className="text-emerald-700">Bình thường</span>}</Td>
                        <Td>{c.last_inbound_at ? fmtDateTime(c.last_inbound_at, tz) : '—'}</Td>
                        <Td>{c.last_sent_at ? fmtDateTime(c.last_sent_at, tz) : '—'}</Td>
                        <Td className="text-right tabular-nums">{c.waiting}</Td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Card>
          </section>
        </div>
      )}
    </>
  )
}
