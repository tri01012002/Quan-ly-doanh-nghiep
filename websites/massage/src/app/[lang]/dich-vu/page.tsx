import type { Metadata } from "next";
import React from "react";
import { ServicesPageView } from "@/components/pages/ServicesPageView";
import { resolveLang, viEn } from "@/lib/i18n";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ lang: string }>;
}): Promise<Metadata> {
  const { lang: rawLang } = await params;
  const lang = resolveLang(rawLang);
  return {
    title: viEn(lang, "Dịch Vụ Massage & Spa Đà Nẵng", "Massage & Spa Services Da Nang"),
    description: viEn(
      lang,
      "Khám phá 18 liệu trình massage tinh dầu, tre nóng, Thái, Shiatsu, gội đầu dưỡng sinh, chăm sóc da mặt Dermalogica và combo tại Danama Spa.",
      "Explore 18 spa therapies including Aroma, Warm Bamboo, Thai, Shiatsu, Herbal Head Spa, Dermalogica facials, and full-body combos."
    ),
  };
}

export default async function ServicesPage({
  params,
}: {
  params: Promise<{ lang: string }>;
}) {
  const { lang: rawLang } = await params;
  return <ServicesPageView lang={resolveLang(rawLang)} />;
}
