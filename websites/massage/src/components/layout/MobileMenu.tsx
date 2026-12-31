"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { cn } from "@/lib/cn";
import { viEn } from "@/lib/i18n";
import type { LangCode, NavItem } from "@/types/spa";

interface MobileMenuProps {
  lang: LangCode;
  isOpen: boolean;
  onClose: () => void;
  links: NavItem[];
  isActive: (href: string) => boolean;
  query: string;
  setQuery: (val: string) => void;
}

export function MobileMenu({
  lang,
  isOpen,
  onClose,
  links,
  isActive,
  query,
  setQuery,
}: MobileMenuProps) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (!isOpen) {
      setExpanded({});
    }
  }, [isOpen]);

  const allServicesLabel = viEn(lang, "Tất cả dịch vụ", "All services");
  const emptyLabel = viEn(lang, "Không có kết quả.", "No results.");
  const searchPlaceholder = viEn(lang, "Tìm kiếm menu...", "Search menu...");

  return (
    <>
      <div
        className={cn(
          "fixed inset-0 z-[230] bg-black/72 backdrop-blur-[2px] transition-opacity duration-300 lg:hidden",
          isOpen ? "pointer-events-auto opacity-100" : "pointer-events-none opacity-0"
        )}
        aria-hidden={!isOpen}
        onClick={onClose}
      />
      <aside
        className={cn(
          "fixed left-0 top-0 z-[240] h-screen w-72 max-w-[82vw] overflow-y-auto overscroll-contain bg-[var(--dn-ivory)] pb-10 shadow-[0_30px_80px_rgba(27, 61, 46,0.4)] transition-transform duration-500 [transition-timing-function:cubic-bezier(0.16,1,0.3,1)] lg:hidden",
          isOpen ? "translate-x-0" : "-translate-x-full"
        )}
        aria-hidden={!isOpen}
      >
        <div className="flex items-center justify-between border-b border-[var(--dn-stone)] bg-[var(--dn-cocoa-950)] px-5 py-4">
          <img
            src="/images/brand/logo-danama-light.png"
            alt="Danama"
            width={115}
            height={36}
            className="h-8 w-auto object-contain"
          />
          <button
            type="button"
            onClick={onClose}
            className="flex h-9 w-9 items-center justify-center rounded-full border border-[var(--dn-clay-200)]/35 bg-[var(--dn-cocoa-900)] text-[color:var(--dn-clay-200)]"
            aria-label="Close menu"
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M18 6L6 18M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="px-5 py-4">
          <div className="relative">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-black/40">
              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="11" cy="11" r="7" />
                <path d="M20 20l-3.5-3.5" />
              </svg>
            </span>
            <input
              type="text"
              placeholder={searchPlaceholder}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="h-11 w-full rounded-full border border-black/10 bg-white pl-9 pr-3 text-base font-medium text-black/75 placeholder:text-black/40 shadow-[0_10px_30px_rgba(0,0,0,0.08)] outline-none"
            />
          </div>

          <nav className="mt-5 flex flex-col gap-3">
            {links.map((item) => {
              const hasChildren = Array.isArray(item.children) && item.children.length > 0;
              const open = hasChildren && Boolean(expanded[item.href]);
              if (hasChildren) {
                return (
                  <div key={item.href} className="rounded-2xl border border-black/10 bg-white/60 p-2">
                    <button
                      type="button"
                      onClick={() =>
                        setExpanded((prev) => ({ ...prev, [item.href]: !open }))
                      }
                      className={cn(
                        "flex w-full items-center justify-between rounded-full px-3 py-2 text-left text-sm font-semibold transition",
                        isActive(item.href)
                          ? "bg-[linear-gradient(135deg,var(--dn-blush),var(--dn-clay-300))] text-[color:var(--dn-cocoa-950)] font-bold shadow-[0_12px_28px_rgba(27, 61, 46,0.28)]"
                          : "text-black/80 hover:text-black"
                      )}
                      aria-expanded={open}
                    >
                      <span>{item.label}</span>
                      <svg
                        viewBox="0 0 24 24"
                        className={cn("h-4 w-4 transition-transform", open ? "rotate-180" : "rotate-0")}
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="2"
                      >
                        <path d="m6 9 6 6 6-6" />
                      </svg>
                    </button>
                    {open && (
                      <div className="mt-2 flex flex-col gap-1 border-l border-black/10 pl-3">
                        <Link
                          href={item.href}
                          onClick={onClose}
                          className="rounded-lg px-2 py-1.5 text-xs font-semibold text-black/70 hover:bg-black/5 hover:text-black"
                        >
                          {allServicesLabel}
                        </Link>
                        {item.children?.map((child) => (
                          <Link
                            key={`${item.href}-${child.href}`}
                            href={child.href}
                            onClick={onClose}
                            className="rounded-lg px-2 py-1.5 text-xs font-semibold text-black/65 hover:bg-black/5 hover:text-black"
                          >
                            {child.label}
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                );
              }

              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onClose}
                  className={cn(
                    "rounded-full px-4 py-3 text-sm font-semibold transition",
                    isActive(item.href)
                      ? "bg-[linear-gradient(135deg,var(--dn-blush),var(--dn-clay-300))] text-[color:var(--dn-cocoa-950)] font-bold shadow-[0_12px_28px_rgba(27, 61, 46,0.28)]"
                      : "text-black/70 hover:text-black"
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
            {links.length === 0 && (
              <p className="text-sm text-black/50">{emptyLabel}</p>
            )}
          </nav>
        </div>
      </aside>
    </>
  );
}
