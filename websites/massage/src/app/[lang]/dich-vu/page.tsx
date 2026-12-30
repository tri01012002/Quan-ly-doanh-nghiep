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
      "Khám phá 12 gói dịch vụ tại Danama Spa Đà Nẵng: Dưỡng sinh chuyên sâu, Massage Body & Thái, Gội đầu dưỡng sinh, Thư giãn chân và gói Danama VIP từ 190.000đ.",
      "Explore 12 official wellness packages at Danama Spa Da Nang: Deep Wellness, Body & Thai Massage, Herbal Head Spa, Foot Relaxation, and Danama VIP packages from 190,000 VND."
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
