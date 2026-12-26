/** Words for a data scope as this role or account will meet it: its branches go by name (Danama, APEC). */
export function scopeLabel(data, kind, { role, resource, branchIds } = {}) {
  const label = data.scope_kinds.find((k) => k.key === kind)?.label || kind
  const info = data.role_info.find((r) => r.key === role)
  if (kind !== 'branch' || !info || info.wide) return label
  const names = (branchIds || info.branch_ids).map((id) => data.branches.find((b) => b.id === id)?.name).filter(Boolean)
  const place = names.length === 0 ? label : names.length === 1 ? names[0] : branchIds ? names.join(', ') : `Cơ sở mình (${names.join(' / ')})`
  const others = resource === 'bookings' && data.role_kinds[role]?.customers && !data.role_kinds[role].customers.includes('branch')
  return others ? `${place}, ẩn tên khách của người khác` : place
}

/** Whether the role or account has a function that works on this kind of data; the others only add noise.
 *  With `action`: a function that changes these records. */
export function usesResource(data, key, has, action = '') {
  return data.rows.some((r) => r.scope === key && Object.values(r.cells).some((k) => {
    const p = data.permissions.find((x) => x.key === k)
    return p && (!action || p.scope_action === action) && has(p)
  }))
}
