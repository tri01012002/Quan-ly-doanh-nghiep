import { useEffect, useState } from 'react'

import { api, errorText } from '../../lib/api.js'
import { SERVICE_CATEGORIES } from '../../lib/labels.js'
import { ErrorBanner, inputClass } from '../../components/ui.jsx'
import { Card, useLoad } from '../settings/common.jsx'

const selectClass = 'rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm'

/** Approved call scripts by stage, questions and objections; typing what the customer said finds the answer (contract 5.2). */
export default function GuidePanel({ me, compact = false }) {
  const [data, error] = useLoad(() => api('/call-guides'), [])
  const [language, setLanguage] = useState('vi')
  const [category, setCategory] = useState('')
  const [q, setQ] = useState('')
  const [found, setFound] = useState(null)
  const [searchError, setSearchError] = useState(null)
  useEffect(() => {
    if (q.trim().length < 2) { setFound(null); return undefined }
    let alive = true
    const timer = setTimeout(() => {
      api('/call-guides/suggest', { params: { q: q.trim(), language, category } })
        .then((rows) => { if (alive) { setFound(rows); setSearchError(null) } })
        .catch((err) => { if (alive) setSearchError(errorText(err)) })
    }, 300)
    return () => { alive = false; clearTimeout(timer) }
  }, [q, language, category])

  const guides = (data?.guides || []).filter((g) => g.language === language && (!category || !g.category || g.category === category))
  const notice = guides.find((g) => g.kind === 'notice')
  const groups = data ? [
    ...Object.entries(data.stages).map(([key, label]) => [label, guides.filter((g) => g.kind === 'stage' && g.stage === key)]),
    ...['tip', 'faq', 'objection'].map((kind) => [data.kinds[kind], guides.filter((g) => g.kind === kind)]),
  ].filter(([, rows]) => rows.length) : []
  const used = data ? Object.entries(data.languages).filter(([key]) => key === 'vi' || data.guides.some((g) => g.language === key)) : []

  return (
    <div className={compact ? 'space-y-3 rounded-lg bg-slate-50 p-3' : 'space-y-4'}>
      <ErrorBanner error={error || searchError} />
      {notice && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950">
          <div className="font-medium">{notice.title}</div><p className="whitespace-pre-wrap">{notice.body}</p>
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <input className={`${inputClass} min-w-0 flex-1 basis-60`} value={q} maxLength={300} onChange={(e) => setQ(e.target.value)}
               placeholder="Khách nói gì? VD: giá cao quá, có đau không" aria-label="Tìm câu trả lời theo lời khách" />
        <select className={selectClass} value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Nhóm dịch vụ">
          <option value="">Mọi nhóm dịch vụ</option>{Object.entries(SERVICE_CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {used.length > 1 && <select className={selectClass} value={language} onChange={(e) => setLanguage(e.target.value)} aria-label="Ngôn ngữ">{used.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}
      </div>
      {found && (
        <div className="space-y-2">
          {!found.length && <p className="text-sm text-slate-500">Chưa có câu trả lời nào khớp. Hẹn hỏi lại người phụ trách rồi báo khách sau.</p>}
          {found.map((g) => (
            <Card key={`${g.source}-${g.id}`} className="border-indigo-200 p-3 text-sm">
              <div className="font-medium text-slate-900">{g.title} <span className="font-normal text-slate-500">· {g.source}</span></div>
              <p className="mt-1 whitespace-pre-wrap text-slate-700">{g.body}</p>
            </Card>
          ))}
        </div>
      )}
      {data && !data.guides.length && (
        <p className="rounded-lg border border-slate-200 bg-white p-4 text-sm text-slate-600">
          Chưa có kịch bản nào được duyệt.{' '}
          {['owner', 'manager'].includes(me.role) ? <a className="text-indigo-700 underline" href="#/settings/guides">Soạn và duyệt ở Cấu hình, mục Kịch bản cuộc gọi</a> : 'Quản lý soạn và duyệt trong phần Cấu hình.'}
        </p>
      )}
      {!found && groups.map(([label, rows]) => (
        <section key={label}>
          <h2 className="mb-1 text-sm font-semibold text-slate-900">{label}</h2>
          <div className="space-y-2">
            {rows.map((g) => (
              <details key={g.id} className="rounded-lg border border-slate-200 bg-white" open={!compact && g.kind === 'stage'}>
                <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-slate-800">{g.title}{g.category && <span className="font-normal text-slate-500"> · {SERVICE_CATEGORIES[g.category]}</span>}</summary>
                <p className="whitespace-pre-wrap px-3 pb-3 text-sm text-slate-700">{g.body}</p>
              </details>
            ))}
          </div>
        </section>
      ))}
    </div>
  )
}
