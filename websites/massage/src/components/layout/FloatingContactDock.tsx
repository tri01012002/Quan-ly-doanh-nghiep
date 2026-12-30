"use client";

import React, { useEffect, useState } from "react";
import { ChannelBadgeIcon } from "@/components/ui/Icon";
import { getContactChannels } from "@/data/site-config";
import type { LangCode } from "@/types/spa";

const CONTACT_WORD: Record<LangCode, string> = {
  vi: "Liên hệ",
  en: "Contact",
  ko: "문의",
  zh: "聯絡",
  ja: "お問い合わせ",
  ru: "Связаться",
};

export function FloatingContactDock({ lang }: { lang: LangCode }) {
  const [isOpen, setIsOpen] = useState(true);
  const [hiddenByMobileMenu, setHiddenByMobileMenu] = useState(false);

  const items = getContactChannels(lang);

  useEffect(() => {
    if (window.matchMedia("(max-width: 767px)").matches) setIsOpen(false);
  }, []);

  useEffect(() => {
    const onMenuState = (e: Event) => {
      const custom = e as CustomEvent<{ open?: boolean }>;
      setHiddenByMobileMenu(Boolean(custom.detail?.open));
    };
    window.addEventListener("danama:mobile-menu-state", onMenuState);
    return () => window.removeEventListener("danama:mobile-menu-state", onMenuState);
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setIsOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen]);

  if (hiddenByMobileMenu) return null;

  const label = CONTACT_WORD[lang] ?? "Contact";

  return (
    <aside
      className={`pd-dock${isOpen ? "" : " is-closed"}`}
      aria-label={label}
    >
      <ul className="pd-dock-list" id="pd-dock-list" aria-hidden={!isOpen}>
        {items.map((item, idx) => {
          const isExternal = item.href.startsWith("http");
          return (
            <li
              key={item.key}
              style={{ "--i": idx } as React.CSSProperties}
            >
              <a
                href={item.href}
                data-tip={item.label}
                aria-label={item.label}
                data-ga4-contact-channel={item.label}
                target={isExternal ? "_blank" : undefined}
                rel={isExternal ? "noopener noreferrer nofollow" : undefined}
                tabIndex={isOpen ? undefined : -1}
              >
                <ChannelBadgeIcon channel={item.key} size={44} />
              </a>
            </li>
          );
        })}
      </ul>
      <button
        type="button"
        className="pd-dock-toggle"
        aria-expanded={isOpen}
        aria-controls="pd-dock-list"
        aria-label={label}
        onClick={() => setIsOpen((v) => !v)}
      >
        <svg className="pd-dt-close" viewBox="0 0 24 24" aria-hidden="true">
          <path d="m6 9 6 6 6-6" />
        </svg>
        <svg className="pd-dt-open" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 9 9 0 0 1-3.8-.8L3 20.5l1.4-4.6A8 8 0 0 1 3 11.5 8.6 8.6 0 0 1 12 3a8.6 8.6 0 0 1 9 8.5Z" />
        </svg>
        <span className="pd-dt-lbl">{label}</span>
      </button>
    </aside>
  );
}
