import type { Metadata } from "next";
import React from "react";
import { SITE_FAVICON_URL, SITE_NAME, SITE_URL } from "@/data/site-config";
import "@/styles/globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "Danama Spa Da Nang — Massage & Wellness Near My Khe Beach",
    template: "%s | Danama Spa Da Nang",
  },
  description:
    "Top-rated massage & spa sanctuary in Da Nang (274 2 Thang 9 Street, Hoa Cuong Ward). Aroma, Warm Bamboo, Thai, Shiatsu, Herbal Head Spa & Dermalogica facials. Tips included.",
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
