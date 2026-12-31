import React from "react";
import { notFound } from "next/navigation";
import { FloatingContactDock } from "@/components/layout/FloatingContactDock";
import { Footer } from "@/components/layout/Footer";
import { Header } from "@/components/layout/Header";
import { ScrollToTopButton } from "@/components/layout/ScrollToTopButton";
import { LANG_LOCALE_TAG, normalizeLang, SUPPORTED_LANGS } from "@/lib/i18n";
import { LivePricesProvider } from "@/lib/live-prices";

export function generateStaticParams() {
  return SUPPORTED_LANGS.map((lang) => ({ lang }));
}

export default async function LocaleLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ lang: string }>;
}) {
  const { lang: rawLang } = await params;
  const lang = normalizeLang(rawLang);
  if (!lang) {
    notFound();
  }

  return (
    <LivePricesProvider>
    <div data-lang={lang} lang={LANG_LOCALE_TAG[lang]} className="flex min-h-screen flex-col">
      <Header lang={lang} />
      <main className="pd-locale-main flex min-h-[70vh] flex-1 flex-col">
        {children}
      </main>
      <Footer lang={lang} />
      <FloatingContactDock lang={lang} />
      <ScrollToTopButton />
    </div>
    </LivePricesProvider>
  );
}
