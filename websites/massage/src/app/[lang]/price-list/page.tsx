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
      "Bảng giá chính thức Danama Spa tại 274 Đường 2 Tháng 9: Dưỡng sinh chuyên sâu 600k, Massage Body & Thái từ 600k, Gội đầu dưỡng sinh từ 190k, Thư giãn chân từ 250k và Danama VIP.",
      "Official Danama Spa Da Nang price list at 274 2 Thang 9 Street: Deep Wellness 600k, Body & Thai Massage from 600k, Herbal Head Spa from 190k, Foot Care from 250k, and Danama VIP packages."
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
