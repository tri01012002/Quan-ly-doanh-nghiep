import type { Metadata } from "next";
import React from "react";
import { AboutPageView } from "@/components/pages/AboutPageView";
import { resolveLang, viEn } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ lang: string }>;
}): Promise<Metadata> {
  const { lang: rawLang } = await params;
  const lang = resolveLang(rawLang);
  return {
    title: viEn(
      lang,
      "Spa Massage Uy Tín Tại Đà Nẵng — Danama Spa",
      "Good Massage in Da Nang — Danama Spa"
    ),
    description: viEn(
      lang,
      "Trải nghiệm massage trị liệu tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng.",
      "Trusted massage sanctuary at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang."
    ),
  };
}

export default async function GoodMassageAboutAliasPage({
  params,
}: {
  params: Promise<{ lang: string }>;
}) {
  const { lang: rawLang } = await params;
  return <AboutPageView lang={resolveLang(rawLang)} />;
}
