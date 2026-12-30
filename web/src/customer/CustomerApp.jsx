// The customers' app. Screens (hash routes, so the phone's back button works):
//   welcome → home (service groups with pictures) → group → service / package detail → booking
//   bookings, my packages, account (after signing in with phone + SMS code)
import { useCallback, useEffect, useState } from 'react'

import { fmtDateTime, vnd } from '../lib/time.js'
import { GROUPS, LotusArt, groupOf, packageGroup } from './art.jsx'
import { call, clearToken, errorText, getToken, setToken, spaId } from './api.js'
import BookSheet, { Sheet } from './BookSheet.jsx'

const WELCOMED = 'spa.customer.welcomed'
const input = 'w-full rounded-2xl border border-stone-200 bg-white px-4 py-3.5 text-base outline-none focus:border-teal-600 focus:ring-4 focus:ring-teal-600/10'
const primary = 'w-full rounded-2xl bg-teal-700 py-4 font-semibold text-white shadow-lg shadow-teal-700/20 active:scale-[.99] disabled:opacity-40 disabled:shadow-none'

const STATUS = {
  held: ['Đang giữ chỗ', 'bg-amber-100 text-amber-800'],
  confirmed: ['Đã xác nhận', 'bg-teal-100 text-teal-800'],
  checked_in: ['Đã đến', 'bg-sky-100 text-sky-800'],
  completed: ['Đã hoàn thành', 'bg-stone-100 text-stone-600'],
  cancelled: ['Đã hủy', 'bg-stone-100 text-stone-500'],
  no_show: ['Không đến', 'bg-rose-100 text-rose-700'],
  expired: ['Hết hạn giữ', 'bg-stone-100 text-stone-500'],
}

const go = (path) => { window.location.hash = path }
const back = () => (window.history.length > 1 ? window.history.back() : go('/'))
const minutes = (m) => (m >= 60 ? `${Math.floor(m / 60)} giờ${m % 60 ? ` ${m % 60} phút` : ''}` : `${m} phút`)
const dayOf = (iso) => iso.split('-').reverse().join('/')

function useRoute() {
  const [hash, setHash] = useState(window.location.hash)
  useEffect(() => {
    const on = () => { setHash(window.location.hash); window.scrollTo(0, 0) }
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  const [path, query = ''] = hash.replace(/^#/, '').split('?')
  return { parts: path.split('/').filter(Boolean), query: new URLSearchParams(query) }
}

// ------------------------------------------------------------------ small pieces

function Icon({ d, className = 'h-6 w-6', stroke = 2 }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth={stroke} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  )
}
const I = {
  back: 'M15 18l-6-6 6-6',
  chevron: 'M9 6l6 6-6 6',
  clock: 'M12 7v5l3 2M12 21a9 9 0 100-18 9 9 0 000 18z',
  user: 'M12 12a4 4 0 100-8 4 4 0 000 8zm-7 9a7 7 0 0114 0',
  home: 'M3 11l9-7 9 7v9a1 1 0 01-1 1h-5v-6H9v6H4a1 1 0 01-1-1z',
  calendar: 'M7 3v3m10-3v3M4 9h16M5 5h14a1 1 0 011 1v13a1 1 0 01-1 1H5a1 1 0 01-1-1V6a1 1 0 011-1z',
  box: 'M20 7l-8-4-8 4m16 0v10l-8 4m8-14l-8 4m0 10L4 17V7m8 14V11',
  phone: 'M5 4h4l2 5-2.5 1.5a11 11 0 005 5L15 13l5 2v4a2 2 0 01-2 2A16 16 0 013 6a2 2 0 012-2',
  pin: 'M12 21s-7-6.2-7-11a7 7 0 1114 0c0 4.8-7 11-7 11zm0-8.5a2.5 2.5 0 100-5 2.5 2.5 0 000 5z',
  check: 'M5 12l5 5L20 7',
  gift: 'M20 12v9H4v-9M2 7h20v5H2zM12 21V7m0 0H7.5a2.5 2.5 0 110-5C11 2 12 7 12 7zm0 0h4.5a2.5 2.5 0 100-5C13 2 12 7 12 7z',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z',
}

function BackButton({ light }) {
  return (
    <button type="button" onClick={back} aria-label="Quay lại"
            className={`grid h-10 w-10 place-items-center rounded-full ${light ? 'bg-white/25 text-white backdrop-blur' : 'bg-white text-stone-700 shadow-sm ring-1 ring-stone-200'}`}>
      <Icon d={I.back} className="h-5 w-5" stroke={2.5} />
    </button>
  )
}

/** Coloured header with the group's picture, for group / service / package screens. */
function Hero({ group, title, sub, children }) {
  const { Art } = group
  return (
    <div className={`relative overflow-hidden bg-gradient-to-br ${group.bg} px-5 pb-16 pt-[max(env(safe-area-inset-top),1rem)] text-white`}>
      <div className="relative z-10"><BackButton light /></div>
      <Art className="pointer-events-none absolute -right-6 top-6 h-48 w-48 opacity-95" />
      <div className="relative z-10 mt-8 max-w-[62%]">
        {sub && <p className="text-sm font-medium text-white/80">{sub}</p>}
        <h1 className="mt-1 text-[26px] font-bold leading-tight">{title}</h1>
        {children}
      </div>
    </div>
  )
}

function Section({ title, action, children }) {
  return (
    <section className="mt-7">
      <div className="mb-3 flex items-baseline justify-between px-5">
        <h2 className="text-lg font-bold text-stone-900">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

function PageTitle({ title, sub }) {
  return (
    <header className="px-5 pb-2 pt-[max(env(safe-area-inset-top),1.25rem)]">
      {sub && <p className="text-sm text-stone-500">{sub}</p>}
      <h1 className="text-[28px] font-bold text-stone-900">{title}</h1>
    </header>
  )
}

function BottomNav({ active }) {
  const tabs = [['/', 'Trang chủ', I.home], ['/bookings', 'Lịch hẹn', I.calendar], ['/mine', 'Gói của tôi', I.box], ['/account', 'Tài khoản', I.user]]
  return (
    <nav className="fixed inset-x-0 bottom-0 z-20 border-t border-stone-200/80 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur">
      <div className="mx-auto flex max-w-md">
        {tabs.map(([path, label, d]) => (
          <button key={path} type="button" onClick={() => go(path)}
                  className={`flex flex-1 flex-col items-center gap-1 pb-2 pt-2.5 text-[11px] font-medium ${active === path ? 'text-teal-700' : 'text-stone-400'}`}>
            <Icon d={d} className="h-6 w-6" stroke={active === path ? 2.2 : 1.8} />
            {label}
          </button>
        ))}
      </div>
    </nav>
  )
}

function PackageCard({ pkg, group, wide }) {
  const { Art } = group
  return (
    <button type="button" onClick={() => go(`/package/${pkg.id}`)}
            className={`relative shrink-0 overflow-hidden rounded-3xl bg-white text-left shadow-sm ring-1 ring-stone-200/70 active:scale-[.99] ${wide ? 'w-full' : 'w-64'}`}>
      <div className={`relative h-24 bg-gradient-to-br ${group.bg}`}>
        <Art className="absolute -right-3 -top-2 h-28 w-28" />
        {pkg.saving_vnd > 0 && (
          <span className="absolute left-3 top-3 rounded-full bg-white/95 px-2.5 py-1 text-xs font-bold text-rose-600">
            Tiết kiệm {vnd(pkg.saving_vnd)}
          </span>
        )}
      </div>
      <div className="p-4">
        <p className="line-clamp-2 font-semibold leading-snug text-stone-900">{pkg.name}</p>
        <p className="mt-1 text-xs text-stone-500">{pkg.sessions} buổi · {pkg.valid_days ? `dùng trong ${pkg.valid_days} ngày` : 'không giới hạn thời gian'}</p>
        <div className="mt-2 flex items-baseline gap-2">
          <span className="text-lg font-bold text-teal-700">{vnd(pkg.price_vnd)}</span>
          {pkg.saving_vnd > 0 && <span className="text-xs text-stone-400 line-through">{vnd(pkg.list_value_vnd)}</span>}
        </div>
      </div>
    </button>
  )
}

function ServiceRow({ service, left, badge }) {
  const group = groupOf(service.category)
  const { Art } = group
  return (
    <button type="button" onClick={() => go(`/service/${service.id}`)}
            className="flex w-full items-center gap-4 rounded-3xl bg-white p-3 pr-4 text-left shadow-sm ring-1 ring-stone-200/70 active:scale-[.99]">
      <div className={`grid h-16 w-16 shrink-0 place-items-center overflow-hidden rounded-2xl bg-gradient-to-br ${group.bg}`}>
        <Art className="h-20 w-20" />
      </div>
      <div className="min-w-0 flex-1">
        <p className="font-semibold leading-snug text-stone-900">{service.name}</p>
        <p className="mt-0.5 flex items-center gap-1 text-xs text-stone-500"><Icon d={I.clock} className="h-3.5 w-3.5" /> {minutes(service.duration_minutes)}</p>
        <p className="mt-1 flex items-center gap-2 text-sm font-bold text-teal-700">{(service.price_varies ? 'Giá theo tư vấn' : vnd(service.price_vnd))}
          {badge && <span className="rounded-full bg-stone-900 px-2 py-0.5 text-[11px] font-bold text-white">{badge}</span>}</p>
        {left && <p className="mt-1 inline-block rounded-full bg-teal-50 px-2 py-0.5 text-[11px] font-semibold text-teal-700">Bạn còn {left.left} buổi trong gói</p>}
      </div>
      <Icon d={I.chevron} className="h-5 w-5 shrink-0 text-stone-300" />
    </button>
  )
}

function BottomBar({ children }) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-20 border-t border-stone-200/80 bg-white/95 px-5 pb-[max(env(safe-area-inset-bottom),1rem)] pt-3 backdrop-blur">
      <div className="mx-auto flex max-w-md items-center gap-4">{children}</div>
    </div>
  )
}

// ------------------------------------------------------------------ screens

function Welcome({ info, groups, onDone }) {
  const start = (path) => { localStorage.setItem(WELCOMED, '1'); onDone(); window.scrollTo(0, 0); go(path) }
  return (
    <div className="relative flex min-h-dvh flex-col overflow-hidden bg-gradient-to-b from-teal-800 via-teal-700 to-emerald-600 px-6 pb-[max(env(safe-area-inset-bottom),1.5rem)] pt-[max(env(safe-area-inset-top),2rem)] text-white">
      <div className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-white/10" />
      <div className="pointer-events-none absolute -left-20 bottom-40 h-56 w-56 rounded-full bg-white/5" />
      <div className="relative mx-auto flex w-full max-w-md flex-1 flex-col">
        <div className="mt-10 grid h-24 w-24 place-items-center rounded-[28px] bg-white/15 ring-1 ring-white/30 backdrop-blur">
          <LotusArt className="h-16 w-16" />
        </div>
        <p className="mt-8 text-base text-teal-100">Chào mừng bạn đến với</p>
        <h1 className="mt-1 text-[32px] font-bold leading-tight">{info.name}</h1>
        <p className="mt-3 text-teal-50/90">Đặt lịch nhanh, theo dõi gói liệu trình và nhận nhắc hẹn, tất cả trên điện thoại của bạn.</p>

        <div className="mt-8 grid grid-cols-3 gap-3">
          {groups.slice(0, 3).map((g) => {
            const { Art } = g
            return (
              <div key={g.key} className={`overflow-hidden rounded-3xl bg-gradient-to-br ${g.bg} p-2 shadow-lg shadow-black/10`}>
                <Art className="mx-auto h-20 w-20" />
                <p className="px-1 pb-1 text-center text-xs font-semibold leading-tight">{g.title}</p>
              </div>
            )
          })}
        </div>

        <ul className="mt-8 space-y-3 text-sm text-teal-50">
          {['Xem bảng giá và gói ưu đãi rõ ràng', 'Chọn giờ trống thật, đặt trong 30 giây', 'Biết gói còn bao nhiêu buổi, hạn dùng đến khi nào'].map((t) => (
            <li key={t} className="flex items-center gap-3">
              <span className="grid h-6 w-6 place-items-center rounded-full bg-white/20"><Icon d={I.check} className="h-3.5 w-3.5" stroke={3} /></span>{t}
            </li>
          ))}
        </ul>

        <div className="mt-auto space-y-3 pt-10">
          <button type="button" onClick={() => start('/')} className="w-full rounded-2xl bg-white py-4 font-semibold text-teal-800 shadow-xl shadow-black/10 active:scale-[.99]">
            Khám phá dịch vụ
          </button>
          <button type="button" onClick={() => start('/login')} className="w-full rounded-2xl py-3 font-medium text-white/90">
            Tôi đã là khách hàng, đăng nhập
          </button>
        </div>
      </div>
    </div>
  )
}

function Home({ info, catalog, groups, me, packages, bookings }) {
  const next = bookings.filter((b) => ['held', 'confirmed', 'checked_in'].includes(b.status) && Date.parse(b.end_at) > Date.now())
    .sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at))[0]
  const tz = (id) => info.branches.find((b) => b.id === id)?.timezone || 'Asia/Ho_Chi_Minh'
  const mine = packages.filter((p) => p.left > 0 && !p.expired)
  const branch = info.branches[0]
  return (
    <div className="pb-28">
      <header className="flex items-center gap-3 px-5 pb-1 pt-[max(env(safe-area-inset-top),1.25rem)]">
        <div className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl bg-gradient-to-br from-teal-700 to-emerald-500">
          <LotusArt className="h-8 w-8" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-xs text-stone-500">{info.name}</p>
          <p className="truncate text-lg font-bold text-stone-900">{me ? `Xin chào, ${me.full_name.split(' ').pop()}` : 'Xin chào!'}</p>
        </div>
        <button type="button" onClick={() => go(me ? '/account' : '/login')} aria-label="Tài khoản"
                className="grid h-11 w-11 place-items-center rounded-full bg-white text-stone-600 shadow-sm ring-1 ring-stone-200">
          <Icon d={I.user} className="h-5 w-5" />
        </button>
      </header>

      {next && (
        <button type="button" onClick={() => go('/bookings')} className="mx-5 mt-4 flex w-[calc(100%-2.5rem)] items-center gap-4 rounded-3xl bg-stone-900 p-4 text-left text-white">
          <div className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-white/10"><Icon d={I.calendar} /></div>
          <div className="min-w-0 flex-1">
            <p className="text-xs text-stone-400">Lịch hẹn sắp tới</p>
            <p className="truncate font-semibold">{next.service_name}</p>
            <p className="text-sm text-teal-300">{fmtDateTime(next.start_at, tz(next.branch_id))}</p>
          </div>
          <Icon d={I.chevron} className="h-5 w-5 text-stone-500" />
        </button>
      )}

      {!me && (
        <div className="mx-5 mt-4 flex items-center gap-3 rounded-3xl bg-teal-50 p-4 ring-1 ring-teal-100">
          <Icon d={I.gift} className="h-8 w-8 shrink-0 text-teal-700" stroke={1.6} />
          <p className="flex-1 text-sm text-teal-900">Đăng nhập bằng số điện thoại để đặt lịch và xem gói của bạn.</p>
          <button type="button" onClick={() => go('/login')} className="shrink-0 rounded-xl bg-teal-700 px-3.5 py-2 text-sm font-semibold text-white">Đăng nhập</button>
        </div>
      )}

      <Section title="Bạn muốn chăm sóc gì hôm nay?">
        <div className="space-y-3 px-5">
          {groups.map((g) => {
            const { Art } = g
            const count = catalog.services.filter((s) => g.cats.includes(s.category)).length
            return (
              <button key={g.key} type="button" onClick={() => go(`/group/${g.key}`)}
                      className={`relative flex h-32 w-full items-center overflow-hidden rounded-3xl bg-gradient-to-br ${g.bg} p-5 text-left text-white shadow-md shadow-stone-900/5 active:scale-[.99]`}>
                <div className="relative z-10 max-w-[62%]">
                  <p className="text-xl font-bold leading-tight">{g.title}</p>
                  <p className="mt-1 line-clamp-2 text-xs text-white/85">{g.sub}</p>
                  <span className="mt-2 inline-flex items-center gap-1 rounded-full bg-white/25 px-2.5 py-0.5 text-[11px] font-semibold backdrop-blur">
                    {count} dịch vụ <Icon d={I.chevron} className="h-3 w-3" stroke={3} />
                  </span>
                </div>
                <Art className="absolute -right-4 top-1/2 h-40 w-40 -translate-y-1/2" />
              </button>
            )
          })}
        </div>
      </Section>

      {catalog.packages.length > 0 && (
        <Section title="Gói ưu đãi">
          <div className="flex gap-3 overflow-x-auto px-5 pb-2 [scrollbar-width:none]">
            {catalog.packages.map((p) => <PackageCard key={p.id} pkg={p} group={packageGroup(p, catalog.services)} />)}
          </div>
        </Section>
      )}

      {mine.length > 0 && (
        <Section title="Gói của bạn" action={<button type="button" onClick={() => go('/mine')} className="text-sm font-semibold text-teal-700">Xem tất cả</button>}>
          <div className="space-y-2 px-5">
            {mine.slice(0, 2).map((p) => (
              <button key={`${p.plan_id}-${p.service_id}`} type="button" onClick={() => go(`/service/${p.service_id}`)}
                      className="flex w-full items-center gap-3 rounded-3xl bg-white p-4 text-left shadow-sm ring-1 ring-stone-200/70">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold">{p.service_name}</p>
                  <div className="mt-2 h-1.5 rounded-full bg-stone-100"><div className="h-1.5 rounded-full bg-teal-600" style={{ width: `${(p.left / p.total) * 100}%` }} /></div>
                </div>
                <p className="shrink-0 text-sm text-stone-500"><b className="text-lg text-stone-900">{p.left}</b>/{p.total}</p>
              </button>
            ))}
          </div>
        </Section>
      )}

      {branch && (branch.address || branch.phone) && (
        <Section title="Liên hệ">
          <div className="mx-5 space-y-3 rounded-3xl bg-white p-4 text-sm shadow-sm ring-1 ring-stone-200/70">
            {info.branches.map((b) => (
              <div key={b.id}>
                <p className="font-semibold">{b.name}</p>
                {b.address && <p className="mt-1 flex gap-2 text-stone-600"><Icon d={I.pin} className="h-4 w-4 shrink-0 text-stone-400" />{b.address}</p>}
                {b.phone && <a href={`tel:${b.phone}`} className="mt-1 flex gap-2 font-medium text-teal-700"><Icon d={I.phone} className="h-4 w-4 shrink-0" />{b.phone}</a>}
              </div>
            ))}
          </div>
        </Section>
      )}
    </div>
  )
}

function GroupScreen({ group, catalog, packages }) {
  const services = catalog.services.filter((s) => group.cats.includes(s.category))
  const pkgs = catalog.packages.filter((p) => packageGroup(p, catalog.services).key === group.key)
  return (
    <div className="pb-10">
      <Hero group={group} title={group.title} sub={`${services.length} dịch vụ${pkgs.length ? ` · ${pkgs.length} gói ưu đãi` : ''}`}>
        <p className="mt-2 text-sm text-white/85">{group.sub}</p>
      </Hero>
      <div className="relative -mt-8 rounded-t-[32px] bg-stone-50 pt-2">
        {pkgs.length > 0 && (
          <Section title="Gói ưu đãi">
            <div className="flex gap-3 overflow-x-auto px-5 pb-2 [scrollbar-width:none]">
              {pkgs.map((p) => <PackageCard key={p.id} pkg={p} group={group} wide={pkgs.length === 1} />)}
            </div>
          </Section>
        )}
        <Section title="Dịch vụ">
          <div className="space-y-3 px-5">
            {services.length === 0 && <p className="text-sm text-stone-500">Nhóm này chưa có dịch vụ.</p>}
            {services.map((s) => <ServiceRow key={s.id} service={s} left={packages.find((p) => p.service_id === s.id && p.left > 0 && !p.expired)} />)}
          </div>
        </Section>
      </div>
    </div>
  )
}

function ServiceScreen({ service, catalog, packages, me, onBook, autoBook }) {
  const group = groupOf(service.category)
  const left = packages.find((p) => p.service_id === service.id && p.left > 0 && !p.expired)
  const inPackages = catalog.packages.filter((p) => p.items.some((i) => i.service_id === service.id))
  const book = () => (me ? onBook(service) : go(`/login?next=${encodeURIComponent(`/service/${service.id}?book=1`)}`))
  useEffect(() => { if (autoBook && me) onBook(service) }, [autoBook, me]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="pb-32">
      <Hero group={group} title={service.name} sub={group.title} />
      <div className="relative -mt-8 rounded-t-[32px] bg-stone-50 px-5 pt-6">
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-3xl bg-white p-4 shadow-sm ring-1 ring-stone-200/70">
            <p className="text-xs text-stone-500">Thời gian</p>
            <p className="mt-1 flex items-center gap-1.5 font-bold"><Icon d={I.clock} className="h-4 w-4 text-teal-700" />{minutes(service.duration_minutes)}</p>
          </div>
          <div className="rounded-3xl bg-white p-4 shadow-sm ring-1 ring-stone-200/70">
            <p className="text-xs text-stone-500">Giá lẻ</p>
            <p className="mt-1 font-bold text-teal-700">{(service.price_varies ? 'Giá theo tư vấn' : vnd(service.price_vnd))}</p>
          </div>
        </div>
        {left && (
          <div className="mt-3 flex items-center gap-3 rounded-3xl bg-teal-700 p-4 text-white">
            <Icon d={I.box} className="h-7 w-7 shrink-0" stroke={1.6} />
            <p className="text-sm">Bạn còn <b>{left.left}/{left.total} buổi</b> trong “{left.title}”. Buổi đặt này được trừ vào gói, không trả thêm.</p>
          </div>
        )}
        <h2 className="mt-7 text-lg font-bold">Giới thiệu</h2>
        <p className="mt-2 leading-relaxed text-stone-600">{service.description || 'Vui lòng liên hệ để được tư vấn chi tiết về dịch vụ này.'}</p>
        <ul className="mt-4 space-y-2 text-sm text-stone-600">
          {['Đội ngũ có chứng chỉ, tư vấn trước khi làm', 'Giờ hẹn được giữ riêng cho bạn, không chờ đợi', 'Tự hủy hoặc đổi giờ trên app nếu bận'].map((t) => (
            <li key={t} className="flex items-center gap-2"><span className={`grid h-5 w-5 place-items-center rounded-full ${group.soft}`}><Icon d={I.check} className="h-3 w-3" stroke={3} /></span>{t}</li>
          ))}
        </ul>
        {inPackages.length > 0 && (
          <>
            <h2 className="mt-7 text-lg font-bold">Tiết kiệm hơn với gói</h2>
            <div className="mt-3 space-y-3">{inPackages.map((p) => <PackageCard key={p.id} pkg={p} group={packageGroup(p, catalog.services)} wide />)}</div>
          </>
        )}
      </div>
      <BottomBar>
        <div className="min-w-0">
          <p className="text-xs text-stone-500">{left ? 'Dùng buổi trong gói' : 'Giá dịch vụ'}</p>
          <p className="text-lg font-bold text-stone-900">{left ? `Còn ${left.left} buổi` : (service.price_varies ? 'Giá theo tư vấn' : vnd(service.price_vnd))}</p>
        </div>
        <button type="button" onClick={book} className="ml-auto flex-1 rounded-2xl bg-teal-700 py-4 font-semibold text-white shadow-lg shadow-teal-700/20 active:scale-[.99]">
          Đặt lịch ngay
        </button>
      </BottomBar>
    </div>
  )
}

function PackageScreen({ pkg, catalog, packages, info }) {
  const group = packageGroup(pkg, catalog.services)
  const owned = packages.filter((p) => p.package_id === pkg.id && p.left > 0 && !p.expired)
  const phone = info.branches.find((b) => b.phone)?.phone
  return (
    <div className="pb-32">
      <Hero group={group} title={pkg.name} sub="Gói ưu đãi">
        {pkg.saving_vnd > 0 && <span className="mt-3 inline-block rounded-full bg-white px-3 py-1 text-sm font-bold text-rose-600">Tiết kiệm {vnd(pkg.saving_vnd)}</span>}
      </Hero>
      <div className="relative -mt-8 rounded-t-[32px] bg-stone-50 px-5 pt-6">
        <div className="rounded-3xl bg-white p-5 shadow-sm ring-1 ring-stone-200/70">
          <div className="flex items-baseline gap-3">
            <p className="text-2xl font-bold text-teal-700">{vnd(pkg.price_vnd)}</p>
            {pkg.saving_vnd > 0 && <p className="text-stone-400 line-through">{vnd(pkg.list_value_vnd)}</p>}
          </div>
          <div className="mt-4 grid grid-cols-2 gap-3 text-sm">
            <div className="rounded-2xl bg-stone-50 p-3"><p className="text-xs text-stone-500">Tổng số buổi</p><p className="font-bold">{pkg.sessions} buổi</p></div>
            <div className="rounded-2xl bg-stone-50 p-3"><p className="text-xs text-stone-500">Thời hạn dùng</p><p className="font-bold">{pkg.valid_days ? `${pkg.valid_days} ngày` : 'Không giới hạn'}</p></div>
          </div>
        </div>
        {owned.length > 0 && (
          <div className="mt-3 rounded-3xl bg-teal-700 p-4 text-sm text-white">
            Bạn đang có gói này: {owned.map((o) => `${o.service_name} còn ${o.left}/${o.total} buổi`).join(', ')}.
          </div>
        )}
        <h2 className="mt-7 text-lg font-bold">Gói gồm</h2>
        <div className="mt-3 space-y-3">
          {pkg.items.map((item) => {
            const service = catalog.services.find((s) => s.id === item.service_id)
            return service ? (
              <ServiceRow key={item.service_id} service={service} badge={`× ${item.sessions} buổi`} />
            ) : <p key={item.service_id} className="text-sm">{item.service_name} × {item.sessions}</p>
          })}
        </div>
        {pkg.description && (<><h2 className="mt-7 text-lg font-bold">Mô tả</h2><p className="mt-2 leading-relaxed text-stone-600">{pkg.description}</p></>)}
        <div className="mt-7 flex gap-3 rounded-3xl bg-amber-50 p-4 text-sm text-amber-900 ring-1 ring-amber-100">
          <Icon d={I.gift} className="h-6 w-6 shrink-0" stroke={1.6} />
          <p>Mua gói tại quầy lễ tân (tiền mặt, chuyển khoản hoặc trả góp). Sau khi mua, gói hiện ngay ở mục “Gói của tôi” để bạn đặt từng buổi.</p>
        </div>
      </div>
      <BottomBar>
        {owned.length > 0 ? (
          <button type="button" onClick={() => go(`/service/${owned[0].service_id}?book=1`)} className={primary}>Đặt buổi tiếp theo</button>
        ) : phone ? (
          <a href={`tel:${phone}`} className={`${primary} flex items-center justify-center gap-2`}><Icon d={I.phone} className="h-5 w-5" /> Gọi tư vấn mua gói</a>
        ) : (
          <button type="button" onClick={() => go(`/service/${pkg.items[0]?.service_id}`)} className={primary}>Đặt buổi trải nghiệm</button>
        )}
      </BottomBar>
    </div>
  )
}

function Policy() {
  return (
    <div className="space-y-2 text-sm leading-relaxed text-stone-600">
      <p>Chúng tôi dùng <b>số điện thoại, họ tên</b> và <b>lịch sử dịch vụ</b> của bạn để: đặt và nhắc lịch hẹn, theo dõi gói đã mua, liên hệ khi lịch thay đổi.</p>
      <p>Dữ liệu chỉ nhân viên được phân quyền xem; không bán, không chia sẻ cho bên khác (trừ khi pháp luật yêu cầu). Không gửi quảng cáo nếu bạn chưa đồng ý riêng.</p>
      <p>Thông tin <b>sức khỏe</b> (tình trạng da, răng, bệnh lý khi khám, trị liệu) là dữ liệu nhạy cảm: chỉ dùng khi bạn đồng ý riêng, và bạn có thể rút lại bất cứ lúc nào.</p>
      <p>Bạn có quyền xem, sửa thông tin, rút lại đồng ý và đóng tài khoản app ở mục Tài khoản. Lịch sử thanh toán được lưu theo quy định kế toán.</p>
    </div>
  )
}

function Login({ info, next, onSignedIn }) {
  const [step, setStep] = useState('phone')
  const [phone, setPhone] = useState('')
  const [code, setCode] = useState('')
  const [devCode, setDevCode] = useState('')
  const [signup, setSignup] = useState(null)
  const [name, setName] = useState('')
  const [consent, setConsent] = useState(false)
  const [health, setHealth] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function run(fn) {
    setBusy(true)
    setError('')
    try { await fn() } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  const done = (token) => { onSignedIn(token); window.location.replace(`#${next || '/'}`) }
  const sendCode = () => run(async () => {
    const res = await call(`/app/spa/${spaId()}/otp`, { method: 'POST', body: { phone } })
    setPhone(res.phone)
    setDevCode(res.dev_code || '')
    setCode('')
    setStep('code')
  })
  const verify = () => run(async () => {
    const res = await call(`/app/spa/${spaId()}/otp/verify`, { method: 'POST', body: { phone, code } })
    if (res.token) return done(res.token)
    setSignup(res.signup_token)
    setName(res.full_name || '')
    setStep('signup')
  })
  const finish = () => run(async () => {
    const res = await call('/app/signup', { method: 'POST', token: signup, body: { full_name: name, consent, health_consent: health } })
    done(res.token)
  })

  const heading = { phone: ['Đăng nhập', 'Nhập số điện thoại, chúng tôi gửi mã xác nhận qua SMS.'],
    code: ['Nhập mã xác nhận', `Mã 6 số đã gửi tới ${phone}.`],
    signup: ['Hoàn tất hồ sơ', 'Xác nhận họ tên và đồng ý điều khoản để bắt đầu.'] }[step]

  return (
    <div className="flex min-h-dvh flex-col">
      <div className="relative overflow-hidden bg-gradient-to-br from-teal-800 to-emerald-600 px-5 pb-14 pt-[max(env(safe-area-inset-top),1rem)] text-white">
        <BackButton light />
        <LotusArt className="pointer-events-none absolute -right-8 -top-4 h-44 w-44 opacity-20" />
        <p className="mt-8 text-sm text-teal-100">{info.name}</p>
        <h1 className="mt-1 text-[28px] font-bold">{heading[0]}</h1>
        <p className="mt-1 text-teal-50/90">{heading[1]}</p>
      </div>
      <div className="relative -mt-6 flex-1 rounded-t-[32px] bg-stone-50 px-5 pb-10 pt-8">
        <div className="mx-auto max-w-md">
          {step === 'phone' && (
            <form onSubmit={(e) => { e.preventDefault(); sendCode() }} className="space-y-4">
              <label className="block">
                <span className="mb-1.5 block text-sm font-medium text-stone-600">Số điện thoại</span>
                <input className={input} type="tel" inputMode="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="09xx xxx xxx" autoFocus />
              </label>
              <button className={primary} disabled={busy || phone.replace(/\D/g, '').length < 9}>{busy ? 'Đang gửi…' : 'Nhận mã qua SMS'}</button>
              <p className="flex items-center justify-center gap-1.5 pt-2 text-xs text-stone-500"><Icon d={I.shield} className="h-4 w-4" /> Không cần mật khẩu. Số của bạn được bảo mật.</p>
            </form>
          )}
          {step === 'code' && (
            <form onSubmit={(e) => { e.preventDefault(); verify() }} className="space-y-4">
              {devCode && <p className="rounded-2xl bg-amber-50 px-4 py-3 text-sm text-amber-800 ring-1 ring-amber-100">Bản thử nghiệm, chưa cài SMS: mã là <b>{devCode}</b></p>}
              <input className={`${input} py-4 text-center text-3xl font-bold tracking-[0.5em]`} inputMode="numeric" autoComplete="one-time-code" maxLength={6}
                     value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} autoFocus aria-label="Mã xác nhận" />
              <button className={primary} disabled={busy || code.length !== 6}>{busy ? 'Đang kiểm tra…' : 'Xác nhận'}</button>
              <div className="flex justify-between px-1 text-sm">
                <button type="button" className="text-stone-500" onClick={() => setStep('phone')}>Đổi số điện thoại</button>
                <button type="button" className="font-semibold text-teal-700" disabled={busy} onClick={sendCode}>Gửi lại mã</button>
              </div>
            </form>
          )}
          {step === 'signup' && (
            <form onSubmit={(e) => { e.preventDefault(); finish() }} className="space-y-4">
              <label className="block">
                <span className="mb-1.5 block text-sm font-medium text-stone-600">Họ tên</span>
                <input className={input} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" maxLength={200} />
              </label>
              <div className="max-h-52 overflow-y-auto rounded-3xl bg-white p-4 ring-1 ring-stone-200"><Policy /></div>
              <label className="flex gap-3 text-sm">
                <input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0 accent-teal-700" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                <span>Tôi đồng ý để cơ sở xử lý dữ liệu cá nhân như trên <span className="text-rose-600">(bắt buộc)</span></span>
              </label>
              <label className="flex gap-3 text-sm">
                <input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0 accent-teal-700" checked={health} onChange={(e) => setHealth(e.target.checked)} />
                <span>Tôi đồng ý để cơ sở lưu thông tin sức khỏe liên quan đến dịch vụ (không bắt buộc)</span>
              </label>
              <button className={primary} disabled={busy || !consent || !name.trim()}>{busy ? 'Đang tạo…' : 'Bắt đầu'}</button>
            </form>
          )}
          {error && <p className="mt-4 rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</p>}
        </div>
      </div>
    </div>
  )
}

function Bookings({ rows, info, onChange, onReload }) {
  const [cancelling, setCancelling] = useState(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [tab, setTab] = useState('upcoming')
  const tz = (id) => info.branches.find((b) => b.id === id)?.timezone || 'Asia/Ho_Chi_Minh'
  const phoneOf = (id) => info.branches.find((b) => b.id === id)?.phone
  const now = Date.now()
  const upcoming = rows.filter((b) => ['held', 'confirmed', 'checked_in'].includes(b.status) && Date.parse(b.end_at) > now)
    .sort((a, b) => Date.parse(a.start_at) - Date.parse(b.start_at))
  const past = rows.filter((b) => !upcoming.includes(b))
  const list = tab === 'upcoming' ? upcoming : past

  async function cancel() {
    setError('')
    try {
      await call(`/app/me/bookings/${cancelling.id}/cancel`, { method: 'POST', body: { reason: reason || null } })
      setCancelling(null)
      setReason('')
      onReload()
    } catch (e) { setError(errorText(e)) }
  }

  return (
    <div className="pb-28">
      <PageTitle title="Lịch hẹn" />
      <div className="mx-5 mt-2 flex rounded-2xl bg-stone-200/60 p-1 text-sm font-semibold">
        {[['upcoming', `Sắp tới (${upcoming.length})`], ['past', 'Đã qua']].map(([k, l]) => (
          <button key={k} type="button" onClick={() => setTab(k)} className={`flex-1 rounded-xl py-2.5 ${tab === k ? 'bg-white shadow-sm' : 'text-stone-500'}`}>{l}</button>
        ))}
      </div>
      <div className="mt-4 space-y-3 px-5">
        {list.length === 0 && (
          <div className="rounded-3xl bg-white p-8 text-center ring-1 ring-stone-200/70">
            <Icon d={I.calendar} className="mx-auto h-10 w-10 text-stone-300" stroke={1.5} />
            <p className="mt-3 text-stone-500">{tab === 'upcoming' ? 'Bạn chưa có lịch hẹn nào sắp tới.' : 'Chưa có lịch hẹn nào.'}</p>
            {tab === 'upcoming' && <button type="button" onClick={() => go('/')} className="mt-4 rounded-xl bg-teal-700 px-5 py-2.5 text-sm font-semibold text-white">Đặt lịch ngay</button>}
          </div>
        )}
        {list.map((b) => {
          const [label, cls] = STATUS[b.status] || [b.status, 'bg-stone-100']
          const group = groupOf(catalogCategory(b))
          const { Art } = group
          return (
            <div key={b.id} className="overflow-hidden rounded-3xl bg-white shadow-sm ring-1 ring-stone-200/70">
              <div className="flex gap-4 p-4">
                <div className={`grid h-14 w-14 shrink-0 place-items-center overflow-hidden rounded-2xl bg-gradient-to-br ${group.bg}`}><Art className="h-16 w-16" /></div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-semibold leading-snug">{b.service_name}</p>
                    <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${cls}`}>{label}</span>
                  </div>
                  <p className="mt-1 flex items-center gap-1.5 text-sm font-medium text-teal-700"><Icon d={I.clock} className="h-4 w-4" />{fmtDateTime(b.start_at, tz(b.branch_id))}</p>
                  <p className="mt-0.5 text-xs text-stone-500">{[b.staff_name && `Phụ trách: ${b.staff_name}`, info.branches.length > 1 && b.branch_name].filter(Boolean).join(' · ')}</p>
                </div>
              </div>
              {['held', 'confirmed'].includes(b.status) && (b.can_change ? (
                <div className="flex border-t border-stone-100 text-sm font-semibold">
                  <button type="button" onClick={() => onChange(b)} className="flex-1 py-3 text-stone-700">Đổi giờ</button>
                  <button type="button" onClick={() => setCancelling(b)} className="flex-1 border-l border-stone-100 py-3 text-rose-600">Hủy lịch</button>
                </div>
              ) : (
                <p className="border-t border-stone-100 px-4 py-3 text-xs text-stone-500">
                  Còn dưới {info.cancel_cutoff_hours} tiếng: muốn hủy hoặc đổi, vui lòng gọi
                  {phoneOf(b.branch_id) ? <> <a className="font-semibold text-teal-700" href={`tel:${phoneOf(b.branch_id)}`}>{phoneOf(b.branch_id)}</a></> : ' cơ sở'}.
                </p>
              ))}
            </div>
          )
        })}
      </div>
      {cancelling && (
        <Sheet title="Hủy lịch hẹn" onClose={() => setCancelling(null)}>
          <p className="text-stone-700">{cancelling.service_name}, {fmtDateTime(cancelling.start_at, tz(cancelling.branch_id))}</p>
          <input className={`${input} mt-4`} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={200} placeholder="Lý do (không bắt buộc)" />
          {error && <p className="mt-3 rounded-2xl bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</p>}
          <button type="button" onClick={cancel} className="mt-4 w-full rounded-2xl bg-rose-600 py-4 font-semibold text-white">Xác nhận hủy</button>
        </Sheet>
      )}
    </div>
  )
}

// Bookings carry the service, not its category: looked up from the catalogue loaded once.
let CATALOG = { services: [] }
const catalogCategory = (b) => CATALOG.services.find((s) => s.id === b.service_id)?.category

function MyPackages({ rows }) {
  return (
    <div className="pb-28">
      <PageTitle title="Gói của tôi" />
      <div className="mt-2 space-y-3 px-5">
        {rows.length === 0 && (
          <div className="rounded-3xl bg-white p-8 text-center ring-1 ring-stone-200/70">
            <Icon d={I.box} className="mx-auto h-10 w-10 text-stone-300" stroke={1.5} />
            <p className="mt-3 text-stone-500">Bạn chưa có gói nào. Xem các gói ưu đãi, mua tại quầy lễ tân.</p>
            <button type="button" onClick={() => go('/')} className="mt-4 rounded-xl bg-teal-700 px-5 py-2.5 text-sm font-semibold text-white">Xem gói ưu đãi</button>
          </div>
        )}
        {rows.map((p) => {
          const service = CATALOG.services.find((s) => s.id === p.service_id)
          const group = groupOf(service?.category)
          const { Art } = group
          const usable = p.left > 0 && !p.expired
          return (
            <div key={`${p.plan_id}-${p.service_id}`} className="overflow-hidden rounded-3xl bg-white shadow-sm ring-1 ring-stone-200/70">
              <div className={`relative h-20 bg-gradient-to-br ${group.bg} px-4 pt-3 text-white`}>
                <p className="relative z-10 max-w-[70%] text-sm font-semibold leading-snug">{p.title}</p>
                <Art className="absolute -right-2 -top-3 h-28 w-28" />
              </div>
              <div className="p-4">
                <div className="flex items-baseline justify-between gap-3">
                  <p className="font-semibold">{p.service_name}</p>
                  <p className="shrink-0 text-sm text-stone-500"><b className="text-2xl text-stone-900">{p.left}</b>/{p.total} buổi</p>
                </div>
                <div className="mt-3 flex gap-1">
                  {Array.from({ length: p.total }, (_, i) => (
                    <span key={i} className={`h-2 flex-1 rounded-full ${i < p.total - p.left ? 'bg-stone-200' : 'bg-teal-600'}`} />
                  ))}
                </div>
                <div className="mt-3 flex items-center justify-between gap-3">
                  <p className="text-xs text-stone-500">
                    {p.expired ? <span className="font-semibold text-rose-600">Đã hết hạn, liên hệ cơ sở để gia hạn</span>
                      : p.expires_on ? `Hạn dùng đến ${dayOf(p.expires_on)}` : 'Không giới hạn thời gian'}
                  </p>
                  {usable && service && (
                    <button type="button" onClick={() => go(`/service/${service.id}?book=1`)} className="shrink-0 rounded-xl bg-teal-700 px-4 py-2 text-sm font-semibold text-white">Đặt buổi</button>
                  )}
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function Account({ me, info, onChanged, onLogout }) {
  const [name, setName] = useState(me.full_name)
  const [email, setEmail] = useState(me.email || '')
  const [msg, setMsg] = useState('')
  const [closing, setClosing] = useState(false)
  const [showPolicy, setShowPolicy] = useState(false)

  async function save(body) {
    setMsg('')
    try { onChanged(await call('/app/me', { method: 'PATCH', body })); setMsg('Đã lưu') } catch (e) { setMsg(errorText(e)) }
  }
  async function post(path) {
    await call(path, { method: 'POST' }).catch(() => {})
    onLogout()
  }
  const row = 'flex w-full items-center justify-between px-4 py-4 text-left'

  return (
    <div className="pb-28">
      <div className="bg-gradient-to-br from-teal-800 to-emerald-600 px-5 pb-16 pt-[max(env(safe-area-inset-top),1.25rem)] text-white">
        <h1 className="text-[28px] font-bold">Tài khoản</h1>
        <div className="mt-5 flex items-center gap-4">
          <div className="grid h-16 w-16 place-items-center rounded-full bg-white/20 text-2xl font-bold">{me.full_name.trim().split(' ').pop()?.[0] || '?'}</div>
          <div>
            <p className="text-lg font-semibold">{me.full_name}</p>
            <p className="text-teal-100">{me.phone}</p>
          </div>
        </div>
      </div>
      <div className="relative -mt-8 space-y-4 px-5">
        <div className="space-y-3 rounded-3xl bg-white p-4 shadow-sm ring-1 ring-stone-200/70">
          <p className="font-semibold">Thông tin cá nhân</p>
          <input className={input} value={name} onChange={(e) => setName(e.target.value)} placeholder="Họ tên" />
          <input className={input} type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email (không bắt buộc)" />
          <button type="button" className={primary} onClick={() => save({ full_name: name, email })}>Lưu thay đổi</button>
          {msg && <p className="text-center text-sm text-stone-500">{msg}</p>}
        </div>
        <div className="rounded-3xl bg-white p-4 shadow-sm ring-1 ring-stone-200/70">
          <p className="mb-3 font-semibold">Quyền riêng tư</p>
          <label className="flex items-start gap-3 text-sm text-stone-600">
            <input type="checkbox" className="mt-0.5 h-5 w-5 shrink-0 accent-teal-700" checked={me.health_consent} onChange={(e) => save({ health_consent: e.target.checked })} />
            <span>Đồng ý để cơ sở lưu thông tin sức khỏe liên quan đến dịch vụ. Bỏ chọn để rút lại.</span>
          </label>
          <button type="button" className="mt-3 text-sm font-semibold text-teal-700" onClick={() => setShowPolicy(true)}>Xem chính sách dữ liệu cá nhân</button>
        </div>
        <div className="divide-y divide-stone-100 overflow-hidden rounded-3xl bg-white shadow-sm ring-1 ring-stone-200/70">
          {info.branches.find((b) => b.phone) && (
            <a className={row} href={`tel:${info.branches.find((b) => b.phone).phone}`}><span>Gọi cho cơ sở</span><Icon d={I.phone} className="h-5 w-5 text-teal-700" /></a>
          )}
          <button type="button" className={row} onClick={onLogout}><span>Đăng xuất</span><Icon d={I.chevron} className="h-5 w-5 text-stone-300" /></button>
          <button type="button" className={row} onClick={() => post('/app/me/logout-all')}><span>Đăng xuất trên mọi thiết bị</span><Icon d={I.chevron} className="h-5 w-5 text-stone-300" /></button>
          <button type="button" className={`${row} text-rose-600`} onClick={() => setClosing(true)}><span>Đóng tài khoản app</span><Icon d={I.chevron} className="h-5 w-5 text-rose-200" /></button>
        </div>
        <p className="pb-2 text-center text-xs text-stone-400">{info.name}</p>
      </div>
      {showPolicy && <Sheet title="Chính sách dữ liệu cá nhân" onClose={() => setShowPolicy(false)}><Policy /></Sheet>}
      {closing && (
        <Sheet title="Đóng tài khoản app?" onClose={() => setClosing(false)}>
          <p className="text-sm leading-relaxed text-stone-600">Bạn sẽ rút lại đồng ý xử lý dữ liệu và đăng xuất trên mọi thiết bị. Lịch hẹn đã đặt vẫn giữ nguyên (hãy hủy trước nếu không đến).
            Lịch sử thanh toán được lưu theo quy định kế toán; muốn xóa toàn bộ dữ liệu, hãy liên hệ cơ sở.</p>
          <button type="button" className="mt-4 w-full rounded-2xl bg-rose-600 py-4 font-semibold text-white" onClick={() => post('/app/me/close')}>Đóng tài khoản</button>
        </Sheet>
      )}
    </div>
  )
}

// ------------------------------------------------------------------ app

export default function CustomerApp() {
  const { parts, query } = useRoute()
  const [info, setInfo] = useState(null)
  const [fatal, setFatal] = useState('')
  const [token, setTok] = useState(getToken())
  const [me, setMe] = useState(null)
  const [catalog, setCatalog] = useState(null)
  const [packages, setPackages] = useState([])
  const [bookings, setBookings] = useState([])
  const [sheet, setSheet] = useState(null)
  const [toast, setToast] = useState('')
  const [welcomed, setWelcomed] = useState(Boolean(localStorage.getItem(WELCOMED)))

  useEffect(() => {
    if (!spaId()) { setFatal('Hãy mở app bằng đường link hoặc mã QR cơ sở gửi cho bạn.'); return undefined }
    call(`/app/spa/${spaId()}`).then(setInfo).catch((e) => setFatal(errorText(e)))
    call(`/app/spa/${spaId()}/catalog`).then((c) => { CATALOG = c; setCatalog(c) }).catch((e) => setFatal(errorText(e)))
    const out = () => { setTok(null); setMe(null) }
    window.addEventListener('app:logout', out)
    return () => window.removeEventListener('app:logout', out)
  }, [])

  const reload = useCallback(() => Promise.all([
    call('/app/me').then(setMe),
    call('/app/me/packages').then(setPackages),
    call('/app/me/bookings').then(setBookings),
  ]).catch(() => {}), [])

  useEffect(() => {
    if (token && info) reload()
    if (!token) { setMe(null); setPackages([]); setBookings([]) }
  }, [token, info, reload])

  function logout() {
    clearToken()
    setTok(null)
    go('/')
  }
  function flash(text) {
    setToast(text)
    setTimeout(() => setToast(''), 3000)
  }

  if (fatal) {
    return (
      <div className="mx-auto max-w-md px-8 pt-32 text-center text-stone-600">
        <LotusArt className="mx-auto h-20 w-20" color="#0f766e" />
        <p className="mt-6">{fatal}</p>
      </div>
    )
  }
  if (!info || !catalog || (token && !me)) {
    return (
      <div className="grid min-h-dvh place-items-center bg-gradient-to-b from-teal-800 to-emerald-600">
        <LotusArt className="h-20 w-20 animate-pulse" />
      </div>
    )
  }

  const groups = GROUPS.filter((g) => catalog.services.some((s) => g.cats.includes(s.category))
    || catalog.packages.some((p) => packageGroup(p, catalog.services).key === g.key))
  const [page, id] = parts
  const here = parts.join('/')
  const needsLogin = ['bookings', 'mine', 'account'].includes(page)

  let screen
  let nav = null
  if (!page && !welcomed) {
    screen = <Welcome info={info} groups={groups} onDone={() => setWelcomed(true)} />
  } else if (page === 'login' || (needsLogin && !token)) {
    screen = <Login info={info} next={query.get('next') || (needsLogin ? `/${page}` : '/')} onSignedIn={(t) => { setToken(t); setTok(t) }} />
  } else if (page === 'group') {
    const group = GROUPS.find((g) => g.key === id)
    screen = group ? <GroupScreen group={group} catalog={catalog} packages={packages} /> : null
  } else if (page === 'service') {
    const service = catalog.services.find((s) => s.id === id)
    screen = service ? <ServiceScreen key={id} service={service} catalog={catalog} packages={packages} me={me} autoBook={query.get('book') === '1'}
                                      onBook={(s) => setSheet({ service: s, here })} /> : null
  } else if (page === 'package') {
    const pkg = catalog.packages.find((p) => p.id === id)
    screen = pkg ? <PackageScreen pkg={pkg} catalog={catalog} packages={packages} info={info} /> : null
  } else if (page === 'bookings') {
    screen = <Bookings rows={bookings} info={info} onReload={reload} onChange={(b) => setSheet({ booking: b, here })} />
    nav = '/bookings'
  } else if (page === 'mine') {
    screen = <MyPackages rows={packages} />
    nav = '/mine'
  } else if (page === 'account') {
    screen = <Account me={me} info={info} onChanged={setMe} onLogout={logout} />
    nav = '/account'
  } else {
    screen = <Home info={info} catalog={catalog} groups={groups} me={me} packages={packages} bookings={bookings} />
    nav = '/'
  }
  if (!screen) {
    screen = (
      <div className="px-8 pt-32 text-center text-stone-500">
        <p>Không tìm thấy nội dung này.</p>
        <button type="button" onClick={() => go('/')} className="mt-4 font-semibold text-teal-700">Về trang chủ</button>
      </div>
    )
  }

  return (
    <div className="mx-auto min-h-dvh max-w-md bg-stone-50">
      {screen}
      {nav && <BottomNav active={nav} />}
      {sheet && sheet.here === here && (
        <BookSheet info={info} service={sheet.service} booking={sheet.booking} packages={packages} cutoff={info.cancel_cutoff_hours}
                   onClose={() => setSheet(null)}
                   onDone={() => {
                     const moved = Boolean(sheet.booking)
                     setSheet(null)
                     reload()
                     go('/bookings')
                     flash(moved ? 'Đã đổi giờ hẹn' : 'Đặt lịch thành công, hẹn gặp bạn!')
                   }} />
      )}
      {toast && (
        <div className="fixed inset-x-0 top-[max(env(safe-area-inset-top),1.5rem)] z-50 mx-auto flex w-fit items-center gap-2 rounded-full bg-stone-900 px-5 py-3 text-sm font-medium text-white shadow-xl">
          <Icon d={I.check} className="h-4 w-4 text-teal-300" stroke={3} />{toast}
        </div>
      )}
    </div>
  )
}
