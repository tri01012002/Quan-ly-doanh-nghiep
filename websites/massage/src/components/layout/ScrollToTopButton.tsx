"use client";

import React, { useEffect, useState } from "react";
import { usePathname } from "next/navigation";

export function ScrollToTopButton() {
  const pathname = usePathname();
  const [visible, setVisible] = useState(false);
  const [isMobile, setIsMobile] = useState(false);

  useEffect(() => {
    const updateWidth = () => setIsMobile(window.innerWidth < 768);
    updateWidth();
    window.addEventListener("resize", updateWidth);
    return () => window.removeEventListener("resize", updateWidth);
  }, []);

  useEffect(() => {
    let scheduled = false;
    const checkScroll = () => {
      setVisible(window.scrollY > 320);
      scheduled = false;
    };
    const onScroll = () => {
      if (!scheduled) {
        scheduled = true;
        window.requestAnimationFrame(checkScroll);
      }
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  if (pathname?.includes("/tin-tuc/") && isMobile) return null;

  return (
    <div
      className={`pointer-events-none fixed inset-x-0 bottom-5 z-[92] flex justify-center transition-all duration-300 md:bottom-7 ${
        visible ? "translate-y-0 opacity-100" : "translate-y-4 opacity-0"
      }`}
      aria-hidden={!visible}
    >
      <button
        type="button"
        onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
        className="pointer-events-auto inline-flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-[var(--dn-clay-200)]/70 bg-[linear-gradient(135deg,var(--dn-blush),var(--dn-clay-300))] text-[color:var(--dn-cocoa-950)] shadow-[0_12px_32px_rgba(27, 61, 46,0.45)] transition hover:-translate-y-0.5 hover:brightness-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--dn-clay-200)] md:h-12 md:w-12"
        aria-label="Scroll to top"
        title="Scroll to top"
      >
        <svg
          viewBox="0 0 24 24"
          className="h-5 w-5"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M6 14l6-6 6 6" />
        </svg>
      </button>
    </div>
  );
}
