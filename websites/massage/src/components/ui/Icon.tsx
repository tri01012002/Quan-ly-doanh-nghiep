import React from "react";

export type IconName =
  | "calendar"
  | "star"
  | "price"
  | "shuttle"
  | "arrowLeft"
  | "arrowRight"
  | "arrowLong"
  | "luggage"
  | "drop"
  | "leaf"
  | "moon"
  | "globe"
  | "clock"
  | "pin"
  | "phone"
  | "chat"
  | "people"
  | "play"
  | "close";

const ICON_PATHS: Record<IconName, React.ReactNode> = {
  calendar: (
    <>
      <rect x="3" y="5" width="18" height="16" rx="2" />
      <path d="M16 3v4M8 3v4M3 10h18" />
    </>
  ),
  star: <path d="m12 3 2.7 5.6 6.2.9-4.5 4.4 1 6.1L12 17.1 6.6 20l1-6.1L3.1 9.5l6.2-.9Z" />,
  price: (
    <>
      <ellipse cx="9" cy="7" rx="5" ry="2.5" />
      <path d="M4 7v4c0 1.4 2.2 2.5 5 2.5s5-1.1 5-2.5V7M4 11v4c0 1.4 2.2 2.5 5 2.5" />
      <circle cx="16.5" cy="15.5" r="4.5" />
      <path d="M16.5 13.5v4M15 15h3" />
    </>
  ),
  shuttle: (
    <>
      <path d="M4 16V11l2-5h12l2 5v5" />
      <path d="M3 16h18v3H3zM6.5 16v0M17.5 16v0" />
      <circle cx="7" cy="16.5" r="1.6" />
      <circle cx="17" cy="16.5" r="1.6" />
      <path d="M5 11h14" />
    </>
  ),
  arrowLeft: <path d="m15 6-6 6 6 6" />,
  arrowRight: <path d="m9 6 6 6-6 6" />,
  arrowLong: <path d="M5 12h14M13 6l6 6-6 6" />,
  luggage: (
    <>
      <rect x="5" y="7" width="14" height="13" rx="2" />
      <path d="M9 7V5a3 3 0 0 1 6 0v2M9 11v5M15 11v5" />
    </>
  ),
  drop: <path d="M12 3s6 7 6 11a6 6 0 0 1-12 0c0-4 6-11 6-11Z" />,
  leaf: (
    <>
      <path d="M5 19c0-8 5-14 15-15-1 10-7 15-15 15Z" />
      <path d="M5 19 14 10" />
    </>
  ),
  moon: <path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z" />,
  globe: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  pin: (
    <>
      <path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21Z" />
      <circle cx="12" cy="9.5" r="2.5" />
    </>
  ),
  phone: (
    <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2" />
  ),
  chat: (
    <path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 9 9 0 0 1-3.8-.8L3 20.5l1.4-4.6A8 8 0 0 1 3 11.5 8.6 8.6 0 0 1 12 3a8.6 8.6 0 0 1 9 8.5Z" />
  ),
  people: (
    <>
      <circle cx="9" cy="8" r="3.5" />
      <path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 20a6 6 0 0 0-2.5-4.9" />
    </>
  ),
  play: <path d="m9 6 10 6-10 6z" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
};

export function Icon({
  name,
  className,
  ...rest
}: React.SVGProps<SVGSVGElement> & { name: IconName }) {
  return (
    <svg
      className={className ? `ico ${className}` : "ico"}
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
      {...rest}
    >
      {ICON_PATHS[name]}
    </svg>
  );
}

export function ChannelBadgeIcon({
  channel,
  size = 44,
}: {
  channel: "zalo" | "phone" | "whatsapp" | "line" | "messenger" | "wechat" | "kakao" | "email";
  size?: number;
}) {
  switch (channel) {
    case "zalo":
      return (
        <svg width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
          <circle cx="22" cy="22" r="21" fill="#0068ff" />
          <text x="22" y="26" textAnchor="middle" fill="white" fontSize="13" fontWeight="700">Zalo</text>
        </svg>
      );
    case "phone":
      return (
        <svg width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
          <defs>
            <linearGradient id="pd-phone" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="var(--dn-cocoa-900)" />
              <stop offset="100%" stopColor="var(--dn-cocoa-950)" />
            </linearGradient>
          </defs>
          <circle cx="22" cy="22" r="21" fill="url(#pd-phone)" stroke="var(--dn-clay-200)" strokeWidth="1.4" />
          <path
            d="M15.4 13.5h3.2l1.6 4.1-2 1.3a9.2 9.2 0 0 0 4.9 4.9l1.3-2 4.1 1.6v3.2a1.7 1.7 0 0 1-1.8 1.7A13.2 13.2 0 0 1 13.7 15.3a1.7 1.7 0 0 1 1.7-1.8Z"
            fill="var(--dn-clay-200)"
          />
        </svg>
      );
    case "email":
      return (
        <svg width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
          <circle cx="22" cy="22" r="21" fill="var(--dn-ivory)" stroke="var(--dn-clay-200)" strokeWidth="1.4" />
          <path
            d="M13 15.500h18v13H13zM13 16.500l9 7 9-7"
            fill="none"
            stroke="var(--dn-cocoa-950)"
            strokeWidth="1.8"
            strokeLinejoin="round"
          />
        </svg>
      );
    case "whatsapp":
      return (
        <svg width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
          <circle cx="22" cy="22" r="21" fill="#25D366" />
          <path
            d="M22 11.5a10.2 10.2 0 0 0-8.8 15.3l-1.2 4.7 4.8-1.2A10.2 10.2 0 1 0 22 11.5Zm5.5 14.3c-.2.7-1.3 1.3-1.8 1.4-.5.1-1.1.1-1.8-.1-.4-.1-1-.3-1.7-.6-3-1.3-5-4.3-5.1-4.5-.2-.2-1.2-1.6-1.2-3.1 0-1.4.7-2.2 1-2.5.3-.3.6-.4.8-.4h.6c.2 0 .5-.1.7.5.3.7.9 2.2 1 2.4.1.2.1.4 0 .6-.1.2-.2.4-.4.6-.2.2-.4.4-.5.5-.2.2-.3.4-.1.7.2.3.8 1.3 1.7 2.1 1.2 1 2.2 1.4 2.5 1.5.3.1.5.1.7-.1.2-.2.8-.9 1-1.2.2-.3.4-.3.7-.2.3.1 1.9.9 2.2 1.1.3.2.6.3.7.4.1.2.1.8-.1 1.4Z"
            fill="#fff"
          />
        </svg>
      );
    case "line":
      return (
        <svg width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
          <circle cx="22" cy="22" r="21" fill="#06C755" />
          <path
            d="M32.5 20.6c0-4.9-4.7-8.8-10.5-8.8S11.5 15.7 11.5 20.6c0 4.3 3.7 8 8.8 8.7.3.1.8.2.9.6.1.3.1.8 0 1.1l-.3 1.5c-.1.4-.3 1.4 1.2.8 1.5-.7 8.1-4.8 10.4-8.2 1.1-1.5 1-3 0-4.5Z"
            fill="#fff"
          />
          <text
            x="22"
            y="23.5"
            textAnchor="middle"
            fontSize="7.5"
            fontWeight="800"
            fill="#06C755"
            fontFamily="sans-serif"
          >
            LINE
          </text>
        </svg>
      );
    case "messenger":
      return (
        <svg width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
          <defs>
            <linearGradient id="pd-msg" x1="0" y1="1" x2="1" y2="0">
              <stop offset="0%" stopColor="#0099FF" />
              <stop offset="55%" stopColor="#A033FF" />
              <stop offset="100%" stopColor="#FF5280" />
            </linearGradient>
          </defs>
          <circle cx="22" cy="22" r="21" fill="url(#pd-msg)" />
          <path
            d="M22 11.5c-5.9 0-10.5 4.3-10.5 9.9 0 3 1.4 5.7 3.7 7.5v3.6l3.4-1.9c1.1.3 2.2.5 3.4.5 5.9 0 10.5-4.3 10.5-9.8s-4.6-9.8-10.5-9.8Zm1.1 13.2-2.7-2.9-5.2 2.9 5.7-6.1 2.8 2.9 5.1-2.9-5.7 6.1Z"
            fill="#fff"
          />
        </svg>
      );
    case "wechat":
      return (
        <svg width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
          <circle cx="22" cy="22" r="21" fill="#07C160" />
          <ellipse cx="18.2" cy="19.5" rx="7.6" ry="6.2" fill="#fff" />
          <ellipse cx="25.8" cy="24.5" rx="6.5" ry="5.3" fill="#fff" stroke="#07C160" strokeWidth="1.2" />
          <circle cx="15.7" cy="18.2" r="1.1" fill="#07C160" />
          <circle cx="20.4" cy="18.2" r="1.1" fill="#07C160" />
          <circle cx="23.8" cy="23.7" r="0.95" fill="#07C160" />
          <circle cx="27.8" cy="23.7" r="0.95" fill="#07C160" />
        </svg>
      );
    case "kakao":
      return (
        <svg width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
          <circle cx="22" cy="22" r="21" fill="#FEE500" />
          <path
            d="M22 12.2c-5.8 0-10.5 3.7-10.5 8.2 0 2.9 1.9 5.5 4.9 6.9l-1 3.7c-.1.3.2.5.5.3l4.3-2.9c.6.1 1.2.1 1.8.1 5.8 0 10.5-3.7 10.5-8.1s-4.7-8.2-10.5-8.2Z"
            fill="#3C1E1E"
          />
          <text
            x="22"
            y="22.8"
            textAnchor="middle"
            fontSize="6.8"
            fontWeight="800"
            fill="#FEE500"
            fontFamily="sans-serif"
          >
            TALK
          </text>
        </svg>
      );
  }
}
