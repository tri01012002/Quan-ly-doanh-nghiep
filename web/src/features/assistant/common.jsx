/** What the model wrote, always marked as such. */
export function AiComment({ text }) {
  if (!text) return null
  return (
    <div className="rounded-xl border border-indigo-100 bg-indigo-50/60 p-4 text-sm text-slate-900">
      <p className="whitespace-pre-wrap">{text}</p>
      <p className="mt-1 text-xs text-slate-500">Nhận xét của AI từ các số bên dưới.</p>
    </div>
  )
}
