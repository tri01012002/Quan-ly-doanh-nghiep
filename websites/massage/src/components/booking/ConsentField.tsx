"use client";

import React from "react";
import { BOOKING_TEXTS } from "@/data/booking-texts";
import { buildPublicHref } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

/** The consent box, and a field no person sees: whoever fills it in is a bot. */
export function ConsentField({
  lang,
  checked,
  invalid,
  onChange,
  honeypotRef,
}: {
  lang: LangCode;
  checked: boolean;
  invalid: boolean;
  onChange: (checked: boolean) => void;
  honeypotRef: React.RefObject<HTMLInputElement | null>;
}) {
  const text = BOOKING_TEXTS[lang];
  return (
    <div>
      <label style={{ display: "flex", fontWeight: 400 }} className="cursor-pointer items-start gap-2.5 text-xs leading-relaxed text-[color:var(--dn-umber)]">
        <input
          type="checkbox"
          checked={checked}
          data-testid="form-consent"
          aria-invalid={invalid}
          onChange={(e) => onChange(e.target.checked)}
          className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--dn-cocoa-950)]"
          style={{ width: 16, height: 16, minHeight: 0, padding: 0 }}
        />
        <span>
          {text.consent}{" "}
          <a href={buildPublicHref(lang, "privacy-policy")} target="_blank" rel="noopener" className="font-semibold underline">
            {text.consentLink}
          </a>
          . *
        </span>
      </label>
      {invalid && (
        <p role="alert" className="mt-1 text-xs font-semibold text-red-600">
          {text.consentNeeded}
        </p>
      )}
      <div aria-hidden="true" style={{ position: "absolute", left: "-9999px", width: 1, height: 1, overflow: "hidden" }}>
        <input ref={honeypotRef} type="text" name="website" tabIndex={-1} autoComplete="off" />
      </div>
    </div>
  );
}
