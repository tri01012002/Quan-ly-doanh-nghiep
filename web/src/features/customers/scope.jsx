/** Whose customers the lists are made of. The server decides; this only says it, so nobody looks for a missing name. */
export function ScopeNote({ scope }) {
  const text = {
    all: 'Bạn đang xem khách của mọi cơ sở.',
    branch: `Bạn đang xem khách của ${scope?.branch_name || 'cơ sở mình'}.`,
    money: 'Bạn chỉ thấy khách của mình và khách đã đặt lịch hoặc trả tiền ở cơ sở.',
    served: 'Bạn chỉ thấy khách của mình: khách bạn trực tiếp làm dịch vụ hoặc bạn phụ trách.',
    team: 'Bạn chỉ thấy khách của mình và của nhóm mình phụ trách.',
    mine: 'Bạn chỉ thấy khách của mình: được giao cho bạn, bạn làm dịch vụ, hoặc bạn đưa về.',
  }[scope?.kind]
  return text ? <p className="text-xs text-slate-500">{text}</p> : null
}

/** After a customer was given to a colleague, the person who gave them away no longer opens the record. */
export function HandedOver({ name, href }) {
  return (
    <div className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800" role="status">
      Đã giao khách {name} cho người khác. Khách không còn trong danh sách của bạn.{' '}
      <a href={href} className="font-medium underline">Về danh sách khách</a>
    </div>
  )
}
