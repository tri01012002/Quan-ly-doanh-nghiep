import type { Metadata } from "next";
import React from "react";
import { PriceListPageView } from "@/components/pages/PriceListPageView";
import { resolveLang, viEn } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ lang: string }>;
}): Promise<Metadata> {
  const { lang: rawLang } = await params;
  const lang = resolveLang(rawLang);
  return {
    title: viEn(lang, "Bảng Giá Danama Spa Đà Nẵng 2026", "Danama Spa Da Nang Price List 2026"),
    description: viEn(
      lang,
      "Bảng giá chi tiết 18 liệu trình massage, trị liệu chân, gội đầu dưỡng sinh và chăm sóc da mặt tại Danama Spa — giá đã gồm tip.",
      "Complete transparent price list for massage, foot therapy, head spa, facials, and combos at Danama Spa Da Nang — tips included."
    ),
  };
}

export default async function PriceListPage({
  params,
}: {
  params: Promise<{ lang: string }>;
}) {
  const { lang: rawLang } = await params;
  return <PriceListPageView lang={resolveLang(rawLang)} />;
}
