"use client";

import React, { useRef } from "react";
import type { ContactChannelItem } from "@/data/site-config";
import { SITE_EMAIL } from "@/data/site-config";
import { viEn } from "@/lib/i18n";
import type { LangCode } from "@/types/spa";

/** A mouse means a computer: many have no mail program, so email opens Gmail there. */
const onComputer = () => window.matchMedia("(hover: hover) and (pointer: fine)").matches;

/**
 * Takes the visitor straight to a contact channel. WeChat accounts cannot be opened by a link, only by scanning
 * their code, so WeChat shows the code; on a phone it also opens WeChat's scanner.
 */
export function ChannelLink({
  channel,
  lang,
  className,
  tabIndex,
  tip,
  children,
}: {
  channel: ContactChannelItem;
  lang: LangCode;
  className?: string;
  tabIndex?: number;
  tip?: boolean;
  children: React.ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const shared = {
    className,
    tabIndex,
    "aria-label": channel.label,
    "data-tip": tip ? channel.label : undefined,
    "data-ga4-contact-channel": channel.label,
  };

  if (channel.key !== "wechat") {
    const isWeb = channel.href.startsWith("http");
    return (
      <a
        {...shared}
        href={channel.href}
        target={isWeb ? "_blank" : undefined}
        rel={isWeb ? "noopener noreferrer nofollow" : undefined}
        onClick={
          channel.key === "email"
            ? (e) => {
                if (!onComputer()) return;
                e.preventDefault();
                window.open(
                  `https://mail.google.com/mail/?view=cm&fs=1&to=${encodeURIComponent(SITE_EMAIL)}`,
                  "_blank",
                  "noopener"
                );
              }
            : undefined
        }
      >
        {children}
      </a>
    );
  }

  return (
    <>
      <button {...shared} type="button" onClick={() => dialog.current?.showModal()}>
        {children}
      </button>
      <dialog
        ref={dialog}
        className="dn-wechat"
        aria-label={channel.label}
        onClick={(e) => {
          if (e.target === e.currentTarget) e.currentTarget.close();
        }}
      >
        <div>
          <button
            type="button"
            className="dn-wechat-x"
            aria-label={viEn(lang, "Đóng", "Close")}
            onClick={() => dialog.current?.close()}
          >
            ×
          </button>
          <h3>WeChat</h3>
          <p className="dn-wechat-name">{channel.subtitle}</p>
          <img src={channel.qr} alt={channel.label} width={240} height={240} loading="lazy" />
          <p className="dn-pc">
            {viEn(lang, "Quét mã QR bằng WeChat trên điện thoại.", "Scan the QR code with WeChat on your phone.")}
          </p>
          <p className="dn-touch">
            {viEn(
              lang,
              "Nhấn giữ mã QR để lưu ảnh. Mở WeChat, chọn Quét, rồi chọn ảnh vừa lưu.",
              "Press and hold the QR code to save it. Open WeChat, choose Scan, then pick the saved image."
            )}
          </p>
          <a className="dn-wechat-go dn-touch" href={channel.href}>
            {viEn(lang, "Mở WeChat", "Open WeChat")}
          </a>
        </div>
      </dialog>
    </>
  );
}
