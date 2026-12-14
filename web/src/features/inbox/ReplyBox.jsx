// Adapted from the interview UI's ChatInputForm: Enter sends, Shift+Enter adds a line.
import { useState } from 'react'

import { Button } from '../../components/ui.jsx'

export default function ReplyBox({ onSend, disabled, hint }) {
  const [text, setText] = useState('')

  const send = async () => {
    const value = text.trim()
    if (!value || disabled) return
    if (await onSend(value)) setText('')
  }

  return (
    <div className="border-t border-slate-200 bg-white p-3">
      {hint && <p className="mb-2 text-xs text-slate-500">{hint}</p>}
      <div className="flex items-end gap-2">
        <textarea
          rows={2}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              send()
            }
          }}
          placeholder="Nhập tin trả lời khách… (Enter để gửi, Shift+Enter xuống dòng)"
          aria-label="Tin trả lời"
          className="min-h-[44px] flex-1 resize-y rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
        />
        <Button variant="primary" onClick={send} disabled={disabled || !text.trim()} className="h-[44px] px-4">Gửi</Button>
      </div>
    </div>
  )
}
