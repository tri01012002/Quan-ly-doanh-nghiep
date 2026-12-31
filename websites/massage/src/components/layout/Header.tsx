"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BookingModal } from "@/components/booking/BookingModal";
import { MobileMenu } from "@/components/layout/MobileMenu";
import { SearchDialog } from "@/components/layout/SearchDialog";
import {
  BOOKING_BUTTON_LABELS,
  getDesktopNavLinks,
  getMobileNavLinks,
  SITE_LOGO_LIGHT_URL,
  SITE_MAP_URL,
  TOPBAR_BY_LANG,
} from "@/data/site-config";
import { getServiceSubmenuNav } from "@/data/services";
import { cn } from "@/lib/cn";
import {
  buildPublicHref,
  LANG_FLAG_CLASS,
  LANG_LABELS,
  stripLangPrefix,
  SUPPORTED_LANGS,
  t,
  viEn,
} from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

function FlagBadge({ lang, className }: { lang: LangCode; className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "fi fis shrink-0 overflow-hidden rounded-[3px] shadow-[inset_0_0_0_1px_rgba(15,23,42,0.08)]",
        LANG_FLAG_CLASS[lang],
        className || "h-4 w-4"
      )}
    />
  );
}

export function Header({ lang }: { lang: LangCode }) {
  const pathname = usePathname() || "/";
  const router = useRouter();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [mobileQuery, setMobileQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [bookingOpen, setBookingOpen] = useState(false);
  const [isScrolled, setIsScrolled] = useState(false);
  const [requestedServiceId, setRequestedServiceId] = useState<number | null>(null);
  const [requestedOptionId, setRequestedOptionId] = useState<number | null>(null);

  useEffect(() => {
    const onScroll = () => setIsScrolled(window.scrollY > 32);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const topBar = TOPBAR_BY_LANG[lang] ?? TOPBAR_BY_LANG.en;
  const bookingLabels = BOOKING_BUTTON_LABELS[lang] ?? BOOKING_BUTTON_LABELS.en;
  const serviceSubmenu = useMemo(() => getServiceSubmenuNav(lang), [lang]);
  const desktopLinks = useMemo(
    () => getDesktopNavLinks(lang, serviceSubmenu),
    [lang, serviceSubmenu]
  );
  const mobileQuickLinks = useMemo(() => getMobileNavLinks(lang), [lang]);

  // Broadcast mobile menu state so FloatingContactDock hides cleanly
  useEffect(() => {
    document.body.style.overflow = mobileMenuOpen ? "hidden" : "";
    window.dispatchEvent(
      new CustomEvent("danama:mobile-menu-state", { detail: { open: mobileMenuOpen } })
    );
    return () => {
      document.body.style.overflow = "";
    };
  }, [mobileMenuOpen]);

  // Listen for global "public-booking-open" trigger from any page CTA
  const openBooking = useCallback((serviceId?: number, optionId?: number) => {
    setRequestedServiceId(typeof serviceId === "number" ? serviceId : null);
    setRequestedOptionId(typeof optionId === "number" ? optionId : null);
    setBookingOpen(true);
  }, []);

  useEffect(() => {
    const handler = (e: Event) => {
      const detail = (e as CustomEvent<{ serviceId?: number; optionId?: number }>).detail;
      openBooking(detail?.serviceId, detail?.optionId);
    };
    window.addEventListener("public-booking-open", handler);
    return () => window.removeEventListener("public-booking-open", handler);
  }, [openBooking]);

  // Compute current route rest for language switcher
  const { rest: currentRouteRest } = useMemo(() => stripLangPrefix(pathname), [pathname]);
  const buildLangSwitcherHref = useCallback(
    (targetLang: LangCode) => buildPublicHref(targetLang, currentRouteRest),
    [currentRouteRest]
  );

  const normalizedPath = pathname.replace(/\/+$/, "") || "/";
  const homeHref = buildPublicHref(lang, "");
  const isHome =
    normalizedPath === "/" ||
    normalizedPath === homeHref ||
    normalizedPath === `/${lang}`;

  const isActive = useCallback(
    (href: string) => {
      const cleanHref = href.replace(/\/+$/, "") || "/";
      if (cleanHref === "/" || cleanHref === homeHref) {
        return isHome;
      }
      return normalizedPath === cleanHref || normalizedPath.startsWith(`${cleanHref}/`);
    },
    [normalizedPath, homeHref, isHome]
  );

  const filteredMobileLinks = useMemo(() => {
    const q = mobileQuery.trim().toLowerCase();
    if (!q) return desktopLinks;
    return desktopLinks
      .map((item) => {
        const hitSelf =
          item.label.toLowerCase().includes(q) || item.href.toLowerCase().includes(q);
        const hitChildren = item.children?.filter(
          (c) => c.label.toLowerCase().includes(q) || c.href.toLowerCase().includes(q)
        );
        if (hitSelf) return item;
        if (hitChildren && hitChildren.length) return { ...item, children: hitChildren };
        return null;
      })
      .filter((x): x is NonNullable<typeof x> => x !== null);
  }, [desktopLinks, mobileQuery]);

  const navLinkClass = (active: boolean) =>
    cn(
      "relative transition-colors duration-300",
      "after:absolute after:-bottom-2 after:left-0 after:h-0.5 after:w-full after:origin-left after:scale-x-0 after:rounded-full after:bg-[var(--dn-clay-200)] after:shadow-[0_0_12px_rgba(215, 194, 192,0.55)] after:transition-transform after:duration-300",
      active
        ? "text-[color:var(--dn-clay-200)] after:scale-x-100"
        : "text-[color:var(--dn-ivory)]/85 hover:text-[color:var(--dn-clay-200)] hover:after:scale-x-100"
    );

  return (
    <>
    <header
      className={cn(
        mobileMenuOpen ? "z-[220]" : "z-[70]",
        "sticky top-0 bg-[var(--dn-cocoa-950)] md:bg-transparent pointer-events-none pt-[calc(env(safe-area-inset-top)+12px)] transition-all duration-300 md:py-0 md:pt-0",
        isHome ? "md:-mb-[126px]" : "pb-2.5 md:pb-3"
      )}
    >
      {/* Desktop Top Info Bar */}
      <div
        className={cn(
          "pointer-events-auto hidden text-[13px] leading-5 text-[color:var(--dn-ivory)] transition-all duration-300 md:block xl:text-[14px]",
          isHome && !isScrolled
            ? "border-b border-[var(--dn-clay-200)]/15 bg-[var(--dn-cocoa-950)]/62 backdrop-blur-sm"
            : "border-b border-[var(--dn-clay-200)]/20 bg-[var(--dn-cocoa-950)]/94 shadow-[0_6px_20px_rgba(27, 61, 46,0.18)] backdrop-blur-md"
        )}
      >
        <div className="mx-auto flex w-full max-w-7xl items-center justify-between gap-4 overflow-hidden px-4 py-2.5 xl:gap-6 lg:px-8 xl:px-10">
          <div className="flex items-center gap-2 min-w-0">
            <svg
              viewBox="0 0 24 24"
              className="h-5 w-5 shrink-0 text-[color:var(--dn-clay-200)]"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M12 21s-7-6.5-7-11a7 7 0 0 1 14 0c0 4.5-7 11-7 11z" />
              <circle cx="12" cy="10" r="2.5" />
            </svg>
            <a href={SITE_MAP_URL} target="_blank" rel="noopener noreferrer" className="truncate font-medium transition hover:text-[color:var(--dn-clay-200)]">
              {topBar.address}
            </a>
          </div>

          <div className="flex shrink-0 items-center gap-2 whitespace-nowrap">
            <svg
              viewBox="0 0 24 24"
              className="h-5 w-5 shrink-0 text-[color:var(--dn-clay-200)]"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <circle cx="12" cy="12" r="8" />
              <path d="M12 8v5l3 2" />
            </svg>
            <span className="truncate font-medium">{viEn(lang, "Giờ mở cửa:", "Working hours:")} {topBar.hours}</span>
          </div>

          <a href={`tel:${topBar.phonePrimary.replace(/\s+/g, "")}`} className="flex shrink-0 items-center gap-2 font-medium transition hover:text-[color:var(--dn-clay-200)]">
            <svg
              viewBox="0 0 24 24"
              className="h-5 w-5 shrink-0 text-[color:var(--dn-clay-200)]"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.9 19.9 0 0 1-8.6-3.1 19.4 19.4 0 0 1-6-6A19.9 19.9 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7 13 13 0 0 0 .7 2.8 2 2 0 0 1-.5 2.1l-1.2 1.2a16 16 0 0 0 6 6l1.2-1.2a2 2 0 0 1 2.1-.5 13 13 0 0 0 2.8.7 2 2 0 0 1 1.7 2z" />
            </svg>
            <span className="truncate">{topBar.phonePrimary}</span>
          </a>

          {topBar.phoneSecondary && (
            <a href={`tel:${topBar.phoneSecondary.replace(/\s+/g, "")}`} className="flex shrink-0 items-center gap-2 font-medium transition hover:text-[color:var(--dn-clay-200)]">
              <svg
                viewBox="0 0 24 24"
                className="h-5 w-5 shrink-0 text-[color:var(--dn-clay-200)]"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.9 19.9 0 0 1-8.6-3.1 19.4 19.4 0 0 1-6-6A19.9 19.9 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7 13 13 0 0 0 .7 2.8 2 2 0 0 1-.5 2.1l-1.2 1.2a16 16 0 0 0 6 6l1.2-1.2a2 2 0 0 1 2.1-.5 13 13 0 0 0 2.8.7 2 2 0 0 1 1.7 2z" />
              </svg>
              <span className="truncate">{topBar.phoneSecondary}</span>
            </a>
          )}

          {/* 6 Language Flag Switchers */}
          <div className="flex shrink-0 items-center gap-1.5 whitespace-nowrap pl-1">
            {SUPPORTED_LANGS.map((code) => (
              <Link
                key={code}
                href={buildLangSwitcherHref(code)}
                aria-label={`Switch language to ${LANG_LABELS[code]}`}
                title={LANG_LABELS[code]}
                className={cn(
                  "flex h-8 w-8 items-center justify-center rounded-full border transition",
                  code === lang
                    ? "border-[var(--dn-clay-200)] bg-[var(--dn-clay-200)]/25 text-white"
                    : "border-[var(--dn-clay-200)]/40 text-white/80 hover:border-[var(--dn-clay-200)] hover:bg-[var(--dn-clay-200)]/15 hover:text-white"
                )}
              >
                <FlagBadge lang={code} className="h-[18px] w-[18px]" />
              </Link>
            ))}
          </div>
        </div>
      </div>

      {/* Main Forest Green Pill Navigation Bar */}
      <div className="mx-auto flex w-full max-w-7xl items-center justify-between px-4 sm:px-6 md:mt-2 lg:px-10">
        <div className="pointer-events-auto relative flex flex-1 items-center justify-between gap-6 rounded-full border border-[var(--dn-clay-200)]/28 bg-[var(--dn-cocoa-950)]/95 px-4 py-2 shadow-[0_18px_42px_rgba(27, 61, 46,0.44)] backdrop-blur-xl md:static md:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="flex h-10 w-10 items-center justify-center rounded-full border border-[var(--dn-clay-200)]/32 bg-[var(--dn-cocoa-900)] text-[color:var(--dn-ivory)] lg:hidden"
              aria-label="Open menu"
            >
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M4 6h16M4 12h16M4 18h10" />
              </svg>
            </button>

            <Link
              href={homeHref}
              className="absolute left-1/2 flex -translate-x-1/2 items-center gap-3 md:static md:translate-x-0"
            >
              <img
                src={SITE_LOGO_LIGHT_URL}
                alt="Danama Spa"
                width={170}
                height={52}
                className="h-10 w-auto object-contain md:h-11"
              />
            </Link>
          </div>

          {/* Desktop Navigation Links */}
          <nav className="hidden items-center gap-5 whitespace-nowrap text-[14px] font-medium text-[color:var(--dn-ivory)] lg:flex xl:gap-8 xl:text-[15px]">
            {desktopLinks.map((item) => {
              if (!item.children?.length) {
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={isActive(item.href) ? "page" : undefined}
                    className={navLinkClass(isActive(item.href))}
                  >
                    {item.label}
                  </Link>
                );
              }
              return (
                <div key={item.href} className="group/nav relative">
                  <Link
                    href={item.href}
                    aria-current={isActive(item.href) ? "page" : undefined}
                    aria-haspopup="menu"
                    className={cn(navLinkClass(isActive(item.href)), "flex items-center gap-1.5")}
                  >
                    <span>{item.label}</span>
                    <svg
                      viewBox="0 0 24 24"
                      className="h-4 w-4 transition-transform duration-200 group-hover/nav:rotate-180"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    >
                      <path d="m6 9 6 6 6-6" />
                    </svg>
                  </Link>
                  <div className="absolute left-0 top-full h-4 w-full" aria-hidden="true" />
                  <div
                    role="menu"
                    aria-label={item.label}
                    className="pointer-events-none absolute left-1/2 top-full z-40 w-80 whitespace-normal -translate-x-1/2 pt-4 opacity-0 transition duration-200 group-hover/nav:pointer-events-auto group-hover/nav:opacity-100 group-focus-within/nav:pointer-events-auto group-focus-within/nav:opacity-100"
                  >
                    <div className="max-h-[70vh] overflow-y-auto rounded-[26px] border border-[var(--dn-stone)] bg-[var(--dn-paper)]/98 p-2 shadow-[0_24px_60px_rgba(27, 61, 46,0.28)] backdrop-blur-xl">
                      <div className="rounded-[22px] border border-[var(--dn-stone)] bg-[linear-gradient(180deg,var(--dn-paper),var(--dn-ivory))] p-2">
                        <Link
                          href={item.href}
                          role="menuitem"
                          className="mb-1 flex items-center justify-between rounded-2xl px-4 py-3 text-sm font-semibold text-[color:var(--dn-cocoa-950)] transition hover:bg-[var(--dn-clay-200)]/30"
                        >
                          <span>{item.label}</span>
                          <span className="text-xs uppercase tracking-[0.22em] text-[color:var(--dn-clay-600)]">
                            Menu
                          </span>
                        </Link>
                        <div className="h-px bg-[var(--dn-stone)]" />
                        <div className="mt-1 flex flex-col gap-0.5">
                          {item.children.map((child) => (
                            <Link
                              key={`${item.href}-${child.href}`}
                              href={child.href}
                              role="menuitem"
                              className={cn(
                                "rounded-2xl px-4 py-2.5 text-sm font-semibold text-[color:var(--dn-cocoa-800)] transition",
                                isActive(child.href)
                                  ? "bg-[var(--dn-cocoa-950)] text-[color:var(--dn-ivory)]"
                                  : "hover:bg-[var(--dn-linen)] hover:text-[color:var(--dn-cocoa-950)]"
                              )}
                            >
                              {child.label}
                            </Link>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </nav>

          {/* Right Action Controls */}
          <div className="flex items-center gap-3">
            {/* Mobile language selector */}
            <div className="relative flex h-10 w-10 items-center justify-center rounded-full border border-[var(--dn-clay-200)]/35 bg-[var(--dn-cocoa-900)] focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-[var(--dn-clay-200)] md:hidden">
              <FlagBadge lang={lang} className="h-5 w-5" />
              {/* The phone's own list opens over the flag. 16px or more: smaller text makes an iPhone zoom in. */}
              <select
                aria-label="Switch language"
                value={lang}
                onChange={(e) => {
                  const target = e.target.value as LangCode;
                  router.push(buildLangSwitcherHref(target));
                }}
                className="absolute inset-0 h-full w-full cursor-pointer appearance-none text-base opacity-0"
              >
                {SUPPORTED_LANGS.map((code) => (
                  <option key={code} value={code}>
                    {LANG_LABELS[code]}
                  </option>
                ))}
              </select>
            </div>

            {/* Desktop Search Button */}
            <button
              type="button"
              onClick={() => setSearchOpen(true)}
              aria-label={t(lang, "nav.search.title")}
              className="hidden h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-[var(--dn-clay-200)]/38 bg-[var(--dn-cocoa-900)]/75 text-[color:var(--dn-clay-200)] transition hover:border-[var(--dn-clay-200)] hover:bg-[var(--dn-clay-200)] hover:text-[color:var(--dn-cocoa-950)] md:inline-flex"
            >
              <svg
                viewBox="0 0 24 24"
                className="h-5 w-5"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                <circle cx="11" cy="11" r="7" />
                <path d="M21 21l-3.5-3.5" />
              </svg>
            </button>

            {/* Desktop Booking CTA — Signature Blush Mauve Pill on Forest Green */}
            <button
              type="button"
              data-testid="header-booking-open-desktop"
              onClick={() => openBooking()}
              className="hidden h-11 shrink-0 cursor-pointer items-center justify-center whitespace-nowrap rounded-full bg-[linear-gradient(135deg,var(--dn-blush),var(--dn-clay-300))] px-5 text-sm xl:px-7 font-bold text-[color:var(--dn-cocoa-950)] shadow-[0_14px_32px_rgba(0,0,0,0.3)] transition hover:brightness-105 md:inline-flex"
            >
              {bookingLabels.desktop}
            </button>
          </div>
        </div>
      </div>

      {/* Mobile Sub-Pill Navigation Bar */}
      <div className="pointer-events-auto mx-auto mt-2.5 flex w-[calc(100%-1rem)] max-w-3xl items-center gap-1.5 overflow-hidden rounded-full border border-[var(--dn-clay-200)]/30 bg-[var(--dn-cocoa-950)]/90 px-1.5 py-1.5 text-[color:var(--dn-ivory)] shadow-[0_10px_30px_rgba(0,0,0,0.22)] backdrop-blur-md md:hidden">
        <Link
          href={homeHref}
          aria-label="Home"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--dn-clay-200)]/15 text-[color:var(--dn-clay-200)]"
        >
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M3 10.5 12 3l9 7.5V21a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1v-10.5z" />
          </svg>
        </Link>
        <div className="flex min-w-0 flex-1 items-center gap-1">
          {mobileQuickLinks.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "min-w-0 flex-auto truncate rounded-full px-1 py-1 text-center text-[12px] min-[390px]:text-[13px] font-semibold text-[color:var(--dn-ivory)] transition",
                isActive(item.href)
                  ? "bg-[var(--dn-clay-200)]/20 text-[color:var(--dn-clay-200)] shadow-[inset_0_0_0_1px_rgba(215, 194, 192,0.45)]"
                  : "hover:bg-white/10"
              )}
            >
              {item.label}
            </Link>
          ))}
        </div>
        <button
          type="button"
          data-testid="header-booking-open-mobile"
          onClick={() => openBooking()}
          className="h-9 shrink-0 cursor-pointer rounded-full bg-[linear-gradient(135deg,var(--dn-blush),var(--dn-clay-300))] px-3.5 text-[12.5px] font-bold text-[color:var(--dn-cocoa-950)] shadow-[0_10px_24px_rgba(0,0,0,0.28)]"
        >
          {bookingLabels.mobile}
        </button>
      </div>
    </header>

    {/* Overlays (outside <header> so backdrop-blur never traps fixed positioning) */}
    <MobileMenu
      lang={lang}
      isOpen={mobileMenuOpen}
      onClose={() => setMobileMenuOpen(false)}
      links={filteredMobileLinks}
      isActive={isActive}
      query={mobileQuery}
      setQuery={setMobileQuery}
    />
    <SearchDialog open={searchOpen} onOpenChange={setSearchOpen} lang={lang} />
    <BookingModal
      lang={lang}
      open={bookingOpen}
      onOpenChange={setBookingOpen}
      requestedServiceId={requestedServiceId}
      requestedOptionId={requestedOptionId}
    />
    </>
  );
}
