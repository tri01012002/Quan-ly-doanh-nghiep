import type { Metadata } from "next";
import React from "react";
import { SITE_FAVICON_URL, SITE_NAME, SITE_URL } from "@/data/site-config";
import "@/styles/globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "Danama Spa Da Nang — Massage & Wellness in Central Da Nang",
    template: "%s | Danama Spa Da Nang",
  },
  description:
    "Danama Spa & Massage in Da Nang (274 2 Thang 9 Street, Hoa Cuong Ward). Deep Eastern Wellness, Body & Thai Massage, Herbal Head Spa from 190k, Foot Relaxation & Danama VIP packages.",
  icons: {
    icon: SITE_FAVICON_URL,
    shortcut: SITE_FAVICON_URL,
  },
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    title: "Danama Spa Da Nang — Massage & Wellness in Da Nang",
    description:
      "274 2 Thang 9 Street, Da Nang · Hotline 0935668313 · Transparent prices with tips included.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <body suppressHydrationWarning className="min-h-screen bg-[var(--dn-ivory)] text-[color:var(--dn-cocoa-950)] antialiased">
        {children}
      </body>
    </html>
  );
}
