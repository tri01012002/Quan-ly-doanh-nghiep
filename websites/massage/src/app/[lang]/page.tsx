import type { Metadata } from "next";
import React from "react";
import { HomePageView } from "@/components/home/HomePageView";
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
      "Danama Spa Đà Nẵng — Massage & Trị Liệu Tại 274 Đường 2 Tháng 9",
      "Danama Spa Da Nang — Massage & Wellness at 274 2 Thang 9 Street"
    ),
    description: viEn(
      lang,
      "Danama Spa & Massage tại 274 Đường 2 Tháng 9, Phường Hòa Cường, TP. Đà Nẵng. Hotline 0935668313 — 4 nhóm dịch vụ dưỡng sinh, massage Body, Thái, gội đầu dưỡng sinh & VIP từ 190.000đ.",
      "Danama Spa & Massage at 274 2 Thang 9 Street, Hoa Cuong Ward, Da Nang. Hotline 0935668313 — 4 official wellness tiers from 190,000 VND with tips included."
    ),
  };
}

export default async function LocaleHomePage({
  params,
}: {
  params: Promise<{ lang: string }>;
}) {
  const { lang: rawLang } = await params;
  const lang = resolveLang(rawLang);
  return <HomePageView lang={lang} />;
}
